# The back end (the data service and the scripts behind it)

This is the guide to the back end: the part of the project that holds and
serves the data the website shows. Keep it as the starting point for
`backend/`; the folders inside with guides of their own are `api/`,
`pipeline/gbif/`, `pipeline/bcsee/`, `pipeline/lunaris/`,
`pipeline/lunaris/llm/fir/`, `pipeline/dataone/` and `exploration/`.
**Start here:** to find the code behind something on the site, see
section 6. To run the back end on your own computer, see section 3. To
change a setting, see section 4.

**Detailed notes on the API** (each endpoint, its rules and measurements) are in [api/README.md](api/README.md).

## 1. What the back end is

The back end has two parts:

- **The API** (in `api/`): the website's data service, reached at the web
  address `/api`. API is short for "application programming interface": a
  set of web addresses that answer with data instead of pages. The website
  gets all its data from it except the first overview map (which comes
  from files in `frontend/public/data/`); the base map and the species
  pictures load straight from other sites. It is written in Python
  with **FastAPI**, a toolkit for building such services, and reads its
  data with **DuckDB**, a small database program that reads data files
  directly, with no database server.
- **The pipeline** (in `pipeline/`): the scripts that build the API's data
  files from the sources (GBIF records, BC's species list, dataset
  catalogues, reserve boundaries). They are run by hand when the data is
  updated, not by the website.

### How a request flows

1. The browser asks the API for something, for example
   `/api/hexes/872800b30ffffff` (the species in one hexagon).
2. `api/main.py` receives every request. It lists every web address the API
   answers and hands each request to the file for that job (here
   `api/cells.py`).
3. That file reads the data files through DuckDB, works out the answer and
   gives it back to `main.py`, which sends it to the browser as **JSON** (a
   plain text format for data). A bad request gets a short message saying
   what is wrong (code 400), and something that does not exist gets code
   404.

### What is made when the API starts

Some work is done once, when the API starts, so requests stay fast:

- `api/db.py` checks every data file (it refuses to start, listing every
  problem, if one is missing or wrong), copies the small files into memory,
  and works out the figures `/api/meta` gives (totals, year range, sources).
- `api/reserves.py` reads the reserve files and makes the whole
  `/api/reserves` answer once. If those files are missing, the API still
  starts, with the reserve layer and reminders off.
- `api/search.py`, `api/ranks.py` and `api/datasets.py` build their search
  tables (names written the search way, records per species and year, the
  dataset search index).

### Passed through, never stored

The "Indigenous territories (Native Land)" layer is the one thing the API
does not hold itself. For each request, `api/native_land.py` asks Native
Land Digital for the territories that touch BC and passes their answer to
the browser unchanged. Their terms of use forbid storing their data, so it
is never written to disk or kept between requests.

## 2. The folders

| Folder or file | What is in it |
|---|---|
| `api/` | The API. Every file starts with the same 4-line summary: **What it does**, **Where you see it** (the page and the API request), **Used by** (which files use it) and **Details** (read on below it). Read those lines first. It also holds two hand-kept lists (section 5). |
| `shared/` | Code used by both the API and the pipeline. Today one file, `image_credit.py`: the one rule for when a species picture can be shown with its credit, in Python for the API and as SQL for `pipeline/gbif/build_species_image.py`. |
| `pipeline/` | The scripts that build the data files (below). |
| `tests/` | Automatic checks of the code (section 7). |
| `tools/` | Two small helper scripts: `read_parquet.py` writes a data file out as CSV to look at, and `list_gbif_columns.py` lists the columns of GBIF's data (from the schema of GBIF's cloud snapshot on S3, the old way). |
| `exploration/` | One-off checks, trials and surveys that led to decisions (filter tuning, data checks, the image rule and so on). Not part of building the data; kept as a record. |
| `data/` | The data files, on your own computer only. **Not in git**: they are large (several GB in all) and are rebuilt by the pipeline. The API reads only `data/api/` (section 5). Note that `.gitignore` leaves out *every* folder named `data/`, so a file that must be in git can never live in one; that is why the two hand-kept lists sit in `api/`. |
| `pytest.ini` | The settings for the tests: where they are and how they find the code. |
| `requirements-api.txt` | The Python packages the API needs, at exact versions. This is all the live server installs. |
| `requirements-dev.txt` | The same, plus what the tests need (pytest and httpx). Install this one on your own computer. |

### The pipeline, in short

Each line says what the folder builds and roughly how often it is run.
**The step-by-step guide to the monthly update is
[monthly-update/README.md](../monthly-update/README.md)** (Part 1, the server
steps; Part 2, the dataset links on the laptop; Part 3, the deploy).
[pipeline/gbif/README.md](pipeline/gbif/README.md)
and [pipeline/bcsee/README.md](pipeline/bcsee/README.md) describe each of
its steps, and [pipeline/lunaris/README.md](pipeline/lunaris/README.md) and
[pipeline/dataone/README.md](pipeline/dataone/README.md) the dataset steps.
A new harvest of the datasets (not monthly) has its own step-by-step guide,
[datasets-refresh/README.md](../datasets-refresh/README.md).

| In `pipeline/` | What it builds | How often |
|---|---|---|
| `gbif/` | Asks GBIF for every BC record, cleans them, and builds the species map table, the species cards, the GBIF citation and the overview hexagon files. Runs on the server. Its own guide: [pipeline/gbif/README.md](pipeline/gbif/README.md). | Every month, with each new GBIF download. |
| `bcsee/` | BC's conservation statuses and English names, from the province's BC Species and Ecosystems Explorer (BCSEE), matched to GBIF's species. Its own guide: [pipeline/bcsee/README.md](pipeline/bcsee/README.md). | Every month, as part of the monthly update, after the GBIF steps (its match to GBIF's species and the species merge depend on that month's GBIF update). |
| `reserves/` | The First Nations reserve outlines and which hexagons touch them, from a Natural Resources Canada file downloaded by hand. | Rarely: when that file is updated. |
| `lunaris/` | The Lunaris datasets: the harvest, the filters that keep BC biodiversity datasets, their links to species, and the November 2026 check of the original catalogues. Its own guide: [pipeline/lunaris/README.md](pipeline/lunaris/README.md). The harvest and run folders are set in `lunaris/lunaris_settings.py` (or with `--set NAME=VALUE` for one run). | The species links (L11): every month, after each GBIF update. The full harvest: by hand, how often not decided yet (ask Evan). Current harvest: 2026-10-20. |
| `dataone/` | The same for DataONE's datasets. It has its own guide, [pipeline/dataone/README.md](pipeline/dataone/README.md). The harvest and run folders are set in `dataone/dataone_settings.py` (or with `--set NAME=VALUE` for one run). | The species links (D10): every month, after each GBIF update. The full harvest: by hand, how often not decided yet (ask Evan). Current harvest: 2026-11-18. |
| `build_api_datasets.py` | Joins the Lunaris and DataONE results into the three dataset files the API reads. It writes them to `data/api_build/`. Every month, and after a new harvest, `pipeline/monthly_dataset_links.py` runs it into its own run folder, runs the API's start-up checks on the result and puts it in `data/api/` with `--install` ([datasets-refresh/5-export-and-links.md](../datasets-refresh/5-export-and-links.md#5-links-install-and-deploy-monthly-part-2-and-part-3)). | Every month, as the last step, after the two link steps (and after a new harvest). |

The exploration folder (`exploration/`) is not run as part of any update,
and no update step reads from it. The files the steps used from it (filter
2's `decide()` in `score_trial.py`, `score_table.py`, the scope rules, the
reviewed test set, and GBIF step 4b) were moved next to the steps on
2026-12-16, and the Lunaris harvest to `data/lunaris/`.

Good to know when running the pipeline:

- **Run the scripts from inside `backend/`**, for example
  `python pipeline/gbif/build_dwca_tables.py`. Several scripts take default
  paths, such as `data/...`, relative to the folder you run from, so running from
  anywhere else reads or writes the wrong place. (The Python moved under
  `backend/` on 2026-09-16.)
- A script that needs another folder's code adds that folder to its import
  path itself. For example, `gbif/request_gbif_download.py` imports its
  Catalogue of Life checklist key from `bcsee/match_bcsee_gbif.py`, so both
  use the same checklist.
- `gbif/make_gbif_boundary.py` pushes BC's outline out 2 km and simplifies
  it, so it still covers all of BC: about 1.2% extra area along the edges,
  which step 2's filter on the exact boundary takes away again. It writes
  the points counter-clockwise.

## 3. Running the API on your own computer

The full steps, including where to get the data files, are in the main
README's [Running the website locally](../README.md#running-the-website-locally).
In short, from the top of the repository:

```
python3.12 -m venv .venv                                  # once
.venv/bin/pip install -r backend/requirements-dev.txt     # once, and when the list changes
cd backend
../.venv/bin/python -m uvicorn api.main:app --reload --port 8000
```

- **uvicorn** is the program that runs the API. `api.main:app` tells it to
  use the app in `api/main.py`.
- The API must be started from inside `backend/`.
- It needs Python 3.11 or newer.
- `--reload` restarts it whenever a file changes; leave it out if you are
  not editing the code.
- To check it is running, open `http://127.0.0.1:8000/api/meta`.
- The website on your computer (`npm run dev` in `frontend/`) sends its
  `/api` requests here.

To stop it, press Ctrl+C in its terminal.

## 4. Settings

The settings are read once, when the API starts, from **environment
variables** (named values set in the terminal before a program starts).
They are all optional. A setting that cannot be used stops the API at
start-up with a message saying why. All of this is in `api/settings.py`.

| Environment variable | What it does | Default |
|---|---|---|
| `BCBN_API_DATA_DIR` | The folder with the data files (section 5). | `backend/data/api` |
| `BCBN_SENSITIVE_MAX_RES` | Kept for hiding the exact locations of sensitive species, which is not built yet (the rule is waiting on Evan). It must stay empty: any value stops the API, so nobody believes species are protected when they are not. | Empty |
| `BCBN_DUCKDB_MEMORY_LIMIT` | The most memory DuckDB may use, as a number and a unit, such as `2GB`, `500MB` or `2GiB`. At least `100MB`. | `2GB` |
| `BCBN_DUCKDB_THREADS` | How many threads (tasks run side by side) DuckDB may use: a whole number, 1 or more. | `2` |
| `NATIVE_LAND_API_KEY` | The key for Native Land Digital's API, which the "Indigenous territories" layer needs (below). | None: the API starts, and the layer answers that it is not set up (code 503). |

One more setting is written in `api/settings.py` itself rather than read
from the environment: `RESERVE_REMINDER_RULE`, which hexagon sizes get the
First Nations reserve reminder. `"A"` (the current setting) gives it at
every size; `"B"` only at the two smallest. The reserve layer on the map is
the same under both.

### The Native Land key

The key must stay on the server: it is never in git, never in the website,
never in an error message, and never written into a command (where it
would stay in the terminal's history). The API does not read any `.env`
file; it only sees the key if it is in the environment of the terminal or
service that starts it.

- **On your own computer:** in the terminal where you start the API, run
  `read -rs NATIVE_LAND_API_KEY` (paste the key, press Enter; nothing
  shows), then `export NATIVE_LAND_API_KEY`, then start the API. An API
  already running does not see a key set later: stop it and start it again.
- **On the VM (the live server):** the key is in a file only the system
  administrator account (root) can read, `/etc/bcbn/native-land.env`,
  which the API's service reads when it starts. The steps to set it up are
  in the main README's
  [The Native Land key on the VM](../README.md#the-native-land-key-on-the-vm).

## 5. The data files the API reads

All in `backend/data/api/` (or the folder `BCBN_API_DATA_DIR` names). They
are not in git; ask Lucia for a copy, or see the main README. Other files in
that folder (older copies kept for checking) are not read.

**Parquet** files are compressed tables, **JSON** files small text files of
named values, and **GeoJSON** a text file of map shapes.

| File | Needed? | What it holds | Written by |
|---|---|---|---|
| `species_hex.parquet` | Required | How many records each species has in each hexagon, per year, at all four hexagon sizes. | `pipeline/gbif/build_species_tables.py` (on the server) |
| `species_card_gbif.parquet` | Required | One row per species: names, classification, record counts, years, extent, picture, top datasets and merged species numbers (keys). | `pipeline/gbif/build_species_tables.py` (on the server) |
| `download_info.json` | Required | The GBIF download the records come from, and its DOI to cite. | `pipeline/gbif/build_dwca_tables.py` (on the server) |
| `bcsee_status_by_gbif_species.parquet` | Required | BC statuses (Red, Blue, Yellow, Exotic), English names and federal statuses, one row per GBIF species. | `pipeline/bcsee/build_bcsee_status_display.py --key-merge` |
| `datasets.parquet` | Required | Every Lunaris and DataONE dataset on the Datasets page. | `pipeline/build_api_datasets.py` |
| `dataset_species_links.parquet` | Required | Which organism names in each dataset link to which species. | `pipeline/build_api_datasets.py` |
| `datasets_info.json` | Required | Each catalogue's harvest date and dataset count. | `pipeline/build_api_datasets.py` |
| `dataset_source_checks.parquet` | Required | What BCBN's November 2026 check of the original catalogues found for each Lunaris dataset (access and licences). | `pipeline/lunaris/export_dataset_source_checks.py` |
| `reserves_outlines.geojson` | Optional | The reserve outlines, each with only its code and name. | `pipeline/reserves/build_reserves.py` |
| `reserve_cells.parquet` | Optional | Which hexagons, at every size, touch which reserve. | `pipeline/reserves/build_reserves.py` |
| `reserves_info.json` | Optional | Where the outlines come from: source, licence, the note on boundaries, dates. | `pipeline/reserves/build_reserves.py` |

- The eight required files come to about 52 MB.
- The three optional reserve files go together: if any is missing or wrong,
  the reserve layer and reminders are off.
- `build_api_datasets.py` writes its three files to `backend/data/api_build/`.
  They reach `backend/data/api/` through `pipeline/monthly_dataset_links.py
  --install` (monthly Part 2), also after a new harvest, never by hand.

### The two hand-kept lists in `api/`

These are small CSV files kept in git next to the code, because they are
decisions made by people, not data the pipeline rebuilds. The API reads
both when it starts and refuses to start if one does not fit the data.

| File | What it is | When to edit it |
|---|---|---|
| `api/dataset_repositories.csv` | How the Datasets page's Catalogue filter groups repositories that appear in both catalogues (for example DataONE's Dryad records counted with Lunaris's Dryad), and the name the filter shows. Columns: `catalogue`, `source`, `repository`, `repository_name`, `note`. | When a repository in one catalogue should be counted with one in the other, or needs a different name in the filter. |
| `api/licence_hand_decisions.csv` | Datasets whose own licence is set aside (a dead link, or text that is not a licence), so the page and the CSV show the licence BCBN found in its check of the original catalogue instead. The `reason` is shown on the dataset's page. Columns: `dataset_id`, `title`, `reason`, `decided_by`. | When a hand check decides a dataset's own licence should not be shown. The dataset must be on the site, its title must match, and the check must have found a licence for it. |

## 6. Finding the code for something

Every request is listed in `api/main.py`; the file in the last column does
the work. "Download CSV" is the button under each list.

| Request | What on the site uses it | File that does the work |
|---|---|---|
| `GET /api/meta` | The year range of the year boxes and slider; the harvest dates in the Datasets page's footer. | `db.py` (worked out at start-up) |
| `GET /api/reserves` | The First Nations reserves layer on the species map. | `reserves.py` (made at start-up) |
| `GET /api/native-land/territories` | The "Indigenous territories" layer on the species map. | `native_land.py` |
| `GET /api/search` | The search box on the species map: species and ranks. | `search.py`, `rank_search.py` |
| `GET /api/species/{key}` | The species card. | `species.py` (picture: `images.py`) |
| `GET /api/species/{key}/hexes` | The map of one species. | `hexes.py` |
| `GET /api/overview/hexes` | The overview map once years are chosen (with all years it uses its own files). | `overview.py` |
| `GET /api/hexes/{cell}` | The hexagon panel, after a hexagon is clicked. | `cells.py` (list: `species_list.py`) |
| `GET /api/area` | The area panel: its species list, and one species in the area. | `area.py` |
| `GET /api/ranks/{rank}` | The rank card (a kingdom, family, genus and so on). | `ranks.py` |
| `GET /api/ranks/{rank}/hexes` | The map of one rank. | `ranks.py` |
| `GET /api/datasets` | The Datasets page: the list, its filters and their counts. | `datasets.py` |
| `GET /api/dataset?id=` | A dataset's details on the Datasets page. | `datasets.py` |
| `GET /api/datasets/{id}` | Nothing on the site today; the same answer as the line above, with the id in the address. | `datasets.py` |
| `GET /api/export/datasets` | "Download CSV" under the Datasets list. | `export.py` (licences: `dataset_licences.py`) |
| `GET /api/export/ranks/{rank}` | "Download CSV" on the rank card. | `export.py` |
| `GET /api/export/hexes/{cell}` | "Download CSV" in the hexagon panel. | `export.py` (GBIF links: `gbif_links.py`) |
| `GET /api/export/area` | "Download CSV" in the area panel. | `export.py`, `area.py` |

The files behind them, used by many: `settings.py` (settings), `db.py` (the
data), `sensitive.py` (which species to hide: none for now) and, in
`shared/`, `image_credit.py` (the picture rule).

## 7. Tests

The tests are small programs that check the code still does what it should.
`tests/conftest.py` makes a tiny copy of the data files for them, so they
do not need the real data.

From the top of the repository:

```
.venv/bin/python -m pytest backend/tests -q
```

or from inside `backend/`: `../.venv/bin/python -m pytest -q`.

- They need `requirements-dev.txt` installed (section 3).
- There are about 1,770 tests, and they take about 2 to 3 minutes. At the
  end, pytest says how many passed.
- Besides the API and `shared/`, they check many pipeline steps, for
  example `build_bcsee_status_display.py` and `build_species_image.py`.
- Some tests run pieces of the website's own code to check both sides
  agree (area checks, GBIF links), through `tests/frontend_node.py`, which
  also makes Vite's `?raw` imports work. They need **Node** (which runs the
  website's code outside a browser) and the website's packages
  (`npm ci` in `frontend/`), and are skipped without them.
- `tests/test_overview_matches_files.py` compares the API with the real
  overview files, and is skipped when `backend/data/api/` is missing.
- **Every change must keep the tests passing.** The deploy script
  (`deploy/deploy.sh`) runs them first and changes nothing on the live
  server if any fail. When you add or change a feature, add or change its
  test too: most files in `api/` have a test file named after them
  (`test_cells.py` for `cells.py`, and so on).
