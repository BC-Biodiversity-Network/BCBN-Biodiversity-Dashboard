#!/usr/bin/env bash
#
# test_deploy.sh - tests for deploy/deploy.sh. No network: nothing here
# reaches GitHub or the VM.
#
# Run from the top folder of the repo:
#   bash deploy/test_deploy.sh
#
# Needs git 2.32 or newer (for GIT_CONFIG_GLOBAL below) and bash 3.2 or
# newer; works on Mac, Linux and WSL.
#
# Each test builds a small sandbox in the system's temporary folder (which
# the system clears by itself):
#   origin.git   a bare git repo standing in for GitHub
#   mac/         a tiny copy of this repo's layout, standing in for the
#                computer running the deploy (with a fake .venv Python)
#   vm/          a home folder standing in for the VM's: a git clone of
#                origin.git, the data folder, the Python environment's pip
#   www/bcbn     standing in for /var/www/bcbn
#   bin/         fake sudo, systemctl, curl, node and npm, plus ssh and
#                scp that only record that they were called (they must
#                never be), and sha256sum if the system has none
# It loads deploy.sh, swaps the functions that reach GitHub or the VM
# (fetch_origin, vm_run, copy_to_vm) and the slow local ones (tests,
# build) for fakes, and runs it. The scripts deploy.sh sends to the VM
# run for real, in the fake VM home folder, so the checks, the swaps and
# the rollback are the real ones.

set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
DEPLOY="$HERE/deploy.sh"
REPO_TOP="$(cd "$HERE/.." && pwd)"
STAMP_FIXED="2026-12-14_1200"
CODE="BCBN-Biodiversity-Dashboard"
PASSED=0
FAILED=0
TEST_FAILED=0
S=""
RC=0

# Keep git away from the user's own settings, and give commits a name.
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME="Deploy test" GIT_AUTHOR_EMAIL="test@example.invalid"
export GIT_COMMITTER_NAME="Deploy test" GIT_COMMITTER_EMAIL="test@example.invalid"

# ---------------------------------------------------------------------------
# Checking results
# ---------------------------------------------------------------------------

# Prints the sha256 checksum of a file, with sha256sum where the system has
# it (Linux, WSL) and shasum -a 256 where it does not (older Macs).
sum256() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -c1-64
  else
    shasum -a 256 "$1" | cut -c1-64
  fi
}

# Records one passed check.
ok() {
  PASSED=$((PASSED + 1))
  printf '    ok    %s\n' "$1"
}

# Records one failed check.
bad() {
  FAILED=$((FAILED + 1))
  TEST_FAILED=1
  printf '    FAIL  %s\n' "$1"
}

# Runs a check ($2 onwards) and records it under a description ($1).
expect() {
  local description="$1"
  shift
  if "$@"; then ok "$description"; else bad "$description"; fi
}

# Says yes if the deploy's output contains the text.
out_has() { grep -qF -- "$1" "$S/out"; }
# Says yes if the deploy's output does not contain the text.
out_lacks() { ! grep -qF -- "$1" "$S/out"; }
# Says yes if the record of fake calls contains the text.
did() { grep -qF -- "$1" "$S/events"; }
# Says yes if the record of fake calls does not contain the text.
did_not() { ! grep -qF -- "$1" "$S/events"; }
# Says yes if exactly $2 lines of the record of fake calls start with the
# text (so "systemctl restart" does not also count the "sudo systemctl
# restart" line before it).
did_times() { [ "$(awk -v t="$1" 'index($0, t) == 1 { n++ } END { print n + 0 }' "$S/events")" = "$2" ]; }
# Says yes if a file holds exactly the given text.
file_is() { [ "$(cat "$1" 2>/dev/null)" = "$2" ]; }
# Says yes if two values are the same.
same() { [ "$1" = "$2" ]; }
# Says yes if the exit code of the last deploy was the given one.
rc_is() { [ "$RC" = "$1" ]; }
# Prints the commit the fake VM's code is on.
vm_head() { git -C "$S/vm/$CODE" rev-parse HEAD; }
# Prints the branch the fake VM's code is on.
vm_branch() { git -C "$S/vm/$CODE" symbolic-ref --short -q HEAD || echo detached; }
# Prints the commit the fake Mac is on.
mac_head() { git -C "$S/mac" rev-parse HEAD; }
# Says yes if nothing in the fake VM or fake web folder differs from the
# snapshot taken at the start of the test.
vm_unchanged() { [ "$(snapshot)" = "$SNAPSHOT" ]; }

# Prints every file and folder in the fake VM and web folder, with each
# file's checksum, and the VM's code version: two equal snapshots mean
# nothing there was changed.
snapshot() {
  (cd "$S" && find vm www -name .git -prune -o -print | sort | while read -r path; do
    if [ -f "$path" ]; then echo "$path $(sum256 "$path")"; else echo "$path"; fi
  done)
  vm_head
}

# Starts a test: prints its name and builds a fresh sandbox.
start_test() {
  TEST_FAILED=0
  printf '\n%s\n' "$1"
  make_sandbox
}

# Ends a test: if a check failed, prints the deploy's output to help.
end_test() {
  if [ "$TEST_FAILED" = 1 ]; then
    printf '    --- deploy output (%s) ---\n' "$S/out"
    sed 's/^/    | /' "$S/out"
    printf '    --- fake calls ---\n'
    sed 's/^/    | /' "$S/events"
  fi
}

# ---------------------------------------------------------------------------
# The sandbox
# ---------------------------------------------------------------------------

# Writes an executable file ($1) with the given text ($2).
write_tool() {
  printf '%s\n' "$2" >"$1"
  chmod +x "$1"
}

# Makes a new git repo in folder $1 (a bare one if $2 is --bare) whose
# first branch is main. "git init -b main" would be shorter, but git
# older than 2.28 does not have -b.
init_main_repo() {
  mkdir -p "$1"
  git init -q ${2:+"$2"} "$1" && git -C "$1" symbolic-ref HEAD refs/heads/main
}

# Builds a fresh sandbox (see the top of this file). The Mac and the VM
# start on the same commit, with the same data files.
make_sandbox() {
  S="$(mktemp -d "${TMPDIR:-/tmp}/bcbn-deploy-test.XXXXXX")"
  S="$(cd "$S" && pwd -P)"
  export FAKE_EVENTS="$S/events"
  : >"$FAKE_EVENTS"
  : >"$S/out"
  unset FAKE_BAD_COMMIT FAKE_SUDO_PASSWORD FAKE_TESTS_FAIL FAKE_CORRUPT_COPY \
    FAKE_NODE_VERSION FAKE_PYTHON_OLD FAKE_PYTHON_NO_PACKAGES FAKE_VM_DOWN \
    FAKE_VITE_API_BASE RUN_SUBDIR
  mkdir -p "$S/bin" "$S/vm/bcbn-venv/bin" "$S/www/bcbn" "$S/mac/.venv/bin"

  write_tool "$S/bin/sudo" '#!/bin/bash
# Fake sudo: runs the command, or refuses as if it wanted a password.
if [ "${FAKE_SUDO_PASSWORD:-0}" = 1 ]; then echo "sudo: a password is required" >&2; exit 1; fi
if [ "$1" = "-n" ]; then shift; fi
echo "sudo $*" >>"$FAKE_EVENTS"
"$@"'
  write_tool "$S/bin/systemctl" '#!/bin/bash
# Fake systemctl: only records the call.
echo "systemctl $*" >>"$FAKE_EVENTS"'
  write_tool "$S/bin/curl" '#!/bin/bash
# Fake health check: the API is healthy unless the VM code is on FAKE_BAD_COMMIT.
head=$(git -C "$HOME/BCBN-Biodiversity-Dashboard" rev-parse HEAD)
if [ -n "${FAKE_BAD_COMMIT:-}" ] && [ "$head" = "$FAKE_BAD_COMMIT" ]; then echo "health failed" >>"$FAKE_EVENTS"; exit 7; fi
echo "health ok" >>"$FAKE_EVENTS"'
  write_tool "$S/bin/ssh" '#!/bin/bash
echo "REAL NETWORK CALL: ssh $*" >>"$FAKE_EVENTS"; exit 99'
  write_tool "$S/bin/scp" '#!/bin/bash
echo "REAL NETWORK CALL: scp $*" >>"$FAKE_EVENTS"; exit 99'
  if ! command -v sha256sum >/dev/null 2>&1; then
    write_tool "$S/bin/sha256sum" '#!/bin/bash
# Fake sha256sum for systems without one (older Macs): the scripts sent to
# the VM use sha256sum, as Ubuntu has it.
shasum -a 256 "$@"'
  fi
  write_tool "$S/bin/node" '#!/bin/bash
# Fake node: only says its version (FAKE_NODE_VERSION, or one that is new enough).
echo "${FAKE_NODE_VERSION:-v22.12.0}"'
  write_tool "$S/bin/npm" '#!/bin/bash
# Fake npm: only records the call (the tests replace npm test and npm run build).
echo "npm $*" >>"$FAKE_EVENTS"'
  write_tool "$S/mac/.venv/bin/python" '#!/bin/bash
# Fake .venv Python for the tool check: answers the version check (fails
# if FAKE_PYTHON_OLD=1) and the pytest and duckdb import check (fails if
# FAKE_PYTHON_NO_PACKAGES=1).
case "$*" in
  *version_info*) [ "${FAKE_PYTHON_OLD:-0}" = 0 ] ;;
  *import*) [ "${FAKE_PYTHON_NO_PACKAGES:-0}" = 0 ] ;;
  *) echo "fake python cannot run: $*" >&2; exit 1 ;;
esac'
  write_tool "$S/vm/bcbn-venv/bin/pip" '#!/bin/bash
# Fake pip: only records the call.
echo "pip $*" >>"$FAKE_EVENTS"'

  init_main_repo "$S/origin.git" --bare
  init_main_repo "$S/mac"
  (
    cd "$S/mac" || exit 1
    mkdir -p frontend/src frontend/node_modules backend/api backend/shared backend/pipeline backend/data/api
    printf 'data/\ndist/\nnode_modules/\n.venv/\n' >.gitignore
    echo "readme v1" >README.md
    echo '{"name": "frontend"}' >frontend/package.json
    echo "app v1" >frontend/src/app.js
    echo "main v1" >backend/api/main.py
    echo "util v1" >backend/shared/util.py
    echo "fastapi==1.0" >backend/requirements-api.txt
    echo "pipeline v1" >backend/pipeline/build.py
    git add -A
    git commit -q -m "First version"
    git remote add origin "$S/origin.git"
    git push -q -u origin main 2>/dev/null
    echo "hex v1" >backend/data/api/species_hex.parquet
    echo "download v1" >backend/data/api/download_info.json
    echo "reserves v1" >backend/data/api/reserves_info.json
    echo "cells v1" >backend/data/api/reserve_cells.parquet
  )
  git clone -q "$S/origin.git" "$S/vm/$CODE"
  mkdir -p "$S/vm/$CODE/backend/data/api"
  cp "$S/mac/backend/data/api/"* "$S/vm/$CODE/backend/data/api/"
  echo "old page" >"$S/www/bcbn/index.html"
  OLD="$(mac_head)"
  SNAPSHOT="$(snapshot)"
}

# Makes a commit on the fake Mac that adds a line to a file, and pushes it.
commit_change() {
  (cd "$S/mac" && echo "$2" >>"$1" && git commit -q -am "$3" && git push -q origin main 2>/dev/null)
  NEW="$(mac_head)"
}

# Runs deploy.sh on the fake computer with the given options, with the
# fakes in place, from the top of its repo (or from RUN_SUBDIR inside it).
# Standard input is passed on (the answer to "Type yes"). Output goes to
# $S/out, the exit code to RC.
run_deploy() {
  (
    cd "$S/mac/${RUN_SUBDIR:-}" || exit 99
    export PATH="$S/bin:$PATH"
    unset VITE_API_BASE
    if [ -n "${FAKE_VITE_API_BASE:-}" ]; then export VITE_API_BASE="$FAKE_VITE_API_BASE"; fi
    # shellcheck source=deploy/deploy.sh
    source "$DEPLOY"
    VM_WEB_DIR="$S/www/bcbn"
    HEALTH_WAIT_SECONDS=2
    make_stamp() { STAMP="$STAMP_FIXED"; }
    fetch_origin() { echo "fetch_origin" >>"$FAKE_EVENTS"; git fetch --quiet origin main; }
    vm_run() {
      echo "vm_run" >>"$FAKE_EVENTS"
      if [ "${FAKE_VM_DOWN:-0}" = 1 ]; then cat >/dev/null; return 255; fi
      HOME="$S/vm" bash -s
    }
    copy_to_vm() {
      echo "copy_to_vm $2" >>"$FAKE_EVENTS"
      if [ -e "$S/vm/$2" ]; then echo "fake copy: $2 already exists" >&2; return 1; fi
      cp -R "$1" "$S/vm/$2" || return 1
      if [ "${FAKE_CORRUPT_COPY:-0}" = 1 ] && [ "${2#deploy-}" != "$2" ]; then echo "damaged" >>"$S/vm/$2"; fi
    }
    list_api_data_files() {
      printf 'required species_hex.parquet\nrequired download_info.json\noptional reserves_info.json\noptional reserve_cells.parquet\n'
    }
    run_backend_tests() { echo "backend_tests" >>"$FAKE_EVENTS"; [ "${FAKE_TESTS_FAIL:-0}" = 0 ]; }
    run_frontend_tests() { echo "frontend_tests" >>"$FAKE_EVENTS"; }
    build_frontend() { echo "build_frontend" >>"$FAKE_EVENTS"; mkdir -p frontend/dist && echo "new page" >frontend/dist/index.html; }
    main "$@"
  ) >"$S/out" 2>&1
  RC=$?
}

# Runs this deploy's rollback script in the fake VM, as the Mac's
# rollback command would. Output goes to $S/rollback_out, exit code to RC.
run_rollback() {
  (export PATH="$S/bin:$PATH" HOME="$S/vm" && cd "$S/vm" && bash "deploy-logs/$STAMP_FIXED-rollback.sh") >"$S/rollback_out" 2>&1
  RC=$?
}

# Checks that the deploy reached neither GitHub's real servers nor the VM.
no_network() {
  expect "no real ssh or scp was run" did_not "REAL NETWORK CALL"
}

# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------

test_static_checks() {
  printf '\nStatic checks\n'
  expect "bash -n deploy.sh (syntax)" bash -n "$DEPLOY"
  expect "bash -n test_deploy.sh (syntax)" bash -n "$HERE/test_deploy.sh"
  expect "deploy.sh never runs rm" bash -c "! grep -nE '(^|[^A-Za-z_-])rm( |\$)' '$DEPLOY'"
  if command -v shellcheck >/dev/null 2>&1; then
    expect "shellcheck deploy.sh" shellcheck -x "$DEPLOY"
  else
    printf '    skip  shellcheck is not installed\n'
  fi
}

test_real_data_list() {
  local list
  printf '\nThe data file list comes from the API code (real repo, no network)\n'
  if [ ! -f "$REPO_TOP/.venv/bin/python" ] && [ ! -f "$REPO_TOP/.venv/Scripts/python.exe" ]; then
    printf '    skip  no Python environment in %s/.venv\n' "$REPO_TOP"
    return
  fi
  list="$(cd "$REPO_TOP" && bash -c 'source deploy/deploy.sh && find_local_python && list_api_data_files')"
  expect "8 required files" same "$(printf '%s\n' "$list" | grep -c '^required ')" 8
  expect "3 optional reserve files" same "$(printf '%s\n' "$list" | grep -c '^optional ')" 3
  expect "includes species_hex.parquet" bash -c "printf '%s\n' \"\$1\" | grep -qx 'required species_hex.parquet'" _ "$list"
  expect "includes download_info.json and datasets_info.json" bash -c "printf '%s\n' \"\$1\" | grep -q 'required download_info.json' && printf '%s\n' \"\$1\" | grep -q 'required datasets_info.json'" _ "$list"
  expect "includes reserves_outlines.geojson as optional" bash -c "printf '%s\n' \"\$1\" | grep -qx 'optional reserves_outlines.geojson'" _ "$list"
  expect "no backup (_before_) names" bash -c "! printf '%s\n' \"\$1\" | grep -q _before_" _ "$list"
}

test_front_end_only() {
  start_test "Front end only: build, swap pages, no restart; then the rollback script"
  commit_change frontend/src/app.js "app v2" "Change the map colours"
  run_deploy <<<"yes"
  expect "exit code 0" rc_is 0
  expect "plan: front end changed" out_has "Front end:        CHANGED"
  expect "plan: back end no change" out_has "Back end code:    no change"
  expect "plan: data no change" out_has "Data files:       no change"
  expect "plan: no restart" out_has "API restart:      no"
  expect "plan lists the commit" out_has "Change the map colours"
  expect "tests ran" did "backend_tests"
  expect "front end built" did "build_frontend"
  expect "API not restarted" did_not "systemctl restart"
  expect "new pages live" file_is "$S/www/bcbn/index.html" "new page"
  expect "old pages kept as bcbn_before_STAMP" file_is "$S/www/bcbn_before_$STAMP_FIXED/index.html" "old page"
  expect "no bcbn_new left" bash -c "[ ! -e '$S/www/bcbn_new' ]"
  expect "VM code on the Mac's version" same "$(vm_head)" "$NEW"
  expect "rollback script written" bash -c "[ -f '$S/vm/deploy-logs/$STAMP_FIXED-rollback.sh' ]"
  expect "summary prints the rollback command" out_has "ssh ubuntu@199.241.167.109 'bash ~/deploy-logs/$STAMP_FIXED-rollback.sh'"
  expect "summary has the browser checklist" out_has "American robin"
  expect "checklist names the https site address" out_has "Now check in a browser (https://dashboard.bcbiodiversitynetwork.ca):"
  expect "checklist does not send people to the bare IP" out_lacks "http://199.241.167.109"
  no_network

  run_rollback
  expect "rollback: exit code 0" rc_is 0
  expect "rollback: old pages back" file_is "$S/www/bcbn/index.html" "old page"
  expect "rollback: this deploy's pages kept" file_is "$S/www/bcbn_rolled_back_$STAMP_FIXED/index.html" "new page"
  expect "rollback: code back on the old version" same "$(vm_head)" "$OLD"
  expect "rollback: VM still on branch main" same "$(vm_branch)" "main"
  end_test
}

test_back_end_only() {
  start_test "Back end only: pull, restart, health check; no build, no page swap"
  commit_change backend/api/main.py "main v2" "Fix the species search"
  run_deploy <<<"yes"
  expect "exit code 0" rc_is 0
  expect "plan: back end changed" out_has "Back end code:    CHANGED"
  expect "plan: front end no change" out_has "Front end:        no change"
  expect "plan: restart" out_has "API restart:      YES"
  expect "API restarted once" did_times "systemctl restart bcbn-api" 1
  expect "health checked" did "health ok"
  expect "front end not built" did_not "build_frontend"
  expect "pages not touched" file_is "$S/www/bcbn/index.html" "old page"
  expect "no bcbn_before folder" bash -c "[ ! -e '$S/www/bcbn_before_$STAMP_FIXED' ]"
  expect "packages not installed" did_not "pip install"
  expect "VM code on the Mac's version" same "$(vm_head)" "$NEW"
  no_network
  end_test
}

test_shared_counts_as_back_end() {
  start_test "A change in backend/shared counts as back end (dry run)"
  commit_change backend/shared/util.py "util v2" "Change image credits"
  run_deploy --dry-run </dev/null
  expect "plan: back end changed" out_has "Back end code:    CHANGED"
  expect "plan: restart" out_has "API restart:      YES"
  end_test
}

test_data_only() {
  start_test "Data only, with --with-data: copy, keep old copies, restart; then the rollback script"
  echo "hex v2" >"$S/mac/backend/data/api/species_hex.parquet"
  mv "$S/vm/$CODE/backend/data/api/reserves_info.json" "$S/vm/reserves_info.json.aside"
  SNAPSHOT="$(snapshot)"
  run_deploy --with-data <<<"yes"
  local data="$S/vm/$CODE/backend/data/api"
  expect "exit code 0" rc_is 0
  expect "plan: code no change" out_has "Code on the VM:   no change"
  expect "plan: species_hex differs" out_has "species_hex.parquet (different on the VM"
  expect "plan: reserves_info missing on VM" out_has "reserves_info.json (missing on the VM; added)"
  expect "plan: data will be deployed" out_has "Data files:       CHANGED, WILL BE DEPLOYED (--with-data)"
  expect "plan: unchanged reserve_cells not listed" out_lacks "reserve_cells.parquet ("
  expect "plan: download_info not listed" out_lacks "download_info.json (different"
  expect "plan: restart" out_has "API restart:      YES"
  expect "new species_hex in place" file_is "$data/species_hex.parquet" "hex v2"
  expect "old one kept as species_hex_before_STAMP.parquet" file_is "$data/species_hex_before_$STAMP_FIXED.parquet" "hex v1"
  expect "reserves_info.json added" file_is "$data/reserves_info.json" "reserves v1"
  expect "unchanged file not copied" bash -c "[ ! -e '$S/vm/deploy-$STAMP_FIXED/download_info.json' ] && [ ! -e '$data/download_info_before_$STAMP_FIXED.json' ]"
  expect "copy kept in ~/deploy-STAMP" file_is "$S/vm/deploy-$STAMP_FIXED/species_hex.parquet" "hex v2"
  expect "API restarted once" did_times "systemctl restart bcbn-api" 1
  expect "front end not built" did_not "build_frontend"
  no_network

  run_rollback
  expect "rollback: exit code 0" rc_is 0
  expect "rollback: old species_hex back" file_is "$data/species_hex.parquet" "hex v1"
  expect "rollback: new one kept" file_is "$data/species_hex_rolled_back_$STAMP_FIXED.parquet" "hex v2"
  expect "rollback: added file set aside" bash -c "[ ! -e '$data/reserves_info.json' ] && [ -f '$data/reserves_info_rolled_back_$STAMP_FIXED.json' ]"
  expect "rollback: API restarted again" did_times "systemctl restart bcbn-api" 2
  end_test
}

test_requirements_changed() {
  start_test "Requirements changed: pip install, then restart"
  commit_change backend/requirements-api.txt "duckdb==1.0" "Add duckdb"
  run_deploy <<<"yes"
  expect "exit code 0" rc_is 0
  expect "plan: packages changed" out_has "Python packages:  CHANGED"
  expect "plan: restart" out_has "API restart:      YES (because of: Python packages)"
  expect "pip install -r requirements-api.txt" did "pip install --quiet -r $CODE/backend/requirements-api.txt"
  expect "API restarted once" did_times "systemctl restart bcbn-api" 1
  no_network
  end_test
}

test_docs_only() {
  start_test "Only docs changed: code updated, nothing built or restarted"
  commit_change README.md "readme v2" "Update the README"
  run_deploy <<<"yes"
  expect "exit code 0" rc_is 0
  expect "plan says nothing the site uses changed" out_has "Only files the site does not use changed"
  expect "VM code on the Mac's version" same "$(vm_head)" "$NEW"
  expect "API not restarted" did_not "systemctl restart"
  expect "front end not built" did_not "build_frontend"
  end_test
}

test_nothing_changed() {
  start_test "Nothing changed: says so and stops"
  run_deploy </dev/null
  expect "exit code 0" rc_is 0
  expect "says nothing to deploy" out_has "Nothing to deploy"
  expect "no tests run" did_not "backend_tests"
  expect "nothing copied" did_not "copy_to_vm"
  expect "VM unchanged" vm_unchanged
  no_network
  end_test
}

test_dry_run() {
  start_test "--dry-run: shows the full plan, changes nothing"
  commit_change frontend/src/app.js "app v2" "Change the legend"
  commit_change backend/api/main.py "main v2" "Change the API"
  echo "hex v2" >"$S/mac/backend/data/api/species_hex.parquet"
  run_deploy --dry-run --with-data </dev/null
  expect "exit code 0" rc_is 0
  expect "plan: front end changed" out_has "Front end:        CHANGED"
  expect "plan: back end changed" out_has "Back end code:    CHANGED"
  expect "plan: data changed" out_has "species_hex.parquet (different on the VM"
  expect "plan lists both commits" bash -c "grep -qF 'Change the legend' '$S/out' && grep -qF 'Change the API' '$S/out'"
  expect "says dry run" out_has "Dry run: nothing was changed"
  expect "did not ask" out_lacks "Type yes"
  expect "VM asked once, read-only" did_times "vm_run" 1
  expect "nothing copied" did_not "copy_to_vm"
  expect "no tests, no build" bash -c "! grep -qE 'backend_tests|build_frontend' '$S/events'"
  expect "no restart" did_not "systemctl"
  expect "VM unchanged" vm_unchanged
  no_network
  end_test
}

test_failed_health_check_rolls_back() {
  start_test "Failed health check: everything is put back, pages never swapped"
  commit_change frontend/src/app.js "app v2" "Change the map"
  commit_change backend/api/main.py "main v2 (broken)" "Break the API"
  commit_change backend/requirements-api.txt "duckdb==1.0" "Add duckdb"
  echo "hex v2" >"$S/mac/backend/data/api/species_hex.parquet"
  export FAKE_BAD_COMMIT="$NEW"
  run_deploy --with-data <<<"yes"
  local data="$S/vm/$CODE/backend/data/api"
  expect "exit code not 0" bash -c "[ '$RC' != 0 ]"
  expect "says the API did not answer" out_has "The API did not answer within 2 seconds"
  expect "says the site is back on the old version" out_has "The site is back on the old version, ${OLD:0:7}"
  expect "VM code back on the old version" same "$(vm_head)" "$OLD"
  expect "VM still on branch main" same "$(vm_branch)" "main"
  expect "old data file back" file_is "$data/species_hex.parquet" "hex v1"
  expect "new data file kept aside" file_is "$data/species_hex_rolled_back_$STAMP_FIXED.parquet" "hex v2"
  expect "pages never swapped" file_is "$S/www/bcbn/index.html" "old page"
  expect "no bcbn_before or bcbn_new" bash -c "[ ! -e '$S/www/bcbn_before_$STAMP_FIXED' ] && [ ! -e '$S/www/bcbn_new' ]"
  expect "restarted twice (deploy, then rollback)" did_times "systemctl restart bcbn-api" 2
  expect "old packages installed again" did_times "pip install" 2
  expect "health checked again after the rollback" did "health ok"
  expect "deploy log on the VM" bash -c "grep -q 'did not answer' '$S/vm/deploy-logs/$STAMP_FIXED-deploy.log'"
  no_network

  SNAPSHOT="$(snapshot)"
  run_rollback
  expect "running the rollback script again is safe (exit 0)" rc_is 0
  expect "... and changes no files" vm_unchanged
  end_test
}

test_not_clean() {
  start_test "Stops when the working tree is not clean"
  echo "edited" >>"$S/mac/README.md"
  run_deploy <<<"yes"
  expect "exit code 1" rc_is 1
  expect "says not clean" out_has "The working tree is not clean"
  expect "names the file" out_has "README.md"
  expect "VM never asked" did_not "vm_run"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_not_on_main() {
  start_test "Stops when not on main"
  git -C "$S/mac" checkout -q -b try-something
  run_deploy <<<"yes"
  expect "exit code 1" rc_is 1
  expect "says the branch" out_has "You are on branch 'try-something', not main"
  expect "VM never asked" did_not "vm_run"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_not_pushed() {
  start_test "Stops when main has commits not on GitHub"
  (cd "$S/mac" && echo "app v2" >>frontend/src/app.js && git commit -q -am "Not pushed yet")
  run_deploy <<<"yes"
  expect "exit code 1" rc_is 1
  expect "says to push" out_has "not on GitHub yet. Push them first"
  expect "VM never asked" did_not "vm_run"
  end_test
}

test_answer_no() {
  start_test "Anything but yes stops before any change"
  commit_change frontend/src/app.js "app v2" "Change the map"
  run_deploy <<<"no"
  expect "exit code 0" rc_is 0
  expect "says stopped" out_has "Stopped. Nothing was changed."
  expect "no tests, no build, no copy" bash -c "! grep -qE 'backend_tests|build_frontend|copy_to_vm' '$S/events'"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_tests_fail() {
  start_test "Failing tests stop the deploy before anything is copied"
  commit_change frontend/src/app.js "app v2" "Change the map"
  export FAKE_TESTS_FAIL=1
  run_deploy <<<"yes"
  expect "exit code 1" rc_is 1
  expect "says the tests failed" out_has "The back-end tests failed"
  expect "nothing built or copied" bash -c "! grep -qE 'build_frontend|copy_to_vm' '$S/events'"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_skip_tests() {
  start_test "--skip-tests deploys without running the tests"
  commit_change frontend/src/app.js "app v2" "Change the map"
  run_deploy --skip-tests <<<"yes"
  expect "exit code 0" rc_is 0
  expect "plan says tests skipped" out_has "Tests:            SKIPPED (--skip-tests)"
  expect "no tests run" bash -c "! grep -qE 'backend_tests|frontend_tests' '$S/events'"
  expect "new pages live" file_is "$S/www/bcbn/index.html" "new page"
  end_test
}

test_sudo_password() {
  start_test "sudo wanting a password: dry run warns, real run stops before any change"
  commit_change backend/api/main.py "main v2" "Change the API"
  export FAKE_SUDO_PASSWORD=1
  run_deploy --dry-run </dev/null
  expect "dry run: exit code 0" rc_is 0
  expect "dry run: warns about sudo" out_has "sudo on the VM asks for a password"
  run_deploy <<<"yes"
  expect "real run: exit code 1" rc_is 1
  expect "real run: explains" out_has "sudo on the VM asks for a password"
  expect "real run: did not ask yes" out_lacks "Type yes"
  expect "nothing copied" did_not "copy_to_vm"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_damaged_copy() {
  start_test "A damaged data copy is caught on the VM before any change"
  echo "hex v2" >"$S/mac/backend/data/api/species_hex.parquet"
  export FAKE_CORRUPT_COPY=1
  run_deploy --skip-tests --with-data <<<"yes"
  local data="$S/vm/$CODE/backend/data/api"
  expect "exit code 1" rc_is 1
  expect "says missing or damaged" out_has "is missing or damaged"
  expect "says the site was not changed" out_has "before the live site was changed"
  expect "live data file untouched" file_is "$data/species_hex.parquet" "hex v1"
  expect "no backup made" bash -c "[ ! -e '$data/species_hex_before_$STAMP_FIXED.parquet' ]"
  expect "API not restarted" did_not "systemctl restart"
  end_test
}

test_vm_not_on_main() {
  start_test "Stops when the VM's code is not on main (left by a hand-made rollback)"
  commit_change backend/api/main.py "main v2" "Change the API"
  git -C "$S/vm/$CODE" checkout -q --detach
  SNAPSHOT="$(snapshot)"
  run_deploy --dry-run </dev/null
  expect "exit code 1" rc_is 1
  expect "explains and gives the fix" out_has "git checkout -B main"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_stamp_taken() {
  start_test "Stops when this minute's stamp is already used on the VM"
  commit_change backend/api/main.py "main v2" "Change the API"
  mkdir -p "$S/vm/deploy-$STAMP_FIXED"
  SNAPSHOT="$(snapshot)"
  run_deploy <<<"yes"
  expect "exit code 1" rc_is 1
  expect "says to wait a minute" out_has "Wait one minute and run again"
  expect "nothing copied" did_not "copy_to_vm"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_data_differs_without_with_data() {
  local message="Your local data is different from the live data. If you meant to update the data, run again with --with-data. Otherwise copy the live data first:"
  start_test "Data differs but no --with-data: dry run shows the plan and the blocker; real run stops, nothing copied"
  echo "hex v2" >"$S/mac/backend/data/api/species_hex.parquet"
  mv "$S/vm/$CODE/backend/data/api/reserves_info.json" "$S/vm/reserves_info.json.aside"
  SNAPSHOT="$(snapshot)"

  run_deploy --dry-run </dev/null
  expect "dry run: exit code 0" rc_is 0
  expect "dry run: not 'Nothing to deploy'" out_lacks "Nothing to deploy"
  expect "dry run: plan says data not deployed" out_has "Data files:       NOT DEPLOYED (no --with-data), but these differ from the live data:"
  expect "dry run: names the different file" out_has "species_hex.parquet (different on the VM)"
  expect "dry run: names the file missing on the VM" out_has "reserves_info.json (missing on the VM)"
  expect "dry run: no restart for data" out_has "API restart:      no"
  expect "dry run: blocker message" out_has "$message"
  expect "dry run: copy command for every data file" out_has "mkdir -p backend/data/api && scp ubuntu@199.241.167.109:$CODE/backend/data/api/species_hex.parquet ubuntu@199.241.167.109:$CODE/backend/data/api/download_info.json ubuntu@199.241.167.109:$CODE/backend/data/api/reserves_info.json ubuntu@199.241.167.109:$CODE/backend/data/api/reserve_cells.parquet backend/data/api/"
  expect "dry run: blocker comes after the plan" bash -c "[ \"\$(grep -n 'API restart:' '$S/out' | cut -d: -f1)\" -lt \"\$(grep -nF 'Your local data is different' '$S/out' | cut -d: -f1)\" ]"
  expect "dry run: says dry run" out_has "Dry run: nothing was changed"

  run_deploy <<<"yes"
  expect "real run: exit code 1" rc_is 1
  expect "real run: blocker message" out_has "$message"
  expect "real run: did not ask yes" out_lacks "Type yes"
  expect "real run: no tests, no build" bash -c "! grep -qE 'backend_tests|build_frontend' '$S/events'"
  expect "real run: nothing copied" did_not "copy_to_vm"
  expect "real run: no restart" did_not "systemctl"
  expect "VM unchanged" vm_unchanged
  no_network
  end_test
}

test_data_differs_with_code_change() {
  start_test "Code changed and data differs, no --with-data: still blocked"
  commit_change backend/api/main.py "main v2" "Change the API"
  echo "hex v2" >"$S/mac/backend/data/api/species_hex.parquet"
  run_deploy <<<"yes"
  expect "exit code 1" rc_is 1
  expect "plan: restart only for the back end" out_has "API restart:      YES (because of: back end code)"
  expect "blocker message" out_has "Your local data is different from the live data."
  expect "nothing copied" did_not "copy_to_vm"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_empty_data() {
  start_test "No local data at all: lists every file, prints the copy command, stops before the VM"
  mv "$S/mac/backend/data/api" "$S/data_aside"
  run_deploy --dry-run </dev/null
  expect "exit code 1" rc_is 1
  expect "says not complete" out_has "The data files on this computer are not complete:"
  expect "lists species_hex (required)" out_has "backend/data/api/species_hex.parquet is missing (the API needs it)"
  expect "lists download_info (required)" out_has "backend/data/api/download_info.json is missing (the API needs it)"
  expect "lists reserves_info (optional)" out_has "backend/data/api/reserves_info.json is missing (optional for the API"
  expect "lists reserve_cells (optional)" out_has "backend/data/api/reserve_cells.parquet is missing (optional for the API"
  expect "prints the copy command" out_has "  mkdir -p backend/data/api && scp ubuntu@199.241.167.109:$CODE/backend/data/api/species_hex.parquet "
  expect "VM never asked" did_not "vm_run"
  expect "VM unchanged" vm_unchanged
  end_test
}

test_incomplete_data() {
  start_test "Some local data missing: lists only those, all at once"
  mv "$S/mac/backend/data/api/download_info.json" "$S/aside1"
  mv "$S/mac/backend/data/api/reserve_cells.parquet" "$S/aside2"
  run_deploy --dry-run </dev/null
  expect "exit code 1" rc_is 1
  expect "lists the missing required file" out_has "download_info.json is missing (the API needs it)"
  expect "lists the missing optional file" out_has "reserve_cells.parquet is missing (optional for the API"
  expect "does not list a file that is there" out_lacks "species_hex.parquet is missing"
  expect "prints the copy command" out_has "Copy the live data from the VM with this one line"
  expect "VM never asked" did_not "vm_run"
  end_test
}

test_zero_byte_data() {
  start_test "A 0-byte local data file is a problem, listed with any others"
  : >"$S/mac/backend/data/api/species_hex.parquet"
  mv "$S/mac/backend/data/api/reserves_info.json" "$S/aside"
  run_deploy --dry-run --with-data </dev/null
  expect "exit code 1" rc_is 1
  expect "says the file is empty" out_has "backend/data/api/species_hex.parquet is empty (0 bytes)"
  expect "also lists the missing file" out_has "reserves_info.json is missing"
  expect "VM never asked" did_not "vm_run"
  expect "nothing copied" did_not "copy_to_vm"
  end_test
}

test_tool_check() {
  local version
  start_test "Tool check: lists every problem at once, even on a dry run, before GitHub or the VM"
  rm "$S/mac/.venv/bin/python"
  rmdir "$S/mac/frontend/node_modules"
  echo "VITE_API_BASE=https://example.invalid/api" >"$S/mac/frontend/.env.local"
  export FAKE_NODE_VERSION="v18.20.4" FAKE_VITE_API_BASE="https://example.invalid/api"
  run_deploy --dry-run </dev/null
  expect "exit code 1" rc_is 1
  expect "no .venv Python" out_has "No Python environment in .venv. Make one with Python 3.11 or newer: python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt"
  expect "node too old" out_has "node is v18.20.4, but the front end needs 20.19+ or 22.12+."
  expect "node_modules missing" out_has "frontend/node_modules is missing. Install the front end's packages with: (cd frontend && npm ci)"
  expect "VITE_API_BASE set" out_has "VITE_API_BASE is set in this terminal"
  expect "frontend/.env.local found" out_has "frontend/.env.local exists"
  expect "points to the README" out_has "'First time on a new computer', deploy/README.md"
  expect "GitHub never asked" did_not "fetch_origin"
  expect "VM never asked" did_not "vm_run"
  end_test

  start_test "Tool check: Python too old"
  export FAKE_PYTHON_OLD=1
  run_deploy --dry-run </dev/null
  expect "exit code 1" rc_is 1
  expect "says too old, with the fix" out_has "The Python in .venv (.venv/bin/python) is older than 3.11 or does not run."
  expect "only that problem" out_lacks "node is"
  end_test

  start_test "Tool check: pytest or duckdb missing"
  export FAKE_PYTHON_NO_PACKAGES=1
  run_deploy --dry-run </dev/null
  expect "exit code 1" rc_is 1
  expect "says what to install" out_has "cannot import pytest and duckdb. Install them with: .venv/bin/pip install -r backend/requirements-dev.txt"
  end_test

  start_test "Tool check: a Windows-made venv (.venv/Scripts/python.exe) is accepted"
  mkdir -p "$S/mac/.venv/Scripts"
  mv "$S/mac/.venv/bin/python" "$S/mac/.venv/Scripts/python.exe"
  commit_change backend/api/main.py "main v2" "Change the API"
  run_deploy --dry-run </dev/null
  expect "exit code 0" rc_is 0
  expect "tool check names it" out_has "OK: .venv/Scripts/python.exe (Python 3.11+, pytest, duckdb)"
  expect "plan shown" out_has "Back end code:    CHANGED"
  end_test

  printf '\nnode versions the tool check accepts\n'
  for version in v20.19.0 v20.20.1 v22.12.0 v22.20.0 v24.0.0 v26.12.0; do
    expect "accepts $version" bash -c "source '$DEPLOY' && node_version_ok '$version'"
  done
  for version in v18.20.4 v20.18.3 v21.7.3 v22.11.0 v22 "" banana; do
    expect "refuses '$version'" bash -c "source '$DEPLOY' && ! node_version_ok '$version'"
  done
}

test_sha256_helper() {
  local dir
  printf '\nThe sha256 helper: sha256sum when there is one, else shasum -a 256\n'
  dir="$(mktemp -d "${TMPDIR:-/tmp}/bcbn-deploy-sha.XXXXXX")"
  mkdir -p "$dir/with" "$dir/without"
  echo "some data" >"$dir/file"
  write_tool "$dir/with/sha256sum" '#!/bin/bash
echo "picked-sha256sum  $1"'
  write_tool "$dir/with/shasum" '#!/bin/bash
echo "picked-shasum  $3"'
  cp "$dir/with/shasum" "$dir/without/shasum"
  # The "without" folder is the whole PATH for its check, so it needs awk.
  ln -s "$(command -v awk)" "$dir/without/awk"
  expect "uses sha256sum when there is one" same \
    "$(bash -c 'source "$1" && PATH="$2:$PATH" && file_sha256 "$3"' _ "$DEPLOY" "$dir/with" "$dir/file")" "picked-sha256sum"
  expect "falls back to shasum -a 256 without sha256sum" same \
    "$(bash -c 'source "$1" && PATH="$2" && file_sha256 "$3"' _ "$DEPLOY" "$dir/without" "$dir/file")" "picked-shasum"
  expect "the real helper gives the real checksum" same \
    "$(bash -c 'source "$1" && file_sha256 "$2"' _ "$DEPLOY" "$dir/file")" "$(sum256 "$dir/file")"
}

test_vm_unreachable() {
  start_test "ssh to the VM fails: says how to set up a new computer"
  commit_change backend/api/main.py "main v2" "Change the API"
  export FAKE_VM_DOWN=1
  run_deploy --dry-run </dev/null
  expect "exit code 1" rc_is 1
  expect "says it could not connect" out_has "Could not connect to the VM (ubuntu@199.241.167.109)."
  expect "first-time hint" out_has "First time on this computer? Run ssh ubuntu@199.241.167.109 once by hand to accept the VM's key; if your key has a passphrase, run ssh-add first. Your public key must be added to the VM by its admin."
  expect "VM unchanged" vm_unchanged
  end_test
}

test_not_top_folder() {
  start_test "Stops when run from a folder inside the repo, not its top"
  RUN_SUBDIR="backend"
  run_deploy --dry-run </dev/null
  expect "exit code 1" rc_is 1
  expect "says to run from the top folder" out_has "Run this from the top folder of the repo"
  expect "VM never asked" did_not "vm_run"
  end_test
}

# ---------------------------------------------------------------------------

test_static_checks
test_real_data_list
test_front_end_only
test_back_end_only
test_shared_counts_as_back_end
test_data_only
test_requirements_changed
test_docs_only
test_nothing_changed
test_dry_run
test_failed_health_check_rolls_back
test_not_clean
test_not_on_main
test_not_pushed
test_answer_no
test_tests_fail
test_skip_tests
test_sudo_password
test_damaged_copy
test_vm_not_on_main
test_stamp_taken
test_data_differs_without_with_data
test_data_differs_with_code_change
test_empty_data
test_incomplete_data
test_zero_byte_data
test_tool_check
test_sha256_helper
test_vm_unreachable
test_not_top_folder

printf '\n%s passed, %s failed\n' "$PASSED" "$FAILED"
if [ "$FAILED" != 0 ]; then exit 1; fi
