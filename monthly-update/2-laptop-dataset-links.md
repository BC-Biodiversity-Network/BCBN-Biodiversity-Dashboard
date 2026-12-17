# Part 2. Dataset links on your laptop

This is Part 2 of the [monthly update](README.md): the dataset links, made by `backend/pipeline/monthly_dataset_links.py` on your laptop. Previous part: [Part 1, GBIF and BC status data on the lab server](1-lab-server-gbif-bcsee.md). Next part: [Part 3, deploy](3-deploy.md). `<run folder>` is the name of the Part 1 run folder, as in [Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop); how placeholders in `<...>` are replaced is in [How to read the commands](1-lab-server-gbif-bcsee.md#how-to-read-the-commands), and lines that start with "TO CONFIRM:" are explained at the [top of Part 1](1-lab-server-gbif-bcsee.md).

## 1. What this does and where it runs

The website links each dataset to the species it names ("N datasets
mention this species" on a species card). Those links point at species
keys, and the keys come from the species cards that Part 1 just made. When
the Catalogue of Life release changes, many keys move (in December 2026
the release went from 315557 to 316691, and Cooper's Hawk's old key VP2T6
was gone). The website refuses to start if a link points at a key that has
no card. So the links must be rebuilt every month, on your laptop, against
the new cards.

One script, `backend/pipeline/monthly_dataset_links.py`, does this. It
reads the site files you copied in [Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop) and builds a complete new copy of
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

## 2. Every month

Do these in order, in a terminal that can read your Desktop folder (the
VS Code terminal can, see [Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop)).

### 2.1 Where the copied site files are

In [Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop) you copied the site files to a folder on your laptop, outside the
code repository, and checked them. This guide calls it SITE. In [Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop) it is:

```
~/bcbn_site_files/site_files_<run folder>
```

Example, for the run of December 17, 2026 (run folder `2026-12-17_2`):

```
~/bcbn_site_files/site_files_2026-12-17_2
```

What it does: `ls -1` lists what is in the folder, one name per line.

```
ls -1 ~/bcbn_site_files/site_files_<run folder> ~/bcbn_site_files/site_files_<run folder>/frontend_public_data
```

Example:

```
ls -1 ~/bcbn_site_files/site_files_2026-12-17_2 ~/bcbn_site_files/site_files_2026-12-17_2/frontend_public_data
```

Good result:

```
/Users/<you>/bcbn_site_files/site_files_2026-12-17_2:
MANIFEST.txt
bcsee_status_by_gbif_species.parquet
download_info.json
frontend_public_data
species_card_gbif.parquet
species_hex.parquet

/Users/<you>/bcbn_site_files/site_files_2026-12-17_2/frontend_public_data:
bc_hex_r4.csv.gz
bc_hex_r5.csv.gz
bc_hex_r6.csv.gz
bc_hex_r7.csv.gz
```

If not: if the folder is not there, or a file is missing, do [Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop) again.

### 2.2 Go to the code and update it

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

### 2.3 Look at the plan first (dry run)

What it does: prints the run folder and every command, with the real
folders. It runs nothing and writes nothing.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder> --dry-run
```

Example:

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17_2 --dry-run
```

Good result (the start; the folder names are yours):

```
Dry run: nothing is run and nothing is written.

Run folder:  ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 (would be made)
Site files:  ~/bcbn_site_files/site_files_2026-12-17_2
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
  is wrong. Check it with `ls` (2.1).
- `No such file or directory` for `../.venv/bin/python`: you are not in
  `backend/`. Do 2.2 again.
- Another error: see section 3.

### 2.4 The real run

What it does: runs steps 1 to 7 and writes the report. It changes nothing
outside RUN.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder>
```

Example:

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17_2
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
to go on with. Read the report (2.5): its top says what failed. Then fix
the cause and paste the line the script printed, which looks like this:

```
cd ~/Desktop/BCBN/BCBN-Dashboard/backend && ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 --from-step 2
```

The usual causes are in section 3.

### 2.5 Read the report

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
- **Hand-checked list rows whose key has no card this month**: see 3.2.
- **Hand-checked list rows not checked yet (L11b needed)**: see 2.6.
- **Species that no longer have a card**: the same species as in Part 1's
  report; here for the links.

If not: if `code` says `command not found`, open the file from VS Code's
File menu instead. If the top says `failed`, see section 3. If "Will the
API start?" says `**No.**`, do not install; see 3.3.

### 2.6 Only when rows were added to the name list: the name check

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
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder> --with-name-check "<your name>"
```

Example:

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17_2 --with-name-check "Lucia"
```

Good result: `Ended well`, as in 2.4, in a new run folder (`_2` at the
end). The report's "Next steps" then also gives two `cp` lines that copy
the checked list (and the saved GBIF answers) back into place. Run them,
look at the change with `git diff`, and commit the list.

If not: if step 2 fails with `rows refused`, a row of the list is not
written the way the check expects; the message names the row. Fix it in
the list and run again.

TO CONFIRM: the real output of a run with `--with-name-check` (it has not
been run on real data yet).

### 2.7 Install the new files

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
- `the API's start-up checks did not pass`: do not install; see 3.3.

### 2.8 Look at the site on your laptop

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
files; undo the install (2.10) and ask for help. If `npm run build`
fails, the code has a problem, not the data: ask for help.

### 2.9 Commit the four overview map files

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

### 2.10 Undo the install (only if needed)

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

## 3. When it stops

The report's top line says at which step, and "What failed" says why.
After fixing the cause, paste the line the script printed (it ends with
`--from-step N`).

### 3.1 Step 1: the site files are not complete

The report lists each file that is missing, has another size, or has
another checksum than in `MANIFEST.txt`. The copy was damaged on the way.
Copy the folder again ([Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop), steps 3 to 6), then start a new run (2.4).

### 3.2 Step 2: a hand-checked row names a key with no card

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

### 3.3 Step 6: the API would not start

"Will the API start?" says `**No.**` and lists each failed check. Step 7
still runs, so the comparison and the lists are there. The usual one is
`these species keys have dataset links but no card`: a link points at a
key that moved. Look for those keys in `RUN/to_review/links_lost.csv`
(the rows where `specieskey_now` is the same key). This should not
happen, because steps 2 to 4 check the keys first, so ask someone who
knows the code. Do not install.

### 3.4 Steps 2 to 5: a script stops with an error

The report shows the last lines of the step's log (all of it is in
`RUN/logs/`). Errors that start with `ERROR:` or `STOPPED:` say what is
wrong in plain words. If you cannot fix it, send the report to someone
who knows the code.

## 4. Not settled yet (TO CONFIRM)

- The real output of a run with `--with-name-check` (2.6).
- The output of a real `--install` on this laptop's folders (2.7 shows a
  test on copies).
- The real output of the deploy dry run after a monthly update ([Part 3, 1.1](3-deploy.md#11-look-at-the-plan-dry-run)).
