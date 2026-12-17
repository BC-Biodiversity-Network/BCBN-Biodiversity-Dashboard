# The GBIF steps (`backend/pipeline/gbif/`)

This is the guide to the scripts that turn GBIF's BC records into the
species maps, the species cards and the overview map. They run on the
server, **mank03**, once a month, as steps 1 to 7 of the monthly update.
The BC status steps that come after them (8 to 10) have their own guide,
[../bcsee/README.md](../bcsee/README.md).
**Start here:** to see what each script reads and writes, look at the
picture in section 2 and the table in section 3. Before running anything
on the server, read section 5. To run the whole monthly update (these
steps and the BC status steps) with one command, see section 7.

Every script starts with the same short header: **What it does**, **When
to run**, **Input**, **Output** and **Rules**. This guide is built from
those headers and the code; when they disagree, the code is right.

## 1. What this folder makes

Each month it asks GBIF for every BC record as one download, keeps the
records that pass BC's filters, merges species that the Catalogue of Life
lists twice under one name, and counts the records per species, year and
hexagon. The website uses four of its outputs:

| Output | Made by | Where the website uses it |
|---|---|---|
| `species_hex.parquet` | Step 6 | The API: species and rank maps, the overview map once years are chosen, the hexagon and area panels. |
| `species_card_gbif.parquet` | Step 6 | The API: species search, the species card, the rank card and the species lists. |
| `download_info.json` | Step 2 | The API: the GBIF citation and its DOI. |
| `bc_hex_r4.csv.gz` to `bc_hex_r7.csv.gz` | Step 7 | The overview map when it first opens, from `frontend/public/data/`. |

The three API files are copied into the API's data folder (see
[backend/README.md](../../README.md), section 5). The four CSV files are
copied into the website by hand (section 5 below).

## 2. How the steps connect

Each arrow goes from a file to the script that reads it, or from a script
to the file it writes. `KEY` stands for the GBIF download key (like
`0009771-260928105237408`) and `RELEASE` for the Catalogue of Life release
number (like `315557`).

```mermaid
flowchart TD
  wkt["bc_boundary_gbif.wkt"] --> s1["Step 1 request_gbif_download.py"]
  s1 --> zip["KEY.zip"]
  s1 --> djson["KEY.download.json"]
  zip --> s2["Step 2 build_dwca_tables.py"]
  djson --> s2
  s2 --> occ["bc_occurrence.parquet"]
  s2 --> media["bc_media.parquet"]
  s2 --> ds["bc_datasets.parquet"]
  s2 --> img["bc_species_image.parquet"]
  s2 --> info["download_info.json"]
  info -.->|"release number, copied by hand"| s3["Step 3 fetch_col_names.py"]
  s3 --> coldp["coldp_RELEASE.zip"]
  coldp -.->|"next run"| s3
  s3 --> colnames["col_names_RELEASE.parquet"]
  s3 --> colrel["col_release.json"]
  occ --> s4a["Step 4a find_duplicate_species_names.py"]
  s4a --> dupnames["duplicate_species_names.csv"]
  dupnames --> s4b["Step 4b lookup_duplicate_species_keys.py"]
  s4b --> cache["duplicate_species_lookup_cache.jsonl"]
  cache -.->|"next run"| s4b
  s4b --> lookup["duplicate_species_lookup.csv"]
  lookup --> s5["Step 5 make_species_key_merge.py"]
  manual["species_key_merge_manual.csv"] --> s5
  colnames --> s5
  s5 --> merge["species_key_merge.csv"]
  s5 --> notmerged["species_key_not_merged.csv"]
  merge -.->|"next month, to print changes"| s5
  occ --> s6["Step 6 build_species_tables.py"]
  img --> s6
  ds --> s6
  info --> s6
  colnames --> s6
  colrel --> s6
  merge --> s6
  s6 --> hex["species_hex.parquet"]
  s6 --> card["species_card_gbif.parquet"]
  hex --> s7["Step 7 build_hex_aggregates.py"]
  s7 --> hexpq["bc_hex_r4 to r7 .parquet"]
  s7 --> hexcsv["bc_hex_r4 to r7 .csv.gz"]
  merge --> bcsee["bcsee folder, step 10"]

  classDef script fill:#d0ebff,stroke:#1c7ed6,color:#000
  classDef rare fill:#d0ebff,stroke:#1c7ed6,stroke-width:2px,stroke-dasharray:6 4,color:#000
  classDef file fill:#ffffff,stroke:#868e96,color:#000
  classDef hand fill:#fff3bf,stroke:#f08c00,color:#000
  classDef web fill:#d3f9d8,stroke:#2f9e44,color:#000
  classDef other fill:#e9ecef,stroke:#868e96,stroke-dasharray:3 3,color:#000
  class s1,s2,s4a,s4b,s5,s6,s7 script
  class s3 rare
  class wkt,zip,djson,occ,media,ds,img,coldp,colnames,colrel,dupnames,cache,lookup,merge,notmerged,hexpq file
  class manual hand
  class info,hex,card,hexcsv web
  class bcsee other
```

| Colour | Means |
|---|---|
| Blue box | A script, run every month. |
| Blue box with a dashed border | A script **not** run every month (step 3: only when the download uses a new Catalogue of Life release). |
| Green box | A file the website uses. |
| Yellow box | A file kept by hand, in git (section 4). |
| White box | A file the scripts make, kept on the server, not in git. |
| Grey dashed box | Read in another folder. |
| Dotted arrow | Read only in the case written on it. |

## 3. The scripts

All in this folder (step 4b was moved here from `backend/exploration/gbif/`
on 2026-12-16). "The website" means the API or the overview map.

| Step | Script | What it does | Reads | Writes | Read next by |
|---|---|---|---|---|---|
| 1 | `request_gbif_download.py` | Asks GBIF for every BC record as one download, waits for GBIF to build it, and saves the zip. | `bc_boundary_gbif.wkt` (`--wkt`); your GBIF login (to submit only) | `KEY.zip`, `KEY.download.json` | Step 2 (both); `check_sensitive_records.py` (the zip) |
| 2 | `build_dwca_tables.py` | Turns the zip into tables of the kept BC records, their media, the datasets, one picture per species, and the citation details. | `KEY.zip`, `KEY.download.json`; BC's legal boundary, from the BC Geographic Warehouse | `bc_occurrence.parquet`, `bc_media.parquet`, `bc_datasets.parquet`, `bc_species_image.parquet`, `download_info.json` | Steps 4a and 6; the website (`download_info.json`) |
| 3 | `fetch_col_names.py` | Downloads one Catalogue of Life release and keeps every name's id, status, rank, name, authorship and classification. **Only when the download uses a new release.** | The release number (`--release`), copied by hand from `col_release` in `download_info.json`; ChecklistBank | `coldp_RELEASE.zip`, `col_names_RELEASE.parquet`, `col_release.json`, in `--outdir/RELEASE/` | Steps 5 and 6 |
| 4a | `find_duplicate_species_names.py` | Lists the species names that have more than one species key in the BC records, with each key's classification and record count. | `bc_occurrence.parquet` | `duplicate_species_names.csv` | Step 4b |
| 4b | `lookup_duplicate_species_keys.py` | Looks up each of those keys in the Catalogue of Life: status, rank, name, authorship and source. Decides nothing. | `duplicate_species_names.csv`; its own saved answers; GBIF and ChecklistBank | `duplicate_species_lookup.csv`, `duplicate_species_lookup_cache.jsonl`, next to its input | Step 5 |
| 5 | `make_species_key_merge.py` | Decides which pairs of keys that share a name are the same species, and lists the keys to merge. | `duplicate_species_lookup.csv`; `species_key_merge_manual.csv`; `col_names_RELEASE.parquet` (only when the manual file has rows); last month's `species_key_merge.csv`, only to print what changed | `species_key_merge.csv`, `species_key_not_merged.csv`, next to the lookup | Step 6 and BCSEE step 10 (the merge); people (the not-merged list) |
| 6 | `build_species_tables.py` | Builds the two tables behind species search, maps and cards, with each merged pair counted as one species. | `bc_occurrence.parquet`, `bc_species_image.parquet`, `bc_datasets.parquet`, `download_info.json`; `col_names_RELEASE.parquet` and `col_release.json`; `species_key_merge.csv` | `species_hex.parquet`, `species_card_gbif.parquet` | Step 7; the website; also `check_sensitive_records.py`, `pipeline/lunaris/match_dataset_species.py` and BCSEE step 10 (the card table) |
| 7 | `build_hex_aggregates.py` | Counts the records and species in every hexagon, at four hexagon sizes, for the overview map. | `species_hex.parquet` | `bc_hex_r4.parquet` to `bc_hex_r7.parquet` (`--outdir`); `bc_hex_r4.csv.gz` to `bc_hex_r7.csv.gz` (`--frontend-dir`) | The overview map (the CSVs, once copied into `frontend/public/data/`); nothing reads the parquet files |

### The scripts that are not monthly steps

| Script | When it is used, or why it is kept |
|---|---|
| `make_gbif_boundary.py` | Writes `bc_boundary_gbif.wkt`, BC's outline pushed out 2 km and simplified (266 points), for step 1. Only when that outline must change: a new BC boundary, or a new buffer or tolerance. A copy in `frontend/src/geo/` draws the map's BC outline and goes into the GBIF links; the Lunaris and DataONE place filters read it too. |
| `build_bc_clean.py` | Holds the record filter and the BC boundary code. Not run on its own any more, but kept: step 2 runs its filter and `make_gbif_boundary.py` uses its boundary code. Run on its own it makes the old `bc_clean.parquet` (section 6). |
| `build_species_image.py` | Step 2 runs it every month. On its own, it picks the pictures again from step 2's tables without unpacking the 50 GB download again, for example after the picture rule in `backend/shared/image_credit.py` changes. Then rerun step 6. |
| `build_species_summary.py` | Counts the BC records of every species in one small CSV, `bc_species_summary.csv`. Only when the Lunaris species matching (`pipeline/lunaris/build_lunaris_taxa.py`) needs a newer BC species list, or to compare with Evan's `for_lucia.csv`. |
| `check_sensitive_records.py` | Reports how far GBIF publishers already blur the places of BC's at-risk species, and which records still look exact. Only when the sensitive-species check is run or redone. It changes nothing the site uses. |
| `safe_outputs.py` | Never run on its own. Steps 3, 4a, 6 and 7 and `build_species_image.py` use it to write their outputs under temporary names and put them in place only when every check passes. |
| `legacy/download_bc_raw.py` | The old step 1, which copied BC's bounding box out of GBIF's cloud snapshot (section 6). No longer used; kept until the download path has fully replaced it. |

### Each step in more detail

The commands below are examples, run from `backend/` on the server. The
monthly routine, in order, is not here (see the last line).

**Step 1, `request_gbif_download.py`.** It asks GBIF for a Darwin Core
Archive download (GBIF's zip format for a download) of every PRESENT record
inside the polygon in `bc_boundary_gbif.wkt`. The download uses the
Catalogue of Life checklist (the same checklist as `match_bcsee_gbif.py` in
the BCSEE folder; without it GBIF uses its old backbone, whose species keys
join to nothing here) and includes the media file. GBIF answers with a
download key at once, and the script saves `KEY.download.json` straight
away, so the key is never lost. It then checks the status every
`--poll-minutes` (default 5) until the download is ready, which can take
hours for all of BC, and downloads the zip. `KEY.download.json` holds the
key, the DOI, the record count, the request sent and `col_release`: the
Catalogue of Life release GBIF tied to the checklist when the request was
submitted.

- `--dry-run` only prints the request.
- `--key KEY` picks up an existing download (no new request: it waits and
  downloads), so a stopped run can continue. A zip already there at the
  size GBIF reports is not downloaded again.
- Submitting needs your GBIF.org account in three environment variables,
  which the script never prints or saves: `GBIF_USER` (your username, not
  your email), `GBIF_PWD` and `GBIF_EMAIL` (where GBIF sends the "download
  ready" email). `--dry-run` and `--key` don't need them.
- GBIF lets one user run only a few downloads at once. If it answers "too
  many downloads" (429), wait for one to finish.

```
python pipeline/gbif/request_gbif_download.py --dry-run --wkt <the .wkt file>
python pipeline/gbif/request_gbif_download.py --wkt <the .wkt file> --outdir ~/bcbn/data
python pipeline/gbif/request_gbif_download.py --key <download key> --wkt <the .wkt file> --outdir ~/bcbn/data
```

**Step 2, `build_dwca_tables.py`.** Builds the tables from the download.
Unlike the old cloud snapshot (section 6), a download carries a citable
DOI, the media items and every dataset's details.

- `bc_occurrence.parquet`: one row per kept record. The records go through
  `build_bc_clean.py`'s own filter, so the filters and the exact boundary
  clip are the same code. A record is kept only if it is inside BC's exact
  boundary (sea included); its occurrence status is DETECTED or PRESENT
  (GBIF renamed PRESENT to DETECTED in November 2026; the December 2026
  download carried DETECTED only, older ones PRESENT); its basis of record
  is filled in and is not a fossil or living specimen; it has a species
  name; it has a latitude and longitude; and GBIF gave it none of 12
  coordinate-quality flags. The step prints how many records carry each
  status, and stops on a value it does not know (anything but DETECTED,
  NOT_DETECTED, PRESENT, ABSENT or empty). It also stops, before writing
  `bc_occurrence.parquet`, if it kept no record or fewer than 80% of the
  download's (`--min-kept-share`; October 2026 kept about 95%). The table has the 48 columns of the old `bc_clean` that a download
  contains, with the same names and types, plus `references` (the link to
  the original record) and `h3_r4` to `h3_r7`: each record's hexagon at
  four sizes, each worked out straight from the coordinates, never from a
  smaller hexagon.
- `bc_media.parquet`: one row per image, sound or video of a kept record,
  with a short licence code (`CC0_1_0`, `CC_BY_4_0`, ...) read from its
  licence text. A licence that names no version, like "(cc-by-sa)", gets a
  code with no version (`CC_BY_SA`). One that can't be read, or that names
  both SA and ND, gets no code, and the script prints those values.
- `bc_datasets.parquet`: one row per dataset: title, citation, licence and
  DOI, its publisher, and how many of its records were kept (0 if none).
- `bc_species_image.parquet`: one picture per species, with the code of
  `build_species_image.py`. Only a StillImage that passes the same credit
  check as the API: an image address, a link to the original, a creator
  and a readable licence (`backend/shared/image_credit.py`). Among those
  the best licence wins, in this order: CC0 or the Public Domain Mark, CC
  BY, CC BY-SA, CC BY-ND, CC BY-NC, CC BY-NC-SA, CC BY-NC-ND; then the
  newest record. A CC licence must name its version, since CC BY asks for
  a link to the licence. Beaty Museum images given without a licence rank
  8th but fail the check, so none is picked for now.
- `download_info.json`: the download key, DOI, citation, date, query and
  Catalogue of Life release. The DOI comes from GBIF's website when the zip
  doesn't include it.

The script unpacks only `occurrence.txt` and `multimedia.txt`, one at a
time, into a temporary folder in `--workdir` (DuckDB can't read inside a
zip), never `verbatim.txt`, and deletes each as soon as it has been copied,
and the folder at the end, even if the run fails.

```
python pipeline/gbif/build_dwca_tables.py --zip ~/bcbn/data/gbif_dwca/<download key>.zip \
    --outdir ~/bcbn/data/gbif_tables --workdir ~/bcbn/data/tmp_dwca --memory-limit 8GB --threads 8
```

**Step 3, `fetch_col_names.py`.** Our species keys are Catalogue of Life
ids, because the download is made with the Catalogue of Life checklist.
GBIF ties that checklist to one ChecklistBank release at a time; step 1
records which one, and step 2 copies it into `download_info.json` as
`col_release`. The current download was made before that was recorded; it
used release **315557** (COL26.6 XR, 2026-06-19), checked by finding the
download's keys in that release and not in the ones before or after it.
The script downloads that release's flat export from ChecklistBank (133 MB
for 315557), reads its one table straight out of the zip and keeps about 8
million names (a 145 MB parquet). A zip already there at the right size is
not downloaded again. Nothing it writes is committed.

```
python pipeline/gbif/fetch_col_names.py --release 315557 --outdir ~/bcbn/data/col
```

**Step 4a, `find_duplicate_species_names.py`.** Some species names are
carried by two (rarely more) Catalogue of Life keys in GBIF's records, for
example a name that came into the Catalogue of Life twice from two source
checklists. This step lists them: one row per name and key, with the key's
classification and record count. If a key's records disagree on the
classification, the whole combination found on the most records is used
(the same rule step 6 uses for the card). Until this script, the list was
made by hand on the server (October 13, 2026).

```
python pipeline/gbif/find_duplicate_species_names.py \
    --occurrence ~/bcbn/data/gbif_tables/bc_occurrence.parquet \
    --out ~/bcbn/data/gbif_tables/duplicate_species_names.csv \
    --memory-limit 8GB --threads 8 --temp-dir ~/bcbn/data/tmp/duckdb_duplicates
```

**Step 4b, `lookup_duplicate_species_keys.py`.** Looks up each of those keys
in ChecklistBank: status, rank, authorship, the accepted key if it is a
synonym, and the part of the Catalogue of Life it came in with. It saves
every answer, so a stopped run can start again without asking twice. It
asks one request at a time, with a short pause, and tries a failed request
again a few times. It decides nothing; step 5 does.

```
python pipeline/gbif/lookup_duplicate_species_keys.py --input ~/bcbn/data/gbif_tables/duplicate_species_names.csv
```

**Step 5, `make_species_key_merge.py`.** A pair of keys is merged
automatically only if all of these hold (a pair kept apart is reported
under the first one it fails):

1. The species name has exactly two keys.
2. Both keys were found in the lookup.
3. Iron rule: kingdom, phylum, class, order, family, genus and species
   match letter for letter wherever both keys have a value. The species
   name must always match exactly.
4. Taking both keys together, at most one of those seven levels is empty
   (on one side or both), and never genus or species.

Authors and years decide nothing; the `author_match` and `year_match`
columns only record them for review. The key kept is the accepted one,
then the one with more records, then the one first in alphabetical order.
`species_key_merge.csv` keeps the status, record count and authorship of
both keys, so a merge can be switched or undone; `species_key_not_merged.csv`
says which rule stopped each pair and, for a conflict, the level and the
two values. The one exception to the iron rule is a row of
`species_key_merge_manual.csv` (section 4). The run stops, writing nothing,
if a key would be merged twice or into a key that is itself merged away.

```
python pipeline/gbif/make_species_key_merge.py \
    --lookup ~/bcbn/data/gbif_tables/duplicate_species_lookup.csv \
    --col-names ~/bcbn/data/col/315557/col_names_315557.parquet
```

**Step 6, `build_species_tables.py`.** `species_hex` holds the records per
species, year and hexagon (`h3_r4` to `h3_r7`). `species_card_gbif` holds
one row per species. With `--key-merge`, each old key's records are counted
under its kept key; `bc_occurrence.parquet` itself is not changed. The
merge is applied here only, and the overview map is built from this
step's output, so every species count on the site is a count of species
keys after the merge.

- The card's name and authorship are the Catalogue of Life's own for the
  (kept) key, never the records' names (which can be a subspecies, another
  spelling or a BOLD id). `name_source` says "Catalogue of Life, via GBIF"
  and `col_release` names the release. A key missing from the Catalogue of
  Life file is a FAIL.
- `merged_names` lists each merged key whose Catalogue of Life name is not
  the card's own, with that name and authorship.
- Almost every record has a species key; 1 record in the October 2026
  build does not, and is kept with an empty species key.
- Before building anything, it stops unless each merge row's two keys have
  records under exactly one species name each, and the two names are the
  same or the Catalogue of Life lists the old name as a synonym of the kept
  key (the rule for hand-checked rows, section 4).
- Its checks: the totals match `bc_occurrence`; one card row per species;
  at each hexagon size, the records and species per hexagon worked out
  straight from the records equal `species_hex`; every card key is in the
  Catalogue of Life file; and that file is the release the download used.

```
python pipeline/gbif/build_species_tables.py --tables ~/bcbn/data/gbif_tables \
    --outdir ~/bcbn/data/gbif_tables/species_merged \
    --key-merge ~/bcbn/data/gbif_tables/species_key_merge.csv \
    --col-names ~/bcbn/data/col/315557/col_names_315557.parquet --col-release 315557 \
    --memory-limit 8GB --threads 8 --temp-dir ~/tmp/duckdb_species
```

**Step 7, `build_hex_aggregates.py`.** For each hexagon size (resolutions 4
to 7) it adds up `species_hex`: `occurrences` is the number of records
(including the rare record with no species key) and `distinct_species` the
number of species keys after the merge. The CSV columns are `h3_cell`,
`occurrences` and `distinct_species`, and the same data always gives the
same bytes. Its checks: each size's total records equal `species_hex`'s,
one row per hexagon, and each CSV holds exactly its parquet's rows.

```
python pipeline/gbif/build_hex_aggregates.py \
    --species-hex ~/bcbn/data/gbif_tables/species_merged/species_hex.parquet \
    --outdir ~/bcbn/data/gbif_tables/hex \
    --frontend-dir ~/bcbn/data/gbif_tables/hex_frontend_csv
```

**`build_species_image.py` on its own.** Picks the pictures again from
`bc_occurrence`, `bc_media` and `bc_datasets`, with the same code as step
2. It prints how many species gained, lost or changed their picture and,
with `--key-merge`, how many cards will have one. Rerun step 6 afterwards
so the cards use the new pictures.

```
python pipeline/gbif/build_species_image.py --tables ~/bcbn/data/gbif_tables \
    --key-merge ~/bcbn/data/gbif_tables/species_key_merge.csv \
    --memory-limit 8GB --threads 8 --temp-dir ~/tmp/duckdb_species_image
```

## 4. Hand-kept files

### `species_key_merge_manual.csv`

| | |
|---|---|
| What a row means | "Merge `old_key` into `kept_key`", for a pair the iron rule of step 5 would keep apart because the two keys have different names. It is the only exception to the iron rule. |
| Columns | `old_key`, `kept_key`, `old_name`, `old_authorship`, `kept_name`, `kept_authorship`, `col_synonym_id`, `reason`, `checked_by`, `checked_date` |
| What it holds now | One row: Cooper's Hawk, `VP2T6` Accipiter cooperii (Bonaparte, 1828) into `CVW5J` Astur cooperii (Bonaparte, 1828), through synonym `64FV9`. Checked by Lucia, 2026-10-16. |
| Who may add a row | A person who has checked the pair in the Catalogue of Life release the download uses, and who fills in `reason`, `checked_by` and `checked_date`. |
| How a row is checked | Step 5 checks every row against the Catalogue of Life file (`--col-names`) and stops, listing every problem and writing nothing, if any row fails. A row passes only if: **(1)** the Catalogue of Life lists the old key's exact name and exact authorship as a plain synonym (not an "ambiguous synonym") whose parent is the kept key, with the id in `col_synonym_id`; **(2)** `reason`, `checked_by` and `checked_date` are filled in; **(3)** both keys are in the file, the kept key is accepted there, and the four names and authorships in the row are exactly the ones it gives. Step 6 checks rule 1 again before merging. One exception: a row whose old key is not in the release and has no records in this month's `bc_occurrence.parquet` (`--occurrence`) is no longer needed, since GBIF files those records under another key. Step 5 skips it with a NOTE and lists it in `species_key_merge_manual_skipped.csv` (the monthly report's "hand-kept rows that no longer match"); remove the row from this file once checked. If the old key still has records, the run stops as above. |

Why rule 1 compares the synonym's authorship with the old key's: it keeps
out a different species that only shares the name (Lasius niger is listed
under Tetramorium caespitum with another author). The two keys' own
authorships are not compared, because a plant moved to another genus gets
a new author (Rhytidiadelphus triquetrus (Hedw.) Warnst. and
Hylocomiadelphus triquetrus (Hedw.) Ochyra & Stebel). The rules are listed
once in the code, in `MANUAL_ROW_RULES`. A manual row's record counts are
left blank in `species_key_merge.csv`; step 6 prints the records moved.

## 5. Things to know

- **Step 4a was checked on the server on 2026-12-16** against the
  hand-made list of October 13: the same 694 rows and 347 names.
- **Step 4b asks GBIF which Catalogue of Life release it uses on the
  day of the run**, not the release the download used, and reuses a saved
  answer only from that same release. A key not in that release gets "not
  in this Catalogue of Life release", and step 5 then keeps its pair apart.
  The release it uses is printed when it starts: compare it with
  `col_release` in `download_info.json`.
- **Step 2 writes over its outputs with no checks first.** Steps 3, 4a, 6
  and 7 (and `build_species_image.py`) write under temporary names such as
  `species_hex.tmp.parquet`, check, and only then replace the real files;
  if a check fails, the old files stay, the temporary ones stay for
  inspection, and the run ends with status 1. Step 5 stops before writing
  anything if a check fails. Step 2 does none of this, so a run that fails
  halfway can leave a mix of old and new files in its `--outdir`.
- **Give `--wkt` and `--outdir` to step 1 on the server.** Their defaults
  are paths on Lucia's Mac (`/Users/lucia/Desktop/BCBN/Results/...`).
- **Run the scripts from inside `backend/`** (the commands above assume
  it). Several scripts take paths relative to where they are run from.
- **The server is mank03, with DuckDB 0.10.3.** DuckDB is pinned there to
  0.10.3 for glibc compatibility (the API, elsewhere, uses a newer one),
  and the scripts are written to that version's limits: no named (`$name`)
  parameters, and the BC boundary is stored as WKT text rather than a
  `GEOMETRY` column, because 0.10.3 reads a `GEOMETRY` written to parquet
  back as an unusable BLOB. Keep new code inside those limits, or the run on
  mank03 will fail even though it works on your own computer.
- **Hexagons come from the `h3` Python package.** DuckDB's h3 extension
  exists only from DuckDB 1.0 on, so step 2 works out the hexagons with
  the `h3` package instead. It wraps the same H3 library, and the hexagons
  came out identical on the test download. Steps 6 and 7 only group by the
  stored hexagons, so they need neither.
- **Python packages:** `duckdb`, `geopandas`, `shapely`, `requests`,
  `pandas`, `openpyxl`, `pyarrow`, `h3` (`pyproj` and `numpy` come with
  `geopandas` and `pandas`).
- **Disk and memory for step 2**, for a full BC download (about 43 million
  records, `occurrence.txt` about 50 GB):
  - **Disk:** about 60 GB free in `--workdir`. The peak comes while
    `occurrence.txt` (50 GB) and its parquet copy (about 4 GB) are both
    there. Allow up to 15 GB more if DuckDB spills a lot. `--outdir` needs
    about 3 GB.
  - **Memory:** `--memory-limit` (default 10GB) plus about 1.5 GB for
    Python. With `--memory-limit 8GB`, ask for a 12 GB job.
  - **Time:** roughly an hour on DuckDB 0.10.3, scaled up from the test
    download; a rough guess. The script prints the time at each step and
    the temporary space it used.
- **The overview CSVs reach the repository through the laptop.** On the
  server, step 7's `--frontend-dir` is a folder outside the repository.
  Every month the CSVs travel with the site files to the laptop, where
  `pipeline/monthly_dataset_links.py --install` compares them with the
  committed ones and copies them into `frontend/public/data/`; they are
  committed from the laptop
  ([monthly-update/2-laptop-dataset-links.md](../../../monthly-update/2-laptop-dataset-links.md),
  2.7 and 2.9).
- **Two old test files sit in `~/bcbn/data/gbif_tables/hex/` on the
  server**: `bc_hex_r5_turdus_migratorius.parquet` and
  `bc_hex_r6_turdus_migratorius.parquet` (robin), from an old version of
  step 7. Step 7 no longer writes them, so they stay until deleted by hand.
- **Rerun step 5 and BCSEE step 9 together** whenever the download moves to
  a new Catalogue of Life release: the species merge and the BCSEE match
  must use the same release, and nothing checks this yet (see
  [../bcsee/README.md](../bcsee/README.md)).

## 6. The old way: GBIF's cloud snapshot (no longer used, kept for history)

Before the download (step 1), the records came from GBIF's monthly cloud
snapshot on AWS S3 (`gbif-open-data-us-east-1`), in three layers. **This is
no longer used.** It is kept here as a record, and because
`build_bc_clean.py` still holds the filter step 2 uses.

The pipeline was split by layer so the expensive step (downloading), the
step whose rules keep changing (filtering), and the summaries built on top
of it were independent of each other.

```
GBIF S3 snapshot -> bc_raw.parquet -> bc_clean.parquet -> bc_species_summary.csv
                       (Layer 1)        (Layer 2)              (Layer 3)
```

**Layer 1, `legacy/download_bc_raw.py` -> `bc_raw.parquet`.** Downloaded
the raw BC slice of a GBIF snapshot to a local parquet file. It clipped to
BC's *bounding box* only: a cheap longitude and latitude range check that
let DuckDB skip most of the world. The box was a bit larger than BC (it
caught corners of WA, AK and AB), no quality filters were applied, and all
50 columns were kept, so later steps never had to download again.

```
python pipeline/gbif/legacy/download_bc_raw.py --snapshot 2026-08-01 --out ~/bcbn/data/bc_raw.parquet
```

**Layer 2, `build_bc_clean.py` -> `bc_clean.parquet`.** Turned the raw
slice into the clean product. It fetches BC's official legal boundary
(ABMS, sea included, so coastal records are kept) from the BC Geographic
Warehouse, clips the raw data to that *exact polygon*, then applies Evan's
quality filters: keep PRESENT only, drop fossil and living specimens,
require a species-level name and coordinates, and drop anything GBIF
flagged with one of 12 coordinate-quality issues.

```
python pipeline/gbif/build_bc_clean.py --raw ~/bcbn/data/bc_raw.parquet --out ~/bcbn/data/bc_clean.parquet
```

**Layer 3, `build_species_summary.py` -> `bc_species_summary.csv`.** Groups
the records by species to give each species' BC record count (`n_bc`). The
columns, `kingdom, phylum, class, order, family, genus, species, n_bc`,
match Evan's `for_lucia.csv` so the two can be compared row by row. Only
`n_bc` can be worked out (not `n_notbc` or `n_total`), since the input holds
BC records only. It now reads step 2's `bc_occurrence.parquet` instead of
`bc_clean.parquet`, with the same output, and is still used (section 3).

```
python pipeline/gbif/build_species_summary.py --occurrence ~/bcbn/data/dwca/bc_occurrence.parquet --out ~/bcbn/data/bc_species_summary.csv
```

The monthly refresh was then a rerun of Layer 1 with a new `--snapshot`
date, then Layers 2 and 3.

### Validation of the old way

The clean product held **38,739,753 records** and **38,218 distinct
species**. The record count matched the earlier direct-from-S3 count in
`backend/exploration/gbif_bc_filtered.py`, so the two-step raw-then-clean
path gave the same answer as filtering in one pass.

Compared species by species with Evan's `for_lucia.csv` (36,156 species):
about half of the shared species matched exactly, and roughly 70% were
within 10%. The main known difference was that this pipeline did **not yet
apply Evan's `countrycode` filter**, which made our counts slightly higher.

These figures predate a fix to the coordinate-issue filter in October 2026.
GBIF stores a record with no issue flags at all as `issue = NULL`, and the
old filter dropped those records (60,385 rows in `bc_raw`). The filter now
keeps them, so a rebuilt clean product would hold somewhat more records.

## 7. Running the whole monthly update with one command

`pipeline/monthly_gbif_bcsee.py` runs GBIF steps 1 to 7 and the BCSEE steps
8 to 10 ([../bcsee/README.md](../bcsee/README.md)) on mank03, one after
another, checks their results, and writes a report to read the next
morning. The step-by-step instructions for the person who runs it, from
logging in to copying the results, are in
[monthly-update/1-lab-server-gbif-bcsee.md](../../../monthly-update/1-lab-server-gbif-bcsee.md). It only calls the
step scripts in this guide, with the same
Python, so each step does exactly what is written above. Run it from
`backend/` in the conda env `bcbn`. Step 1 can wait hours for GBIF, so
start it in a way that keeps running after you log out (for example with
`nohup`).

**Three ways to start:**

```
python pipeline/monthly_gbif_bcsee.py                     # a new download
python pipeline/monthly_gbif_bcsee.py --key <download key> # a download already asked for
python pipeline/monthly_gbif_bcsee.py --zip ~/bcbn/data/gbif_dwca/<download key>.zip
```

- A new download needs your GBIF login: `GBIF_USER`, `GBIF_PWD` and
  `GBIF_EMAIL` if all three are set, otherwise the file
  `~/.gbif_credentials` (`--credentials` for another one) with three lines,
  `USER=...`, `PASSWORD=...` and `EMAIL=...`. The run refuses the file if
  anyone but you can read it: fix that with `chmod 600 ~/.gbif_credentials`.
  The password and email are never printed, logged or saved.
- `--key` needs no login. With `--zip`, step 1 is skipped, and the zip's
  `<download key>.download.json` must sit next to it.
- **The previous run.** Each run compares with the newest run in your own
  `~/bcbn/data/monthly/` whose report says it ended well. If you did not
  run last month, give last month's run folder with `--previous-run
  <folder>` (it may be another person's; you must be able to read it).
  `--previous-flat ~/bcbn/data` was only for the very first run, on the old
  October 2026 layout. `--no-previous` runs without the comparison and
  without the Catalogue of Life check, and is not recommended.

**Where things go.** Each run gets its own folder, RUN =
`~/bcbn/data/monthly/YYYY-MM-DD` (`_2`, `_3` if taken; `--data-root` for
another data folder). Nothing outside RUN is written, except the zip (in
`~/bcbn/data/gbif_dwca/`) and new Catalogue of Life names (in
`~/bcbn/data/col/RELEASE/`, fetched only when they are not there yet). The
DuckDB steps get `--memory-limit 8GB --threads 4 --temp-dir RUN/tmp` (change
them with the same options). Before step 2 of this guide it checks that
RUN/tmp has 80 GB free. At the end of a run that ended well it deletes
RUN/tmp, and nothing else.

**`--dry-run`** prints the run folder and every command, in order, with the
real paths, and runs and writes nothing.

**Resuming.** The run has 14 steps: 1 download, 2 download checks, 3
Catalogue of Life names, 4 to 9 the GBIF steps 2 to 7, 10 to 12 the BCSEE
steps 8 to 10, 13 the comparison with the previous run, 14 the site files.
Each step that ends well leaves `RUN/steps/NN_name.done`, and its whole
output is in `RUN/logs/NN_name.log`. If a step fails, the run stops, and the
report (and the end of the log) gives the end of the step's log and a line
to paste that goes on in the background, like:

```
cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend && nohup python -u pipeline/monthly_gbif_bcsee.py --run-dir ~/bcbn/data/monthly/YYYY-MM-DD --from-step N > ~/bcbn/logs/monthly_YYYY-MM-DD_from_step_N.log 2>&1 &
```

It also gives the same command without `nohup`, to watch it in the open.
Without `--from-step` it goes on from the first step with no `.done` file.
Paths in the report and the messages are written with `~`; the files the
script keeps (like `run_info.json`) and the commands it runs keep the full
real paths.

**A new Catalogue of Life release.** If the download uses another release
than the previous run, the run stops after checking the download, before
building anything. The report says what changed and what must be checked
(species key merges, BCSEE matches, the hand-checked BCSEE keys, the dataset
links). The line to go on with the new release, at the top of the report,
ends with `--from-step 2 --accept-col-release NEW`.

**Fewer records kept.** After step 2 of this guide (the script's step 4),
the run compares the records in `bc_occurrence.parquet` with the previous
run's. If they fell by more than 10%, it stops before going further, with
both counts in the report; the line to go on ends with `--from-step 5
--accept-record-drop`. Read step 4's log first: a filter that no longer
matches GBIF's values shows up there.

**The report**, `RUN/report.md`, is written after every step, so a stopped
run has one too. It holds: a summary (ended well or where it stopped, the
times, the download key and DOI, the release); a table of the steps with
their times and key numbers; the download checks (the zip's size against
GBIF's, the file sizes and record counts against the previous download; a
smaller zip alone is not a problem); the comparison with the previous run
(species with a card, gone and new, lost images, datasets that left or
fell); "Within this run" (species whose records fell sharply between the
two latest complete years of this run's own records); the lists to
review, each with a CSV in `RUN/to_review/` and what to do with it; the
warnings the steps printed and any outside service that failed; and the
site files. Those are in `RUN/site_files/`, with `MANIFEST.txt` (size,
sha256 and the step that made each file). The copy to the laptop (two
`scp` copies through files.zoology) is in
[monthly-update/1-lab-server-gbif-bcsee.md](../../../monthly-update/1-lab-server-gbif-bcsee.md),
3.8; on the laptop, `pipeline/monthly_dataset_links.py` puts them in place
(Part 2). Do not deploy after this part alone: the dataset links must be
rebuilt first.

---

The whole monthly routine runs with one command (section 7).
