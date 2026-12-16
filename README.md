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
| `datasets.parquet` | 9.9 MB | `backend/pipeline/build_api_datasets.py`, run on the Mac: the Lunaris and DataONE datasets merged (from `data/lunaris_export/` and the DataONE export), written to `backend/data/api_build/` and copied here (see "DataONE datasets in the API") |
| `bcsee_status_by_gbif_species.parquet` | 1.2 MB | `build_bcsee_status_display.py --key-merge` (see "BCSEE statuses on the species cards") |
| `dataset_species_links.parquet` | 600 KB | `backend/pipeline/build_api_datasets.py`, same folder: the Lunaris links (`export_dataset_species_links.py`) and the DataONE ones merged; the links between datasets and species |
| `datasets_info.json` | 1 KB | `backend/pipeline/build_api_datasets.py`, same folder: each catalogue's harvest date and dataset count |
| `dataset_source_checks.parquet` | 110 KB | `backend/pipeline/lunaris/export_dataset_source_checks.py`; what the November 2026 source check found for each dataset (access and licences) |
| `download_info.json` | 12 KB | `build_dwca_tables.py`, on the server in `~/bcbn/data/gbif_tables/`; the GBIF download DOI to cite |

The three optional reserve files, from
`backend/pipeline/reserves/build_reserves.py`, about 1.2 MB together. They
go together: if any of them is missing or not what the API expects, the API
still starts, but with the reserve layer and the reserve reminders off, and
it logs one warning saying why (see "The reserve layer and reminder").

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
  map's "Indigenous territories (Native Land)" layer needs (see "The Native
  Land territory layer"). It stays on the server: it is never in the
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

The pipeline is split by layer so the expensive step (downloading), the step
whose rules keep changing (filtering), and the summaries built on top of it
are independent of each other.

```
GBIF S3 snapshot -> bc_raw.parquet -> bc_clean.parquet -> bc_species_summary.csv
                       (Layer 1)        (Layer 2)              (Layer 3)
```

**Layer 1 - `backend/pipeline/gbif/legacy/download_bc_raw.py` -> `bc_raw.parquet`**
Downloads the raw BC slice of a GBIF snapshot to a local parquet file.
It clips to BC's *bounding box* only - a cheap lon/lat range check that lets
DuckDB skip most of the world using parquet row-group statistics. The box is
deliberately a bit larger than BC (it catches corners of WA/AK/AB), no
quality filters are applied, and all 50 columns are kept. The point is a
wide, unfiltered local copy, so later steps never have to re-download.

```
cd backend
python pipeline/gbif/legacy/download_bc_raw.py --snapshot 2026-08-01 --out ~/bcbn/data/bc_raw.parquet
```

**Layer 2 - `backend/pipeline/gbif/build_bc_clean.py` -> `bc_clean.parquet`**
Turns the raw slice into the clean product the dashboard consumes. It fetches
BC's official legal boundary (ABMS, marine-inclusive, so coastal records are
kept) from the BC Geographic Warehouse, clips the raw data from the bounding
box down to that *exact polygon* with `ST_Contains`, then applies Evan's
quality filters: keep `PRESENT` only, drop fossil and living specimens,
require a species-level ID and coordinates, and drop anything GBIF flagged
with one of 12 coordinate-quality issues.

```
cd backend
python pipeline/gbif/build_bc_clean.py --raw ~/bcbn/data/bc_raw.parquet --out ~/bcbn/data/bc_clean.parquet
```

**Layer 3 - `backend/pipeline/gbif/build_species_summary.py` -> `bc_species_summary.csv`**
Groups the occurrence records by species to give a per-species BC record
count (`n_bc`). The output columns - `kingdom, phylum, class, order, family,
genus, species, n_bc` - match Evan's `for_lucia.csv` so the two can be
compared row by row. Only `n_bc` can be computed here (not `n_notbc` or
`n_total`), since the input holds BC records only. The result is a few MB,
small enough to commit and share. It now reads `bc_occurrence.parquet` from
`build_dwca_tables.py` (see below) instead of `bc_clean.parquet`, with the
same output.

```
cd backend
python pipeline/gbif/build_species_summary.py --occurrence ~/bcbn/data/dwca/bc_occurrence.parquet --out ~/bcbn/data/bc_species_summary.csv
```

Because Layers 2 and 3 read local files rather than S3, the filter rules can
be changed and the products rebuilt cheaply, with no re-download. The
**monthly refresh** is a re-run of Layer 1 with a new `--snapshot` date once
GBIF publishes a new snapshot, then Layers 2 and 3.

## Building from a GBIF Darwin Core Archive download

This path is replacing the three layers above. The first step,
`request_gbif_download.py`, replaces `download_bc_raw.py`, which is kept for
now.

**`backend/pipeline/gbif/request_gbif_download.py` -> `<key>.zip`, `<key>.download.json`**
Asks GBIF for a Darwin Core Archive download of every PRESENT record inside
the polygon in `bc_boundary_gbif.wkt` (from `make_gbif_boundary.py`). The
download uses the Catalogue of Life taxonomy (the same checklist as
`match_bcsee_gbif.py`) and includes the Multimedia extension. The script saves
the download key as soon as GBIF returns it, checks the status every
`--poll-minutes` (default 5) until the download is ready, which can take
hours for all of BC, and then downloads the zip. `<key>.download.json`, saved
next to the zip, holds the key, the DOI, the record count and the request
sent, and the Catalogue of Life release (`col_release`) GBIF tied to the
checklist at submission. `--dry-run` only prints the request. `--key <key>` picks up an existing
download (no new request, just wait and download), so a stopped run can
continue. It doesn't download a zip that is already complete.

Submitting needs your GBIF.org account in three environment variables, which
the script never prints or saves: `GBIF_USER` (your username, not your
email), `GBIF_PWD` and `GBIF_EMAIL` (where GBIF sends the "download ready"
email). `--dry-run` and `--key` don't need them. GBIF only lets one user run
a few downloads at once.

```
cd backend
python pipeline/gbif/request_gbif_download.py --dry-run
python pipeline/gbif/request_gbif_download.py --outdir ~/bcbn/data
python pipeline/gbif/request_gbif_download.py --key <download key> --outdir ~/bcbn/data
```

**`backend/pipeline/gbif/build_dwca_tables.py` -> `bc_occurrence`, `bc_media`, `bc_datasets`, `bc_species_image`, `download_info.json`**
Builds the dashboard's tables from a GBIF download in Darwin Core Archive
format (the zip GBIF makes for a download request, filtered with
`bc_boundary_gbif.wkt`), instead of from the S3 snapshot. Unlike the
snapshot, the download carries a citable DOI, the media items and the
metadata of every dataset.

- `bc_occurrence.parquet`: one row per record. The records go through
  `build_bc_clean.py`'s own `build_clean()`, so the filters and the exact
  boundary clip are the same code that makes `bc_clean`. It has the 48
  `bc_clean` columns that a download contains (all but
  `verbatimscientificnameauthorship` and `publishingorgkey`), with the same
  names and types, plus `references` (the link to the original record) and
  `h3_r4` to `h3_r7`, each record's H3 cell, binned straight from the
  coordinates at each resolution (never rolled up from a finer cell).
  `build_species_tables.py` groups by these columns to make `species_hex`,
  from which `build_hex_aggregates.py` makes the map's hexagon tables.
- `bc_media.parquet`: one row per media item (images, sound, video) of a kept
  record, numbered within the record by `media_order` in file order, with a
  short `license_code` (`CC0_1_0`, `CC_BY_4_0`, `CC_BY_NC_4_0`, ...) parsed
  from the license value. A license that names no version, like
  "(cc-by-sa)", gets a code with no version (`CC_BY_SA`). One that can't be
  read leaves `license_code` empty, and the script prints those values.
- `bc_datasets.parquet`: one row per dataset in the archive: title,
  citation, license and DOI from its metadata, publisher, and how many of its
  records are in `bc_occurrence` (0 if all were filtered out).
- `bc_species_image.parquet`: one image per species, picked only among the
  StillImages that pass the same credit check as the API: an image URL, a
  link to the original, a creator and a readable licence
  (`backend/shared/image_credit.py`). Among those, the best licence wins,
  then the most recent record. The licences, preferred in this order: CC0
  or the Public Domain Mark, CC BY, CC BY-SA, CC BY-ND, CC BY-NC, CC
  BY-NC-SA, CC BY-NC-ND. A CC licence must name its version: CC BY asks for
  a link to the licence, and without a version that link would be a guess.
  Beaty Museum images provided without a licence keep their place in the
  ranking (rank 8), but
  fail the check, so none is picked for now. `license_rank` and
  `license_source` say which case applies. The selection is in
  `build_species_image.py`, which this script calls, and which can also
  redo it on its own from the existing tables (see below).
- `download_info.json`: the download key, DOI, date and query. The DOI comes
  from the GBIF download API when the archive doesn't include it.

DuckDB can't read inside a zip, so the script extracts `occurrence.txt` and
`multimedia.txt`, one at a time, to a temporary folder in `--workdir`. It
never extracts `verbatim.txt`. Each text file is deleted as soon as it has
been copied to parquet, and the folder is deleted at the end, even if the run
fails. Every step streams: DuckDB spills to the temporary folder when it
reaches `--memory-limit`, and the Python passes go a batch at a time.

For a full BC download (about 43M records, `occurrence.txt` about 50 GB):

- **Disk:** about 60 GB free in `--workdir`. The peak comes while
  `occurrence.txt` (50 GB) and its parquet copy (about 4 GB) are both there.
  Allow up to 15 GB more if DuckDB spills a lot. `--outdir` needs about 3 GB
  for the tables.
- **Memory:** `--memory-limit` plus about 1.5 GB for Python. With
  `--memory-limit 8GB`, ask for a 12 GB job.
- **Time:** from the test download scaled up, roughly an hour on DuckDB
  0.10.3. This is a rough guess; the script prints the elapsed time at each
  step.

```
cd backend
python pipeline/gbif/build_dwca_tables.py --zip ~/bcbn/data/gbif_dwca/0009771-260928105237408.zip --outdir ~/bcbn/data/gbif_tables \
    --workdir ~/bcbn/data/tmp_dwca --memory-limit 8GB --threads 8
```

The steps run in this order:

```
request_gbif_download.py -> build_dwca_tables.py
    (-> build_species_image.py, only to pick the images again without the zip)
    -> fetch_col_names.py (once per Catalogue of Life release)
    -> make_species_key_merge.py
    -> build_species_tables.py --key-merge --col-names
    -> build_hex_aggregates.py
```

**`backend/pipeline/gbif/build_species_image.py` -> `bc_species_image.parquet`**
Picks the species images again from the tables `build_dwca_tables.py` already
wrote (`bc_occurrence`, `bc_media`, `bc_datasets`), with the same code, so the
50 GB download does not have to be unpacked again. The new table is written as
`bc_species_image.tmp.parquet` and only replaces the real one when every check
passes: one row per species, every picked image passes the credit check, every
species with a passing StillImage has one, and no species whose current image
passes loses it or gets a different one. It prints how many species gained,
lost or changed their image and, with `--key-merge`, how many species cards
will have an image. Rerun `build_species_tables.py` afterwards so the cards
use the new images.

```
cd backend
python pipeline/gbif/build_species_image.py --tables ~/bcbn/data/gbif_tables \
    --key-merge ~/bcbn/data/gbif_tables/species_key_merge.csv \
    --memory-limit 8GB --threads 8 --temp-dir ~/tmp/duckdb_species_image
```

The key merge is applied in one place only, `build_species_tables.py`, and
the overview map is built from its output, so every species count on the
site (overview hexagons and species cards) is distinct specieskey after the
merge.

**`backend/pipeline/gbif/fetch_col_names.py` -> `col_names_<release>.parquet`, `col_release.json`**
Our specieskeys are Catalogue of Life ids, because the download is made with
the Catalogue of Life checklist. GBIF ties that checklist to one ChecklistBank
release at a time; `request_gbif_download.py` records which one in
`<key>.download.json` when it submits the request, and `build_dwca_tables.py`
copies it into `download_info.json` as `col_release`. The current download
was made before that was recorded; it used release **315557** (COL26.6 XR,
2026-06-19), checked by finding the download's keys in that release and not
in the ones before or after it. This script downloads that release's flat
ColDP export from ChecklistBank (133 MB,
`https://api.checklistbank.org/dataset/315557/export.zip?format=ColDP`), reads
its one table straight out of the zip and keeps every name's id, status,
rank, name, authorship and classification (about 8 million names, a 145 MB
parquet). It is only needed again when the download uses a new release. The
download and the parquet are not committed.

```
cd backend
python pipeline/gbif/fetch_col_names.py --release 315557 --outdir ~/bcbn/data/col
```

**`backend/pipeline/gbif/make_species_key_merge.py` -> `species_key_merge.csv`, `species_key_not_merged.csv`**
Some species names have two specieskeys in the Catalogue of Life. This script
reads `duplicate_species_lookup.csv` (from
`backend/exploration/gbif/lookup_duplicate_species_keys.py`) and decides
which pairs are merged. A pair merges automatically only if:

1. Iron rule: kingdom, phylum, class, order, family, genus and species match
   letter for letter wherever both keys have a value. The species name must
   always match exactly.
2. Empty values: taking both keys together, at most one of those seven
   levels is empty (on one side or both), and never genus or species.
3. Both keys were found in the lookup.

Authors and years are not used to decide anything; `author_match` and
`year_match` columns record them for review. The key kept is the accepted
one, then the one with more records, then the one that sorts first
alphabetically. `species_key_merge.csv` keeps the status, record count and
authorship of both keys, so a merge can be switched or undone;
`species_key_not_merged.csv` says which rule stopped each pair and, for a
conflict, the level and the two values.

**The one exception to the iron rule** is a hand-checked row in
`backend/pipeline/gbif/species_key_merge_manual.csv` (columns `old_key`,
`kept_key`, `old_name`, `old_authorship`, `kept_name`, `kept_authorship`,
`col_synonym_id`, `reason`, `checked_by`, `checked_date`). It is accepted only
if all of these hold, checked by the script against the Catalogue of Life
file given with `--col-names`:

1. The Catalogue of Life lists the old key's exact name and exact authorship
   as a synonym (status "synonym", not "ambiguous synonym") whose parent is
   the kept key, and that synonym's id is `col_synonym_id`. Comparing the
   synonym's authorship with the old key's keeps out a different species
   that only shares the name (Lasius niger listed under Tetramorium
   caespitum with another author). The two keys' own authorships are not
   compared, since a plant moved to another genus gets a new combining
   author (Rhytidiadelphus triquetrus (Hedw.) Warnst. and Hylocomiadelphus
   triquetrus (Hedw.) Ochyra & Stebel).
2. `reason`, `checked_by` and `checked_date` are filled in.
3. Both keys are in the Catalogue of Life file, the kept key is accepted
   there, and the names and authorships in the row are exactly its own.

Any row that fails stops the script with every problem listed. The rules
are listed once, in `MANUAL_ROW_RULES`, so they are easy to change.
`build_species_tables.py` checks rule 1 again, with the same code, before it
merges two keys whose species names differ. A manual row's record counts are
left blank in `species_key_merge.csv`; `build_species_tables.py` prints the
records moved. The file holds one row: Cooper's Hawk, `VP2T6` Accipiter
cooperii (Bonaparte, 1828) into `CVW5J` Astur cooperii (Bonaparte, 1828),
through synonym `64FV9`.

```
cd backend
python pipeline/gbif/make_species_key_merge.py \
    --lookup ~/bcbn/data/gbif_tables/duplicate_species_lookup.csv \
    --col-names ~/bcbn/data/col/315557/col_names_315557.parquet
```

**`backend/pipeline/gbif/build_species_tables.py` -> `species_hex.parquet`, `species_card_gbif.parquet`**
`species_hex` holds the records per species, year and hexagon (h3_r4 to
h3_r7). The clean filter keeps only records with a species name, so almost
every record has a specieskey (1 record in the October 2026 build does not;
it is kept with specieskey NULL). `species_card_gbif` holds one
row per species for the species card. With `--key-merge
species_key_merge.csv`, each old key's records are counted under its kept
key. The card's name and authorship are the Catalogue of Life's own for the
(kept) key, from `--col-names`, never the occurrence records' names (which can
be a subspecies, another spelling or a BOLD id); `name_source` says
"Catalogue of Life, via GBIF" and `col_release` names the release, so the
page can label the author. A key missing from that file is a FAIL. As a
safety check it stops, before building anything, if a merge row's
two keys do not have exactly one species name each in `bc_occurrence`, and
the two names are not the same, unless the Catalogue of Life lists the old
key's name and authorship as a synonym of the kept key (rule 1 above). The
card's `merged_names` lists each merged key whose Catalogue of Life name is
not the card's own, with that name and authorship (`key`, `name`,
`authorship`), and is empty for a same-name merge. Its checks compare the totals with `bc_occurrence`, and, for
each resolution, the per-hexagon occurrences and distinct specieskey worked
out straight from the records with `species_hex` grouped the same way.

```
cd backend
python pipeline/gbif/build_species_tables.py --tables ~/bcbn/data/gbif_tables \
    --outdir ~/bcbn/data/gbif_tables/species_merged \
    --key-merge ~/bcbn/data/gbif_tables/species_key_merge.csv \
    --col-names ~/bcbn/data/col/315557/col_names_315557.parquet --col-release 315557 \
    --memory-limit 8GB --threads 8 --temp-dir ~/tmp/duckdb_species
```

**`backend/pipeline/gbif/build_hex_aggregates.py` -> `bc_hex_r{4..7}.parquet`, `bc_hex_r{4..7}.csv.gz`**
Counts the records and distinct species in each hexagon at resolutions 4 to
7 for the overview map, by grouping `species_hex.parquet` on its `h3_r4` to
`h3_r7` columns: `occurrences` is the sum of the records (including the rare
record with no specieskey) and `distinct_species` is the number of distinct
specieskey, after the merge. It computes no H3 itself, so it runs on DuckDB
0.10.3 and needs no h3 package. The gzipped CSVs are what the map loads.
Their columns are `h3_cell`, `occurrences` and `distinct_species`, and the
same data always gives the same bytes. Its checks: each resolution's total
occurrences equal the total in `species_hex`, one row per hexagon, and each
CSV holds exactly its parquet's rows.

The pipeline runs on the server, so `--frontend-dir` there is a folder
outside the repository. The CSVs are copied by hand to the Mac, compared with
the committed ones, copied into `frontend/public/data` and committed from the
Mac.

```
cd backend
python pipeline/gbif/build_hex_aggregates.py \
    --species-hex ~/bcbn/data/gbif_tables/species_merged/species_hex.parquet \
    --outdir ~/bcbn/data/gbif_tables/hex \
    --frontend-dir ~/bcbn/data/gbif_tables/hex_frontend_csv
```

On the server, `~/bcbn/data/gbif_tables/hex/` already holds the bc_hex parquet
files and the two robin test files (`bc_hex_r5_turdus_migratorius.parquet`,
`bc_hex_r6_turdus_migratorius.parquet`) from the old version of this script.
`bc_hex_r4.parquet` to `bc_hex_r7.parquet` there are replaced after the checks
pass. The script no longer writes the robin files, so those two stay there
until they are deleted by hand.

**Outputs are only replaced when every check passes.** `build_species_tables.py`
and `build_hex_aggregates.py` write each output under a temporary name in the
same folder first (`species_hex.tmp.parquet`, `bc_hex_r5.tmp.csv.gz`, ...),
run all their checks on those, and only then move them onto the real names.
If a check fails, the previous files are left untouched, the temporary files
stay for inspection, the script says which files were not replaced, and it
exits with status 1. The checks are only printed, never written into the
tables.

## BCSEE statuses on the species cards

`backend/pipeline/bcsee/build_bcsee_status_display.py` gathers every BCSEE
entry that points to the same species key into
`bcsee_status_by_gbif_species.parquet`, one row per species key: entries with
a shown status (Red, Blue, Yellow, Exotic) and entries that are in BCSEE
without one (Not Reviewed, Unknown, Accidental, No Status), so the site can
tell "in BCSEE but no status" from "not in BCSEE". Extinct entries are left
out, as the GBIF cleaning leaves out extinct taxa, and so is the one Other
entry for now; the run lists them. `statuses` holds only the shown statuses
(empty for a species without one), and every entry keeps its own BCSEE value
as its `status`, so a Not Reviewed subspecies is never mixed up with its
species' status. Every entry also keeps BCSEE's own `classification_level`
(Species, Subspecies, Variety or Population), so the card can tell a separate
BCSEE species from a subspecies. Run it with the same species key merge as
`build_species_tables.py`, so the statuses join to the species cards:

```
cd backend
python pipeline/bcsee/build_bcsee_status_display.py --data-dir ~/bcbn/data \
    --key-merge ~/bcbn/data/gbif_tables/species_key_merge.csv --col-release 315557
```

The species names come from GBIF's saved answers; a name not saved yet is
looked up with GBIF's API. `--col-release` is only needed then: before any
lookup, the run checks that GBIF's Catalogue of Life checklist still points
at that release (the one the rest of the data uses), and stops without
asking or writing anything if not.

With `--key-merge` (off by default), every entry matched to an old key is
moved to its kept key, right after the hand-checked overrides, so it covers
both. Each row and each entry keep `matched_species_keys`, the key or keys
before the merge. Entries that end up the same are combined, keeping all
their element_codes; entries with different statuses on one kept key are
kept side by side, never one picked over the other, and the run prints them
for review. With the current merge list, two shown statuses move
(Massalongia carnosa, Yellow, from `VL5W8` to `737CH`, and Cooper's Hawk,
Accipiter cooperii, Yellow, from `VP2T6` to `CVW5J`).

**Extra keys.** GBIF matches each BCSEE entry to one species key. When the
same species also has a second key under another name, with the records on
it, a hand-checked row in `backend/pipeline/bcsee/bcsee_extra_keys.csv`
(tracked in git) says that the BCSEE entry also applies to that key. The
keys are never merged: the entry stays on its own key, and a copy is added
on the extra key after the overrides and the key merge, with
`also_applied_from_key` set to the key it came from (empty on every other
entry). Columns: `element_code`, `extra_gbif_species_key`,
`bcsee_scientific_name`, `extra_gbif_scientific_name`, `reason`,
`checked_by`, `checked_date`. The run stops, listing every problem, if a
code is not a shown BCSEE entry or its name does not match, the entry is not
at species level, the extra key is the entry's own key or an old key of the
merge, already has a BCSEE entry or is named by two rows, or GBIF's name for
it is not the one in the row; it prints every row applied with both names.
The list holds only its header now. Its first row, Cooper's Hawk
(`ABNKC12040` also on `CVW5J`), was removed when the species key merge put
`VP2T6` into `CVW5J`: the status now follows the merge, and the checks would
refuse the old row, since the entry is already on `CVW5J`.

`backend/pipeline/bcsee/bcsee_extra_key_candidates.csv` lists 104 more pairs
found the same way (93 `strong`, 11 `medium`, column `tier`), waiting for
review, with a `refused_by_current_checks` column for the 13 the checks
above would refuse. Nothing reads it: a pair takes effect only once its
first four columns are copied into `bcsee_extra_keys.csv` with a reason and
who checked it.

Every row also says where the statuses come from, for the front end to show
next to each status: `status_source` ("BC Species and Ecosystems Explorer
(BCSEE)"), `status_source_date` (the date the province made the BCSEE export,
2026-05-05 now) and `status_pulled_on` (the date `pull_bcsee.py` downloaded
it, 2026-09-26 now).

**Licence.** The BCSEE export that `pull_bcsee.py` downloads
(`SummaryExportAll.xlsx`) is under the Open Government Licence – British
Columbia (version 2.0). Evidence, checked 2026-10-15: BCSEE's export page,
https://a100.gov.bc.ca/pub/eswp/jsp/export.jsp, links "Summary Export All"
and says "Note: The data contained in the Results Export in BCSEE are
provided under the Open Government License – BC"; the file's own Metadata
sheet says "Open Government License– BC" ("Generated May 5 2026"). The BC
Data Catalogue record "BC Species and Ecosystems Explorer" is marked "Access
Only", which appears to be about the BCSEE application rather than the
exported data. As the licence asks, the site shows its attribution statement,
"Contains information licensed under the Open Government Licence – British
Columbia.", linked to the licence
(https://www2.gov.bc.ca/gov/content/data/policy-standards/data-policies/open-data/open-government-licence-bc),
in the page footer and in the Sources section of every species card.

The BCSEE match and the merge list must use the same Catalogue of Life
release. Both use 315557 now, but nothing records which release the match
used, so this is not checked yet: rerun `match_bcsee_gbif.py` and
`make_species_key_merge.py` together whenever the GBIF download moves to a
new release.

## Validation

The clean product holds **38,739,753 records** and **38,218 distinct
species**. The record count matches the earlier direct-from-S3 count in
`backend/exploration/gbif_bc_filtered.py`, so the two-step raw-then-clean path gives
the same answer as filtering in one pass.

Compared species by species against Evan's `for_lucia.csv` (36,156 species):
about half of the shared species match exactly, and roughly 70% are within
10%. The main known difference is that this pipeline does **not yet apply
Evan's `countrycode` filter**, which makes our counts run slightly higher.

These figures predate a fix to the coordinate-issue filter in October 2026.
GBIF stores a record with no issue flags at all as `issue = NULL`, and the
old filter dropped those records (60,385 rows in `bc_raw`). The filter now
keeps them, so a rebuilt clean product will hold somewhat more records.

## Layout

The Python moved under `backend/` in September 2026. **Run the pipeline
scripts from inside `backend/`, not from the repo root.** Several of them take
default paths like `data/...` that are relative to the working directory, so
running them from anywhere else quietly writes to the wrong place.

| Folder | Contents |
| --- | --- |
| `backend/pipeline/` | The production pipeline, one folder per data source (below). These are what runs to produce the dashboard's data. Run them from `backend/`, e.g. `python pipeline/gbif/build_dwca_tables.py`. A script that needs another folder's code adds that folder to its import path itself. |
| `backend/pipeline/gbif/` | GBIF occurrence data. `request_gbif_download.py` requests a GBIF Darwin Core Archive download inside `bc_boundary_gbif.wkt` and downloads the zip. `build_dwca_tables.py` builds the occurrence, media, dataset and species image tables from that download, using the filter in `build_bc_clean.py` (described above); the species image is picked by `build_species_image.py`, which it calls and which can also run on its own from those tables. `make_species_key_merge.py` decides which duplicate species keys to merge, `build_species_tables.py` builds `species_hex` and the species cards with that merge applied, and `build_hex_aggregates.py` builds the map's hexagon tables from `species_hex`. `build_species_summary.py` (Layer 3) builds the species summary from `bc_occurrence.parquet`. `build_bc_clean.py` (Layer 2) still holds the filter and the boundary code that `build_dwca_tables.py` and `make_gbif_boundary.py` import. `make_gbif_boundary.py` writes BC's boundary as `bc_boundary_gbif.wkt`, a small polygon (266 points) to paste into a GBIF download filter: it takes the same ABMS boundary as `build_bc_clean.py`, pushes it out 2 km and simplifies it, so it still covers all of BC (about 1.2% extra area along the edges, which `build_bc_clean.py` clips away), and writes the points counter-clockwise. `request_gbif_download.py` imports its checklist key from `../bcsee/match_bcsee_gbif.py`. |
| `backend/pipeline/gbif/legacy/` | `download_bc_raw.py` (Layer 1), which copied BC's bounding box out of GBIF's S3 snapshot. Replaced by `request_gbif_download.py` and no longer used; kept until the Darwin Core Archive path has fully replaced it. |
| `backend/pipeline/bcsee/` | The BC Species and Ecosystems Explorer (BCSEE). `pull_bcsee.py` downloads the province's "Summary Export All" copy of the BCSEE list and writes `bcsee_status.parquet`, the current conservation status of every species and ecological community; `match_bcsee_gbif.py` matches every BCSEE species name to its GBIF species key using GBIF's name matching service and writes `bcsee_gbif_match.parquet`. It needs `bcsee_status.parquet` from `pull_bcsee.py` first, and its rows should be joined to GBIF observations only where `join_ok` is true; `build_bcsee_status_display.py` gathers every BCSEE entry that points to the same GBIF species (with a Red, Blue, Yellow or Exotic status, or in BCSEE without one) into `bcsee_status_by_gbif_species.parquet` (plus a CSV copy), one row per GBIF species with a list of status entries for the front end. It needs `bcsee_gbif_match.parquet` from `match_bcsee_gbif.py` first, applies the hand-checked keys in `bcsee_gbif_overrides.csv` if that file exists, adds the BCSEE entries listed in `bcsee_extra_keys.csv` (next to the script) to their extra keys, and with `--key-merge` moves statuses from merged-away species keys to the kept key (see "BCSEE statuses on the species cards" below); `build_bcsee_history.py` turns BCSEE's yearly archives on the BC Data Catalogue into `bcsee_history.parquet`, one row per species or community per year from 2011. |
| `backend/pipeline/lunaris/` | Lunaris dataset metadata. `lunaris_harvest_only.py` harvests dataset metadata over OAI-PMH, `lunaris_keywords.py` is the finalized biodiversity keyword filter, `build_lunaris_candidates.py` applies it to the harvest, and `build_lunaris_taxa.py` adds the taxon columns (both described below). |
| `backend/api/` | The species search API the front end calls (see "Running the species API" below). `settings.py` reads the data folder and the (not yet implemented) sensitive-species setting from environment variables, `db.py` checks and opens the data files with DuckDB, `species.py` builds the species card, `search.py` runs species search (`rank_search.py` the ranks), `hexes.py` builds the species map, `overview.py` the overview map, `cells.py` a hexagon's species, `ranks.py` the rank card and map, `species_list.py` the filters, order and pages of those species lists, `sensitive.py` says which species they hide, `datasets.py` lists and shows the Lunaris datasets, `area.py` runs the area search (the species in the hexagons under a box), `reserves.py` serves the reserve outlines and names the reserves chosen hexagons touch, `export.py` makes the CSV downloads of the Datasets list and the species lists (an area's included), `gbif_links.py` builds the hexagon's GBIF search link exactly as `frontend/src/gbifLinks.js` does, `images.py` decides whether an image can be shown with full credit, and `main.py` is the FastAPI app. |
| `backend/shared/` | Code used by both the API and the pipeline. `image_credit.py` is the one definition of when a species image can be shown (image URL, link to the original, creator, readable licence), in Python for the API and as SQL for `build_species_image.py`. |
| `backend/tests/` | Tests for the API, `shared/`, and the pipeline steps behind the species cards (`build_bcsee_status_display.py`, `build_species_image.py`). `conftest.py` writes a tiny copy of the API's data files, so the tests never need the real data. `frontend_node.py` runs pieces of the front end's own JavaScript with node (with Vite's `?raw` imports working), so tests can check the API and the front end agree (GBIF links, the hexagons under a box); those tests are skipped without node or the front end's packages. |
| `backend/tools/` | Small helper scripts. `list_gbif_columns.py` prints a snapshot's column names and types straight from the parquet schema on S3 (schema only, no scan). `read_parquet.py` dumps a parquet file to CSV for eyeballing. |
| `backend/exploration/` | Analysis and validation, not part of the product build. `gbif_bc_filtered.py` counts what survives the filters straight from S3; `gbif_bc_drops.py` is its diagnostic companion, attributing drops to each individual filter (note: those per-filter counts overlap and must not be summed). |
| `backend/exploration/lunaris/` | Tuning and validation for the Lunaris keyword filter, not part of the product build. All of these import `backend/pipeline/lunaris/lunaris_keywords.py`. `lunaris_check_false_positives.py` is the evidence check to run before changing the filter; `lunaris_analyze.py` reports word frequencies and kept/dropped counts; `lunaris_check_missed.py` looks for biodiversity datasets the filter drops; `lunaris_sample_for_review.py` draws a mixed sample to hand-review and `lunaris_semantic_review.py` scores that sample's labels against the filter. |
| `backend/exploration/llm/` | The trial that measures the keyword filter against a model, not part of the product build. `build_test_set.py` draws the labelling sample, `fix_stratum.py` repairs the labelled sheet, `test_key.py` checks the API key, `run_trial.py` runs the model and caches its answers, `check_stability.py` tests reproducibility and `cost_estimate.py` projects the cost of a full pass (described below). |
| `backend/exploration/bcdc/` | Survey of the BC Data Catalogue, not part of the product build. `survey_bcdc.py` downloads the whole BC Data Catalogue once and sorts every package by licence and by whether it has anything to download. |
| `backend/exploration/bcsee/` | Finding the BCSEE and Conservation Data Centre sources, not part of the product build. `find_cdc.py` finds Conservation Data Centre and BCSEE packages in that cached catalogue; `probe_bcsee.py` is an earlier keyword search of the live catalogue for BCSEE packages. |
| `backend/exploration/images/` | Checking the species card images, not part of the product build. `count_passing_images.py` (read-only, runs on the server's DuckDB 0.10.3) counts how many species would have a card photo if the image were picked only among images with a URL, a link to the original, a creator and a readable licence, what a rights-holder or GBIF-record-page fallback would add, and where the species with only failing images get their images from. |
| `backend/exploration/archive/` | Superseded early attempts, kept for history: `gbif_bc_boundingBox.py` (bounding box only, the first feasibility check) and `gbif_bc_polygon.py` (first exact-polygon version). Not maintained - read them for context, don't run them. |

## The Lunaris keyword filter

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

## The Lunaris taxon extraction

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

### The common-name map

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

### How far the common-name tier has been checked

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

## The LLM check on the keyword filter

`backend/exploration/llm/` is a trial that measures the Lunaris keyword
filter against a model. Until now the filter has only ever been checked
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

## Running environment

The pipeline runs on the **ZCU cluster**. DuckDB is pinned there to **0.10.3**
for glibc compatibility, and the scripts are written to that version's limits:
no named (`$name`) parameters, and the BC boundary is stored as WKT text
rather than a `GEOMETRY` column, because 0.10.3 reads a `GEOMETRY` written to
parquet back as an unusable BLOB. Keep new code inside those constraints, or
the cluster run will fail even though it works locally.

DuckDB's h3 extension only exists from DuckDB 1.0 on, so
`build_dwca_tables.py` computes H3 cells with the `h3` Python package
instead. It wraps the same H3 library, and the cells came out identical on
the test download. `build_species_tables.py` and `build_hex_aggregates.py`
only group by those stored cells, so they need neither the extension nor the
package.

Python dependencies: `duckdb`, `geopandas`, `shapely`, `requests`, `pandas`, `openpyxl`, `pyarrow`, `h3`.

## Running the species API

Species search and the species cards come from a small API in `backend/api/`
(FastAPI and DuckDB). How to install and start it, the eight data files it
needs and the three optional reserve files, and where they come from, and its settings are in "Running the website
locally" near the top. Its tests need pytest, which the server does not, so
install `backend/requirements-dev.txt` (the API's list plus pytest and httpx) first,
from the top of the repo: `.venv/bin/pip install -r backend/requirements-dev.txt`.
Then run them from `backend/` with `../.venv/bin/python -m pytest`.

At start-up the API checks that every file is there with the columns it
reads, that the cards have one Catalogue of Life release and the statuses
one BCSEE source and date, that every Lunaris dataset id (and every other
copy's id) has one answer, and refuses to start if not, listing every
problem.

`GET /api/meta` returns where the data comes from and what it holds: the
Catalogue of Life release, the BCSEE source and dates, the GBIF download,
species and record totals, the year range, the map resolutions, the
sensitive-species setting, and each dataset catalogue's harvest date
(`dataset_harvests`, from `datasets_info.json`, for example
`{"Lunaris": "2026-10-20", "DataONE": "2026-11-18"}`), which the Datasets
page's footer shows.

`GET /api/species/{key}` returns one species card (`backend/api/species.py`):
the Catalogue of Life name and authorship with `name_source` and
`col_release`, the taxonomy, record counts, the extent box, the image, the
top datasets and the BCSEE statuses. An old key that was merged gives the
kept key's card with `merged_from` set; any other key without a card,
including a species BCSEE lists but with no records in BC, gives 404.
`name.merged_names` lists each key merged in under another Catalogue of Life
name (a synonym merge, such as Accipiter cooperii into Astur cooperii) as
`key`, `col_name` and `col_authorship`, from the card's `merged_names`
column; a name that differs only by a subgenus in brackets is the same name
and is left out, so it is empty for every same-name merge.

- Every BCSEE status entry, and the BCSEE block itself, carries
  `status_source`, `status_source_date` and `status_pulled_on`. The English
  name is the species-level BCSEE common name, with `english_name_source`.
  The block's `state` is `listed`, `in_bcsee_no_status`, `not_in_bcsee` or
  `unknown`. `unknown` only comes from a BCSEE file built before
  `build_bcsee_status_display.py` kept species without a shown status (it
  then cannot tell the two cases apart); `/api/meta` says which kind of
  file it has (`includes_species_without_status`), and counts
  `species_in_bcsee` and `species_with_status` (Red, Blue, Yellow or Exotic
  only) separately.
- An image is returned only with its URL, a link to the original, a
  creator and a readable licence (code, label and link); otherwise `image`
  is null. The check is `backend/shared/image_credit.py`, the same one
  `build_species_image.py` uses to pick the image, so a picked image is
  always shown. Images are always shown unchanged
  apart from resizing (iNaturalist photos use the medium size), with
  creator, licence and a link to the original. ND images are flagged with
  `no_derivatives` and are never cropped.
- The extent box is the card's own; no species' locations are coarsened
  (see `BCBN_SENSITIVE_MAX_RES` in "Running the website locally").

`GET /api/search?q=&limit=` finds species cards (`backend/api/search.py`),
best first, up to `limit` (default 20, at most 50). It searches the card's
Catalogue of Life name (also without its subgenus, so "Culex pipiens" finds
"Culex (Culex) pipiens"), the BCSEE English name of the species, the English
names of its other BCSEE entries, the BCSEE scientific labels, the name of a
key merged in under another name (`merged_name`, as in `name.merged_names`
on the card, so "Accipiter cooperii" finds Astur cooperii), and an exact
species key in any letter case (an old merged key gives the kept card with
`merged_from`). Names and query are compared case-insensitively, without
accents, apostrophes or punctuation, and with a hybrid sign or a lone "x"
ignored ("Dahlia pinnata" finds "Dahlia × pinnata"). There is no typo
tolerance. A typed key comes first, then names equal to the query, then names
with a word starting with it, then names holding it anywhere; ties go to the
species with more records, and each species appears once. Each result says
which name matched (`match`) and lists its names in order (`display_names`:
the card name, the English name, then the merged name or BCSEE name that
matched), each with its source; an English name that belongs to one BCSEE entry rather than the
whole species is marked `bcsee_entry_english_name`. Species BCSEE lists but
with no records in BC have no card and are never found. A query with fewer
than 2 letters or digits gives 400.

The same search also finds ranks (`ranks` in the answer, up to `rank_limit`,
default 5, at most 20, 0 for none; `backend/api/rank_search.py`): kingdoms,
phyla, classes, orders, families and genera whose name matches, compared and
ranked in the same way (exact, start of a word, anywhere; ties to the rank
with more records, then the higher rank). Each has its full path (as for the
rank card), its species and records, and a `label` with its nearest named
parent, so homonyms can be told apart: "Genus Prunella (Lamiaceae)" and
"Genus Prunella (Prunellidae)". When the parent does not tell two apart
(GBIF files a few genera under two orders, or once with no order), the label
walks up the path until it does, naming a missing rank: "Genus Lachesilla
(Lachesillidae, Psocodea)" and "Genus Lachesilla (Lachesillidae, no
order)"; 13 genera in the real data need this. A kingdom has no parent
("Kingdom Animalia"). The ranks are built once, when the API starts, into
`rank_names` (19,617 paths), from the species `backend/api/sensitive.py`
does not hide in lists with no location, so a rank whose species are all
hidden is never found and no count includes a hidden species. A search
takes about 20 ms on the real data. A common name can also find a rank
whose name holds it ("robin" finds the genus Robinia).

`GET /api/species/{key}/hexes?res=&year_from=&year_to=` gives the species map
(`backend/api/hexes.py`): the records of one species per H3 hexagon at `res`
(required, 4 to 7), from `species_hex.parquet`, counted by specieskey after the
merge (an old merged key gives the kept key's map with `merged_from`). The
hexagons come as two lists of the same length, `cells` and `occurrences`.
With no year filter every record is counted, including those with no year, so
the counts add up to the card's `record_count` at every resolution. With
`year_from` and/or `year_to` (inclusive; a missing bound is the first or last
year in the data), only records with a year in the range are counted;
`records_no_year_left_out` and `records_outside_years` say how many were left
out, and `records_shown` + those two = `records_total`. The years allowed are
those of the whole dataset (`/api/meta` `first_year` to `last_year`), so one
year control works for every species. `hexagon_count` and `records_shown`
give the summary. A `res` that is not stored, a year outside the data, or
`year_from` after `year_to` gives 400; an unknown key, or a species BCSEE
lists but with no records in BC, gives 404. Colour bins are left to the front
end. Responses over 1 KB are gzipped for browsers that accept it: the robin's
map at res 7 is 355 KB, 63 KB gzipped.

`GET /api/overview/hexes?res=&year_from=&year_to=` gives the overview map
(`backend/api/overview.py`): for every hexagon at `res`, the records
(`occurrences`) and the distinct species (`distinct_species`, by specieskey
after the merge), as three lists of the same length with `cells`. It follows
the species map's rules exactly: `res` is required (4 to 7), the years allowed
are the whole dataset's, with no years every record counts (including those
with no year), and with years records with no year are left out and counted in
`records_no_year_left_out`, with `records_outside_years`, `records_shown` and
`records_total` as above. The one record with no specieskey counts in records
but not in species. With no year filter the answer is exactly the shipped
`frontend/public/data/bc_hex_r4..r7.csv.gz`, hexagon for hexagon;
`backend/tests/test_overview_matches_files.py` checks this against the real
data (it is skipped where `backend/data/api` is missing).

Each request reads the whole of `species_hex` (it is sorted by species, not
hexagon). Measured on the Mac, through HTTP with gzip, best of three:

| res | all years | 2000 to 2005 | 2000 to 2020 |
| --- | --- | --- | --- |
| 4 | 0.08 s, 5 KB | 0.05 s, 4 KB | 0.07 s, 5 KB |
| 5 | 0.10 s, 28 KB | 0.06 s, 13 KB | 0.08 s, 22 KB |
| 6 | 0.16 s, 110 KB | 0.08 s, 33 KB | 0.13 s, 77 KB |
| 7 | 0.36 s, 351 KB | 0.10 s, 63 KB | 0.24 s, 211 KB |

The same SQL on DuckDB 0.10.3 (the cluster's version) gives the same answers
in 0.08 to 0.27 s once the file has been read once. So no precomputed table is
needed. The page still uses the shipped files for all years and calls this
endpoint only when a year range is set (see "Running the front end").

`GET /api/hexes/{cell}?year_from=&year_to=&q=&status=&sort=&species=&offset=&limit=` gives
the species in one hexagon (`backend/api/cells.py`), for the map's side
panel. The resolution (4 to 7) is read from the H3 id itself ("87..." is
resolution 7), so no H3 package is needed. It gives the hexagon's `records`
and `species` for the year range (the same totals as the overview map's
hover box, including the one record with no specieskey in `records`), with
`records_no_year_left_out` and `records_outside_years` as above, and one page
of its species (`results`: key, Catalogue of Life name with its
`name_source`, BCSEE English name, shown BCSEE statuses, records), `limit`
per page (default 50, at most 200) from `offset`, filtered, ordered and
counted as described under "The species lists" below. `species` gives that species on
its own in the hexagon (`species_asked_for`), for the species map's panel:
its `records` for the years (0 if none), `records_per_year` (each year with
records in the range, or every year), `first_year` and `last_year`,
`records_no_year` (counted in `records` only with no year range, as on the
maps) and `gbif_keys`, its own key and every key merged into its card, for
the link to the same records on GBIF; an old merged key gives the kept key
with `merged_from`. Species the sensitive-species setting hides at this
resolution are left out of the list, the totals and `species_asked_for`
(whose names stay but whose records, years, no-year records and GBIF keys
are then all null); the decision goes
through `backend/api/sensitive.py`, which hides nothing while
`BCBN_SENSITIVE_MAX_RES` is empty, the only value allowed for now, so a rule
decided later covers these lists too. A cell id that is not a hexagon at 4
to 7, a bad year range, or a filter with fewer than 2 letters or digits gives
400; an unknown species, 404; a hexagon with no records, zeros. Measured on
the Mac with the real data, best of three: 29 to 78 ms, including the
busiest resolution 7 hexagon (3,293 species) and the busiest resolution 4
hexagon (10,846 species); a page of 50 is about 8.5 KB.

`GET /api/ranks/{rank}?kingdom=&phylum=&class=&order=&family=&genus=&offset=&limit=`
gives the card of one kingdom, phylum, class, order, family or genus
(`backend/api/ranks.py`). A rank is named by its full path, never by its
name alone, since names repeat (Prunella is a genus of plants in Lamiaceae
and of birds in Prunellidae): one parameter per rank from kingdom down to
it, for example `/api/ranks/genus?kingdom=Plantae&phylum=Tracheophyta&class=Magnoliopsida&order=Lamiales&family=Lamiaceae&genus=Prunella`.
A rank above it that is not given (or given empty) is missing in the path, so
a family GBIF gives no order for is not the same family as one with an
order; the rank's own name must be given, a rank below it must not be, and
names are compared exactly. The classification is GBIF's (as it came with
the records) and the species names are the Catalogue of Life's; the card
says so (`classification_source`, `name_source`). A species with a missing
rank still counts at the ranks it has; a key merged into a card counts
under the card's classification. The card gives the `path` (each rank and
its name, null when missing), `species_count`, `record_count`,
`records_no_year`, `first_year` and `last_year` of its species, the next
rank down (`children_rank` and `children`, each name with its species and
records, null for species missing that rank; none for a genus), and one page
of its species (`members`, with names, BCSEE statuses and records; `limit`
default 50, at most 200, from `offset`), filtered, ordered and counted as
described under "The species lists" below (the totals and the next rank
down stay the whole rank's). Species the
sensitive-species setting hides are left out of the list, the totals and
the children: the card asks `backend/api/sensitive.py` with no resolution,
as it has no location, so a rule decided later (for example for a genus with
one species) covers cards too; a rank whose species are all hidden is not
found. A request that does not name a rank gives 400, a path no species has
404. On the real data a card takes 6 ms (genus Turdus) to about 130 ms
(Animalia, 20,753 species, the largest), since every species' names and
statuses are read to filter, sort and count its list.

The card also takes `year_from` and `year_to`, with the maps' rules. Every
number on it then counts only the records with a year in the range, as the
rank map does: its species are those with a record in the range, and their
records, first and last year, the next rank down, the species list and its
counts are all within the range (`years_counted` gives the years used).
Records with no year are then left out, and `records_no_year_left_out`
says how many. A rank with no record in the range is still found, with no
species. The counts come from `species_year`, records per species and year,
which the API makes from `species_hex` when it starts (`prepare_rank_cards`
in `backend/api/ranks.py`, about 370,000 rows, under a second); its sums per
species are exactly the species cards' totals, so with no range the card is
unchanged. The sensitive-species rule applies as before. On the real data,
phylum Chordata for 2000 to 2020 gives 1,159 species and 17,884,960 records
(9,166 records with no date left out), the same records as its map.

**The species lists.** The rank card and a hexagon's list take the same
options, worked out in the API (`backend/api/species_list.py`): `q`, a name
filter using the same names as the species search (the card name, English
names, BCSEE labels, merged names; at least 2 letters or digits); `status`,
any number of `red`, `blue`, `yellow`, `exotic` and `none`, keeping the
species with any of them among their shown BCSEE statuses, `none` for the
species with none; and `sort`: `most_records` (the default),
`fewest_records`, `scientific` (Catalogue of Life name, A to Z) or `english`
(BCSEE English name, A to Z, the species without one last); names are
compared ignoring case, and ties go to the scientific name, then the key.
A species' shown statuses are those of every BCSEE entry on its key, a
subspecies, variety or population included, so Canada Goose (Yellow, with
its occidentalis subspecies Red) counts as Red and as Yellow. The answer
gives the options as used (`q`, `status`, `sort`), `matching` (how many
species pass both filters, for paging) and `status_counts` (for each status
option, how many species pass the name filter and have it: they follow the
name filter, and a hexagon's years, but not the status filter, so a box that
is not ticked still says what it would show). Hidden species are left out
before any of this, so `backend/api/sensitive.py` still decides what a list
can show. An unknown `status` or `sort` gives 400. On the real data Animalia
(20,753 species) takes about 130 ms with any options, the busiest resolution
4 hexagon (10,846 species) about 120 ms, and class Aves 14 ms.

`GET /api/ranks/{rank}/hexes?kingdom=...&genus=&res=&year_from=&year_to=`
gives the rank map (`rank_hexes` in `backend/api/ranks.py`): the overview map
restricted to the rank's species. For every hexagon at `res` (4 to 7) it
gives the records and the distinct species of the rank's species, in the
overview's shape (`cells`, `occurrences`, `distinct_species`, with
`hexagon_count`, `records_shown`, `records_total`, `records_no_year_left_out`
and `records_outside_years`), and follows the overview's year rules, so the
front end can draw it as the overview's two views. It names its rank
(`rank`, `name`, `path`). With no years, its records at every resolution add
up to the card's `record_count`. `/api/hexes/{cell}` also takes `rank=` with
the same path parameters: the hexagon's list, totals and no-date counts are
then about that rank's species only (`rank` in the answer names it; a
species and a rank cannot both be asked for), and its totals are the rank
map's for that hexagon. Whether a rank exists is decided as for its card, so
card, map and hexagon lists are found or not found together; the map and the
hexagon list then ask `backend/api/sensitive.py` with their resolution and
leave the species it hides out of every count. Measured on the Mac with the
real data, best of three: genus Turdus 18 ms at resolution 4 and 64 ms at 7,
family Asteraceae 46 and 97 ms, kingdom Animalia 95 and 326 ms (about the
overview's own cost); a hexagon's list for a rank 13 to 46 ms.

### The Lunaris datasets API

The Datasets tab (not built yet) lists Lunaris datasets: users find one and
follow its link to download it from the original site. We do not host the
data.

**`backend/pipeline/lunaris/export_lunaris_datasets.py` ->
`backend/data/api/lunaris_datasets.parquet`.** One row per copy group of
the filter 3 union table (`backend/data/lunaris_bc_filter/filter3_final_union/filter3_merged.csv`)
whose best front end group is `bc_data` or `pending` (3,610 rows: 2,337 and
1,273). It also reads the 2026-10-20 harvest (parsed and raw XML), the pass 1
place lookups of both Fir runs, both filter 2 runs and BC's outline
(`bc_boundary_gbif.wkt`, the one step 1 used). Run from `backend/`:

```
python pipeline/lunaris/export_lunaris_datasets.py --bc-boundary <path to bc_boundary_gbif.wkt>
```

It stops if the file already exists (`--replace` writes over it).

- **Which copy is shown:** the copies in the group's best front end group,
  then the latest DataCite Issued date, then the latest OAI datestamp, then
  the lowest id. The harvest has no version number or modified date. This
  shows another copy than filter 3's `dup_show` in 99 groups, mostly the
  open.canada.ca copy of a CanWIN dataset.
- **Link:** `https://doi.org/<DOI>` when the record's identifier is a DOI
  (`link_type` `doi`), else its URL identifier, the landing page on the
  original site (`url`). Every record has one.
- **Location:** `location_type` is `box`, `point`, `looked_up_place` or
  `none`, the first that applies. Boxes and points are as harvested.
  `looked_up_places` holds every place name pass 1 found, with the GeoNames
  match we use: the best-ranked match in BC if there is one (`choice`
  `best_in_bc`), else the lookup's top match (`top`). The lookup's own top
  match is kept in `top_candidate` for checking. `large_area` marks
  countries, provinces and states, continents, regions, oceans, seas,
  gulfs and mountain ranges (GeoNames feature class and code, listed in
  `LARGE_AREA_CODES`), which the page names but does not draw. A place
  pass 1 marked as an author's institution (`role` `affiliation`) is
  neither drawn nor named. No looked-up place is drawn or shown
  (`drawable_place` is always false): this lookup picks each name's match
  on its own, without the record's context, and some picks were wrong (the
  Columbia Basin placed in Illinois), and the context-aware lookup tried
  after it did not pass its checks (see "The place lookup (tried, not
  used)" below). `looked_up_places` stays in the export, but the site does
  not use it. So `location_type` is never `looked_up_place`, and
  `mappable` is true when the record has a box that is drawn or a point
  (1,306 of the 3,578: 752 bc_data, 554 pending). The dataset page shows
  the record's own place list instead (`places`, as harvested, each entry
  unchanged) under "Places listed in the record", whether or not the
  record also has a box or point: 710 of the 3,578 have one (515 bc_data,
  195 pending).
  Each dataset uses only its own location, never another copy's.
  `box_swapped`, `box_zero_width` and `box_most_of_world` flag odd boxes.
  The page does not draw those.
  `box_matches_bc_rectangle` marks a box that matches BC's bounding
  rectangle within 1 degree, as in step 1 (195 datasets), and
  `box_matches_canada_extent` one that matches the Canada-wide extent
  w -141, e -52.6, s 41.7, n 83.1 within 0.5 degrees (236). Some datasets
  really do cover all of BC or Canada, but some catalogues (mostly CanWIN
  and open.canada.ca) use the same box for hundreds of records, so
  `box_shared_by` gives, for each box, how many records of the same
  catalogue in the whole harvest have exactly that box. The page draws
  these boxes dashed and states those facts. The boxes themselves are
  kept as harvested; 430 datasets have no location but such boxes.
- **Licences:** `licences` holds every DataCite rightsList entry, its
  `name` and `uri` exactly as harvested (`null` when missing). Most
  datasets also have an entry with no name whose URI is an access right
  (`info:eu-repo/semantics/openAccess` or `restrictedAccess`), not a
  licence. Some names are long HTML (the whole Statistics Canada licence,
  or a broken link from Open Data Prince George), so the front end must
  show them as plain text, never as HTML.
- **Also kept:** the organism names and levels of both filter 2 runs, and
  the other copies' ids, catalogues and links. The readable catalogue names
  are in `backend/pipeline/lunaris/lunaris_catalogue_names.csv`; the
  export stops if a catalogue has none.

`GET /api/datasets?q=&sort=&catalogue=&year_from=&year_to=&organism=&access=&mappable=&final_class=&frontend_group=&page=&page_size=`
(`backend/api/datasets.py`) lists datasets a page at a time (`page_size`
default 20, at most 100), with `total` and `pages`. Each result has the
fields a list needs, its `licences` and `organisms` included, and the
start of the abstract (`abstract_preview`).

- `q` searches the title, abstract and subjects. Every word must start a
  word in them ("eagle" finds "eagles" but not "beagle"). Letter case,
  accents and punctuation are ignored, as in the species search.
- **Sort** (`sort`): `relevance` (datasets with every word in the title
  first, then the most recently issued; only with `q`, and the default
  then), `newest` (the default without `q`), `oldest`, or `title` (A to Z,
  ignoring case and accents). Datasets with no issued date go last, and
  ties are broken by id, so paging is stable.
- **Filters:**
  - `catalogue` (a source id), `final_class`, `frontend_group` and
    `access` (`open` or `restricted`, from the record's access right or
    the source check, or `none` for a dataset with no access information,
    which is every DataONE dataset) can each be given more than once; with
    all three access values every dataset is kept. `frontend_group` defaults to `bc_data`.
  - `year_from` and `year_to` give a range of the issued year (when the
    record was published, not when the data were collected), either end
    open; datasets with no issued date are left out only when one is
    given.
  - `organism` must start a word of one of the organism names stored for
    the dataset (both filter 2 runs), ignoring case; several words must
    follow each other in one name.
  - `mappable=true` keeps only the datasets the map can draw something
    for (the export's `mappable` column: a box that is drawn, a point, or
    a looked-up place that is drawn).
- `options` gives the counts the filter options need: each catalogue
  (with its readable name), class, front end group and access right, the
  datasets per issued year (`published`, with `no_date`), and how many are
  mappable (`location`). Each filter's counts use the query and the other
  filters but not its own. `published.all_years` is the first and last
  issued year of every dataset in the front end groups asked for, whatever
  the query and the other filters (the year boxes' placeholders).
- **Errors:** a query or organism with fewer than 2 letters or digits, an
  unknown value, `sort=relevance` with no `q`, or `year_from` after
  `year_to` gives 400.

`GET /api/datasets/{id}` returns one dataset with every column, including
its location. The id of another copy gives the copy shown, with
`requested_copy` set. Any other id gives 404. `GET /api/dataset?id=<id>`
gives the same answer; use it for ids a path cannot carry, such as
DataONE's URL ids with `//` in them.

### DataONE datasets in the API

Since 2026-11-30 the API serves the Lunaris and DataONE datasets together
from `datasets.parquet` (step 2 of adding DataONE; the Datasets page
shows them since the front-end step of 2026-11-30, see "The Datasets page
with DataONE" below). The old files are kept in `backend/data/api/` as
`lunaris_datasets_before_dataone_2026-11-30.parquet` and
`dataset_species_links_before_dataone_2026-11-30.parquet`.

- **Catalogue.** Every dataset has `catalogue` (`Lunaris` or `DataONE`),
  `source` and `source_name` (the repository it came from), `link` and
  `link_type` (`doi`, `url`, or `dataone_page` for a DataONE record with no
  other page). `other_copies` lists every other copy in full: `id`,
  `source`, `source_name`, `link`, `link_type` and `catalogue`; a DataONE
  copy of a Lunaris dataset links to its own DataONE page. The id of any
  copy opens the dataset shown.
- **DataONE fields.** The list and the detail also give `added_to_dataone`
  (when the record was added to DataONE; never used for the year filter or
  the sort, which use `issued` only), `text_repaired`, `licence_class`,
  `boxes_not_listed` and `boxes_not_listed_extent` (null on Lunaris
  rows). The `*_harvested` columns (the text before BCBN's clean-up),
  `markup_cleaned`, `copy_rule`, `access_restricted` and
  `access_restricted_source` stay in the data file but are never returned
  (`HIDDEN_DATASET_COLUMNS` in `datasets.py`).
- **Access.** Lunaris datasets keep their access value as before (every
  one has open or restricted). DataONE datasets have none: they are
  neither open nor restricted, and the access filter counts them under its
  third value, `none`, "No access information" on the page (Lucia,
  2026-11-30; DataONE's `access_restricted` is not used yet).
  To give them values later, return `{dataset id: "open" or "restricted"}`
  from `dataone_access_values()` in `backend/api/datasets.py` (for example
  read from a CSV); nothing else needs to change.
- **Source check.** The November 2026 source check covered the Lunaris
  datasets only, so `source_check` and the checked licences are given for
  Lunaris datasets only, and a source check row for a dataset that is not
  a Lunaris dataset stops the API.
- **Catalogue filter.** The `catalogue` option is one value per
  repository across both catalogues. A repository in both is counted
  once, by the mapping in `backend/api/dataset_repositories.csv`
  (columns `catalogue`, `source`, `repository`, `repository_name`,
  `note`): DataONE's `DRYAD` goes with Lunaris's `datadryad.org`,
  `PANGAEA` with `pangaea.de`, and `BOREALIS` with Lunaris's
  `borealisdata.ca`, named "Borealis (other or unnamed collections)"
  since DataONE does not say which Borealis collection a record is in
  (Lunaris's 26 named Borealis collections keep their own options). Every
  other source is its own option, under its `source_name`. Lucia
  approved the mapping on 2026-11-30. The API refuses
  to start if one repository would get two names.
- **Start-up checks.** Besides the columns, the API refuses to start if a
  `catalogue` is not `Lunaris` or `DataONE`, a `link_type` is not one it
  knows, an `other_copies` entry lacks one of its six fields or has an
  unknown catalogue or link type, or `datasets_info.json` is missing or
  does not give both harvest dates as YYYY-MM-DD.
- **Species.** The species card's dataset count and the `species=` filter
  count DataONE datasets as well, through the merged links.
- **Keywords and licences** (`pipeline/dataone/export_dataone_datasets.py`,
  2026-11-30). A keyword that is only punctuation is left out of
  `subjects` (none on the 2026-11-18 harvest). A licence value a record
  gives both as a name and as a `licenseUrl` is kept once (1,175 values
  in 1,089 records): as a URI when it is a web address, else as a name.
  `subjects_harvested` and `licences_harvested` keep every value. The
  files from before these two rules are kept with the suffix
  `_before_fixes_2026-11-30`. Keywords of several terms joined by `|`
  with no space (35 ORNL DAAC records, such as
  `BIOMASS|QUADRAT SAMPLING FRAME|FIELD INVESTIGATION`) are split into
  their terms, trimmed, without empty ones, and in such a record each
  keyword is kept once (342 keywords became 364); a `|` with a space next
  to it stays inside its keyword. The files from before this are kept
  with the suffix `_before_frontend_2026-11-30`. Line breaks and runs of
  spaces in the title and each keyword are made one space and the ends
  trimmed, as in the Lunaris export (19 titles and 87 keywords in 68
  records; `title_harvested` and `subjects_harvested` keep the text as it
  was; the copy groups do not change, as they compare the harvested
  text). The files from before this are kept with the suffix
  `_before_titles_2026-11-30`.

### The Datasets page with DataONE

The front-end step of 2026-11-30 (decisions by Lucia, 2026-11-30):

- **Repository and catalogue.** The list and the dataset page name each
  dataset's repository with the catalogue it came through, for example
  "Dryad (via DataONE)" or "BC Data Catalogue (via Lunaris)", and so do
  the other copies under "Also listed in" (`repositoryLabel` in
  `frontend/src/datasetText.js`). The filter is called "Repository".
- **Links.** The button and each copy's link follow `link_type`:
  `doi` and `url` say "View and download on {repository}",
  `dataone_page` says "View on DataONE" (`datasetLinkText`).
- **Dates.** `added_to_dataone` is shown as "Added to DataONE:
  YYYY-MM-DD" (in the list only when there is no published date; on the
  page as its own row), never as a published date, and never used for
  the year filter or the sort.
- **Notes.** A record with `text_repaired` gets "Note from BCBN: we fixed
  garbled characters (for example accented letters) in this record's
  text. The original text is kept in our data." (not for
  `markup_cleaned`). A DataONE record with boxes that do not touch BC
  says how many and the box around them (`boxes_not_listed`).
- **Access.** DataONE dataset pages have no Access row. The access filter
  has a third option, "No access information", for the DataONE datasets,
  and a note under it says "DataONE datasets don't include access
  information; they are listed under No access information."
- **Licences.** A licence given only as a URI is shown whole (it wraps),
  never cut at 90 characters.
- **Wording.** The intro, the footer (both catalogues, each with its
  harvest date from `/api/meta`), the species card's dataset line and
  the shared-box note name Lunaris and DataONE, or the record's own
  catalogue.
- **Opening a dataset.** The page asks for one dataset with
  `/api/dataset?id=<id>` (`fetchDataset` in `frontend/src/api.js`), so
  ids with `//` (DataONE URL ids, which a proxy may merge into one `/`
  in a path) and ids in braces work. Shared links keep the id in the
  page address, `?view=datasets&dataset=<id>`, encoded whole.

`GET /api/export/datasets` gives the same list as a CSV file (see "The CSV
downloads" below).

### The CSV downloads

At the November 4, 2026 meeting Diane and Evan asked for search results as
a table to read into R. Four endpoints give them as CSV files
(`backend/api/export.py`; the area one since the area search below). What
comes from the sources goes in as it is, plus one number BCBN works out
for the species lists: each species' record count, the number the list
shows (Evan agreed on 2026-11-10 that the lists should have it). The
Datasets file also has each record's abstract and subjects as harvested
from Lunaris (Evan, 2026-11-10: it is public, and Lunaris shows it too),
and the licence its detail page shows (Reyna asked for it at the steering
committee on 2026-11-13, and Evan agreed). Nothing else BCBN or its models
work out goes in.

| Endpoint | Options | Columns |
| --- | --- | --- |
| `GET /api/export/datasets` | as `/api/datasets`: `q`, `sort`, `catalogue`, `final_class`, `frontend_group`, `year_from`, `year_to`, `organism`, `access`, `mappable`, `species` | `title`, `abstract`, `subjects`, `creators`, `published`, `catalogue`, `doi`, `link`, `licence`, `harvested_via`, `also_listed_in` |
| `GET /api/export/ranks/{rank}` | as `/api/ranks/{rank}`: the rank's path (`kingdom` to `genus`), `q`, `status`, `sort`, `year_from`, `year_to` | `specieskey`, `scientific_name`, `english_name`, `bcsee_status`, `cosewic`, `sara`, `records` |
| `GET /api/export/hexes/{cell}` | as `/api/hexes/{cell}`: `q`, `status`, `sort`, `year_from`, `year_to`, `rank` with its path; `species=` gives 400 | the same 7 and `gbif_link` |
| `GET /api/export/area` | as `/api/area` (see "The area search" below): the area (`area=`, or an old request's box), `res`, `q`, `status`, `sort`, `year_from`, `year_to`, `rank` with its path; `species=` gives 400 | the same 7, `taxon_key` and `gbif_link` (the species inside the area's shapes; see "A detailed area" below) |

- **Rows.** Every row the list keeps for the same options, in the order the
  list shows; paging options are ignored. The rows come from the lists' own
  code (`dataset_request` and `ordered_datasets` in `datasets.py`,
  `rank_card` and `cell_species` with no page limit), so a download always
  matches its list, leaves out the species `sensitive.py` hides (none for
  now), and gets the list's 400 or 404 answer for a bad request.
- **Columns.** The Datasets file has exactly 11 columns, in this order:
  `title`, `abstract`, `subjects`, `creators`, `published`, `catalogue`
  (the repository name the page shows, as before DataONE), `doi`, `link`
  (Lucia's choice, 2026-11-10), `licence` (steering committee,
  2026-11-13), then `harvested_via` (`Lunaris` or `DataONE`) and
  `also_listed_in` (Lucia, 2026-11-30). The first 9 keep their names,
  places and meaning from before DataONE, so a script that reads the file
  by column name or by place still works; new columns only go at the end.
  `also_listed_in` lists the dataset's other copies, Lunaris and DataONE
  ones alike, as "Also listed in" on its page names them, with the link
  written out, for example `Borealis (via DataONE):
  https://search.dataone.org/view/sha256%3A...`, several joined with
  ` | `, empty when there are none (`copy_text` in `export.py`). `title`,
  `abstract`, `subjects` and `creators` are as harvested (for DataONE,
  after BCBN's clean-up). Creators are
  joined with `; `; subjects with ` | `. No Lunaris subject holds ` | `,
  but one DataONE subject does (`intertidal zone | flore côtière`, an
  OBIS record); a ` | ` inside a value is written as ` / ` so the cell
  can still be split (Lucia, 2026-11-30). 35 ORNL DAAC records have
  subjects joined by a bare `|` with no spaces (such as
  `BIOMASS|QUADRAT SAMPLING FRAME|FIELD INVESTIGATION`); they are written
  as they are, and still split on ` | `. `;` would not do, as 36 records
  have a subject with one in it. Text is never shortened: on the 2026-11-10 data the
  longest abstract is 15,967 characters and the longest subjects cell
  21,851, under Excel's 32,767. "As harvested" means as our 2026-10-20
  harvest stored it: it took HTML tags out of 762 abstracts and 14 titles,
  collapsed runs of spaces and line breaks (1,103 abstracts, 54 titles, 38
  subject lists), and kept one description per record as the abstract
  (1,684 records have two or more, often an English and a French one).
  Header line 3 of the Datasets file says so in short: `Source: Lunaris
  dataset records from our harvest of 2026-10-20 (HTML tags removed from
  titles and abstracts, extra spaces from titles, abstracts and subjects;
  one description per record) and DataONE dataset records from our harvest
  of 2026-11-18 (BCBN removed formatting marks and repaired garbled
  characters; the original text is kept in our data); harvested_via says
  which; catalogue is the repository; licence: from the record, or for Lunaris records from the original
  catalogue where the record has none or was wrong, checked against each
  original catalogue by BCBN in November 2026 (HTML tags removed); each row
  links to the original catalogue, or for a DataONE record with no other
  page to its DataONE page; published: the record's publication date, or
  for a DataONE record without one "added to DataONE" and the day it was
  added to DataONE, which is not a publication date; also_listed_in: the
  dataset's other copies, each as repository (via catalogue): link, joined
  with " | "`.
  `licence` is what the Licence row of the dataset's detail page shows, by
  the page's own rule (`backend/api/dataset_licences.py` follows
  `readLicence` and `shownLicences` in `frontend/src/datasetText.js`, which
  the Licence row of `DatasetDetail.jsx` uses;
  `backend/tests/test_dataset_licences.py` runs both with node and jsdom
  and checks they agree, on made-up entries and, where the real data is
  in `backend/data/api`, on every shown dataset: all 3,578 on
  2026-11-17, all 7,018 with DataONE on 2026-11-30, exactly the same
  for both catalogues; since 2026-11-30 the page shows a licence given
  only as a URI whole, as the CSV does, where it used to cut it at 90
  characters). The record's own rights entries come first; only
  when it has no licence does the page (and the file) use the licences
  the November 2026 source check found (`dataset_source_checks.parquet`;
  112 records on 2026-11-16, 3,452 use their own, 14 have none and the
  cell is empty). The one exception is a short hand-decided list,
  `backend/api/licence_hand_decisions.csv` (columns `dataset_id`, `title`,
  `reason`, `decided_by`): for a dataset on it, the record's own licence
  is set aside and the checked one is shown, on the page and in the CSV.
  On 2026-11-17 it holds 9 datasets ("Claude's reading, approved by
  Lucia, 2026-11-17"): 7 Polar Data Catalogue records whose licence link,
  `https://www.polardata.ca/pdcinput/public/termsofuse`, no longer worked
  on 17 November 2026
  (the check found PDC Terms of Use, `https://polardata.ca/policy/usage`),
  and 2 City of Surrey datasets on Abacus Open Data whose record gives a
  link to Schedule 1 of the B.C. Freedom of Information and Protection of
  Privacy Act, which is not a licence (the Abacus Terms tab, read on 17
  November 2026, and the check,
  give the Open Government Licence - Surrey v2.0). The harvested text stays
  in the data unchanged. The list sits with the API's code because it is
  tracked by git and `data/` is not; the API reads it once when it starts
  (`prepare_datasets`), refuses to start if a listed dataset is not shown,
  has another title, or has no checked licence to show instead, and gives
  each dataset's `record_licence_set_aside` (the reason, or null) in
  `/api/datasets` and `/api/datasets/{id}`. The page (`shownLicences` in
  `datasetText.js`) then shows the checked licence marked "(checked by
  BCBN)", its tip giving the reason in place of "did not include a
  licence"; the list item's licence label follows the same rule. To add a
  dataset, add a row and restart the API. A rights entry with no name and an
  `info:eu-repo/semantics/` URI is an access right, shown under Access on
  the page, never as a licence (every record has one); the name `None`
  with no URI means no licence. Each licence is written as the page's full
  text, never shortened, as plain text (193 records hold HTML in a
  licence; tags are taken out and entities read, as on the page, and an
  HTML link a catalogue split across the name and the URI is joined
  again, as for the Street Tree record of Maple Ridge), then its link in
  brackets when the page links it (http or https), for example `Open
  Government Licence (https://opengov.mapleridge.ca/pages/open-government-licence)`.
  A licence given only as a URI is named as on the page (the SPDX id,
  such as `CC0-1.0`, for an spdx.org address, else the URI itself, then
  not repeated in brackets). Several licences would be joined with ` | `
  (no record had more than one on 2026-11-16, and none holds `|`).
  The records' other harvested fields (publisher, the DataCite place
  names, boxes and points, the raw rights list, the OAI identifier) are
  not exported. Header line 3 names both harvest dates, Lunaris's and
  DataONE's, read from `datasets_info.json` (which `build_api_datasets.py`
  writes from the harvest folders), and says that BCBN removed formatting
  marks and repaired garbled characters in the DataONE text, the original
  text being kept in our data. The file starts with a UTF-8 byte order
  mark, so Excel shows accents such as "Exnerová" correctly. The source
  records also have fields the data file does not keep (publication year,
  resource type, contributors, affiliations, related items, translated
  titles); there is no language field, only `xml:lang` on some texts.
  The BC class, organisms, looked-up places, hand decisions and checked
  access are never exported (checked licences only as the page shows
  them, in `licence`). `published` is the issued date as stored, or, for a DataONE
  record with none but an `added_to_dataone` day (475 Dryad records),
  `added to DataONE YYYY-MM-DD`, the words first so that no program
  reading dates can take it for a publication date (Lucia, 2026-11-30;
  `published_value` in `export.py`); `catalogue` the
  catalogue name the Datasets page shows; `doi` the DOI when the record's
  identifier is one (from the `https://doi.org/` link), else empty, never
  another kind of id; `link` the link to the original catalogue the page
  uses. `scientific_name` is the card's Catalogue of Life name without
  authorship, `english_name` the English name the card shows, and
  `bcsee_status` the statuses the list chips show (Red, Blue, Yellow,
  Exotic) joined with `; `. `cosewic` and `sara`, right after it (Lucia,
  2026-12-14), are the federal statuses of the species' BCSEE entries,
  word for word from BCSEE (combined values such as `Endangered /
  Threatened` kept whole), the same values the species card shows: one
  part per entry that has a value, in the card's order, joined with `; `,
  empty when none has one. `cosewic` parts are `<label>: <value>
  (<year>)`, `sara` parts `<label>: Schedule <n>: <status> (<year>)`, or
  `<label>: Schedule <n> (<year>)` for a schedule with no status
  (Schedule 3); the entry that is the species itself has no label. The
  label is the entry's BCSEE English name (`common_label`) without the
  species' own English name in front (`Caribou (Southern Mountain
  Population)` gives `Southern Mountain Population`, `Peregrine Falcon,
  pealei subspecies` gives `pealei subspecies`); the whole English name
  when it does not start with the species' own, or when BCSEE lists the
  species separately; the scientific name (`scientific_label`) when there
  is no English name; and when two entries would get the same label
  (BCSEE has two `Sockeye Salmon - North Barriere-ES Population` entries),
  each gets its scientific name in brackets. The rule and the column names
  are in one place, `FEDERAL_COLUMNS` and `federal_labels` in `export.py`.
  Header line 3 ends `cosewic and sara: federal statuses (COSEWIC and
  SARA) as recorded in BCSEE, export of <BCSEE export date>`. `records` is the species' GBIF records as
  its list counts them, for the same options: in BC for a rank, in the
  hexagon, or in every hexagon the box touches, for the years asked for,
  merged keys included, as on the maps (the rank card's `record_count`,
  the hexagon panel's and area panel's `records`). Header line 2 says so
  after the list's options (and before the reserve reminder, when there is
  one; see the reserves section), for example `records: GBIF records counted by BCBN from the
  GBIF download of 2026-10-04, for this list's area and years` (for a
  rank, `in BC, for this list's years`), so there are still 4 header
  lines. The date is the date of the download's timestamp in `/api/meta`
  in UTC, the date GBIF cites it by and the species card shows. `gbif_link` is the GBIF search the hexagon
  panel links to for that species: its card key and every key merged into
  it, the hexagon, and the years counted.
- **A detailed area.** The area download has `taxon_key` (the species'
  GBIF taxon keys, its card key and every key merged into it, joined with
  ` | `) and `gbif_link`, the GBIF search for that species inside the
  area's shapes, one `geometry` per shape. That link holds the whole
  outline, so a detailed area made every row long: 50 boxes over about
  34,000 species gave 254 MB in 48 s. Two changes (November 2026). First,
  the outline is written and encoded once and reused for every row
  (`gbif_area_link_maker` in `backend/api/gbif_links.py`; the same text as
  before): that alone took the 50 boxes from 48 s to 6.4 s, a 250-point
  polygon from 38 s to 4.9 s and one box from 2.6 s to 1.5 s. Second,
  before writing the file its size is estimated, the rows (the list's
  `matching`) times 60 bytes beside the link (40 to 43 on average, 88 at
  most, measured) plus the link's length, and when it is over
  `CSV_ROW_LINKS_MAX_BYTES` (50 MB) `gbif_link` is left empty on every row
  (`csv_link_once` in `backend/api/area.py`, the one place this is
  decided). Measured as a browser downloads it (gzip): 30 MB took 1.4 s,
  110 MB 3.4 s, 254 MB 6.5 s; the largest file kept under the limit, 47.6
  MB, takes 1.9 s, and a file over it, now about 1 to 2 MB, about 1 to 1.5
  s. The header then has 5 more lines before the line for R, which counts
  them all (`AREA_LINK_ONCE_LINES` in `export.py`): "GBIF link for this
  whole area: ...", "This area is too detailed to repeat its outline on
  every row, so each row has the species' GBIF taxon_key instead of a
  link.", "To see one species in this area on GBIF:", "1. Open the link
  above." and "2. Choose the species under "Scientific name" in GBIF's
  filters, or add &taxonKey= and the row's taxon_key to the end of the link
  (once for each key, when the row has several).", then "To read in R:
  read.csv(file, skip = 9)". GBIF's search page takes a species as
  `taxonKey`, as every link of the site does (on GBIF's API, the one-box
  Kamloops link gave 421,901 records, and with `&taxonKey=59PMB` 6,520, all
  *Turdus migratorius*). The area answer says it as `csv_link_once`, and
  the area panel then says beside "Download CSV": "This area is detailed,
  so the CSV gives the GBIF link once at the top instead of on every row."
- **The file.** UTF-8 with a byte order mark (BOM) at the very start, so
  Excel on Windows shows accented letters correctly; standard CSV quoting
  (a value with a comma, a quote mark or a line break is quoted); lines
  ending in CR LF. It is sent as an
  attachment named for example `bcbn_datasets_salmon_2026-11-09.csv`,
  `bcbn_species_Chordata_2000-2020_2026-11-09.csv` or
  `bcbn_species_hexagon_872800b30ffffff_2026-11-09.csv` (letters, digits,
  `-` and `_` only; the date is the export date in Vancouver). It always
  starts (after the BOM) with exactly 4 lines (9 for a detailed area, see
  above, its last line saying so), each one CSV field in double
  quotes starting with `# ` (a quote mark inside written twice, by Python's
  `csv` module), so a spreadsheet such as Excel shows each line whole in
  column A instead of splitting it at its commas, for example
  `"# BCBN species list for hexagon 8712d2a94ffffff, exported 2026-11-09"`.
  The 4 lines are: what the file is and the
  export date; how the list was made (the search words, filters, years,
  rank path or hexagon, and order used, and for species what `records`
  means); the sources (for datasets the
  Lunaris records, the harvest date, what the harvest changed and where
  the licence comes from; for
  species the GBIF download DOI, the Catalogue of
  Life release and the BCSEE export date, from `/api/meta`); and
  `"# To read in R: read.csv(file, skip = 4)"`. Line breaks in anything a
  visitor typed are turned into spaces, so they never add a line. The BOM
  sits at the start of the first of those lines, which `skip = 4` skips,
  so R's `read.csv(file, skip = 4)` and Python (pandas
  `read_csv(file, skiprows=4)`, or the `csv` module after 4 lines) read the
  column names and rows without it; `backend/tests/test_export.py` checks
  all three, R when `Rscript` is installed.
- **The GBIF link** (`backend/api/gbif_links.py`) is built exactly as
  `frontend/src/gbifLinks.js` builds it, with the `h3` package (in
  `requirements-api.txt`; the same H3 library as the front end's `h3-js`)
  for the hexagon's corners, six decimals rounded as JavaScript's
  `toFixed` rounds, and the parameters written as the browser writes them.
  On 2026-11-09 it gave the same text as `gbifLinks.js` (run with node) for
  56,541 hexagons: every hexagon at resolutions 4 to 6 in the data and
  30,000 at resolution 7. `backend/tests/test_export.py` checks the
  front end's robin example and, when node and the front end's packages
  are installed, runs `gbifLinks.js` itself.

### The area search

Evan asked that a user can draw a box on the map and get everything in the
hexagons under it; the rules were decided with Lucia in November 2026
(`backend/api/area.py`). An area can now be made of several shapes, boxes
and polygons (later also pasted or uploaded ones, turned into polygons in
the front end).

`GET /api/area?area=&res=` plus the hexagon panel's list options
(`year_from`, `year_to`, `q`, `status`, `sort`, `offset`, `limit`, and
`rank` with its path) gives the species in every hexagon at `res` (4 to 7)
that overlaps any of the area's shapes, even by a corner; a hexagon in two
shapes counts once.

- **The area text** (`area=`, read by `read_area_shapes`): one or more
  shapes separated by `;`. `b:west,south,east,north` is a box (west less
  than east, south less than north). `p:lng,lat,lng,lat,...` is a polygon,
  its first point not repeated at the end (a repeated one is dropped; so
  is a point given twice in a row). Numbers are plain degrees (`-120.6`,
  `50`, `.5`; no exponent). Each shape is checked: longitude -180 to 180,
  latitude -90 to 90, a polygon with at least 3 different points whose
  edges never cross or touch (checked exactly on the numbers the search
  uses), and no two joined corners 180 or more degrees of longitude apart
  (that would be read as crossing the 180th meridian). Example, a box and
  a triangle: `area=b:-123.3,49.1,-122.9,49.4;p:-121,50,-120.8,50,-120.9,50.2`.
- **Old links still work.** `area=west,south,east,north` with no prefix is
  one box, and an old request's `west=&south=&east=&north=` is read
  exactly as before (same answers, same CSV, same messages). A request
  giving both `area=` and any of the four edges gets 400.
- **The limits.** Each shape must cover at least `MIN_AREA_KM2` (about
  20.6 km², the same at every resolution); the whole area may touch at most `MAX_AREA_HEXAGONS`
  (200,000) hexagons; and it may have at most `MAX_AREA_POINTS` (250)
  points in all, a box counting as 4. The point limit is there because the
  area goes into the page's address and into the GBIF link: 250 points
  make a link of about 6,200 characters, about as long as the species
  card's link with BC's boundary (6,209). GBIF's own API refused addresses
  over about 4,000 characters in November 2026; what gbif.org accepts is
  to be checked by hand, and the limit may change with it. The area text
  may be at most `AREA_TEXT_MAX_LENGTH` (16,000) characters.
- **Areas.** A box's area is worked out as before (exact for a box). A
  polygon's uses the spherical polygon formula turf uses (`ringArea` in
  `@turf/area`, from Chamberlain and Duquette 2007), on H3's sphere; for a
  box's four corners it gives the box formula.
- **The answer** also gives `shape_count`, `shapes` (each one's `type`,
  `box` or `polygon`, its `point_count` and the box around it, `bounds`)
  and `area_gbif_link`, GBIF's search for every species in the area's
  shapes for the years counted: one `geometry` parameter per shape, each
  ring closed and counter-clockwise (GBIF searches the union of several
  geometry parameters, where a MULTIPOLYGON of overlapping shapes is
  refused). `box` is the box for an area of one box, else null, and
  `box_area_km2` is the sum of the shapes' areas (overlaps counted twice).

- **Counting.** The answer is the hexagon panel's, for those hexagons
  together, from the same code (`hexagons_list` in `backend/api/cells.py`):
  the totals for the years (each record counted once, each species once,
  however many of the hexagons it is in), the records a year range left
  out, and one page of species with the list's filters, order, status
  counts and rank. Species `backend/api/sensitive.py` hides at that
  resolution are left out of all of it. Each species has `gbif_link`, the
  GBIF search for its keys (its card key and every key merged into it)
  inside the area's shapes for the years counted (`gbif_rings_search_url`
  in `backend/api/gbif_links.py`; a single box gives exactly the closed,
  counter-clockwise 5-point polygon of `box_wkt`, as before).
- **One species** (`species=`, since 2026-12-06, for an area on a single
  species' map), taken as `/api/hexes/{cell}` takes it (an old merged key
  gives the kept species, with `merged_from`). The answer keeps the area's
  own fields (`box`, `res`, `box_area_km2`, `minimum_area_km2`,
  `hexagon_count`, `shape_count`, `shapes`, `area_gbif_link`, the years
  and `reserve_names`), gives no species list, and adds
  `species_asked_for`: the species' names and BC statuses as a hexagon
  gives them, its `records` in the area for the years (with no year range
  every record, the ones with no date included, as on the maps),
  `hexagons_with_records` (how many of the area's hexagons hold them),
  `records_per_year`, `first_year` and `last_year` among them,
  `records_no_year`, and with a year range `records_no_year_left_out` and
  `records_outside_years`, named as on the species card; then `gbif_keys`
  (its card key and every key merged into it) and `gbif_link`, the GBIF
  search for those keys inside the area's shapes for the years counted,
  made as the area's own link is (`area_asked_species` in
  `backend/api/area.py`). A species `backend/api/sensitive.py` hides at
  that resolution keeps its names, everything else null. `q`, `status`,
  `sort` or a rank with `species=` give 400 ("give a species or a name
  filter (q), not both.", worded as the hexagon's "give a species or a
  rank, not both."), and a key with no card gives the hexagon's 404. For
  Turdus migratorius in a box over southern BC at resolution 7 (32,271
  hexagons) it gave 596,414 records in 7,300 hexagons, 1861 to 2026, and
  571,371 in 7,140 hexagons for 2000 to 2026, each in about 0.1 s on a
  laptop (2026-12-06). Without `species=` the answer is exactly as
  before.
- **Which hexagons.** The h3 package's polygon to cells search in its
  "overlap" mode. The answer gives their number (`hexagon_count`), the box,
  its area (`box_area_km2`) and the smallest allowed (`minimum_area_km2`,
  20.6 at every resolution),
  not the hexagon ids, which for a large box would be megabytes (9.4 MB of
  ids for all of BC at resolution 7). The front end can find the same
  hexagons with h3-js (`polygonToCellsExperimental` with
  `POLYGON_TO_CELLS_FLAGS.containmentOverlapping`, the corners as
  `[lat, lng]`), from the same H3 library (4.5.0 on both sides): on
  2026-11-09 the two gave the same hexagons for 400 random boxes in BC
  (31,482 hexagons), and `backend/tests/test_area.py` runs h3-js with node
  to check a few boxes every time.
- **The smallest shape** (each shape, box or polygon, drawn or pasted) is
  `MIN_AREA_KM2`: `MIN_AREA_HEXAGONS` (4) average hexagons of the smallest
  size the maps use (about 3 km, resolution 7), about 20.6 km², the same
  whatever the resolution asked for (since 2026-11-26; before, it was 4
  average hexagons of the resolution asked for: about 7,081 km² at 4, 1,012
  at 5, 145 at 6 and 21 at 7). It is there so nobody can draw a shape
  tightly around one small place, such as a First Nations reserve, and pull
  out that place's records alone; one minimum is enough because whole
  hexagons are always counted, so with larger hexagons the area counted is
  never smaller than at about 3 km. The shape's area is worked out on H3's
  sphere, so it compares with H3's average hexagon area like for like. A
  smaller shape gives 400 saying its area and the minimum ("The box is
  about 9.9 km², smaller than the minimum of 20.6 km². Draw a larger
  box."). The front end uses the same constant (`MIN_AREA_KM2` in
  `frontend/src/area.js`), and `backend/tests/test_area.py` checks with
  node that the two are the same number.
- **The largest area** touches at most `MAX_AREA_HEXAGONS` (200,000)
  hexagons; a larger one gives 400 suggesting a coarser resolution. Each
  shape is first checked from its area, before any hexagon is found; then
  the shapes' hexagons are added one shape at a time, and the search stops
  as soon as the joined set passes the maximum. A 250-point polygon at
  resolution 7 takes about 1 ms to 0.55 s to search (263 to 197,074
  hexagons). Measured on 2026-11-09 on a
  laptop with the real data:

  | Box | Res | Hexagons | `/api/area` | Download |
  | --- | --- | --- | --- | --- |
  | Kamloops (0.5 x 0.25 degrees) | 6 | 45 | 0.10 s | 0.45 s, 1.5 MB |
  | Okanagan (2 x 1.5 degrees) | 7 | 5,456 | 0.23 s | 0.85 s, 3.1 MB |
  | Southern BC (14 x 4.8 degrees) | 7 | 117,442 | 0.61 s | 2.6 s, 10.5 MB |
  | All of BC (25 x 11.8 degrees) | 6 | 70,747 | 0.66 s | 2.9 s, 12.1 MB |
  | All of BC | 7 | about 415,000 (estimate) | refused | |

  Finding all of BC's 492,555 resolution 7 hexagons and counting them
  took 1.9 s and 220 MB more memory, and the map only shows resolution 7
  when zoomed in, so such a box is not a normal request.
- **Errors (400):** no area at all, both `area=` and the edges, bad area
  text (each case with its own message, naming the shape: "The polygon
  ..." or "Shape 2 (a box) ..."), a missing or non-numeric edge, an edge
  outside -180 to 180 or -90 to 90, west not less than east, south not
  less than north, `res` not 4 to 7, a shape below the minimum, an area
  over the maximum or with too many points, a bad filter, status, sort or
  year range, a rank not named, or `species=` with a list option or a
  rank. A rank no species has, or a species key with no card, gives 404.

`GET /api/export/area` takes the same parameters minus paging (but refuses
`species=` with 400: there is no CSV for one species in an area, decided
on 2026-12-06; the species panel's GBIF link gives its records) and gives the
whole list as a CSV file, as the other downloads do (see "The CSV
downloads" above). Its second header line says how many hexagons touch the
area and their size ("45 hexagons of about 36 km² each"), then the area:
an old request's box as before ("the box west -123.3, south 49.1, east
-122.9, north 49.4"), else its one shape ("a box west ...", "a polygon
with 6 points within west ..., south ..., east ..., north ...", the box
around it) or its shapes numbered ("2 shapes (1: a box ...; 2: a polygon
...)"), at most 10 of them and then "and N more shapes, each written out in
the gbif_link column", so the line stays readable; then the other options
used; the file is named for example `bcbn_species_area_2026-11-09.csv`,
with the rank name and the years when there are some
(`bcbn_species_area_Chordata_2000-2020_2026-11-09.csv`).

**Hexagon sizes, not resolutions.** Nothing a visitor reads names H3's
resolution number: the pages, the files and the API's messages a page may
show (a box too small or too big) give the hexagons' size in km² instead,
written the same way everywhere (one decimal below 10 km², else the nearest
km²: `km2Text` in `frontend/src/HexagonPanel.jsx`, `km2_text` in
`backend/api/export.py`). The hexagon download's second line gives the
hexagon's own size ("species in H3 hexagon 861298d4fffffff, a hexagon of
about 29 km²"). The resolution stays where only the program uses it: the
address (`area_res`), the API's parameters (`res`) and their error messages,
and the code.

### The reserve layer and reminder

Option A of the November 2026 proposal: whenever a hexagon or an area of interest
touches a First Nations reserve, the answer says so (`backend/api/reserves.py`).

- `GET /api/reserves` (no parameters) gives the map layer: every reserve's
  outline with `alcode` and `name` only, and `source` (title, publisher,
  licence, the note that the outlines are not to be used for defining
  boundaries, the shapefile, the latest revision date, the build date).
  About 1.1 MB, sent gzipped (about 270 KB). Without the reserve files it
  answers `{"available": false, "source": null, "outlines": null}`.
- `GET /api/hexes/{cell}` (both panels) and `GET /api/area` have
  `reserve_names`: the names of the reserves the hexagon, or any of the
  area's hexagons, touches, sorted, each once (empty when none).
- Their downloads (`/api/export/hexes/{cell}`, `/api/export/area`) end
  header line 2, after the list's options and the note on the `records`
  column, with a full stop and "This area includes First Nations reserve land
  (NAMES). Some of these records may have been collected on reserve land.
  Consider how the data were collected, and follow Indigenous data
  governance principles such as OCAP and CARE. See the Indigenous data
  sovereignty page of the site." when
  the list is not empty, still with exactly 4
  header lines. It names at most 10 reserves (`RESERVE_NOTE_MAX_NAMES` in
  `backend/api/export.py`), then "and N more reserves" ("and 1 more
  reserve" for one); `reserve_names` in the API answers always has them
  all. Dataset and rank downloads do not change.
- The site's panels (`ReserveReminder` in `frontend/src/HexagonPanel.jsx`)
  show the same words under the title "First Nations reserve land", with at
  most 5 names, then a link to the Indigenous data sovereignty page. The map's switch
  is labelled "First Nations reserves" and the footer credit starts "First
  Nations reserve outlines:", since "Reserves" alone means little to most
  visitors. This wording is a placeholder for the steering committee
  (Evan, 2026-11-10): it asks users to consider how the data were collected
  and Indigenous data governance, and does not tell them to contact a
  Nation, which could flood Nations with requests they have no capacity
  for.
- The rule is `RESERVE_REMINDER_RULE` in `backend/api/settings.py`: `"A"`
  (the default) names reserves at every hexagon size; `"B"` only at the two
  smallest (res 6 and 7), with empty lists at the larger sizes. Any other
  value stops the API.

Privacy: nothing takes a reserve as input (no endpoint, parameter, filter
or download is about one; `tests/test_reserves.py` goes through every
route to check), and `reserve_cells.parquet` is read into a Python lookup
from cell to reserves, never into a DuckDB table, so it cannot be joined to
records, species or datasets. Its only use is naming the reserves of
hexagons the visitor already chose.

### The Native Land territory layer

A switch on the species map, "Indigenous territories (Native Land)", under
the "First Nations reserves" one, shows Native Land Digital's territories
(native-land.ca) in and around BC (Evan agreed, Dec 15, 2026). Native
Land's terms (read Dec 15, 2026) allow non-commercial research and
education use, forbid storing or distributing their data without
permission and altering boundaries, and ask for a credit to "Native Land
Digital" with a link, an acknowledgement that Indigenous communities are the
rightful stewards of their data, and a note that the map does not represent
official or legal boundaries. So:

- `GET /api/native-land/territories` (no parameters,
  `backend/api/native_land.py`) asks Native Land on every request, by area
  (`POST https://native-land.ca/api/index.php` with `{"maps":
  "territories", "key", "polygon_geojson"}`, the last a FeatureCollection),
  for the territories that touch a simple box around BC (`BC_BOX`: west
  -139.1, east -114.0, south 48.2, north 60.0; Native Land answered HTTP 500
  for an earlier hand-drawn 19-point outline and 200 for this box, Dec 15,
  2026, and the box also brings in territories just across BC's borders,
  many of which cross them). Their answer is a list of GeoJSON Features
  (140 Polygons in a test of Dec 15, 2026, about 495 KB), which the API
  sends on byte for byte, with
  `Cache-Control: no-store`. Nothing is written to disk and nothing is kept
  between requests. The key comes only from `NATIVE_LAND_API_KEY` (see
  "Settings"); it goes in the POST body, never in an address, and is never
  logged or sent back. No key: 503 "Native Land layer is not set up on this
  server". Native Land slow (over 20 s), unreachable, answering with an
  error or with something that is not map data: 502 with a plain message
  ("Native Land did not answer in time.", "Native Land could not be
  reached.", "Native Land answered with an error (HTTP N).", "Native Land's
  answer was not the expected map data.", each followed by "Please try
  again later.").
- The switch is off by default and kept in the address as
  `territories=on`, like the reserves' switch. The page asks for the
  territories only when it is first switched on, once per page load, and
  keeps them in memory only (`frontend/src/nativeLand.js`); "Loading the
  Native Land layer…" shows while they load. If that fails, the map says
  "The Native Land layer could not be loaded." and the switch goes back
  off; switching it on again tries again.
- Only the territories that touch BC are drawn, and the map outside BC is
  faded while the layer is on (Evan's decision, Slack, Dec 15, 2026: the
  box around BC brings in about 140 territories, many reaching far into
  Alberta, Saskatchewan, Alaska and the US). The page keeps a territory
  only if its shape overlaps or touches BC's outline
  (`territoriesTouchingBc` in `frontend/src/nativeLand.js`), and keeps it
  whole, exactly as Native Land sent it; one that does not touch BC is
  dropped whole. No territory is cut or changed, as Native Land's Data
  Sovereignty Treaty says not to "Modify or alter Indigenous land
  boundaries". BC's outline is `frontend/src/geo/bc_boundary_gbif.wkt`, the
  polygon the GBIF download used, so the area the hexagons' records come
  from. The test is plain code in `frontend/src/bcOutline.js` (edges
  crossing, or one shape inside the other), since neither the API nor the
  front end has a geometry package that can do it; it is done in the
  browser, where the outline already is, so the API still passes Native
  Land's answer on unchanged. The fade is a white fill at opacity 0.6
  (`OUTSIDE_BC_FADE_OPACITY`) over the whole map with BC cut out as a
  hole, above the territory lines and names and under the reserves and the
  area's outline; lines outside BC stay visible under it. With the layer
  off it is hidden and the map is as before.
- The outlines are a thin dashed dark green line (`#1b7837`), no fill, one
  colour for all rather than Native Land's own colours, which would clash
  with the hexagons. By CIEDE2000 the green is 46.3 from the closest step of
  the three ramps and 24.4 from the reserves' brown. The names, exactly as
  Native Land writes them, show from zoom 6, one per territory. Like the
  reserves, the layer cannot be clicked: a click opens the hexagon under it.
- A "?" beside the switch says: "Territories from Native Land Digital
  (native-land.ca). This map does not represent or intend to represent
  official or legal boundaries of any Indigenous nations. Indigenous
  communities are the rightful stewards of their data." While the layer is
  on, "Native Land Digital" (linked) is in the map's corner credits, and the
  species map's footer credits it with the same notes.
- The hexagon and area panels (all four: all species or one species, in a
  hexagon or an area) show an "Indigenous territories" note right below
  the reserve note, in the same box with a green bar, whether or not the
  layer is on (Evan's decision, Dec 15, 2026; draft wording in
  `frontend/src/territoryNoteText.js`). It names the territories whose
  shape overlaps or touches the hexagon (its h3 outline) or any of the
  area's shapes, exactly as Native Land writes them, sorted, at most 10
  then "and N more" (`frontend/src/TerritoryNote.jsx`). It uses the same
  loader as the layer, so the API is asked once per page visit; while
  loading, after a failure (503, 502) or with no overlap it shows nothing.
  The link to the Indigenous data sovereignty page appears once, in the
  reserve note when that shows, else in this one.
- It is in no CSV download, not in the reserve reminder and not on the
  Datasets page. The territory names are never in a CSV or the address:
  Native Land's terms do not allow passing their data on.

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

## Running the front end

The map lives in `frontend/`. It is a Vite + React app that draws the hexagon
aggregates over an OpenFreeMap basemap with deck.gl, with a species search box
that calls the species API. How to start it, with the API, is in "Running the
website locally" near the top.

`npm run build` writes a production bundle to `frontend/dist/`, and
`npm run preview` serves that build. The built site calls the API at `/api` on
its own address; where the API will run in production is not decided yet, so
that one setting is in `frontend/src/api.js` (`VITE_API_BASE` when building).

### The home page and the site's addresses

The site's address with no query opens the home page
(`frontend/src/HomePage.jsx`, added on 2026-12-15 at Evan's request in place
of the splash screen, a pop-up that faded by itself). It has a dark blue band
with the picture of BC in hexagons (`frontend/src/bc-hexagons.svg`, made by
`node tools/make_bc_hexagons_svg.mjs`; a logo, not data: every hexagon has
the same colour, decided on 2026-12-15), the heading and tagline, two big links
("Explore species occurrences" to the map, "Browse research datasets" to the
Datasets page), a smaller link to the Indigenous data sovereignty page, and
the species map's footer. Every word is in `frontend/src/homeText.js`, still
a draft for Evan to review.

Which page an address opens is decided by `readView` in
`frontend/src/route.js`:

| Address | Page |
| --- | --- |
| no query (`/`) | the home page |
| `?view=map` | the plain species map (the "Species map" tab and the home page's first link) |
| any map parameter (`species`, `cell`, `rank`, `area`, `year_from`, `reserves`, ...), with or without `view=map` | the species map, so links made before the home page open exactly as before |
| `?view=datasets...` | the Datasets page (unchanged) |
| `?view=indigenous` | the Indigenous data sovereignty page (unchanged) |
| an unknown `view`, or only tracking parameters (`utm_*`, `fbclid`, `gclid`, `msclkid`) | the home page |

The map writes its own plain address as `?view=map`, never an empty query,
which would now be the home page: `mapSearch`, `withYears` and
`withReserves` all go through `mapAddress`, which keeps `view=map` only when
nothing else in the address belongs to the map (`?species=49JFH` stays as it
was). `sameAddress` treats `?view=map` and an empty query as the same plain
map. In the top bar, "BC Biodiversity" links to the home page; on screens
760 px wide or less, where the name is hidden, a short "Home" link takes its
place. At 480 px or less the top bar's links get a little smaller and the bar
wraps to a second line if they still do not fit.

The overview map reads `frontend/public/data/bc_hex_r4.csv.gz` to
`bc_hex_r7.csv.gz`, one per zoom tier, which are produced on the server by
`backend/pipeline/gbif/build_hex_aggregates.py`, copied to the Mac by hand and
committed. They are plain files, so the overview map works with no API behind
it; only the species search and the year filter need the API, and say so if
they cannot reach it.

Clicking a hexagon opens its panel (`frontend/src/HexagonPanel.jsx`, from
`GET /api/hexes/{cell}`) in the side panel where the species card goes, and
outlines the hexagon on the map. Both kinds give the hexagon's own area
("Hexagon of about 5.2 km²", from `h3-js`), never its resolution number. On the overview the panel lists every species in
the hexagon: its records and species for the chosen years, and its species,
50 at a time, each name opening that species' card and map. The list works
as a rank card's (`frontend/src/SpeciesListControls.jsx`, shared by both): a
box to filter by name, a Sort menu (most records first, fewest records
first, scientific name A to Z, English name A to Z), BC status boxes (Red,
Blue, Yellow, Exotic, No status), each with how many species it would show,
and the line "A species counts if it, or any subspecies or population of
it, has the status." under them; "51 to 100 of 2,073 species that match"
above the list; and the Datasets page's numbered page buttons under it
(`frontend/src/PageButtons.jsx`, moved out of the Datasets page so both use
it). The options are in the address, so a filtered list can be shared: `q`,
`sort`, `status` (repeated) and `page` for a rank card, and the same with
`cell_` in front for a hexagon's panel, since the panel can cover a rank
card with its own list. Changing them replaces the address entry (keeping
its history state, so the x's and Back work as described below); another
hexagon or rank keeps the order and statuses chosen and starts with no
name filter, on page 1. On a species map the panel is
about that species alone ("Turdus migratorius in this hexagon"): its records
for the chosen years with the first and last year, a small bar chart of
records per year (`frontend/src/YearBars.jsx`, with the numbers as a table
under it), the records with no date noted as on the maps, or "No records of
... in this hexagon"; a link "See these N records on GBIF" (a new tab; see
below); and a link "Show all M species in this hexagon", which switches to
the overview for the same hexagon as a new address entry, so Back returns
to the species panel (the x on the overview's panel then closes it in
place). When the sensitive-species rule hides the species at this size, the
panel shows nothing about its records. The GBIF link
(`frontend/src/gbifLinks.js`) is an occurrence search with
`checklistKey=7ddf754f-d193-4cc9-b351-99906754a03b` (the Catalogue of Life:
our species keys are ids in it, and without it GBIF finds nothing),
`taxonKey` once for the card's key and once for each key merged into it,
`geometry` the hexagon's outline as WKT (longitude first, closed,
counter-clockwise), `occurrenceStatus=PRESENT` (as in our download) and
`year=from,to` when a range is chosen. These parameters were checked
against GBIF's occurrence API on 2026-11-03 (the robin in one resolution 7
hexagon in Victoria: GBIF 1,492 records, ours 1,455; 2000 to 2020: GBIF
372, ours 383; without the checklist, 0). The gbif.org search page reads
the same parameters: Lucia opened that hexagon's link for 2000 to 2020 by
hand on 2026-11-03, and it showed Turdus migratorius, the years 2000 to
2020, one location filter around 48.43N 123.35W and 372 results, the same
as the API. The panel says GBIF shows its current data,
without our snapshot's cleaning, so its count may differ a little. The
overview's and a rank map's panel (every species in the hexagon) has one
link "See these records on GBIF" with the same parameters and no
`taxonKey`, so GBIF shows every species in the hexagon, for the years
counted (`gbifCellSearchUrl` with no keys). A rank, a name filter or a BC
status filter cannot go in the link (the site has no GBIF key for a rank
yet; the other two are our own), so when the list has any of them a note
names what the link leaves out (`gbifLeftOutNote`), for example "GBIF
shows every species in the hexagon: the link leaves out this list's genus
Turdus." Checked against GBIF's occurrence API on 2026-11-10 for the
hexagon of about 30 km² by Whistler (8628da99fffffff): all years GBIF
1,022 records, ours 1,002; 2000 to 2020 GBIF 422, ours 428. (gbif.org
blocks headless browsers, so the page itself needs checking by hand.) The
species card's link to all of the species' BC records on GBIF
(`gbifBcSearchUrl`) uses the same parameters with no year, and as its
geometry the polygon our GBIF download used, unchanged:
`frontend/src/geo/bc_boundary_gbif.wkt`, a copy of the file
`make_gbif_boundary.py` wrote for download 0009771-260928105237408 (see
`frontend/src/geo/README.md`; a test checks its SHA-1). That link is
about 6,200 characters (6,209 for Sockeye Salmon). The GBIF API refuses
an address that long (it took 3,500 characters and refused 4,000 when
tested on 2026-11-09), but www.gbif.org opens it: for Sockeye Salmon
(49JFH) it showed 170,767 records, against 168,427 on the card. The side
panel shows one thing
at a time: the hexagon panel when the address has `?cell=<H3 id>` (on a
species map the card is only covered, and comes back when the panel
closes), else the species card, else a rank's card (see below). History: the first click (no `cell` in the
address yet) adds an address entry, so Back closes the panel and returns to
what was there before; further clicks while the panel is open replace that
entry, so clicking hexagon after hexagon does not fill the history; opening
a species from the list adds an entry, so Back returns to the list, and the
card shows a "Back to this hexagon's species" link that does the same; the
panel's x acts like Back when a click in this visit added the panel's entry
(marked in the history state), so no dead entry is left, and removes `cell`
in place when the panel came from a shared link, with nothing to go back
to; picking a species in the search box replaces the entry, as before, and
closes the panel. A shared link with
`cell` opens the map at that hexagon, at a zoom that shows hexagons of its
size, and while a panel is open the map stays on the hexagon rather than
moving to a newly opened species. The page tests the history rules on a
real browser history (`frontend/tests/AppHexagon.test.jsx`).

**Create an area of interest (the area search).** A "Create an area of
interest" button sits with the map's controls at the top left, on every
map: the overview, a rank map and, since 2026-12-06, a single species' map
(see "An area on a single species' map" below). It opens a small panel
(`frontend/src/AreaOfInterest.jsx`, as in the mockup Lucia approved on
2026-11-17; heading changed 2026-11-26): "No area yet", "Your area" or
"Your area: N shapes" at the top; for one shape, only what it is ("Box",
"Polygon (6 points)") with no x (Clear area removes it); for several (a
pasted MULTIPOLYGON or an old link), the list of shapes ("Shape 1: box",
"Shape 2: polygon (6 points)", ...) each with an x that removes it; the "Draw" tab with "Box" and "Polygon" buttons, the
"Paste" tab and the "Upload" tab, then
"Previous area" (goes back to the area before its last change) and "Clear area"
(removes it all), and "Close". Since 2026-11-26 the area is one shape at a
time, as Evan asked on 2026-11-18: a new box, a finished polygon or a paste
replaces the current area (a cancelled polygon leaves it as it was), and
the panel says "A new shape replaces the current area." One paste may still
give several polygons (a `MULTIPOLYGON` or a `FeatureCollection`), and an
old link of several shapes (`area=b:...;b:...`) still opens with all of
them. "Previous area" goes back in the history to the entry just before the area's
last change (a shape drawn, pasted or removed, or a size picked;
`areaSince` in the history state, `areaBackSteps` in
`frontend/src/route.js`), so Forward redoes it. It is offered only when
that step brings back an earlier area that is not empty; otherwise it is
greyed out, with the tooltip "No previous area": with no area yet, after
the first shape drawn or pasted when there was no area (going back would
only show no area, as "Clear area" does), on a shared link's area not
changed yet, back at the first area, and after "Clear area" (which takes
the area out of the history, so nothing earlier is left). Since 2026-12-06
the species is part of it too: "Previous area" is offered only when the
entry it goes back to shows the same species as now, or no species on
both sides (`areaSinceSpecies` in the history state, the species of that
entry), so it never moves between a species' map and the overview, nor
from one species to another. After switching species (opening one from a
list or the search box, or picking another) it is greyed out until the
area changes on that species' map; going back then stays on it. With no
species at all it works as before. After a paste, and when a
shared link with an area opens, the map moves so that every shape is in
view, however far apart (`fitMapToShapes` in `frontend/src/HexMap.jsx`, from
`shapesBounds` in `areaLayers.js`), leaving room for the controls and panel
at the top left and the panel at the right, as measured on the page
(`panelsCover`, `areaFitPadding`; on a screen too narrow for both, the usual
small margins). It does not move after a box or polygon is drawn (already
in view), nor on the browser's own Back or Forward. After "Previous area",
the map moves the same way to show the area it brought back (`fitMapTo` and
`backFrom` in `frontend/src/App.jsx`); "Clear area" leaves the map where it
is. Opening a species or a rank while an area is shown (from a list, the
search box, a classification line or a link) does not move the map to its
range as it otherwise does: the area stays in view, and a link with an
area, with or without a species or a rank, opens fitted to the area (since
2026-12-06).

The "Paste" tab (`frontend/src/areaPaste.js`) takes polygons as WKT
(`POLYGON`, `MULTIPOLYGON`, optionally `SRID=4326;` and a Z or M number,
which is left out) or GeoJSON (`Polygon`, `MultiPolygon`, a `Feature` with
one, or a `FeatureCollection` of them), longitude then latitude in degrees
(WGS 84), each ring closed or not. "Fill in an example" puts a polygon of
about 14,000 km² around Kamloops in the box. "Use this shape" puts every polygon in
place of the area as a polygon shape (`p:...` in the area text, a pasted rectangle staying a
polygon), its corners rounded to 4 decimals as drawn ones are, all in one
address entry, so the back button takes the whole paste away; like a box
or polygon drawn, it is at Auto (below). It is all
or nothing: if any part is refused nothing changes, the text stays in the
box and the reason shows under it, naming the shape by its place in the
paste ("Shape 2 (a polygon) has a hole; holes are not supported yet."). It
refuses empty or unreadable text, other geometry types, holes, a GeoJSON
`crs` or WKT `SRID` other than WGS 84, points outside -180 to 180 and -90 to
90 (which also catches metres and latitude first), and then, with the API's
own checks and words (`areaTextProblem` and `shapesProblem`), crossing
edges, fewer than 3 points, the 180th meridian, more than 250 points in the
area, a shape too small and an area too big. At most `PASTE_MAX_CHARACTERS`
(200,000) characters are read; on a laptop the slowest text that size took
about 30 ms. A shape outside the hexagons our data covers (the sea, or
outside BC) is added like any other: the panel says "0 records of 0
species" and "No species in this area.", the CSV button is greyed out, and
the GBIF link still searches the shape, where GBIF may well have records
(BCBN's data is BC only). The "Upload" tab (`frontend/src/areaUpload.js`,
Evan's request of 2026-11-10, GeoJSON only for now) takes a `.geojson` or
`.json` file, read in the browser only (never sent to the API or stored),
and puts its text through exactly the same checks as a paste, so a good
file shows the area at once as one history entry. Before that it refuses
other file types, files over the same 200,000 characters (suggesting
simplifying the shape in a GIS program), files that cannot be read as text
or JSON, and a `crs` other than WGS 84 (coordinates are never converted).
The tab's "Loaded <file>" or "Not used: <file>" line (with its reason) is
about the area just after that upload only, and goes as soon as the area
changes in any other way (Previous area, Clear area, drawing, a paste, a
shape's x, or the address, such as the browser's back button).
"Box" starts drawing: the
map stops panning and zooming by drag (MapLibre's drag pan, rotate, touch
zoom, box zoom and double-click zoom are switched off), the cursor is a
crosshair (set through deck.gl's `getCursor`, which would otherwise put its
own back), the hover box is hidden, and the hint "Press and drag on the map
to draw a box. Esc to cancel." shows; dragging with the mouse or one finger
draws the box, Esc, "Box" again or closing the panel cancels, and so does
any change of page (Back or Forward, a link, another hexagon, area, species
or rank), so the map never stays in drawing mode on a page it was not
started on.

"Polygon" (`frontend/src/areaPolygon.js`; added 2026-11-17) draws a
polygon point by point. The hint "Click to add points. Click the first
point, press Enter or double-click to finish. Backspace removes the last
point, Esc cancels." shows, the cursor is a crosshair and the hover box is
hidden, but dragging still pans the map (MapLibre gives no click for a
drag, so a drag adds no point); only double-click zoom is off. Each click
adds a point, rounded to 4 decimals as a box's corners are (a click that
rounds to the last point adds nothing, which is what a double-click's two
clicks do); the map draws the points (the first larger), the edges so far
and a dashed line from the last point to the mouse, as a MapLibre source
(`area-polygon`) added after the shapes' outline. A click within
`CLOSE_PIXELS` (10) pixels of the first point closes the polygon; this is
checked before `pointWouldCross`, which counts the first point as touching
the first edge. Enter, a double-click and the panel's "Finish" button (for
touch screens, beside "Undo point" and "Cancel") close it too. A point that
would make two edges cross or touch is not added ("That point would make
two edges cross, so it was not added."), closing is refused when the
closing edge would cross ("Closing the polygon here would make two edges
cross. Remove the last point (Backspace) or add another."), and a polygon
needs at least 3 different points ("A polygon needs at least 3 different
points."). When 20 points or fewer are left before the area's 250-point
limit (all of it for the polygon, which replaces the area's shapes), the
hint adds "N points left before the area's limit of 250."; at the limit a
point is not added ("A polygon can have at most 250 points, so no more can
be added. Finish the polygon or remove a point."). Backspace or "Undo point" removes the last
point and Esc or "Cancel" drops the polygon, neither changing the area or
the history; the keys are left alone while typing in a field. A finished
polygon goes through the same checks and messages as every other shape
(`addPolygon` in `App.jsx`: the API's checks, then Auto or the size
picked); if refused, drawing goes on with the reason in the panel, so it
can be fixed. Once added it is one shape (`p:...` in the area text) and
one history entry, outlined like a box. "Box", the "Paste" tab, closing
the panel, "Clear area" and any change of page cancel it.

Whenever the address names a hexagon, the map shows it as it
was when clicked: it moves to the hexagon when it is off screen and zooms
to hexagons of its size when the map shows another size (`HexMap.jsx`),
so the panel and the outline on the map always agree. A box's
edges keep 4 decimals (about 11 m). The hexagons the area selects are those
that overlap any shape even by a corner, each once (`shapesCells` in
`frontend/src/areaShapes.js`: h3-js `polygonToCellsExperimental` with
`containmentOverlapping`, the corners as `[lat, lng]`, exactly as the API
finds them), all at one size, which does not depend on the map's zoom
(`frontend/src/areaSize.js`). "Auto", the default, prefers hexagons of
about 7 km (`AUTO_PREFERRED`; `autoSizes`): it starts at about 3 km only
when a shape is small (under `AUTO_SMALL_SHAPE_KM2`, 4 average hexagons of
about 7 km, 144.5 km², so it would show as only a hexagon or two), and
moves to the larger sizes (about 20, then 52 km) only when the area is too
big for the size it started at (over `MAX_AREA_HEXAGONS` hexagons). The
line at 144.5 km² is the old minimum at about 7 km: since the minimum
became the same at every size (2026-11-26) it is kept only as Auto's
choice, so Auto chooses as before; the one change is that a small shape in
an area too big at about 3 km now moves up to the larger sizes instead of
being refused. About 7 km
reads well on the whole map at most zooms, where about 3 km becomes specks
seen from far out, and the map shows the area's size everywhere (below).
For example: a box around Kamloops (about 979 km², 45 hexagons) gets about
7 km; most of BC (70,747 hexagons) too; a box of about 100 km² gets about
3 km, and so does any area holding one; two boxes over North America
(over 200,000 hexagons together at about 7 km) get about 20 km. (Before
2026-11-17 Auto took the smallest size that passed, so most areas got
about 3 km.) It chooses again whenever a shape is removed, the
whole area recounted at the new size; if no size works (a shape too small
even at about 3 km, or the area too big even at about 52 km) the shape is
refused with that size's message. The panel's "Hexagon size" choice shows
"Auto (about 7 km)" (the size it chose) and the four sizes ("About 52 km", ...); a size picked is kept until
it is changed, the area cleared, or a new box, polygon or paste replaces
the area, which then goes back to Auto (Back brings the old area back with
its own size; a new shape is checked at Auto). A size that does not pass is refused with the API's message
alone: with one minimum for every size only an area too big can fail at
one size and pass at another, and that message already says to use larger
hexagons (the page's old hint "Or choose smaller hexagons." is gone).
Changing the size is one history step.

**The map is locked to the area's size.** While an area has at least one
shape, the whole map shows
hexagons of the area's size at every zoom, instead of changing size with
the zoom (`lockedResolution` in `frontend/src/areaLayers.js`; `HexMap.jsx`
uses it as its resolution). It follows the area: when Auto chooses another
size, or the visitor picks one, the whole map changes with it, and after
"Clear area" the size follows the zoom again. A rank's map and a single
species' map are locked too (the API is asked for their map at the area's
size; a species' map keeps its own pink to purple scale). So every map hexagon is either one of the area's or
not: the area's keep their colours, every other one keeps 30% of its
opacity (`FADED_SHARE` in `HexMap.jsx`, the one constant to change for
more or less fading; 20%, 30% and 35% were shown to Lucia on 2026-11-17),
and hexagons with no records are not drawn, as everywhere on the map, so
the basemap shows through. The label at the top left says "Hexagons ~7 km
(the area's size)" and the legend adds "While an area is shown, the whole
map uses its hexagon size, about 7 km, at every zoom. Clear the area to go
back." (`hexagonSizeText`, `areaLegendNote`), with the real size; the
panel's "Hexagon size" is unchanged. A hexagon of another size opened
while the map is locked (for example from a link made before the area) is
moved to without zooming, as zooming would not change the size. The white
hexagon edges follow the locked size on screen (none below about 20
pixels, see below).

The only outline of an area is that of its shapes, the boxes and polygons
the visitor made: a dark solid line on a wider white one (`SHAPE_OUTLINE`),
so it reads on light and dark hexagons of either scale, at every zoom (and
the box being dragged, beside them). It is a MapLibre line layer, added
again whenever the area changes so it stays above the hexagons (bottom to
top: the basemap's own layers, the map's hexagons, which deck.gl draws just
under the basemap's place names, the place names, the country, province and
state borders, the Native Land territory outlines and names, the white
fade outside BC (only with that layer), the reserve outlines and names, the area's shapes and a
polygon being drawn, and on top the open hexagon's outline, which deck.gl
puts back on top each time it updates). A shared link fits the shapes in view
(`shapesBounds`).

Country, province and state borders come from the basemap's own
OpenMapTiles boundary data (no data file of ours): two MapLibre line
layers, a light grey line (gray70, `#b3b3b3`, Evan's choice of 2026-12-07)
on a white casing (`frontend/src/borders.js`),
are drawn above the hexagons on every species map, under the Native Land
territories, the reserves, the area's shapes and the open hexagon's outline. They draw admin levels 2 (countries) and 4 (provinces
and states), leave out sea borders and keep disputed ones.

Measured on 2026-11-17 in headless Chrome: drawing a box at the widest
zoom, the longest frame from letting go until the locked map is drawn (the
size chosen, the hexagons found, the map switched) was 100 to 117 ms for a
small box (about 96 km², 33 hexagons of about 3 km) and 100 ms for a large
one (about 110,000 km², 3,656 hexagons of about 7 km); adding a small box
to the large one, which moves the whole map to about 3 km, 150 ms.
Panning stays at 60 frames a second, at the widest zoom and at about 20 km.
The whole map at one size is drawn at 60 frames a second at every size
(73,723 hexagons at about 3 km); for all years every size is already
loaded, so switching takes about 20 ms, and a year range or a rank at
about 3 km arrives from the API in 0.3 to 0.4 s.

History: in step 9 (commit ef0bc89) the map kept following the zoom and
drew the area's own hexagons on top of faded larger ones, with a grey fill
for the area's empty hexagons; seen from far out the area's hexagons were
specks and the grey covered the basemap, so it was replaced by the lock.
Its measurements, the longest frame after adding a shape (each area
pasted as one polygon at the widest zoom, hexagons of about 3 km), which
also hold for the lock, as the outline around the joined hexagons (h3-js
`cellsToMultiPolygon`, 0.8 to 1.1 s near the largest area allowed) is
gone:

  | Area (hexagons of about 3 km) | Before step 9 | Step 9 |
  | --- | --- | --- |
  | 1,347 hexagons | 0.15 s | 0.10 s |
  | 25,039 hexagons | 0.50 s | 0.15 s |
  | 170,414 hexagons | 2.8 s | 0.57 to 0.58 s |

Panning and zooming stayed at 60 frames a second.

A shape the API would refuse is not added: smaller than `MIN_AREA_KM2`
(about 20.6 km²), an area touching more than `MAX_AREA_HEXAGONS` (200,000)
hexagons, more than `MAX_AREA_POINTS` (250) points, and so on. The panel
shows why, in the API's own words ("Shape 2 (a box) is about 9.9 km²,
smaller than the minimum of 20.6 km². Draw a larger box."; `areaTextProblem` and `shapesProblem` in
`areaShapes.js`, copies of `backend/api/area.py` that a back end test runs
with node, message for message). The old wording of `area.js` ("This box is
about ..., zoom in first for smaller hexagons") is gone, so the page, the
API and the CSV say the same thing.

The area panel (`frontend/src/AreaPanel.jsx`, from `GET /api/area`) takes
the side panel like the hexagon panel: "Species in this area" (on a rank
map "Genus *Turdus* in this area", only that rank's species), what the
area is and the hexagons it touches: for one shape the box's (or polygon's)
size in km² as before ("A box of about 979 km² touching 45 hexagons of
about 36 km² each."), for several "2 shapes touching 79 hexagons of about
36 km² each." (boxes around Kamloops and Prince George at resolution 6; the
size is always one average hexagon at the area's resolution, as for one
shape, and shapes can overlap, so no total size is given), the line "It
counts the whole of every hexagon the box touches, so the area counted is
larger than the box." ("the shapes touch ... than the shapes" for several), the records and species for the years with the records a year
range left out, the species list with the hexagon panel's controls
(`SpeciesListControls`, page buttons), a Download CSV button
(`GET /api/export/area` with the same options, no paging), and "See these
records on GBIF": a GBIF search of the shapes themselves (one `geometry`
per shape), every species, for the years counted (`gbifAreaSearchUrl` in
`frontend/src/gbifLinks.js`, the same link as the API's `area_gbif_link`),
with the notes "GBIF searches only the box you drew. Our numbers include
every hexagon the box touches, so GBIF usually shows fewer records." ("only
inside the shapes you drew ... the shapes touch" for several) and
`GBIF_COUNT_NOTE` (and on a rank map that GBIF shows every species in the
area, not only that rank). Right under the link, always: "BCBN's data
covers BC only; GBIF also shows records outside BC." (an area can reach the
sea or another province, where BCBN has no records but GBIF does). The panel and the CSV ask the API with the
area text (`area=`, `areaQuery` in `frontend/src/api.js`). If the API counts a different number of hexagons
than the map found, the browser's console says so. The hexagon panel and
the area panel share their loading (`useListAnswer` in
`frontend/src/HexagonPanel.jsx`).

**An area on a single species' map** (Evan asked on 2026-11-10 for
species plus years plus place; built 2026-12-06). On a species' map the
area can be made with Draw, Paste or Upload as anywhere else, and stays
when a species is opened over it. The map shows it as on the other maps:
its outline, the hexagons outside it faded, the size locked to the area's;
the legend keeps the species' numbers for all of BC and adds the area's
line (`areaLegendNote`), with no numbers for the area. The area panel
(`AreaSpeciesPanel` in `frontend/src/AreaPanel.jsx`, from `GET
/api/area?species=`) is then about that species alone, and sits on top of
the species card, as it does over a rank card; its x shows the card, and
"Show area" brings the panel back. It shows the species' names and BC
status, the area's size and the whole-hexagon line, "N records in this
area, 2000 to 2026, in X of the area's Y hexagons." (or "all years"), the
first and last year, the chart by year and the note on records with no
date (with a year range "N records with no date are not counted.", as on
the species card), or "No records of ... in this area", or, for a species
the sensitive-species rule hides at that size, "Records of this species
are not shown for this area."; "See these N records on GBIF", the API's
link for the species' keys inside the area's shapes for the years, with
the area panel's three notes; the reserve reminder; and "Show all species
in this area", which leaves the species for the area's full list with the
same area and years, as a new address entry (its link is the same
address). There is no Download CSV for one species in an area (decided
2026-12-06): the GBIF link gives the records. While the answer for
another year range loads, the panel says "Loading this species in this
area..." rather than show the old numbers. Closing the species card (once
the area panel is closed) goes back to the overview with the area panel
open again, showing the area's list.

The address holds the area as its area text, `area=b:-120.6,50.55,-120.1,50.8;b:-123,53.8,-122.5,54`
(written with its colons and semicolons as they are), with `area_res=6` only
when a hexagon size was picked (none for "Auto"), and its list options
as `area_q`, `area_sort`, `area_status` and `area_page` (`readArea` and
`mapSearch` in `frontend/src/route.js`; for example
`?rank=phylum&kingdom=Animalia&phylum=Chordata&area=b:-120.6,50.55,-120.1,50.8&area_res=6&year_from=2000&year_to=2020`),
so a shared link opens the same shapes, fitted in view. An old link's
`area=west,south,east,north` opens as one box, and its `area_res` (every
old link has one) as a size picked, so it opens exactly as before; an
address whose area text the API would refuse, or whose shapes fit no size
at Auto, opens with no area.

**The area stays until it is cleared.** Once drawn, the area (its shapes'
outline, its hexagons and the faded map around them) stays on the map and in the
address until the panel's "Clear area" removes it; a new box drawn anywhere
on the map, a finished polygon or a paste replaces it, at Auto (one refused
keeps the area as it was and says why), a shape's x removes one of an area
of several, and "Previous area" goes back to the area before the last
change. Every other move
keeps it: clicking a hexagon opens that hexagon's panel on top of the area
panel, which stays loaded under it; opening a species (from the area's
list, a hexagon's list or the search box) keeps the area, shown on the
species' map with its panel about that species (see "An area on a single
species' map" above), and closing the card or Back returns to the area's
list; opening or closing a rank and changing the years keep it
too. The area panel's x only closes the panel (`area_panel=closed` in the
address); the map's "Show area" button (shown while the panel is closed
and no hexagon's panel is open) opens it again. "Show area" was chosen
over clicking inside the selection, because a click on a hexagon already
opens that hexagon's panel. What Back does (`frontend/src/App.jsx`):

| After | The address entry | Back then |
| --- | --- | --- |
| Drawing the first box | added (closes an open hexagon panel) | returns to before the box (an open hexagon panel comes back) |
| Drawing another box (anywhere on the map), a polygon or a paste | added, the new shapes in place of the area, at Auto (closes an open hexagon panel) | returns to the area before, with its size |
| A shape's x (an area of several shapes) | added, without that shape | returns to the area with the shape |
| The panel's "Previous area" | none: goes back in the history to the entry before the area's last change (only on the same species, see above) | Forward redoes the change |
| Changing the area's list | replaced | the same |
| Clicking a hexagon over the area | added (marked `PANEL_FROM_CLICK`); another hexagon replaces it | returns to the area panel; so does the hexagon panel's x |
| The area panel's x, or "Show area" | replaced | returns to before the box (the panel being closed is not a step of its own) |
| Opening a species from the area's list | added; the area panel shows that species in the area, over the card | returns to the area's list; the card also offers "Back to this area's species" |
| "Show all species in this area" (a species' map) | added, without the species | returns to the species in the area |
| "Clear area" right after drawing (nothing opened since) | goes back to the entry from before the box | returns to what was there before that |
| "Clear area" with a hexagon's panel or a rank opened over the area | goes back past every entry holding the area, then adds the address without it (a hexagon's panel stays open) | the same as the hexagon panel's x: the map as it was before the box, never the cleared area |
| "Clear area" on a shared link's area | the link's entry, and any entry added since, become one entry without the area (a hexagon's panel stays open) | leaves the page, as from the link |

"Clear area" takes the area out of the history, not only out of the
address: every entry that holds an area records how far it is from the
entry before the area began (`withAreaHistory` and `clearAreaMove` in
`frontend/src/route.js`), so neither a panel's x nor Back can bring a
cleared area back, whatever shapes it had along the way. Forward cannot either once a hexagon's panel or a rank
was open; right after drawing, Forward can redo the box, as for any Back.

**Download CSV.** Four lists have a "Download CSV" button (the area panel's,
described above, as well as these three)
(`frontend/src/CsvDownload.jsx`) for the CSV downloads of the API (see "The
CSV downloads" above): the Datasets page, under the result count, for the
current search, filters and order; a rank card, above its species list, for
that list with its name filter, BC status filter, order and the year range;
and a hexagon's panel, above its species list, on the overview and on a
rank map (only the rank's species), with its `cell_` options and the year
range. A species map's panel has none: it is about one species, and the API
refuses `species=` there; nor has the area panel on a species' map (no CSV
for one species in an area, decided 2026-12-06: its GBIF link gives the
records). The button is a plain link to the export address,
so the browser downloads the file under the name the API gives and the page
never loads the file itself. It is greyed out and goes nowhere while the
list loads or when nothing matches, and is not shown when the list could not
be loaded. Nothing is written beside it: the file's own 4th line says how
to read it in R (`read.csv(file, skip = 4)`). The address is
built in one place in `frontend/src/api.js`: `datasetsQuery`, `rankQuery`
and `cellQuery` write a list's options the way the API takes them, the list
requests (`fetchDatasets`, `fetchRank`, `fetchCell`) add the page to them,
and `datasetsExportUrl`, `rankExportUrl` and `cellExportUrl` never do, so a
download always asks for exactly what its list shows, every page of it.
`frontend/tests/CsvDownload.test.jsx` checks that, and the three list tests
check where the button is and when it is greyed out.

While a species card is open, the map shows that species' own hexagons
instead of the overview (`GET /api/species/{key}/hexes?res=N`). It uses the same zoom tiers as the overview (resolution 4 to 7,
`frontend/src/zoomTiers.js`). Each resolution is fetched the first time its
tier is reached and then kept, so zooming back costs nothing. An answer that
arrives after the user has moved on is kept but not shown. When a species is
picked, the map moves to fit its hexagons beside the card, no closer than zoom
8. Closing the card brings back the overview at the current view. If the
species map cannot load, the legend says so and the card still works. The
legend gives the species name, the colours, the records and hexagons at the
current resolution ("964,801 records in 17,412 hexagons"), and the note that
the maps show recording effort. The hover box gives the number of records of
that species in the hexagon.

A rank (kingdom, phylum, class, order, family or genus) has its own page on
the species map, named by its full path in the address, one parameter per
rank and a missing rank left out:
`?rank=genus&kingdom=Animalia&phylum=Chordata&class=Aves&order=Passeriformes&family=Turdidae&genus=Turdus`
(`readRank` and `mapSearch` in `frontend/src/route.js`), so it can be
shared, and Prunella the plant and Prunella the bird are two pages. Its
card (`frontend/src/RankCard.jsx`, from `GET /api/ranks/{rank}`) sits where
the species card goes: the rank and the ranks above it, each a link to its page ("no order" for one
GBIF leaves out, not a link), its species, records and years in BC, the
next rank down with each name's species and records (most records first, 10
shown, "Show all" for the rest; each opens that rank; species missing that
rank are counted, not linked), its species, most records first, 50 at a
time (each opens its card), and a note that the classification comes from
GBIF and the species names from the Catalogue of Life. Its map is the
overview restricted to the rank's species (`GET /api/ranks/{rank}/hexes`),
with the overview's Species and Records toggle, colours and bins, a legend
that names the rank ("Species of *Turdus* per hexagon"), and a "Showing
genus *Turdus*" label at the top left whose x returns to all species. A
genus is written in italics, the other ranks in plain type
(`frontend/src/RankName.jsx`). Clicking a hexagon on a rank map lists that
rank's species in it ("Genus *Turdus* in this hexagon"), each opening its
card, with a link to every species in the hexagon. History, as on the
species map: opening a rank (picked in the search box, from a card's
classification line, or the next rank down), or a species from the rank
card, adds an entry, so Back returns to the card (the species card then shows a
"Back to genus *Turdus*" link that does the same); the rank's x (on the card
or the label) acts like Back when the rank was opened in this visit from
the plain map, else returns to all species in place, keeping an open
hexagon; hexagon clicks work as on the overview, with the rank kept in the
address. With a year range set, every number on the rank card counts only
those years, as the map does, and the card says so ("Every number on this
card counts only the records from 2000 to 2020, as on the map."), with how
many records with no date are not counted. The tests are in
`frontend/tests/RankCard.test.jsx`,
`frontend/tests/AppHexagon.test.jsx` and the rank parts of the map, panel,
route and API tests.

One year control, under the scale toggle (`frontend/src/YearFilter.jsx`),
applies to whichever map is shown. It starts on all years, so the site looks
as it always has until it is changed. It is two year boxes, an "All years"
button and, under them, a year slider with two handles (see below). The
boxes are applied on Enter or when the control is left, not on every
key; an empty box is an open end; a year outside the data or a backwards
range gets a message instead of a request. With a range set, the overview
comes from `GET /api/overview/hexes` instead of the shipped files, and the
species map is asked for that range. Answers are kept per map, range and
resolution, so going back to a range costs nothing, and a late answer for an
earlier range is never shown. While a new range loads, the previous map stays
up with "Loading hexagons...". The legend then gives the range and the totals
("467,303 records in 522 hexagons, 2000 to 2020") and how many records with no
date were left out. The range is in the address (`year_from` and
`year_to`, an open end left out), so a shared link or Back shows the same
years; it stays when a card, a rank or a hexagon is opened or closed, and
changing it replaces the address entry rather than adding one, like the
species list options. The hexagon panel, the rank card and the species
card follow it. The species card (`GET /api/species/{key}` with the same
`year_from` and `year_to`, counted from the same per-year table as the
rank card, `species_year`, summed from `species_hex.parquet`) then counts
its records and its first and last year for those years only, says that
records with no date are not counted, and its GBIF link searches those
years. The numbers the data has no per-year counts for (the GBIF datasets,
the GBIF datasets with the most records, the records from merged keys)
stay for all years: the API lists them in `all_years` and the card marks
them "(all years)". With no range the card is exactly as before.
The colour bins stay fixed, so maps for different years can be compared.

**The year slider** (asked for on 2026-11-25, built 2026-12-06;
`YearSlider` in `frontend/src/YearFilter.jsx`, positions in
`frontend/src/yearRange.js`) sits under the boxes: a first-year and a
last-year handle on one track, two native range inputs on top of each
other (no library). The data runs from 1784, but 99.4% of the records are
from 1950 on (96% from 1980, 89% from 2000; checked 2026-12-06), so the
track's leftmost stop is "Earliest" (no start limit, as an empty first
box), then one stop a year, evenly, from 1950 (`SLIDER_FIRST_YEAR`) to the
data's last year from `/api/meta`, whose stop is no end limit. Earlier
years are typed in the boxes: a first year before 1950 puts its handle on
"Earliest", and the line above the track shows the real years ("1900 to
2020"); a last year before 1950 puts its handle on 1950. Boxes and slider
follow each other both ways, and "All years" puts the handles at the two
ends. While a handle is dragged only that line changes; letting go applies
the range once, exactly as Enter in a box does (the address entry
replaced, the map, the legend, the panels and the cards asked once). With
the keyboard (arrow keys one year, PageUp and PageDown ten, Home and End
the two ends) it is applied 0.4 s after the last key. The handles never
cross; where they overlap, the first movement decides which one moves
(left the first year, right the last). Each handle is named "First year"
or "Last year" with its year as its value ("Earliest" at the left end).
The incomplete years (the note's rule below) are striped lighter on the
track. There is no live preview while dragging: an area's species list
takes up to about 1.2 s and the overview at about 3 km up to about 0.6 s
per range (measured 2026-12-06), and changing the address on every step
would be throttled by browsers.

A note under the year boxes says the most recent years are incomplete,
because records reach GBIF late. Which years it names is set in
`frontend/src/yearRange.js` (`INCOMPLETE_FROM_YEAR`, now 2025), from the
records per year in the download of 4 October 2026: 3.92 million in 2023,
4.18 million in 2024, then 0.68 million in 2025 and 0.48 million in 2026.
Recheck it after every new GBIF download.

All three maps use fixed log-scale bins (`frontend/src/colours.js`). Each bin
starts at the number shown in the legend, and the last bin has no upper limit:

| Map | Bins start at | Colours |
| --- | --- | --- |
| Overview, species | 1, 3, 10, 30, 100, 300, 1K, 3K+ | 8 blues |
| Overview, records | 1, 10, 100, 1K, 10K, 100K, 1M+ | 7 oranges |
| One species | 1, 3, 10, 30, 100, 300, 1K, 3K+ | 8 pinks to purples |

The blue and orange ramps are the earlier 9-step ramps, resampled into 8 and
7 evenly spaced steps (by CIEDE2000 colour difference), so neighbouring bins
stay about equally far apart.

All three maps draw hexagons nearly solid, like the Biodiversité Québec Atlas:
opacity rises from 0.85 in the first bin to 0.95 in the last. With the white
outlines below keeping hexagons apart, near-solid fills make each colour look
the way the legend shows it, and every colour comparison came out better than
at the earlier 0.55 to 0.82. Place names are drawn above the hexagons, so
they stay readable; the terrain and lakes under the hexagons do not show.

The species map goes from saturated pink through magenta and purple to a very
dark purple, in the style of the Biodiversité Québec Atlas "Number of
species" map. It was chosen after comparing single-hue ramps and established
palettes (viridis, inferno, ColorBrewer YlOrRd and YlGnBu). It never looks
like either overview, and its darkest step stops short of black so it still
reads as a colour. Its first bin is deliberately strong, a saturated pink
rather than a pale tint, because most species are rare: the 1-to-2-record bin
is the colour most species maps are mostly made of, and a lone hexagon of a
rare species has to be easy to find on forest, parks and water.

Every hexagon on all three maps has a 1-pixel white outline, so each one
stands apart from its neighbours. The width is in screen pixels, so it stays
thin at every zoom. Each zoom tier starts with hexagons about 30 pixels
across, so the line is usually a thin edge. But hexagons can be much
smaller on screen: zooming out past the opening view, and while an area
locks the map to its size (hexagons of about 3 km are about 2 pixels across
at the opening zoom). Below about 20 pixels a line on every edge makes a
white mesh, so it fades out from 24 pixels and is gone at 20
(`HEXAGON_OUTLINE` in `colours.js`).

The legend draws each swatch with its bin's opacity over the basemap's land
colour, with a thin white line between swatches like the outlines, so it
matches the map.

The map code is split by job: `HexMap.jsx` (the map, its layers and moving to
a species), `Legend.jsx`, `colours.js` (bins and colours), `zoomTiers.js`
(which resolution each zoom shows), `speciesHexes.js` (fetching and keeping
the species map and the overview for a year range), `YearFilter.jsx` and
`yearRange.js` (the year control and its rules) and `hexTooltip.js` (the
hover boxes). `App.jsx` loads the overview files and holds which species is
open and which years are shown.

The search box (`frontend/src/SearchBox.jsx`) searches a quarter of a second
after the last key press, and only once there are at least 2 letters or
digits, the API's own rule. The arrow keys move through the results, Enter
picks one and Escape closes the list. Each result shows the scientific name
first, with its authorship, then the BCSEE English name (labelled as BCSEE),
then any BCSEE entry name that matched (labelled as an entry name, never as the
species' English name), then the family and record count, which tell apart two
cards with the same scientific name. No conservation status is shown in the
list. Picking a species opens its card. The search also finds ranks (up to
5, from `GET /api/search`), listed after the species under their own
heading, "Genera, families and higher ranks" (with a "Species" heading
over the species), so a rank a common word finds ("robin" finds the genus
*Robinia*) is never taken for a species; with no rank found the list looks
as before. The ranks come first only when a rank's name is the query itself,
ignoring case and the spaces around it ("Turdus", "aves"), so Enter opens
that rank (`ranksFirst` in `SearchBox.jsx`); the whole group moves up, with
the exact match at its top. Each rank shows the API's label ("Genus *Robinia* (Fabaceae)",
the parent telling apart ranks of the same name, the genus in italics) and
its species and records in BC, and the arrow keys move from the species
into the ranks. Picking a rank opens its page as a new address entry,
unlike a species (which replaces the entry), so Back returns to what was
there and the rank's x acts like Back when it was picked on the plain
map.

The species card (`frontend/src/SpeciesCard.jsx`, from `GET /api/species/{key}`)
shows, top to bottom:

- the Catalogue of Life name exactly as stored (a subgenus in brackets
  included) in italics, with its authorship exactly as in the Catalogue of
  Life file and a "?" that explains it, using the card's own authorship and
  name, with a sentence on what parentheses mean only when the authorship has
  them (cards with no authorship, 454 of 38,992, show no "?"); under it,
  for a key merged in under another name, "Previously known as:" with that
  name and authorship (placeholder wording, to be decided); the
  classification from kingdom to genus, each name a link to its rank's page
  (named on hover, "Class Aves"; a new address entry, so Back returns to
  the card) and a rank GBIF leaves out shown as "no order", not a link; and
  the common name labelled "Common name from BCSEE". When BCSEE lists separate species on the key, no common name is
  shown here; each BCSEE entry shows its own.
- the photo, only when the API sends one, always whole (never cropped, as ND
  licences require), with creator, the copyright holder for CC BY licences,
  the licence link and a link to the original; otherwise "No fully credited
  photo available".
- the BC conservation status: each BCSEE entry as "BCSEE: …" (a chip that
  opens BCSEE's own definition of the value on hover, keyboard focus or a
  tap, from `frontend/src/bcseeDefinitions.js`) with its scientific name and
  common name. What the statuses apply to (the whole species, a subspecies,
  variety or population, or a separate BCSEE species, using BCSEE's own
  `classification_level`) is said once at the top when every entry is the
  same, and under each entry when they differ. "Not in BCSEE" has its own
  message. Under each entry, only when BCSEE has them, its federal status
  in small grey text, word for word from BCSEE (the API passes on
  `cosewic`, `cosewic_date`, `sara_schedule`, `sara_status` and `sara_date`
  of each entry): "COSEWIC: Endangered (2014)", "SARA Schedule 1:
  Threatened (2003)", or "SARA Schedule 3 (2005)" for a schedule with no
  status. When any entry has one, a note under the list says they are as
  recorded in BCSEE, with the export date (`FEDERAL_NOTE` in
  `frontend/src/SpeciesCard.jsx`, a draft for Evan to review).
- the records: count, years, how many have no date, datasets, and the GBIF
  datasets with the most records of the species (linked to GBIF), under the
  heading "GBIF datasets with the most records of this species" (the GBIF
  download they were counted from is cited in the Sources section only),
  a link "See this species' BC records on GBIF" (a new tab) with the hexagon
  panel's note under it (GBIF shows its current data, without our
  snapshot's cleaning, so its count may differ a little; the two share
  `GBIF_COUNT_NOTE` in `frontend/src/gbifLinks.js`), and how many came
  from merged keys and
  why each was merged: the same species name, or a name the Catalogue of
  Life lists as a synonym of this species (placeholder wording). A card
  opened from a typed old key says the same.
- a Sources section: the Catalogue of Life release with its official
  citation and licence, where the classification comes from, BCSEE cited the
  way the Conservation Data Centre asks, the GBIF download cited the way GBIF
  asks, and the species key (`frontend/src/sources.js`).

It does not show the extent box (waiting for the sensitive-species decision).
A footer below the map on every page (`frontend/src/SiteFooter.jsx`) says
where the data comes from (the conservation statuses, the taxonomy, the
occurrence records, the reserve outlines, the Native Land territories with
Native Land's notes, and the base map), that BCBN does not set conservation
statuses, and that the sources do not endorse the site. That text is folded under an "About
this data" line, closed when the page opens (a native `<details>`, shared with
the Datasets page footer in `frontend/src/CollapsibleFooter.jsx`); the line
saying the site is supported by the Digital Research Alliance of Canada sits
below it and always shows.

**Front-end tests.** `npm test` (in `frontend/`) runs the tests once with
Vitest 4.1, React Testing Library 16.3 and jsdom 26.1, all dev dependencies, so
none of it goes into the built site. They use fake API answers, so the API does
not need to be running. They live in `frontend/tests/`, apart from the site's
own code in `frontend/src/` (as the back end keeps its tests in
`backend/tests/`), as `tests/*.test.js(x)`, and import the code they check
from `../src/`: for example `api.test.js` (the letter-and-digit count, checked against the
API's own rule, and how failures are reported) and `SearchBox.test.jsx` (the
250 ms wait, the 2-character minimum, stale answers, keyboard use, labels and
messages).

**Adding npm packages: use npm 11 for the lock file.** npm 10.9 stops with
"Cannot read properties of null (reading 'edgesOut')" when a package is added,
because of a peer version conflict inside deck.gl's own packages
(`@loaders.gl/core`). Do not use `--legacy-peer-deps` to get around it: it
removes `@deck.gl/layers` and other packages the map needs. Instead, let npm 11
write `package.json` and the lock file, then install from them as usual:

```
cd frontend
npx -y npm@11 install --package-lock-only --save-dev <package>@<version>
npm ci
```

This Mac now runs Node 26.12 and npm 11.20 (npm 11 is the version the steps
above call for), which also clears the EBADENGINE warning Vitest gave under
Node 23.3.

**maplibre-gl is pinned to 5.x on purpose.** Version 6 is incompatible with
`react-map-gl` 8.1.3: the basemap style never finishes loading, so no tiles are
requested and the map stays blank with no error in the console. deck.gl's
interleaved renderer also fails against 6.x, reading a `_nearZ` property that
version no longer exposes. Do not upgrade maplibre-gl past 5.x without checking
that tiles still draw.

## Data files

**Data lives outside git.** The parquet products are tens of millions of rows
and are regenerated by the pipeline, so `data/` and `*.parquet` are
gitignored. On the cluster they live under `~/bcbn/data/`. Never commit them.
The Layer-3 species summary CSV is the exception - it's small enough to share.

The Lunaris products follow the same rule: `lunaris_full_harvest.parquet`,
`lunaris_biodiv_candidates.parquet`, `lunaris_taxa.parquet` and the 17 MB
`lunaris_no_taxon.csv` are all regenerated and stay out of git.
`lunaris_common_name_map.csv` is 330 KB, so it can be shared the same way the
species summary is.
