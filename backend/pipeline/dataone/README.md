# The DataONE steps (`backend/pipeline/dataone/`)

This is the guide to the scripts that turn DataONE's metadata records into
the DataONE datasets on the website's Datasets page, and link them to the
species on the site. The steps are numbered D1 to D10. They follow the
Lunaris funnel (harvest, filter 2, filter 3, export, links) and reuse
Lunaris scripts and files at several steps; the Lunaris steps, L1 to L11,
have their own guide, [../lunaris/README.md](../lunaris/README.md). Both
end in `pipeline/build_api_datasets.py`.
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

It harvests every latest-version metadata record from DataONE's public
search index (with no BC filter), marks old versions, sorts the records by
where their boxes lie against BC, reuses the Lunaris decision for records
that are the same dataset as a Lunaris record, runs filter 2
(biodiversity) and filter 3 (collected in BC) with the Lunaris code on
Fir, and exports the datasets to show. The website uses its outputs
through `build_api_datasets.py`:

| Output | Made by | Where the website uses it |
|---|---|---|
| `data/dataone/export/dataone_datasets.parquet` | D9 | Merged with the Lunaris table into `datasets.parquet`, the Datasets page. |
| `data/dataone/export/dataone_lunaris_copies.parquet` | D9 | The DataONE records that are copies of a Lunaris dataset; added to that Lunaris row's other copies in `datasets.parquet`. |
| `data/dataone/export/dataone_dataset_species_links.parquet` | D10 | Merged with the Lunaris links into `dataset_species_links.parquet`. |

The current data come from the **harvest of 2026-11-18**
(`data/dataone/harvest_2026_11_18/`). The numbers the headers and the code
give for it: 274,072 records go to filter 2 (`to_filter2`); 25,089 of them
reuse the Lunaris decision and 677 have no text, so 248,306 were asked in
each full filter 2 run; filter 2 keeps 78,736 (on 2026-11-30, after the 11
filter 2 hand decisions); 70,521 of those went to the geography model. The
licence check of 2026-11-25 counted 5,071 shown records, and
`build_api_datasets.py` attaches 1,081 DataONE copies to Lunaris rows. The
exact counts of the current export are printed by D9 when it runs.

## 2. How the steps connect

Each arrow goes from a file to the script that reads it, or from a script
to the file it writes. All the harvest files are in
`data/dataone/harvest_2026_11_18/`. Lunaris files and scripts are grey
boxes; their own picture is in [../lunaris/README.md](../lunaris/README.md).

```mermaid
flowchart TD
  solr["DataONE search API"] --> D1["D1 harvest_dataone.py"]
  D1 --> full["dataone_full_harvest.parquet"]
  full --> D2["D2 mark_versions.py"]
  D2 --> ver["dataone_full_harvest_versions.parquet"]
  ver --> D3["D3 fetch_multibox_documents.py"]
  objapi["DataONE object API"] --> D3
  D3 --> orig["originals folder"]
  D3 --> boxes["originals_boxes.parquet"]
  ver --> D4["D4 classify_multibox_records.py"]
  boxes --> D4
  wkt["bc_boundary_gbif.wkt"] --> D4
  D4 --> mb["dataone_multibox_groups.parquet"]
  ver --> D5["D5 build_dataone_groups.py"]
  mb --> D5
  D5 --> groups["dataone_groups.parquet"]
  groups --> D6["D6 match_lunaris.py"]
  lharv["Lunaris harvest, L1"] --> D6
  lunion["Lunaris filter 3 union table, L8c"] --> D6
  D6 --> match["dataone_lunaris_match.parquet"]
  groups --> D7a["D7a prepare_filter2_input.py"]
  match --> D7a
  label1["first label set, in Results"] --> D7a
  D7a --> in2["filter 2 run folders"]
  in2 --> D7b["D7b Lunaris L3b scripts on Fir, 4b and 35b"]
  D7b --> runs2["two merged runs, copied back"]
  runs2 --> D7c["D7c build_filter2_union.py"]
  match --> D7c
  f2hand["filter2_hand_decisions.csv"] --> D7c
  D7c --> union2["filter2_union.parquet"]
  union2 -.->|"one-off, 2026-11-23"| cut["prepare_cut_rerun.py"]
  cut -.-> runs2
  union2 --> D8a["D8a build_filter3_rules.py"]
  match --> D8a
  lunion --> D8a
  D8a --> rules3["filter3_rules.parquet"]
  rules3 --> D8b["D8b prepare_filter3_input.py"]
  labels["three label sets, in Results"] --> D8b
  D8b --> in3["dataone_needs_llm input folder"]
  in3 --> D8c["D8c Lunaris L6b scripts on Fir"]
  D8c --> run3["geography run folder, copied back"]
  rules3 --> D8d["D8d build_filter3_final.py"]
  run3 --> D8d
  union2 --> D8d
  lunion --> D8d
  f3hand["filter3_hand_decisions.csv"] --> D8d
  D8d --> final3["filter3_final.parquet"]
  final3 --> D9["D9 export_dataone_datasets.py"]
  union2 --> D9
  run3 --> D9
  orig --> D9
  lexp["lunaris_datasets.parquet, L9"] --> D9
  names["dataone_repository_names.csv"] --> D9
  f2hand --> D9
  D9 --> dexp["dataone_datasets.parquet"]
  D9 --> copies["dataone_lunaris_copies.parquet"]
  dexp --> D10["D10 Lunaris L11a and L11c scripts"]
  card["species_card_gbif.parquet, GBIF step 6"] --> D10
  manual["Lunaris dataset_species_names_manual.csv"] --> D10
  D10 --> dlinks["dataone_dataset_species_links.parquet"]
  dexp --> api["build_api_datasets.py"]
  copies --> api
  dlinks --> api
  llinks["Lunaris export and links, L9 and L11c"] --> api
  api --> apifiles["data/api_build, copied by hand to data/api"]

  classDef script fill:#d0ebff,stroke:#1c7ed6,color:#000
  classDef fir fill:#e5dbff,stroke:#7048e8,color:#000
  classDef monthly fill:#d0ebff,stroke:#e8590c,stroke-width:3px,color:#000
  classDef rare fill:#d0ebff,stroke:#1c7ed6,stroke-width:2px,stroke-dasharray:6 4,color:#000
  classDef file fill:#ffffff,stroke:#868e96,color:#000
  classDef hand fill:#fff3bf,stroke:#f08c00,color:#000
  classDef web fill:#d3f9d8,stroke:#2f9e44,color:#000
  classDef other fill:#e9ecef,stroke:#868e96,stroke-dasharray:3 3,color:#000
  class D1,D2,D3,D4,D5,D6,D7a,D7c,D8a,D8b,D8d,D9 script
  class D7b,D8c fir
  class D10,api monthly
  class cut rare
  class solr,objapi,full,ver,orig,boxes,wkt,mb,groups,match,label1,in2,runs2,union2,rules3,labels,in3,run3,final3,dexp,copies,dlinks file
  class f2hand,f3hand,names hand
  class apifiles web
  class lharv,lunion,lexp,card,manual,llinks other
```

| Colour | Means |
|---|---|
| Blue box | A step run with a new harvest, on a laptop. |
| Purple box | A step run on Fir's GPUs, with the Lunaris scripts (D7b, D8c). |
| Blue box with a thick orange border | A monthly step: run after every GBIF update (D10 and `build_api_datasets.py`). |
| Blue box with a dashed border | A one-off script, not an update step (`prepare_cut_rerun.py`). |
| Green box | A file the website uses (after it is copied to `data/api/`). |
| Yellow box | A file kept by hand, in git (section 4). |
| White box | A file the scripts make, not in git (or a source outside). |
| Grey dashed box | A Lunaris or GBIF file this folder reads. |
| Dotted arrow | Only once, as written on it. |

## 3. The scripts

All in this folder unless written otherwise; the harvest files are in
`data/dataone/harvest_2026_11_18/`. "Mac" in "Where it runs" means a
laptop with the repository (section 5).

| Step | Script | Where it runs | What it does | Reads | Writes | Read next by |
|---|---|---|---|---|---|---|
| D1 | `harvest_dataone.py` | Mac (asks DataONE's search API) | Downloads every latest-version metadata record, page by page, and joins the pages into one table. Resumes from `progress.json`. | DataONE's search API | `pages/`, `progress.json`, `requests_log.csv`, `nan_box_values.csv`, `dataone_full_harvest.parquet` in `--outdir` | D2 |
| D2 | `mark_versions.py` | Mac | Marks the old versions, adding three columns; nothing is deleted. | `dataone_full_harvest.parquet` | `dataone_full_harvest_versions.parquet` | D3, D4, and almost every later step |
| D3 | `fetch_multibox_documents.py` (then again with `--parse`) | Mac (the download asks DataONE's object API) | Downloads the original document of every latest record with more than one box, then reads every box from them. | The versions file; DataONE's object API | `dataone_multibox_all.csv`, `originals/`, `originals_boxes.parquet` | D4, D8 (through `filter3_records.py`), D9, the label sets |
| D4 | `classify_multibox_records.py` | Mac | Groups each multi-box record by how its boxes lie against BC, and counts the five groups of all latest records again. | The versions file; `originals_boxes.parquet`, `originals/parse_log.csv`; `bc_boundary_gbif.wkt` | `dataone_multibox_groups.parquet` | D5, D7c, D8, D9 |
| D5 | `build_dataone_groups.py` | Mac | Writes every latest record's group by its boxes against BC, and whether it goes on to filter 2 (every group but entirely_outside). | The versions file; `dataone_multibox_groups.parquet`; `bc_boundary_gbif.wkt` | `dataone_groups.parquet` | D6, D7a, D7c, the label sets |
| D6 | `match_lunaris.py` | Mac | Matches every record going to filter 2 against the Lunaris harvest, so the same dataset can reuse the Lunaris filter 2 decision. | `dataone_groups.parquet`, the versions file; **Lunaris** `lunaris_full_harvest.parquet` (L1) and the filter 3 union table (L8c) | `dataone_lunaris_match.parquet` | D7a, D7c, D8a, D8d, D9 |
| D7a | `prepare_filter2_input.py` | Mac | Writes the filter 2 run folders in exactly the Lunaris format: a 200-record test run and the full run. | The versions file, `dataone_groups.parquet`, `dataone_lunaris_match.parquet`; the first label set in Results | `data/dataone/filter2_input/dataone_test200/`, `dataone_harvest_2026_11_18/`, `no_text_records.csv` | D7b, D7c |
| D7b | **The Lunaris L3b scripts** (`submit.sh`, `llm_array.sbatch`, `run_batch.py`) on these folders; `new_model_run.py` makes the 35b folders; `merge_results.py` (L3c) merges | Fir | Asks both filter 2 models (prompt v6, variant v6_dataone) about every record. | The run folders, copied to Fir | Run folders with merged CSVs, copied back to `data/dataone/filter2_runs/` | D7c, D9 |
| D7c | `build_filter2_union.py` | Mac | Builds filter 2's keep set: kept if either model's answer gives yes, the Lunaris decision for records that reuse it, then the hand decisions. | The two full runs (and the cut reruns, if there) and the two test runs; the harvest files; `no_text_records.csv`; `filter2_hand_decisions.csv`; the Lunaris harvest | `data/dataone/filter2_results/filter2_union.parquet`, `failed_both.csv`, `lunaris_low_similarity_check.csv` | D8a, D8d, D9, `prepare_cut_rerun.py`, `build_bc_label_set.py` |
| D8a | `build_filter3_rules.py` | Mac | Filter 3, step 1: for every kept record, the Lunaris filter 3 class (a reused record), the Lunaris BC rules, or the geography model (llm). | `filter2_union.parquet`; `dataone_lunaris_match.parquet`; **Lunaris** union table (L8c); the records through `filter3_records.py`; `bc_boundary_gbif.wkt`; the three label sets (report only) | `data/dataone/filter3/filter3_rules.parquet` | D8b, D8d |
| D8b | `prepare_filter3_input.py` | Mac | Makes the geography run's input folders in the Lunaris format, with the dataone prompt variant. | `filter3_rules.parquet`; the records; the three label sets; `bc_boundary_gbif.wkt` | `data/dataone/filter3_input/dataone_needs_llm/` and `dataone_label_test/` | D8c, D8d |
| D8c | **The Lunaris L6b scripts** (`geo_filter_submit.sh` with this folder, `geo_filter.sbatch`, `geo_filter_run.py`) | Fir | The geography model's two passes on every llm-route record. | `dataone_needs_llm`, copied to Fir | Run folder, copied back as `data/dataone/filter3_runs/dataone_needs_llm_qwen3.6-35b-a3b_nofa/` | D8d, D9 |
| D8d | `build_filter3_final.py` | Mac | One row per kept record with its final class and front end group, and the scores on the three label sets. | `filter3_rules.parquet`; the D8c run; its input folder; `filter2_union.parquet`; `dataone_lunaris_match.parquet`; **Lunaris** union table and harvest; `filter3_hand_decisions.csv`; the label sets | `data/dataone/filter3/filter3_final.parquet`; three CSVs in Results | D9 |
| D9 | `export_dataone_datasets.py` | Mac | Writes the table of DataONE datasets the site shows, in the form of the Lunaris table, with copy groups, and the table of copies of Lunaris datasets. | `filter3_final.parquet`; `filter2_union.parquet` and the filter 2 runs; the harvest files; the D8c run's pass 1; **Lunaris** `lunaris_datasets.parquet` (L9); `dataone_repository_names.csv`, `filter2_hand_decisions.csv` | `data/dataone/export/dataone_datasets.parquet`, `dataone_lunaris_copies.parquet` | D10, `build_api_datasets.py`, `dataone_node_list.py` |
| D10 | **The Lunaris L11a and L11c scripts**, on the DataONE files (commands below) | Mac | **Monthly.** Matches the DataONE datasets' organism names to the species on the site, and writes the links. | `dataone_datasets.parquet`; `species_card_gbif.parquet` (GBIF step 6); `bcsee_status_by_gbif_species.parquet` (BCSEE step 10); the Lunaris hand-checked name list | `data/dataone/export/dataone_dataset_species_matches.parquet`, `dataone_dataset_species_links.parquet` | `build_api_datasets.py` |
| Last | `../build_api_datasets.py` | Mac | **Monthly, the last step before deploying**, after both link steps (L11c and D10). Merges the Lunaris and DataONE tables and links, after checking them. | Both exports and both link files; the DataONE versions file | `datasets.parquet`, `dataset_species_links.parquet`, `datasets_info.json` in `data/api_build/` | Copied by hand to `data/api/`, where the API reads them |

**The DataONE link step, D10.** DataONE has no link script of its own;
it runs the Lunaris L11a and L11c scripts with the DataONE files (from
`backend/`; from the top of
`exploration/dataone/report_dataone_species_links.py`):

```
../.venv/bin/python pipeline/lunaris/match_dataset_species.py \
    --datasets data/dataone/export/dataone_datasets.parquet \
    --out data/dataone/export/dataone_dataset_species_matches.parquet \
    --report-dir <a folder without sample30.csv>
../.venv/bin/python pipeline/lunaris/export_dataset_species_links.py \
    --matches data/dataone/export/dataone_dataset_species_matches.parquet \
    --datasets data/dataone/export/dataone_datasets.parquet \
    --out data/dataone/export/dataone_dataset_species_links.parquet
```

Both stop if their `--out` file is already there, so move last month's
aside first.

### The scripts that are not update steps

| Script | What it is, and why it is kept |
|---|---|
| `filter2_common.py` | Never run on its own. Reads a merged CSV with decide()'s verdict and the rule that gave it, finds a run folder's CSV, and names the test runs. Used by D7c and the exploration scripts. |
| `filter3_records.py` | Never run on its own. Builds the records the DataONE geography prompt reads: every box (from the original document for a multi-box record) and the place fields. Used by D8a, D8b and D9. |
| `copy_groups.py` | Never run on its own. Which DataONE records are copies of one dataset, and which copy is shown. Used by D9 and `build_api_datasets.py`. |
| `dataone_common.py` | Never run on its own. Normalising DOIs, UUIDs and titles, and title similarity. Used by D6 and `copy_groups.py`. |
| `dataone_licences.py` | Never run on its own. The licence class of each record. Used by D9. |
| `markup_clean.py`, `text_repair.py` | Never run on their own. Clean the markup out of the text the page shows, and repair broken accents. Used by D9. |
| `source_links.py` | Never run on its own. Which link the page gives a record (DOI, a page at the original source, or its DataONE page). Used by D9 and `build_api_datasets.py`. |
| `prepare_cut_rerun.py` | A one-off fix (2026-11-23) for the full filter 2 runs of 2026-11-21: it asked again, with a 65,536-token context, the 260 records whose prompts Ollama cut without saying so. Its rerun folders are still read by D7c. A new run should not need it: `run_batch.py` now reports a cut prompt as `context_full`, asked again in the same run folder (but see section 5). |
| `build_label_set.py` | Drew the first 200-record label set (2026-11-19). Not an update step, but D7a's test run and the filter 3 scores read the labels made from it. |
| `build_bc_label_set.py` | Drew two more sets of 50 records leaning towards BC (2026-11-23), to test filter 3. Their labels are scored by D8a, D8b and D8d. |
| `dataone_node_list.py` | A check of 2026-11-30: saved DataONE's official list of member repositories (one request) and compared it with the names the page shows. `--update-names` rewrites `dataone_repository_names.csv`, which D9 reads. |

## 4. Hand-kept files

Each of these is a CSV in git that a person writes and checks. After a
new harvest, record ids and repositories can change, so each list has to
be checked against the new data.

| File | What a row means | Read by | After a new harvest, check |
|---|---|---|---|
| `filter2_hand_decisions.csv` | A record kept (`yes`) or left out (`no`) by hand in filter 2, whatever the models said, with the reason, who and when. Same columns as the Lunaris file. | D7c (applied last, over the whole union); D9 (a hand "no" is dropped) | That every id is still a latest record; D7c stops if one is not in the union. Records that failed in both models need a row. |
| `filter3_hand_decisions.csv` | A record's filter 3 class set by hand, replacing what its route gave. | D8d | That every id is still kept by filter 2 and the class still holds. |
| `dataone_repository_names.csv` | A DataONE member repository code and the readable name the page shows, with where the name came from. | D9 (it stops if a repository has no name); `dataone_node_list.py --update-names` writes it | New repositories among the shown records. |

The Lunaris hand-checked name list, `../lunaris/dataset_species_names_manual.csv`,
is used by D10 too (see [../lunaris/README.md](../lunaris/README.md),
section 4). Two more hand-kept lists, in `backend/api/`, are read by the
API when it starts and name datasets from both catalogues:

| File | What a row means | Read by | After a new harvest, check |
|---|---|---|---|
| `backend/api/licence_hand_decisions.csv` | A shown dataset (`dataset_id`, with its `title` as a check) whose own licence is set aside, with the reason the page shows and who decided. | The API (`dataset_licences.py`, when it starts) | The API refuses to start if an id is not a shown dataset, its title differs, or the source check has no licence to show instead. The source check covered Lunaris only. |
| `backend/api/dataset_repositories.csv` | A catalogue and source counted under one repository in the Catalogue filter (DataONE's Dryad, PANGAEA and Borealis with Lunaris's), with the name the filter shows. | The API (`datasets.py`, when it starts) | New repositories that appear in both catalogues; the API refuses to start if a repository gets two names. |

## 5. Things to know

**Where it runs.** "Where it runs: the Mac" in the headers means a laptop
with the repository and its `.venv`, not only Lucia's Mac. "Fir" means the
Alliance cluster Fir. Run the scripts from `backend/`, with
`../.venv/bin/python`.

### Talking to DataONE

Only D1, D3's download and `dataone_node_list.py --fetch` ask DataONE.
Their rules, set by Lucia and written into the code:

- Only the public search API (`https://cn.dataone.org/cn/v2/query/solr/`,
  D1), the object API (`https://cn.dataone.org/cn/v2/object/<id>`, D3)
  and the node list (one request, 2026-11-30).
- At most one request per second (1.05 seconds between starts), with a
  User-Agent naming the project and a contact.
- D1: any answer other than 200, or a request that fails before an
  answer, stops the run at once, with no retry. At most 200 requests per
  harvest folder, counting every run (`requests_log.csv`); a full harvest
  needs about 127. If DataONE refuses (403, 429, or 503 with
  Retry-After), tell Lucia before doing anything else.
- D3: 403, 429 or any 5xx stops it; a 404 is logged and it goes on, but
  more than 20 stop it; at most 5,400 requests for the folder, counted
  from `originals/requests_log.csv`.
- Before writing anything, both check with `git check-ignore` that the
  folder is ignored by git (everything under `data/` is).

### The harvest (D1) and resuming it

Run it from `backend/` with a new folder under `data/dataone/` for each
harvest:

```
../.venv/bin/python pipeline/dataone/harvest_dataone.py --outdir data/dataone/harvest_YYYY_MM_DD
../.venv/bin/python pipeline/dataone/harvest_dataone.py --outdir data/dataone/harvest_test --max-pages 2 --request-limit 3
```

It asks for `formatType:METADATA AND -obsoletedBy:*`, 10,000 records per
page, sorted by id with Solr's cursorMark paging. Each page is saved as
soon as it arrives, and `progress.json` records each page's cursor; after
the last page, every page is joined into `dataone_full_harvest.parquet`.
Fields are kept exactly as DataONE sends them; the only column added is
`harvest_date`. A box edge sent as the text "NaN" is stored as a numeric
NaN and listed in `nan_box_values.csv`; any other unexpected value stops
the harvest.

If a run stops part way, run the same command with the same `--outdir`:
it starts from the next cursor saved in `progress.json`. Resume on the
same day if you can: the cursor still works later, but DataONE changes
every day, so a record that gets a new version between two pages can be
missed or saved twice. After a long gap, start again in a new folder. The
script refuses to continue a folder made with a different query, field
list, page size or sort.

**Duplicate ids: D1 keeps them, D2 stops on them.** D1 prints how many
ids appear more than once and keeps them. D2 (`mark_versions.py`) stops
if the harvest holds an id twice. The 2026-11-18 harvest went through, so
it had none; a new harvest that has some will stop at D2, and the code
does not say yet what to do then.

### Records with several boxes (D3 and D4)

DataONE's search index keeps only the **first** box of a record in its four
box fields, and the centre of **every** box in `geohash_9`. So D3
downloads the original metadata document of every latest record with more
than one `geohash_9` value (5,328 records on 2026-11-18; no text rule
chooses them), saves each exactly as received, gzipped, in `originals/`,
and with `--parse` reads every box: every EML `boundingCoordinates` inside
a `geographicCoverage`, and every ISO `EX_GeographicBoundingBox`. A value
that is not a number is kept as text and the row flagged; other formats
are listed in `originals/parse_log.csv`. The download takes about 2
hours; run it in a terminal with `caffeinate -i`. It resumes by skipping
every id already in `originals/index.csv`, and `--check` says whether the
request limit still covers the list, sending nothing.

### Matching against Lunaris (D6)

D6 matches every record that goes to filter 2 against the Lunaris
harvest, by DOI (in the id or seriesId), then UUID (in the id, seriesId
or webUrl), then the same normalised title of at least 25 characters.
`match_type` is the first that found anything. A title match is only
reported; it never skips filter 2.

A record **reuses Lunaris** (rule approved by Lucia on 2026-11-20) only
when it matches by DOI or UUID **and** its title is similar enough to the
Lunaris record's: `title_similarity` (difflib's ratio, 0 to 1, after
lower case, a trailing language tag such as "@en" dropped, punctuation
made spaces) is 0.9 or more. Title matches are left out of the score,
since a title match always has the same title and would hide a wrong DOI
match. On the 2026-11-18 harvest 25,089 records reuse Lunaris; the
records matched by DOI or UUID with less similar titles (mostly French
titles, Dryad's "Data from:" prefix, and revised versions under the same
DOI) go through filter 2 themselves. Filter 3 then keeps such a record if
either its own answer or its Lunaris copy's says yes (D8d, 6
disagreements). D6 reads the current Lunaris build, so it has to run
again after a new Lunaris harvest too.

### Folder names and fixed counts written into the code

A new harvest needs each of these changed. The ones marked **stops** make
the script stop when the count differs.

| File | What is written in | What it stands for |
|---|---|---|
| `classify_multibox_records.py` (D4) | `HARVEST = harvest_2026_11_18`; `BC_BOUNDARY` in `~/Desktop/BCBN/Results/` | The harvest folder almost every DataONE script (and `build_api_datasets.py`) reads, through this constant; the default BC outline of D4, D5 and D8. |
| `fetch_multibox_documents.py` (D3) | `harvest_2026_11_18` (no option); `REQUEST_LIMIT = 5400`, at most 20 404s | The harvest folder; the request rules. |
| `harvest_dataone.py` (D1) | `REQUEST_LIMIT = 200` | Requests per harvest folder. |
| `mark_versions.py` (D2) | `harvest_2026_11_18` (default `--harvest`) | The harvest folder. |
| `build_dataone_groups.py` (D5) | `LAST_REPORT`, the group counts of the 2026-11-18 report | Printed beside the new counts; stops nothing. |
| `match_lunaris.py` (D6) | Lunaris `harvest_2026_10_20` and `filter3_final_union` | The current Lunaris build. |
| `prepare_filter2_input.py` (D7a) | 248,983 records selected (**stops**), 200 test records (**stops**); `dataone_harvest_2026_11_18`; `dataone_label_set_2026-11-19` | The full run's selection before the no-text records are left out; the first label set. |
| `build_filter2_union.py` (D7c) | 248,306 records per full run, 260 cut prompts, 25,089 reusing Lunaris, 677 with no text, 274,072 going to filter 2 (all **stop**); a 16,384-token context only; the run folders `fir_dataone_harvest_2026_11_18`, `fir_dataone_cut_rerun_2026_11_23`, `fir_dataone_test200` | The 2026-11-18 harvest and its runs. |
| `prepare_cut_rerun.py` | 260 records (**stops**); `dataone_cut_rerun_2026_11_23` | The one-off rerun. |
| `filter2_common.py` | `fir_dataone_test200` (and its 35b twin) | The test runs D7c reads. |
| `build_filter3_rules.py` (D8a) | The three label sets: `dataone_label_set_2026-11-19`, `dataone_bc_label_set_2026-11-23` and `_strict` | The labels scored in the report. The kept count is read from filter 2's result, not written in. |
| `prepare_filter3_input.py` (D8b) | 70,521 records going to the model (**stops**) | The llm route of the current build. |
| `build_filter3_final.py` (D8d) | 6 Lunaris disagreements (**stops**); `dataone_needs_llm_qwen3.6-35b-a3b_nofa`; `dataone_filter3_final_2026-11-24` and `dataone_filter3_test_2026-11-23` in Results | The current build's geography run and results. |
| `export_dataone_datasets.py` (D9) | `dataone_needs_llm_qwen3.6-35b-a3b_nofa`; the BC outline in `frontend/src/geo/` | The run D9 reads its place names from. |
| `dataone_node_list.py` | 2026-11-30 | The saved node list's name. |
| `../build_api_datasets.py` | DataONE `harvest_2026_11_18` and Lunaris `harvest_2026_10_20` | The harvest dates in `datasets_info.json`, read from the folder names. |

### Other traps

- **D7c will stop on a new harvest.** It requires exactly 260 prompts cut
  by Ollama in the full runs. A new run records a cut prompt as a
  `context_full` error and asks it again, so there will be no cut answers
  and the count will be 0: the code has to be changed before D7c can run
  on a new harvest.
- **The label sets are needed.** D7a stops unless it finds the 200-record
  first label set in Results; D8a, D8b and D8d read the three label sets
  (`lucia_labels_final_and_comparison.csv`, `claude_bc_labels_first50.csv`,
  `claude_bc_labels_strict50.csv`). Whether a new harvest needs new label
  sets is not decided in the code.
- **Two copies of the BC boundary.** D4, D5, D8a, D8b and D8d default to
  `~/Desktop/BCBN/Results/bc_boundary_gbif.wkt`; D9 uses
  `frontend/src/geo/bc_boundary_gbif.wkt`. They were identical on
  2026-12-16. Use `frontend/src/geo/bc_boundary_gbif.wkt` (give it with
  `--bc-boundary`).
- **DataONE's filter order is the simple one.** Both filter 2 models run
  first, their union is built (D7c), and then filter 3 runs once (D8).
  Lunaris did it in a historical order (filter 3 on one model first, the
  second model merged in later, its L8); for a new harvest, DataONE's
  order is the simpler one to follow.
- **The Fir steps use the Lunaris scripts unchanged.** D7b runs L3b with
  the run folders from D7a (their `run.json` names the v6_dataone
  variant); D8c runs L6b with `dataone_needs_llm` (its `input.json` names
  the dataone variant). See [../lunaris/README.md](../lunaris/README.md)
  and `../lunaris/llm/fir/README.md`.
- **Outputs are not written over by accident.** Almost every step stops
  if its output is already there, unless `--replace`; D7a and D8b remove
  a folder only if it has never been run.
- **The last step writes to `data/api_build/`.** `build_api_datasets.py`
  writes its three files there, not to `data/api/`. They are copied by
  hand to `data/api/`, where the API reads them.

---

The monthly routine, in order with the exact commands, will be in
`docs/monthly-update.md` (coming), and the step-by-step guide for a new
harvest in `docs/datasets-refresh.md` (coming). This guide does not repeat
them. The Fir details are in
[../lunaris/llm/fir/README.md](../lunaris/llm/fir/README.md): a dated
working log of the runs so far, tied to one person's account on Fir, not
a general guide.
