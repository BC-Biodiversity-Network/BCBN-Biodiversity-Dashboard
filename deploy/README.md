# Deploying the site

`deploy.sh` puts the current `main` branch on the live site. It runs on
your own computer (Mac, Linux, or Windows through WSL), from the top folder
of the repo, and reaches the VM over ssh (`ubuntu@199.241.167.109`). The
facts about the VM (folders, service name, health-check address) are
settings at the top of the script. On a computer that has never deployed
before, start with "First time on a new computer" below.

## How to run it

```
./deploy/deploy.sh --dry-run     # show the plan only; changes nothing
./deploy/deploy.sh               # show the plan, ask, then deploy
./deploy/deploy.sh --skip-tests  # the same, without running the tests first
./deploy/deploy.sh --with-data   # also send the data files that differ
```

The options can be combined, for example `./deploy/deploy.sh --dry-run --with-data`.

Always start with the dry run. It checks this computer, asks the VM what is
live, and prints the plan, then stops. It changes nothing (apart from a
`git fetch` on this computer).

### Data files and `--with-data`

The API's data files (`backend/data/api/`) are not in git, so each computer
has its own copy, which may be old or half-built. A deploy therefore sends
data files only when you ask for it with `--with-data`.

- **Without `--with-data`** (the usual case: a code change only): the
  script still compares every data file with the VM's. If they are all the
  same, the plan says `Data files: no change`. If any differs, the plan
  lists it under `NOT DEPLOYED (no --with-data)`, and a real deploy stops
  after the plan with:

  ```
  A real deploy cannot go ahead:
    - Your local data is different from the live data. If you meant to update the data, run again with --with-data. Otherwise copy the live data first:
        mkdir -p backend/data/api && scp ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/... backend/data/api/
  ```

  (The copy command names all 11 data files.) A dry run shows the same
  message, so you see it before a real deploy.
- **With `--with-data`** (you rebuilt the data and want it live): every
  data file that differs from the VM's is copied over, the old one on the
  VM is kept as `<name>_before_STAMP.<ext>`, and the API restarts. The plan
  says `CHANGED, WILL BE DEPLOYED (--with-data)` and lists the files.

Either way, all 11 data files must be on this computer and none may be
empty (0 bytes); otherwise the script lists every problem at once, prints
the one-line copy command, and stops before it asks the VM anything.

## First time on a new computer

Do these once on each computer that deploys.

1. **Tools and versions**
   - git, bash and the OpenSSH client (`ssh`, `scp`). The tests need
     git 2.32 or newer (`git --version`).
   - Python 3.11 or newer (the pinned starlette needs 3.11).
   - Node 20.19+ or 22.12+ (needed by Vite 8), with npm.
   - **Windows**: use WSL (Ubuntu), and clone the repo on the Linux side
     (for example `~/BCBN-Dashboard`), not under `/mnt/c/`: the scripts need
     Linux line endings and file permissions, and the Windows side is much
     slower. Install the tools above inside WSL.
2. **GitHub access**: your GitHub account needs access to
   `BC-Biodiversity-Network/BCBN-Biodiversity-Dashboard`, with an ssh key
   added to GitHub, so `git fetch` and `git push` work. Clone with:
   ```
   git clone git@github.com:BC-Biodiversity-Network/BCBN-Biodiversity-Dashboard.git BCBN-Dashboard
   cd BCBN-Dashboard
   ```
3. **Access to the VM**: send your **public** key (the `.pub` file, for
   example `~/.ssh/id_ed25519.pub`; make one with `ssh-keygen -t ed25519`
   if you have none) to the VM's admin, who adds it to the VM. Never send
   the private key. Then test, from this computer:
   ```
   ssh ubuntu@199.241.167.109 'sudo -n true && echo ok'
   ```
   The first time, ssh asks you to accept the VM's key: type `yes`. If your
   key has a passphrase, run `ssh-add` first so the script does not get
   stuck asking for it. It should print `ok`; if it asks for a sudo
   password, tell the VM's admin (the script needs sudo without one).
4. **Python environment**, from the top of the repo (this includes pytest,
   which the deploy's tests need):
   ```
   python3.12 -m venv .venv
   .venv/bin/pip install -r backend/requirements-dev.txt
   ```
   Any Python 3.11 or newer works in place of `python3.12`.
5. **Front-end packages**:
   ```
   cd frontend && npm ci && cd ..
   ```
   Run `npm ci` again after each `git pull`, in case the packages changed.
6. **No `VITE_API_BASE`**: the live site's build must use its own `/api`.
   `echo $VITE_API_BASE` should print nothing (if not, `unset VITE_API_BASE`
   and remove it from your shell's startup file), and there must be no
   `frontend/.env` or `frontend/.env.*` file. The script checks both.
7. **Copy the live data** to this computer, with this one line from the
   top of the repo (about 52 MB):
   ```
   mkdir -p backend/data/api && scp ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/species_card_gbif.parquet ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/species_hex.parquet ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/bcsee_status_by_gbif_species.parquet ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/datasets.parquet ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/dataset_species_links.parquet ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/dataset_source_checks.parquet ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/download_info.json ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/datasets_info.json ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/reserves_outlines.geojson ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/reserve_cells.parquet ubuntu@199.241.167.109:BCBN-Biodiversity-Dashboard/backend/data/api/reserves_info.json backend/data/api/
   ```
   It replaces any copies already in `backend/data/api/`. The script prints
   this same line (made from the API's own list of data files) whenever the
   local data is incomplete or differs from the live data, so if the list
   of files ever changes, use the line the script prints.
8. **Check**:
   ```
   bash deploy/test_deploy.sh
   ./deploy/deploy.sh --dry-run
   ```
   The tests should end with `0 failed`. The dry run should get through
   the tool check and the VM check, and its plan should list no data files
   (`Data files: no change`), because you just copied the live ones.

If the script cannot reach the VM, it says: "First time on this computer?
Run ssh ubuntu@199.241.167.109 once by hand to accept the VM's key; if your
key has a passphrase, run ssh-add first. Your public key must be added to
the VM by its admin."

## The Native Land key (once, on the VM)

The map's "Indigenous territories (Native Land)" layer needs Native Land
Digital's API key on the VM. `deploy.sh` never sends it: it lives only in
`/etc/bcbn/native-land.env` (owned by root, mode 600), which the
`bcbn-api` service reads through an `EnvironmentFile` line. Without it the
site works, but the layer answers "The Native Land layer could not be
loaded." when switched on. Set it up once (these commands have not been
run on the VM yet):

```
ssh ubuntu@199.241.167.109

# 1. The key file: an empty file owned by root, readable by root only (600).
sudo mkdir -p /etc/bcbn
sudo install -m 600 -o root -g root /dev/null /etc/bcbn/native-land.env

# 2. Put the key in it. This opens an editor (nano on Ubuntu); type one line,
#    NATIVE_LAND_API_KEY=<the key>   (no quotes, no spaces, no "export"),
#    then save (Ctrl+O, Enter) and quit (Ctrl+X).
sudoedit /etc/bcbn/native-land.env

# 3. Tell the bcbn-api service to read it, in a drop-in file of its own,
#    so the service file itself is not changed.
sudo mkdir -p /etc/systemd/system/bcbn-api.service.d
printf '[Service]\nEnvironmentFile=/etc/bcbn/native-land.env\n' | sudo tee /etc/systemd/system/bcbn-api.service.d/native-land.conf
sudo systemctl daemon-reload

# 4. Restart the API so it reads the key, and check.
sudo systemctl restart bcbn-api
sudo ls -l /etc/bcbn/native-land.env          # -rw------- 1 root root ...
systemctl show bcbn-api -p EnvironmentFiles     # names the file (not the key)
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/api/native-land/territories
```

The last line should print `200`. `503` means the API did not get the key
(check steps 2 and 3, then restart); `502` means it has the key but Native
Land refused it or did not answer (check the key, or try again later).
systemd reads the file as root before the API starts, so the API never
needs to read it itself. To change the key, repeat step 2 and the restart.
Never `cat` the file or type the key in a command, where it would stay in
the shell's history. Later deploys keep the key: they restart the same
service, which reads the same file.

## What it does

1. **Checks this computer**: run from the top of the repo (checked with
   `git rev-parse --show-cdup`); the tools (Python 3.11+ in `.venv`, at
   `.venv/bin/python` or `.venv/Scripts/python.exe`, that can import pytest
   and duckdb; node 20.19+ or 22.12+; npm; `frontend/node_modules`; `ssh`
   and `scp`; no `VITE_API_BASE` and no `frontend/.env*`), listing every
   problem at once with what to do; then on `main`, nothing uncommitted,
   and `main` the same as GitHub's (after a `git fetch`), so everything is
   pushed. The dry run does these checks too.
2. **Stamp**: this computer's time in Vancouver, as `YYYY-MM-DD_HHMM`.
   Every folder and backup the deploy makes carries it.
3. **Data on this computer**: every data file the API reads must be in
   `backend/data/api/` and not empty; otherwise it lists every problem,
   prints the one-line copy command, and stops. The list of data files
   comes from the API's own code (`backend/api/db.py` and
   `backend/api/reserves.py`), so backups such as `*_before_*` in the data
   folder are never copied.
4. **Asks the VM** (read-only): the live version (`git rev-parse HEAD`), and
   the sha256 of each data file.
5. **Plan**: whether the front end (`frontend/`), the back end
   (`backend/api/`, `backend/shared/`) or `backend/requirements-api.txt`
   changed since the live version; which data files differ or are missing
   on the VM, and whether they will be deployed (only with `--with-data`);
   the commits since the live version; whether the API restarts. If
   nothing changed it says so and stops. Problems that stop a real deploy
   (data that differs without `--with-data`, sudo asking for a password, a
   stamp already used) are listed after the plan. `--dry-run` stops here.
6. **Asks you to type `yes`.** Anything else stops, with nothing changed.
7. **Tests**: the back-end tests (about 2 to 3 minutes) and `npm test`.
   If any fail, it stops before anything is copied.
8. **Build and copy**: builds the front end if it changed (`npm run build`)
   and copies it to `~/frontend-dist-STAMP` on the VM. With `--with-data`,
   copies the changed data files to `~/deploy-STAMP/`. Copies the rollback
   script to `~/deploy-logs/STAMP-rollback.sh`.
9. **Deploys on the VM**, in one ssh session. It first checks that sudo
   works without a password, that the VM is still on the live version,
   and that each copied file's checksum matches. Then:
   - `git pull --ff-only`, and checks the VM is now on the version being
     deployed;
   - `pip install -r backend/requirements-api.txt` if that file changed;
   - with `--with-data`, for each changed data file, renames the old one to
     `<name>_before_STAMP.<ext>` and copies the new one in;
   - if the back end, packages or data changed, restarts `bcbn-api` and
     waits up to 30 s for `http://127.0.0.1:8000/api/meta` to answer. If it
     does not, it runs the rollback script (old data files back, old code
     version, old packages, restart, check again) and stops. The site is
     then back on the old version;
   - only once the API is healthy: copies the pages to `/var/www/bcbn_new`,
     renames `/var/www/bcbn` to `/var/www/bcbn_before_STAMP`, and renames
     `bcbn_new` to `bcbn`.
10. **Prints a summary**: the live version before and after, what changed,
   the rollback command, and a browser checklist for
   <https://dashboard.bcbiodiversitynetwork.ca> (the bare IP address only
   gives a 404; it is used for ssh only).

It never deletes anything, on this computer or on the VM. The old copies
(`*_before_STAMP`) and the copies it sent (`~/deploy-STAMP`,
`~/frontend-dist-STAMP`) stay; clear them out by hand once you are happy.
Each deploy's progress is also logged on the VM in
`~/deploy-logs/STAMP-deploy.log`.

## How to roll back

The summary prints the exact command, for example:

```
ssh ubuntu@199.241.167.109 'bash ~/deploy-logs/2026-12-15_1530-rollback.sh'
```

It puts back the old pages, the old data files, the old code version and
(if they changed) the old packages, restarts the API and checks it answers.
It deletes nothing: what the deploy put in place is renamed
`*_rolled_back_STAMP`. It is safe to run twice. It refuses to run if a
later deploy has happened since; use the latest deploy's rollback script.

It puts the VM's `main` branch back on the old version
(`git checkout -B main <old version>`), so the next `./deploy/deploy.sh`
sees what is really live and brings everything forward again. Do not run a
plain `git checkout main` or `git pull` on the VM by hand after a rollback:
the code would then claim a version the site is not running, and the next
deploy would skip changes.

## If the script cannot be used

The manual steps in the deploy guide are the fallback. Use them if the
script stops with a problem you cannot fix, for example if sudo on the VM
asks for a password.

## Tests

```
bash deploy/test_deploy.sh
```

No network: it builds a small sandbox in the system's temporary folder (a
fake GitHub, a fake copy of the repo with a fake `.venv` Python, a fake VM
home folder and web folder, and fake `sudo`, `systemctl`, `curl`, `node`
and `npm`), swaps the functions that reach GitHub or the VM
(`fetch_origin`, `vm_run`, `copy_to_vm`) for fakes, and runs the real
scripts the deploy sends to the VM inside that sandbox. It also runs
`bash -n`, and `shellcheck` if it is installed. It needs git 2.32 or newer
and works on Mac, Linux and WSL. `.gitattributes` keeps `*.sh` files with
Linux line endings, so they run on WSL even if the repo is checked out by
Windows' git.
