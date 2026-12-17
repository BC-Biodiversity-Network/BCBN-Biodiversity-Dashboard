# BCBN Biodiversity Dashboard - BC occurrence data

Data pipeline behind the BC Biodiversity Network (BCBN) dashboard. It takes
[GBIF](https://www.gbif.org/) occurrence records and produces a clean,
British-Columbia-only dataset for the dashboard to read.

The source is the GBIF cloud snapshot on AWS S3 (`gbif-open-data-us-east-1`),
which GBIF republishes monthly. Everything is queried with DuckDB reading
parquet directly - no database server, no full-archive download.

For the website itself (the front end), see [frontend/README.md](frontend/README.md).
For the data service and the scripts behind it (the back end), see [backend/README.md](backend/README.md).

## Running the website locally

These steps start the website on your own computer from a fresh clone: the
species API in one terminal and the map in another.

### Requirements

- Python 3.11 or newer, because the pinned version of starlette (in
  `backend/requirements-api.txt`) needs 3.11. macOS's built-in
  `/usr/bin/python3` is 3.9 and fails; install a newer one (for example
  `brew install python@3.12`).
- Node 20.19+ or 22.12+ (needed by Vite 8), with npm.
- Internet access while using the site: the basemap (OpenFreeMap) and the
  species photos load from the web, and the API asks Native Land Digital
  for the "Indigenous territories (Native Land)" layer when it is switched
  on.

### 1. Clone the repo

```
git clone git@github.com:BC-Biodiversity-Network/BCBN-Biodiversity-Dashboard.git BCBN-Dashboard
cd BCBN-Dashboard
```

### 2. Add the data files

The API reads eight data files, and three optional reserve files, that are
not in git (`data/` and `*.parquet` are ignored). Ask Lucia for a zip of
them (about 52 MB). The folder they go in does not exist in a fresh clone,
so create it first:

```
mkdir -p backend/data/api
```

Then put the files in `backend/data/api/`. (If your ssh key is on the VM,
you can instead copy the live files with the one-line command in "First
time on a new computer", [deploy/README.md](deploy/README.md).) The whole folder is about 52 MB,
and it is the only part of `backend/data/` the site needs: the rest of
`backend/data/` (several GB) is pipeline work and is not read by the API.

The eight required files. The API checks at start-up that every one is
there and has the columns it reads; if any is missing or wrong, it refuses
to start and lists every problem.

| File | Size | Where it comes from |
| --- | --- | --- |
| `species_hex.parquet` | 37 MB | `build_species_tables.py`, on the server in `~/bcbn/data/gbif_tables/species_merged/` |
| `species_card_gbif.parquet` | 3.6 MB | `build_species_tables.py`, same folder |
| `datasets.parquet` | 9.9 MB | `backend/pipeline/build_api_datasets.py`, run on the Mac: the Lunaris and DataONE datasets merged (from `data/lunaris_export/` and the DataONE export), written to `backend/data/api_build/` and copied here (see "[DataONE datasets in the API](backend/api/README.md#dataone-datasets-in-the-api)") |
| `bcsee_status_by_gbif_species.parquet` | 1.2 MB | `build_bcsee_status_display.py --key-merge` (see [backend/pipeline/bcsee/README.md](backend/pipeline/bcsee/README.md)) |
| `dataset_species_links.parquet` | 600 KB | `backend/pipeline/build_api_datasets.py`, same folder: the Lunaris links (`export_dataset_species_links.py`) and the DataONE ones merged; the links between datasets and species |
| `datasets_info.json` | 1 KB | `backend/pipeline/build_api_datasets.py`, same folder: each catalogue's harvest date and dataset count |
| `dataset_source_checks.parquet` | 110 KB | `backend/pipeline/lunaris/export_dataset_source_checks.py`; what the November 2026 source check found for each dataset (access and licences) |
| `download_info.json` | 12 KB | `build_dwca_tables.py`, on the server in `~/bcbn/data/gbif_tables/`; the GBIF download DOI to cite |

The three optional reserve files, from
`backend/pipeline/reserves/build_reserves.py`, about 1.2 MB together. They
go together: if any of them is missing or not what the API expects, the API
still starts, but with the reserve layer and the reserve reminders off, and
it logs one warning saying why (see "[The reserve layer and reminder](backend/api/README.md#the-reserve-layer-and-reminder)").

| File | Size |
| --- | --- |
| `reserves_outlines.geojson` | 1.1 MB |
| `reserve_cells.parquet` | 74 KB |
| `reserves_info.json` | 1 KB |

The map's hexagon files (`frontend/public/data/bc_hex_r4.csv.gz` to
`bc_hex_r7.csv.gz`) are in git, so there is nothing to copy for them.

### 3. Start the API (terminal 1)

From the top of the repo:

```
python3.12 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
cd backend
../.venv/bin/python -m uvicorn api.main:app --reload --port 8000
```

Any Python 3.11 or newer works in place of `python3.12` (the pinned starlette
needs 3.11). For development, install `backend/requirements-dev.txt` as above:
it is the API's list (`backend/requirements-api.txt`) plus pytest and httpx,
which the back-end tests and `deploy/deploy.sh` need. The server itself only
needs `requirements-api.txt`. The first two lines
are only needed once. The API must be started from `backend/`. `--reload`
restarts it when a file changes, so it can be left out if you are not editing
the code.

To check it, open `http://127.0.0.1:8000/api/meta`. It should return JSON
with the species and record totals (38,991 species with the October 2026
data). If a data file is missing or has the wrong columns, the API does not
start and lists every problem.

### 4. Start the front end (terminal 2)

```
cd BCBN-Dashboard/frontend
npm ci
npm run dev
```

Then open `http://localhost:5173`, which shows the home page; the map is
`http://localhost:5173/?view=map` (see "The home page and the site's
addresses" below). `npm ci` installs exactly the versions in
`package-lock.json`; it is only needed the first time and after the lock file
changes. The overview map works without the API, but species search, the
species cards and the year filter need it, and say so if they cannot reach it.

### Settings

All are optional environment variables:

- `BCBN_API_DEV_URL`: where `npm run dev` sends every request for `/api`
  (`frontend/vite.config.js`). The default is `http://127.0.0.1:8000`. If the
  API runs on another port, start the front end with, for example,
  `BCBN_API_DEV_URL=http://127.0.0.1:8001 npm run dev`.
- `BCBN_API_DATA_DIR`: the folder with the data files (the eight required
  ones and the optional reserve files; see "2. Add the data files"), if not
  `backend/data/api/`. Set it when starting the API, for example
  `BCBN_API_DATA_DIR=~/bcbn-data ../.venv/bin/python -m uvicorn api.main:app --port 8000`.
- `BCBN_SENSITIVE_MAX_RES`: leave it unset. It is reserved for coarsening
  sensitive species' locations, which is not implemented: which species, how
  coarse, and what happens to the card's extent box and photo link are not
  decided yet. Any value stops the API at start-up with a message saying so,
  so nobody thinks species are protected when they are not. `/api/meta`
  reports it (always null for now).
- `BCBN_DUCKDB_MEMORY_LIMIT`: the most memory DuckDB may use, as a number and
  a unit, for example `4GB`, `1.5GB`, `500MB` or `2GiB` (KB, MB, GB, TB count
  in 1000s; KiB, MiB, GiB, TiB in 1024s). The default is `2GB`; without a
  limit DuckDB would take up to 80% of the machine's memory. It must be at
  least `100MB`, below which the API cannot load its data. Anything else
  (`2`, `-1GB`, `lots`) stops the API at start-up with a message saying so.
- `BCBN_DUCKDB_THREADS`: how many threads DuckDB may use, a whole number of 1
  or more. The default is `2`; without it DuckDB would use one per CPU core.
  More threads make the big requests faster (on the Mac, a large area search
  took about 1.1 s with 2 threads, 0.8 s with 4 and 0.6 s with 8) and use
  more memory. Anything else stops the API at start-up.

- `NATIVE_LAND_API_KEY`: the key for Native Land Digital's API, which the
  map's "Indigenous territories (Native Land)" layer needs (see "[The Native
  Land territory layer](backend/api/README.md#the-native-land-territory-layer)"). It stays on the server: it is never in the
  website, never logged and never sent back. Without it the API starts as
  usual and the layer's switch says "The Native Land layer could not be
  loaded." when turned on. For local development, set it in the terminal
  where you start the API, before starting it:

  ```
  read -rs NATIVE_LAND_API_KEY     # paste the key, press Enter (nothing shows)
  export NATIVE_LAND_API_KEY
  cd backend
  ../.venv/bin/python -m uvicorn api.main:app --reload --port 8000
  ```

  (`export NATIVE_LAND_API_KEY=...` works too, but leaves the key in the
  shell's history.) An API that is already running does not see a key set
  later, even with `--reload`: stop it (Ctrl+C) and start it again from
  that terminal. On the live site the key is in a file on the VM; see
  "Deploying to the live site".

The API logs the two DuckDB limits once when it starts, for example
`DuckDB limits: memory_limit 2GB (DuckDB shows 1.8 GiB), threads 2`. DuckDB
shows 2GB as 1.8 GiB because a GB is 1000³ bytes and a GiB 1024³.

### Common problems

- The API stops with `TypeError: unsupported operand type(s) for |`: the
  venv was made with Python 3.9. Delete `.venv` and make it again with Python
  3.11 or newer (the pinned starlette needs 3.11).
- `npm ci` warns about install scripts for `fsevents`. This is harmless.
- On Windows the venv paths are `.venv\Scripts\python` and
  `.venv\Scripts\pip` instead of `.venv/bin/...`, so from `backend\` the API
  starts with `..\.venv\Scripts\python -m uvicorn api.main:app --reload --port 8000`.
  (These steps have not been tested on Windows.)

## Deploying to the live site

Run `./deploy/deploy.sh --dry-run` from the top of the repo, then `./deploy/deploy.sh`; see [deploy/README.md](deploy/README.md) (the manual steps in the deploy guide are the fallback).

### The Native Land key on the VM

The "Indigenous territories (Native Land)" layer needs Native Land
Digital's API key on the server. It is kept in a file only root can read,
`/etc/bcbn/native-land.env`, which the `bcbn-api` service reads when it
starts (systemd reads the file as root, before the API starts). It is never
in git, never in the website and never sent by `deploy.sh`. Do this once,
on the VM (nothing here has been run on it yet):

```
ssh ubuntu@199.241.167.109

# 1. The key file: an empty file owned by root, readable by root only (600).
sudo mkdir -p /etc/bcbn
sudo install -m 600 -o root -g root /dev/null /etc/bcbn/native-land.env

# 2. Put the key in it. This opens an editor (nano on Ubuntu); type one line,
#    NATIVE_LAND_API_KEY=<the key>   (no quotes, no spaces, no "export"),
#    then save (Ctrl+O, Enter) and quit (Ctrl+X).
sudoedit /etc/bcbn/native-land.env

# 3. Tell the bcbn-api service to read it, in a drop-in file of its own,
#    so the service file itself is not changed.
sudo mkdir -p /etc/systemd/system/bcbn-api.service.d
printf '[Service]\nEnvironmentFile=/etc/bcbn/native-land.env\n' | sudo tee /etc/systemd/system/bcbn-api.service.d/native-land.conf
sudo systemctl daemon-reload

# 4. Restart the API so it reads the key, and check.
sudo systemctl restart bcbn-api
sudo ls -l /etc/bcbn/native-land.env          # -rw------- 1 root root ...
systemctl show bcbn-api -p EnvironmentFiles     # names the file (not the key)
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/api/native-land/territories
```

The last line should print `200`. `503` means the API did not get the key
(check steps 2 and 3, then restart); `502` means it has the key but Native
Land refused it or did not answer (check the key, or try again later). To
change the key later, repeat step 2 and the restart. Never `cat` the file
or put the key in a command line, where it would stay in the shell's
history.

## The three-layer pipeline

This old way of building the data (from GBIF's cloud snapshot, no longer used) is now in [backend/pipeline/gbif/README.md](backend/pipeline/gbif/README.md), section 6.

## Building from a GBIF Darwin Core Archive download

How the GBIF steps build the data from a GBIF download is now in [backend/pipeline/gbif/README.md](backend/pipeline/gbif/README.md).

## BCSEE statuses on the species cards

How the BCSEE statuses on the species cards are built is now in [backend/pipeline/bcsee/README.md](backend/pipeline/bcsee/README.md).

## Validation

The checks of the old snapshot-based data are now in [backend/pipeline/gbif/README.md](backend/pipeline/gbif/README.md), section 6 ("Validation of the old way").

## Layout

The Python moved under `backend/` in September 2026. **Run the pipeline
scripts from inside `backend/`, not from the repo root.** Several of them take
default paths like `data/...` that are relative to the working directory, so
running them from anywhere else quietly writes to the wrong place.

| Folder | Contents |
| --- | --- |
| `backend/pipeline/` | The production pipeline, one folder per data source (below). These are what runs to produce the dashboard's data. Run them from `backend/`, e.g. `python pipeline/gbif/build_dwca_tables.py`. A script that needs another folder's code adds that folder to its import path itself. |
| `backend/pipeline/gbif/` | GBIF occurrence data. `request_gbif_download.py` requests a GBIF Darwin Core Archive download inside `bc_boundary_gbif.wkt` and downloads the zip. `build_dwca_tables.py` builds the occurrence, media, dataset and species image tables from that download, using the filter in `build_bc_clean.py` (see [backend/pipeline/gbif/README.md](backend/pipeline/gbif/README.md)); the species image is picked by `build_species_image.py`, which it calls and which can also run on its own from those tables. `make_species_key_merge.py` decides which duplicate species keys to merge, `build_species_tables.py` builds `species_hex` and the species cards with that merge applied, and `build_hex_aggregates.py` builds the map's hexagon tables from `species_hex`. `build_species_summary.py` (Layer 3) builds the species summary from `bc_occurrence.parquet`. `build_bc_clean.py` (Layer 2) still holds the filter and the boundary code that `build_dwca_tables.py` and `make_gbif_boundary.py` import. `make_gbif_boundary.py` writes BC's boundary as `bc_boundary_gbif.wkt`, a small polygon (266 points) to paste into a GBIF download filter: it takes the same ABMS boundary as `build_bc_clean.py`, pushes it out 2 km and simplifies it, so it still covers all of BC (about 1.2% extra area along the edges, which `build_bc_clean.py` clips away), and writes the points counter-clockwise. `request_gbif_download.py` imports its checklist key from `../bcsee/match_bcsee_gbif.py`. |
| `backend/pipeline/gbif/legacy/` | `download_bc_raw.py` (Layer 1), which copied BC's bounding box out of GBIF's S3 snapshot. Replaced by `request_gbif_download.py` and no longer used; kept until the Darwin Core Archive path has fully replaced it. |
| `backend/pipeline/bcsee/` | The BC Species and Ecosystems Explorer (BCSEE). `pull_bcsee.py` downloads the province's "Summary Export All" copy of the BCSEE list and writes `bcsee_status.parquet`, the current conservation status of every species and ecological community; `match_bcsee_gbif.py` matches every BCSEE species name to its GBIF species key using GBIF's name matching service and writes `bcsee_gbif_match.parquet`. It needs `bcsee_status.parquet` from `pull_bcsee.py` first, and its rows should be joined to GBIF observations only where `join_ok` is true; `build_bcsee_status_display.py` gathers every BCSEE entry that points to the same GBIF species (with a Red, Blue, Yellow or Exotic status, or in BCSEE without one) into `bcsee_status_by_gbif_species.parquet` (plus a CSV copy), one row per GBIF species with a list of status entries for the front end. It needs `bcsee_gbif_match.parquet` from `match_bcsee_gbif.py` first, applies the hand-checked keys in `bcsee_gbif_overrides.csv` (next to the script; the run stops if it is missing, unless given `--no-overrides`, and stops if a key is not a species key of `species_card_gbif.parquet`), adds the BCSEE entries listed in `bcsee_extra_keys.csv` (next to the script) to their extra keys, and with `--key-merge` moves statuses from merged-away species keys to the kept key (see [backend/pipeline/bcsee/README.md](backend/pipeline/bcsee/README.md)); `build_bcsee_history.py` turns BCSEE's yearly archives on the BC Data Catalogue into `bcsee_history.parquet`, one row per species or community per year from 2011. |
| `backend/pipeline/lunaris/` | Lunaris dataset metadata. `lunaris_harvest_only.py` harvests dataset metadata over OAI-PMH, `lunaris_keywords.py` is the finalized biodiversity keyword filter, `build_lunaris_candidates.py` applies it to the harvest, and `build_lunaris_taxa.py` adds the taxon columns (both described in [backend/pipeline/lunaris/README.md](backend/pipeline/lunaris/README.md#the-lunaris-keyword-filter), section 6). |
| `backend/api/` | The species search API the front end calls (see "[Running the species API](backend/api/README.md#running-the-species-api)"). `settings.py` reads the data folder and the (not yet implemented) sensitive-species setting from environment variables, `db.py` checks and opens the data files with DuckDB, `species.py` builds the species card, `search.py` runs species search (`rank_search.py` the ranks), `hexes.py` builds the species map, `overview.py` the overview map, `cells.py` a hexagon's species, `ranks.py` the rank card and map, `species_list.py` the filters, order and pages of those species lists, `sensitive.py` says which species they hide, `datasets.py` lists and shows the Lunaris datasets, `area.py` runs the area search (the species in the hexagons under a box), `reserves.py` serves the reserve outlines and names the reserves chosen hexagons touch, `export.py` makes the CSV downloads of the Datasets list and the species lists (an area's included), `gbif_links.py` builds the hexagon's GBIF search link exactly as `frontend/src/gbifLinks.js` does, `images.py` decides whether an image can be shown with full credit, and `main.py` is the FastAPI app. |
| `backend/shared/` | Code used by both the API and the pipeline. `image_credit.py` is the one definition of when a species image can be shown (image URL, link to the original, creator, readable licence), in Python for the API and as SQL for `build_species_image.py`. |
| `backend/tests/` | Tests for the API, `shared/`, and the pipeline steps behind the species cards (`build_bcsee_status_display.py`, `build_species_image.py`). `conftest.py` writes a tiny copy of the API's data files, so the tests never need the real data. `frontend_node.py` runs pieces of the front end's own JavaScript with node (with Vite's `?raw` imports working), so tests can check the API and the front end agree (GBIF links, the hexagons under a box); those tests are skipped without node or the front end's packages. |
| `backend/tools/` | Small helper scripts. `list_gbif_columns.py` prints a snapshot's column names and types straight from the parquet schema on S3 (schema only, no scan). `read_parquet.py` dumps a parquet file to CSV for eyeballing. |
| `backend/exploration/` | Analysis and validation, not part of the product build. `gbif_bc_filtered.py` counts what survives the filters straight from S3; `gbif_bc_drops.py` is its diagnostic companion, attributing drops to each individual filter (note: those per-filter counts overlap and must not be summed). |
| `backend/exploration/lunaris/` | Tuning and validation for the Lunaris keyword filter, not part of the product build. All of these import `backend/pipeline/lunaris/lunaris_keywords.py`. `lunaris_check_false_positives.py` is the evidence check to run before changing the filter; `lunaris_analyze.py` reports word frequencies and kept/dropped counts; `lunaris_check_missed.py` looks for biodiversity datasets the filter drops; `lunaris_sample_for_review.py` draws a mixed sample to hand-review and `lunaris_semantic_review.py` scores that sample's labels against the filter. |
| `backend/exploration/llm/` | The trial that measures the keyword filter against a model, not part of the product build. Its scoring (`score_trial.py` with `decide()`, `score_table.py`), the scope rules and the reviewed test set are used by the update, so they are in `backend/pipeline/lunaris/llm/` (moved on 2026-12-16). `build_test_set.py` draws the labelling sample, `fix_stratum.py` repairs the labelled sheet, `test_key.py` checks the API key, `run_trial.py` runs the model and caches its answers, `check_stability.py` tests reproducibility and `cost_estimate.py` projects the cost of a full pass (described below). |
| `backend/exploration/bcdc/` | Survey of the BC Data Catalogue, not part of the product build. `survey_bcdc.py` downloads the whole BC Data Catalogue once and sorts every package by licence and by whether it has anything to download. |
| `backend/exploration/bcsee/` | Finding the BCSEE and Conservation Data Centre sources, not part of the product build. `find_cdc.py` finds Conservation Data Centre and BCSEE packages in that cached catalogue; `probe_bcsee.py` is an earlier keyword search of the live catalogue for BCSEE packages. |
| `backend/exploration/images/` | Checking the species card images, not part of the product build. `count_passing_images.py` (read-only, runs on the server's DuckDB 0.10.3) counts how many species would have a card photo if the image were picked only among images with a URL, a link to the original, a creator and a readable licence, what a rights-holder or GBIF-record-page fallback would add, and where the species with only failing images get their images from. |
| `backend/exploration/archive/` | Superseded early attempts, kept for history: `gbif_bc_boundingBox.py` (bounding box only, the first feasibility check) and `gbif_bc_polygon.py` (first exact-polygon version). Not maintained - read them for context, don't run them. |

## The Lunaris keyword filter

Moved to [backend/pipeline/lunaris/README.md](backend/pipeline/lunaris/README.md#the-lunaris-keyword-filter), section 6 ("History: earlier approaches, kept for the record").

## The Lunaris taxon extraction

Moved to [backend/pipeline/lunaris/README.md](backend/pipeline/lunaris/README.md#the-lunaris-taxon-extraction), section 6 ("History: earlier approaches, kept for the record").

### The common-name map

Moved to [backend/pipeline/lunaris/README.md](backend/pipeline/lunaris/README.md#the-common-name-map), section 6 ("History: earlier approaches, kept for the record").

### How far the common-name tier has been checked

Moved to [backend/pipeline/lunaris/README.md](backend/pipeline/lunaris/README.md#how-far-the-common-name-tier-has-been-checked), section 6 ("History: earlier approaches, kept for the record").

## The LLM check on the keyword filter

Moved to [backend/pipeline/lunaris/README.md](backend/pipeline/lunaris/README.md#the-llm-check-on-the-keyword-filter), section 6 ("History: earlier approaches, kept for the record").

## Running environment

The server (mank03), its DuckDB version and the Python packages the pipeline needs are now in [backend/pipeline/gbif/README.md](backend/pipeline/gbif/README.md), section 5.

## Data files

**Data lives outside git.** The parquet products are tens of millions of rows
and are regenerated by the pipeline, so `data/` and `*.parquet` are
gitignored. On the server (mank03) they live under `~/bcbn/data/`. Never commit them.
The Layer-3 species summary CSV is the exception - it's small enough to share.

The Lunaris products follow the same rule: `lunaris_full_harvest.parquet`,
`lunaris_biodiv_candidates.parquet`, `lunaris_taxa.parquet` and the 17 MB
`lunaris_no_taxon.csv` are all regenerated and stay out of git.
`lunaris_common_name_map.csv` is 330 KB, so it can be shared the same way the
species summary is.
