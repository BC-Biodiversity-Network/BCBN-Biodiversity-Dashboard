# The monthly update

This guide is for the person who runs the monthly data update. You need a
terminal and an account on the lab's servers. You do not need to know the
code.

The update has three parts:

1. GBIF and BC status data, on the lab server (this part, below).
2. Dataset links, on your laptop.
3. Deploy, from your laptop to the website.

Lines that start with "TO CONFIRM:" are facts that are not settled yet.
They are all listed again at the end of Part 1 and Part 2.

# Part 1. GBIF and BC status data, on the lab server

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

What to do with the files on the laptop is in Part 2 and Part 3. The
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

# Part 2. Dataset links on your laptop

## 6. What this does and where it runs

The website links each dataset to the species it names ("N datasets
mention this species" on a species card). Those links point at species
keys, and the keys come from the species cards that Part 1 just made. When
the Catalogue of Life release changes, many keys move (in December 2026
the release went from 315557 to 316691, and Cooper's Hawk's old key VP2T6
was gone). The website refuses to start if a link points at a key that has
no card. So the links must be rebuilt every month, on your laptop, against
the new cards.

One script, `backend/pipeline/monthly_dataset_links.py`, does this. It
reads the site files you copied in 3.8 and builds a complete new copy of
the website's data folder (`backend/data/api`) in a run folder of its own.
It checks that the website would start on it, compares it with the
current folder, and writes a report. It changes nothing else on your
laptop. Only when you run it again with `--install` does it put the new
files in place, after keeping the old ones in a backup folder.

It runs on your laptop, from the code repository, with the repository's
Python (`.venv`). It takes under a minute.

The script runs 8 steps. The numbers are the script's own; you need them
to go on after a stop.

| Step | Name | What it does |
|---|---|---|
| 1 | site_files | Checks every site file against `MANIFEST.txt` (size and checksum), and reads the GBIF download key, DOI and Catalogue of Life release. |
| 2 | lunaris_match | Checks the hand-checked name list against the new cards, then matches the Lunaris datasets' organism names to species (Lunaris step L11a). |
| 3 | lunaris_links | Writes the Lunaris links (L11c). |
| 4 | dataone_links | The same two scripts on the DataONE datasets (DataONE step D10). |
| 5 | api_datasets | Merges the datasets and links into the files the website reads (`build_api_datasets.py`). |
| 6 | api_candidate | Puts the new data folder together and runs the website's own start-up checks on it. |
| 7 | compare | Compares the new folder with the current `backend/data/api`. |
| 8 | install | Only with `--install`: puts the new files in place. |

The run folder is `backend/data/monthly_links/<date>`, with `_2`, `_3` at
the end if you run it twice on one day. This guide calls it RUN. Git
ignores it, like the rest of `backend/data/`.

## 7. Every month

Do these in order, in a terminal that can read your Desktop folder (the
VS Code terminal can, see 3.8).

### 7.1 Where the copied site files are

In 3.8 you copied the site files to a folder on your laptop, outside the
code repository, and checked them. This guide calls it SITE. In 3.8 it is:

```
~/bcbn_site_files/site_files_<date>
```

Example, for the run of December 17, 2026:

```
~/bcbn_site_files/site_files_2026-12-17
```

What it does: `ls -1` lists what is in the folder, one name per line.

```
ls -1 ~/bcbn_site_files/site_files_<date> ~/bcbn_site_files/site_files_<date>/frontend_public_data
```

Example:

```
ls -1 ~/bcbn_site_files/site_files_2026-12-17 ~/bcbn_site_files/site_files_2026-12-17/frontend_public_data
```

Good result:

```
/Users/<you>/bcbn_site_files/site_files_2026-12-17:
MANIFEST.txt
bcsee_status_by_gbif_species.parquet
download_info.json
frontend_public_data
species_card_gbif.parquet
species_hex.parquet

/Users/<you>/bcbn_site_files/site_files_2026-12-17/frontend_public_data:
bc_hex_r4.csv.gz
bc_hex_r5.csv.gz
bc_hex_r6.csv.gz
bc_hex_r7.csv.gz
```

If not: if the folder is not there, or a file is missing, do 3.8 again.

### 7.2 Go to the code and update it

What it does: moves into the repository's `backend` folder and gets the
newest code.

```
cd ~/Desktop/BCBN/BCBN-Dashboard/backend
git pull
```

Good result: `git pull` prints `Already up to date.` or a list of changed
files.

If not: if `git pull` says your local changes would be overwritten, stop
and ask someone who knows the code before going on.

### 7.3 Look at the plan first (dry run)

What it does: prints the run folder and every command, with the real
folders. It runs nothing and writes nothing.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<date> --dry-run
```

Example:

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17 --dry-run
```

Good result (the start; the folder names are yours):

```
Dry run: nothing is run and nothing is written.

Run folder:  ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 (would be made)
Site files:  ~/bcbn_site_files/site_files_2026-12-17
Hand list:   ~/Desktop/BCBN/BCBN-Dashboard/backend/pipeline/lunaris/dataset_species_names_manual.csv (copied to ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/inputs/dataset_species_names_manual.csv)
Name check:  no (--with-name-check not given)
Install:     no (--install not given)

Steps, in order, from step 1 (each step script runs from ~/Desktop/BCBN/BCBN-Dashboard/backend):
```

Then the 8 steps follow. Check that every `--species` and `--bcsee` in the
commands points into SITE, not into `backend/data/api`. Step 8 says
`not run: --install not given`.

If not:

- `The site files folder does not exist`: the path after `--site-files`
  is wrong. Check it with `ls` (7.1).
- `No such file or directory` for `../.venv/bin/python`: you are not in
  `backend/`. Do 7.2 again.
- Another error: see section 8.

### 7.4 The real run

What it does: runs steps 1 to 7 and writes the report. It changes nothing
outside RUN.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<date>
```

Example:

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17
```

It prints what each step prints. Good result: the last lines say
`Ended well`:

```
=== Step 7 compare: Compare with the current backend/data/api  (2026-12-17 03:21:42)
    ...
    Species with a card: 38,991 -> 38,991
    Links: 5,885 -> 5,885; lost 0 (0 of them now link the name to another key); gained 0
passed in 0 s

Ended well. Report: ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/report.md
Read the report's "To review", then install the new files with:
  cd ~/Desktop/BCBN/BCBN-Dashboard/backend && ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 --install
```

(This output is from a test on December 17, 2026 with the October files,
so nothing changed. With a new month's files, the numbers differ.)

If not: the last lines say `FAILED at step N`, then `Report:` and a line
to go on with. Read the report (7.5): its top says what failed. Then fix
the cause and paste the line the script printed, which looks like this:

```
cd ~/Desktop/BCBN/BCBN-Dashboard/backend && ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 --from-step 2
```

The usual causes are in section 8.

### 7.5 Read the report

What it does: opens the report in VS Code (any text editor works).

```
code ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<date>/report.md
```

Example:

```
code ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/report.md
```

Good result: the report opens. Its sections, in order:

- The top: `**Result:** ended well.`, the GBIF download key and DOI, and
  the Catalogue of Life release.
- **Steps**: a table with each step's result, time and key numbers.
- **Site files check**: `All 8 files in MANIFEST.txt are there, with the
  right size and sha256`.
- **Compared with the current backend/data/api**: one line per file
  (same, changed, new or missing), then the species with a card (now,
  new, gone) and the dataset links (now, lost, gained).
- **Will the API start?**: `**Yes.**`, with the number of species and
  records the website will show. Compare them with Part 1's report.
- **To review**: the lists to look at, each also a CSV file in
  `RUN/to_review/`.
- **Problems met**: warning lines from the steps, or `None.`
- **Next steps**: the `--install` line.

What to look at in "To review":

- **Names matched last month but not this month** and **Dataset links
  lost**: most lost links are keys that moved. In `links_lost.csv`, when
  `specieskey_now` holds another key, the name still links, to the new
  key, and there is nothing to do. Look at the rest, biggest first.
- **Hand-checked list rows whose key has no card this month**: see 8.2.
- **Hand-checked list rows not checked yet (L11b needed)**: see 7.6.
- **Species that no longer have a card**: the same species as in Part 1's
  report; here for the links.

If not: if `code` says `command not found`, open the file from VS Code's
File menu instead. If the top says `failed`, see section 8. If "Will the
API start?" says `**No.**`, do not install; see 8.3.

### 7.6 Only when rows were added to the name list: the name check

The hand-checked name list,
`backend/pipeline/lunaris/dataset_species_names_manual.csv`, links names
the matcher cannot link on its own. A new row has no `status` until the
name check (Lunaris step L11b) has looked at it. The report says when
this is needed: "Hand-checked list rows not checked yet (L11b needed)" is
more than `none`. Otherwise skip this section.

The name check asks GBIF's species API (so you need the internet) and
writes your name as the checker. It works on the run's copy of the list,
never on the list in git.

What it does: runs the whole run again with the name check in step 2.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<date> --with-name-check "<your name>"
```

Example:

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17 --with-name-check "Lucia"
```

Good result: `Ended well`, as in 7.4, in a new run folder (`_2` at the
end). The report's "Next steps" then also gives two `cp` lines that copy
the checked list (and the saved GBIF answers) back into place. Run them,
look at the change with `git diff`, and commit the list.

If not: if step 2 fails with `rows refused`, a row of the list is not
written the way the check expects; the message names the row. Fix it in
the list and run again.

TO CONFIRM: the real output of a run with `--with-name-check` (it has not
been run on real data yet).

### 7.7 Install the new files

Only when the report ends well, "Will the API start?" says `**Yes.**`, and
you have looked at "To review".

What it does: moves the current `backend/data/api` to
`backend/data/api_backup_<today>`, copies the new folder in its place, and
copies the four overview map files into `frontend/public/data/` (the old
ones go into the backup folder too). It refuses if the backup folder for
today already exists, if a check failed, or if `backend/data/api` changed
after step 7.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<date> --install
```

Example (it is also the last line of the report):

```
../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 --install
```

Good result (from a test on copies of the folders; your folder names
differ):

```
=== Step 8 install: Install (only with --install)  (2026-12-17 03:29:17)
    Moved ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api to ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17
    Copied ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/api_candidate to ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api
    Copied bc_hex_r4.csv.gz into ~/Desktop/BCBN/BCBN-Dashboard/frontend/public/data (the old one is in ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17/frontend_public_data)
    ...
passed in 0 s

Ended well. Report: ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/report.md

Installed. What to do next:
  1. Look at the site on this laptop ...
  2. Commit the four overview map files ...
  3. Deploy ...

To undo the install, from the repository's top folder:
  mv ...
```

Keep the undo lines: they are also in the report and in `UNDO.txt` in the
backup folder.

If not:

- `exists already (an earlier install today?)`: you already installed
  today. Look in `backend/data/api_backup_<today>`. If you are sure it is
  no longer needed, move it away, then run `--install` again.
- `changed after step 7 compared it`: something changed
  `backend/data/api` after the run. Paste the line the message gives (it
  runs step 7 again), then `--install` again.
- `the API's start-up checks did not pass`: do not install; see 8.3.

### 7.8 Look at the site on your laptop

What it does: starts the website on your laptop with the new files
(README.md, "Running the website locally"). If the API is already
running, stop it first with Ctrl+C: it reads the data files only when it
starts.

In terminal 1:

```
cd ~/Desktop/BCBN/BCBN-Dashboard/backend
../.venv/bin/python -m uvicorn api.main:app --reload --port 8000
```

Good result: a line `Application startup complete.` Open
`http://127.0.0.1:8000/api/meta`: the species and record numbers are the
ones in the report's "Will the API start?".

In terminal 2:

```
cd ~/Desktop/BCBN/BCBN-Dashboard/frontend
npm run build
npm run dev
```

Good result: `npm run build` ends with a line like `✓ built in 518ms`
(a note that some chunks are larger than 500 kB is normal). `npm run dev`
prints a `Local:` address. Open `http://localhost:5173/?view=map`, search
a species or two, and open a dataset from a species card.

If not: if the API does not start, it lists every problem with the data
files; undo the install (7.10) and ask for help. If `npm run build`
fails, the code has a problem, not the data: ask for help.

### 7.9 Commit the four overview map files

The overview map's files are in git, so they go in a commit.

What it does: shows what changed, then commits and pushes the four files.

```
cd ~/Desktop/BCBN/BCBN-Dashboard
git status --short frontend/public/data
git add frontend/public/data/bc_hex_r4.csv.gz frontend/public/data/bc_hex_r5.csv.gz frontend/public/data/bc_hex_r6.csv.gz frontend/public/data/bc_hex_r7.csv.gz
git commit -m "Overview map files from the <month> GBIF download"
git push
```

Example for the commit:

```
git commit -m "Overview map files from the December 2026 GBIF download"
```

Good result: `git status` lists the four files with `M` in front;
`git commit` prints `4 files changed`; `git push` ends with `main -> main`.

If not: if `git status` lists nothing, the map files did not change this
month (possible but rare); skip the commit. If `git push` is refused,
run `git pull` and push again.

### 7.10 Undo the install (only if needed)

What it does: puts back the folder and map files that `--install`
replaced. The new folder is kept as `backend/data/api_installed_<date>`.
Use the lines the install printed (also in the report and in
`backend/data/api_backup_<date>/UNDO.txt`), from the repository's top
folder.

Example, for an install on December 17, 2026:

```
cd ~/Desktop/BCBN/BCBN-Dashboard
mv ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_installed_2026-12-17
cp ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17/frontend_public_data/bc_hex_r*.csv.gz ~/Desktop/BCBN/BCBN-Dashboard/frontend/public/data/
rm -r ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17/frontend_public_data ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17/UNDO.txt
mv ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17 ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api
```

Good result: no output. `git status --short frontend/public/data` lists
nothing (if you had not committed the map files yet).

If not: if a `mv` says `No such file or directory`, a folder name is
wrong; check it with `ls ~/Desktop/BCBN/BCBN-Dashboard/backend/data`.

## 8. When it stops

The report's top line says at which step, and "What failed" says why.
After fixing the cause, paste the line the script printed (it ends with
`--from-step N`).

### 8.1 Step 1: the site files are not complete

The report lists each file that is missing, has another size, or has
another checksum than in `MANIFEST.txt`. The copy was damaged on the way.
Copy the folder again (3.8, steps 3 to 6), then start a new run (7.4).

### 8.2 Step 2: a hand-checked row names a key with no card

A confirmed row of `dataset_species_names_manual.csv` names a species key
that has no card this month (the key moved), or a name that is no longer
the card's. The list `RUN/to_review/hand_rows_key_gone.csv` has each row,
and in its last column the cards of this month with the same name, or
that took the old key in a merge. For each row:

1. Open the list in VS Code:
   `code ~/Desktop/BCBN/BCBN-Dashboard/backend/pipeline/lunaris/dataset_species_names_manual.csv`
2. Find the row by its `name_as_written`, and write the new key in
   `specieskey` and the card's name in `species_name`.
3. Save, then go on with the line the script printed (`--from-step 2`).
4. Commit the list once the run ends well.

If the last column is empty, the species may have no card at all this
month. Then set the row's `status` to `deferred` and tell someone who
knows the code.

### 8.3 Step 6: the API would not start

"Will the API start?" says `**No.**` and lists each failed check. Step 7
still runs, so the comparison and the lists are there. The usual one is
`these species keys have dataset links but no card`: a link points at a
key that moved. Look for those keys in `RUN/to_review/links_lost.csv`
(the rows where `specieskey_now` is the same key). This should not
happen, because steps 2 to 4 check the keys first, so ask someone who
knows the code. Do not install.

### 8.4 Steps 2 to 5: a script stops with an error

The report shows the last lines of the step's log (all of it is in
`RUN/logs/`). Errors that start with `ERROR:` or `STOPPED:` say what is
wrong in plain words. If you cannot fix it, send the report to someone
who knows the code.

## 9. Not settled yet (TO CONFIRM)

- The real output of a run with `--with-name-check` (7.6).
- The output of a real `--install` on this laptop's folders (7.7 shows a
  test on copies).
- The real output of the deploy dry run after a monthly update (10.1).

# Part 3. Deploy

## 10. Deploy the update

The full guide is [deploy/README.md](../deploy/README.md). These are the
two commands for the monthly update, from the repository's top folder,
after Part 2 (7.7 to 7.9).

### 10.1 Look at the plan (dry run)

What it does: checks this laptop, asks the website's server what is live,
and prints the plan. It changes nothing (apart from a `git fetch`).

```
cd ~/Desktop/BCBN/BCBN-Dashboard
./deploy/deploy.sh --dry-run --with-data
```

Good result: the plan lists the changed data files under
`CHANGED, WILL BE DEPLOYED (--with-data)`.

If not: the script lists every problem at once (for example a data file
missing or empty). See deploy/README.md.

TO CONFIRM: the real output of this dry run after a monthly update.

### 10.2 Deploy

What it does: the same plan, then asks you, then sends the code and the
changed data files, keeping the old ones on the server, and restarts the
website's API.

```
./deploy/deploy.sh --with-data
```

Good result: the script ends without an error, and the website shows the
new numbers (the home page and the species cards).

If not: see "How to roll back" in deploy/README.md.
