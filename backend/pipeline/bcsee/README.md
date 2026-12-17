# The BC status steps (`backend/pipeline/bcsee/`)

This is the guide to the scripts that bring BC's conservation statuses onto
the species cards. They take the province's BC Species and Ecosystems
Explorer (**BCSEE**) list, match each name to a GBIF species, and gather
the statuses of each GBIF species into one row. They run on the server,
**mank03**, once a month, as steps 8 to 10 of the monthly update, after
the GBIF steps 1 to 7 ([../gbif/README.md](../gbif/README.md)).
**Start here:** to see what each script reads and writes, look at the
picture in section 2 and the table in section 3. Before running anything,
read section 5. To run the whole monthly update with one command, see
section 6.

Every script starts with the same short header: **What it does**, **When
to run**, **Input**, **Output** and **Rules**. This guide is built from
those headers and the code; when they disagree, the code is right.

## 1. What this folder makes

BCSEE is a species list, not observation data: one row is one species,
subspecies, variety, population or ecological community, with its
conservation status (Red, Blue or Yellow list, provincial and global
ranks, federal listings). This folder turns it into one table,
`bcsee_status_by_gbif_species.parquet`, with one row per GBIF species and
a list of its BCSEE entries. **That is the one output the website uses**:
the API reads it for the BC status section of the species card (with the
federal statuses, COSEWIC and SARA), the English names in search and the
species lists, the status filter on those lists, and the CSV downloads.

### What the table holds

`build_bcsee_status_display.py` gathers every BCSEE entry that points to
the same GBIF species key into one row:

- Entries with a shown status (Red, Blue, Yellow, Exotic), and entries that
  are in BCSEE without one (Not Reviewed, Unknown, Accidental, No Status),
  so the site can tell "in BCSEE but no status" from "not in BCSEE".
  Extinct entries are left out, as the GBIF cleaning leaves out extinct
  taxa, and so is the one Other entry for now; the run lists them.
- `statuses` holds only the shown statuses (empty for a species without
  one). Every entry keeps its own BCSEE value as its `status`, so a Not
  Reviewed subspecies is never mixed up with its species' status.
- Every entry keeps BCSEE's own `classification_level` (Species,
  Subspecies, Variety or Population), so the card can tell a separate
  BCSEE species from a subspecies.
- Every entry keeps its federal status as BCSEE records it (`cosewic`,
  `cosewic_date`, `sara_schedule`, `sara_status`, `sara_date`).
- Every row says where the statuses come from, for the site to show next to
  each status: `status_source` ("BC Species and Ecosystems Explorer
  (BCSEE)"), `status_source_date` (the date the province made the BCSEE
  export, 2026-05-05 now) and `status_pulled_on` (the date `pull_bcsee.py`
  ran, 2026-09-26 now).

A CSV copy, `bcsee_status_by_gbif_species.csv`, is made to open in a
spreadsheet; no script reads it.

### Licence

The BCSEE export that `pull_bcsee.py` downloads (`SummaryExportAll.xlsx`)
is under the Open Government Licence – British Columbia (version 2.0).
Evidence, checked 2026-10-15: BCSEE's export page,
https://a100.gov.bc.ca/pub/eswp/jsp/export.jsp, links "Summary Export All"
and says "Note: The data contained in the Results Export in BCSEE are
provided under the Open Government License – BC"; the file's own Metadata
sheet said "Open Government License– BC" ("Generated May 5 2026"). The
copy of 29 October 2026 has no Metadata sheet, so the file itself no longer
carries the licence line; the export page's note above still does. The BC
Data Catalogue record "BC Species and Ecosystems Explorer" is marked
"Access Only", which appears to be about the BCSEE application rather than
the exported data. As the licence asks, the site shows its attribution
statement, "Contains information licensed under the Open Government
Licence – British Columbia.", linked to the licence
(https://www2.gov.bc.ca/gov/content/data/policy-standards/data-policies/open-data/open-government-licence-bc),
in the page footer and in the Sources section of every species card.

## 2. How the steps connect

Each arrow goes from a file to the script that reads it, or from a script
to the file it writes. All files except the hand-kept ones and the two
from the GBIF steps are in `--data-dir` on the server; `bcsee_raw/` is a
folder inside it. The species key merge comes from GBIF step 5 and the
species cards from GBIF step 6: see [../gbif/README.md](../gbif/README.md).

```mermaid
flowchart TD
  s8["Step 8 pull_bcsee.py"] --> xlsx["bcsee_raw/SummaryExportAll.xlsx"]
  xlsx -.->|"reused without refresh"| s8
  s8 --> status["bcsee_status.parquet"]
  status --> s9["Step 9 match_bcsee_gbif.py"]
  s9 --> answers["bcsee_raw/gbif_match_answers_v2.jsonl"]
  answers -.->|"reused without refresh"| s9
  s9 --> match["bcsee_gbif_match.parquet"]
  match --> s10["Step 10 build_bcsee_status_display.py"]
  status --> s10
  answers --> s10
  merge["species_key_merge.csv from gbif step 5"] --> s10
  overrides["bcsee_gbif_overrides.csv"] --> s10
  card["species_card_gbif.parquet from gbif step 6"] -->|"override keys checked against it"| s10
  extra["bcsee_extra_keys.csv"] --> s10
  cand["bcsee_extra_key_candidates.csv"] -.->|"rows copied by hand after review"| extra
  s10 --> keyans["bcsee_raw/gbif_key_answers.jsonl"]
  keyans -.->|"next run"| s10
  s10 --> out["bcsee_status_by_gbif_species.parquet"]
  s10 --> outcsv["bcsee_status_by_gbif_species.csv"]

  classDef script fill:#d0ebff,stroke:#1c7ed6,color:#000
  classDef file fill:#ffffff,stroke:#868e96,color:#000
  classDef hand fill:#fff3bf,stroke:#f08c00,color:#000
  classDef web fill:#d3f9d8,stroke:#2f9e44,color:#000
  classDef other fill:#e9ecef,stroke:#868e96,stroke-dasharray:3 3,color:#000
  class s8,s9,s10 script
  class xlsx,status,answers,match,keyans,outcsv file
  class overrides,extra,cand hand
  class out web
  class merge,card other
```

| Colour | Means |
|---|---|
| Blue box | A script, run every month. (All three steps here run every month.) |
| Green box | The file the website uses. |
| Yellow box | A file kept by hand, in git, next to the scripts (section 4). |
| White box | A file the scripts make, kept on the server, not in git. |
| Grey dashed box | Made in another folder: GBIF steps 5 and 6, see [../gbif/README.md](../gbif/README.md). |
| Dotted arrow | Read only in the case written on it. |

## 3. The scripts

| Step | Script | What it does | Reads | Writes | Read next by |
|---|---|---|---|---|---|
| 8 | `pull_bcsee.py` | Downloads the province's full BCSEE list ("Summary Export All") and saves it as one clean table of every species and community with its status. | `SummaryExportAll.xlsx` from the province's website, or, without `--refresh`, the copy already in `bcsee_raw/` | `bcsee_raw/SummaryExportAll.xlsx`, `bcsee_raw/SummaryExportAll.download.json`, `bcsee_status.parquet` | Steps 9 and 10; `../gbif/check_sensitive_records.py` |
| 9 | `match_bcsee_gbif.py` | Asks GBIF's name matching service which GBIF species each BCSEE name is, and saves a lookup from BCSEE code (`element_code`) to GBIF species key. | `bcsee_status.parquet`; GBIF's saved answers (not with `--refresh`); GBIF's website | `bcsee_gbif_match.parquet`, `bcsee_raw/gbif_match_answers_v2.jsonl` | Step 10 (both) |
| 10 | `build_bcsee_status_display.py` | Gathers the BC statuses of each GBIF species into one row, for the species pages. | `bcsee_gbif_match.parquet`, `bcsee_status.parquet`, the saved GBIF answers of steps 9 and 10; `species_key_merge.csv` (`--key-merge`, from GBIF step 5); `species_card_gbif.parquet` (`--species-card`, from GBIF step 6, only to check the override keys); `bcsee_gbif_overrides.csv` and `bcsee_extra_keys.csv` (next to the script); GBIF's website, only for names not saved yet | `bcsee_status_by_gbif_species.parquet`, `bcsee_status_by_gbif_species.csv`, `bcsee_raw/gbif_key_answers.jsonl` | The website (the parquet); `../gbif/check_sensitive_records.py` and `../lunaris/match_dataset_species.py`; people (the CSV) |

### The script that is not a monthly step

| Script | When it is used, or why it is kept |
|---|---|
| `build_bcsee_history.py` | Turns the province's two yearly BCSEE archives on the BC Data Catalogue (plants and animals; ecological communities) into `bcsee_history.parquet`, one row per species or community per year from 2011. Nothing reads its output yet. Run it when a newer status history is wanted: the province adds a year to the archives once a year. It is only the history; the newest year is always behind `pull_bcsee.py`'s copy, so it is not for "what is the status now". |

### Each step in more detail

**Step 8, `pull_bcsee.py`.** The province publishes a ready-made copy of
the whole BCSEE list at a fixed web address. It has the same 93 columns as
an export made by hand from the BCSEE website, and on 2026-09-26 the names
and statuses matched a hand export for every species. The copy is not
live: the province remakes it from time to time. Up to September 2026 the
file had a data sheet, "summaryExport", and a "Metadata" sheet with a
"Generated <date>" line; the copy of 29 October 2026 has one sheet,
"summaryExport (22)", with the same 93 columns and no Metadata sheet. So the
script finds the data sheet by its headings (it stops, listing every sheet,
if no sheet or more than one sheet has every needed heading), and takes the
date, kept as `source_generated`, from the Generated line when there is one
and otherwise from the website's Last-Modified header, with a WARNING.
`source_generated_from` says which ("Metadata sheet" or "website
Last-Modified"; empty when neither is known). The header is saved with each
download in `bcsee_raw/SummaryExportAll.download.json`, so a run that reuses
the copy on disk still has it. The script stops if any column a later step
or the site reads (`REQUIRED` in the script) is missing or empty in every
row. It warns, without stopping, if the date is more than 180 days old. The Excel file stores a
month-only date ("Apr 2019" on the website) as the first of the month, so
a day of 01 may mean only the month was recorded.

**Step 9, `match_bcsee_gbif.py`.** Only species, subspecies, varieties and
populations are sent (never the 632 ecological communities and 2
ecological systems, which GBIF does not have). It matches against the
Catalogue of Life checklist, the same one the GBIF download uses, so the
answers are Catalogue of Life keys (like `63Z5D` for Abies amabilis), the
keys the records carry.

- Each name is asked first with BCSEE's kingdom, phylum, class, order and
  family as hints. If that is not an exact match, it is asked again with
  the name alone, and that answer is kept only if it is exact and its
  kingdom (and, for animals, its class) agrees with BCSEE's.
  `gbif_answer_from` says which answer was kept.
- `join_ok` is true only for an exact match, or a population, subspecies or
  variety matched to its species; never for a placeholder name such as
  "Cottus sp. 9", nor for a name GBIF calls an ambiguous synonym or
  misapplied. Only rows with `join_ok` are used (step 10).
- `needs_review` marks close spellings, which are left out for now, and the
  few other answers that look odd, for a person to check.
- A name with no answer gets blank GBIF columns and the run ends with
  status 1, so the next run asks again.

**Step 10, `build_bcsee_status_display.py`.**

```
python pipeline/bcsee/build_bcsee_status_display.py --data-dir ~/bcbn/data \
    --key-merge ~/bcbn/data/gbif_tables/species_key_merge.csv \
    --species-card ~/bcbn/data/gbif_tables/species_merged/species_card_gbif.parquet \
    --col-release 315557
```

- **Hand-checked overrides first.** The keys in `bcsee_gbif_overrides.csv`
  (section 4, next to the script) are applied before anything else. The
  run stops if the file is missing; `--overrides` reads another file, and
  `--no-overrides` runs without it on purpose, with a warning.
- **The species key merge (`--key-merge`, off by default).** Right after
  the overrides, every entry on an old key of GBIF step 5's merge moves to
  its kept key, so the statuses join to the species cards. Each row and
  each entry keep `matched_species_keys`, the key or keys before the merge.
  Entries that end up the same are combined, keeping all their
  `element_code`s; entries with different statuses on one kept key are
  kept side by side, never one picked over the other, and the run prints
  them for review. With the current merge list, two shown statuses move:
  Massalongia carnosa (Yellow, from `VL5W8` to `737CH`) and Cooper's Hawk,
  Accipiter cooperii (Yellow, from `VP2T6` to `CVW5J`).
- **Extra keys.** Then the rows of `bcsee_extra_keys.csv` (section 4) add a
  copy of an entry on another key.
- **Species names.** They come from GBIF's saved answers; a name not saved
  yet is looked up with GBIF's website. `--col-release` is needed only then:
  before any lookup, the run checks that GBIF's Catalogue of Life checklist
  still points at that release (the one the rest of the data uses), and
  stops without asking or writing anything if not.
- It only reads its inputs and writes its outputs and its own answers file,
  so it is safe to run again at any time.

## 4. Hand-kept files

### `bcsee_extra_keys.csv`

| | |
|---|---|
| What a row means | "This BCSEE entry also applies to this other GBIF species key." For a species that also has a second key under another name, with records on it. The keys are never merged: the entry stays on its own key, and a copy is added on the extra key (after the overrides and the key merge), with `also_applied_from_key` set to the key it came from (empty on every other entry). |
| Columns | `element_code`, `extra_gbif_species_key`, `bcsee_scientific_name`, `extra_gbif_scientific_name`, `reason`, `checked_by`, `checked_date` |
| What it holds now | Only its header. It must be there even so: step 10 needs it. Its first row, Cooper's Hawk (`ABNKC12040` also on `CVW5J`), was removed when the species key merge put `VP2T6` into `CVW5J`: the status now follows the merge, and the checks would refuse the old row, since the entry is already on `CVW5J`. |
| Who may add a row | A person who has checked the pair, filling in `reason`, `checked_by` and `checked_date`. |
| How a row is checked | Step 10 stops, listing every problem, if a row has a blank value or is repeated; the code is not a shown BCSEE entry or its name does not match; the entry is not at species level; the extra key is the entry's own key or an old key of the merge, already has a BCSEE entry, or is named by two rows; or GBIF's name for the extra key is not the one in the row, or not a species. It prints every row applied with both names. |

### `bcsee_extra_key_candidates.csv`

| | |
|---|---|
| What a row means | A pair found the same way, waiting for review: a BCSEE entry and an extra key it might also apply to, with details of both keys, how the pair was found (`found_by`) and warnings (`flags`). |
| What it holds now | 104 pairs: 93 `strong` and 11 `medium` (column `tier`). `refused_by_current_checks` is filled in for the 13 the checks above would refuse (7 whose extra key already has a BCSEE entry, 6 whose shown status is on a variety). The `decision`, `checked_by` and `checked_date` columns are empty. |
| Who may add a row | No script writes or reads this file. |
| How it is used | A pair takes effect only once its first four columns are copied into `bcsee_extra_keys.csv`, with a reason and who checked it. Step 10's checks then apply. |

### `bcsee_gbif_overrides.csv`

| | |
|---|---|
| What a row means | "For this BCSEE entry, use this GBIF species key", instead of GBIF's match. It is used even when the match's `join_ok` is false. An overridden entry whose key changed gets GBIF's name for the new key. |
| Columns | `element_code`, `gbif_species_key`, `source`, `note`. Step 10 reads only the first two; `source` and `note` say why. |
| What it holds now | 35 rows: 28 from `provisional_duplicates_review` and 7 from `close_spelling_review`. |
| Who may add a row | A person who has checked the match by hand. There is no `checked_by` column, so say in `note` what was checked. |
| How a row is checked | Step 10 stops if the file is missing (unless `--no-overrides`), lacks `element_code` or `gbif_species_key`, names an `element_code` twice or one not in the match, or leaves a key blank. It also stops, listing every row, if a key, after the species key merge, is not a `specieskey` of `species_card_gbif.parquet` (`--species-card`, GBIF step 6): the website joins statuses to the cards on that key, and a key that is not there most likely changed with a new Catalogue of Life release, so the row must be checked again. It does **not** check that the key is the right species: that is the person's check. |
| Where step 10 reads it | Next to the script (`--overrides` to read another file). Earlier runs read it from `--data-dir`; a copy still there is not read, and the run prints a note, saying clearly if its content differs from the file used. |

## 5. Things to know

- **Run it after the GBIF steps.** Step 10's `--key-merge` reads
  `species_key_merge.csv` from GBIF step 5, so the statuses move to the
  same kept keys as the species cards (GBIF step 6). Without `--key-merge`,
  statuses on old keys land on keys that have no species card.
- **Steps 8 and 9 reuse what is on disk unless given `--refresh`, but
  still write today's date.** Without `--refresh`, `pull_bcsee.py` uses the
  Excel file already in `bcsee_raw/` and `match_bcsee_gbif.py` reuses its
  saved answers, even ones from an older Catalogue of Life release. Both
  still stamp the day of the run (`pulled_on`, `matched_on`), and the
  species card's citation shows `pulled_on` as the date BCSEE was
  "accessed". Run both with `--refresh` every month.
- **Step 10 needs `bcsee_gbif_overrides.csv` next to the script.** It
  stops if the file is missing, rather than drop the hand-checked keys.
  Run with `--no-overrides` only on purpose: the run then prints a
  warning, and the 35 hand-checked keys are not applied. A copy left in
  `--data-dir` from earlier runs is not read (the run prints a note).
- **`--data-dir` is required in step 10.** Steps 8 and 9 still default to
  a folder in one account on the server (`/home/songyanf/bcbn/data`); give
  it on any other account or computer.
- **The match and the species merge must use the same Catalogue of Life
  release.** Both use 315557 now, but nothing records which release the
  match used, so this is not checked yet. Rerun `match_bcsee_gbif.py` and
  GBIF step 5 (`make_species_key_merge.py`) together whenever the GBIF
  download moves to a new release.
- **Step 10 stops rather than guess.** It stops if `bcsee_status.parquet`
  mixes two pulls, if a used entry is missing from it, if two entries that
  would be combined differ in a federal (COSEWIC or SARA) value, or if
  `--col-release` is missing or out of date when a name must be looked up.
- **The server is mank03.** These steps need `duckdb`, `pandas`,
  `openpyxl` (to read the Excel file) and `requests`; the GBIF guide lists
  the server's DuckDB version and its limits.

## 6. Running the whole monthly update with one command

`pipeline/monthly_gbif_bcsee.py` runs the GBIF steps 1 to 7 and these three
steps on mank03, one after another, and writes a report. The step-by-step
instructions for the person who runs it are in
[monthly-update/1-lab-server-gbif-bcsee.md](../../../monthly-update/1-lab-server-gbif-bcsee.md). Its full guide is
section 7 of [../gbif/README.md](../gbif/README.md); in short:

- **Three ways to start**, from `backend/`: a new GBIF download (no option;
  needs the GBIF login from `GBIF_USER`, `GBIF_PWD` and `GBIF_EMAIL`, or
  from `~/.gbif_credentials` readable by you only, `chmod 600`), `--key
  <download key>` for a download already asked for, or `--zip <path>` for a
  zip already downloaded. If you did not run last month, add
  `--previous-run <last month's run folder>`.
- **The BCSEE steps** run with `--data-dir RUN/bcsee`, never the default
  `/home/songyanf/bcbn/data`: `pull_bcsee.py --refresh`,
  `match_bcsee_gbif.py --refresh`, and `build_bcsee_status_display.py` with
  `--key-merge` and `--species-card` from the same run and `--col-release`.
  Nothing is copied from the old data folder: with `--refresh` steps 8 and
  9 need nothing from it, and step 10 looks up the names it has not saved.
- **`--dry-run`** prints the run folder and every command, and runs nothing.
- **Resuming**: if a step fails, the run stops and the report gives a line
  to paste, with `--run-dir RUN --from-step N`.
- **A new Catalogue of Life release** stops the run before anything is
  built; go on with `--run-dir RUN --from-step 2 --accept-col-release NEW`
  once you know what to check (the match and the species key merge must use
  the same release, section 5).
- **The report**, `RUN/report.md`: the summary, each step's result and key
  numbers, the download checks, the comparison with the previous run, the
  lists to review (here: the BCSEE names not joined, with close spellings,
  placeholders and `needs_review` rows, and the hand-checked override or
  extra-key rows that no longer match), the warnings, and the site files,
  including `bcsee_status_by_gbif_species.parquet`.

---

The whole monthly routine runs with one command (section 6).
