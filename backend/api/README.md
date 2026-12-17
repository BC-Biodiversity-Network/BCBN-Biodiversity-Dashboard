# The species API: detailed notes

This file holds the detailed notes on the species API in `backend/api/`: each endpoint, its rules, and how fast it ran on the real data.
For an overview of the back end, start with [backend/README.md](../README.md); it stays the starting point.
The text was moved here word for word from the main README on 2026-12-17. Only links were changed, so they still work from this folder.

Sections:

- [Running the species API](#running-the-species-api)
  - [The Lunaris datasets API](#the-lunaris-datasets-api)
  - [DataONE datasets in the API](#dataone-datasets-in-the-api)
  - [The Datasets page with DataONE](#the-datasets-page-with-dataone)
  - [The CSV downloads](#the-csv-downloads)
  - [The area search](#the-area-search)
  - [The reserve layer and reminder](#the-reserve-layer-and-reminder)
  - [The Native Land territory layer](#the-native-land-territory-layer)
  - [The place lookup (tried, not used)](#the-place-lookup-tried-not-used)

## Running the species API

Species search and the species cards come from a small API in `backend/api/`
(FastAPI and DuckDB). How to install and start it, the eight data files it
needs and the three optional reserve files, and where they come from, and its settings are in "[Running the website
locally](../../README.md#running-the-website-locally)" near the top. Its tests need pytest, which the server does not, so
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
  (see `BCBN_SENSITIVE_MAX_RES` in "[Running the website locally](../../README.md#running-the-website-locally)").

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

The same SQL on DuckDB 0.10.3 (the version on the server, mank03) gives the same answers
in 0.08 to 0.27 s once the file has been read once. So no precomputed table is
needed. The page still uses the shipped files for all years and calls this
endpoint only when a year range is set (see "[Running the front end](../../frontend/NOTES.md#running-the-front-end)").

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

The Datasets tab lists Lunaris and DataONE datasets: users find one and
follow its link to download it from the original site. We do not host the
data.

**`backend/pipeline/lunaris/export_lunaris_datasets.py` ->
`backend/data/lunaris_export/lunaris_datasets.parquet`.** One row per copy group of
the filter 3 union table (`backend/data/lunaris_bc_filter/filter3_final_union/filter3_merged.csv`)
whose best front end group is `bc_data` or `pending` (3,578 rows: 2,308 and
1,270). It also reads the 2026-10-20 harvest (parsed and raw XML), the pass 1
place lookups of both Fir runs, both filter 2 runs and BC's outline
(`bc_boundary_gbif.wkt`, the one step 1 used). Run from `backend/`:

```
python pipeline/lunaris/export_lunaris_datasets.py
```

It stops if the file already exists (`--replace` writes over it).
`--bc-boundary` defaults to `frontend/src/geo/bc_boundary_gbif.wkt`.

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
  used)" in [backend/pipeline/lunaris/README.md](../pipeline/lunaris/README.md#the-place-lookup-tried-not-used)). `looked_up_places` stays in the export, but the site does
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
  are installed, runs `gbifLinks.js` itself. The link (and so the CSV's
  `gbif_link` column) asks for `occurrenceStatus=PRESENT`, which GBIF
  renamed DETECTED in November 2026; on 2026-12-17 PRESENT still worked
  (gbif.org reads it as "Detected" and finds the records). If the links
  start showing zero records, change PRESENT to DETECTED in both
  `gbif_links.py` and `gbifLinks.js` at once (they must write the same
  text), update the tests that expect PRESENT (the comment in
  `gbif_search_url` names them) and deploy.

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
  "[Settings](../../README.md#settings)"); it goes in the POST body, never in an address, and is never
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

Moved to [backend/pipeline/lunaris/README.md](../pipeline/lunaris/README.md#the-place-lookup-tried-not-used), section 6 ("History: earlier approaches, kept for the record").
