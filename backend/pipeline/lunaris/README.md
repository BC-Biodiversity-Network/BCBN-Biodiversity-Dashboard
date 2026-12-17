# The Lunaris steps (`backend/pipeline/lunaris/`)

This is the guide to the scripts that turn the Lunaris catalogue of
Canadian research data into the Lunaris datasets on the website's Datasets
page, and link them to the species on the site. The steps are numbered L1
to L11. The DataONE datasets go through the same funnel with their own
steps, D1 to D10, and reuse several Lunaris scripts and files; they have
their own guide, [../dataone/README.md](../dataone/README.md). Both end in
`pipeline/build_api_datasets.py`.
**Start here:** to see what each script reads and writes, look at the
picture in section 2 and the table in section 3. Before running anything,
read section 5.

Every script starts with the same short header: **What it does**, **When
to run**, **Where it runs**, **Input**, **Output** and **Rules**. This
guide is built from those headers and the code; when they disagree, the
code is right.

## 0. Two kinds of update

The Datasets page holds two things: the datasets themselves, and the
links between datasets and species.

- **Every month, after the GBIF update, only the species side changes:**
  species keys can merge or change (for example Cooper's Hawk, key
  `VP2T6` merged into `CVW5J`). The datasets stay the same, but a link
  can point to a key that no longer exists, and then the API refuses to
  start. So the links are matched again against the new
  `species_card_gbif.parquet` (Lunaris L11, DataONE D10, then
  `build_api_datasets.py`). Minutes, on a laptop, no LLM, no Fir.
- **With a new harvest (how often is not decided yet), the datasets
  themselves change** (new or edited records). That needs the whole
  funnel again: harvest, filter 2, filter 3, export, then the links.
  Hours to days, Fir GPUs, and the hand decisions checked again.

| | Every month (the links) | With a new harvest (the datasets) |
|---|---|---|
| Why | The GBIF update can merge or change species keys. | The catalogue has new or edited records. |
| Do the datasets change? | No. | Yes. |
| LLM and Fir needed? | No. | Yes: filter 2 and filter 3 run on Fir's GPUs. |
| How often | Every month, after the GBIF and BCSEE steps. | Not decided yet. |
| How long | Minutes, on a laptop. | Hours to days, and the hand decisions checked again. |

The analogy is a library: every month the books stay but the shelves are
renumbered, so the labels are redone; a new harvest is buying new books,
which have to be catalogued from scratch.

## 1. What this folder makes

It harvests every record of the Lunaris catalogue, keeps the ones about
biodiversity (filter 2, a language model on Fir) whose data were
collected in BC (filter 3: rules first, then a second model on Fir for
the records the rules cannot settle), exports them as one table of
datasets, and links their organism names to the species on the site. The
website uses three of its outputs:

| Output | Made by | Where the website uses it |
|---|---|---|
| `data/api/dataset_source_checks.parquet` | L10 | The API reads it directly: what the November 2026 check of the original catalogues found (access, licences, still there), for the dataset page and the Access filter. |
| `data/lunaris_export/lunaris_datasets.parquet` | L9 | Merged with the DataONE table by `build_api_datasets.py` into `datasets.parquet`, the Datasets page. |
| `data/lunaris_export/dataset_species_links.parquet` | L11c | Merged with the DataONE links by `build_api_datasets.py` into `dataset_species_links.parquet`: "N datasets mention this species" on a species card, and the links from a dataset to its species. |

The current data come from the **harvest of 2026-10-20**
(`data/lunaris/harvest_2026_10_20/`; in `exploration/lunaris/` until
2026-12-16). The numbers the headers and
the code give for it: the 4b filter 2 run kept 18,440 records, which
filter 3's rules split into bc 1,496, not_bc 4,513 and needs_llm 12,431
(`rules_2026_10_v2.csv`); the 35b filter 2 run kept 1,928 more, of which
1,247 went to the geography model. The counts of shown datasets and links
are not written in the code; L9, L11a and L11c print them when they run.

## 2. How the steps connect

Each arrow goes from a file to the script that reads it, or from a script
to the file it writes. "4b" and "35b" are the two filter 2 models,
qwen3.5:4b and qwen3.6:35b-a3b. The DataONE steps that use Lunaris files
and scripts are drawn as grey boxes; their own picture is in
[../dataone/README.md](../dataone/README.md).

```mermaid
flowchart TD
  feed["Lunaris OAI feed"] --> L1["L1 lunaris_harvest_only.py"]
  L1 --> harv["lunaris_full_harvest.parquet"]
  L1 --> raw["lunaris_raw_xml.parquet"]
  harv --> L2["L2 check_harvest.py"]
  harv --> L3a["L3a make_batches.py"]
  examples["prompt_examples_v6.json"] --> L3a
  L3a --> run2["filter 2 run folder"]
  run2 --> L3b["L3b run_batch.py on Fir, 4b and 35b"]
  L3b --> L3c["L3c merge_results.py"]
  L3c --> csv2["two merged CSVs, 4b and 35b"]
  csv2 --> L4["L4 build_bc_filter_rules.py"]
  harv --> L4
  sources["bc_filter_sources.csv and bc_places.csv"] --> L4
  L4 --> rules["rules_2026_10_v2.csv"]
  gfiles["GeoNames export files"] --> L5["L5 build_geonames_lookup.py, once"]
  L5 --> gtable["geonames_lookup.parquet"]
  rules --> L6a["L6a geo_filter_prepare.py"]
  harv --> L6a
  L6a --> in6["Fir input folder"]
  in6 --> L6b["L6b geo_filter_run.py on Fir"]
  gtable --> L6b
  ghand["geonames hand lists"] --> L6b
  L6b --> run6["geography run folder"]
  rules --> L7["L7 build_filter3_final.py"]
  run6 --> L7
  L7 --> f3["filter3_final merged CSV"]
  csv2 --> L8a["L8a compare_filter2_35b.py"]
  f2hand["filter2_hand_decisions.csv"] --> L8a
  testset["llm/test_set_reviewed_harvest_2026_10.csv"] --> L8a
  f3 --> L8a
  L8a --> rnew["rules_newly_kept_35b.csv"]
  L8a --> in8["fir_input_needs_llm"]
  in8 --> L8b["L8b geo_filter_run.py on Fir"]
  L8b --> run8["second geography run folder"]
  f3 --> L8c["L8c build_filter3_union.py"]
  rnew --> L8c
  run8 --> L8c
  f2hand --> L8c
  f3hand["filter3_hand_decisions.csv"] --> L8c
  L8c --> union["filter3_final_union merged CSV"]
  union --> L9["L9 export_lunaris_datasets.py"]
  raw --> L9
  run6 --> L9
  run8 --> L9
  names["lunaris_catalogue_names.csv"] --> L9
  L9 --> lds["lunaris_datasets.parquet"]
  lds --> L10["L10 export_dataset_source_checks.py"]
  check["November 2026 source check table, in Results; hand checks in source_check/"] --> L10
  L10 --> dsc["dataset_source_checks.parquet"]
  lds --> L11a["L11a match_dataset_species.py"]
  card --> L11c
  card["species_card_gbif.parquet, GBIF step 6"] --> L11a
  manual["dataset_species_names_manual.csv"] --> L11a
  L11a --> matches["dataset_species_matches.parquet"]
  matches -.->|"only when the hand list has new rows"| L11b["L11b check_dataset_species_names.py"]
  L11b -.-> manual
  matches --> L11c["L11c export_dataset_species_links.py"]
  manual --> L11c
  L11c --> links["dataset_species_links.parquet"]
  lds --> api["build_api_datasets.py"]
  links --> api
  api --> apifiles["data/api_build, then data/api"]
  harv --> D6["DataONE D6 and D7c"]
  union --> D8["DataONE D6, D8a and D8d"]
  lds --> D9["DataONE D9"]
  L3b -.->|"same scripts"| D7b["DataONE D7b"]
  L6b -.->|"same scripts"| D8c["DataONE D8c"]
  L11a -.->|"same scripts"| D10["DataONE D10"]
  D10 --> api

  classDef script fill:#d0ebff,stroke:#1c7ed6,color:#000
  classDef fir fill:#e5dbff,stroke:#7048e8,color:#000
  classDef monthly fill:#d0ebff,stroke:#e8590c,stroke-width:3px,color:#000
  classDef rare fill:#d0ebff,stroke:#1c7ed6,stroke-width:2px,stroke-dasharray:6 4,color:#000
  classDef file fill:#ffffff,stroke:#868e96,color:#000
  classDef hand fill:#fff3bf,stroke:#f08c00,color:#000
  classDef web fill:#d3f9d8,stroke:#2f9e44,color:#000
  classDef other fill:#e9ecef,stroke:#868e96,stroke-dasharray:3 3,color:#000
  class L1,L2,L3a,L3c,L4,L6a,L7,L8a,L8c,L9,L10 script
  class L3b,L6b,L8b fir
  class L11a,L11c,api monthly
  class L5,L11b rare
  class feed,harv,raw,run2,csv2,rules,gfiles,gtable,in6,run6,f3,rnew,in8,run8,union,lds,check,matches,links file
  class examples,sources,ghand,f2hand,f3hand,names,manual,testset hand
  class dsc,apifiles web
  class card,D6,D8,D9,D7b,D8c,D10 other
```

| Colour | Means |
|---|---|
| Blue box | A step run with a new harvest, on a laptop. |
| Purple box | A step run on Fir's GPUs (L3b, L6b, L8b). |
| Blue box with a thick orange border | A monthly step: run after every GBIF update (L11a, L11c and `build_api_datasets.py`). |
| Blue box with a dashed border | A step run only sometimes: L5 once, L11b only when the hand list has new rows. |
| Green box | A file the website uses. |
| Yellow box | A file kept by hand, in git (section 4). |
| White box | A file the scripts make, not in git. |
| Grey dashed box | Another folder: a GBIF step, or a DataONE step that reads this file or runs this script. |
| Dotted arrow | Only in the case written on it, or the same script run again elsewhere. |

## 3. The scripts

All paths are in this folder unless written otherwise. "Mac" in "Where it
runs" means a laptop with the repository (section 5).

| Step | Script | Where it runs | What it does | Reads | Writes | Read next by |
|---|---|---|---|---|---|---|
| L1 | `lunaris_harvest_only.py` | Mac (asks the Lunaris feed) | Downloads every Lunaris record and keeps each record's original XML too. Resumes an interrupted run; never fetches a finished harvest again. | The Lunaris OAI feed, `https://www.lunaris.ca/oai/` | `lunaris_full_harvest.parquet`, `lunaris_raw_xml.parquet` (and their batch files) in `--outdir` (default `data/lunaris/harvest_YYYY_MM_DD`, the day it starts) | L2, L3a, L4, L6a, L7, L8a, L8c, L9; DataONE D6 and D7c |
| L2 | `check_harvest.py` | Mac | Prints the numbers that show whether the harvest is complete, and compares them with an earlier harvest. Warnings never stop anything. | L1's two files; `--compare` an earlier harvest; `--live` two count requests to the feed | Nothing (it prints) | A person |
| L3a | `llm/make_batches.py` | Mac | Makes the filter 2 run folder: the records in batch files, each with the fingerprint of its prompt (prompt v6). | `lunaris_full_harvest.parquet`; `llm/prompt_examples_v6.json` | `run.json`, `inputs/batch_NNNN.jsonl.gz` and empty `results/`, `errors/`, `logs/` in `--run-dir` | L3b |
| L3b | `llm/fir/submit.sh`, which runs `llm/fir/llm_array.sbatch`, which runs `llm/run_batch.py`; `llm/new_model_run.py` copies the folder for a second model; `llm/fir/status.sh` (`llm/status.py`) shows progress | Fir | Asks the model the filter 2 question about every record, one batch per GPU job, saving each answer as it comes. | The run folder; the model store on Fir | `results/` and `errors/` in the run folder | L3c |
| L3c | `llm/merge_results.py` | Either | Gathers a run's answers into one CSV, one row per record. Writes nothing while records are missing, unless `--allow-incomplete`. | The run folder | `trial_<label>_v6_<run folder>.csv` and its `.about.json` | L4, L8a, L8c, L9 |
| L4 | `build_bc_filter_rules.py` | Mac | Filter 3, step 1: runs the BC rules (`bc_filter_rules.py`) over every record the 4b run kept, giving bc, not_bc or needs_llm. | The 4b merged CSV; `lunaris_full_harvest.parquet`; `bc_boundary_gbif.wkt`; `bc_places.csv`, `bc_filter_sources.csv` | `rules_2026_10.csv` by default; the file later steps read is `rules_2026_10_v2.csv` (section 5) | L6a, L7, L8a |
| L5 | `build_geonames_lookup.py` | Mac, once | Builds the GeoNames place-name table the geography run looks names up in. Only again when the GeoNames files are replaced. | The GeoNames export files in `data/geonames/`, downloaded by hand | `geonames_lookup.parquet`, `geonames_codes.json`, `geonames_lookup_build.txt` | L6b (copied to Fir) |
| L6a | `llm/geo_filter_prepare.py` | Mac | Makes the input folder for filter 3's geography run: every needs_llm record, with the fingerprint of its pass 1 prompt. | `rules_2026_10_v2.csv`; `lunaris_full_harvest.parquet`; `bc_boundary_gbif.wkt` | `sample.csv`, `records.jsonl.gz`, `input.json` in `--out` | L6b |
| L6b | `llm/fir/geo_filter_submit.sh`, which runs `llm/fir/geo_filter.sbatch`, which runs `llm/geo_env_check.py` and `llm/geo_filter_run.py`; `llm/geo_filter_status.py` shows progress | Fir | Pass 1 finds the place names, the GeoNames lookup finds each one's places, pass 2 gives five facts, and code works out the class. | The input folder; `geonames_lookup.parquet`, `geonames_codes.json` and the GeoNames hand lists; `bc_boundary_gbif.wkt` | The run folder: `pass1/`, `pass2/`, `run.json` and logs | L7, L9 |
| L7 | `build_filter3_final.py` | Mac | Puts the rules and the geography run together: one row per record with its final class, front end group and copy group, and checks for a person to read. | `rules_2026_10_v2.csv`; the L6b run folder; the harvest; the checked label set (`label_sets/label_set_2026_10/`) and an earlier label run; `bc_boundary_gbif.wkt`; `bc_filter_sources.csv` | `filter3_final/filter3_merged.csv` and the checks | L8a, L8c |
| L8a | `compare_filter2_35b.py` | Mac | Compares the two filter 2 runs' keep sets, and makes what filter 3 needs for the records only the 35b run keeps. | Both merged CSVs; `filter2_hand_decisions.csv`; `filter3_merged.csv`; `rules_2026_10_v2.csv`; the harvest; `bc_boundary_gbif.wkt`; the test set labels | `rules_newly_kept_35b.csv`, `fir_input_needs_llm/` and reports | L8b, L8c |
| L8b | The L6b scripts, on `fir_input_needs_llm` | Fir | The geography run for the records only the 35b run keeps. | That input folder | A second run folder | L8c, L9 |
| L8c | `build_filter3_union.py` | Mac | Builds filter 3's final table for the union of the two filter 2 runs, with the hand decisions of both filters, after a self-check that rebuilds L7's table value for value. | `filter3_final/filter3_merged.csv`; `rules_newly_kept_35b.csv`; the L8b run folder; both merged CSVs; `filter2_hand_decisions.csv`, `filter3_hand_decisions.csv`; the harvest | `filter3_final_union/filter3_merged.csv` and reports | L9; DataONE D6, D8a and D8d |
| L9 | `export_lunaris_datasets.py` | Mac | Writes the table of Lunaris datasets the Datasets page shows: one row per copy group in bc_data or pending, with text, links, licences, location and organisms. | The union table; the harvest and its raw XML; both geography runs' `pass1/`; both merged CSVs; `bc_boundary_gbif.wkt`; `lunaris_catalogue_names.csv` | `data/lunaris_export/lunaris_datasets.parquet` | L10, L11a, L11c, `build_api_datasets.py`; DataONE D9 |
| L10 | `export_dataset_source_checks.py` | Mac | Turns the November 2026 check of the original catalogues into the site's file. | `source_check_table.csv`, `not_checked.csv` in `Results/lunaris_source_check_2026-11/` (written by `source_check/source_check_compare.py`); `source_check/hand_check_2026-11-02.csv`; `lunaris_datasets.parquet` | `data/api/dataset_source_checks.parquet` | The website's API |
| L11a | `match_dataset_species.py` | Mac | **Monthly.** Matches the organism names of the shown datasets to the species on the site. | `lunaris_datasets.parquet`; `species_card_gbif.parquet` (GBIF step 6); `bcsee_status_by_gbif_species.parquet` (BCSEE step 10); `dataset_species_names_manual.csv` | `data/lunaris_species_match/dataset_species_matches.parquet`; `sample30.csv` in `--report-dir` | L11b, L11c |
| L11b | `check_dataset_species_names.py` | Mac (asks GBIF's species API unless `--offline`) | Checks the rows of the hand-checked name list by fixed rules and writes each row's status back; rows decided by hand (`decided_by` `hand`) are left as they are. Needs `--checked-by "<your name>"`. Only when rows were added; then L11a again. | The hand list; the match table; the species card and BCSEE files; its cache of GBIF answers | `dataset_species_names_manual.csv` (written over); the cache | L11a, L11c |
| L11c | `export_dataset_species_links.py` | Mac | **Monthly.** Writes the links between datasets and species, after checking the match table is up to date. | The match table; the hand list; `lunaris_datasets.parquet`; `species_card_gbif.parquet` | `data/lunaris_export/dataset_species_links.parquet` | `build_api_datasets.py` |
| Last | `../build_api_datasets.py` | Mac | **Monthly, the last step before deploying.** Merges the Lunaris and DataONE tables and links into the files the API reads, after checking them. | L9 and L11c's files; DataONE D9 and D10's files | `datasets.parquet`, `dataset_species_links.parquet`, `datasets_info.json` in `data/api_build/` | Put in `data/api/`, where the API reads them, by `monthly_dataset_links.py --install` (monthly Part 2), every month and after a new harvest |

### The scripts that are not update steps

| Script | What it is, and why it is kept |
|---|---|
| `lunaris_settings.py` | Every folder and file name of one harvest and its runs, the files outside the repository (`RESULTS_DIR`) and the User-Agent of web requests. Read by every Mac script, by DataONE's settings and by `build_api_datasets.py`; never run on its own. |
| `bc_filter_rules.py` | The BC rules of filter 3 (boxes, points, BC-only catalogues). Used by L4, L6a, L6b, L7, L8a, L9 and DataONE's filter 3 and export. |
| `geonames_lookup.py` | The GeoNames lookup: up to 10 places a name can mean. Used by L6b and L5; run on its own only for the geography trials. |
| `filter3_checks.py` | The counts and samples L7 writes for a person to read; its helpers are used by L8a and DataONE. |
| `llm/prompt_v6.py`, `llm/prompt_variants.py` | The filter 2 question (prompt v6) and its DataONE variant. Used by L3a, L3b, L3c and DataONE D7. |
| `llm/score_trial.py`, `llm/scope_criteria.md` | `decide()`, the one place filter 2's yes or no is made from the model's facts, and the scope rules it follows (agreed with Evan). Used by L4, L8a (and L8c through it), DataONE D7c and the follow-up checks. Run on its own only to score a test run (`llm/fir/README.md`). Moved here from `backend/exploration/llm/` on 2026-12-16. |
| `llm/score_table.py` | Scores several test runs side by side on the reviewed labels. Its table is used by L8a's report; run on its own to score test runs. Moved here from `backend/exploration/llm/` on 2026-12-16. |
| `llm/ollama_client.py`, `llm/vllm_client.py`, `llm/run_files.py` | Talking to the model server (vLLM only for the plan B test), and the names and reading of a run folder's files. Used by L3, L6b and DataONE. |
| `llm/geo_prompt_v3.py`, `llm/geo_record_text.py`, `llm/geo_answer_checks.py`, `llm/geo_pass2_prompt_c4.py`, `llm/geo_pass2_places.py`, `llm/geo_pass2_classes.py`, `llm/geo_prompt_variants.py` | The two geography prompts (pass 1 v3 and pass 2 C4), the checks on their answers, the class rules and the DataONE variant. Used by L6a, L6b, L7 and DataONE D8. |
| `llm/fir/job_setup.sh`, `llm/fir/flash_attention.sh` | Shared setup for every Fir job (copy to the node, Python, Ollama), and the flash attention record that keeps one run on one setting. |
| `build_label_sample.py` | Drew the 200-record label set for filter 3 (October 2026). Kept: its copy rule (`dataset_keys`) is used by L7, L8a and DataONE. |
| `filter2_35b_followups.py`, `filter2_35b_check_new.py`, `filter3_union_sample.py` | One-off blind checks of the 35b run (October 2026) and of the union build (after it; no date given). Kept for the record. |
| `llm/geo_pass1_trial.py`, `llm/geo_pass2_trial.py`, `llm/geo_pass2_score.py` | The trials and scoring that chose the geography prompts and model. Kept: L6a, L6b, L7 and DataONE use some of their functions. |
| `llm/bench_decode.py`, `llm/fir/bench_decode.sbatch` | A speed test of Ollama on one GPU slice, after the first filter 2 run. Kept for the record. |
| `compare_geonames_api.py` | A placeholder that was never written; run, it only prints a line. |
| `record_text_coordinates.py` | A report only (2026-11-03) on coordinates written in a record's own text. Nothing it writes is used. |
| `place_lookup_rules.py`, `llm/place_pick_prompt.py`, `llm/place_pick_prepare.py`, `llm/place_pick_run.py`, `llm/fir/place_pick_submit.sh`, `llm/fir/place_pick.sbatch`, `place_pick_checks.py`, `place_drawing_rules.py`, `place_pick_groups.py` | The place lookup trial, tried from 2026-11-03 and stopped when it failed its checks. Not used on the site; kept, with its tests, for the record (section 6). |
| `lunaris_keywords.py`, `build_lunaris_candidates.py`, `build_lunaris_taxa.py` | The old keyword filter (filter 1) and its taxon extraction, replaced by filter 2. Nothing in the update reads their outputs; kept for the record (section 6). |

## 4. Hand-kept files

Each of these is a CSV in git that a person writes and checks; the steps
only read it (L11b also writes the status columns of the species name
list, on its rows with `decided_by` `rules`). After a new harvest, record
ids, catalogues and titles can change, so each list has to be checked
against the new data.

| File | What a row means | Read by | After a new harvest, check |
|---|---|---|---|
| `bc_filter_sources.csv` | A catalogue (`source`) that holds only BC data (`bc`) or only another province's or town's data (`not_bc`). | L4 (and every script using `bc_filter_rules.py`), L7 and L8c (the 16 BC-only catalogues); DataONE D8a | New catalogues in the harvest (L2 lists them) that hold only BC data, or only another province's. |
| `bc_places.csv` | A BC place name and whether its mention counts as BC (`yes`, `no`, or `special` for Vancouver). Used only for cross-check columns, never to decide. | `bc_filter_rules.py` (L4); DataONE D8b and the label sets | Nothing needed: it decides nothing. |
| `filter2_hand_decisions.csv` | A record kept (`yes`) or left out (`no`) by hand in filter 2, whatever the models said, with the reason, who and when. | L4 (only for records whose answer failed), L8a, L8c and the follow-up checks | That every id is still in the harvest and still needs the decision; failed records of the new runs need new rows. |
| `filter3_hand_decisions.csv` | A record's filter 3 class set by hand, passed on to its whole copy group. | L8c | That every id is still in the harvest, and the class still holds for the new text. |
| `dataset_species_names_manual.csv` | An organism name as written in the datasets, the species it is, why, and how it was checked (`status` confirmed, deferred or rejected; `decided_by` `hand` for a person's decision, `rules` for L11b's). Only confirmed rows link. | L11a, L11c (and DataONE D10 through them); L11b fills the status columns of the `rules` rows | New names the matcher cannot link; and, every month, that each confirmed row's species key still has a card (L11a stops if not). |
| `lunaris_catalogue_names.csv` | A catalogue id and the readable name the site shows. | L9 | L9 stops if a catalogue has no name: add new catalogues. |
| `geonames_hand_entries.csv` | A BC region GeoNames lacks, another name for a GeoNames place, or a place that crosses the BC border although GeoNames does not show it. | `geonames_lookup.py` (L6b) | Nothing tied to the harvest; new rows only if a new geography run shows a gap. |
| `geonames_abbreviations.csv`, `geonames_generic_words.csv`, `geonames_feature_words.csv`, `geonames_contains_bc.csv` | Word lists of the lookup: abbreviations to write out, words too generic to look up, words that say the kind of feature, and the large areas that contain BC. | `geonames_lookup.py` (L6b) | As above. |
| `place_rules_too_broad.csv`, `place_rules_lakes_never_drawn.csv` | Names too broad to place, and lakes never drawn as one point. | The place lookup trial only | Nothing: the trial is not used. |
| `llm/test_set_reviewed_harvest_2026_10.csv` | One of the 900 test records (October 2026 text), with its hand label (`is_biodiversity`) and whether a person reviewed it (`reviewed_by_hand`). Moved here from `backend/exploration/llm/` on 2026-12-16. Its email addresses were replaced on 2026-12-17, so it is no longer the exact file of the October test runs: see "The test set's email addresses" below. | L8a (`TEST_SET_LABELS`), `llm/score_table.py`, the follow-up checks; `llm/make_batches.py` for a test run | Nothing tied to the harvest; only if the scope rules change. |
| `llm/prompt_examples_v6.json` | Not a CSV: the worked examples of prompt v6. Changing it changes the prompt. | `llm/prompt_v6.py` (L3) | Nothing, unless the prompt changes (then `PROMPT_VERSION` must go up). |

Two more hand-kept lists, in `backend/api/`, are read by the API when it
starts, not by these steps, but they name datasets from these steps:

| File | What a row means | Read by | After a new harvest, check |
|---|---|---|---|
| `backend/api/licence_hand_decisions.csv` | A shown dataset (`dataset_id`, with its `title` as a check) whose own licence is set aside, with the reason the page shows and who decided. | The API (`dataset_licences.py`, when it starts) | The API refuses to start if an id is not a shown dataset, its title differs, or the source check has no licence to show instead. |
| `backend/api/dataset_repositories.csv` | A catalogue and source counted under one repository in the Datasets page's Catalogue filter (DataONE's Dryad with Lunaris's Dryad, and so on), with the name the filter shows. | The API (`datasets.py`, when it starts) | New repositories that appear in both catalogues; the API refuses to start if a repository gets two names. |

## 5. Things to know

**Where it runs.** "Where it runs: the Mac" in the headers means a laptop
with the repository and its `.venv`, not only Lucia's Mac. "Fir" means the
Alliance cluster Fir. Run the scripts from inside `backend/`: several take
paths relative to where they are run from.

**Folder names and dates: `lunaris_settings.py`.** Every folder or file
name that belongs to one harvest and its runs (the harvest folder, the
filter 2 run CSVs, the two rules files, the Fir geography runs and their
expected model and prompts, `filter3_final`, `filter3_final_union`,
`filter2_35b_compare`, the export folder) is written once, with a comment,
in `lunaris_settings.py`, and every Mac script takes its defaults from
there. For a new harvest, change them there (and commit), or give one for
a single run with `--set NAME=value`, which every Mac script accepts (for
example `--set HARVEST_DIR=data/lunaris/harvest_2027_03_01`). DataONE
reads its three Lunaris paths, and `build_api_datasets.py` the Lunaris
harvest date, from the same file. The scripts that run on Fir do not read
it: their folders are given on the command line by the submit scripts.

**Hand-made files in the repository.** The checked label set L7 scores
against (`label_sets/label_set_2026_10/label_set_final_2026-10-26.csv`,
`LABELS_FINAL`) and Lucia's source check hand checks L10 reads
(`source_check/hand_check_2026-11-02.csv`, `SOURCE_CHECK_HAND_FILE`) were
copied into the repository from the Results folder on 2026-12-17. Another
copy can be given with `--set LABELS_FINAL=<path>` or
`--set SOURCE_CHECK_HAND_FILE=<path>`.

**Files outside the repository.** The source check's table and
`not_checked.csv` (L10; the table is 3.7 MB) and the BC species list
(`build_lunaris_taxa.py`, 3.4 MB) are not in the repository. They are
found under `RESULTS_DIR` (empty in `lunaris_settings.py`; give it with
`--set RESULTS_DIR=<folder>` or the environment variable
`BCBN_RESULTS_DIR`). A step that needs one stops with a message naming
the file and how to give it.

**What is still written into the code.** These are facts of past hand
checks, not names of a harvest:

| File | What is written in | What it stands for |
|---|---|---|
| `build_filter3_final.py` (L7) | The 7 DFO trawl series datasets (by UUID) and 3 Hakai records, with their hand-checked classes (2026-10-27) | Hand checks written into the code, not in `filter3_hand_decisions.csv`. |
| `export_dataset_source_checks.py` (L10) | The catalogues checked by hand and the access each gets | The November 2026 source check's hand checks; the check dates are settings (`SOURCE_CHECK_DATE`, `SOURCE_CHECK_HAND_DATE`). |

**Hand decisions in the species name list (L11b).** In
`dataset_species_names_manual.csv`, the `decided_by` column says who
decided a row's status. `rules`: L11b's fixed rules; L11b writes the row
again on every run. `hand`: a person; L11b writes the row back exactly as
it was, whatever the rules say, and only prints a note when the rules
would give another status or evidence. To settle a row by hand (for
example one the rules defer), write its `status` and `evidence`,
`decided_by` `hand`, your name in `checked_by` and the day in
`checked_date`; L11b stops if a `hand` row lacks any of these. A new row
can leave `decided_by` empty: L11b treats it as `rules`. The name L11b
writes in `checked_by` comes from `--checked-by` (required), and only on
a row whose confirmed or rejected result is new or changed (with the day
of the run as `checked_date`); every other row keeps its `checked_by` and
`checked_date`. On 2026-12-16 one row was `hand`: `douglas fir`
(confirmed by Lucia on 2026-11-30; the rules defer it because BCSEE lists
only the two varieties).

**Failed filter 2 answers (L4).** A record whose filter 2 answer failed is
kept or left out by its row in `filter2_hand_decisions.csv` (kept yes or
no); a failed record with no row there stops L4. In the 2026-10-20 run
three records failed, and they are the three "yes" rows of 2026-10-21.

**The order of L8 is historical.** Filter 3 was first built on the 4b
filter 2 run alone (L4 to L7). The 35b run came later, and L8 merged its
extra records in: compare (L8a), a second geography run (L8b), then the
union (L8c), with a self-check that the first build comes out the same.
For a new harvest, DataONE's order is simpler: both filter 2 models first,
their union, then one filter 3 run (see
[../dataone/README.md](../dataone/README.md)). Nothing in the code says
yet which order the next Lunaris harvest will use.

**Which rules file.** L4 writes `rules_2026_10.csv` by default, but L6a,
L7 and L8a read `rules_2026_10_v2.csv`. The v2 file came from running L4
again on 2026-10-22, after the rule "box covers BC" was limited to boxes
near BC's bounding rectangle (`BC_RECTANGLE_MARGIN = 1.0` in
`bc_filter_rules.py`): bc 1,496, not_bc 4,513, needs_llm 12,431.

**The source check (before L10).** The November 2026 check of the
original catalogues was done with three scripts, now in `source_check/`
(`source_check_fetch.py`, `source_check_compare.py`,
`source_check_common.py`, with the check's README and Lucia's hand checks;
copied from the Results folder on 2026-12-17). Its results (the table,
`not_checked.csv` and the 107 MB of raw answers) are still in
`lunaris_source_check_2026-11/` of the Results folder (`SOURCE_CHECK_DIR`
under `RESULTS_DIR`). L10 only turns that check into the site's file. A
new harvest needs the check run again: see `source_check/README.md`.

**The BC boundary.** Several steps read `bc_boundary_gbif.wkt` (written
by `pipeline/gbif/make_gbif_boundary.py`). Their `--bc-boundary` default
is the copy in the repository, `frontend/src/geo/bc_boundary_gbif.wkt`
(`BC_BOUNDARY` in `lunaris_settings.py`). The copy in the Results folder
that earlier runs used was identical on 2026-12-16.

**Outputs are not written over by accident.** Most steps stop if their
output is already there (L1, L8a, L8c, L9 unless `--replace`, L10, L11a,
L11c), so move an old output aside, or give a new folder, before running
again. L4 and L7 write over theirs.

**The Fir steps.** L3b, L6b and L8b never download a model: a missing
model store stops the submit script. qwen3.6 models run with flash
attention off (`OLLAMA_FLASH_ATTENTION=0`), and the first job records the
setting in the run folder, so one run never mixes settings. A prompt
Ollama cuts without saying so becomes a `context_full` error, asked again
with a larger `NUM_CTX`.

**The last step writes to `data/api_build/`.** `build_api_datasets.py`
writes its three files there, not to `data/api/`, where the API reads
them. Every month, `pipeline/monthly_dataset_links.py` runs it into its
own run folder and puts the files in `data/api/` with `--install`. After a
new harvest they are installed the same way, with monthly Part 2
(`monthly_dataset_links.py --install`), which runs the API's start-up
checks on the new files first; they are not copied by hand
([datasets-refresh/5-export-and-links.md](../../../datasets-refresh/5-export-and-links.md#5-links-install-and-deploy-monthly-part-2-and-part-3)).

**The monthly steps run in one command.** `pipeline/monthly_dataset_links.py`
runs L11a, L11c, DataONE D10 and `build_api_datasets.py` with the new
month's species card and BCSEE files (the scripts' defaults are last
month's, in `data/api/`), and L11b only with `--with-name-check NAME`
([monthly-update/2-laptop-dataset-links.md](../../../monthly-update/2-laptop-dataset-links.md), Part 2).

**L11b asks GBIF.** It is the only step here, besides L1, L2 `--live` and
the Fir runs, that uses the network: it asks GBIF's species API for names
not in its cache (`--offline` uses only the cache).

## 6. History: earlier approaches, kept for the record

These sections were moved here from the main README on 2026-12-16. They
describe approaches that are no longer part of the update: the keyword
filter (filter 1) and its taxon extraction were replaced by the model
filter (filter 2, L3), and the place lookup was tried and not used. The
numbers are those of the time they were written.

### The Lunaris keyword filter

A second data source: dataset-level metadata harvested from
[Lunaris](https://lunaris.ca/) (123,479 records), filtered down to the ones
actually about biodiversity. `backend/pipeline/lunaris/lunaris_keywords.py` is the single
source of truth for that filter and runs in three stages:

1. **`mask_false_positives()`** blanks out phrases where a keyword is not
   being used biologically, *before* matching. Each of the 8 patterns has a
   documented record count behind it. The one that mattered most: Sea-Bird
   Scientific makes the CTD and oxygen sensors Ocean Networks Canada deploys,
   so `Sea-Bird` matched the `bird` keyword on 791 instrument-deployment
   records — 4.5% of everything the filter kept.
2. **Keyword matching** over `STRONG_KEYWORDS` plus 34 generated plural forms.
   The word-boundary regex is `(?![a-zA-Z])`, so a singular keyword never
   matched its own plural — `plant` did not match `plants`. Plurals are
   generated explicitly rather than with a trailing `s?` so each one stays
   reviewable.
3. **`NO_PLURAL`** withholds a plural where it is measurably more ambiguous
   than the singular, with the reason recorded: `trees` (decision trees,
   R-trees), `animals` (lab and livestock boilerplate), `occurrences`
   (occurrences of events), `abundances` (isotopic abundances), and others.

Effect on the full harvest, one stage at a time:

| Stage | Kept |
| --- | ---: |
| Original (no masks, singular only) | 17,392 |
| + Sea-Bird mask | 16,601 |
| + power / industrial / energy / invasive masks | 16,542 |
| + plural matching | 17,094 |
| + StatCan `percentage of plants` mask | 17,057 |
| + `forest`, `marine`, `freshwater` and the random-forest mask | **18,931** |

The last row is the current kept count, and it is what
`backend/data/lunaris_biodiv_candidates.parquet` holds.

**Never change the keyword list or the masks without running
`backend/exploration/lunaris/lunaris_check_false_positives.py` first.** A mask is only
safe if every record it flips from kept to dropped is genuinely
non-biodiversity; a plural is only worth adding if the records it newly keeps
are biodiversity rather than another sense of the word.

The filter is a **coarse first pass**, not the final word. Against 48
hand-labelled records it agrees 43/48, with 5 remaining false positives
(`fish` from the organisation name "Swim Drink Fish", plus `animal`,
`estuary`, `biomass` and `invasive` hits) and no misses. Those are left for a
later species-name pass rather than chased with more masks. Recall is the
untested side: the hand-labelled sample drew only 12 records from the ~106,000
the filter drops, so it cannot say how much biodiversity data is being lost.

### The Lunaris taxon extraction

The species-name pass the keyword filter defers to. Two production steps run
after the harvest:

```
lunaris_full_harvest.parquet -> lunaris_biodiv_candidates.parquet -> lunaris_taxa.parquet
       (123,479 records)              (18,931 candidates)              (+ 7 taxon columns)
```

**`backend/pipeline/lunaris/build_lunaris_candidates.py` -> `backend/data/lunaris_biodiv_candidates.parquet`**
Applies `lunaris_keywords.py` to the full harvest and writes the records that
pass, plus a `matched_keywords` column recording which keywords fired.

```
cd backend
python pipeline/lunaris/build_lunaris_candidates.py
```

**`backend/pipeline/lunaris/build_lunaris_taxa.py` -> `backend/data/lunaris_taxa.parquet`**
This is **extraction, not filtering**: all 18,931 candidates come out again,
with seven columns added saying which taxon names each record mentions. Names
come from the Layer-3 species summary (`bc_species_summary.csv`), matched
case-sensitively against the original text, because capitals are what separate
the genus *Beta* from "beta diversity".

```
cd backend
python pipeline/lunaris/build_lunaris_taxa.py
```

| Column | What it holds |
| --- | --- |
| `species_found` | Full binomials from the BC species list |
| `species_off_list` | Binomials whose genus is on the list but the species is not |
| `genus_qualified` | A genus name next to a qualifier, e.g. `Salmo sp.` |
| `family_found` | Family names |
| `higher_taxa_found` | Order, class, phylum, kingdom |
| `genus_bare` | A genus name on its own — **not counted as a find** |
| `common_name_found` | Common names, mined from this corpus (below) |

`genus_bare` is written out because it is occasionally useful, but a record
with nothing else is treated as having matched nothing. Its commonest entries
are *Beta*, *Argentina*, *Pan*, *Cancer* and *Barbara* — ordinary words that
happen to also be genus names. The "matched nothing" figures the script prints
are reported both ways so the difference stays visible.

#### The common-name map

`backend/data/lunaris_common_name_map.csv` (2,456 rows) is built by the same script and
holds `common_name, scientific_name, times_seen, example`. It is mined from the
corpus itself: wherever the text reads `common name (Scientific name)` or the
reverse, the pair is recorded, with the sentence it came from kept in `example`
so any entry can be checked.

**The map has two uses with opposite thresholds.** Tagging records wants
`times_seen >= 2`, because a pair seen once is usually a mining accident.
Dashboard search synonyms want everything, because a synonym used once is still
a synonym someone might type. So **the map keeps every pair and the threshold is
applied at use time** — `common_name_tier()` filters to `times_seen >= 2`,
search should not.

The map holds 2,419 distinct common names across its 2,456 pairs. **610** of them
were seen at least twice, and **577** of those are enabled for tagging. The
remaining 33 are one-word names that did not survive the checks below, plus the
handful dropped outright. Multi-word names are taken
as they come; one-word names are allowlisted individually, because hand-judging
showed a one-word name is **3.5x** more likely to be wrong than a multi-word one
("Trout Lake" is a place, not a fish). A short `NOT_ORGANISM_NAMES` list drops
entries that name a place or a way of life rather than a creature; those leave
the map as well, since they are no use to search either.

`coffee` and `potato` are currently in `DISABLED_PENDING_SCOPE`, switched off
while it is undecided whether crop records belong in the dashboard. They stay in
the map, because a crop name is still a valid search synonym. **To turn them back
on, empty that set** in `backend/pipeline/lunaris/build_lunaris_taxa.py` and re-run.

#### How far the common-name tier has been checked

Every record rescued by `common_name_found` alone — i.e. where no scientific-name
tier fired — has been read and judged by hand: 1,102 records across two rounds,
of which **1,063** survive the current rules. Each was called RIGHT (the record
really is about that organism), WRONG MATCH (a matching bug) or SCOPE (right
organism, but the record is not biodiversity data).

Current matching precision is **95.8%**: 45 of 1,063 are wrong matches.

The verdicts are kept at **`Results/Claude outputs/tier7_verdicts.csv`** and are
reusable — any proposed new rule can be scored against them for how many wrong
matches it removes and how many right ones it destroys, instead of being argued
about. Rules that sounded sensible and scored zero have been rejected on that
basis.

**Outputs of the taxon step**

| File | What it is |
| --- | --- |
| `backend/data/lunaris_taxa.parquet` | All 18,931 candidates with the seven taxon columns |
| `backend/data/lunaris_common_name_map.csv` | The mined common-name map, 2,456 rows |
| `backend/data/lunaris_no_taxon.csv` | The records that matched nothing, for review |

### The LLM check on the keyword filter

`backend/exploration/llm/` is a trial that measures the Lunaris keyword
filter against a model. The parts the update steps use were moved to
`pipeline/lunaris/llm/` on 2026-12-16: `score_trial.py` (decide() and the
scoring), `score_table.py`, `scope_criteria.md` and the reviewed test set
`test_set_reviewed_harvest_2026_10.csv`; the rest stays in
`backend/exploration/llm/`.

**The test set's email addresses (2026-12-17).** The repository is public,
so the 44 email addresses in `llm/test_set_reviewed_harvest_2026_10.csv`,
in the abstracts of 29 of the 900 records, were replaced with
`[email removed]`; nothing else in the file changed (labels, ids, the other
text). The October 2026 test900 runs were made with the file as it was
before: `data/lunaris_llm_runs/test900/`, `test900_x4/` and the two on Fir,
`fir_test900/` and `fir_test900_qwen3.6-35b-a3b_nofa/`. Their `run.json`
gives `source_sha1` 550ab093bf0fdcb2417f63407988d2fad2b495ec. Those 29 records' prompts held the addresses,
so a test run made now from the current file (sha1
b7faba5c828876fb36fc0da1d37c41bf6a946ab4) asks a different prompt for those 29 and
cannot be compared record for record with October's for them; the
labels and the scoring, which match by `record_id`, are unchanged. The
exact October file is in git history; to get it back, from the repository
root, into a file outside the repository:

    git show 80497253f8797ffa1b0bad1c49dc8aa845c0f9fa:backend/pipeline/lunaris/llm/test_set_reviewed_harvest_2026_10.csv > ~/test_set_reviewed_harvest_2026_10_october.csv

Until now the filter has only ever been checked
against itself — every review sample was drawn from the records it keeps —
so recall stayed untested. The trial labels both sides of the split instead.

The scripts, in the order they are used:

**`build_test_set.py`** samples 900 records and writes a CSV for a human to
label: 500 drawn at random from the 18,931 the keyword filter kept, and 400
from the 104,548 it dropped. The dropped half is what makes recall
measurable.

**`fix_stratum.py`** repairs the stratum column in the labelled sheet and
joins the filter 2 tier columns back on by record id, adding `filter2_found`
and `filter2_organism`.

**`test_key.py`** sends one small request to check the API key and the model
name before a long run.

**`run_trial.py`** asks the model about each record and caches every answer
to disk.

**`check_stability.py`** asks the same records repeatedly to see whether the
answers are reproducible.

**`cost_estimate.py`** counts tokens and projects the cost of a full pass.

**The model is never asked whether a record is biodiversity data.**
`run_trial.py` asks only for facts: whether the record concerns living
things, which organisms it names and at what level (species, group or none),
what the record is mainly about, and what form it takes. The yes-or-no
decision is applied afterwards in code, so changing the criteria does not
mean paying to run everything again.

**Every answer is cached in its own file**, keyed by record id, model name
and `PROMPT_VERSION`, so an interrupted run resumes at no cost. **Changing
the prompt or the schema requires bumping `PROMPT_VERSION`** — otherwise the
old answers are silently reused and the change has no effect. That is the
easiest mistake to make here.

```
cd backend
python exploration/llm/test_key.py
python exploration/llm/run_trial.py --dry-run --limit 2
python exploration/llm/run_trial.py --model gemini-3.5-flash-lite
```

The key goes in `backend/.env` as `GEMINI_API_KEY`, which is gitignored.
Requires `google-genai` and `python-dotenv`.

The trial runs inside the Gemini free tier, which allows 500 requests a day
per model, so 900 records takes two days and costs nothing. A full pass over
all 123,479 harvested records would need billing. The response cache is
gitignored, because it is regenerable at no cost.

### The place lookup (tried, not used)

From 2026-11-03 a new place lookup was tried, to draw a point for the place
names in a record that has no box or point of its own: rules first
(`place_lookup_rules.py`), then a model on Fir that chose, for each name,
one listed GeoNames place or none, with a quote from the record, asked
twice with the places in two orders (`llm/place_pick_prompt.py`, prompt
P1; `llm/place_pick_prepare.py`, `llm/place_pick_run.py`,
`llm/fir/place_pick.sbatch` and `place_pick_submit.sh`), then checks on
the Mac (`place_pick_checks.py`: both orders agree, the quote is in the
record) and drawing rules (`place_drawing_rules.py`: no large areas,
streams, parks, lakes or area features too big for one point;
`place_rules_lakes_never_drawn.csv`). The bar was that every point drawn
must be right.

It did not pass. Of the 1,455 names asked, 349 would have been drawn, and
a hand-check draft of all 349 read 235 as right, 97 as wrong and 17 as
unsure. The wrong ones were mostly towns named for another reason (the
AAFC centres in every Annual Crop Inventory record), national parks drawn
through a town or summit of the same name, large areas that GeoNames
codes as one point (an archipelago, a strait, a plateau), and another
place of the same name. No group of the drawn names was both large and
free of errors (`place_pick_groups.py`). So nothing it finds is drawn or
shown.

The code and its tests are kept, unused: nothing in the export, the API
or the site calls them. The details, counts, hand-check sample and
reports are in `Results/lunaris_place_lookup_2026-11/` (start with
`README.txt` and `stage3/summary.txt`); the run folders and inputs are in
`backend/data/lunaris_place_lookup/`, which is not in git.

**A later option: coordinates written in a record's own text.** Some
records give coordinates in their description or place list ("Riske
Creek (52.0025°N, 122.4116°W)"). `record_text_coordinates.py` (report
only) found 42 points in 34 shown datasets; 17 of those datasets have no
box or point the map draws and would gain a map. These come from the
authors, not from a lookup, but some are a weather station, the end of a
species' range or one site of many, so each point would have to be
checked by hand before it is drawn (`Results/lunaris_place_lookup_2026-11/text_coordinates/summary.txt`).
Not done for now.

---

The monthly routine, in order with the exact commands, is in
[monthly-update/README.md](../../../monthly-update/README.md), and the
step-by-step guide for a new harvest is
[datasets-refresh/README.md](../../../datasets-refresh/README.md), at the
repository's top folder. This guide does not repeat them. The Fir details are in [llm/fir/README.md](llm/fir/README.md): a
dated working log of the runs so far, tied to one person's account on
Fir, not a general guide.
