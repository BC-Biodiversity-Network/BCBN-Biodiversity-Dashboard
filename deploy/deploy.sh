#!/usr/bin/env bash
#
# deploy.sh - put the current main branch on the live BCBN site.
#
# Run it on your own computer (Mac, Linux, or Windows through WSL), from
# the top folder of the repo:
#   ./deploy/deploy.sh               show the plan, ask, then deploy
#   ./deploy/deploy.sh --dry-run     show the plan only; change nothing
#   ./deploy/deploy.sh --skip-tests  deploy without running the tests first
#   ./deploy/deploy.sh --with-data   also send the data files that differ
#
# How it works, how to set up a new computer, and how to undo a deploy:
# deploy/README.md.
#
# It never deletes anything, on this computer or on the VM. Every file or
# folder it replaces on the VM is renamed with "_before_<stamp>" and kept,
# and the copies it sends stay in the home folder on the VM.
#
# It works with bash 3.2 (the Mac's own bash), so it avoids newer bash
# features. Everything that talks to the VM or to GitHub goes through
# three small functions (fetch_origin, vm_run, copy_to_vm), so the tests
# in deploy/test_deploy.sh can swap them for fakes.

set -euo pipefail

# ---------------------------------------------------------------------------
# Settings: the facts about the VM.
# Paths that do not start with / are inside the ubuntu user's home folder
# on the VM (~).
# ---------------------------------------------------------------------------

# How to log in to the VM (this computer's ssh key must be on the VM; see
# "First time on a new computer" in deploy/README.md).
VM_LOGIN="ubuntu@199.241.167.109"
# The address visitors open, for the browser checklist at the end.
# (The bare IP address only gives a 404 since the domain and https went
# live on 2026-12-07; the IP is still how ssh reaches the VM.)
SITE_URL="https://dashboard.bcbiodiversitynetwork.ca"
# The VM's copy of this repo (a git clone).
VM_CODE_DIR="BCBN-Biodiversity-Dashboard"
# The Python environment the API runs in on the VM.
VM_VENV_DIR="bcbn-venv"
# The folder the API reads its data files from (not in git).
VM_DATA_DIR="$VM_CODE_DIR/backend/data/api"
# The systemd service that runs the API (uvicorn on 127.0.0.1:8000).
# The API reads its data files only when it starts.
VM_SERVICE="bcbn-api"
# The address the VM asks to check that the API is answering.
VM_HEALTH_URL="http://127.0.0.1:8000/api/meta"
# How long to keep trying that address after a restart, in seconds.
HEALTH_WAIT_SECONDS=30
# The folder the web server serves the built front end from. The VM never
# runs npm: the front end is built here on this computer and copied over.
VM_WEB_DIR="/var/www/bcbn"
# Where the rollback script and log of each deploy go on the VM.
VM_LOG_DIR="deploy-logs"

# The branch that goes live, and where it lives on GitHub.
GIT_REMOTE="origin"
GIT_BRANCH="main"
# The places this computer's Python environment can be (the one the
# back-end tests use): .venv/bin/python on Mac and Linux, and
# .venv/Scripts/python.exe when the venv was made by Windows' own Python.
LOCAL_PYTHON_CHOICES=".venv/bin/python .venv/Scripts/python.exe"
# The oldest Python that works (the pinned starlette needs 3.11).
PYTHON_MIN="3.11"
# This computer's copy of the API's data files.
LOCAL_DATA_DIR="backend/data/api"
# The clock the deploy stamp is read in, whatever clock the VM uses.
STAMP_TIMEZONE="America/Vancouver"

# ---------------------------------------------------------------------------
# What the script works out as it goes (filled in by the steps below).
# Lists are space-separated names; data file names never contain spaces
# (read_local_data checks).
# ---------------------------------------------------------------------------
DRY_RUN=0
SKIP_TESTS=0
WITH_DATA=0         # 1 with --with-data: data files that differ are sent
LOCAL_PYTHON=""     # the first of LOCAL_PYTHON_CHOICES that exists
STAMP=""
LOCAL_HEAD=""
LIVE_COMMIT=""
VM_STATE=""
DATA_LIST=""        # "required name" / "optional name" lines, from the API's code
DATA_NAMES=""       # every data file the API reads
LOCAL_SHAS=""       # "name checksum" lines for this computer's copies
DATA_REPLACED=""    # files that differ on the VM
DATA_ADDED=""       # files missing on the VM
DATA_HELD_BACK=0    # 1 if data differs but --with-data was not given
UPLOADS=""          # "name:checksum" for every file to copy
CODE_CHANGED=0
FRONT_CHANGED=0
BACK_CHANGED=0
REQS_CHANGED=0
RESTART_NEEDED=0
BLOCKERS=""         # problems on the VM that stop a real deploy

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

# Prints a line of text.
say() {
  printf '%s\n' "$*"
}

# Prints a section heading.
heading() {
  printf '\n== %s ==\n' "$1"
}

# Prints a message saying why the script stopped, and stops it.
die() {
  printf '\nSTOPPED: %s\n' "$*" >&2
  exit 1
}

# Prints how to run the script.
usage() {
  cat <<'EOF'
Usage, from the top folder of the repo:
  ./deploy/deploy.sh               show the plan, ask, then deploy
  ./deploy/deploy.sh --dry-run     show the plan only; change nothing
  ./deploy/deploy.sh --skip-tests  deploy without running the tests first
  ./deploy/deploy.sh --with-data   also send the data files that differ
                                   from the VM's (otherwise a deploy stops
                                   if they differ)
The options can be combined, for example: ./deploy/deploy.sh --dry-run --with-data
EOF
}

# Prints a commit as its short id and its one-line message.
describe_commit() {
  git log -1 --format='%h  %s' "$1"
}

# Prints the value after a key in "key value" lines ($1 = the lines, $2 = the key).
value_of() {
  # awk reads every line (no early exit), so the pipe always closes cleanly.
  printf '%s\n' "$1" | awk -v key="$2" '$1 == key && !found { print $2; found = 1 }'
}

# Prints a shell line that sets a variable to a value, safely quoted, for
# the top of a script that runs on the VM.
remote_var() {
  printf '%s=%q\n' "$1" "$2"
}

# Prints a file name with "_<word>_<stamp>" put before its extension:
# species_hex.parquet -> species_hex_before_2026-12-14_1530.parquet
renamed() {
  printf '%s_%s_%s.%s' "${1%.*}" "$2" "$STAMP" "${1##*.}"
}

# Prints the command that runs this deploy's rollback script from this
# computer.
rollback_command() {
  printf "ssh %s 'bash ~/%s/%s-rollback.sh'" "$VM_LOGIN" "$VM_LOG_DIR" "$STAMP"
}

# Prints the one-line command that copies every data file the API reads
# (DATA_NAMES) from the VM into this computer's data folder, run from the
# top folder of the repo. It replaces the local copies with the live ones.
fetch_data_command() {
  local name sources=""
  for name in $DATA_NAMES; do
    sources="$sources $VM_LOGIN:$VM_DATA_DIR/$name"
  done
  printf 'mkdir -p %s && scp%s %s/' "$LOCAL_DATA_DIR" "$sources" "$LOCAL_DATA_DIR"
}

# Prints the hint for when ssh to the VM does not work.
ssh_help() {
  printf "First time on this computer? Run ssh %s once by hand to accept the VM's key; if your key has a passphrase, run ssh-add first. Your public key must be added to the VM by its admin." "$VM_LOGIN"
}

# ---------------------------------------------------------------------------
# The only places that reach GitHub or the VM. The tests replace these.
# ---------------------------------------------------------------------------

# Asks GitHub for its latest copy of the main branch, so we can tell
# whether everything here has been pushed.
fetch_origin() {
  git fetch --quiet "$GIT_REMOTE" "$GIT_BRANCH"
}

# Runs a bash script on the VM. The script is read from standard input;
# its output is printed here, and its exit code comes back.
vm_run() {
  ssh -o BatchMode=yes -o ConnectTimeout=15 "$VM_LOGIN" 'bash -s'
}

# Copies a file or folder ($1) from this computer to a path on the VM ($2,
# inside the home folder). The path must not exist yet on the VM.
copy_to_vm() {
  scp -q -r -o BatchMode=yes -o ConnectTimeout=15 "$1" "$VM_LOGIN:$2"
}

# ---------------------------------------------------------------------------
# Local work, also behind functions so the tests can replace them.
# ---------------------------------------------------------------------------

# Prints the data files the API reads, one per line, "required <name>" or
# "optional <name>", taken from the API's own code (backend/api/db.py and
# backend/api/reserves.py), not from what is in the folder, so backups
# like *_before_* are never copied.
list_api_data_files() {
  # LOCAL_PYTHON is a path inside the repo, so from backend/ it is ../ that.
  (cd backend && "../$LOCAL_PYTHON" -c '
from api import db, reserves
for name in list(db.REQUIRED_COLUMNS) + [db.DOWNLOAD_INFO_FILE, db.DATASETS_INFO_FILE]:
    print("required", name)
for name in (reserves.OUTLINES_FILE, reserves.CELLS_FILE, reserves.INFO_FILE):
    print("optional", name)
')
}

# Prints the sha256 checksum of a file on this computer. Linux (and WSL)
# has sha256sum; older Macs only have shasum, so that is the fallback.
file_sha256() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{ print $1 }'
  else
    shasum -a 256 "$1" | awk '{ print $1 }'
  fi
}

# Runs the back-end tests (about 2 to 3 minutes).
run_backend_tests() {
  (cd backend && "../$LOCAL_PYTHON" -m pytest -q)
}

# Runs the front-end tests.
run_frontend_tests() {
  (cd frontend && npm test)
}

# Builds the front end into frontend/dist.
build_frontend() {
  (cd frontend && npm run build)
}

# Sets STAMP to this computer's time in Vancouver, as YYYY-MM-DD_HHMM.
# Every folder and backup this deploy makes carries it.
make_stamp() {
  STAMP="$(TZ="$STAMP_TIMEZONE" date +%Y-%m-%d_%H%M)"
}

# ---------------------------------------------------------------------------
# Step 1: checks on this computer
# ---------------------------------------------------------------------------

# Reads the options the script was started with.
parse_args() {
  local arg
  for arg in "$@"; do
    case "$arg" in
      --dry-run) DRY_RUN=1 ;;
      --skip-tests) SKIP_TESTS=1 ;;
      --with-data) WITH_DATA=1 ;;
      -h|--help) usage; exit 0 ;;
      *) usage >&2; die "Unknown option: $arg" ;;
    esac
  done
}

# Checks that the script runs from the top folder of the repo. (git
# rev-parse --show-cdup prints nothing there, and fails outside a repo;
# unlike comparing folder paths, this works the same on Mac, Linux and WSL.)
check_repo_top() {
  local cdup
  if ! cdup="$(git rev-parse --show-cdup 2>/dev/null)" || [ -n "$cdup" ] \
      || [ ! -d backend/api ] || [ ! -f frontend/package.json ]; then
    die "Run this from the top folder of the repo (the one with backend/ and frontend/ in it), like this: ./deploy/deploy.sh"
  fi
}

# Sets LOCAL_PYTHON to the first of LOCAL_PYTHON_CHOICES that is there.
# Says no (and leaves it empty) if there is none.
find_local_python() {
  local path
  LOCAL_PYTHON=""
  for path in $LOCAL_PYTHON_CHOICES; do
    if [ -f "$path" ]; then
      LOCAL_PYTHON="$path"
      return 0
    fi
  done
  return 1
}

# Says yes if a node version (as "node --version" prints it, like v22.12.0)
# is one the front end's Vite accepts: 20.19 or newer in the 20 series, or
# 22.12 or newer (the same as "Requirements" in README.md).
node_version_ok() {
  local version="${1#v}" major minor
  case "$version" in *.*) ;; *) return 1 ;; esac
  major="${version%%.*}"
  minor="${version#*.}"
  minor="${minor%%.*}"
  case "$major" in ''|*[!0-9]*) return 1 ;; esac
  case "$minor" in ''|*[!0-9]*) return 1 ;; esac
  if [ "$major" -gt 22 ]; then return 0; fi
  if [ "$major" -eq 22 ] && [ "$minor" -ge 12 ]; then return 0; fi
  if [ "$major" -eq 20 ] && [ "$minor" -ge 19 ]; then return 0; fi
  return 1
}

# Checks that this computer has the tools a deploy needs, and lists every
# problem at once, each with what to do: Python 3.11+ in .venv with pytest
# and duckdb, a new enough node, npm, the front end's packages, ssh and
# scp, and no setting that would point the built site at another API.
# Runs on a dry run too, so a dry run shows a real deploy would work.
check_tools() {
  local problems="" pip=".venv/bin/pip" node_version env_file
  heading "Checking the tools on this computer"

  if ! find_local_python; then
    problems="$problems
  - No Python environment in .venv. Make one with Python $PYTHON_MIN or newer: python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt"
  else
    pip="${LOCAL_PYTHON%/*}/pip"
    if ! "$LOCAL_PYTHON" -c 'import sys; want = tuple(int(p) for p in sys.argv[1].split(".")); sys.exit(0 if sys.version_info[:2] >= want else 1)' "$PYTHON_MIN" >/dev/null 2>&1; then
      problems="$problems
  - The Python in .venv ($LOCAL_PYTHON) is older than $PYTHON_MIN or does not run. Delete .venv and make it again with Python $PYTHON_MIN or newer, then: $pip install -r backend/requirements-dev.txt"
    elif ! "$LOCAL_PYTHON" -c 'import pytest, duckdb' >/dev/null 2>&1; then
      problems="$problems
  - The Python in .venv cannot import pytest and duckdb. Install them with: $pip install -r backend/requirements-dev.txt"
    fi
  fi

  if ! command -v node >/dev/null 2>&1; then
    problems="$problems
  - node is not installed. Install Node 22.12 or newer (or 20.19+), which comes with npm."
  else
    node_version="$(node --version 2>/dev/null || true)"
    if ! node_version_ok "$node_version"; then
      problems="$problems
  - node is ${node_version:-of an unknown version}, but the front end needs 20.19+ or 22.12+. Install Node 22.12 or newer."
    fi
  fi
  if ! command -v npm >/dev/null 2>&1; then
    problems="$problems
  - npm is not installed. It comes with Node; install Node 22.12 or newer."
  fi
  if [ ! -d frontend/node_modules ]; then
    problems="$problems
  - frontend/node_modules is missing. Install the front end's packages with: (cd frontend && npm ci)"
  fi

  if ! command -v ssh >/dev/null 2>&1; then
    problems="$problems
  - ssh is not installed. Install the OpenSSH client (on Ubuntu or WSL: sudo apt install openssh-client)."
  fi
  if ! command -v scp >/dev/null 2>&1; then
    problems="$problems
  - scp is not installed. It comes with the OpenSSH client (on Ubuntu or WSL: sudo apt install openssh-client)."
  fi

  if [ -n "${VITE_API_BASE+set}" ]; then
    problems="$problems
  - VITE_API_BASE is set in this terminal, so the built site would send its requests to another API. Clear it with: unset VITE_API_BASE"
  fi
  for env_file in frontend/.env*; do
    if [ -e "$env_file" ]; then
      problems="$problems
  - $env_file exists, and the build would put its settings into the live site. Move it out of the frontend/ folder."
    fi
  done

  if [ -n "$problems" ]; then
    say "Problems with the tools on this computer (more in 'First time on a new computer', deploy/README.md):$problems"
    die "Fix the problems above, then run again. Nothing was changed."
  fi
  say "OK: $LOCAL_PYTHON (Python $PYTHON_MIN+, pytest, duckdb), node $node_version, npm, frontend/node_modules, ssh, scp."
}

# Checks that this computer is on main, with nothing uncommitted, and that
# main here is the same as main on GitHub.
check_git() {
  local branch changes here there
  heading "Checking this computer's copy of the code"

  branch="$(git symbolic-ref --short -q HEAD || true)"
  if [ "$branch" != "$GIT_BRANCH" ]; then
    die "You are on branch '${branch:-none (detached)}', not $GIT_BRANCH. Only $GIT_BRANCH goes live. Switch with: git checkout $GIT_BRANCH"
  fi

  changes="$(git status --porcelain)"
  if [ -n "$changes" ]; then
    say "Not committed:"
    printf '%s\n' "$changes" | sed -n '1,20s/^/  /p'
    die "The working tree is not clean. Commit (and push) or put aside these changes first, so the site gets exactly what is on GitHub."
  fi

  say "Asking GitHub for the latest $GIT_BRANCH ..."
  if ! fetch_origin; then
    die "Could not reach GitHub (git fetch failed). Check the internet connection and try again. Nothing was changed."
  fi
  here="$(git rev-parse HEAD)"
  there="$(git rev-parse "$GIT_REMOTE/$GIT_BRANCH")"
  if [ "$here" != "$there" ]; then
    if git merge-base --is-ancestor "$there" "$here"; then
      die "This computer has commits that are not on GitHub yet. Push them first: git push"
    elif git merge-base --is-ancestor "$here" "$there"; then
      die "GitHub has newer commits than this computer. Get them first: git pull --ff-only   (then run 'npm ci' in frontend/ in case the front end's packages changed)"
    else
      die "This computer's $GIT_BRANCH and GitHub's have gone different ways. Sort that out (ask for help if unsure) before deploying."
    fi
  fi
  LOCAL_HEAD="$here"
  say "OK: on $GIT_BRANCH, clean, same as GitHub ($(git rev-parse --short HEAD))."
}

# ---------------------------------------------------------------------------
# Step 3: the data files, on this computer and on the VM
# ---------------------------------------------------------------------------

# Reads the API's list of data files and works out the checksum of each
# one on this computer. Every file must be here, optional ones too, so it
# can be compared with the live copy. If any is missing or empty (0 bytes),
# lists every problem at once, prints the one-line command that copies the
# live data from the VM, and stops.
read_local_data() {
  local kind name path problems=""
  if ! DATA_LIST="$(list_api_data_files)"; then
    die "Could not read the API's list of data files from backend/api (with $LOCAL_PYTHON). Is the Python environment set up? See 'First time on a new computer' in deploy/README.md."
  fi
  while read -r kind name; do
    [ -n "$name" ] || continue
    case "$name" in
      *[!A-Za-z0-9._-]*) die "The data file name '$name' has characters this script does not handle." ;;
    esac
    DATA_NAMES="$DATA_NAMES $name"
    path="$LOCAL_DATA_DIR/$name"
    if [ ! -f "$path" ]; then
      if [ "$kind" = "required" ]; then
        problems="$problems
  - $path is missing (the API needs it)"
      else
        problems="$problems
  - $path is missing (optional for the API, but needed here to compare with the live copy)"
      fi
    elif [ ! -s "$path" ]; then
      problems="$problems
  - $path is empty (0 bytes)"
    else
      LOCAL_SHAS="$LOCAL_SHAS$name $(file_sha256 "$path")
"
    fi
  done <<EOF
$DATA_LIST
EOF
  if [ -z "$DATA_NAMES" ]; then
    die "The API's list of data files came back empty, which cannot be right."
  fi
  if [ -n "$problems" ]; then
    say ""
    say "The data files on this computer are not complete:$problems"
    say ""
    say "Copy the live data from the VM with this one line (from the top folder of the repo):"
    say "  $(fetch_data_command)"
    die "Fix the data files above, then run again. Nothing was changed."
  fi
}

# Asks the VM, without changing anything there: which version is live,
# whether its code folder is on main and unchanged, the checksum of each
# data file, whether sudo works without a password, and whether folders
# with this stamp already exist. Saves the answer in VM_STATE.
ask_vm_state() {
  local script
  heading "Asking the VM"
  script="$(
    remote_var CODE_DIR "$VM_CODE_DIR"
    remote_var DATA_DIR "$VM_DATA_DIR"
    remote_var LOG_DIR "$VM_LOG_DIR"
    remote_var STAMP "$STAMP"
    remote_var DATA_NAMES "$DATA_NAMES"
    cat <<'EOF'
# Reports the state of the VM as "key value" lines. Changes nothing.
cd "$HOME" || { echo "error cannot_open_home"; echo "end ok"; exit 0; }
if [ ! -d "$CODE_DIR/.git" ]; then echo "error no_code_folder"; echo "end ok"; exit 0; fi
echo "live_commit $(git -C "$CODE_DIR" rev-parse HEAD)"
echo "vm_branch $(git -C "$CODE_DIR" symbolic-ref --short -q HEAD || echo detached)"
if [ -z "$(git -C "$CODE_DIR" status --porcelain --untracked-files=no)" ]; then echo "vm_clean yes"; else echo "vm_clean no"; fi
for name in $DATA_NAMES; do
  if [ -f "$DATA_DIR/$name" ]; then
    echo "sha $name $(sha256sum "$DATA_DIR/$name" | cut -c1-64)"
  else
    echo "sha $name missing"
  fi
done
if sudo -n true 2>/dev/null; then echo "sudo ok"; else echo "sudo needs_password"; fi
for path in "frontend-dist-$STAMP" "deploy-$STAMP" "$LOG_DIR/$STAMP-rollback.sh"; do
  if [ -e "$path" ]; then echo "stamp_taken $path"; fi
done
echo "end ok"
EOF
  )"
  if ! VM_STATE="$(vm_run <<<"$script")"; then
    die "Could not connect to the VM ($VM_LOGIN). Check the internet connection, and that 'ssh $VM_LOGIN' works. $(ssh_help) Nothing was changed."
  fi
  if [ "$(value_of "$VM_STATE" end)" != "ok" ]; then
    die "The VM's answer was cut off. Try again. Nothing was changed."
  fi
  case "$(value_of "$VM_STATE" error)" in
    "") ;;
    no_code_folder) die "The VM has no code folder at ~/$VM_CODE_DIR. Check the settings at the top of this script." ;;
    *) die "The VM could not be checked ($(value_of "$VM_STATE" error))." ;;
  esac

  LIVE_COMMIT="$(value_of "$VM_STATE" live_commit)"
  say "Live version on the VM: ${LIVE_COMMIT:0:7}"

  if [ "$(value_of "$VM_STATE" vm_branch)" != "$GIT_BRANCH" ]; then
    die "The code on the VM is not on the $GIT_BRANCH branch (it is '$(value_of "$VM_STATE" vm_branch)'). This happens after a rollback done by hand with a plain 'git checkout <version>'. If the VM runs the version it is on now, put $GIT_BRANCH there with: ssh $VM_LOGIN 'cd ~/$VM_CODE_DIR && git checkout -B $GIT_BRANCH' and run the deploy again."
  fi
  if [ "$(value_of "$VM_STATE" vm_clean)" != "yes" ]; then
    die "Someone changed files in the code folder on the VM by hand. See them with: ssh $VM_LOGIN 'cd ~/$VM_CODE_DIR && git status'. The deploy stopped so those changes are not lost or mixed in."
  fi
  if ! git cat-file -e "$LIVE_COMMIT^{commit}" 2>/dev/null; then
    die "The VM is on a version this computer does not know (${LIVE_COMMIT:0:7}). It may have been changed by hand on the VM. Ask for help before deploying."
  fi
  if ! git merge-base --is-ancestor "$LIVE_COMMIT" "$LOCAL_HEAD"; then
    die "The VM's version (${LIVE_COMMIT:0:7}) is not an earlier version of $GIT_BRANCH, so git pull could not move it forward. Ask for help before deploying."
  fi

  if [ "$(value_of "$VM_STATE" sudo)" != "ok" ]; then
    BLOCKERS="$BLOCKERS
  - sudo on the VM asks for a password, so the script cannot restart the API or swap the web pages. Log in with 'ssh $VM_LOGIN', check 'sudo -n true' works, or do this deploy by hand (deploy guide)."
  fi
  if [ -n "$(value_of "$VM_STATE" stamp_taken)" ]; then
    BLOCKERS="$BLOCKERS
  - Folders from a deploy with the same stamp ($STAMP) are already on the VM. Wait one minute and run again."
  fi
}

# ---------------------------------------------------------------------------
# Step 4: the plan
# ---------------------------------------------------------------------------

# Says yes if anything under the given paths differs between the live
# version and the version to deploy.
changed_under() {
  ! git diff --quiet "$LIVE_COMMIT" "$LOCAL_HEAD" -- "$@"
}

# Works out what has to change: front end, back end code, Python
# packages, data files, and whether the API has to restart. Data files
# that differ from the VM's are sent only with --with-data; without it,
# a difference becomes a blocker (shown after the plan), so a deploy
# never sends someone's old or half-built local data by accident.
plan_changes() {
  local name local_sha vm_sha
  if [ "$LIVE_COMMIT" != "$LOCAL_HEAD" ]; then CODE_CHANGED=1; fi
  if changed_under frontend/; then FRONT_CHANGED=1; fi
  if changed_under backend/api/ backend/shared/; then BACK_CHANGED=1; fi
  if changed_under backend/requirements-api.txt; then REQS_CHANGED=1; fi

  for name in $DATA_NAMES; do
    local_sha="$(value_of "$LOCAL_SHAS" "$name")"
    vm_sha="$(printf '%s\n' "$VM_STATE" | awk -v n="$name" '$1 == "sha" && $2 == n && !found { print $3; found = 1 }')"
    if [ "$vm_sha" = "missing" ] || [ -z "$vm_sha" ]; then
      DATA_ADDED="$DATA_ADDED $name"
    elif [ "$vm_sha" != "$local_sha" ]; then
      DATA_REPLACED="$DATA_REPLACED $name"
    else
      continue
    fi
    if [ "$WITH_DATA" = 1 ]; then
      UPLOADS="$UPLOADS $name:$local_sha"
    fi
  done

  if [ "$WITH_DATA" = 0 ] && [ -n "$DATA_REPLACED$DATA_ADDED" ]; then
    DATA_HELD_BACK=1
    BLOCKERS="$BLOCKERS
  - Your local data is different from the live data. If you meant to update the data, run again with --with-data. Otherwise copy the live data first:
      $(fetch_data_command)"
  fi

  if [ "$BACK_CHANGED" = 1 ] || [ "$REQS_CHANGED" = 1 ] || [ -n "$UPLOADS" ]; then
    RESTART_NEEDED=1
  fi
}

# Prints the commits since the live version and what this deploy will do.
print_plan() {
  local count name reasons=""
  heading "The plan (stamp $STAMP)"
  say "Live on the VM now:  $(describe_commit "$LIVE_COMMIT")"
  say "Version to deploy:   $(describe_commit "$LOCAL_HEAD")"

  if [ "$CODE_CHANGED" = 1 ]; then
    count="$(git rev-list --count "$LIVE_COMMIT..$LOCAL_HEAD")"
    say ""
    say "Commits since the live version ($count):"
    git log --format='  %h  %s' "$LIVE_COMMIT..$LOCAL_HEAD"
  fi

  say ""
  say "What will happen:"
  if [ "$CODE_CHANGED" = 1 ]; then
    say "  Code on the VM:   git pull --ff-only, to ${LOCAL_HEAD:0:7}"
  else
    say "  Code on the VM:   no change"
  fi
  if [ "$FRONT_CHANGED" = 1 ]; then
    say "  Front end:        CHANGED - build here (npm run build), copy to ~/frontend-dist-$STAMP on the VM,"
    say "                    swap into $VM_WEB_DIR once the API is healthy (old pages kept as ${VM_WEB_DIR}_before_$STAMP)"
  else
    say "  Front end:        no change"
  fi
  if [ "$BACK_CHANGED" = 1 ]; then
    say "  Back end code:    CHANGED (backend/api or backend/shared)"
    reasons="$reasons, back end code"
  else
    say "  Back end code:    no change"
  fi
  if [ "$REQS_CHANGED" = 1 ]; then
    say "  Python packages:  CHANGED - pip install -r backend/requirements-api.txt on the VM"
    reasons="$reasons, Python packages"
  else
    say "  Python packages:  no change"
  fi
  if [ -n "$UPLOADS" ]; then
    say "  Data files:       CHANGED, WILL BE DEPLOYED (--with-data) - copy to ~/deploy-$STAMP on the VM, then put in place:"
    for name in $DATA_REPLACED; do
      say "                      $name (different on the VM; old one kept as $(renamed "$name" before))"
    done
    for name in $DATA_ADDED; do
      say "                      $name (missing on the VM; added)"
    done
    reasons="$reasons, data files"
  elif [ "$DATA_HELD_BACK" = 1 ]; then
    say "  Data files:       NOT DEPLOYED (no --with-data), but these differ from the live data:"
    for name in $DATA_REPLACED; do
      say "                      $name (different on the VM)"
    done
    for name in $DATA_ADDED; do
      say "                      $name (missing on the VM)"
    done
    say "                    (a real deploy stops; see below)"
  elif [ "$WITH_DATA" = 1 ]; then
    say "  Data files:       no change (--with-data was given, but every data file is the same as on the VM)"
  else
    say "  Data files:       no change (not deployed; every data file is the same as on the VM)"
  fi
  if [ "$RESTART_NEEDED" = 1 ]; then
    say "  API restart:      YES (because of:${reasons#,}), then wait up to ${HEALTH_WAIT_SECONDS} s for it to answer"
  else
    say "  API restart:      no"
  fi
  if [ "$SKIP_TESTS" = 1 ]; then
    say "  Tests:            SKIPPED (--skip-tests)"
  else
    say "  Tests:            run first on this computer (back-end tests, then npm test)"
  fi
  say "  Undo:             a rollback script, ~/$VM_LOG_DIR/$STAMP-rollback.sh, is put on the VM first"
  if [ "$CODE_CHANGED" = 1 ] && [ "$FRONT_CHANGED" = 0 ] && [ "$BACK_CHANGED" = 0 ] && [ "$REQS_CHANGED" = 0 ] && [ -z "$UPLOADS" ]; then
    say ""
    say "  (Only files the site does not use changed, such as docs or the pipeline. The VM's code is"
    say "   still brought up to date, so the next deploy compares against the right version.)"
  fi
}

# ---------------------------------------------------------------------------
# Step 5: ask
# ---------------------------------------------------------------------------

# Asks the person running the script to type yes. Anything else stops.
confirm() {
  local answer=""
  say ""
  printf 'Type yes to deploy, or anything else to stop: '
  read -r answer || answer=""
  if [ "$answer" != "yes" ]; then
    say ""
    say "Stopped. Nothing was changed."
    exit 0
  fi
}

# ---------------------------------------------------------------------------
# Steps 6 and 7: tests, build, copy
# ---------------------------------------------------------------------------

# Runs the back-end tests and npm test, unless --skip-tests. Stops if any fail.
run_tests() {
  if [ "$SKIP_TESTS" = 1 ]; then
    heading "Tests skipped (--skip-tests)"
    return 0
  fi
  heading "Back-end tests (about 2 to 3 minutes)"
  if ! run_backend_tests; then
    die "The back-end tests failed (see above). Nothing was changed on the VM."
  fi
  heading "Front-end tests (npm test)"
  if [ ! -d frontend/node_modules ]; then
    die "frontend/node_modules is missing, so npm test cannot run. Run 'npm ci' in frontend/ first. Nothing was changed on the VM."
  fi
  if ! run_frontend_tests; then
    die "The front-end tests failed (see above). Nothing was changed on the VM."
  fi
}

# Builds the front end, if it changed.
build_step() {
  if [ "$FRONT_CHANGED" = 0 ]; then return 0; fi
  heading "Building the front end (npm run build)"
  if [ ! -d frontend/node_modules ]; then
    die "frontend/node_modules is missing, so the front end cannot be built. Run 'npm ci' in frontend/ first. Nothing was changed on the VM."
  fi
  if ! build_frontend; then
    die "The front-end build failed (see above). Nothing was changed on the VM."
  fi
  if [ ! -f frontend/dist/index.html ]; then
    die "The build finished but frontend/dist/index.html is not there. Nothing was changed on the VM."
  fi
}

# Writes this deploy's rollback script (to standard output). It undoes the
# front end, the data files, the code version and the packages, restarts
# the API and checks it answers. It deletes nothing, and is safe to run
# twice, or after a deploy that stopped halfway: each part only acts if
# what it undoes is there.
make_rollback_script() {
  cat <<EOF
#!/usr/bin/env bash
# Undoes the BCBN deploy of $STAMP (${LIVE_COMMIT:0:7} -> ${LOCAL_HEAD:0:7}), made by deploy/deploy.sh.
# Run it from the deploying computer with:
#   $(rollback_command)
# It deletes nothing: what this deploy put in place is renamed with
# "_rolled_back_$STAMP", and the copies from before the deploy are put back.
EOF
  remote_var STAMP "$STAMP"
  remote_var CODE_DIR "$VM_CODE_DIR"
  remote_var DATA_DIR "$VM_DATA_DIR"
  remote_var VENV_DIR "$VM_VENV_DIR"
  remote_var WEB_DIR "$VM_WEB_DIR"
  remote_var SERVICE "$VM_SERVICE"
  remote_var HEALTH_URL "$VM_HEALTH_URL"
  remote_var HEALTH_WAIT "$HEALTH_WAIT_SECONDS"
  remote_var GIT_BRANCH "$GIT_BRANCH"
  remote_var OLD_COMMIT "$LIVE_COMMIT"
  remote_var NEW_COMMIT "$LOCAL_HEAD"
  remote_var REPLACED_FILES "$DATA_REPLACED"
  remote_var ADDED_FILES "$DATA_ADDED"
  remote_var REQS_CHANGED "$REQS_CHANGED"
  remote_var RESTART_NEEDED "$RESTART_NEEDED"
  cat <<'EOF'

set -u
cd "$HOME" || exit 1
problems=0

# Prints a line of the rollback's progress.
say() { echo "  [rollback] $*"; }

# Renames $1 to $2 (with sudo if $3 is "sudo"), refusing to overwrite
# anything already at $2.
move() {
  if [ -e "$2" ]; then say "NOT moving $1: $2 already exists."; problems=1; return 1; fi
  if [ "${3:-}" = sudo ]; then sudo -n mv "$1" "$2"; else mv "$1" "$2"; fi \
    || { say "Could not move $1 to $2."; problems=1; return 1; }
}

# Prints a data file name with "_<word>_<stamp>" before its extension.
renamed() { printf '%s_%s_%s.%s' "${1%.*}" "$2" "$STAMP" "${1##*.}"; }

# Says yes when the API answers within HEALTH_WAIT seconds.
api_healthy() {
  local end=$((SECONDS + HEALTH_WAIT))
  while [ "$SECONDS" -lt "$end" ]; do
    if curl -fsS -o /dev/null --max-time 5 "$HEALTH_URL" 2>/dev/null; then return 0; fi
    sleep 1
  done
  return 1
}

# Only undo this deploy if no later deploy has happened since.
now=$(git -C "$CODE_DIR" rev-parse HEAD 2>/dev/null || echo unknown)
if [ "$now" != "$OLD_COMMIT" ] && [ "$now" != "$NEW_COMMIT" ]; then
  say "The VM's code is on ${now:0:7}: neither the version before this deploy (${OLD_COMMIT:0:7}) nor the one it put in place (${NEW_COMMIT:0:7})."
  say "A later deploy has probably happened. Use that deploy's rollback script instead. Nothing was changed."
  exit 1
fi
if ! sudo -n true 2>/dev/null; then
  say "sudo asks for a password, so the pages cannot be swapped back or the API restarted. Nothing was changed."
  exit 1
fi

# 1. Front end: put the old pages back.
if [ -e "${WEB_DIR}_before_$STAMP" ]; then
  if [ -e "$WEB_DIR" ]; then move "$WEB_DIR" "${WEB_DIR}_rolled_back_$STAMP" sudo; fi
  if [ ! -e "$WEB_DIR" ] && move "${WEB_DIR}_before_$STAMP" "$WEB_DIR" sudo; then
    say "Front end: the old pages are back in $WEB_DIR (this deploy's are kept as ${WEB_DIR}_rolled_back_$STAMP)."
  fi
else
  say "Front end: nothing to undo."
fi

# 2. Data files: put the old copies back; set aside the ones this deploy added.
for name in $REPLACED_FILES; do
  old="$DATA_DIR/$(renamed "$name" before)"
  if [ -e "$old" ]; then
    if [ -e "$DATA_DIR/$name" ]; then move "$DATA_DIR/$name" "$DATA_DIR/$(renamed "$name" rolled_back)"; fi
    if [ ! -e "$DATA_DIR/$name" ] && move "$old" "$DATA_DIR/$name"; then
      say "Data: the old $name is back."
    fi
  fi
done
for name in $ADDED_FILES; do
  if [ -e "$DATA_DIR/$name" ] && move "$DATA_DIR/$name" "$DATA_DIR/$(renamed "$name" rolled_back)"; then
    say "Data: $name was new in this deploy; set aside as $(renamed "$name" rolled_back)."
  fi
done

# 3. Code: put the main branch back on the old version.
if [ "$now" != "$OLD_COMMIT" ]; then
  if git -C "$CODE_DIR" checkout -q -B "$GIT_BRANCH" "$OLD_COMMIT"; then
    say "Code: back on ${OLD_COMMIT:0:7}."
  else
    say "Code: could not go back to ${OLD_COMMIT:0:7}."; problems=1
  fi
fi

# 4. Python packages: install the old version's list again.
if [ "$REQS_CHANGED" = 1 ]; then
  if "$VENV_DIR/bin/pip" install --quiet -r "$CODE_DIR/backend/requirements-api.txt"; then
    say "Packages: the old version's packages are installed again."
  else
    say "Packages: pip install of the old list failed."; problems=1
  fi
fi

# 5. Restart the API (it reads its data only at start) and check it answers.
if [ "$RESTART_NEEDED" = 1 ]; then
  sudo -n systemctl restart "$SERVICE" || { say "Could not restart $SERVICE."; problems=1; }
fi
if api_healthy; then
  say "API: answers at $HEALTH_URL."
else
  say "API: does NOT answer at $HEALTH_URL. Its log: sudo journalctl -u $SERVICE -n 100 --no-pager"
  problems=1
fi

say "Note for the next deploy: the main branch on the VM now points at the old version ${OLD_COMMIT:0:7}"
say "(this script ran 'git checkout -B $GIT_BRANCH ${OLD_COMMIT:0:7}', the safe form of 'git checkout $GIT_BRANCH'),"
say "so the next ./deploy/deploy.sh sees what is really live and brings everything forward again."
say "Do not run a plain 'git checkout $GIT_BRANCH' or 'git pull' on the VM by hand: the code would then claim a version the site does not run."
if [ "$problems" = 0 ]; then
  say "Rollback finished: the site is back on ${OLD_COMMIT:0:7}."
  exit 0
fi
say "Rollback finished WITH PROBLEMS (see the lines above)."
exit 2
EOF
}

# Copies to the VM what the deploy needs: the rollback script, the built
# front end (if it changed) and the changed data files. Nothing live is
# touched yet.
upload_step() {
  local rollback_file entry name
  heading "Copying to the VM"
  if ! vm_run <<<"$(
      remote_var STAMP "$STAMP"
      remote_var LOG_DIR "$VM_LOG_DIR"
      echo 'cd "$HOME" && mkdir -p "deploy-$STAMP" "$LOG_DIR"'
    )"; then
    die "Could not make the folders ~/deploy-$STAMP and ~/$VM_LOG_DIR on the VM. Nothing live was changed."
  fi

  # The rollback script is written to a temporary file the system clears by itself.
  rollback_file="$(mktemp "${TMPDIR:-/tmp}/bcbn-rollback.XXXXXX")"
  make_rollback_script >"$rollback_file"
  say "Rollback script -> ~/$VM_LOG_DIR/$STAMP-rollback.sh"
  copy_to_vm "$rollback_file" "$VM_LOG_DIR/$STAMP-rollback.sh" \
    || die "Could not copy the rollback script to the VM. Nothing live was changed."

  if [ "$FRONT_CHANGED" = 1 ]; then
    say "Built front end -> ~/frontend-dist-$STAMP"
    copy_to_vm "frontend/dist" "frontend-dist-$STAMP" \
      || die "Could not copy the built front end to the VM. Nothing live was changed."
  fi
  for entry in $UPLOADS; do
    name="${entry%%:*}"
    say "$name -> ~/deploy-$STAMP/$name"
    copy_to_vm "$LOCAL_DATA_DIR/$name" "deploy-$STAMP/$name" \
      || die "Could not copy $name to the VM. Nothing live was changed."
  done
}

# ---------------------------------------------------------------------------
# Step 8: the deploy itself, in one ssh session
# ---------------------------------------------------------------------------

# Prints the script that runs on the VM to do the deploy. It checks
# everything first, then: git pull, packages, data files, API restart and
# health check, and only then swaps the front end. If anything goes wrong
# after the first change, it runs the rollback script. Its exit code:
#   0   deployed
#   10  stopped before the site was changed
#   11  something failed, and the deploy was undone (site on the old version)
#   12  something failed, and undoing it had problems too (urgent)
make_deploy_script() {
  remote_var STAMP "$STAMP"
  remote_var CODE_DIR "$VM_CODE_DIR"
  remote_var DATA_DIR "$VM_DATA_DIR"
  remote_var VENV_DIR "$VM_VENV_DIR"
  remote_var WEB_DIR "$VM_WEB_DIR"
  remote_var LOG_DIR "$VM_LOG_DIR"
  remote_var SERVICE "$VM_SERVICE"
  remote_var HEALTH_URL "$VM_HEALTH_URL"
  remote_var HEALTH_WAIT "$HEALTH_WAIT_SECONDS"
  remote_var GIT_REMOTE "$GIT_REMOTE"
  remote_var GIT_BRANCH "$GIT_BRANCH"
  remote_var OLD_COMMIT "$LIVE_COMMIT"
  remote_var NEW_COMMIT "$LOCAL_HEAD"
  remote_var UPLOADS "$UPLOADS"
  remote_var FRONT_CHANGED "$FRONT_CHANGED"
  remote_var REQS_CHANGED "$REQS_CHANGED"
  remote_var RESTART_NEEDED "$RESTART_NEEDED"
  cat <<'EOF'

set -u
# Keep going if the deploying computer's connection drops halfway, rather than stopping
# between two steps; the log file below records what happened.
trap '' HUP PIPE

ROLLBACK="$LOG_DIR/$STAMP-rollback.sh"
LOG_FILE="$LOG_DIR/$STAMP-deploy.log"

# Prints a line of progress, and adds it to this deploy's log on the VM.
say() {
  echo "  [VM] $*"
  echo "$(date -u '+%Y-%m-%d %H:%M:%S UTC')  $*" >>"$HOME/$LOG_FILE" 2>/dev/null
}

# Renames $1 to $2 (with sudo if $3 is "sudo"), refusing to overwrite
# anything already at $2.
move() {
  if [ -e "$2" ]; then say "NOT moving $1: $2 already exists."; return 1; fi
  if [ "${3:-}" = sudo ]; then sudo -n mv "$1" "$2"; else mv "$1" "$2"; fi \
    || { say "Could not move $1 to $2."; return 1; }
}

# Prints a data file name with "_<word>_<stamp>" before its extension.
renamed() { printf '%s_%s_%s.%s' "${1%.*}" "$2" "$STAMP" "${1##*.}"; }

# Says yes when the API answers within HEALTH_WAIT seconds.
api_healthy() {
  local end=$((SECONDS + HEALTH_WAIT))
  while [ "$SECONDS" -lt "$end" ]; do
    if curl -fsS -o /dev/null --max-time 5 "$HEALTH_URL" 2>/dev/null; then return 0; fi
    sleep 1
  done
  return 1
}

# Runs this deploy's rollback script. Returns 11 if it worked, 12 if not.
undo() {
  local rc
  say "Undoing this deploy with ~/$ROLLBACK ..."
  bash "$ROLLBACK" 2>&1 | tee -a "$HOME/$LOG_FILE"
  rc=${PIPESTATUS[0]}
  if [ "$rc" = 0 ]; then return 11; fi
  return 12
}

# Does the deploy, step by step.
deploy_on_vm() {
  local now entry name want got
  cd "$HOME" || return 10
  say "Deploy $STAMP: ${OLD_COMMIT:0:7} -> ${NEW_COMMIT:0:7}"

  # Checks. Nothing has been changed yet.
  if ! sudo -n true 2>/dev/null; then
    say "sudo asks for a password, so the API cannot be restarted or the pages swapped. Nothing was changed."
    return 10
  fi
  now=$(git -C "$CODE_DIR" rev-parse HEAD)
  if [ "$now" != "$OLD_COMMIT" ]; then
    say "The VM's code changed since the plan was made (it is now on ${now:0:7}). Run the deploy again. Nothing was changed."
    return 10
  fi
  if [ -n "$(git -C "$CODE_DIR" status --porcelain --untracked-files=no)" ]; then
    say "Files in ~/$CODE_DIR were changed by hand (see: git status there). Nothing was changed."
    return 10
  fi
  if [ ! -f "$ROLLBACK" ]; then
    say "The rollback script ~/$ROLLBACK is missing, so the deploy could not be undone. Nothing was changed."
    return 10
  fi
  for entry in $UPLOADS; do
    name="${entry%%:*}"; want="${entry#*:}"
    got=$(sha256sum "deploy-$STAMP/$name" 2>/dev/null | cut -c1-64)
    if [ "$got" != "$want" ]; then
      say "The copy of $name in ~/deploy-$STAMP is missing or damaged (its checksum differs). Run the deploy again. Nothing was changed."
      return 10
    fi
  done
  if [ "$FRONT_CHANGED" = 1 ]; then
    if [ ! -f "frontend-dist-$STAMP/index.html" ]; then
      say "The built front end did not arrive (~/frontend-dist-$STAMP/index.html). Nothing was changed."
      return 10
    fi
    if [ -e "${WEB_DIR}_new" ]; then
      say "${WEB_DIR}_new is still there from an earlier deploy that did not finish. Rename it, for example:"
      say "  sudo mv ${WEB_DIR}_new ${WEB_DIR}_new_leftover_$STAMP"
      say "and run the deploy again. Nothing was changed."
      return 10
    fi
  fi
  say "Checks passed."

  # 1. Code.
  if [ "$OLD_COMMIT" != "$NEW_COMMIT" ]; then
    say "Code: git pull --ff-only ..."
    if ! git -C "$CODE_DIR" pull --ff-only --quiet "$GIT_REMOTE" "$GIT_BRANCH"; then
      now=$(git -C "$CODE_DIR" rev-parse HEAD)
      if [ "$now" != "$OLD_COMMIT" ]; then git -C "$CODE_DIR" checkout -q -B "$GIT_BRANCH" "$OLD_COMMIT"; fi
      say "git pull failed (see the message above). The code is still on ${OLD_COMMIT:0:7}; nothing else was changed."
      return 10
    fi
    now=$(git -C "$CODE_DIR" rev-parse HEAD)
    if [ "$now" != "$NEW_COMMIT" ]; then
      git -C "$CODE_DIR" checkout -q -B "$GIT_BRANCH" "$OLD_COMMIT"
      say "After git pull the VM was on ${now:0:7}, not on ${NEW_COMMIT:0:7}, the version being deployed (someone pushed meanwhile?)."
      say "The code was put back on ${OLD_COMMIT:0:7}; nothing else was changed. Run the deploy again."
      return 10
    fi
    say "Code: now on ${NEW_COMMIT:0:7}, the version being deployed."
  fi

  # 2. Python packages.
  if [ "$REQS_CHANGED" = 1 ]; then
    say "Packages: pip install -r backend/requirements-api.txt ..."
    if ! "$VENV_DIR/bin/pip" install --quiet -r "$CODE_DIR/backend/requirements-api.txt"; then
      say "pip install failed (see the message above)."
      undo; return $?
    fi
  fi

  # 3. Data files: keep the old copy, put the new one in.
  for entry in $UPLOADS; do
    name="${entry%%:*}"
    if [ -e "$DATA_DIR/$name" ]; then
      move "$DATA_DIR/$name" "$DATA_DIR/$(renamed "$name" before)" || { undo; return $?; }
      say "Data: old $name kept as $(renamed "$name" before)"
    fi
    if ! cp "deploy-$STAMP/$name" "$DATA_DIR/$name"; then
      say "Could not copy $name into $DATA_DIR."
      undo; return $?
    fi
    say "Data: new $name in place."
  done

  # 4. Restart the API and wait until it answers.
  if [ "$RESTART_NEEDED" = 1 ]; then
    say "API: restarting $SERVICE, then waiting up to $HEALTH_WAIT s for $HEALTH_URL ..."
    if ! sudo -n systemctl restart "$SERVICE"; then
      say "Could not restart $SERVICE."
      undo; return $?
    fi
    if ! api_healthy; then
      say "The API did not answer within $HEALTH_WAIT seconds."
      say "Its log: sudo journalctl -u $SERVICE -n 100 --no-pager"
      undo; return $?
    fi
    say "API: answers. Healthy."
  fi

  # 5. Front end, only now that the API is healthy.
  if [ "$FRONT_CHANGED" = 1 ]; then
    say "Front end: copying to ${WEB_DIR}_new and swapping it in ..."
    if ! sudo -n cp -R "$HOME/frontend-dist-$STAMP" "${WEB_DIR}_new"; then
      say "Could not copy the pages to ${WEB_DIR}_new."
      undo; return $?
    fi
    if [ -e "$WEB_DIR" ]; then
      move "$WEB_DIR" "${WEB_DIR}_before_$STAMP" sudo || { undo; return $?; }
    fi
    move "${WEB_DIR}_new" "$WEB_DIR" sudo || { undo; return $?; }
    say "Front end: swapped (old pages kept as ${WEB_DIR}_before_$STAMP)."
  fi

  say "Deploy finished: the VM is on $(git -C "$CODE_DIR" rev-parse --short HEAD)."
  return 0
}

# The whole script is read before anything runs (it is one function), so
# a dropped connection cannot cut it off halfway through reading.
deploy_on_vm </dev/null
exit $?
EOF
}

# Runs the deploy on the VM and stops with a plain message if it failed.
deploy_step() {
  local rc=0
  heading "Deploying on the VM"
  vm_run <<<"$(make_deploy_script)" || rc=$?
  case "$rc" in
    0) ;;
    10) die "The deploy stopped on the VM before the live site was changed (see the [VM] lines above). The site still runs ${LIVE_COMMIT:0:7}. Copies sent to the VM stay in ~/deploy-$STAMP and ~/frontend-dist-$STAMP." ;;
    11) die "The deploy failed on the VM and was undone (see the [VM] and [rollback] lines above). The site is back on the old version, ${LIVE_COMMIT:0:7}. If the API did not start, read its log: ssh $VM_LOGIN 'sudo journalctl -u $VM_SERVICE -n 100 --no-pager'" ;;
    12) die "URGENT: the deploy failed on the VM, and undoing it had problems too (see the [rollback] lines above). The site may be down. Try the rollback again with: $(rollback_command)   If that does not fix it, follow the manual steps in the deploy guide." ;;
    *) die "The connection to the VM broke during the deploy (code $rc), so this script cannot tell how far it got. Read what happened with: ssh $VM_LOGIN 'cat ~/$VM_LOG_DIR/$STAMP-deploy.log'   To undo: $(rollback_command)" ;;
  esac
}

# ---------------------------------------------------------------------------
# Step 11: the summary
# ---------------------------------------------------------------------------

# Prints what was deployed, how to undo it, and what to check in a browser.
print_summary() {
  local name
  heading "Done"
  say "Live version before:  $(describe_commit "$LIVE_COMMIT")"
  say "Live version now:     $(describe_commit "$LOCAL_HEAD")"
  say ""
  say "What changed:"
  if [ "$FRONT_CHANGED" = 1 ]; then say "  - front end (old pages kept as ${VM_WEB_DIR}_before_$STAMP)"; fi
  if [ "$BACK_CHANGED" = 1 ]; then say "  - back end code"; fi
  if [ "$REQS_CHANGED" = 1 ]; then say "  - Python packages"; fi
  for name in $DATA_REPLACED; do say "  - data file $name (old one kept as $(renamed "$name" before))"; done
  for name in $DATA_ADDED; do say "  - data file $name (new on the VM)"; done
  if [ "$RESTART_NEEDED" = 1 ]; then say "  - the API was restarted and answers"; fi
  if [ "$CODE_CHANGED" = 1 ] && [ "$FRONT_CHANGED" = 0 ] && [ "$BACK_CHANGED" = 0 ] && [ "$REQS_CHANGED" = 0 ] && [ -z "$UPLOADS" ]; then
    say "  - only the VM's copy of the code (docs or pipeline files; nothing the site uses)"
  fi
  say ""
  say "To undo this deploy, run this from this computer:"
  say "  $(rollback_command)"
  say ""
  say "Now check in a browser ($SITE_URL):"
  say "  [ ] Open the site in a private window (so nothing old is cached)."
  say "  [ ] The home page shows; \"Explore species occurrences\" opens the map, with its hexagons."
  say "  [ ] Search for American robin; its card and map appear."
  say "  [ ] Click a hexagon and download its CSV; the file opens."
  say "  [ ] Open the Datasets tab, then open one dataset."
  say "  [ ] Check what this deploy changed (the commits listed in the plan above)."
}

# ---------------------------------------------------------------------------
# The steps, in order
# ---------------------------------------------------------------------------

# Runs the whole deploy: checks, plan, question, tests, build, copy,
# deploy, summary.
main() {
  parse_args "$@"
  check_repo_top
  check_tools
  check_git
  make_stamp
  say "Deploy stamp: $STAMP (Vancouver time)"
  read_local_data
  ask_vm_state
  plan_changes

  if [ "$CODE_CHANGED" = 0 ] && [ -z "$UPLOADS" ] && [ "$DATA_HELD_BACK" = 0 ]; then
    heading "Nothing to deploy"
    say "The VM already runs $(describe_commit "$LIVE_COMMIT"),"
    say "and every data file the API reads is the same as on this computer."
    exit 0
  fi

  print_plan

  if [ -n "$BLOCKERS" ]; then
    say ""
    say "A real deploy cannot go ahead:$BLOCKERS"
    if [ "$DRY_RUN" = 0 ]; then die "Fix the problem above, then run again. Nothing was changed."; fi
  fi
  if [ "$DRY_RUN" = 1 ]; then
    say ""
    say "Dry run: nothing was changed, built or copied."
    exit 0
  fi

  confirm
  run_tests
  build_step
  upload_step
  deploy_step
  print_summary
}

# Run main only when this file is run, not when the tests load it.
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  main "$@"
fi
