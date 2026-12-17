# Part 1. GBIF and BC status data, on the lab server

This is Part 1 of the [monthly update](README.md): the GBIF and BC status data, made by `backend/pipeline/monthly_gbif_bcsee.py` on the lab server mank03, and the copy of its site files to your laptop. Previous part: none, this is the first. Next part: [Part 2, dataset links on your laptop](2-laptop-dataset-links.md).

This guide is for the person who runs the monthly data update. You need a
terminal and an account on the lab's servers. You do not need to know the
code.

The update has three parts:

1. GBIF and BC status data, on the lab server (this part, below).
2. Dataset links, on your laptop.
3. Deploy, from your laptop to the website.

Lines that start with "TO CONFIRM:" are facts that are not settled yet.
They are all listed again at the end of Part 1 and Part 2.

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

| Step | Name | In the READMEs | What it does |
|---|---|---|---|
| 1 | download | GBIF step 1 | Asks GBIF for all BC records, waits until GBIF has built the file, and downloads the zip (about 11 GB). |
| 2 | download_checks | (new, in the script) | Checks the zip is complete and readable, compares its numbers with last month, and checks the Catalogue of Life release. |
| 3 | col_names | GBIF step 3 | Downloads the Catalogue of Life names, only if this release's names are not on the server yet. |
| 4 | gbif_tables | GBIF step 2 | Unpacks the zip and keeps the records that pass BC's filters. The longest step. |
| 5 | duplicate_names | GBIF step 4a | Lists species names that have two species keys. |
| 6 | duplicate_lookup | GBIF step 4b | Looks those keys up in the Catalogue of Life. |
| 7 | key_merge | GBIF step 5 | Decides which pairs of keys are the same species. |
| 8 | species_tables | GBIF step 6 | Builds the species map table and the species cards. |
| 9 | hex_tables | GBIF step 7 | Builds the overview map's hexagon files. |
| 10 | bcsee_pull | BCSEE step 8 | Downloads the province's BC Species and Ecosystems Explorer (BCSEE) list. |
| 11 | bcsee_match | BCSEE step 9 | Matches each BCSEE name to a GBIF species. |
| 12 | bcsee_status | BCSEE step 10 | Puts the BC statuses of each species in one table. |
| 13 | compare | (new, in the script) | Compares this run with the previous one and writes the lists to review. |
| 14 | site_files | (new, in the script) | Puts every file the website needs in one folder, `site_files`. |

How long it takes: GBIF needs 1 to 3 hours to prepare the download, and
the download itself takes about 30 minutes.

TO CONFIRM: how long each of the other steps takes (fill in from the
December 17, 2026 run).

## 2. First time only

Do these once. After that, go straight to section 3 every month.

### 2.1 Log in to mank03

It takes three logins, one after the other. Each one may ask for your
password. Replace `<user>` with your username.

On your laptop:

```
ssh <user>@files.zoology.ubc.ca
```

Then, on files.zoology:

```
ssh flex
```

Then, on flex:

```
ssh mank03
```

Good result: the prompt shows `mank03`. flex and mank03 share your home
folder; files.zoology has a home folder of its own, so files you make there
are not on mank03.

If a login is refused: check the username and password. If your account
does not reach flex or mank03 at all, you need access from the department.

TO CONFIRM: whether a new user's files.zoology account reaches flex and
mank03, and where that user's home folder is.

### 2.2 Turn on the Python environment

Every time you log in to mank03, run these two lines:

```
eval "$(conda shell.bash hook)"
```

```
conda activate bcbn
```

Good result: the prompt starts with `(bcbn)`. Check the Python version:

```
python --version
```

Good result: `Python 3.11` and a number. If it says `Python 2.7`, the
environment is not on: run the two lines above again.

**Never run `conda init`.** It changes the shell setup of your account, and
the server is shared.

TO CONFIRM: there is no file in the repository yet to build the `bcbn`
environment for a new user. Until there is, someone who has it must help
set it up.

### 2.3 Get a copy of the code

```
mkdir -p ~/bcbn
```

```
git clone git@github.com:BC-Biodiversity-Network/BCBN-Biodiversity-Dashboard.git ~/bcbn/BCBN-Biodiversity-Dashboard
```

Good result: git prints "Cloning into ..." and ends without an error. If it
says "Permission denied (publickey)", your account on mank03 has no access
to the repository on GitHub yet.

TO CONFIRM: how a new user on mank03 gets access to the GitHub repository
(an SSH key, or another way).

### 2.4 Make the data and log folders

```
mkdir -p ~/bcbn/data ~/bcbn/logs
```

Good result: no output. The data goes in `~/bcbn/data`. On mank03 that is a
link to `/SciBorg/array0/<user>/bcbn/data`, the same folder; the script's
report and messages write it as `~/bcbn/data`.
Temporary files go in there too: `/tmp` on mank03 has only about 43 GB free,
which is not enough.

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

Write it with the nano editor, so the password never lands in your shell
history:

```
nano ~/.gbif_credentials
```

Type the three lines, then press Ctrl+O, Enter (to save) and Ctrl+X (to
leave). Then make the file readable by you only:

```
chmod 600 ~/.gbif_credentials
```

Check it, without showing what is inside:

```
ls -l ~/.gbif_credentials
```

Good result: the line starts with `-rw-------`. If it shows more letters
after the first `rw`, run the `chmod` line again. The script refuses the
file if anyone but you can read it.

The script never prints, logs or saves the password or the email. It hands
them to GBIF's step only.

### 2.6 The very first run of a new person

The script compares each run with the previous one, and looks for it in
`~/bcbn/data/monthly/` of **your own** account. If you have never run it,
that folder is empty, and the script stops with "No previous run found".
See "Which run is the previous one" in section 3.3.

## 3. Every month

### 3.1 Get ready

1. Log in to mank03 (the three `ssh` lines in 2.1).

2. Turn on the environment:

   ```
   eval "$(conda shell.bash hook)"
   ```

   ```
   conda activate bcbn
   ```

   Good result: the prompt starts with `(bcbn)`.

3. Go to the code and get the newest version:

   ```
   cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend
   ```

   ```
   git pull
   ```

   Good result: "Already up to date." or a list of changed files. If git
   says your local changes would be overwritten, stop: do not force it.
   Someone changed files in this copy by hand, and that must be sorted out
   first.

4. Check there is room on the disk:

   ```
   df -h ~/bcbn/data
   ```

   Good result: well over 100 GB in the "Avail" column. The run needs about
   11 GB for the zip, about 60 GB of temporary space while it unpacks the
   zip, and a few GB for the results. If there is less, see "Not enough
   disk space" in section 4.

### 3.2 Look at the plan first (dry run)

This prints what the script would do, with the real folders, and does
nothing:

```
python pipeline/monthly_gbif_bcsee.py --dry-run
```

Check these lines in what it prints:

- `Run folder:` a new folder, `~/bcbn/data/monthly/` and today's date (with
  `_2` at the end if you already ran it today). This is the run folder; this
  guide calls it RUN.
- `Download: a new GBIF download (needs the GBIF login)`.
- `GBIF login: user ...`: your GBIF username, from `~/.gbif_credentials`.
  If you see "GBIF login problem" instead, see section 4.
- `Previous run:` last month's run folder, and below it last month's
  Catalogue of Life release.
- `DuckDB: --memory-limit 8GB --threads 4 --temp-dir .../tmp`: the
  temporary folder must be inside the run folder, not `/tmp`.
- Then the 14 steps in order. For a new download, the download key and the
  release are not known yet, so some commands show `<KEY from step 1>` and
  `<RELEASE from step 2>`. That is normal.

If the dry run ends with "No previous run found" instead, read 3.3. If it
ends with another error, see section 4.

### 3.3 Which run is the previous one

The script compares this run with the previous one: record counts, species,
datasets, and the Catalogue of Life release (section 3.6). It chooses the
previous run like this:

- **No option:** the newest folder in your own `~/bcbn/data/monthly/`
  whose `report.md` says it ended well. Runs that stopped or failed are
  skipped. This is enough when you also ran last month.
- **`--previous-run <folder>`:** last month's run folder, given by hand.
  This is the normal choice when you did not run last month: the folder may
  belong to another person, but you must be able to read it.
- **`--previous-flat ~/bcbn/data`:** only for the very first run on the old
  October 2026 layout (December 2026), which compared with the October 2026
  files kept loose in `~/bcbn/data`. You should not need it again.
- **`--no-previous`:** compare with nothing. This is not recommended. You
  lose two things: the comparison with last month (no lists of species,
  images or datasets that changed), and the Catalogue of Life check (a new
  release would not stop the run, so nobody is warned that species keys may
  have changed).

If no previous run is found and none of these options is given, the script
stops at once and lists these three choices, in the same order.

TO CONFIRM: where last month's run folder will live so the next person can
read it. Each person's `~/bcbn/data` is their own, so a new person must
either be able to read the previous person's folder (and give it with
`--previous-run`), or the runs must move to a shared folder.

TO CONFIRM: whether the December 17, 2026 run ended well, so that the next
run in the same account picks it up as the previous run on its own.

### 3.4 Start the real run

The run can take many hours, so it runs in the background and keeps going
after you log out. Make sure you are in
`~/bcbn/BCBN-Biodiversity-Dashboard/backend` with the environment on, then:

```
nohup python -u pipeline/monthly_gbif_bcsee.py > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

What each part means:

- `nohup` keeps the run going when you log out.
- `-u` makes Python write each line to the log at once, so you can follow
  it.
- `> ~/bcbn/logs/monthly_$(date +%F).log 2>&1` sends everything it prints,
  errors included, to a log file named with today's date.
- `&` runs it in the background, so you get your prompt back.

Good result: the terminal prints a number (the process id) and gives you
the prompt back. Check that it started:

```
tail ~/bcbn/logs/monthly_$(date +%F).log
```

Good result: a line `Run folder: ...` and then `=== Step 1 download`. If the
log shows an error instead, see section 4.

You can now log out (type `exit` three times). GBIF also sends an email to
the address in your credentials file when the download is ready.

### 3.5 Check on it

Log in again (2.1), and look at the end of the log:

```
tail -n 30 ~/bcbn/logs/monthly_<date>.log
```

Replace `<date>` with the day you started, like `2027-01-15`. While step 1
waits for GBIF, it writes a line every 5 minutes, like
`14:05  RUNNING  (45 min waited)`.

To watch the log as it grows (press Ctrl+C to stop watching; the run goes
on):

```
tail -f ~/bcbn/logs/monthly_<date>.log
```

To check that the run is still going (on mank03):

```
pgrep -af monthly_gbif_bcsee
```

Good result: one line with the `python ... monthly_gbif_bcsee.py` command.
No output means the run has ended: look at the last lines of the log.

The report is rewritten after every step, so you can read it at any time:

```
less ~/bcbn/data/monthly/<date>/report.md
```

(Press q to leave.) Near the top it says `**Result:** still running (now at
step N).`, `ended well.`, `stopped at step N` or `failed at step N`.

The last line of the log also tells you how the run ended:

- `Ended well. Report: ...` (section 3.7);
- `STOPPED: ...` (section 3.6, a new Catalogue of Life release);
- `FAILED at step N ...` (section 3.6, a failed step).

### 3.6 When it stops

Each step that ends well leaves a small file in `RUN/steps/` (like
`04_gbif_tables.done`), and each step's full output is in `RUN/logs/`. So a
stopped run never has to start over: you go on from the step that stopped.

**How to go on.** The report gives the line to paste, under its Result
line, and the end of the log gives it too. It looks like this:

```
cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend && nohup python -u pipeline/monthly_gbif_bcsee.py --run-dir ~/bcbn/data/monthly/<date> --from-step <N> > ~/bcbn/logs/monthly_<date>_from_step_<N>.log 2>&1 &
```

Turn on the environment first (2.2), then paste the line as it is. It goes
to the code folder, starts the run in the background, and writes to a new
log named after the step. Follow it with `tail -f` on that log (3.5). Below
it, the report also gives the same command without `nohup`, to run it in
the open and watch it (it stops if you log out).

- `--run-dir` is the run folder to go on with. The script remembers that
  run's download and previous run, so do not give `--key`, `--zip`,
  `--data-root` or a previous run with it.
- `--from-step N` runs step N again and every step after it. Every step
  before N must have its `.done` file; if one is missing, the script says
  which and where to start instead.
- Without `--from-step`, it goes on from the first step that has no `.done`
  file.


**A new Catalogue of Life release (the run stops at step 2).** Our species
keys are ids in one Catalogue of Life release. When GBIF moves to a new
release, many keys can change, so the script stops before building
anything. This is what happened on December 17, 2026: the log ended with

```
STOPPED: The Catalogue of Life release changed from 315557 to 316691.
```

and the report had a section "The Catalogue of Life release changed", with
the old and new release and what must be checked. That run went on from
step 2 with `--accept-col-release 316691`. The report now gives that line
ready to paste, at its top:

```
cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend && nohup python -u pipeline/monthly_gbif_bcsee.py --run-dir ~/bcbn/data/monthly/2026-12-17 --from-step 2 --accept-col-release 316691 > ~/bcbn/logs/monthly_2026-12-17_from_step_2.log 2>&1 &
```

`--accept-col-release` must be the new release number exactly; any other
number stops the run again. With it, step 3 downloads the new release's
names (a few hundred MB, once). The later steps then check the hand-checked
lists against the new release on their own: step 7 stops if a hand-checked
species merge no longer fits it, and step 12 stops if a hand-checked BCSEE
key is no longer a species of this run. Read the "To review" section of the
report carefully after such a run.

**Fewer records kept (the run stops before step 5).** After step 4 the
script compares the records it kept with last month's. If they fell by
more than 10%, it stops, and the report has a section "The records kept
fell" with both counts. Such a fall is rarely real. Read step 4's log
(`RUN/logs/04_gbif_tables.log`): the records by occurrenceStatus and
"Records by the first filter that removes them" show where they went. Only
when you are sure the fall is real, go on with the line at the top of the
report; it ends with `--from-step 5 --accept-record-drop`.

**A failed step.** The report's Result line says `failed at step N`, and a
section "What failed" gives the reason, the last 30 lines of that step's
log, and, if the step uses an outside service, its name. Find the cause in
section 4, fix it, and go on from step N with the command above.

**Step 1 stopped while waiting for GBIF.** Once GBIF has accepted the
request, the script saves the download key in the run folder at once (the
log shows `Download key: ...`). Going on with `--run-dir ... --from-step 1`
picks up that same download: it does not ask GBIF for a new one, and does
not need the GBIF login.

If you have a download key but no run folder for it (for example, you asked
GBIF by hand), start a new run with that download:

```
nohup python -u pipeline/monthly_gbif_bcsee.py --key <download key> > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

And if the zip is already downloaded (it is in `~/bcbn/data/gbif_dwca/`,
with its `<download key>.download.json` next to it), start a new run that
skips step 1:

```
nohup python -u pipeline/monthly_gbif_bcsee.py --zip ~/bcbn/data/gbif_dwca/<download key>.zip > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &
```

Good result for both: the same as in 3.4.

### 3.7 When it ends

The log ends with `Ended well. Report: ...`, and the script has deleted the
run's temporary folder `RUN/tmp`. Read the report:

```
less ~/bcbn/data/monthly/<date>/report.md
```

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

**The lists to review.** Each one has a CSV file in `RUN/to_review/`. A list
that is empty says "none" and has no file. What to do with each:

| List (CSV) | What to do |
|---|---|
| `download_records_fell.csv` | Check on gbif.org whether a large dataset left or was reprocessed before using this download. |
| `species_keys_not_merged.csv` | Usually not empty. Read the rule that kept each pair apart; nothing to do unless a pair is clearly one species. |
| `lookup_errors.csv` | "not in this Catalogue of Life release" means the key may have changed; other errors mean try the run again later from step 6. |
| `hand_rows_no_longer_match.csv` | A hand-checked row no longer fits the new data. Someone who knows the code must check and fix it before the run can go on. |
| `bcsee_not_joined.csv` | Usually not empty: BCSEE names with no safe GBIF match (close spellings, placeholder names like "sp. 9"). Look at the close spellings. |
| `species_gone.csv` | Check the biggest ones: a merge, a new Catalogue of Life key, or a dataset that left. |
| `species_new.csv` | Glance at the biggest ones; usually nothing to do. |
| `species_lost_image.csv` | Check whether the image's record or dataset left, or its licence changed. |
| `datasets_left.csv` | Check on gbif.org whether the dataset was removed or moved; report the big ones. |
| `datasets_fell.csv` | Datasets that lost more than 10% and more than 1,000 records. Check on gbif.org whether the publisher removed records. |
| `species_year_fell.csv` | Species whose records fell by more than half (and more than 1,000) between the two latest complete years of this run. Check whether records went missing or moved to another key, like the Cooper's Hawk in 2025. |

TO CONFIRM: who to contact when a list needs someone who knows the code
(for example `hand_rows_no_longer_match.csv`).

### 3.8 Copy the site files to your laptop

The run puts every file the website needs in `RUN/site_files/`, with a list
of them, `MANIFEST.txt`. A direct copy from the laptop through files.zoology
to flex (`scp` or `ssh -J`) fails at flex, so it takes two copies. Below,
`<date>` is the run folder's date, like `2027-01-15`.

1. On your laptop, log in to files.zoology only (do not go on to flex):

   ```
   ssh <user>@files.zoology.ubc.ca
   ```

2. On files.zoology, make a transfer folder:

   ```
   mkdir -p ~/bcbn_transfer
   ```

3. Still on files.zoology, copy the site files from mank03's disk (flex
   sees the same home folder):

   ```
   scp -r 'flex:~/bcbn/data/monthly/<date>/site_files' ~/bcbn_transfer/site_files_<date>
   ```

   Good result: one line per file, each at 100%. If it asks for your
   password, type the one you use on flex.

4. Log out of files.zoology (`exit`). On your laptop, make a folder outside
   the code repository, for example:

   ```
   mkdir -p ~/bcbn_site_files
   ```

5. On your laptop, copy the folder from files.zoology:

   ```
   scp -r '<user>@files.zoology.ubc.ca:~/bcbn_transfer/site_files_<date>' ~/bcbn_site_files/
   ```

   On a Mac, use a terminal that is allowed to read the Desktop folder if
   that is where your repository is (the VS Code terminal was; another
   terminal app was not).

6. Check every file against the list. `MANIFEST.txt` has one line per file,
   with tabs between the file's name, its size, its sha256 checksum and the
   step that made it; the first line is a header. Go into the folder:

   ```
   cd ~/bcbn_site_files/site_files_<date>
   ```

   On a Mac:

   ```
   tail -n +2 MANIFEST.txt | awk -F'\t' '{print $3 "  " $1}' | shasum -a 256 -c
   ```

   On Linux or WSL:

   ```
   tail -n +2 MANIFEST.txt | awk -F'\t' '{print $3 "  " $1}' | sha256sum -c
   ```

   Good result: 8 lines, each ending in `OK`. If any line says `FAILED`,
   that file was damaged on the way: copy the folder again (steps 3 and 5).

7. Once the check passes, delete the transfer copy on files.zoology:

   ```
   ssh <user>@files.zoology.ubc.ca 'rm -r ~/bcbn_transfer/site_files_<date>'
   ```

What to do with the files on the laptop is in [Part 2](2-laptop-dataset-links.md) and [Part 3](3-deploy.md). The
report's "Site files" section also lists them.

## 4. Troubleshooting

**`SyntaxError: invalid syntax` as soon as the script starts.** The Python
environment is not on, so `python` is the server's own Python 2.7, which
fails on the script's first line of modern code. Run the two lines of 2.2,
check `python --version` says 3.11, and start again.

**"GBIF login: No GBIF login found".** The file `~/.gbif_credentials` is
missing. Make it as in 2.5.

**"GBIF login: ... can be read by other people on this machine".** The file
exists but others can read it. Run:

```
chmod 600 ~/.gbif_credentials
```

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
DETECTED. Do not lower the limit (`--min-kept-share`) to get past it; find
the cause first.

**"Not enough free disk space".** Step 4 needs about 60 GB of temporary
space, and the script checks for 80 GB before it starts that step. First
see what takes the space:

```
du -sh ~/bcbn/data/*
```

```
du -sh ~/bcbn/data/monthly/*/tmp ~/bcbn/data/gbif_dwca/*.zip
```

Only two kinds of things may be deleted:

- the `tmp` folder of an old run that is not running any more:

  ```
  rm -r ~/bcbn/data/monthly/<old date>/tmp
  ```

- download zips older than the last two months (keep their small
  `.download.json` files):

  ```
  rm ~/bcbn/data/gbif_dwca/<old download key>.zip
  ```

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
line the report gives and add the two options before the `>`, for example:

```
cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend && nohup python -u pipeline/monthly_gbif_bcsee.py --run-dir ~/bcbn/data/monthly/<date> --from-step <N> --memory-limit 6GB --threads 2 > ~/bcbn/logs/monthly_<date>_from_step_<N>.log 2>&1 &
```

The new values are kept for the rest of that run. With less memory, the
steps that use DuckDB write more to the temporary folder and run slower.
If the machine is simply full, waiting a few hours may be enough.

**`scp` asks for a password again and again, or fails at flex.** Do not
copy from the laptop straight to flex or mank03. Use the two copies in 3.8:
first from flex to files.zoology (logged in on files.zoology), then from
files.zoology to the laptop.

## 5. Not settled yet (TO CONFIRM)

- Whether a new user's files.zoology account reaches flex and mank03, and
  where that user's home folder is (2.1).
- How to build the `bcbn` conda environment for a new user: there is no
  environment file in the repository yet (2.2).
- How a new user on mank03 gets access to the GitHub repository (2.3).
- Where last month's run folder will live so the next person can read it
  (with `--previous-run`), or whether the runs move to a shared folder
  (3.3).
- Whether the December 17, 2026 run ended well, so the next run in that
  account picks it up on its own (3.3).
- How long each step takes, from the December 17, 2026 run (1).
- Who to contact when a list needs someone who knows the code (3.7).
