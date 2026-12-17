# Part 1. The harvests, on your laptop

This is Part 1 of the [datasets refresh](README.md): a new harvest of
Lunaris (steps L1 and L2) and of DataONE (D1 to D5), and the new names in
the settings. Previous part: none, this is the first. Next part:
[Part 2, Fir](2-fir.md) the first time, otherwise
[Part 3, the Lunaris filters](3-lunaris-filters.md).

This guide was written from the code and the notes of the last real runs
(Lunaris October 2026, DataONE November 2026); it has not been run end to
end in this form. Each step says when it last really ran.

## The order of the steps

**The normal path:**

1. Harvest Lunaris (2.1) and check it (2.2).
2. Name the new Lunaris harvest in the settings (2.3).
3. Name the new DataONE harvest in the settings (3.1).
4. Harvest DataONE (3.2), mark the old versions (3.3), fetch and read the
   documents with several boxes (3.4), group the boxes (3.5), and group
   every record against BC (3.6).
5. Commit the settings. DataONE now waits for the Lunaris filters
   (Part 3); D6 is in Part 4.

The Lunaris and DataONE harvests ask different servers, so they can run at
the same time, in two terminals.

**The path after a stop:**

1. Read the last lines the step printed.
2. Fix the cause (section 4 lists what went wrong before).
3. Run the same command again: L1, D1 and D3 carry on from what they
   saved. Do it on the same day if you can.
4. When it ends well, go on with the next step.

```mermaid
flowchart TD
  L1["2.1 L1 harvest Lunaris"] --> L2["2.2 L2 check"] --> LS["2.3 Lunaris settings"]
  DS["3.1 DataONE settings"] --> D1["3.2 D1 harvest DataONE"] --> D2["3.3 D2 versions"] --> D3["3.4 D3 documents"] --> D4["3.5 D4"] --> D5["3.6 D5"]
  LS --> P3["Part 3"]
  D5 --> W["Waits for Part 3, then Part 4"]
  L1 -->|stopped| R["Run the same command again"] --> L1
  D1 -->|stopped| R2["Read why; run the same command again"] --> D1
```

## How to read the commands

**Each command** comes with: what it does, where to type it, the command,
an example with the real values of the last run, what a good result looks
like (with the numbers of the last run), and what to do if not.

**Anything in `<...>` is replaced, together with the angle brackets.** For
example `<YYYY_MM_DD>` becomes `2027_03_01`. Typing a placeholder as it is
does not work: the shell reads `<` as "read from this file". A command
marked **(shape only)** shows the form of a line you build yourself; it is
not typed as it is.

| Placeholder | What to write | Example (last run) |
|---|---|---|
| `<YYYY_MM_DD>` | The day a harvest starts, with underscores | `2026_10_20` (Lunaris), `2026_11_18` (DataONE) |
| `<earlier harvest>` | The folder of the harvest before | `data/lunaris/harvest_2026_10_20` |

**Where you are.** Every command in this part is typed on your laptop, in
the repository's `backend` folder (on the Mac of December 2026,
`~/Desktop/BCBN/BCBN-Dashboard/backend`).

| Machine | The prompt looks like |
|---|---|
| Your laptop, a Mac | `<user>@<computer> backend %` |
| Your laptop, Windows with WSL | `<user>@<computer>:~/.../backend$` |

**Long jobs.** On a Mac, `caffeinate -i` in front of a command keeps the
Mac awake until it ends. Leave the terminal open.

## 1. What this part does

| Step | Script | What it does | Last run | How long (last run) |
|---|---|---|---|---|
| L1 | `pipeline/lunaris/lunaris_harvest_only.py` | Downloads every Lunaris record (OAI-PMH ListRecords, `oai_datacite`, from `https://www.lunaris.ca/oai/`, no set, no date). | Lunaris, October 20, 2026 | About 2 h 10 min to 2 h 20 min |
| L2 | `pipeline/lunaris/check_harvest.py` | Prints the numbers that show whether the harvest is complete. | Lunaris, October 20, 2026 (again on 2026-12-17, without `--live`) | Seconds |
| D1 | `pipeline/dataone/harvest_dataone.py` | Downloads every metadata record from DataONE's search API. | DataONE, November 18, 2026 | About 17 min (128 requests) |
| D2 | `pipeline/dataone/mark_versions.py` | Marks the old versions. | DataONE, November 2026 | Minutes |
| D3 | `pipeline/dataone/fetch_multibox_documents.py` | Downloads the original document of every record with more than one box, then reads every box. | DataONE, November 2026 | About 2 h for the download |
| D4 | `pipeline/dataone/classify_multibox_records.py` | Groups each multi-box record by how its boxes lie against BC. | DataONE, November 2026 | Minutes |
| D5 | `pipeline/dataone/build_dataone_groups.py` | Groups every latest record against BC, and says which go on to filter 2. | DataONE, November 2026 | Minutes |

Each step's inputs and outputs are in the step tables of
[the Lunaris README](../backend/pipeline/lunaris/README.md#3-the-scripts)
and [the DataONE README](../backend/pipeline/dataone/README.md#3-the-scripts).

Next: [2.1](#21-harvest-lunaris-l1).

## 2. Lunaris

### 2.1 Harvest Lunaris (L1)

Last run: Lunaris, October 20, 2026.

Always harvest in full ([why](README.md#when-to-do-a-refresh)). The
script stops at once if the folder already holds a finished harvest, so a
finished harvest is never fetched again by accident.

**What it does:** makes the new harvest's folder.
**Where:** laptop, in `backend`.

```
mkdir -p data/lunaris/harvest_<YYYY_MM_DD>
```

**Example (October 20, 2026):** `mkdir -p data/lunaris/harvest_2026_10_20`
**Good result:** no output.
**If not:** check you are in `backend` (`pwd` ends in `/backend`).

**What it does:** downloads every Lunaris record into that folder, and
keeps a log of what it printed.
**Where:** laptop, in `backend`.

```
caffeinate -i ../.venv/bin/python pipeline/lunaris/lunaris_harvest_only.py --outdir data/lunaris/harvest_<YYYY_MM_DD> 2>&1 | tee data/lunaris/harvest_<YYYY_MM_DD>/harvest.log
```

**Example (October 20, 2026):**
`caffeinate -i ../.venv/bin/python pipeline/lunaris/lunaris_harvest_only.py --outdir data/lunaris/harvest_2026_10_20 2>&1 | tee data/lunaris/harvest_2026_10_20/harvest.log`
(On Windows with WSL, leave out `caffeinate -i`.)
**Good result:** a line every 5,000 records (`Saved shard 32 (165000
processed)`), then, after about 2 h 15 min:

```
Saved final shard 33 (168278 processed)

Done. 168,278 records -> .../lunaris_full_harvest.parquet
Raw XML of 168,278 records -> .../lunaris_raw_xml.parquet
Unreadable records this run: 0 (in the raw XML only)
```

**If not:** if it stops part way (a network error, the laptop slept), run
the same line again, the same day if you can: it counts the saved batches
and carries on after them. After a long gap the feed may have changed, so
start again in a new folder. If it says the folder already holds
`lunaris_full_harvest.parquet`, the harvest is finished: go to 2.2.

Next: [2.2](#22-check-the-harvest-l2).

### 2.2 Check the harvest (L2)

Last run: Lunaris, October 20, 2026. Run again on 2026-12-17 without
`--live`, for the numbers below.

A harvest can end cleanly and still be wrong: on October 9, 2026 the Dryad
set held only 67 records because of a feed problem (5,958 after Lunaris
fixed it). This step shows that kind of problem. It only prints. With
`--live` it asks the feed twice for its counts (nothing is downloaded).

**What it does:** prints the new harvest's numbers, compares them with the
earlier harvest, and asks the feed for its own counts.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/check_harvest.py data/lunaris/harvest_<YYYY_MM_DD> --compare <earlier harvest> --live
```

**Example (the next refresh):**
`../.venv/bin/python pipeline/lunaris/check_harvest.py data/lunaris/harvest_2027_03_01 --compare data/lunaris/harvest_2026_10_20 --live`
(`2027_03_01` stands for the day you harvested.)
**Good result:** the table, then `No warnings.` The October 20, 2026
harvest, checked on its own:

```
records fetched (raw XML)                       168,278
records read                                    168,278
unreadable (raw only)                                 0
unique ids                                      168,067
duplicate rows                                      211
ids that appear more than once                      166
Dryad records                                     5,958
```

About 200 rows repeat an id in every harvest; that is normal (each id is
kept once later). With `--compare`, a table lists every catalogue whose
count moved by at least 50 records and 10%. Look at each one: a new
catalogue may need a row in `bc_filter_sources.csv` and
`lunaris_catalogue_names.csv` (see [the hand-kept files](README.md#hand-kept-files)).
**If not:** each warning names what to look at. A Dryad count far below
the earlier one, or fetched far from the feed's total, means a feed
problem: tell Lunaris and harvest again later, in a new folder. A warning
never stops anything; do not go on until you can explain each one.

Next: [2.3](#23-name-the-new-lunaris-harvest-in-the-settings).

### 2.3 Name the new Lunaris harvest in the settings

Every Lunaris laptop step reads its folders from
[lunaris_settings.py](../backend/pipeline/lunaris/lunaris_settings.py).
Change these now, so the later steps read the new harvest and write new
folders instead of stopping on the October ones. Each value has a comment
in the file saying which step writes it and which reads it.

| Setting | October 2026 value | New value (shape) |
|---|---|---|
| `HARVEST_DIR` | `data/lunaris/harvest_2026_10_20` | `data/lunaris/harvest_<YYYY_MM_DD>` (keep this form: the site reads the harvest date from it) |
| `FILTER2_RUN_4B_CSV`, `FILTER2_RUN_35B_CSV` | the two merged CSVs of October | set in Part 3, when the runs are merged |
| `RULES_FIRST`, `RULES` | `rules_2026_10.csv`, `rules_2026_10_v2.csv` | new names, for example `data/lunaris_bc_filter/rules_<YYYY_MM>.csv` for both |
| `GEO_RUN`, `GEO_RUN_NEW` | the two October geography runs | set in Part 3, when the runs come back |
| `FILTER3_FINAL_DIR`, `FILTER2_COMPARE_DIR`, `FILTER3_UNION_DIR` | `filter3_final`, `filter2_35b_compare`, `filter3_final_union` | new folder names, for example with `_<YYYY_MM>` at the end |
| `EXPORT_DIR` | `data/lunaris_export` | keep: monthly Part 2 reads this folder ([Part 5](5-export-and-links.md)) |

Leave `GEO_LABEL_RUN`, `LABEL_SAMPLE_DIR`, `LABELS_FINAL`, the test set
names and the `GEO_RUN_` model and prompt values as they are: they belong
to the October label sets and the chosen model.

**What it does:** opens the settings file in an editor. Change the values,
save, and leave.
**Where:** laptop, in `backend`.

```
nano pipeline/lunaris/lunaris_settings.py
```

**Good result:** the file saved. To see what you changed: `git diff
pipeline/lunaris/lunaris_settings.py`.
**If not:** a script that reads a setting you mistyped stops with a
message naming it.

**What it does:** checks the settings file still reads, and shows the new
harvest's path and date.
**Where:** laptop, in `backend`.

```
../.venv/bin/python -c "import sys; sys.path.insert(0, 'pipeline/lunaris'); import lunaris_settings as s; print(s.HARVEST, s.HARVEST_DATE)"
```

**Good result:** the new path and date, like
`data/lunaris/harvest_2027_03_01/lunaris_full_harvest.parquet 2027-03-01`.
**If not:** a Python error names the line; fix it in the editor.

Next: [3.1](#31-name-the-new-dataone-harvest).

## 3. DataONE

### 3.1 Name the new DataONE harvest

Last run: DataONE, November 18, 2026.

Every DataONE step reads its folders from
[dataone_settings.py](../backend/pipeline/dataone/dataone_settings.py).
Change these before D1, so D2 to D5 find the new harvest.

| Setting | November 2026 value | New value (shape) |
|---|---|---|
| `HARVEST_NAME` | `harvest_2026_11_18` | `harvest_<YYYY_MM_DD>` (keep this form) |
| `FILTER2_FULL_RUN_NAME`, `FILTER2_TEST_RUN_NAME` | `dataone_harvest_2026_11_18`, `dataone_test200` | `dataone_harvest_<YYYY_MM_DD>`, `dataone_test200_<YYYY_MM_DD>` |
| `FILTER2_FIR_RUN_4B`, `FILTER2_FIR_RUN_35B`, `FILTER2_FIR_TEST_4B`, `FILTER2_FIR_TEST_35B` | the four November run folders | `fir_` and the new names, as in November ([Part 4](4-dataone-filters.md)) |
| `CUT_RERUN_INPUT_4B`, `CUT_RERUN_INPUT_35B`, `FILTER2_FIR_RERUN_4B`, `FILTER2_FIR_RERUN_35B` | the one-off reruns of 2026-11-23 | names that do not exist, for example with the new date: D7c reads a rerun folder whenever it is there, and stops if it does not match the new run |
| `FILTER3_FULL_INPUT_NAME`, `FILTER3_TEST_INPUT_NAME`, `FILTER3_FIR_RUN` | `dataone_needs_llm`, `dataone_label_test`, `dataone_needs_llm_qwen3.6-35b-a3b_nofa` | the same with `_<YYYY_MM_DD>` added |
| `FILTER3_RESULTS_DIR` | `dataone_filter3_final_2026-11-24` | a new folder name under `RESULTS_DIR` |

`DATA_DIR` stays `data/dataone`; the export folder inside it is fixed
(monthly Part 2 reads it).

**What it does:** opens the settings file. Change the values, save, leave.
**Where:** laptop, in `backend`.

```
nano pipeline/dataone/dataone_settings.py
```

**Good result:** the file saved.
**If not:** as in 2.3.

The site's monthly script names the DataONE versions file once more, and a
test checks the two agree. Change it to the new harvest too.

**What it does:** opens the monthly links script at the line that names
the DataONE harvest (`DATAONE_VERSIONS`, about line 125). Change
`harvest_2026_11_18` there to the new `HARVEST_NAME`, save, leave.
**Where:** laptop, in `backend`.

```
nano +125 pipeline/monthly_dataset_links.py
```

**Good result:** the line reads
`DATAONE_VERSIONS = (BACKEND_DIR / "data" / "dataone" / "harvest_<YYYY_MM_DD>"`.
**If not:** if the line moved, search for `DATAONE_VERSIONS` (Ctrl+W in
nano).

**Important:** until the new DataONE export is installed (Part 5), monthly
Part 2 would now look for the new harvest's versions file. Do not run a
monthly update between this step and the end of Part 5 with these changes
committed; or keep these changes on a separate branch until then.

TO CONFIRM: whether to do the refresh on a branch, so a monthly update can
still run from `main` in the meantime.

**What it does:** checks that the test agrees with the settings.
**Where:** laptop, in `backend`.

```
../.venv/bin/python -m pytest tests/test_monthly_dataset_links.py -q
```

**Good result:** `passed`, no failures.
**If not:** a failure naming `DATAONE_VERSIONS` means the two names still
differ.

Next: [3.2](#32-harvest-dataone-d1).

### 3.2 Harvest DataONE (D1)

Last run: DataONE, November 18, 2026 (12:50 to 13:07, 128 requests).

D1 asks DataONE's public search API
(`https://cn.dataone.org/cn/v2/query/solr/`) for
`formatType:METADATA AND -obsoletedBy:*`, 10,000 records a page, at most
one request a second, with the User-Agent `BCBN-Dashboard (BC Biodiversity
Network, UBC; bcbn@biodiversity.ubc.ca)` (the `USER_AGENT` setting). It
stops at once on any answer other than 200, with no retry, and never sends
more than 200 requests for one folder (a full harvest needs about 127).
It refuses to write into a folder git does not ignore.

**What it does:** a test harvest of 2 pages into a test folder, to check
the API answers as before.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/harvest_dataone.py --outdir data/dataone/harvest_test_<YYYY_MM_DD> --max-pages 2 --request-limit 3
```

**Example (November 18, 2026):** the folder was
`data/dataone/harvest_test_2026_11_18`.
**Good result:** two pages saved, no error. Nothing reads the test folder.
**If not:** a folder name already used carries on from its saved cursor:
give a new name.
**If not:** a 403, 429 or 503 means DataONE refuses: stop, and do not try
again the same day.

TO CONFIRM: who decides what to do if DataONE refuses (the code says "tell
Lucia").

**What it does:** the full harvest, into the folder named by
`HARVEST_NAME`.
**Where:** laptop, in `backend`.

```
caffeinate -i ../.venv/bin/python pipeline/dataone/harvest_dataone.py --outdir data/dataone/harvest_<YYYY_MM_DD>
```

**Example (November 18, 2026):**
`caffeinate -i ../.venv/bin/python pipeline/dataone/harvest_dataone.py --outdir data/dataone/harvest_2026_11_18`
**Good result:** about 126 pages, then `dataone_full_harvest.parquet` in
the folder. November 18: 1,251,644 metadata records (125 pages of 10,000
and one of 1,644). It also prints how many ids appear more than once.
**If not:** if it stopped part way, run the same line again with the same
`--outdir`: it starts from the next cursor in `progress.json`. Do it on the
same day: DataONE changes every day, and after a long gap a record can be
missed or saved twice; then start again in a new folder.

Next: [3.3](#33-mark-the-old-versions-d2).

### 3.3 Mark the old versions (D2)

Last run: DataONE, November 2026.

**What it does:** adds three columns that mark each record's old versions
(by `obsoletes` and `seriesId`); nothing is deleted.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/mark_versions.py
```

**Good result:** `dataone_full_harvest_versions.parquet` in the harvest
folder. November 2026: 1,203,893 latest and 47,751 old versions
(1,251,644 in all).
**If not:** it stops if the harvest holds an id twice. The November
harvest had none, and the code does not say yet what to do then.
TO CONFIRM: what to do if a new harvest holds an id twice.

Next: [3.4](#34-documents-with-several-boxes-d3).

### 3.4 Documents with several boxes (D3)

Last run: DataONE, November 2026.

The search API keeps only a record's first box. So D3 downloads the
original document of every latest record with more than one box, from
DataONE's object API (`https://cn.dataone.org/cn/v2/object/<id>`), then
reads every box. It stops on a 403, 429 or 5xx, and after more than 20
"not found" answers; it never sends more than 5,400 requests for one
folder.

**What it does:** lists the records and checks the request limit covers
them. Sends nothing.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/fetch_multibox_documents.py --check
```

**Good result:** the number of records to fetch, within the limit.
November 2026: 5,328 records.
**If not:** if the limit does not cover them, ask before raising
`DOCUMENT_REQUEST_LIMIT`.

**What it does:** downloads the documents, about 2 hours.
**Where:** laptop, in `backend`.

```
caffeinate -i ../.venv/bin/python pipeline/dataone/fetch_multibox_documents.py
```

**Good result:** one gzipped file per record in `originals/`, with
`index.csv` and `requests_log.csv`.
**If not:** run the same line again: it skips every id already in
`originals/index.csv`.

**What it does:** reads every box from the documents.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/fetch_multibox_documents.py --parse
```

**Good result:** `originals_boxes.parquet`. November 2026: 85,463 boxes
from 5,326 records. Formats it cannot read are listed in
`originals/parse_log.csv`.
**If not:** read `originals/parse_log.csv`.

Next: [3.5](#35-group-the-multi-box-records-d4).

### 3.5 Group the multi-box records (D4)

Last run: DataONE, November 2026.

**What it does:** groups each multi-box record by how its boxes lie
against BC's outline (`frontend/src/geo/bc_boundary_gbif.wkt`).
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/classify_multibox_records.py
```

**Good result:** `dataone_multibox_groups.parquet`, one row per
multi-box record (5,328 in November 2026).
**If not:** it stops if the output is already there: add `--replace` only
if you mean to write it again.

Next: [3.6](#36-group-every-record-against-bc-d5).

### 3.6 Group every record against BC (D5)

Last run: DataONE, November 2026.

Boxes are checked for swapped corners, a missing minus sign and west
greater than east. A record entirely outside BC does not go on: this drops
most of DataONE before any model is asked.

**What it does:** writes every latest record's group and whether it goes
on to filter 2, and prints the November counts beside the new ones.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/build_dataone_groups.py
```

**Good result:** `dataone_groups.parquet`. November 2026, of 1,203,893
latest records: entirely_outside 929,821; no_box 246,155;
touches_bc_partly 12,895; west_gt_east 11,824; inside_bc 2,058;
sign_check 901; send_to_llm 238; touches_bc_all_inside 1. 274,072 go on
to filter 2. The counts it prints beside the new ones
(`LAST_GROUP_COUNTS`) are from the report of 2026-11-19, before the sign
check; they stop nothing.
**If not:** large changes in a group are worth a look before going on.

**What it does:** saves the settings changes in git.
**Where:** laptop, in the repository's top folder (`cd ..` from `backend`).

```
git add backend/pipeline/lunaris/lunaris_settings.py backend/pipeline/dataone/dataone_settings.py backend/pipeline/monthly_dataset_links.py
git commit -m "Settings for the <YYYY_MM_DD> harvests"
```

**Good result:** one commit with the three files.
**If not:** see the branch question in 3.1.

DataONE now waits for the Lunaris filters: D6 reads the Lunaris filter 3
table (L8c).

Next: [Part 2](2-fir.md) if you have never run on Fir, otherwise
[Part 3](3-lunaris-filters.md).

## 4. Things that went wrong before

- **A harvest that ended cleanly but was wrong.** On October 9, 2026 the
  Lunaris feed sent only 67 Dryad records (5,851 in September). Nothing
  stopped. L2 with `--compare` and `--live` now shows it. Lunaris fixed the
  feed; the October 20 harvest had 5,958.
- **"Only what changed" does not work for Lunaris.** Between October 9 and
  20, 890 of 898 new ids had old datestamps; in December six Polar Data
  Catalogue records changed without a new datestamp. Harvest in full.
- **Repeated ids.** About 200 rows repeat an id in every Lunaris harvest
  (166 ids, 211 rows on October 20). The later steps keep the row with
  the latest datestamp.
- **A resumed harvest on another day.** L1 named its folder by the day it
  started, so a run resumed the next day without `--outdir` would start a
  new folder. Always give `--outdir`.
- **The Mac went to sleep.** Use `caffeinate -i` for L1, D1 and D3.

Next: [5](#5-not-settled-yet-to-confirm).

## 5. Not settled yet (TO CONFIRM)

- Whether to do the refresh on a git branch (3.1).
- Who decides what to do if DataONE refuses requests (3.2).
- What to do if a new DataONE harvest holds an id twice (3.3).
- Whether Lunaris can send only changed records (see the
  [start page](README.md#when-to-do-a-refresh)).

Next: [Part 2](2-fir.md) or [Part 3](3-lunaris-filters.md).
