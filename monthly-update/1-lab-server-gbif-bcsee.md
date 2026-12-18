# Part 1. GBIF and BC status data, on the lab server

This is Part 1 of the [monthly update](README.md): the GBIF and BC status data, made by `backend/pipeline/monthly_gbif_bcsee.py` on the lab server mank03, and the copy of its site files to your laptop. Previous part: none, this is the first. Next part: [Part 2, dataset links on your laptop](2-laptop-dataset-links.md).

## The order of the steps

**The normal path:**

1. Log in to mank03, turn on the environment, get the newest code (3.1).
2. Look at the plan with a dry run (3.2).
3. Start the real run in the background (3.4).
4. Check on it, by its log (3.5).
5. When it ends well, read the report and the lists to review (3.7).
6. Copy the site files to your laptop and check them (3.8).
7. Go to Part 2. Do not deploy yet.

**The path after a stop:**

1. Read why it stopped: the last lines of the log, or the top of the
   report (3.6).
2. Fix the cause, by 3.6 and section 4, or any other way.
3. Paste the line the script printed, on mank03.
4. Follow the new log, `monthly_<run folder>_from_step_<N>.log` (3.5).
5. When it ends well, go on as if the first run had ended well: read the
   report (3.7). It can stop again: then start this list again at 1.

```mermaid
flowchart TD
  A["3.1 Get ready"] --> B["3.2 Dry run"] --> C["3.4 Real run"] --> D["3.5 Check on it"]
  D -->|Ended well| E["3.7 Read the report"] --> F["3.8 Copy the site files"] --> G["Part 2"]
  D -->|STOPPED or FAILED| S["3.6 Read why, fix the cause"]
  S --> P["Paste the printed line"] --> D
```

This guide is for the person who runs the monthly data update. You need a
terminal and an account on the lab's servers. You do not need to know the
code.

The update has three parts:

1. GBIF and BC status data, on the lab server (this part, below).
2. Dataset links, on your laptop.
3. Deploy, from your laptop to the website.

Lines that start with "TO CONFIRM:" are facts that are not settled yet.
They are all listed again at the end of each part (for this part,
section 5).

## How to read the commands

**Each command** comes with: what it does, where to type it (your laptop,
files.zoology or mank03), the command, a real example from the run of
December 17, 2026 when the command has something to fill in, what a good
result looks like, and what to do if not.

**Anything in `<...>` is replaced, together with the angle brackets.** For
example, `<run folder>` becomes `2026-12-17_2`. Typing a placeholder as it
is does not work: bash reads `<` as "read from this file", so typing `<date>`
gave `-bash: date: No such file or directory`. The placeholders in this
part:

| Placeholder | What to write | Example (December 17, 2026) |
|---|---|---|
| `<user>` | Your username on the lab's servers | |
| `<run folder>` | The name of the run's folder in `~/bcbn/data/monthly/` | `2026-12-17_2` |
| `<download key>` | The GBIF download key | `0006179-261214114630708` |
| `<N>` | A step number | `2` |
| `<release>` | A Catalogue of Life release number | `316691` |
| `<list>` | The name of a list in `to_review/`, without `.csv` | `species_gone` |
| `<previous run folder>` | The full path of last month's run folder | |

**The run folder is named after the day it starts.** A second run on the
same day always gets `_2` at the end, a third `_3`, and so on. That is why
the examples say `2026-12-17_2`: on December 17, 2026, the first December
run was started, a problem was found, and that run was given up; a new run
was started the same day, so its folder is `2026-12-17_2`. In a normal
month the name is the date alone, like `2027-01-15`. To see the newest run
folders, on mank03:

```
ls -t ~/bcbn/data/monthly/ | head -3
```

The newest is on the first line.

**Where you are.** The prompt (the text before the cursor) tells you which
machine you are typing on:

| Machine | The prompt looks like |
|---|---|
| mank03 | `(bcbn) mank03:backend <user>$` (with the environment on, in `backend`) |
| files.zoology | `[<user>@files ~]$` |
| Your laptop, a Mac | `<user>@<computer> ~ %` |
| Your laptop, Windows with WSL (the Ubuntu terminal) | `<user>@<computer>:~$` |

**Long text opens in a reader.** `less`, `git diff`, `git log` and the
deploy's list of commits (Part 3) show long text one screen at a time. The
bottom line shows `:` (more to come) or `(END)`. Press the space bar for
the next page, `G` for the end, and `q` to leave. The command waits there
until you press `q`; the deploy, too, does nothing more until then.

## 1. What this does and where it runs

One script, `backend/pipeline/monthly_gbif_bcsee.py`, does the whole of
Part 1. It asks GBIF for every BC record, builds the species maps and cards,
adds BC's conservation statuses, compares the result with last month, and
writes a report you can read the next morning. It runs on the lab server
**mank03**, never on your laptop. Your laptop is only the terminal you type
in (on Windows: WSL, the Ubuntu terminal).

The script runs 14 steps in order. The numbers below are the script's own
numbers; you will see them in its report and need them to restart a run.
The third column says where each step is described in more detail: "GBIF"
is [backend/pipeline/gbif/README.md](../backend/pipeline/gbif/README.md)
and "BCSEE" is [backend/pipeline/bcsee/README.md](../backend/pipeline/bcsee/README.md).
RUN is the run folder, `~/bcbn/data/monthly/<run folder>`.

| Step | Name | In the READMEs | What it does | How long (Dec 2026) | What it makes |
|---|---|---|---|---|---|
| 1 | download | GBIF step 1 | Asks GBIF for all BC records, waits until GBIF has built the file, and downloads the zip (about 11 GB). | Not run on December 17 (the zip was ready). On December 16, GBIF took about 55 minutes to prepare the file (asked at 21:51, ready about 22:46), then the download of 11 GB took about 30 minutes. | `~/bcbn/data/gbif_dwca/<download key>.zip` and `<download key>.download.json` |
| 2 | download_checks | (new, in the script) | Checks the zip is complete and readable, compares its numbers with last month, and checks the Catalogue of Life release. | 0 s | `RUN/download_check.json` |
| 3 | col_names | GBIF step 3 | Downloads the Catalogue of Life names, only if this release's names are not on the server yet. | 0 s (the names were already there; fetching them took 44 s) | `~/bcbn/data/col/<release>/` |
| 4 | gbif_tables | GBIF step 2 | Unpacks the zip and keeps the records that pass BC's filters. The longest step. | 23 min | `RUN/gbif_tables/`: `bc_occurrence.parquet`, `bc_datasets.parquet`, `download_info.json` and more |
| 5 | duplicate_names | GBIF step 4a | Lists species names that have two species keys. | 34 s | `RUN/gbif_tables/duplicate_species_names.csv` |
| 6 | duplicate_lookup | GBIF step 4b | Looks those keys up in the Catalogue of Life. | 14 s | `RUN/gbif_tables/duplicate_species_lookup.csv` |
| 7 | key_merge | GBIF step 5 | Decides which pairs of keys are the same species. | 2 s | `RUN/gbif_tables/species_key_merge.csv` and `species_key_not_merged.csv` |
| 8 | species_tables | GBIF step 6 | Builds the species map table and the species cards. | 50 s | `RUN/species/species_card_gbif.parquet` and `species_hex.parquet` |
| 9 | hex_tables | GBIF step 7 | Builds the overview map's hexagon files. | 3 s | `RUN/hex/` and `RUN/frontend_data/bc_hex_r4.csv.gz` to `r7` |
| 10 | bcsee_pull | BCSEE step 8 | Downloads the province's BC Species and Ecosystems Explorer (BCSEE) list. | 23 s | `RUN/bcsee/bcsee_status.parquet` |
| 11 | bcsee_match | BCSEE step 9 | Matches each BCSEE name to a GBIF species. | 18 min (it asks GBIF about 25,666 names, four at a time) | `RUN/bcsee/bcsee_gbif_match.parquet` |
| 12 | bcsee_status | BCSEE step 10 | Puts the BC statuses of each species in one table. | 1 min | `RUN/bcsee/bcsee_status_by_gbif_species.parquet` |
| 13 | compare | (new, in the script) | Compares this run with the previous one and writes the lists to review. | 1 s | `RUN/compare.json` and `RUN/to_review/*.csv` |
| 14 | site_files | (new, in the script) | Puts every file the website needs in one folder, `site_files`. | 0 s | `RUN/site_files/` with `MANIFEST.txt` |

How long it takes: 45 minutes in the steps in December 2026, plus the time
GBIF needs to prepare and send the download (about 55 and 30 minutes on
December 16). Steps 4 and 11 print nothing for several minutes at a time.
This is normal: they are working.

Next: [2. First time only](#2-first-time-only) if you have never run it;
otherwise [3. Every month](#3-every-month).

## 2. First time only

Do these once. After that, go straight to section 3 every month.

### 2.1 Log in to mank03

It takes three logins, one after the other. Each one may ask for your
password.

**What it does:** logs you in to files.zoology, the lab's door to the
other servers.
**Where:** your laptop.

```
ssh <user>@files.zoology.ubc.ca
```

**Good result:** the prompt looks like `[<user>@files ~]$`.
**If not:** if the login is refused, check the username and password. On
a Mac a warning like `** WARNING: connection is not using a post-quantum
key exchange algorithm ... The server may need to be upgraded` is harmless:
the files server's SSH is older.

**What it does:** goes on from files.zoology to flex.
**Where:** files.zoology.

```
ssh flex
```

**Good result:** the prompt shows `flex`.
**If not:** if your account does not reach flex at all, you need access
from the department.

**What it does:** goes on from flex to mank03, where the update runs.
**Where:** flex.

```
ssh mank03
```

**Good result:** the prompt shows `mank03`. flex and mank03 share your home
folder; files.zoology has a home folder of its own, so files you make there
are not on mank03.
**If not:** if your account does not reach mank03, you need access from the
department.

TO CONFIRM: whether a new user's files.zoology account reaches flex and
mank03, and where that user's home folder is.

Next: [2.2](#22-turn-on-the-python-environment).

### 2.2 Turn on the Python environment

Every time you log in to mank03, run these two lines.

**What it does:** gets conda ready in this terminal (this does not change
your account's setup).
**Where:** mank03.

```
eval "$(conda shell.bash hook)"
```

**Good result:** no output.
**If not:** if it prints an error, check the prompt shows `mank03`.

**What it does:** turns on the `bcbn` environment, which has the right
Python and its packages.
**Where:** mank03.

```
conda activate bcbn
```

**Good result:** the prompt starts with `(bcbn)`.
**If not:** if it says the environment does not exist, build it first: see
"The very first time" below.

**What it does:** shows which Python is on.
**Where:** mank03.

```
python --version
```

**Good result:** `Python 3.11` and a number.
**If not:** if it says `Python 2.7`, the environment is not on: run the two
lines above again.

**Never run `conda init`.** It changes the shell setup of your account, and
the server is shared.

**The very first time.** Each person builds the `bcbn` environment once,
in their own account. The file that builds it comes with the code, so a
new person first does [2.3](#23-get-a-copy-of-the-code) (get the code),
then comes back here.

**What it does:** gets conda ready, then builds the `bcbn` environment from
the file in the code (Python 3.11 and DuckDB 0.10.3, as on mank03 in
December 2026).
**Where:** mank03.

```
eval "$(conda shell.bash hook)"
conda env create -f ~/bcbn/BCBN-Biodiversity-Dashboard/backend/environment-mank03.yml
```

**Good result:** conda lists the packages and ends with lines that tell how
to activate the environment. It can take several minutes.
**If not:** if it cannot download the packages, ask the server's admin.

**What it does:** turns on the new environment.
**Where:** mank03.

```
conda activate bcbn
```

**Good result:** the prompt starts with `(bcbn)`.
**If not:** check the step above ended without an error.

**What it does:** checks DuckDB is there, in the right version.
**Where:** mank03.

```
python -c "import duckdb; print(duckdb.__version__)"
```

**Good result:** `0.10.3`.
**If not:** if it says `No module named 'duckdb'`, the environment is not
on: run `conda activate bcbn` again.

Next: [2.3](#23-get-a-copy-of-the-code), or, if you came here from 2.3,
[2.4](#24-make-the-data-and-log-folders).

### 2.3 Get a copy of the code

**What it does:** makes the folder for the code and the data.
**Where:** mank03.

```
mkdir -p ~/bcbn
```

**Good result:** no output.
**If not:** ask for help.

**What it does:** copies the code from GitHub.
**Where:** mank03.

```
git clone https://github.com/BC-Biodiversity-Network/BCBN-Biodiversity-Dashboard.git ~/bcbn/BCBN-Biodiversity-Dashboard
```

**Good result:** git prints "Cloning into ..." and ends without an error.
**If not:** no key or login is needed: the repository is public and mank03
only reads from it. If git asks for a username or password, check the
address is the https one above.

Next: if this is your first time and the `bcbn` environment is not built
yet, go back to "The very first time" in [2.2](#22-turn-on-the-python-environment);
otherwise [2.4](#24-make-the-data-and-log-folders).

### 2.4 Make the data and log folders

**What it does:** makes the folder for the data and the folder for the
logs.
**Where:** mank03.

```
mkdir -p ~/bcbn/data ~/bcbn/logs
```

**Good result:** no output. The data goes in `~/bcbn/data`. On mank03 that
is a link to `/SciBorg/array0/<user>/bcbn/data`, the same folder; the
script's report and messages write it as `~/bcbn/data`. Temporary files go
in there too: `/tmp` on mank03 has only about 43 GB free, which is not
enough.
**If not:** ask for help: the data must not go anywhere else.

Next: [2.5](#25-save-your-gbif-login-in-a-private-file).

### 2.5 Save your GBIF login in a private file

The script asks GBIF for the download with your GBIF.org account. Make a
free account on gbif.org first if you have none. Your **GBIF username is
not your email address**; it is the name you log in with on gbif.org.

The file is `~/.gbif_credentials`, with exactly three lines:

```
USER=your_gbif_username
PASSWORD=your_gbif_password
EMAIL=the_address_gbif_writes_to_when_the_download_is_ready
```

**What it does:** opens the file in the nano editor, so the password never
lands in your shell history.
**Where:** mank03.

```
nano ~/.gbif_credentials
```

Type the three lines, then press Ctrl+O, Enter (to save) and Ctrl+X (to
leave).
**Good result:** you are back at the prompt.
**If not:** if nano is not there, ask for help; do not write the password
with `echo`.

**What it does:** makes the file readable by you only.
**Where:** mank03.

```
chmod 600 ~/.gbif_credentials
```

**Good result:** no output.
**If not:** check the file name.

**What it does:** checks who can read the file, without showing what is
inside.
**Where:** mank03.

```
ls -l ~/.gbif_credentials
```

**Good result:** the line starts with `-rw-------`.
**If not:** if it shows more letters after the first `rw`, run the `chmod`
line again. The script refuses the file if anyone but you can read it.

The script never prints, logs or saves the password or the email. It hands
them to GBIF's step only.

Next: [2.6](#26-the-very-first-run-of-a-new-person).

### 2.6 The very first run of a new person

The script compares each run with the previous one, and looks for it in
`~/bcbn/data/monthly/` of **your own** account. If you have never run it,
that folder is empty, and the script stops with "No previous run found".
See "Which run is the previous one" in section 3.3.

Next: [3. Every month](#3-every-month).

## 3. Every month

### 3.1 Get ready

1. Log in to mank03 (the three `ssh` lines in 2.1).

2. Turn on the environment (the two lines in 2.2).
   **Good result:** the prompt starts with `(bcbn)`.

3. **What it does:** goes to the code folder.
   **Where:** mank03.

   ```
   cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend
   ```

   **Good result:** the prompt looks like `(bcbn) mank03:backend <user>$`.
   **If not:** if the folder does not exist, do 2.3 first.

4. **What it does:** gets the newest version of the code.
   **Where:** mank03.

   ```
   git pull
   ```

   **Good result:** "Already up to date." or a list of changed files.
   **If not:** if git says your local changes would be overwritten, stop:
   do not force it. Someone changed files in this copy by hand, and that
   must be sorted out first.

5. **What it does:** shows how much room is left on the data disk.
   **Where:** mank03.

   ```
   df -h ~/bcbn/data
   ```

   **Good result:** well over 100 GB in the "Avail" column. The run needs
   about 11 GB for the zip, about 60 GB of temporary space while it unpacks
   the zip, and a few GB for the results.
   **If not:** if there is less, see "Not enough disk space" in section 4.

Next: [3.2](#32-look-at-the-plan-first-dry-run).

### 3.2 Look at the plan first (dry run)

A dry run prints what the script would do, with the real folders, and does
nothing. Run it from `backend` (3.1).

**A normal month (GBIF makes a new download).**

**What it does:** prints the plan for a run that asks GBIF for a new
download.
**Where:** mank03.

```
python pipeline/monthly_gbif_bcsee.py --dry-run
```

**Good result:** check these lines in what it prints:

- `Run folder:` a new folder, `~/bcbn/data/monthly/` and today's date (with
  `_2` at the end if you already ran it today). This is the run folder; this
  guide calls it RUN.
- `Download: a new GBIF download (needs the GBIF login)`.
- `GBIF login: user ...`: your GBIF username, from `~/.gbif_credentials`.
- `Previous run:` last month's run folder, and below it last month's
  Catalogue of Life release.
- `DuckDB: --memory-limit 8GB --threads 4 --temp-dir .../tmp`: the
  temporary folder must be inside the run folder, not `/tmp`.
- Then the 14 steps in order. For a new download, the download key and the
  release are not known yet, so some commands show `<KEY from step 1>` and
  `<RELEASE from step 2>`. That is normal.

**If not:** "No previous run found": read 3.3. "GBIF login problem": see
section 4. Another error: see section 4.

**The zip is already downloaded.** When the zip and its
`<download key>.download.json` are already in `~/bcbn/data/gbif_dwca/`, the
run can skip step 1 with `--zip`.

**What it does:** prints the plan for a run on a zip that is already
there.
**Where:** mank03.

```
python pipeline/monthly_gbif_bcsee.py --zip ~/bcbn/data/gbif_dwca/<download key>.zip --dry-run
```

**Example (December 17, 2026):** that run also needed `--previous-flat`
(3.3):

```
python pipeline/monthly_gbif_bcsee.py --zip ~/bcbn/data/gbif_dwca/0006179-261214114630708.zip --previous-flat ~/bcbn/data --dry-run
```

**Good result** (the start, December 17, 2026):

```
Run folder:   ~/bcbn/data/monthly/2026-12-17_2 (would be made)
Download:     the zip ~/bcbn/data/gbif_dwca/0006179-261214114630708.zip
Previous run: ~/bcbn/data (flat, --previous-flat)
              download 0009771-260928105237408, 42,793,548 records
...
This download's Catalogue of Life release: 316691 (from 0006179-261214114630708.download.json)
  It differs from the previous run's: the real run would stop at step 2 (unless --accept-col-release 316691).
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

The last line only says that the real run will stop at step 2. That is
expected when GBIF has moved to a new release (3.6).
**If not:** "The zip does not exist": check the download key with
`ls ~/bcbn/data/gbif_dwca/`. "must sit next to the zip": the
`.download.json` file is missing; it is written by step 1, so the zip must
come from a run of step 1.

Next: [3.3](#33-which-run-is-the-previous-one) if the dry run said "No
previous run found" or you did not run last month; otherwise
[3.4](#34-start-the-real-run).

### 3.3 Which run is the previous one

The script compares this run with the previous one: record counts, species,
datasets, and the Catalogue of Life release (section 3.6). It chooses the
previous run like this:

- **No option:** the newest folder in your own `~/bcbn/data/monthly/`
  whose `report.md` says it ended well. Runs that stopped or failed are
  skipped. This is enough when you also ran last month. The run of
  December 17, 2026 (`2026-12-17_2`) ended well, so the next run in the same
  account finds it on its own.
- **`--previous-run <previous run folder>`:** last month's run folder, given
  by hand. This is the normal choice when you did not run last month: the
  folder may belong to another person, but you must be able to read it.
- **`--previous-flat ~/bcbn/data`:** only for the very first run on the old
  October 2026 layout (December 2026), which compared with the October 2026
  files kept loose in `~/bcbn/data`. You should not need it again.
- **`--no-previous`:** compare with nothing. This is not recommended,
  except for a new person's first run (see below). You lose two things:
  the comparison with last month (no lists of species, images or datasets
  that changed), and the Catalogue of Life check (a new release would not
  stop the run, so nobody is warned that species keys may have changed).

If no previous run is found and none of these options is given, the script
stops at once and lists these three choices, in the same order, each with
its dry run ready to copy. **Good result** of that message (the start,
December 2026):

```
No previous run found: no folder in ~/bcbn/data/monthly has a report that says it ended well. Choose one of these:
```

The full commands for each choice follow. Each first as a dry run, then as
the real run (3.4). To also use a zip that is already downloaded, add
`--zip ~/bcbn/data/gbif_dwca/<download key>.zip` after the script's name.

**Last month's run of another person.**

**What it does:** the dry run, compared with the folder you give.
**Where:** mank03, in `backend`.

```
python pipeline/monthly_gbif_bcsee.py --previous-run <previous run folder> --dry-run
```

**Example:** none from December 2026 (that run used `--previous-flat`).
Last month's folder of another person looks like
`/SciBorg/array0/<their user>/bcbn/data/monthly/2026-12-17_2`.
The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.
**Good result:** `Previous run:` shows that folder, then the plan.
**If not:** "The previous run's folder does not exist": check the path with
`ls`; you may not be allowed to read it.

**What it does:** the real run, compared with the folder you give.
**Where:** mank03, in `backend`.

```
nohup python -u pipeline/monthly_gbif_bcsee.py --previous-run <previous run folder> > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Good result:** a line like `[1] 192008` and the prompt back; then follow
the log (3.5).
**If not:** `-bash: ...: No such file or directory`: a placeholder is still
in the line (section 4).

**The very first run, December 2026 only.**

**What it does:** the dry run, compared with the October 2026 files.
**Where:** mank03, in `backend`.

```
python pipeline/monthly_gbif_bcsee.py --previous-flat ~/bcbn/data --dry-run
```

**Example (December 17, 2026):** with the zip already downloaded, as in
3.2.
**Good result:** `Previous run: ~/bcbn/data (flat, --previous-flat)` and
the October download, as in 3.2.
**If not:** you should not need this option again; use one of the others.

**What it does:** the real run, compared with the October 2026 files.
**Where:** mank03, in `backend`.

```
nohup python -u pipeline/monthly_gbif_bcsee.py --previous-flat ~/bcbn/data > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Example (December 17, 2026):** the zip was already downloaded:

```
nohup python -u pipeline/monthly_gbif_bcsee.py --zip ~/bcbn/data/gbif_dwca/0006179-261214114630708.zip --previous-flat ~/bcbn/data > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Good result:** a line like `[1] 192008` and the prompt back; then follow
the log (3.5).
**If not:** see section 4.

**No previous run (only for a new person's first run).**

**What it does:** the dry run, compared with nothing.
**Where:** mank03, in `backend`.

```
python pipeline/monthly_gbif_bcsee.py --no-previous --dry-run
```

**Good result:** `Previous run: none (none, --no-previous)`, then the plan.
**If not:** use one of the other two choices if you can.

**What it does:** the real run, compared with nothing.
**Where:** mank03, in `backend`.

```
nohup python -u pipeline/monthly_gbif_bcsee.py --no-previous > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Good result:** a line like `[1] 192008` and the prompt back; then follow
the log (3.5).
**If not:** see section 4.

**A new person's first run.** Run folders stay in each person's own
`~/bcbn/data/monthly` on mank03. So a person's first run uses
`--no-previous` (above), unless the previous person's `bcbn` folder was
copied into their account. Then give that copied run folder with
`--previous-run <previous run folder>`, for example:

```
--previous-run ~/bcbn/data/monthly/2026-12-17_2
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

Next: [3.4](#34-start-the-real-run).

### 3.4 Start the real run

The run can take many hours, so it runs in the background and keeps going
after you log out. Make sure you are in
`~/bcbn/BCBN-Biodiversity-Dashboard/backend` with the environment on (3.1).

What each part of the line means:

- `nohup` keeps the run going when you log out.
- `-u` makes Python write each line to the log at once, so you can follow
  it.
- Options, if any, go after the script's name and before the `>`.
- `> ~/bcbn/logs/monthly_$(date +%F).log 2>&1` sends everything it prints,
  errors included, to a log file. `$(date +%F)` needs no editing: the shell
  writes today's date there, like `monthly_2026-12-17.log`. So the same
  words only find this log on the day the run started (3.5). A second run on
  the same day writes over the first run's log (each step's own log in
  `RUN/logs/` stays).
- `&` runs it in the background, so you get your prompt back.

Pick the line that fits this month.

**A normal month.**

**What it does:** starts the run: a new GBIF download, compared with the
newest run of yours that ended well.
**Where:** mank03, in `backend`.

```
nohup python -u pipeline/monthly_gbif_bcsee.py > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Good result:** the terminal prints a line like `[1] 192008` (a job
number and the process id) and gives you the prompt back.
**If not:** if it prints `-bash: ...: No such file or directory`, a
placeholder is still in the line (section 4).

**The zip is already downloaded.**

**What it does:** starts the run on the zip already in
`~/bcbn/data/gbif_dwca/`, skipping step 1.
**Where:** mank03, in `backend`.

```
nohup python -u pipeline/monthly_gbif_bcsee.py --zip ~/bcbn/data/gbif_dwca/<download key>.zip > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Example (December 17, 2026):** that run also needed `--previous-flat`,
so its line is under "The very first run" below.
**Good result:** the terminal prints a line like `[1] 192008` (a job
number and the process id) and gives you the prompt back.
**If not:** if it prints `-bash: ...: No such file or directory`, a
placeholder is still in the line (section 4).

**Last month was run by someone else.**

**What it does:** starts the run, compared with their run folder (3.3).
**Where:** mank03, in `backend`.

```
nohup python -u pipeline/monthly_gbif_bcsee.py --previous-run <previous run folder> > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Example:** none from December 2026; the folder's shape is in 3.3.
**Good result:** the terminal prints a line like `[1] 192008` (a job
number and the process id) and gives you the prompt back.
**If not:** if it prints `-bash: ...: No such file or directory`, a
placeholder is still in the line (section 4).

**The very first run (December 2026 only).**

**What it does:** starts the run, compared with the October 2026 files.
**Where:** mank03, in `backend`.

```
nohup python -u pipeline/monthly_gbif_bcsee.py --previous-flat ~/bcbn/data > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Example (December 17, 2026):**

```
nohup python -u pipeline/monthly_gbif_bcsee.py --zip ~/bcbn/data/gbif_dwca/0006179-261214114630708.zip --previous-flat ~/bcbn/data > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

**Good result:** the terminal prints a line like `[1] 192008` (a job
number and the process id) and gives you the prompt back.
**If not:** if it prints `-bash: ...: No such file or directory`, a
placeholder is still in the line (section 4).

Then check that it started.

**What it does:** shows the last lines of today's log.
**Where:** mank03.

```
tail ~/bcbn/logs/monthly_$(date +%F).log
```

**Good result:** a line `Run folder: ~/bcbn/data/monthly/<run folder>` and
then `=== Step 1 download: Ask GBIF for the download and save the zip`
with the date and time. With `--zip`, the next line is
`skipped: the zip was given with --zip (...)`, and step 2 follows.
**If not:** if the log is still almost empty right after starting, wait
half a minute and run `tail` again. If it shows an error, see section 4.

You can now log out (type `exit` three times). GBIF also sends an email to
the address in your credentials file when the download is ready.

Next: [3.5](#35-check-on-it).

### 3.5 Check on it

Log in again (2.1), and turn on the environment (2.2).

**What it does:** shows the last 30 lines of today's log.
**Where:** mank03.

```
tail -n 30 ~/bcbn/logs/monthly_$(date +%F).log
```

**Good result:** the newest lines of the run. While step 1 waits for GBIF,
it writes a line every 5 minutes, like `14:05  RUNNING  (45 min waited)`.
Steps 4 and 11 print nothing for several minutes at a time: that is normal.
In December 2026, step 4 printed:

```
[0:00:01] Extracting occurrence.txt...
[0:02:42] Converting occurrence.txt to bc_clean's columns and types...
Records by occurrenceStatus:
  DETECTED   42,092,995
Records by the first filter that removes them:
  kept                            40,078,406
  no species-level id              1,448,524
  outside the exact BC boundary      283,103
  coordinate-quality issue           265,179
  fossil or living specimen           17,783
passed in 23 min
```

and step 11 printed `1,000 of 25,666 asked`, then the same line every
thousand, then `passed in 18 min`.
**If not:** if it says `No such file or directory`, the run did not start
today: find its log with the next command.

**What it does:** lists the three newest logs, newest first, to find a log
of another day or of a run that went on after a stop.
**Where:** mank03.

```
ls -t ~/bcbn/logs/ | head -3
```

**Good result:** names like `monthly_2026-12-17.log`. Use the first one in
the commands below in place of `monthly_$(date +%F).log`.
**If not:** if it is empty, the run was never started (3.4).

**After a stop and a resume (3.6), the run writes to a new log**, named
after the step it went on from: `monthly_<run folder>_from_step_<N>.log`.
Follow that one, not the first log: the first log ends at the stop and
never grows again. Every `tail` below works on the new log when you put
its name in place of `monthly_$(date +%F).log`.

**What it does:** shows the log as it grows.
**Where:** mank03.

```
tail -f ~/bcbn/logs/monthly_$(date +%F).log
```

**Example (December 17, 2026), the log after going on from step 2:**

```
tail -f ~/bcbn/logs/monthly_2026-12-17_2_from_step_2.log
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** new lines appear as the run goes on. `tail -f` never stops
by itself: when the last line is `Ended well`, `STOPPED` or `FAILED`, the
run is over; press Ctrl+C. Ctrl+C stops only the watching, never the run.
**If not:** if nothing new appears for a long time, check that the run is
still going (next command).

**What it does:** shows whether the run is still going.
**Where:** mank03.

```
pgrep -af monthly_gbif_bcsee
```

**Good result:** one line with the `python ... monthly_gbif_bcsee.py`
command.
**If not:** no output means the run has ended: look at the last lines of
the log.

**What it does:** opens the report, which is rewritten after every step, so
you can read it at any time.
**Where:** mank03.

```
less ~/bcbn/data/monthly/<run folder>/report.md
```

**Example (December 17, 2026):**

```
less ~/bcbn/data/monthly/2026-12-17_2/report.md
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** the report opens; use the arrow keys or the space bar to
scroll; press q to leave. Near the top it says `**Result:** still running
(now at step N).`, `ended well.`, `stopped at step N` or `failed at step N`.
**If not:** if `less` says the file does not exist, check the run folder's
name with `ls -t ~/bcbn/data/monthly/ | head -3`.

The last line of the log also tells you how the run ended:

- `Ended well. Report: ...`, then the line
  `Next: copy the site files to your laptop (Part 1, 3.8), then Part 2. Don't deploy yet: ...`
  (section 3.7);
- `STOPPED: ...` (section 3.6, a new Catalogue of Life release or fewer
  records kept);
- `FAILED at step N ...` (section 3.6, a failed step).

Next: [3.7](#37-when-it-ends) when it ended well;
[3.6](#36-when-it-stops) when it stopped or failed.

### 3.6 When it stops

**In short:** read why it stopped, then copy the line at the top of the
report and paste it; then go back to 3.5 and follow the new log. A stopped
run never starts over. However you find and fix the cause, go on with the
line the script printed. You do not start over: it runs the step that
stopped again, and every step after it. When it ends well, go on as if the
first run had ended well (3.7).

**Step 1, read why.**

**What it does:** opens the report.
**Where:** mank03.

```
less ~/bcbn/data/monthly/<run folder>/report.md
```

**Example (December 17, 2026):**

```
less ~/bcbn/data/monthly/2026-12-17_2/report.md
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** the first lines give the Result line, like
`**Result:** stopped at step 2 (download_checks). The Catalogue of Life
release changed from 315557 to 316691.`, then the line to paste. Use the
arrow keys or the space bar to scroll; press q to leave.
**If not:** check the run folder's name with
`ls -t ~/bcbn/data/monthly/ | head -3`.

**Step 2, decide.**

| What the Result line says | What it means | Before you paste |
|---|---|---|
| stopped at step 2: the Catalogue of Life release changed | GBIF has moved to a new release of the species names, so many species keys may change. | Usually go on: GBIF has already moved, and the line accepts the new release. Read "To review" carefully at the end (3.7). |
| stopped at step 5: the records kept fell (after step 4) | Step 4 kept more than 10% fewer records than last month. This is rarely real. | Do **not** paste until you know why. Read `RUN/logs/04_gbif_tables.log`: "Records by occurrenceStatus" and "Records by the first filter that removes them" show where the records went. Ask if you are unsure. |
| failed at step N | A step ended with an error. | Fix the cause first (section 4). If an outside website did not answer, wait an hour, then paste. Pasting without a fix fails again. |
| failed at step 1, while waiting for GBIF | The run stopped before the download was ready. | Just paste: it picks up the same download. |

If you are not sure, do not paste. Ask first.

**Step 3, paste.**

The report gives the line to paste, under its Result line, and the end of
the log gives it too. Right under the line, both say:
`You do not need to start over: this runs the step that stopped again, and every step after it.`
Its shape:

> `cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend && nohup python -u pipeline/monthly_gbif_bcsee.py --run-dir ~/bcbn/data/monthly/<run folder> --from-step <N> > ~/bcbn/logs/monthly_<run folder>_from_step_<N>.log 2>&1 &`
>
> This only shows the shape. Do not type it: copy the real line from your report.

**What it does:** goes to the code folder and starts the run again from the
step that stopped, in the background, with a new log.
**Where:** mank03, with the environment on (2.2).
**Example (December 17, 2026)**, the line the report gave after the stop
at step 2:

```
cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend && nohup python -u pipeline/monthly_gbif_bcsee.py --run-dir ~/bcbn/data/monthly/2026-12-17_2 --from-step 2 --accept-col-release 316691 > ~/bcbn/logs/monthly_2026-12-17_2_from_step_2.log 2>&1 &
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** `[1] 192008` (another number for you) and the prompt back.
**If not:** if it prints `SyntaxError`, the environment is not on (2.2).
If it says "Cannot start at step N", an earlier step has no `.done` file;
the message says where to start instead.

**Step 4, follow the new log.** Go back to 3.5 and use `tail -f` on the
new log. Example (December 17, 2026):
`~/bcbn/logs/monthly_2026-12-17_2_from_step_2.log`, where step 2 now
printed:

```
The release changed and 316691 was accepted with --accept-col-release.
passed in 0 s
```

**The three stops of December 2026, as examples.**

1. **Step 2, a new Catalogue of Life release.** The log ended with:

   ```
   Size: 10,995,261,240 bytes; GBIF says 10,995,261,240
   occurrence.txt: 55.54 GB unpacked
   Records fell by more than 1%: 42,793,548 -> 42,092,995
   The Catalogue of Life release changed from 315557 to 316691.
   STOPPED: The Catalogue of Life release changed from 315557 to 316691.
   ```

   The report had a section "The Catalogue of Life release changed". The
   run went on from step 2 with `--accept-col-release 316691` (the line
   above).

2. **Step 10, the BCSEE file changed its format.** The province's file no
   longer had the sheet the script looked for, so step 10 failed. This
   needed a change in the code (now made: the script finds the data sheet
   by its headings). After the fix was in git, `git pull` on mank03 (3.1)
   and the line from the report went on from step 10.

3. **Step 12, a hand-checked BCSEE row no longer fit.** The row
   `IIHEMK7040 -> VF86D` of `bcsee_gbif_overrides.csv` named a key that was
   not a species of this run. In release 316691, Cymus coriacipennis has one
   accepted key, N4SM3, which GBIF now matches by itself, so the row was no
   longer needed. It was deleted from `bcsee_gbif_overrides.csv` (in git),
   committed, pulled on mank03 with `git pull`, and the run went on from
   step 12.

In all three, the cause was fixed in a different way (going on with the new
release, a change in the code, a row deleted from a hand-checked list), and
each time the run went on with the line the script printed.

**Details, only if you need them.**

- **The `.done` files.** Each step that ends well leaves a small file in
  `RUN/steps/` (like `04_gbif_tables.done`), and each step's full output is
  in `RUN/logs/`. That is why a run goes on from the step that stopped.
- **What each part of the line means.**
  - `--run-dir` is the run folder to go on with. The script remembers that
    run's download and previous run, so do not give `--key`, `--zip`,
    `--data-root` or a previous run with it.
  - `--from-step N` runs step N again and every step after it. Every step
    before N must have its `.done` file; if one is missing, the script says
    which and where to start instead. Without `--from-step`, it goes on from
    the first step that has no `.done` file.
  - `--accept-col-release <release>` goes on with the new Catalogue of Life
    release. It must be the new release number exactly; any other number
    stops the run again. With it, step 3 downloads the new release's names
    (a few hundred MB, once). The later steps then check the hand-checked
    lists against the new release on their own: step 7 stops if a
    hand-checked species merge no longer fits it, and step 12 stops if a
    hand-checked BCSEE key is no longer a species of this run.
  - `--accept-record-drop` goes on although step 4 kept more than 10% fewer
    records. Use it only when you know why (the table above).
  - `> ~/bcbn/logs/monthly_<run folder>_from_step_<N>.log` is the new log
    (3.5).
  - Below the line, the report also gives the same command without
    `nohup`, to run it in the open and watch it (it stops if you log out).
- **Step 1 stopped while waiting for GBIF.** Once GBIF has accepted the
  request, the script saves the download key in the run folder at once (the
  log shows `Download key: ...`). Going on with `--run-dir ... --from-step 1`
  picks up that same download: it does not ask GBIF for a new one, and does
  not need the GBIF login.
- **A new run from a download key.** If you have a download key but no run
  folder for it (for example, you asked GBIF by hand):

  **What it does:** starts a new run with that download.
  **Where:** mank03, in `backend`.

  ```
  nohup python -u pipeline/monthly_gbif_bcsee.py --key <download key> > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
  ```

  **Example (the December 2026 download):**

  ```
  nohup python -u pipeline/monthly_gbif_bcsee.py --key 0006179-261214114630708 > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
  ```

  **Good result:** the same as in 3.4.
  **If not:** see section 4.
- **A new run from a zip.** If the zip is already downloaded (in
  `~/bcbn/data/gbif_dwca/`, with its `<download key>.download.json` next to
  it), start a new run that skips step 1, with the `--zip` line of 3.4.
- **A stopped run you leave for a new one.** Keep its folder and its
  report; the next run does not take it as the previous run, because it did
  not end well. Delete only its temporary folder, which can be very large:

  **What it does:** deletes the temporary folder of the old run.
  **Where:** mank03.

  ```
  rm -r ~/bcbn/data/monthly/<run folder>/tmp
  ```

  **Example:** `rm -r ~/bcbn/data/monthly/2026-12-17/tmp` (the first run of
  December 17, 2026, left for `2026-12-17_2`).
  **Good result:** no output.
  **If not:** "No such file or directory": there is no `tmp` folder left,
  so there is nothing to delete. Never delete anything else.

Next: after pasting the line, back to [3.5](#35-check-on-it), with the new
log.

### 3.7 When it ends

The log ends with these two lines, and the script has deleted the run's
temporary folder `RUN/tmp`:

```
Ended well. Report: ~/bcbn/data/monthly/<run folder>/report.md
Next: copy the site files to your laptop (Part 1, 3.8), then Part 2. Don't deploy yet: the dataset links still point to last month's species keys, and the API would refuse to start until Part 2 rebuilds them.
```

**What it does:** opens the report.
**Where:** mank03.

```
less ~/bcbn/data/monthly/<run folder>/report.md
```

**Example (December 17, 2026):**

```
less ~/bcbn/data/monthly/2026-12-17_2/report.md
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** the top of the report says:

```
**Result:** ended well.
```

and, further down the summary:

```
- Total time: 1 h 30 min, of which 45 min in the steps. The rest is time between a stop and the restart.
```

Use the arrow keys or the space bar to scroll; press q to leave.
**If not:** if the Result line says `stopped` or `failed`, see 3.6.

It has these sections:

- **Summary** (at the top): ended well or not, start and end times, the
  GBIF download key and its DOI, and the Catalogue of Life release.
- **Steps:** a table with each step's result, time and two or three key
  numbers (records, species, rows).
- **Download checks:** the zip's size against GBIF's, and the record count
  and file sizes against last month. A smaller zip alone is not a problem
  (GBIF may compress better); a fall in records of more than 1% is listed
  under "To review".
- **Compared with the previous run:** species with a card, gone and new,
  lost images, datasets, BCSEE matches.
- **Within this run:** species whose records fell sharply between the two
  latest complete years. This compares two years of this run's own records,
  not this run with last month's.
- **To review:** the lists below.
- **Problems met:** every warning the steps printed, and any outside
  service that did not answer.
- **Site files:** the files for the website (section 3.8).

**What it does:** prints only the part of the report from "Compared with
the previous run" to the end, to send it to someone.
**Where:** mank03.

```
sed -n '/## Compared with the previous run/,$p' ~/bcbn/data/monthly/<run folder>/report.md
```

**Example (December 17, 2026):**

```
sed -n '/## Compared with the previous run/,$p' ~/bcbn/data/monthly/2026-12-17_2/report.md
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** the report from the line `## Compared with the previous
run` to its end, in the terminal, ready to copy.
**If not:** if it prints nothing, the run has not reached step 13 yet.

**The lists to review.** Each one has a CSV file in `RUN/to_review/`. A list
that is empty says "none" and has no file.

**What it does:** goes to the folder of the lists.
**Where:** mank03.

```
cd ~/bcbn/data/monthly/<run folder>/to_review
```

**Example (December 17, 2026):**

```
cd ~/bcbn/data/monthly/2026-12-17_2/to_review
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** no output; the prompt shows `to_review`.
**If not:** check the run folder's name with
`ls -t ~/bcbn/data/monthly/ | head -3`.

**What it does:** lists the lists that are not empty.
**Where:** mank03, in `to_review`.

```
ls
```

**Good result:** names like `species_gone.csv  species_new.csv`.
**If not:** if it is empty, every list is empty: nothing to review.

**What it does:** shows the first 14 rows of one list (the first line is
the column names).
**Where:** mank03, in `to_review`.

```
head -15 <list>.csv
```

**Example (December 17, 2026):**

```
head -15 species_gone.csv
```

**Good result:** the column names, then the rows, biggest first.
**If not:** check the name with `ls`.

**What it does:** shows a whole list as a tidy table.
**Where:** mank03, in `to_review`.

```
column -s, -t < <list>.csv | less -S
```

**Example (December 17, 2026):**

```
column -s, -t < species_gone.csv | less -S
```

**Good result:** the list in columns. Use the arrow keys (left and right
too) or the space bar to scroll; press q to leave.
**If not:** a value with a comma in it (some dataset titles) shifts its row
to the right; `head` shows the row exactly as it is.

What to do with each list, with what the December 2026 lists held:

| List (CSV) | What to do | December 2026 |
|---|---|---|
| `download_records_fell.csv` | Check on gbif.org whether a large dataset left or was reprocessed before using this download. | |
| `species_keys_not_merged.csv` | Usually not empty. Read the rule that kept each pair apart; nothing to do unless a pair is clearly one species. | 1: Cyathus striatus, a fungus and an insect with the same name, rightly kept apart. |
| `lookup_errors.csv` | "not in this Catalogue of Life release" means the key may have changed; other errors mean try the run again later from step 6. | |
| `hand_rows_no_longer_match.csv` | A hand-checked row no longer fits the new data. Someone who knows the code must check and fix it before the run can go on. | 1: the Cooper's Hawk manual merge row `VP2T6 -> CVW5J`, skipped because GBIF now files those records under CVW5J itself. Remove the row from `species_key_merge_manual.csv` (in git). |
| `bcsee_not_joined.csv` | Usually not empty: BCSEE names with no safe GBIF match (close spellings, placeholder names like "sp. 9"). Look at the close spellings. | |
| `species_gone.csv` | Check the biggest ones: a merge, a new Catalogue of Life key, or a dataset that left. | 1,747, mostly the same species under a new key after the Catalogue of Life change (Mareca americana 3Y3C6 became VJFB9; Beringraja rhina became Caliraja rhina). |
| `species_new.csv` | Glance at the biggest ones; usually nothing to do. | 1,989, mostly the same species as in `species_gone.csv`, under their new keys. |
| `species_lost_image.csv` | Check whether the image's record or dataset left, or its licence changed. | |
| `datasets_left.csv` | Check on gbif.org whether the dataset was removed or moved; report the big ones. | 3, with 9, 5 and 5 records. |
| `datasets_fell.csv` | Datasets that lost more than 10% and more than 1,000 records. Check on gbif.org whether the publisher removed records. | |
| `species_year_fell.csv` | Species whose records fell by more than half (and more than 1,000) between the two latest complete years of this run. Check whether records went missing or moved to another key, like the Cooper's Hawk in 2025. | 4, from 2024 to 2025: three Pandalus shrimps and the Dungeness crab, probably a survey not yet published for 2025. |

When species keys change, an old link to a species page with the old key
(for example one saved or shared before the change) no longer finds the
species.

TO CONFIRM: who to contact when a list needs someone who knows the code
(for example `hand_rows_no_longer_match.csv`).

Next: [3.8](#38-copy-the-site-files-to-your-laptop).

### 3.8 Copy the site files to your laptop

The run puts every file the website needs in `RUN/site_files/`, with a list
of them, `MANIFEST.txt`. A direct copy from the laptop through files.zoology
to flex (`scp` or `ssh -J`) fails at flex, so it takes two copies: from flex
to files.zoology, then from files.zoology to your laptop.

1. **What it does:** takes you back from mank03 to files.zoology.
   **Where:** mank03.
   Type `exit` twice (mank03 to flex, then flex to files.zoology). If you
   are on your laptop instead, log in to files.zoology only (do not go on
   to flex):

   ```
   ssh <user>@files.zoology.ubc.ca
   ```

   **Good result:** the prompt shows `files`, like `[<user>@files ~]$`.
   **If not:** if it still shows `mank03` or `flex`, type `exit` again.

2. **What it does:** makes a transfer folder on files.zoology.
   **Where:** files.zoology.

   ```
   mkdir -p ~/bcbn_transfer
   ```

   **Good result:** no output.
   **If not:** check the prompt shows `files`.

3. **What it does:** copies the site files from mank03's disk (flex sees
   the same home folder) to files.zoology.
   **Where:** files.zoology. Not mank03: there it fails with
   `ssh: Could not resolve hostname flex: Name or service not known`.

   ```
   scp -r 'flex:~/bcbn/data/monthly/<run folder>/site_files' ~/bcbn_transfer/site_files_<run folder>
   ```

   **Example (December 17, 2026):**

   ```
   scp -r 'flex:~/bcbn/data/monthly/2026-12-17_2/site_files' ~/bcbn_transfer/site_files_2026-12-17_2
   ```

   The `_2` is there only because the December run was started twice that
   day; in a normal month the name is the date alone, like `2027-01-15`.

   **Good result:** one line per file, each at 100%.
   **If not:** if it asks for your password, type the one you use on flex.
   If it says `Could not resolve hostname flex`, you are on the wrong
   machine: go back to step 1.

4. **What it does:** makes a folder on your laptop for the site files,
   outside the code repository.
   **Where:** your laptop. Log out of files.zoology first (`exit`); the
   prompt then looks like `<user>@<computer> ~ %`.

   ```
   mkdir -p ~/bcbn_site_files
   ```

   **Good result:** no output.
   **If not:** check the prompt is your laptop's.

5. **What it does:** copies the folder from files.zoology to your laptop.
   **Where:** your laptop. On a Mac, use a terminal that is allowed to read
   the Desktop folder if that is where your repository is (the VS Code
   terminal was; another terminal app was not).

   ```
   scp -r '<user>@files.zoology.ubc.ca:~/bcbn_transfer/site_files_<run folder>' ~/bcbn_site_files/
   ```

   **Example (December 17, 2026):** the folder on the Mac became
   `~/bcbn_site_files/site_files_2026-12-17_2`:

   ```
   scp -r '<user>@files.zoology.ubc.ca:~/bcbn_transfer/site_files_2026-12-17_2' ~/bcbn_site_files/
   ```

   The `_2` is there only because the December run was started twice that
   day; in a normal month the name is the date alone, like `2027-01-15`.

   **Good result:** one line per file, each at 100%. On a Mac it may first
   print `** WARNING: connection is not using a post-quantum key exchange
   algorithm ... The server may need to be upgraded`: this is harmless; the
   files server's SSH is older.
   **If not:** if it asks for a password again and again, see section 4.

6. **What it does:** checks every file against the list. `MANIFEST.txt`
   has one line per file, with tabs between the file's name, its size, its
   sha256 checksum and the step that made it; the first line is a header.
   **Where:** your laptop. First go into the folder:

   ```
   cd ~/bcbn_site_files/site_files_<run folder>
   ```

   **Example (December 17, 2026):**

   ```
   cd ~/bcbn_site_files/site_files_2026-12-17_2
   ```

   The `_2` is there only because the December run was started twice that
   day; in a normal month the name is the date alone, like `2027-01-15`.

   Then, on a Mac:

   ```
   tail -n +2 MANIFEST.txt | awk -F'\t' '{print $3 "  " $1}' | shasum -a 256 -c
   ```

   On Linux or WSL:

   ```
   tail -n +2 MANIFEST.txt | awk -F'\t' '{print $3 "  " $1}' | sha256sum -c
   ```

   **Good result:** 8 lines, each ending in `OK`:

   ```
   species_card_gbif.parquet: OK
   species_hex.parquet: OK
   download_info.json: OK
   bcsee_status_by_gbif_species.parquet: OK
   frontend_public_data/bc_hex_r4.csv.gz: OK
   frontend_public_data/bc_hex_r5.csv.gz: OK
   frontend_public_data/bc_hex_r6.csv.gz: OK
   frontend_public_data/bc_hex_r7.csv.gz: OK
   ```

   **If not:** if any line says `FAILED`, that file was damaged on the way:
   copy the folder again (steps 3 and 5).

7. **What it does:** deletes the transfer copy on files.zoology, once the
   check passes.
   **Where:** your laptop.

   ```
   ssh <user>@files.zoology.ubc.ca 'rm -r ~/bcbn_transfer/site_files_<run folder>'
   ```

   **Example (December 17, 2026):**

   ```
   ssh <user>@files.zoology.ubc.ca 'rm -r ~/bcbn_transfer/site_files_2026-12-17_2'
   ```

   The `_2` is there only because the December run was started twice that
   day; in a normal month the name is the date alone, like `2027-01-15`.

   **Good result:** nothing printed, apart from the same post-quantum
   warning as in step 5.
   **If not:** "No such file or directory": the folder name is wrong, or it
   is already gone.

What to do with the files on the laptop is in [Part 2](2-laptop-dataset-links.md). The
report's "Site files" section also lists them, and ends with the same
advice as this guide: `- Deploy with deploy/deploy.sh --with-data (deploy/README.md) only after Part 2.`
and `**Next: copy the site files to your laptop (Part 1, 3.8), then Part 2. Don't deploy yet: ...**`.

Next: [Part 2](2-laptop-dataset-links.md). Don't deploy after Part 1: Part 2
must rebuild the dataset links first, or the API refuses to start.

## 4. Troubleshooting

When a fix below says "go on from step N", paste the line the script
printed (3.6). However you find and fix the cause, go on with the line the
script printed. You do not start over: it runs the step that stopped again,
and every step after it.

**`-bash: date: No such file or directory` (or another word in place of
`date`).** A placeholder was typed as it is, like `<date>` or
`<run folder>`: bash reads `<` as "read from this file". Replace the whole
placeholder, together with the angle brackets (see "How to read the
commands" at the top).

**`ssh: Could not resolve hostname flex: Name or service not known`.** The
command was typed on the wrong machine: the `scp` of 3.8 step 3 runs on
files.zoology, not on mank03 or your laptop. Type `exit` until the prompt
shows `files`, and run it again.

**`SyntaxError: invalid syntax` as soon as the script starts.** The Python
environment is not on, so `python` is the server's own Python 2.7, which
fails on the script's first line of modern code. Run the two lines of 2.2,
check `python --version` says 3.11, and start again.

**"GBIF login: No GBIF login found".** The file `~/.gbif_credentials` is
missing. Make it as in 2.5.

**"GBIF login: ... can be read by other people on this machine".** The file
exists but others can read it.

**What it does:** makes the file readable by you only.
**Where:** mank03.

```
chmod 600 ~/.gbif_credentials
```

**Good result:** no output; then run the dry run again (3.2).
**If not:** check the file name.

**"GBIF login: ... has no value for ...".** One of the three lines is
missing or empty. Open the file with `nano ~/.gbif_credentials` and check
the three lines start with `USER=`, `PASSWORD=` and `EMAIL=`.

**"Set these environment variables first".** This message comes from step
1 when it gets no login. Check the credentials file as above, then go on
from step 1.

**"GBIF refused the username or password (HTTP 401)".** Usually the email
address was used as the username. Put your gbif.org username on the
`USER=` line, then go on from step 1.

**"GBIF says you have too many downloads running (HTTP 429)".** GBIF lets
one person run only a few downloads at once. Wait for one to finish, then
go on from step 1.

**"occurrence.txt has occurrenceStatus values this script does not
know".** GBIF has started using a new value. Step 4 stops rather than
guess whether those records are present or not. Do not go on: someone who
knows the code must add the value to `PRESENT_STATUSES` or
`NOT_PRESENT_STATUSES` in `backend/pipeline/gbif/build_bc_clean.py` after
checking what GBIF means by it.

**"Only N of the M records in the download were kept".** Step 4 kept no
record, or fewer than 80% of them, and did not write `bc_occurrence.parquet`.
The message names the biggest removal reasons. In December 2026 this was
"occurrencestatus not DETECTED or PRESENT", because GBIF renamed PRESENT to
DETECTED. Do not lower the limit (`--min-kept-share`, an option of step 4's
own script, `build_dwca_tables.py`) to get past it; find the cause first.

**"Not enough free disk space".** Step 4 needs about 60 GB of temporary
space, and the script checks for 80 GB before it starts that step. First
see what takes the space.

**What it does:** shows how much each folder in the data folder takes.
**Where:** mank03.

```
du -sh ~/bcbn/data/*
```

**Good result:** one line per folder, with its size.
**If not:** ask for help.

**What it does:** shows the size of the runs' temporary folders and of the
download zips.
**Where:** mank03.

```
du -sh ~/bcbn/data/monthly/*/tmp ~/bcbn/data/gbif_dwca/*.zip
```

**Good result:** one line per folder or zip.
**If not:** "No such file or directory" for the `tmp` folders means no run
has one left.

Only two kinds of things may be deleted:

- the `tmp` folder of an old run that is not running any more.

  **What it does:** deletes that folder.
  **Where:** mank03.

  ```
  rm -r ~/bcbn/data/monthly/<run folder>/tmp
  ```

  **Example:** `rm -r ~/bcbn/data/monthly/2026-12-17/tmp`.
  **Good result:** no output.
  **If not:** check `pgrep -af monthly_gbif_bcsee` first: never delete the
  `tmp` of a run that is still going.

- download zips older than the last two months (keep their small
  `.download.json` files).

  **What it does:** deletes one old zip.
  **Where:** mank03.

  ```
  rm ~/bcbn/data/gbif_dwca/<download key>.zip
  ```

  **Example:** the October 2026 download:
  `rm ~/bcbn/data/gbif_dwca/0009771-260928105237408.zip`.
  **Good result:** no output.
  **If not:** check the key with `ls ~/bcbn/data/gbif_dwca/`.

Never delete anything else in `~/bcbn/data`. Then go on from step 4. The
option `--min-free-gb` lowers the 80 GB check, but step 4 still needs about
60 GB and fails halfway without it, so use it only if you know there is
enough room. Never point `--temp-dir` at `/tmp`: it has only about 43 GB.

**An outside service fails.** Some steps fetch data from other websites. If
one does not answer, the step fails, the report names the service under
"What failed" and "Problems met", and you can go on from that step later
(an hour later, or the next day).

| Step | Talks to |
|---|---|
| 1 download | GBIF (api.gbif.org) and ChecklistBank (api.checklistbank.org) |
| 3 col_names | ChecklistBank |
| 4 gbif_tables | The BC Geographic Warehouse (delivery.maps.gov.bc.ca), for BC's boundary; GBIF, for the DOI (a warning only) |
| 6 duplicate_lookup | GBIF and ChecklistBank |
| 10 bcsee_pull | The province's BCSEE file (www.env.gov.bc.ca) |
| 11 bcsee_match | GBIF (name matching) |
| 12 bcsee_status | GBIF, only for names it has not saved yet |

**A step is killed for memory.** mank03 has about 1.5 TB of memory, shared
by everyone. If it is full, a step can be killed: its log ends suddenly, the
report says it "ended with status -9", or the log shows "Out of Memory
Error". Go on from that step with less memory and fewer threads: take the
line the report gives and add the two options before the `>`. Its shape:

> `cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend && nohup python -u pipeline/monthly_gbif_bcsee.py --run-dir ~/bcbn/data/monthly/<run folder> --from-step <N> --memory-limit 6GB --threads 2 > ~/bcbn/logs/monthly_<run folder>_from_step_<N>.log 2>&1 &`
>
> This only shows the shape. Do not type it: copy the real line from your report.

The new values are kept for the rest of that run. With less memory, the
steps that use DuckDB write more to the temporary folder and run slower.
If the machine is simply full, waiting a few hours may be enough.

**`scp` asks for a password again and again, or fails at flex.** Do not
copy from the laptop straight to flex or mank03. Use the two copies in 3.8:
first from flex to files.zoology (logged in on files.zoology), then from
files.zoology to the laptop.

Next: back to the section you came from (usually 3.6).

## 5. Not settled yet (TO CONFIRM)

- Whether a new user's files.zoology account reaches flex and mank03, and
  where that user's home folder is (2.1).
- Who to contact when a list needs someone who knows the code (3.7).

Next: [Part 2](2-laptop-dataset-links.md).
