# The datasets refresh

A datasets refresh makes the Datasets page again from new harvests of
Lunaris and DataONE. It runs both LLM filters on Fir, checks the hand
decisions, runs the source check, exports the datasets and links them to
the species. Then the [monthly update](../monthly-update/README.md)'s Part 2
and Part 3 install and deploy the new files.

**This guide was written from the code and from the notes of the last
real runs: Lunaris in October 2026 and DataONE in November 2026.** It
could not be tested end to end before it was written. Every step says when
it was last really run. When this guide and the code disagree, the code is
right; the step tables of
[backend/pipeline/lunaris/README.md](../backend/pipeline/lunaris/README.md)
(L1 to L11) and
[backend/pipeline/dataone/README.md](../backend/pipeline/dataone/README.md)
(D1 to D10) are built from the code too.

Lines that start with "TO CONFIRM:" are facts that are not settled yet.
They are listed again at the [end of this page](#not-settled-yet-to-confirm)
and at the end of each part.

## When to do a refresh

Not every month. The monthly update only renews the links between the
datasets and the species; the datasets themselves stay as they are. A
refresh is needed when the catalogues have changed enough that the
Datasets page is out of date.

TO CONFIRM: how often to refresh. It is not decided; ask Evan.

Always harvest in full. Lunaris does not record deleted records (its
Identify answer says deletedRecord "no"), and its datestamps do not show
what changed: between the harvests of October 9 and October 20, 2026, 890
of the 898 new ids had datestamps before October 9, and in December 2026
six Polar Data Catalogue records had changed without a new datestamp.

TO CONFIRM: whether Lunaris has a way to send only the records that
changed. Lunaris (Tristan) was asked by email on 2026-12-16; no answer yet.

## How long it takes

About one to two weeks of work, most of it waiting for Fir's queue and
doing the hand checks. The steps themselves:

| Part | Machine time, last run | Your time |
|---|---|---|
| 1. Harvests | Lunaris about 2 h 15 min; DataONE about 17 min, then about 2 h for the documents with several boxes | Minutes to start and check |
| 2. Fir, first time only | An hour or two, mostly downloading the models | The same |
| 3. Lunaris filters | Filter 2: 4b about 6.5 h of wall time, 35b about 30 H100-hours; filter 3: about 1.2 h of wall time for 12,431 records, then a smaller second run | Hours: the hand decisions on failed records, and reading the reports |
| 4. DataONE filters | Filter 2: 4b about 147 slice-hours, 35b about 55; filter 3: about 47.6 slice-hours | Hours: the same kind of hand decisions (16 filter 3 records in November) |
| 5. Export, source check and links | The source check about an hour of requests; the rest minutes | A day or more: the source check's hand checks |
| Monthly Part 2 and Part 3 | Minutes | An hour: reading the report and the site |

## What you need

- **An account on the Alliance (DRAC) with a GPU allocation on Fir.** The
  runs so far used the account `def-srivast`. Logging in needs an SSH key
  and Duo.
  TO CONFIRM: whose allocation the next refresh uses, and whether
  `def-srivast` still works for a new user.
- **A laptop with the repository and its `.venv`** (a Mac, or Windows with
  WSL), as for [monthly Part 2](../monthly-update/2-laptop-dataset-links.md).
  Every laptop command here is typed in the repository's `backend` folder.
- **Disk space.** About 20 GB free on the laptop for one refresh: the
  Lunaris harvest is 400 MB, its runs about 1.7 GB, the DataONE folder
  7.2 GB. On Fir everything goes on `/scratch` (about 30 GB for the two
  models and the runs); `/home` is too small.
- **The data that is not in git** (next section).
- **The newest monthly Part 1 site files**, for Part 5.

## Data a refresh reads that is not in git

It is all on Lucia's Mac now.

TO CONFIRM: where it goes when Lucia leaves (a shared drive, the lab
server, or Evan's computer).

| Folder | Size | What reads it in a refresh |
|---|---|---|
| `backend/data/lunaris/harvest_2026_10_20/` | 400 MB | L2 compares the new harvest with it. |
| `backend/data/lunaris_llm_runs/` | 984 MB | L8a reads the 35b run on the 900 test records (`fir_test900_qwen3.6-35b-a3b_nofa`). The October full runs are kept for the record. |
| `backend/data/lunaris_bc_filter/` | 732 MB | L7 reads the 150-record label run (`fir_runs/label150_qwen3.6-35b-a3b_nofa`). |
| `backend/data/lunaris_export/` | 3.5 MB | The current Lunaris export: monthly Part 2 reads it until L9 writes the new one. |
| `backend/data/geonames/` | 3.7 GB | L6b on Fir needs only `geonames_lookup.parquet` and `geonames_codes.json` (about 680 MB); the rest can be downloaded again (`data/geonames/SOURCE.md`). |
| `backend/data/dataone/` | 7.2 GB | The current DataONE harvest and export: monthly Part 2 reads them until D9 writes the new ones. |
| `backend/data/api/` | 53 MB | The site's current files: monthly Part 2 copies `dataset_source_checks.parquet` and the three reserve files from it. |
| `Results/lunaris_source_check_2026-11/` | 131 MB, of which `raw_cache/` 107 MB | L10 reads `source_check_table.csv` and `not_checked.csv` from it, until a new source check replaces them. |

The source check scripts, the label sets and the hand checks are in git
now (`backend/pipeline/lunaris/source_check/`,
`backend/pipeline/lunaris/label_sets/`,
`backend/pipeline/dataone/label_sets/`), and the settings point there.
`RESULTS_DIR` (the folder outside the repository, given with
`--set RESULTS_DIR=<folder>` or the environment variable
`BCBN_RESULTS_DIR`) is still needed for three things only: the source
check's folder (L10 and the source check scripts), DataONE D8d's output
folder, and `bc_species_summary.csv` (only the old taxon extraction,
`build_lunaris_taxa.py`, which a refresh does not run).

## The order

The two catalogues are not independent. DataONE reuses the Lunaris
answers for records that are the same dataset, so **DataONE D6 reads the
Lunaris filter 3 table that L8c writes**: DataONE's filters cannot start
before the Lunaris filters are done. DataONE D9 reads the Lunaris export
(L9). The harvests, though, can run at the same time, and the source check
can run while Fir works on DataONE.

```mermaid
flowchart TD
  P1L["Part 1: Lunaris harvest, L1 and L2"] --> P3F2["Part 3: Lunaris filter 2 on Fir, L3"]
  P1D["Part 1: DataONE harvest, D1 to D5"] --> P4D6
  P2["Part 2: Fir, first time only"] --> P3F2
  P3F2 --> P3F3["Part 3: Lunaris filter 3, L4 to L8c (Fir for L6b and L8b)"]
  P3F3 --> P4D6["Part 4: DataONE D6, then filter 2 on Fir, D7"]
  P4D6 --> P4F3["Part 4: DataONE filter 3, D8 (Fir for D8c)"]
  P3F3 --> P5L9["Part 5: Lunaris export L9"]
  P5L9 --> P5SC["Part 5: source check and L10"]
  P4F3 --> P5D9["Part 5: DataONE export D9"]
  P5L9 --> P5D9
  P5SC --> M2["Monthly Part 2: links and install"]
  P5D9 --> M2
  M2 --> M3["Monthly Part 3: deploy"]
```

**The normal path:**

1. Part 1: harvest Lunaris (L1, L2) and DataONE (D1 to D5). They can run
   on the same day; DataONE stops after D5 and waits.
2. Part 2, only the first time on Fir: log in, set up, download the models.
3. Part 3: the Lunaris filters. Filter 2 (L3) on Fir, with both models;
   then filter 3 (L4 to L8c), with two geography runs on Fir.
4. As soon as L8c is done, two things at once:
   - Part 4: the DataONE filters (D6 to D8d), two more rounds on Fir;
   - Part 5, sections 1 to 3: the Lunaris export (L9), then the source
     check and its hand checks, then L10.
5. When D8d is done: Part 5, section 4, the DataONE export (D9).
6. Part 5, section 5: monthly Part 2 with the newest site files (it
   rebuilds the links and installs), then monthly Part 3 (deploy).

**The path after a stop.** Every step stops with a message rather than
write something half right.

1. Read the last lines it printed: they say what is wrong, and often the
   option or the file that fixes it.
2. Look in that part's "Things that went wrong before" section.
3. Fix the cause. On Fir, resubmit only what is unfinished (Part 2).
4. Run the same step again. Most steps stop if their output is already
   there: move a half-written output aside first, or add `--replace`
   where the step has it.
5. When it ends well, go on as if the first run had ended well.

```mermaid
flowchart LR
  S["A step"] -->|ended well| N["Next step"]
  S -->|stopped| R["Read the last lines"] --> F["Fix the cause, move half outputs aside"] --> S
```

| Part | What | Where |
|---|---|---|
| [1. Harvests](1-harvest.md) | L1, L2; D1 to D5; naming the new harvests in the settings | Laptop |
| [2. Fir](2-fir.md) | Logging in, first-time setup, and how every Fir run is copied, submitted, watched, resubmitted, merged and copied back | Laptop and Fir |
| [3. Lunaris filters](3-lunaris-filters.md) | L3 (filter 2, both models), L4 to L8c (filter 3) and their hand decisions | Laptop and Fir |
| [4. DataONE filters](4-dataone-filters.md) | D6, D7 (filter 2), D8 (filter 3) and their hand decisions | Laptop and Fir |
| [5. Export, source check and links](5-export-and-links.md) | L9, the source check and L10, D9, then monthly Part 2 and Part 3 | Laptop |

Next: [Part 1](1-harvest.md).

## The settings: one name per harvest

Every folder and file name of one harvest and its runs is written once,
with a comment, in
[lunaris_settings.py](../backend/pipeline/lunaris/lunaris_settings.py) and
[dataone_settings.py](../backend/pipeline/dataone/dataone_settings.py).
Every laptop script takes its defaults from them. For a refresh, change
them in the files and commit, part by part, as each part says. A value can
also be given for one run with `--set NAME=VALUE` (every laptop script
accepts the names of both files). The scripts that run on Fir do not read
the settings; their folders are given on the command line.

The site's monthly script, `backend/pipeline/monthly_dataset_links.py`,
reads the DataONE versions file from `HARVEST_NAME` in
`dataone_settings.py`, so it follows the settings with no change of its own
([Part 1, 3.1](1-harvest.md#31-name-the-new-dataone-harvest)).

## Hand-kept files

Each is a file in git that a person writes. The steps only read them
(L11b also writes the status columns of the name list). After a new
harvest, record ids, catalogues and titles change, so each is checked
again.

TO CONFIRM: who decides after Lucia leaves. So far Lucia decided (some
rows are "Claude's reading, approved by Lucia"), and the scope rules were
agreed with Evan.

| File | What it holds | Read by | Check after a new harvest |
|---|---|---|---|
| `backend/pipeline/lunaris/filter2_hand_decisions.csv` | A Lunaris record kept (`yes`) or left out (`no`) in filter 2, whatever the models said, with the reason, who and when. | L4 (failed records only), L8a, L8c | Every id still in the harvest; every record that failed in a run gets a row, or L4 and L8a stop. |
| `backend/pipeline/lunaris/filter3_hand_decisions.csv` | A Lunaris record's filter 3 class set by hand, applied to its whole copy group (47 rows in November 2026). | L8c | Every id still in the harvest, and the class still right for the new text. |
| `backend/pipeline/dataone/filter2_hand_decisions.csv` | The same for DataONE (12 rows on 2026-12-17). | D7c, D9 | Every id still a latest record (D7c stops if not); records that failed in both models need a row. |
| `backend/pipeline/dataone/filter3_hand_decisions.csv` | A DataONE record's filter 3 class set by hand (28 rows on 2026-12-17, among them the 16 records that failed in November). | D8d | Every id still kept by filter 2, and the class still right. |
| `backend/pipeline/lunaris/dataset_species_names_manual.csv` | An organism name as the datasets write it, the species it is, and its status (confirmed, deferred, rejected), `decided_by` `hand` or `rules`. | L11a, L11c, D10 (monthly Part 2) | New names the matcher cannot link; monthly Part 2 lists them. |
| `backend/api/licence_hand_decisions.csv` | A shown dataset whose own licence is set aside, with the reason the page shows. | The API, when it starts | The API refuses to start if an id is no longer a shown dataset or its title changed. |
| `backend/api/dataset_repositories.csv` | Catalogues counted as one repository in the Catalogue filter. | The API, when it starts | New repositories in both catalogues. |
| `backend/pipeline/lunaris/lunaris_catalogue_names.csv` | The readable name of each Lunaris catalogue. | L9 | L9 stops on a catalogue with no name: add it. |
| `backend/pipeline/dataone/dataone_repository_names.csv` | The readable name of each DataONE member repository. | D9 | D9 stops on a repository with no name: add it. |
| `backend/pipeline/lunaris/bc_filter_sources.csv` | Catalogues holding only BC data, or only another place's. | L4, L7, L8c, D8a | New catalogues in the harvest (L2 lists them). |
| `backend/pipeline/lunaris/bc_places.csv` | BC place names, for cross-check columns only. | L4, D8b | Nothing: it decides nothing. |
| `backend/pipeline/lunaris/geonames_hand_entries.csv` and the four `geonames_*` word lists | Places and words the GeoNames lookup adds or skips. | L6b, D8c | Only if a geography run shows a gap. |
| `backend/pipeline/lunaris/source_check/hand_check_2026-11-02.csv` | Lucia's hand checks of the source check (147 rows). | L10, the source check | A new source check needs new hand checks ([Part 5](5-export-and-links.md)). |
| The label sets: `backend/pipeline/lunaris/label_sets/`, `backend/pipeline/dataone/label_sets/`, `backend/pipeline/lunaris/llm/test_set_reviewed_harvest_2026_10.csv` | Records checked by a person, to score the models. | L7, L8a, D7a, D8a, D8b, D8d | Whether a new harvest needs new label sets is not decided. |
| `backend/pipeline/lunaris/llm/prompt_examples_v6.json` | The worked examples of the filter 2 prompt. | L3 | Nothing, unless the prompt changes. |

Written in the code, not in a file: the 7 DFO trawl series and 3 Hakai
records whose filter 3 class Lucia checked by hand on 2026-10-27
(`build_filter3_final.py`, L7), and the catalogues the source check's hand
checks cover (`export_dataset_source_checks.py`, L10).

## Where to find the rest

- How each step works: the step tables in
  [the Lunaris README](../backend/pipeline/lunaris/README.md#3-the-scripts)
  and [the DataONE README](../backend/pipeline/dataone/README.md#3-the-scripts).
- Fir in detail, as a dated log of the October and November runs:
  [backend/pipeline/lunaris/llm/fir/README.md](../backend/pipeline/lunaris/llm/fir/README.md),
  sections 0 to 10.
- The source check: [backend/pipeline/lunaris/source_check/README.md](../backend/pipeline/lunaris/source_check/README.md).
- After the refresh: [monthly Part 2](../monthly-update/2-laptop-dataset-links.md)
  and [Part 3](../monthly-update/3-deploy.md).
- Lists to go through by hand when there is time, none urgent:
  [review-later/](../review-later/README.md).

## Not settled yet (TO CONFIRM)

- How often to refresh (ask Evan).
- Whether Lunaris can send only the records that changed (asked 2026-12-16).
- Whose Fir allocation the next refresh uses.
- Where the data that is not in git goes when Lucia leaves.
- Who decides the hand-kept files after Lucia leaves.
- The rest, part by part: [Part 1](1-harvest.md#5-not-settled-yet-to-confirm),
  [Part 2](2-fir.md#6-not-settled-yet-to-confirm),
  [Part 3](3-lunaris-filters.md#6-not-settled-yet-to-confirm),
  [Part 4](4-dataone-filters.md#5-not-settled-yet-to-confirm),
  [Part 5](5-export-and-links.md#7-not-settled-yet-to-confirm).
