# Part 5. Export, source check and links

This is Part 5 of the [datasets refresh](README.md), the last: the Lunaris
export (L9), the source check of the Lunaris datasets and its file for the
site (L10), the DataONE export (D9), then
[monthly Part 2](../monthly-update/2-laptop-dataset-links.md) (the links
and the install) and [monthly Part 3](../monthly-update/3-deploy.md) (the
deploy). Previous parts: [Part 3](3-lunaris-filters.md) for sections 1 to
3, which can start as soon as L8c is done, while
[Part 4](4-dataone-filters.md) runs; Part 4 for section 4.

This guide was written from the code and the notes of the last real runs.
It has not been run end to end in this form.

## The order of the steps

**The normal path:**

1. After L8c: the Lunaris export (section 1).
2. The source check: fetch, compare, hand checks (section 2).
3. Its file for the site (section 3, L10).
4. After D8d: the DataONE export (section 4, D9).
5. Monthly Part 2 with the newest site files, then monthly Part 3
   (section 5).

**The path after a stop:** read the last lines. Most of these steps stop
if their output is already there: move the old output aside (each section
says how), then run the step again. The source check's fetch carries on
from its cache.

```mermaid
flowchart TD
  L8c["Part 3: L8c"] --> L9["1. L9 Lunaris export"] --> SC["2. Source check: fetch, compare, hand checks"] --> L10["3. L10 source check file"]
  D8d["Part 4: D8d"] --> D9["4. D9 DataONE export"]
  L9 --> D9
  L10 --> M2["5. Monthly Part 2: links, checks, install"]
  D9 --> M2 --> M3["Monthly Part 3: deploy"]
```

## How to read the commands

As in [Part 1](1-harvest.md#how-to-read-the-commands). Every command here
is typed on your laptop, in the repository's `backend` folder unless it
says otherwise.

| Placeholder | What to write | Example (last run) |
|---|---|---|
| `<YYYY_MM_DD>` | The day of the new harvest | `2026_10_20` |
| `<results folder>` | The folder outside the repository (`RESULTS_DIR`) | Lucia's Results folder |
| `<check folder>` | The new source check's folder name in it (`SOURCE_CHECK_DIR`) | `lunaris_source_check_2026-11` |
| `<YYYY-MM-DD>` | A day with hyphens | `2026-11-02` |
| `<run folder>` | The newest monthly Part 1 run folder | `2026-12-17_2` |

## 1. The Lunaris export (L9)

Last run: Lunaris, November 30, 2026 (first in October 2026).

L9 writes to `EXPORT_DIR` (`data/lunaris_export`), which monthly Part 2
reads, so keep that folder and move the old file aside.

**What it does:** keeps the old export in a folder of its own.
**Where:** laptop, in `backend`.

```
mkdir -p data/lunaris_export_before_<YYYY_MM_DD>
mv data/lunaris_export/lunaris_datasets.parquet data/lunaris_export_before_<YYYY_MM_DD>/
```

**Good result:** no output.
**If not:** check the path.

**What it does:** writes the table of Lunaris datasets the Datasets page
shows: one row per copy group in bc_data or pending, with text, links,
licences, location and organisms. All inputs come from the settings.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/export_lunaris_datasets.py
```

**Good result:** `data/lunaris_export/lunaris_datasets.parquet`.
November 30, 2026: 3,578 datasets (bc_data 2,308, pending 1,270).
**If not:** it stops on a catalogue with no readable name: add it to
`backend/pipeline/lunaris/lunaris_catalogue_names.csv` and run again. It
stops if the file is there (`--replace` writes over it).

Next: [2](#2-the-source-check).

## 2. The source check

Last run: Lunaris, November 2 and 3, 2026.

The source check asks each shown Lunaris dataset's own catalogue (its
platform's public API, DataCite and doi.org) for access, licence, link,
title and date, and compares them with the harvest. In November it found
the access shown wrong for many datasets (BC Data Catalogue, Zenodo,
Abacus, cIRcle, Borealis) and licences missing (Zenodo 90, Surrey 13,
PANGAEA 8). Only Lunaris was checked, not DataONE.

The scripts, the rules and the November history are in
[backend/pipeline/lunaris/source_check/README.md](../backend/pipeline/lunaris/source_check/README.md).
It sends no request to the Polar Data Catalogue, Abacus or cIRcle (their
terms or access do not allow it), nor to the Columbia Basin Water Hub (its
terms prohibit crawling): those are checked by hand.

TO CONFIRM: whether a new harvest needs a full new source check, or only
the new datasets. L10 stops if the check names a dataset the site no
longer shows, so the November table does not work with a new export as
it is.

Next: [2.1](#21-name-the-new-check).

### 2.1 Name the new check

**What it does:** opens the Lunaris settings; set `SOURCE_CHECK_DIR` to a
new folder name (for example `lunaris_source_check_<YYYY-MM>`), so the
November answers are not reused. The dates come in 2.5.
**Where:** laptop, in `backend`.

```
nano pipeline/lunaris/lunaris_settings.py
```

**Good result:** saved.
**If not:** as in [Part 1, 2.3](1-harvest.md#23-name-the-new-lunaris-harvest-in-the-settings).

Next: [2.2](#22-fetch-the-answers).

### 2.2 Fetch the answers

**What it does:** asks one site for 3 records first, to see the APIs still
answer as before.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/source_check/source_check_fetch.py --set RESULTS_DIR=<results folder> --site <host> --limit 3
```

**Example:** `--site zenodo.org --limit 3`.
**Good result:** 3 answers in `<results folder>/<check folder>/raw_cache/zenodo.org/`.
**If not:** a site that answers with a bot check or an error is stopped
for good in this check; read `_fetch_log.txt` in the cache.

**What it does:** asks every site, one queue per site, at most one request
a second (Zenodo and Dryad one every 2 seconds), and caches every answer.
**Where:** laptop, in `backend`.

```
caffeinate -i ../.venv/bin/python pipeline/lunaris/source_check/source_check_fetch.py --set RESULTS_DIR=<results folder>
```

**Good result:** a line per site at the end, `<host>: <N> of <N>
answered`. On the November 30 export the longest queue is open.canada.ca,
2,602 requests, so about 45 minutes; Dryad has 623 at 2 seconds each.
**If not:** run the same line again: it skips every answer already in the
cache. A site stopped after three 429 answers or five errors in a row can
be asked again later the same way.

Next: [2.3](#23-compare).

### 2.3 Compare

The list to check by hand leaves out every dataset that has a row in the
hand check file (`SOURCE_CHECK_HAND_FILE`, still November's at this
point). For a full new check, first make the new hand check file (2.4)
with only its header line, and give it to the compare with
`--hand pipeline/lunaris/source_check/hand_check_<YYYY-MM-DD>.csv`.

**What it does:** compares every dataset's harvested values with the
cached answers, and writes the table, the list of datasets not checked,
and the list to check by hand. Sends no request.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/source_check/source_check_compare.py --set RESULTS_DIR=<results folder>
```

**Good result:** `source_check_table.csv`, `not_checked.csv`,
`pages_to_check_by_hand.txt`, `canwin_not_found.txt` and
`report_details.txt` in the check folder. November 2026: 3,610 datasets,
3,498 checked by API, the rest by hand. Run again on 2026-12-17 on the
November cache and the November 30 export, it gave the November table
again exactly: 3,578 rows, 111 not checked.
**If not:** it stops before writing over earlier files: give `--out`
another folder, or `--replace`.

Next: [2.4](#24-the-hand-checks).

### 2.4 The hand checks

Last run: November 2 and 3, 2026 (147 rows).

**What it does:** shows the datasets to check by hand.
**Where:** laptop, in `backend`.

```
less <results folder>/<check folder>/pages_to_check_by_hand.txt
```

**Good result:** the list, by catalogue: Polar Data Catalogue, Abacus,
cIRcle, the Water Hub copies in CanWIN, PANGAEA.
**If not:** an empty list means nothing is left to check by hand.

Check each page in a browser, as in
[README_hand_check.txt](../backend/pipeline/lunaris/source_check/README_hand_check.txt),
and write one row per dataset in a new CSV with the same columns as
`backend/pipeline/lunaris/source_check/hand_check_2026-11-02.csv`
(`catalogue`, `record_id`, `title`, `link_checked`, `harvested_access`,
`source_access`, `access_match`, `harvested_licence`, `source_licence`,
`licence_match`, `still_exists`, `notes`), for example
`hand_check_<YYYY-MM-DD>.csv` in the same folder, in git.

TO CONFIRM: who does the hand checks. Abacus and cIRcle need a UBC login.

Next: [2.5](#25-the-settings-for-l10).

### 2.5 The settings for L10

**What it does:** opens the Lunaris settings; set `SOURCE_CHECK_HAND_FILE`
to the new hand check file, `SOURCE_CHECK_DATE` to the day of the fetch,
and `SOURCE_CHECK_HAND_DATE` to the day of the hand checks.
**Where:** laptop, in `backend`.

```
nano pipeline/lunaris/lunaris_settings.py
```

**Example (November 2026):** `SOURCE_CHECK_DATE = "2026-11-02"`,
`SOURCE_CHECK_HAND_DATE = "2026-11-03"`.
**Good result:** saved.
**If not:** as before.

Next: [3](#3-the-source-check-file-for-the-site-l10).

## 3. The source check file for the site (L10)

Last run: Lunaris, November 3, 2026.

L10 writes to `data/api/dataset_source_checks.parquet`, where monthly Part
2 takes it from. Move the old one aside first.

**What it does:** keeps the old file.
**Where:** laptop, in `backend`.

```
mkdir -p data/api_source_checks_before_<YYYY_MM_DD>
mv data/api/dataset_source_checks.parquet data/api_source_checks_before_<YYYY_MM_DD>/
```

**Good result:** no output. From now until monthly Part 2's install, do
not restart the API on your laptop: its data folder is half old, half new.
**If not:** check the path.

**What it does:** turns the source check and the hand checks into the
site's file.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/export_dataset_source_checks.py --set RESULTS_DIR=<results folder>
```

**Good result:** `wrote data/api/dataset_source_checks.parquet: ...` and
the counts. November 2026: a row for all 3,578 shown datasets, 3,391 with
a checked access; access differs from the record for 299; and the counts
of removed datasets.
**If not:** it stops if a source check file is missing (it names it), if
the check names a dataset the site does not show, if a dataset is checked
twice by hand, or if a hand check comes from a catalogue it does not
know. A new catalogue needs code in `export_dataset_source_checks.py`.

Next: [4](#4-the-dataone-export-d9), once Part 4 is done.

## 4. The DataONE export (D9)

Last run: DataONE, November 30, 2026.

D9 reads the new Lunaris export (L9) and the DataONE filter 3 table (D8d).
It writes to `data/dataone/export/`, which monthly Part 2 reads.

**What it does:** keeps the old export.
**Where:** laptop, in `backend`.

```
mkdir -p data/dataone/export_before_<YYYY_MM_DD>
mv data/dataone/export/dataone_datasets.parquet data/dataone/export/dataone_lunaris_copies.parquet data/dataone/export_before_<YYYY_MM_DD>/
```

**Good result:** no output.
**If not:** check the paths.

**What it does:** writes the DataONE datasets the site shows, in the form
of the Lunaris table, with copy groups, and the table of DataONE records
that are copies of a Lunaris dataset.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/export_dataone_datasets.py
```

**Good result:** `dataone_datasets.parquet` and
`dataone_lunaris_copies.parquet` in `data/dataone/export/`. The current
files (November 30, 2026): 3,440 datasets (bc_data 984, pending 2,456)
and 1,081 copies of Lunaris datasets.
**If not:** it stops on a repository with no readable name: add it to
`backend/pipeline/dataone/dataone_repository_names.csv` (or see
`dataone_node_list.py`, which compares the names with DataONE's official
list). It stops if the files are there (`--replace`).

**What it does:** saves the settings and the hand checks of this part.
**Where:** laptop, in the repository's top folder.

```
git add backend/pipeline/lunaris/lunaris_settings.py backend/pipeline/lunaris/source_check/hand_check_<YYYY-MM-DD>.csv
git commit -m "Source check of <YYYY-MM-DD>"
```

**Good result:** one commit.
**If not:** `git status` shows what is left.

Next: [5](#5-links-install-and-deploy-monthly-part-2-and-part-3).

## 5. Links, install and deploy: monthly Part 2 and Part 3

Last run: December 17, 2026 (monthly, on the November datasets).

Monthly Part 2 does the rest: it matches the new datasets' organism names
to the species (L11a, L11c, DataONE D10), merges everything
(`build_api_datasets.py`), runs the website's own start-up checks, and
compares with what is installed now. Use the newest monthly Part 1 site
files. Expect the comparison to show large changes: the datasets
themselves are new.

1. Dry run, then the real run:
   `../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder> --dry-run`
   ([Part 2, 2.3 and 2.4](../monthly-update/2-laptop-dataset-links.md#23-look-at-the-plan-first-dry-run)).
2. Read the report, above all "To review"
   ([2.5](../monthly-update/2-laptop-dataset-links.md#25-read-the-report)).
   New organism names that match nothing are normal after a refresh; the
   name check is in
   [2.6](../monthly-update/2-laptop-dataset-links.md#26-only-when-rows-were-added-to-the-name-list-the-name-check).
3. If step 6 stops on the start-up checks: `backend/api/licence_hand_decisions.csv`
   names a dataset that is no longer shown or has a new title, or
   `backend/api/dataset_repositories.csv` needs a new repository. Fix the
   file, commit, and paste the line it printed.
4. Install
   ([2.7](../monthly-update/2-laptop-dataset-links.md#27-install-the-new-files)),
   look at the site
   ([2.8](../monthly-update/2-laptop-dataset-links.md#28-look-at-the-site-on-your-laptop)),
   commit ([2.9](../monthly-update/2-laptop-dataset-links.md#29-commit-what-this-month-changed)).
5. Deploy with the data:
   [monthly Part 3](../monthly-update/3-deploy.md#21-look-at-the-plan-dry-run).

**Good result:** the site shows the new datasets; the report's
comparison counts them.
**If not:** [Part 2's section on stops](../monthly-update/2-laptop-dataset-links.md#3-when-it-stops-or-something-is-wrong);
to undo the install,
[Part 2, 3.6](../monthly-update/2-laptop-dataset-links.md#36-undo-the-install).

Next: done until the next refresh.

## 6. Things that went wrong before

- **CanWIN copies of Open Canada records** were asked of CanWIN, whose API
  did not know their ids. The check asks open.canada.ca for a CanWIN record
  whose id is a UUID; 87 CanWIN records with name ids are Water Hub copies,
  checked by hand.
- **PANGAEA's metadata gives no access**, and Lunaris marks every PANGAEA
  record restricted; the 8 PANGAEA datasets were checked by hand (all
  open, CC BY 4.0).
- **A rerun of the compare changes embargo results**: it compares embargo
  dates with the day it runs.
- **The old export in the way.** L9, L10 and D9 stop if their file is
  already there; move the old one aside (sections 1, 3 and 4).
- **Deploying before the links.** The API refuses to start if a link
  points to a species key that no longer exists: always install through
  monthly Part 2, never by copying files by hand.

Next: [7](#7-not-settled-yet-to-confirm).

## 7. Not settled yet (TO CONFIRM)

- Whether a new harvest needs a full new source check, or only the new
  datasets (section 2).
- Who does the source check's hand checks (Abacus and cIRcle need a UBC
  login).
- Whether DataONE should get a source check too (only Lunaris was
  checked).

Next: the [start page's list](README.md#not-settled-yet-to-confirm).
