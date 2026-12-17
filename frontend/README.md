# The front end (the website)

This is the guide to the front end: the part of the project that is the
website visitors see. Keep it as the starting point; [NOTES.md](NOTES.md)
holds the detailed notes on each feature. The folders inside
(`src/`, `tests/`, `public/`) have no guides of their own, apart from
`src/geo/README.md`.
**Start here:** to change words on the website, see section 4. To run the
website on your own computer, see section 3. To find the code for
something you see on the site, see section 5.

**Detailed notes on each feature** (how it works, its rules, what was measured or decided) are in [NOTES.md](NOTES.md).

## 1. What the front end is

The front end is the website itself: the home page, the species map, the
Datasets page and the Indigenous data sovereignty page. Its pages are
written with **React**, a widely used toolkit for building web pages out of
small reusable pieces. They are put together into a finished website by
**Vite**, a build tool. The pages get almost all their data from the back
end's **API** (the project's own data service, reached at the web address
`/api`). The one exception is the hexagons the species map shows when it
first opens, with nothing chosen: those come from four files in
`public/data/`, so that map works even when the API is down.

## 2. The folders

| Folder | What is in it |
|---|---|
| `src/` | The website's code. Every file starts with the same 4-line summary: **What it does**, **Where you see it**, **Used by** (which other files use it) and **Details** (where to read more). Read those lines first. |
| `src/geo/` | BC's boundary, as sent to GBIF. Read `src/geo/README.md` before touching it. |
| `tests/` | Automatic checks of the code (see below). |
| `public/` | Files copied to the website exactly as they are, so **anything put here is public**. It holds the site's tab icon (`favicon.svg`) and `public/data/`. |
| `public/data/` | The four overview hexagon files, `bc_hex_r4.csv.gz` to `bc_hex_r7.csv.gz` (one per hexagon size). They are made on the server when the data is updated each month, by `backend/pipeline/gbif/build_hex_aggregates.py`, then copied here and kept in git (see "[Running the front end](NOTES.md#running-the-front-end)" in `NOTES.md`). **Do not edit them by hand.** |
| `dist/` | The finished website, made by `npm run build`. Made on your computer; not in git. |
| `node_modules/` | The outside packages the website uses, put there by `npm ci`. Made on your computer; not in git. |

The other files at this level: `index.html` (the empty page the website
starts from), `package.json` (the list of packages and commands),
`package-lock.json` (the exact package versions; never edit it by hand) and
`vite.config.js` (Vite's settings, including where tests live and where
`npm run dev` sends `/api`).

### The tests

Most code files in `src/` have a test file of the same name in `tests/`:
`api.test.js` for `api.js`, `HexMap.test.jsx` for `HexMap.jsx`, and so on.
Some small files have no test of their own and are checked through the
files that use them (for example, the text files are checked through the
pages that show them).

The whole-page tests, which check how several parts work together, are:

| Test file | What it checks |
|---|---|
| `App.test.jsx` | The species map page, with the map, search box and card replaced by simple stand-ins. |
| `AppHexagon.test.jsx` | The species map page with the real web address and Back button: what opens, and what Back brings back. |
| `AreaSpeciesPanel.test.jsx` | The area panel on one species' map. |
| `AreaUpload.test.jsx` | The Upload tab of the area panel, with the paste checks behind it. |
| `BordersMap.test.jsx` | The border lines on the map and where they sit among the other layers. |
| `NativeLandApp.test.jsx` | The page's side of the Native Land layer: when it asks for the territories. |
| `NativeLandMap.test.jsx` | The Native Land layer on the map: its switch, notes, outlines, names and credit. |
| `ReservesMap.test.jsx` | The reserve layer on the map: its switch, outlines, and that it cannot be clicked. |
| `YearSlider.test.jsx` | The year slider under the year boxes. |
| `YearSliderPage.test.jsx` | The year slider on the page, with the real address and Back button. |
| `Site.test.jsx` | The top bar and which page shows for each address. |

## 3. Everyday commands

**npm** is the tool that installs the website's packages and runs its
commands. It comes with **Node**, which runs JavaScript on your computer.
The front end needs Node **20.19 or newer in the 20 series, or 22.12 or
newer** (any version from 23 up is fine); the deploy script checks this.

Run each command inside the `frontend` folder (`cd frontend` first).

| Command | What it does | When to run it |
|---|---|---|
| `npm ci` | Installs exactly the package versions listed in `package-lock.json` into `node_modules/`. Needs internet. | The first time, and after each `git pull`, in case the packages changed. |
| `npm run dev` | Starts the website on your own computer, at `http://localhost:5173`, and reloads it when a file changes. | While working on the website, to see changes at once. |
| `npm test` | Runs every test in `tests/` and says how many passed. | After any change, before it is committed. |
| `npm run build` | Makes the finished website in `dist/`. | To check the site still builds. The deploy script runs it (and `npm test`) itself. |

**What `npm run dev` needs to show data.** It sends every request for
`/api` to the API running on your own computer, at
`http://127.0.0.1:8000` (set in `vite.config.js`). Start the API first, as
the main `README.md` explains under "Running the website locally". Without
it, the opening hexagon map still shows (it uses `public/data/`), but the
species search, the cards, the panels, the year filter and the Datasets
page cannot get their data. To use an API on another address,
start the front end with, for example,
`BCBN_API_DEV_URL=http://127.0.0.1:8001 npm run dev`.

**Do not set `VITE_API_BASE`, and do not create `frontend/.env` (or any
`frontend/.env.something` file).** The live website finds its API at its own
`/api`, and that is the default in `src/api.js`. `VITE_API_BASE` would send
the built website's requests to another address instead. Vite reads a
`frontend/.env` file when it builds the website and would put its settings
into the live site. The deploy script refuses to go ahead if either is present
(see `deploy/README.md`).

## 4. Changing words on the website

Most of the longer text is kept in files of its own, so wording can change
without touching the code that lays out the page. Open the file, change the
words between the quote marks, keep the quote marks and `+` signs as they
are, and run `npm test`.

| File (in `src/`) | Text it holds | Status |
|---|---|---|
| `homeText.js` | Every word on the home page, and the short "Home" link in the top bar on narrow screens. | Marked as a draft for Evan to review. |
| `territoryNoteText.js` | The "Indigenous territories" note in the hexagon and area panels. | Marked as a draft for Evan to review. |
| `dataTypeNotes.js` | The note under the map's colour key (records, not species ranges) and the note on the Datasets page (datasets, not records). | The map note is approved by Evan; the Datasets note is marked as a draft for Evan to review. |
| `IndigenousDataPage.jsx` | The heading and three paragraphs of the Indigenous data sovereignty page (see the comment at the top of the file for which part is where). | Evan's text, shown word for word. |
| `SpeciesCard.jsx` | The note about federal statuses (COSEWIC and SARA) in the species card's BC status section (`FEDERAL_NOTE`). | Marked as a draft for Evan to review. |
| `SearchBox.jsx` | The message when a search finds nothing (`NO_MATCH_TEXT`). | Evan's wording. |
| `SiteFooter.jsx` | The footer under "About this data" on the species map and the home page. | Contains licence wording; see section 6. |
| `DatasetsFooter.jsx` | The footer under "About this data" on the Datasets page. | Contains licence wording; see section 6. |
| `sources.js` | The citations, licences and credits of the site's sources. | Each source's own wording; do not reword (see section 6). |
| `bcseeDefinitions.js` | What each BCSEE status (Red, Blue, Yellow and so on) means, shown when a status on the species card is pointed at or tapped. | BCSEE's own words; do not reword. |
| `datasetText.js` | How the Datasets page writes a dataset's repository, licences, dates and location. Mostly built by rules from each dataset's own details. | |
| `widerDatasets.jsx` | The "Also show datasets that may include BC (national and global)" switch and the tag on those datasets. | |
| `HexagonPanel.jsx` | The "First Nations reserve land" reminder in the hexagon and area panels. | |
| `reserves.js` | Not the reminder's sentence, but how many reserve names it lists before "and N more". | |
| `route.js` | The name of the "Indigenous data sovereignty" tab (`INDIGENOUS_PAGE_LABEL`), used in the top bar and on the home page. | |
| `Site.jsx` | The site's name and the other tab names in the top bar. | |

Short labels on buttons and headings are written directly in the file that
shows them. To find one, search the whole `src` folder for the words you
see on the page.

**Some tests check the text exactly.** If you change any of these words,
`npm test` will fail until the same change is made in the test:

| Text | Tests that check it |
|---|---|
| Home page (`homeText.js`) | `HomePage.test.jsx`, `Site.test.jsx` |
| Indigenous territories note (`territoryNoteText.js`) | `TerritoryNote.test.jsx` |
| Map note (`dataTypeNotes.js`) | `dataTypeNotes.test.js`, `HexMap.test.jsx` |
| Datasets note (`dataTypeNotes.js`) | `dataTypeNotes.test.js`, `DatasetsPage.test.jsx` |
| Indigenous data sovereignty page | `reserves.test.jsx` |
| Reserve reminder (`HexagonPanel.jsx`) | `reserves.test.jsx`, `AreaSpeciesPanel.test.jsx` |
| Federal status note, BCSEE definitions | `SpeciesCard.test.jsx` (and `sources.test.js` for the definitions) |
| Search's no-match message | `SearchBox.test.jsx` |
| Footers, citations and licences | `SiteFooter.test.jsx`, `DatasetsFooter.test.jsx`, `sources.test.js`, `SpeciesCard.test.jsx`, `DatasetsPage.test.jsx`, `reserves.test.jsx` |
| "May include BC" switch and tag | `DatasetsPage.test.jsx`, `DatasetDetail.test.jsx` |
| Dataset wording (`datasetText.js`) | `datasetText.test.js`, `DatasetDetail.test.jsx`, `DatasetsPage.test.jsx` |

When a test fails, its message shows the old and the new words. Open that
test, find the old words and replace them with the new ones.

## 5. Finding the file for a feature

Every file in `src/`, grouped by the part of the website it belongs to.

### Start-up and page switching

| File | What it does |
|---|---|
| `main.jsx` | Starts the website: puts the top bar and the page on screen. |
| `Site.jsx` | The top bar, and which page to show for the address. |
| `route.js` | Keeps the page and what is open in the web address, so links and the Back button work. |
| `App.jsx` | Runs the species map page and decides what shows on it. |

### Home page

| File | What it does |
|---|---|
| `HomePage.jsx` | The home page: picture of BC, title and links to each page. |
| `homeText.js` | All the words on the home page. |

### Map and layers

| File | What it does |
|---|---|
| `HexMap.jsx` | Draws the map: base map, hexagons, layers and map controls. |
| `loadHexData.js` | Loads the four overview hexagon files from `public/data/`. |
| `speciesHexes.js` | Gets the species, rank and year-range maps from the API. |
| `zoomTiers.js` | Which hexagon size the map shows at each zoom. |
| `colours.js` | The maps' colour scales, and which colour a number gets. |
| `Legend.jsx` | The colour key, bottom left: what is shown, the colours and their numbers. |
| `hexTooltip.js` | The little box shown when the pointer is over a hexagon. |
| `borders.js` | The country and province border lines over the hexagons. |
| `reserves.js` | The First Nations reserves layer, its switch, and the names in the panels' reminder. |
| `YearFilter.jsx` | The year control: two year boxes, "All years" and a slider. |
| `yearRange.js` | The rules and wording for the year range used by the maps and cards. |

### Hexagon panel

| File | What it does |
|---|---|
| `HexagonPanel.jsx` | The panel for a clicked hexagon, plus parts other panels borrow (including the reserve reminder). |
| `YearBars.jsx` | A small bar chart of one species' records per year, in a hexagon's or area's panel. |

### Area of interest

| File | What it does |
|---|---|
| `AreaOfInterest.jsx` | The "Create an area of interest" button and its panel of tabs. |
| `AreaPanel.jsx` | The panel for an area: its size, records and species list. |
| `area.js` | A box's rules: its size, the hexagons it selects, the fading outside it. |
| `areaShapes.js` | Areas of several shapes: how they are written down and checked. |
| `areaLayers.js` | How the map shows an area: locked hexagon size, fading, outlines. |
| `areaPaste.js` | Reads and checks shapes pasted in the Paste tab. |
| `areaUpload.js` | Reads and checks a file chosen in the Upload tab. |
| `areaPolygon.js` | Drawing a polygon on the map, point by point. |
| `areaSize.js` | Chooses an area's hexagon size: Auto, or one picked. |

### Species card and search

| File | What it does |
|---|---|
| `SearchBox.jsx` | The species search box and its list of species and ranks, top right. |
| `SpeciesCard.jsx` | The species card: names, statuses, records, links, sources. |
| `bcseeDefinitions.js` | What each BCSEE status means, in BCSEE's own words. |

### Rank card

| File | What it does |
|---|---|
| `RankCard.jsx` | The card for a rank (genus, family and so on): totals and species. |
| `RankName.jsx` | Writes a rank's name: a genus in italics, others plain. |

### Datasets page

| File | What it does |
|---|---|
| `DatasetsPage.jsx` | The Datasets page: search, filters, list, details and map. |
| `DatasetFilters.jsx` | The sort menu, the Filters button and the Filters panel. |
| `DatasetDetail.jsx` | One dataset in full: title, links, abstract, details. |
| `DatasetMap.jsx` | The map of the dataset that is open: its boxes and points. |
| `datasetText.js` | The words the Datasets page uses for a dataset. |
| `widerDatasets.jsx` | The switch and tag for datasets that may include BC (national and global). |
| `SpeciesName.jsx` | Writes a species' name on the Datasets page: English (scientific), or scientific. |

### Indigenous page and Native Land

| File | What it does |
|---|---|
| `IndigenousDataPage.jsx` | The Indigenous data sovereignty page and its text. |
| `nativeLand.js` | The Native Land territories layer: loading, look, labels. |
| `bcOutline.js` | BC's outline: which territories touch BC, and the fade outside BC. |
| `TerritoryNote.jsx` | Names the Native Land territories a hexagon or area overlaps. |
| `territoryNoteText.js` | All the words of the Indigenous territories note. |

### Footers and notes

| File | What it does |
|---|---|
| `CollapsibleFooter.jsx` | The footer frame: text folded under "About this data". |
| `SiteFooter.jsx` | The footer text of the species map and the home page. |
| `DatasetsFooter.jsx` | The footer text of the Datasets page: sources, licences, credits. |
| `OglBcStatement.jsx` | The credit line the BC open government licence asks for. |
| `sources.js` | The citations and licences of the site's sources. |
| `dataTypeNotes.js` | Short notes on what kind of data each part shows. |

### CSV downloads

| File | What it does |
|---|---|
| `CsvDownload.jsx` | The "Download CSV" button under the Datasets list and every species list: a link to the API's download. |

### Talking to the API

| File | What it does |
|---|---|
| `api.js` | Every request the website makes to the API, in one place. |

### Shared pieces

| File | What it does |
|---|---|
| `gbifLinks.js` | Links to GBIF's own search, to see the records behind a number (species card, hexagon and area panels). |
| `InfoTip.jsx` | A small "?" button that opens a short explanation next to it. |
| `PageButtons.jsx` | The page buttons under a list: Previous, numbers, Next. |
| `paging.js` | Works out which page numbers the page buttons show. |
| `SpeciesListControls.jsx` | The name filter, order menu and status filter above a species list. |

### Styles and pictures

| File | What it does |
|---|---|
| `index.css` | The look of the whole website (layout, colours, text, buttons, panels), all in this one file. Its sections are listed at the top. |
| `bc-hexagons.svg` | The picture of BC on the home page. |
| `geo/bc_boundary_gbif.wkt` | BC's boundary, as sent to GBIF (see `src/geo/README.md`). |

## 6. Things to know

- **Some rules are kept in two places.** The website checks an area of
  interest before asking the API, so it can explain a problem at once.
  These checks, in `src/area.js` and `src/areaShapes.js`, copy the API's
  own in `backend/api/area.py`. Two back-end tests run the website's files
  and compare them with the API: `backend/tests/test_area.py` (for
  `area.js`) and `backend/tests/test_area_shapes_js.py` (for
  `areaShapes.js`, message for message). If you change one side, change
  the other the same way and run the back-end tests. The GBIF links in
  `src/gbifLinks.js` are likewise built the same way as the API's
  (`backend/api/gbif_links.py`) and checked by back-end tests.
- **Text is kept apart from layout.** The text files in section 4 hold
  only words, so the wording can change without touching the code that
  draws the page.
- **Licences and credits must keep their exact wording.**
  `OglBcStatement.jsx` and `sources.js` use the wording each licence or
  source asks for. Do not reword, shorten or "tidy" them; change them only
  when the source itself changes its wording.
- **Deploying:** see `deploy/README.md`.
