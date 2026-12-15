# Deploying the site

`deploy.sh` puts the current `main` branch on the live site. It runs on
the Mac, from the top folder of the repo, and reaches the VM over ssh
(`ubuntu@199.241.167.109`; the key must already be set up). The facts
about the VM (folders, service name, health-check address) are settings at
the top of the script.

## How to run it

```
./deploy/deploy.sh --dry-run     # show the plan only; changes nothing
./deploy/deploy.sh               # show the plan, ask, then deploy
./deploy/deploy.sh --skip-tests  # the same, without running the tests first
```

Always start with the dry run. It checks the Mac, asks the VM what is live,
and prints the plan, then stops. It changes nothing (apart from a
`git fetch` on the Mac).

## What it does

1. **Checks the Mac**: run from the top of the repo, on `main`, nothing
   uncommitted, and `main` the same as GitHub's (after a `git fetch`), so
   everything is pushed.
2. **Stamp**: the Mac's time in Vancouver, as `YYYY-MM-DD_HHMM`. Every
   folder and backup the deploy makes carries it.
3. **Asks the VM** (read-only): the live version (`git rev-parse HEAD`), and
   the sha256 of each data file the API reads. The list of data files comes
   from the API's own code (`backend/api/db.py` and `backend/api/reserves.py`),
   so backups such as `*_before_*` in the data folder are never copied.
4. **Plan**: whether the front end (`frontend/`), the back end
   (`backend/api/`, `backend/shared/`) or `backend/requirements-api.txt`
   changed since the live version; which data files differ or are missing
   on the VM; the commits since the live version; whether the API restarts.
   If nothing changed it says so and stops. `--dry-run` stops here.
5. **Asks you to type `yes`.** Anything else stops, with nothing changed.
6. **Tests**: the back-end tests (about 2 to 3 minutes) and `npm test`.
   If any fail, it stops before anything is copied.
7. **Build and copy**: builds the front end if it changed (`npm run build`)
   and copies it to `~/frontend-dist-STAMP` on the VM. Copies the changed
   data files to `~/deploy-STAMP/`, and the rollback script to
   `~/deploy-logs/STAMP-rollback.sh`.
8. **Deploys on the VM**, in one ssh session. It first checks that sudo
   works without a password, that the VM is still on the live version,
   and that each copied file's checksum matches. Then:
   - `git pull --ff-only`, and checks the VM is now on the Mac's version;
   - `pip install -r backend/requirements-api.txt` if that file changed;
   - for each changed data file, renames the old one to
     `<name>_before_STAMP.<ext>` and copies the new one in;
   - if the back end, packages or data changed, restarts `bcbn-api` and
     waits up to 30 s for `http://127.0.0.1:8000/api/meta` to answer. If it
     does not, it runs the rollback script (old data files back, old code
     version, old packages, restart, check again) and stops. The site is
     then back on the old version;
   - only once the API is healthy: copies the pages to `/var/www/bcbn_new`,
     renames `/var/www/bcbn` to `/var/www/bcbn_before_STAMP`, and renames
     `bcbn_new` to `bcbn`.
9. **Prints a summary**: the live version before and after, what changed,
   the rollback command, and a browser checklist for
   <https://dashboard.bcbiodiversitynetwork.ca> (the bare IP address only
   gives a 404; it is used for ssh only).

It never deletes anything, on the Mac or on the VM. The old copies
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

No network: it builds a small sandbox in the Mac's temporary folder (a fake
GitHub, a fake Mac repo, a fake VM home folder and web folder, and fake
`sudo`, `systemctl` and `curl`), swaps the functions that reach GitHub or
the VM (`fetch_origin`, `vm_run`, `copy_to_vm`) for fakes, and runs the real
scripts the deploy sends to the VM inside that sandbox. It also runs
`bash -n`, and `shellcheck` if it is installed.
