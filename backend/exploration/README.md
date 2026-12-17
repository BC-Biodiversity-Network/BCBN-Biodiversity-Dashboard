# The exploration folder (`backend/exploration/`)

> **Nothing in this folder is part of the website or of any update.**
> No update step, no API file and no test imports a script from here or
> reads a file from here (checked on 2026-12-16 from the code itself, not
> from the comments).
>
> Two scripts outside this folder that are **not** update steps still have
> a default path in it, used only when they are run on their own:
>
> - `pipeline/lunaris/llm/score_trial.py`, run as a script to score a test
>   run: `--labels` defaults to `exploration/llm/test_set_labelled_fixed.csv`
>   and `--disagreements` writes to `exploration/llm/for_evan_disagreements.csv`.
>   The update steps only import its `decide()`, which reads nothing.
> - `pipeline/lunaris/build_lunaris_candidates.py` (the old keyword filter,
>   filter 1): `--harvest` defaults to
>   `exploration/lunaris/harvest/lunaris_full_harvest.parquet`.
>
> **Moved out on 2026-12-16**, because update steps use them:
>
> | File | Now in |
> |---|---|
> | `llm/score_trial.py` (filter 2's `decide()`) | `backend/pipeline/lunaris/llm/` |
> | `llm/score_table.py` | `backend/pipeline/lunaris/llm/` |
> | `llm/scope_criteria.md` | `backend/pipeline/lunaris/llm/` |
> | `llm/test_set_reviewed_harvest_2026_10.csv` | `backend/pipeline/lunaris/llm/` |
> | `gbif/lookup_duplicate_species_keys.py` (GBIF step 4b) | `backend/pipeline/gbif/` |
> | the Lunaris harvest `lunaris/harvest_2026_10_20/` (not in git) | `backend/data/lunaris/` |
>
> The two DataONE link commands (step D10) are kept in
> [../pipeline/dataone/README.md](../pipeline/dataone/README.md), not in
> `dataone/report_dataone_species_links.py`.

This folder holds the checks, probes and trials that led to decisions:
how BC's GBIF records are counted, which data sources were looked at, how
the Lunaris and DataONE filters were chosen and checked. It is kept as a
record. Read it when you want to know **why** something in `pipeline/` is
the way it is, or when you are about to try something similar again.

Every script starts with a status line, for example
`Status: one-off check from 2026-11-24; not part of any update; kept for
the record.` A second line, when there is one, says what the script could
still be useful for. The kinds are:

| Kind | Means |
|---|---|
| one-off check | Read-only counts or samples, run once to answer a question. |
| probe | A first look at a data source or a feed, before deciding to use it. |
| trial | Trying a model, a prompt or a rule, and scoring it. |
| old approach | A way of working that was replaced. |
| archive | An early attempt, superseded even within its own approach. |

Run the scripts from `backend/` unless their own usage says otherwise.
Several need files that are only on Lucia's computer (section 4) or in the
Results folder next to the repository.

## 1. The scripts, by group

### Early GBIF work (the cloud snapshot way)

Before the GBIF download (`pipeline/gbif/`), BC's records were counted
straight from GBIF's monthly snapshot on Amazon S3 with DuckDB.

| File | What it was for | When | Useful again? |
|---|---|---|---|
| `gbif_bc_filtered.py` | Counts the GBIF records inside BC's legal boundary that pass Evan's quality filters, from the S3 snapshot. | 2026-09 | No: the GBIF download replaced this way. |
| `gbif_bc_drops.py` | Says how many records each quality filter drops (the numbers overlap; never add them up). | 2026-09 | Only to see why a filter drops so much, the same way. |
| `archive/gbif_bc_boundingBox.py` | The first feasibility count: BC's bounding box only. | 2026-09 | No. |
| `archive/gbif_bc_polygon.py` | The first count with BC's polygon and Evan's filters. Replaced by `gbif_bc_filtered.py`. | 2026-09 | No. |

### Data source surveys (`bcdc/`, `bcsee/`)

| File | What it was for | When | Useful again? |
|---|---|---|---|
| `bcdc/survey_bcdc.py` | Downloads the whole BC Data Catalogue once and sorts every package by licence and by whether it has files to download. | 2026-09-26 | Yes: looking for new BC data sources. |
| `bcsee/find_cdc.py` | Finds every Conservation Data Centre package in that saved catalogue, by contact address, table name and schema, not by words. | 2026-09-26 | Only if CDC data is looked at again. |
| `bcsee/probe_bcsee.py` | Asked the catalogue which BC Species and Ecosystems Explorer packages and files exist. `pipeline/bcsee/` now does the real work. | 2026-09-24 | No. |

### The old Lunaris keyword filter (`lunaris/`)

Filter 1, the keyword filter in `pipeline/lunaris/lunaris_keywords.py`,
was replaced by the model filter (filter 2). These scripts tuned and
checked it, on the September 2026 harvest (`lunaris/harvest/`).

| File | What it was for | When | Useful again? |
|---|---|---|---|
| `lunaris/lunaris_analyze.py` | Word counts of the abstracts, and kept against dropped counts for the keyword list. | 2026-09 | No. |
| `lunaris/lunaris_check_false_positives.py` | The evidence check before adding a mask or a word to the keyword filter. | 2026-09 | Only if filter 1 is used again. |
| `lunaris/lunaris_check_missed.py` | Looks for biodiversity datasets the keyword filter dropped. | 2026-09 | No. |
| `lunaris/lunaris_sample_for_review.py` | Drew 48 mixed records to judge by hand (`sample_for_review.csv`). | 2026-09 | No. |
| `lunaris/lunaris_semantic_review.py` | Scored the keyword filter on those 48 hand judgements (`sample_reviewed.csv`; 43 of 48 agree). | 2026-09 | No. |
| `lunaris/lunaris_geo_check.py` | Counted how much geography the harvest misses by not reading `geoLocationPolygon`. | 2026-10-09 | Yes, if the harvester is ever changed to read polygons. |
| `lunaris/lunaris_geo_compare.py` | Compared geography in the live feed with the saved harvest. | 2026-10-09 | No. |

### The LLM trials (`llm/`)

The trial that measured the keyword filter against a model, and then chose
the model and prompt of filter 2. Its scoring and the reviewed test set
now live in `pipeline/lunaris/llm/` (see the box at the top).

| File | What it was for | When | Useful again? |
|---|---|---|---|
| `llm/build_test_set.py` | Drew the 900-record labelling sample: 500 the keyword filter kept, 400 it dropped. | 2026-09-21 | No. |
| `llm/fix_stratum.py` | Repaired the stratum column of the labelled sheet and joined the filter 2 tier columns back. | 2026-09-21 | No. |
| `llm/test_key.py` | Sends one small request to check the Gemini API key. | 2026-09-21 | Yes, before `run_trial.py` with Gemini. |
| `llm/cost_estimate.py` | Counted tokens and estimated the cost of a full Gemini pass. | 2026-09-21 | No. |
| `llm/run_trial.py` | Asks a model (Gemini or Ollama) the filter 2 question about each test record, with a cache. | 2026-09-21 (prompt v6 in October) | Yes: trying a new model on the Mac before a Fir run. |
| `llm/check_stability.py` | Asked the same records several times to see whether answers move. | 2026-09-21 | No. |
| `llm/build_review_set.py` | Picked the records to review by hand, blind. | 2026-09-23 | No. |
| `llm/refresh_test_set_text.py` | Gave the test set the text of a newer harvest, keeping the labels (it made `test_set_reviewed_harvest_2026_10.csv`). | 2026-10-14 | Yes, after a new Lunaris harvest. |
| `llm/compare_runs.py` | Compares two runs record by record (Mac against Fir) and checks the "close enough" gates. | 2026-10-19 | Yes: a new Fir run against an earlier one (`pipeline/lunaris/llm/fir/README.md` uses it). |

### DataONE probes and checks (`dataone/`)

The three probes decided whether and how to harvest DataONE; the checks were
run while building the DataONE steps (D1 to D10), each to answer one
question. Most write their results to the Results folder, not here.

| File | What it was for | When | Useful again? |
|---|---|---|---|
| `dataone/probe_dataone.py` | First look: how big DataONE is and what looks like BC. | 2026-09-24 | No. |
| `dataone/probe_dataone_2.py` | Second look, after "British Columbia" turned out to match author affiliations. | 2026-09-24 | No. |
| `dataone/probe_dataone_3.py` | Measured what a BC harvest would be (versions, BC by name, box and place). | 2026-11-17 | No. |
| `dataone/check_dataone_bboxes.py` | What DataONE's single index box is when a record has several boxes. | 2026-11-18 | No. |
| `dataone/check_dataone_harvest.py` | Read-only checks of a finished harvest. | 2026-11-18 | Yes, on a new DataONE harvest. |
| `dataone/check_dataone_latest.py` | Counts on the records left as latest versions (repeated titles and so on). | 2026-11-18 | No. |
| `dataone/check_multibox_boxes.py` | Checks on the boxes read from the original documents of multi-box records. | 2026-11 | No. |
| `dataone/check_duplicates.py` | How many latest records look like the same dataset, by several rules. | 2026-11-20 | No. |
| `dataone/check_lunaris_match.py` | Whether DOI and UUID matches to Lunaris are really the same datasets. | 2026-11-20 | Yes, after D6 on a new harvest. |
| `dataone/check_wide_boxes.py` | Boxes wider than 180 degrees that may cross the 180 meridian. | 2026-11-20 | No. |
| `dataone/score_filter2_test.py` | Scored filter 2's test runs on the 200-record label set. | 2026-11-20 | Yes, for a new model or prompt. |
| `dataone/score_filter3_test.py` | Scored filter 3 on the label sets and timed the test run. | 2026-11-23 | Yes, for a new model or prompt. |
| `dataone/try_dryad_full_abstracts.py` | Whether DataONE's original documents hold Dryad's full abstracts. | 2026-11-23 | No. |
| `dataone/check_box_flow.py` | Records left at each stage, by box group (check D). | 2026-11-24 | No. |
| `dataone/check_filter2_repeat.py` | Test records whose filter 2 answer changed in the full run (check F). | 2026-11-24 | No. |
| `dataone/check_filter3_failures.py` | The 16 records that failed in the filter 3 full run. | 2026-11-24 | No. |
| `dataone/check_filter3_final.py` | Checks A, B, C and G on the filter 3 final table. | 2026-11-24 | No. |
| `dataone/check_swapped_boxes.py` | Whether swapping latitude and longitude would put an outside box in BC (check E). | 2026-11-24 | No. |
| `dataone/check_licences.py` | The licence of each shown record. Its rules were copied into `pipeline/dataone/dataone_licences.py`. | 2026-11-25 | No. |
| `dataone/compare_lunaris_copies.py` | Compared DataONE copies of Lunaris records with the Lunaris copy the site shows. | 2026-11-25 | No. |
| `dataone/check_dryad_accents_dates.py` | Traced the broken accents in Dryad text, and which dates can be used. | 2026-11-27 | No. |
| `dataone/pick_lunaris_examples_for_hand_check.py` | Picked 6 Dryad pairs for a hand check of the repaired text. | 2026-11-27 | No. |
| `dataone/make_dryad_hand_check_report.py` | Made the HTML page for that hand check. | 2026-11-27 | No. |
| `dataone/check_export_markup.py` | Counted the markup left in the export text. | 2026-11-30 | No. |
| `dataone/check_internal_copies.py` | Copies inside DataONE that the DOI rule missed. | 2026-11-30 | No. |
| `dataone/check_source_links.py` | Which links to the original source exist for records without a DOI. | 2026-11-30 | No. |
| `dataone/report_dataone_species_links.py` | A report on the species links of the DataONE export, for a hand check. | 2026-11-30 | Yes, after step D10. |

### Small one-off checks (`images/`, `species_keys/`)

| File | What it was for | When | Useful again? |
|---|---|---|---|
| `images/count_passing_images.py` | How many species could have a card picture if only pictures that pass the credit check were picked, and what looser rules would add. | 2026-10-15 | Yes, if the image credit rule changes. |
| `species_keys/fetch_key_evidence.py` | Gathered evidence (Catalogue of Life and GBIF) for the key pairs step 5 kept apart, to check them by hand. | 2026-10-14 | Yes, for new pairs step 5 keeps apart. |

## 2. The data files in git

None of these is read by an update step, the API or a test.

| File | What it holds | Read by |
|---|---|---|
| `bcdc/bcdc_open_with_files.csv` | 1,721 open BC Data Catalogue packages with files to download. | Nothing (written by `survey_bcdc.py`). |
| `bcdc/bcdc_open_services_only.csv` | 157 open packages offered only as web services. | Nothing (same). |
| `bcdc/bcdc_restricted_worth_asking_for.csv` | 815 restricted packages that may be worth asking for. | Nothing (same). |
| `bcdc/bcdc_licence_unread.csv` | 7 packages whose licence could not be read. | Nothing (same). |
| `bcsee/bcsee_catalogue_packages.json` | The 22 BCSEE packages found in the catalogue and their files. | Nothing (written by `probe_bcsee.py`). |
| `dataone/dataone_bc_repositories.csv` | 25 DataONE repositories with BC-looking records, and their counts. | Nothing (written by `probe_dataone.py`). |
| `dataone/dataone_bc_sample.csv` | 100 BC-looking DataONE records from the first probe. | Nothing (same). |
| `dataone/dataone_bc_sample_random.csv` | 100 random BC-looking records from the second probe. | Nothing (written by `probe_dataone_2.py`). |
| `llm/test_set_to_label.csv` | The blank 900-record labelling sheet. | Nothing (written by `build_test_set.py`). |
| `llm/test_set_to_label_guide.md` | How the sheet was filled in (first labelling round). | Nothing; named in the README that `pipeline/dataone/build_label_set.py` writes. |
| `llm/test_set_labelled_fixed.csv` | The 900 records with the first hand labels, stratum repaired. | `run_trial.py`, `check_stability.py`, `build_review_set.py`; `pipeline/lunaris/llm/score_trial.py` when run on its own (default `--labels`). |
| `llm/test_set_reviewed.csv` | The same 900 records after the hand review (September 2026 text). | `refresh_test_set_text.py` (its default input). |
| `llm/example_candidates.csv` | The 27 candidate records the prompt v6 worked examples were picked from (2026-10-07); the chosen ones are in `pipeline/lunaris/llm/prompt_examples_v6.json`. | Nothing. |
| `llm/trial_gemini-3.1-flash-lite.csv`, `llm/trial_gemini-3.5-flash-lite.csv` | The two Gemini models' answers on the 900 records (prompt before v4). | Nothing (examples in `score_trial.py`'s usage). |
| `llm/trial_gemini-3.5-flash-lite_v4.csv` | Gemini 3.5 Flash-Lite's answers with prompt v4. | Nothing. |
| `llm/trial_qwen3.5-4b_v6_harvest_2026_10.csv` | qwen3.5:4b's answers on the Mac, prompt v6, October text: the reference the Fir runs were compared with. | `compare_runs.py` (given on its command line in `pipeline/lunaris/llm/fir/README.md`). |
| `lunaris/sample_for_review.csv` | The 48 mixed records drawn for the keyword filter's hand check. | `lunaris_semantic_review.py`. |
| `lunaris/sample_reviewed.csv` | Those 48 with the hand judgement and the filter's decision. | Nothing (written by `lunaris_semantic_review.py`). |

## 3. What could be cleaned up

Nothing here has to be removed for anything to work. Candidates, if the
folder should be smaller: `archive/`, the two early GBIF scripts, the old
keyword filter scripts, and the trial CSVs of prompts before v6. The empty
`gbif/` folder (only `__pycache__` left after step 4b moved) can be
deleted on any computer that has it.

## 4. Folders git ignores (only on Lucia's computer)

These are listed in `.gitignore` (and `bcdc/.gitignore`) and are not in
the repository. **No update step needs any of them.** They can be deleted
to save space, at the cost of the record they keep.

| Folder or file | What it holds |
|---|---|
| `lunaris/harvest/` | The September 2026 Lunaris harvest (123,479 records, and a backup copy of 2026-09-11), read by the old keyword filter scripts and by `build_lunaris_candidates.py`'s default. |
| `lunaris/harvest_2026_10/` | The October 2026 harvest the test set's text was refreshed from (`refresh_test_set_text.py`). |
| `lunaris/harvest_test/` | A small test harvest. |
| `lunaris/bc_filter_2026_10/` | The October 2026 work on filter 3: the first rule checks (`bc_filter_explore.py`, `step1_review.py`), the NRCan place list trial (`nrcan_step2/`), and the geography prompts that were replaced (`old_pass1_prompts/`, `old_pass2_prompts/` with their old tests). |
| `lunaris/fullrun_2026_10_20/` | An analysis of the first full filter 2 run on the 2026-10-20 harvest (`analyse_fullrun.py` and its results). |
| `llm/cache/`, `llm/cache_harvest_2026_10/` | `run_trial.py`'s saved model answers, one file per record and prompt version. |
| `llm/*.log`, `llm/trial_gemini-3.1-flash-lite_v4.csv` | A trial log, and one trial CSV that was not kept in git. |
| `llm/for_evan_disagreements.csv` | The records two models disagreed on, written by `score_trial.py` when run on its own (its default `--disagreements`). |
| `bcdc/cache/` | The whole BC Data Catalogue as downloaded by `survey_bcdc.py` (about 45 MB), read by `bcsee/find_cdc.py`. |
| `species_keys/cache/` | `fetch_key_evidence.py`'s saved web answers. |
| `coopers_hawk/` | The Cooper's Hawk check for the meeting with Evan of 2026-10-21: its script, report, printout and screenshots. |
| `lunaris_test.parquet` | A small early Lunaris test file (2026-09-10), ignored with every `.parquet`. |
