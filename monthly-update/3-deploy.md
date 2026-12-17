# Part 3. Deploy

This is Part 3 of the [monthly update](README.md): the monthly part of deploying, from your laptop to the website's server; everything else about deploying is in [deploy/README.md](../deploy/README.md). Previous part: [Part 2, dataset links on your laptop](2-laptop-dataset-links.md). Next part: none, this is the last; back to the [start page](README.md).

## The order of the steps

**The normal path:**

1. Look at the plan with a dry run (2.1).
2. Read the plan: the commits, and the five data files (2.2).
3. Start the real deploy (2.3).
4. Type `yes` when it asks (2.4).
5. Wait for the tests; only their last lines count (2.5).
6. Read the end of the deploy, then check the site in a private browser
   window (2.6). The monthly update is done.

**The path after a stop:**

1. Read why it stopped: the last line starts with `STOPPED:` (section 3).
2. Fix the cause, by section 3 or any other way.
3. Run the same command again (2.3). There is nothing to go on from: a
   deploy that stopped starts again from the beginning, with a new stamp.
4. Follow what it prints, as the first time.
5. When it ends well, go on as if the first deploy had ended well: the
   browser check (2.6). It can stop again: then start this list again at 1.

If the deploy ended well but the site looks wrong: undo it (2.7).

```mermaid
flowchart TD
  A["2.1 Dry run"] --> B["2.2 Read the plan"] --> C["2.3 Real deploy"]
  C --> D["2.4 Type yes"] --> E["2.5 Tests"] --> F["2.6 End of the deploy, browser check"]
  F -->|Site looks wrong| U["2.7 Undo the deploy"]
  C -->|STOPPED| S["Section 3: read why, fix the cause"]
  E -->|STOPPED| S
  S --> C
```

Lines that start with "TO CONFIRM:" are facts that are not settled yet.
They are all listed again at the end of this part (section 4).

## How to read the commands

The rules are the ones in Part 1's
[How to read the commands](1-lab-server-gbif-bcsee.md#how-to-read-the-commands):
each command comes with what it does, where to type it, the command, a real
example from December 17, 2026, a good result and what to do if not; and
anything in `<...>` is replaced, together with the angle brackets. Lines
in a quote box marked "This only shows the shape" are never typed: copy
the real line the deploy printed.

The placeholders in this part:

| Placeholder | What to write | Example (December 17, 2026) |
|---|---|---|
| `<stamp>` | The deploy's stamp: the day and time it started, Vancouver time | `2026-12-17_0510` |
| `<live version>` | The short id of the version live before the deploy, from the plan | `aae74b0` |

**Your copy of the repository.** Every command in this part runs on your
laptop, in the top folder of your copy of the code repository. This guide
writes it as it is on the Mac where December's update ran:
`~/Desktop/BCBN/BCBN-Dashboard`. The laptop can be a Mac or Windows with
WSL (the Ubuntu terminal); on WSL the copy is a folder in your Ubuntu home,
like `~/BCBN-Dashboard`. Setting up a new laptop for deploying (Python,
Node, the ssh key) is in "[First time on a new computer](../deploy/README.md#first-time-on-a-new-computer)"
in deploy/README.md.

**Long text opens in a reader, and the deploy waits there.** `less`,
`git diff`, `git log` and the deploy's list of commits open in a reader
that shows one screen at a time. The bottom line shows `:` (more to come)
or `(END)`. Press the space bar for the next page, `G` for the end, and `q`
to leave. **The deploy WAITS there until you press `q`**: nothing else
happens, and it does not ask its question, until you leave the list.

## 1. What this does and where it runs

One script, `deploy/deploy.sh`, puts the current `main` branch and the
data files of `backend/data/api` on the website's server (the VM,
`ubuntu@199.241.167.109`), which serves
`https://dashboard.bcbiodiversitynetwork.ca`. It runs on your laptop, from
the repository's top folder, and reaches the VM with `ssh`.

In order, it: checks your laptop's tools and code; asks the VM what is
live; prints the plan; asks you to type `yes`; runs all the tests on your
laptop; builds the website's pages; copies them, the changed data files and
an undo script to the VM; and only then changes the live site, restarts the
website's API and checks that it answers. Every file it replaces on the VM
is kept, renamed with `_before_<stamp>`. It deletes nothing.

Every deploy has a stamp, the day and time it started in Vancouver, like
`2026-12-17_0510`. The copies and the undo script on the VM carry it.

How long it takes: about 6 minutes, mostly the tests (the back-end tests
took 3 min 18 s in December 2026).

The full guide to the script is [deploy/README.md](../deploy/README.md);
this part is the monthly use of it. A monthly deploy always uses
`--with-data`, because Part 2 changed the data files.

Next: [2. Every month](#2-every-month).

## 2. Every month

Do this after [Part 2](2-laptop-dataset-links.md) has ended: the new files
installed, looked at, and committed and pushed (Part 2, 2.7 to 2.9).

### 2.1 Look at the plan (dry run)

**What it does:** checks this laptop, asks the VM what is live, and prints
the plan. It changes nothing (apart from a `git fetch`), and does not ask
you anything.
**Where:** your laptop, in the repository's top folder.

```
cd ~/Desktop/BCBN/BCBN-Dashboard
./deploy/deploy.sh --dry-run --with-data
```

**Example (December 17, 2026):** the same two lines.
**Good result** (the start, December 17, 2026):

```
== Checking the tools on this computer ==
OK: .venv/bin/python (Python 3.11+, pytest, duckdb), node v26.12.0, npm, frontend/node_modules, ssh, scp.

== Checking this computer's copy of the code ==
Asking GitHub for the latest main ...
OK: on main, clean, same as GitHub (07da108).
Deploy stamp: 2026-12-17_0451 (Vancouver time)

== Asking the VM ==
Live version on the VM: aae74b0

== The plan (stamp 2026-12-17_0451) ==
Live on the VM now:  aae74b0  Indigenous territories note in hexagon and area panels, names from Native Land (Evan, Dec 15, 2026)
Version to deploy:   07da108  Overview map files from the December 2026 GBIF download (0006179-261214114630708)

Commits since the live version (43):
```

Then the list of commits opens in the reader. December's had 43, more than
a screen, and ended in `(END)`. (A list shorter than one screen is printed
straight away, without the reader.) Press `q` to leave it: the rest of the plan
follows (2.2), and the last line is:

```
Dry run: nothing was changed, built or copied.
```

**If not:** the last line starts with `STOPPED:`: see section 3. If the
terminal seems stuck after the commits, the list is still open: press `q`.

Next: [2.2](#22-read-the-plan).

### 2.2 Read the plan

The plan has two parts to read: the commits since the live version (the
list you left with `q`), and "What will happen".

**"What will happen", December 17, 2026:**

```
What will happen:
  Code on the VM:   git pull --ff-only, to 07da108
  Front end:        CHANGED - build here (npm run build), copy to ~/frontend-dist-2026-12-17_0451 on the VM,
                    swap into /var/www/bcbn once the API is healthy (old pages kept as /var/www/bcbn_before_2026-12-17_0451)
  Back end code:    CHANGED (backend/api or backend/shared)
  Python packages:  no change
  Data files:       CHANGED, WILL BE DEPLOYED (--with-data) - copy to ~/deploy-2026-12-17_0451 on the VM, then put in place:
                      species_card_gbif.parquet (different on the VM; old one kept as species_card_gbif_before_2026-12-17_0451.parquet)
                      species_hex.parquet (different on the VM; old one kept as species_hex_before_2026-12-17_0451.parquet)
                      bcsee_status_by_gbif_species.parquet (different on the VM; old one kept as bcsee_status_by_gbif_species_before_2026-12-17_0451.parquet)
                      dataset_species_links.parquet (different on the VM; old one kept as dataset_species_links_before_2026-12-17_0451.parquet)
                      download_info.json (different on the VM; old one kept as download_info_before_2026-12-17_0451.json)
  API restart:      YES (because of: back end code, data files), then wait up to 30 s for it to answer
  Tests:            run first on this computer (back-end tests, then npm test)
  Undo:             a rollback script, ~/deploy-logs/2026-12-17_0451-rollback.sh, is put on the VM first
```

**The data files.** After a normal month, these five differ from the live
ones: `species_card_gbif.parquet`, `species_hex.parquet`,
`bcsee_status_by_gbif_species.parquet`, `dataset_species_links.parquet` and
`download_info.json`. They are the files Part 2 installed. If another data
file is listed, or one of these five is missing, stop and find out why
before deploying.

**The commits.** Only some commits change the live site:

- changes in `frontend/` (the pages), `backend/api/` and `backend/shared/`
  (the website's API) and `backend/requirements-api.txt` (its packages);
- not: docs, comments, the pipeline scripts, tests.

The plan's "Front end: CHANGED" and "Back end code: CHANGED" lines say only
that a file under those folders changed, even if it was only a comment. In
December 2026, of the 43 commits only two changed what visitors see: the
four overview map files (07da108) and the home page's logo picture
(223cd83); the others under `frontend/` and `backend/api/` were comments,
docs and tests moved to another folder.

**What it does:** lists only the commits that touch the live site's files,
since the live version.
**Where:** your laptop, in the top folder.

```
git log --oneline <live version>..HEAD -- frontend/ backend/api backend/shared backend/requirements-api.txt
```

**Example (December 17, 2026):**

```
git log --oneline aae74b0..HEAD -- frontend/ backend/api backend/shared backend/requirements-api.txt
```

**Good result:** one line per commit, newest first, like
`07da108 Overview map files from the December 2026 GBIF download (0006179-261214114630708)`
and `223cd83 Home page picture: one colour for every hexagon, a logo not data (Lucia, Dec 15, 2026)`.
Long lists open in the reader: `q` to leave.
**If not:** "unknown revision": copy the live version's id from the plan's
`Live version on the VM:` line again.

If the plan ends with `A real deploy cannot go ahead:`, see section 3
before going on.

Next: [2.3](#23-the-real-deploy).

### 2.3 The real deploy

**What it does:** the same checks and plan as the dry run, then asks you
(2.4), runs the tests (2.5), and deploys (2.6).
**Where:** your laptop, in the repository's top folder.

```
./deploy/deploy.sh --with-data
```

**Example (December 17, 2026):** the same line. The first real deploy had
the stamp `2026-12-17_0456` and stopped at the tests (section 3); the
second, `2026-12-17_0510`, ended well.
**Good result:** the same checks and plan as in 2.1, with a new stamp. The
list of commits opens in the reader again: press `q`. Then it asks its
question (2.4).
**If not:** a line starting with `STOPPED:`: see section 3.

Next: [2.4](#24-type-yes-when-it-asks).

### 2.4 Type yes when it asks

After the plan, the real deploy asks (the dry run never asks):

```
Type yes to deploy, or anything else to stop: 
```

**What it does:** tells the deploy to go on.
**Where:** your laptop, in the same terminal, at the question.

```
yes
```

Then press Enter.
**Good result:** December 17, 2026:

```
Type yes to deploy, or anything else to stop: yes
```

and the tests start (2.5).
**If not:** anything other than `yes` stops it, with
`Stopped. Nothing was changed.` Nothing happened on the VM; run 2.3 again
when you are ready.

Next: [2.5](#25-the-tests).

### 2.5 The tests

The deploy runs every test on your laptop before it touches the VM: the
back-end tests (about 3 minutes), then the front-end tests, then it builds
the pages. You do not type anything.

**Good result** (the second real deploy, December 17, 2026, stamp
`2026-12-17_0510`). The back-end tests end with:

```
1936 passed, 1 warning in 198.47s (0:03:18)
```

The front-end tests (`npm test`) end with:

```
 Test Files  48 passed (48)
      Tests  1005 passed (1005)
```

and the build ends with `✓ built in 570ms`, with the usual note that some
chunks are larger than 500 kB (that note is normal).

**Only the last lines count.** While the tests run, they print lines with
`stderr |`, `ApiError` or `Error: Not implemented: navigation`. Those are
tests making errors on purpose, to check the site handles them. They are
not failures. What counts is the summary at the end: `passed`, and no
`failed`.
**If not:** a summary with `failed`, then the last line
`STOPPED: The back-end tests failed (see above). Nothing was changed on the VM.`
(or the same for the front-end tests or the build): see section 3.

Next: [2.6](#26-the-end-of-a-deploy-and-the-browser-check).

### 2.6 The end of a deploy, and the browser check

After the tests and the build, the deploy copies the files to the VM,
changes the live site, and prints a summary.

**Good result** (December 17, 2026, stamp `2026-12-17_0510`):

```
== Copying to the VM ==
Rollback script -> ~/deploy-logs/2026-12-17_0510-rollback.sh
Built front end -> ~/frontend-dist-2026-12-17_0510
species_card_gbif.parquet -> ~/deploy-2026-12-17_0510/species_card_gbif.parquet
...

== Deploying on the VM ==
  [VM] Deploy 2026-12-17_0510: aae74b0 -> 867e664
  [VM] Checks passed.
  [VM] Code: git pull --ff-only ...
  [VM] Code: now on 867e664, the version being deployed.
  [VM] Data: old species_card_gbif.parquet kept as species_card_gbif_before_2026-12-17_0510.parquet
  [VM] Data: new species_card_gbif.parquet in place.
  ...
  [VM] API: restarting bcbn-api, then waiting up to 30 s for http://127.0.0.1:8000/api/meta ...
  [VM] API: answers. Healthy.
  [VM] Front end: copying to /var/www/bcbn_new and swapping it in ...
  [VM] Front end: swapped (old pages kept as /var/www/bcbn_before_2026-12-17_0510).
  [VM] Deploy finished: the VM is on 867e664.

== Done ==
Live version before:  aae74b0  Indigenous territories note in hexagon and area panels, names from Native Land (Evan, Dec 15, 2026)
Live version now:     867e664  Real-data tests check what stays true every month instead of October's numbers and keys

What changed:
  - front end (old pages kept as /var/www/bcbn_before_2026-12-17_0510)
  - back end code
  - data file species_card_gbif.parquet (old one kept as species_card_gbif_before_2026-12-17_0510.parquet)
  ...
  - the API was restarted and answers

To undo this deploy, run this from this computer:
  ssh ubuntu@199.241.167.109 'bash ~/deploy-logs/2026-12-17_0510-rollback.sh'

Now check in a browser (https://dashboard.bcbiodiversitynetwork.ca):
  [ ] Open the site in a private window (so nothing old is cached).
  [ ] The home page shows; "Explore species occurrences" opens the map, with its hexagons.
  [ ] Search for American robin; its card and map appear.
  [ ] Click a hexagon and download its CSV; the file opens.
  [ ] Open the Datasets tab, then open one dataset.
  [ ] Check what this deploy changed (the commits listed in the plan above).
```

Keep the undo line: copy it somewhere until the site has run fine for a few
days.

**The browser check.** Do each item of the printed list, in a private
window of your browser (it does not use pages saved from before). For the
last item, "Check what this deploy changed", use the checks of
[Part 2, 2.8](2-laptop-dataset-links.md#28-look-at-the-site-on-your-laptop)
on the live site: in December, the American bullfrog's card showed
Aquarana catesbeiana with 2,909 records.
**If not:** if the deploy's last line starts with `STOPPED:`, see section
3. If the site looks wrong, undo the deploy (2.7).

Next: the monthly update is done. Back to the [start page](README.md).

### 2.7 Undo a deploy (only if needed)

Only when the deploy ended well but the live site looks wrong.

**What it does:** runs this deploy's undo script (its "rollback script") on
the VM.
**Where:** your laptop.
The deploy printed the line under "To undo this deploy". Its shape:

> `ssh ubuntu@199.241.167.109 'bash ~/deploy-logs/<stamp>-rollback.sh'`
>
> This only shows the shape. Do not type it: copy the real line the deploy printed. It carries the deploy's stamp.

**Example (December 17, 2026)** (not needed that month; this is the line
the deploy printed):

```
ssh ubuntu@199.241.167.109 'bash ~/deploy-logs/2026-12-17_0510-rollback.sh'
```

**Good result:** lines starting with `[rollback]`, ending with
`[rollback] Rollback finished: the site is back on <live version>.`
**If not:**

- `Rollback finished WITH PROBLEMS (see the lines above)`: the site may be
  half undone. Ask someone who knows the VM at once, with the lines it
  printed.
- `A later deploy has probably happened. Use that deploy's rollback script
  instead. Nothing was changed.`: run the newest deploy's script (below).

**If the terminal with the undo line was closed**, find the newest script
on the VM.

**What it does:** lists the five newest files in the VM's deploy log
folder, newest first.
**Where:** your laptop.

```
ssh ubuntu@199.241.167.109 'ls -t ~/deploy-logs/ | head -5'
```

**Good result:** names like `2026-12-17_0510-rollback.sh` and
`2026-12-17_0510-deploy.log`. The newest `-rollback.sh` belongs to the last
deploy; put its stamp in the line above. (The deploy of stamp
`2026-12-17_0456` stopped at the tests, before the VM, so it has no files
there.)
**If not:** if ssh asks for a password or is refused, your laptop's key is
not on the VM ("[First time on a new computer](../deploy/README.md#first-time-on-a-new-computer)").

**What the undo script puts back,** read from `deploy/deploy.sh`, which
writes it:

1. the old pages, from `/var/www/bcbn_before_<stamp>`;
2. the old data files: each one the deploy replaced comes back from its
   `_before_<stamp>` copy; a file the deploy added is set aside;
3. the old code version on the VM (`git checkout -B main <live version>`);
4. the old Python packages, only if the deploy changed them;
5. then it restarts the API and checks it answers within 30 s.

It deletes nothing: what the deploy had put in place is renamed with
`_rolled_back_<stamp>`. It is safe to run twice. It refuses if a later
deploy has happened since. After it, do not run `git pull` or
`git checkout main` on the VM by hand ("[How to roll back](../deploy/README.md#how-to-roll-back)"
in deploy/README.md says why).

**What it does not touch:** your laptop. The laptop's `backend/data/api`
still holds this month's files. If the data was the problem, undo Part 2's
install too
([Part 2, 3.6](2-laptop-dataset-links.md#36-undo-the-install)); otherwise
the next deploy sends the same files again.

Next: find the cause (ask someone who knows the code if unsure); when it is
fixed, deploy again from 2.1.

## 3. When the deploy stops or fails

**In short:** read the last line, `STOPPED: ...`, and the lines above it.
Fix the cause with the table below, or any other way. Then run the same
command again (2.3). However you find and fix the cause, there is nothing
to go on from: a deploy that stopped starts again from the beginning, with
a new stamp. Every stop below that says "Nothing was changed" left the live
site as it was.

| When | What you see (the last lines) | What it means | What to do |
|---|---|---|---|
| Before the VM: tools | `Problems with the tools on this computer ...` then `STOPPED: Fix the problems above, then run again. Nothing was changed.` | Python, Node, npm, the front end's packages, ssh or scp are missing or too old. | Do what each line says ("[First time on a new computer](../deploy/README.md#first-time-on-a-new-computer)"), then run again. |
| Before the VM: code | `STOPPED: The working tree is not clean. ...`, `STOPPED: This computer has commits that are not on GitHub yet. Push them first: git push`, or `STOPPED: GitHub has newer commits than this computer. ...` | Your copy of the code is not exactly what is on GitHub. | Commit and push (Part 2, 2.9), or `git pull --ff-only`, as the line says; then run again. |
| Before the VM: data differs | `A real deploy cannot go ahead:` and `Your local data is different from the live data. If you meant to update the data, run again with --with-data. ...` | `--with-data` was left out. | After a monthly update, run again with `--with-data`. |
| Before the VM: data missing | `The data files on this computer are not complete:` then `STOPPED: Fix the data files above, then run again. Nothing was changed.` | A file of `backend/data/api` is missing or empty, often because the Part 2 install did not finish. | Check Part 2, 2.7. Do not use the copy line it prints after a monthly update: that copies last month's live data back. |
| Before the VM: a test fails | `1 failed, 1932 passed, 1 warning in 196.19s (0:03:16)` then `STOPPED: The back-end tests failed (see above). Nothing was changed on the VM.` | A test failed on your laptop. | See "A test fails right after a monthly update" below. |
| At the question | `Stopped. Nothing was changed.` | Anything but `yes` was typed. | Run 2.3 again when ready. |
| On the VM, before any change | `STOPPED: The deploy stopped on the VM before the live site was changed (see the [VM] lines above). ...` | A last check on the VM failed (for example someone changed files there by hand). | Read the `[VM]` lines; fix as they say, then run again. |
| On the VM, after a change | `[VM] The API did not answer within 30 seconds.` ... `STOPPED: The deploy failed on the VM and was undone (see the [VM] and [rollback] lines above). The site is back on the old version, ...` | Something failed while changing the live site, so the deploy ran its own undo script. The site is back on the version before. | Read the API's log with the line it gives (`ssh ubuntu@199.241.167.109 'sudo journalctl -u bcbn-api -n 100 --no-pager'`) and ask someone who knows the code. |
| On the VM, undo failed too | `STOPPED: URGENT: the deploy failed on the VM, and undoing it had problems too ...` | The site may be down. | Run the undo line it gives at once (2.7); if that does not help, ask someone who knows the VM. |
| Connection lost | `STOPPED: The connection to the VM broke during the deploy (code ...), so this script cannot tell how far it got. ...` | Your laptop lost the VM halfway. | Read the VM's log with the line it gives, then undo with the line it gives (2.7) if the site looks wrong. |
| Ended well, site looks wrong | The `== Done ==` summary | The deploy worked, but something in the new version is wrong. | Undo the deploy (2.7). |

**A test fails right after a monthly update.** This is usually a test tied
to one month's real data. In December 2026 the first real deploy (stamp
`2026-12-17_0456`) stopped with:

```
FAILED tests/test_species_key_merge.py::test_real_data_has_one_coopers_hawk_with_yellow_once - AssertionError: assert (None == ['VP2T6'])
1 failed, 1932 passed, 1 warning in 196.19s (0:03:16)

STOPPED: The back-end tests failed (see above). Nothing was changed on the VM.
```

The test checked October's Cooper's Hawk keys, and the Catalogue of Life
change had moved them. Do not use `--skip-tests` to get past a failed test:
it would deploy without the checks. Ask someone who knows the code, or fix
the test so it checks what stays true every month (December's fix is
commit 867e664), commit and push, then deploy again (2.1). The second
deploy (stamp `2026-12-17_0510`) passed: `1936 passed`.

Next: when the cause is fixed, [2.1](#21-look-at-the-plan-dry-run).

## 4. Not settled yet (TO CONFIRM)

- Who to ask when a test fails after a monthly update (section 3), or when
  an undo has problems (2.7).
- When to clear the old copies on the VM (`*_before_<stamp>`,
  `~/deploy-<stamp>`, `~/frontend-dist-<stamp>`): deploy/README.md says to
  clear them by hand once you are happy, with no schedule yet.
- Who adds a new person's ssh key to the VM, so their laptop can deploy.

Next: back to the [start page](README.md).
