# BCBN Biodiversity Dashboard

## What this is

The code behind the BC Biodiversity Network (BCBN) dashboard,
<https://dashboard.bcbiodiversitynetwork.ca>: a map of where species have been
recorded in British Columbia, a card for each species, and a page of research
datasets. Records: a GBIF Darwin Core Archive download for BC. Statuses: BC's
Species and Ecosystems Explorer (BCSEE). Datasets: the Lunaris and DataONE
catalogues. Reserve outlines: Natural Resources Canada. Indigenous territories:
Native Land Digital's API, asked on each request and never stored. The API is
FastAPI with DuckDB; the website is a React front end built with Vite.

## Where to read next

Start with the two guides at the top of the table.

| Guide | What it is for |
| --- | --- |
| [backend/README.md](backend/README.md) | Start here for the back end: the API, the pipeline folders, settings, the data files the API reads, and the tests. |
| [frontend/README.md](frontend/README.md) | Start here for the website: its folders, everyday commands, changing words on the site, and finding the file for a feature. |
| [backend/api/README.md](backend/api/README.md) | Detailed notes on the API: each endpoint, its rules and its measurements. |
| [frontend/NOTES.md](frontend/NOTES.md) | Detailed notes on each feature of the website. |
| [frontend/src/geo/README.md](frontend/src/geo/README.md) | BC's outline file, `bc_boundary_gbif.wkt`: what uses it, where it comes from, and what to do if it changes. |
| [backend/pipeline/gbif/README.md](backend/pipeline/gbif/README.md) | The GBIF steps, 1 to 7 of the monthly update, run on the server mank03. |
| [backend/pipeline/bcsee/README.md](backend/pipeline/bcsee/README.md) | The BC status steps, 8 to 10 of the monthly update, run after the GBIF steps. |
| [backend/pipeline/lunaris/README.md](backend/pipeline/lunaris/README.md) | The Lunaris dataset steps, L1 to L11, and the history of earlier approaches. |
| [backend/pipeline/lunaris/llm/fir/README.md](backend/pipeline/lunaris/llm/fir/README.md) | How to run the Lunaris LLM steps on the Alliance cluster Fir. |
| [backend/pipeline/lunaris/llm/scope_criteria.md](backend/pipeline/lunaris/llm/scope_criteria.md) | The rules for what counts as biodiversity data, which `decide()` in `score_trial.py` applies. |
| [backend/pipeline/dataone/README.md](backend/pipeline/dataone/README.md) | The DataONE dataset steps, D1 to D10. |
| [datasets-refresh/README.md](datasets-refresh/README.md) | The step-by-step guide to a datasets refresh: new harvests of Lunaris and DataONE, both LLM filters on Fir, the hand checks, the source check, the export and the links. Not monthly. |
| [review-later/README.md](review-later/README.md) | Every list a person still has to go through by hand when there is time. None of it is urgent. |
| [backend/exploration/README.md](backend/exploration/README.md) | What each exploration script was for. No update step runs or reads them. |
| [backend/exploration/llm/test_set_to_label_guide.md](backend/exploration/llm/test_set_to_label_guide.md) | How the labelling sheet of the first LLM test set was filled in. Kept as a record. |
| [deploy/README.md](deploy/README.md) | Putting `main` on the live site with `deploy.sh`, setting up a new computer, and rolling back. |

## Folders at a glance

| Folder | What is in it | Guide |
| --- | --- | --- |
| `frontend/` | The website. | [frontend/README.md](frontend/README.md) |
| `backend/` | The API, the pipeline that builds its data files, the tests, and the exploration scripts. | [backend/README.md](backend/README.md) |
| `deploy/` | `deploy.sh`, which puts the site live, and its tests. | [deploy/README.md](deploy/README.md) |
| `tools/` | `make_bc_hexagons_svg.mjs`, which draws the home page's picture of BC in hexagons (`frontend/src/bc-hexagons.svg`). | [frontend/NOTES.md](frontend/NOTES.md#the-home-page-and-the-sites-addresses) |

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
`http://localhost:5173/?view=map` (see "[The home page and the site's
addresses](frontend/NOTES.md#the-home-page-and-the-sites-addresses)" in `frontend/NOTES.md`). `npm ci` installs exactly the versions in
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
on the VM:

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

## Data files

**Data lives outside git.** The parquet products are tens of millions of rows
and are regenerated by the pipeline, so `data/` and `*.parquet` are
gitignored. On the server (mank03) they live under `~/bcbn/data/`. Never commit them.
The Layer-3 species summary CSV is the exception - it's small enough to share.

The Lunaris products follow the same rule. The harvest is in
`backend/data/lunaris/harvest_2026_10_20/` (`lunaris_full_harvest.parquet` and
`lunaris_raw_xml.parquet`) and the export in `backend/data/lunaris_export/`
(`lunaris_datasets.parquet` and `dataset_species_links.parquet`); `HARVEST_DIR`
and `EXPORT_DIR` in `backend/pipeline/lunaris/lunaris_settings.py` name these
folders. The old keyword filter's files, `lunaris_biodiv_candidates.parquet`,
`lunaris_taxa.parquet` and the 17 MB `lunaris_no_taxon.csv`, are in
`backend/data/`, and no update step reads them. `lunaris_common_name_map.csv`,
also in `backend/data/`, is 330 KB, so it can be shared the same way the
species summary is. The DataONE harvest and export are in
`backend/data/dataone/`, named in `backend/pipeline/dataone/dataone_settings.py`.

## Updating the data

Every month, on the server mank03: the GBIF steps 1 to 7, then the BC status
steps 8 to 10 (one command: `backend/pipeline/monthly_gbif_bcsee.py`). Then,
on the Mac: the dataset to species links (Lunaris L11, DataONE D10) and
`backend/pipeline/build_api_datasets.py`, run against the new site files and
installed into `backend/data/api/` by one command,
`backend/pipeline/monthly_dataset_links.py`. Then deploy with `--with-data`
([deploy/README.md](deploy/README.md)). A new dataset
harvest (Lunaris or DataONE) is a separate job, done by hand; how often is not
decided yet. Its step-by-step guide is
[datasets-refresh/README.md](datasets-refresh/README.md). When to run each step: the opening lines of the
[gbif](backend/pipeline/gbif/README.md) and [bcsee](backend/pipeline/bcsee/README.md)
guides, section 0 of the [lunaris](backend/pipeline/lunaris/README.md#0-two-kinds-of-update)
and [dataone](backend/pipeline/dataone/README.md#0-two-kinds-of-update) guides,
and each script's "When to run" line. The step-by-step guide to the monthly
update is [monthly-update/README.md](monthly-update/README.md) (Part 1, the server
steps; Part 2, the dataset links on the laptop; Part 3, the deploy).
