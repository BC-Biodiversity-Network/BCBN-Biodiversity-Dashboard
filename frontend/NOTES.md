# The front end: detailed notes

Start with [frontend/README.md](README.md), the guide to the front end. This file, NOTES.md, holds the detailed notes on each feature of the website: how it works, the rules it follows, and what was measured or decided.
The text was moved here word for word from the main README on 2026-12-17. Only links were changed, so they still work from this folder.

Sections:

- [Running the front end](#running-the-front-end)
  - [The home page and the site's addresses](#the-home-page-and-the-sites-addresses)

## Running the front end

The map lives in `frontend/`. It is a Vite + React app that draws the hexagon
aggregates over an OpenFreeMap basemap with deck.gl, with a species search box
that calls the species API. How to start it, with the API, is in "[Running the
website locally](../README.md#running-the-website-locally)" near the top.

`npm run build` writes a production bundle to `frontend/dist/`, and
`npm run preview` serves that build. The built site calls the API at `/api` on
its own address, as on the live site (see "[Deploying to the live
site](../README.md#deploying-to-the-live-site)" in the main README); the one
setting to change that is in `frontend/src/api.js` (`VITE_API_BASE` when building).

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
372, ours 383; without the checklist, 0). GBIF renamed PRESENT to
DETECTED (and ABSENT to NOT_DETECTED) in November 2026; on 2026-12-17 a
link from the site (American robin) still worked, and gbif.org showed the
filter as "Occurrence status: Detected" and found the records. If the
links start showing zero records, change PRESENT to DETECTED in
`gbifSearchUrl` (`frontend/src/gbifLinks.js`) and in
`backend/api/gbif_links.py`, update the tests that expect PRESENT (the
comment next to it in `gbifLinks.js` names them) and deploy. The gbif.org search page reads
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
(`frontend/src/CsvDownload.jsx`) for the CSV downloads of the API (see "[The
CSV downloads](../backend/api/README.md#the-csv-downloads)"): the Datasets page, under the result count, for the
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
  them (cards with no authorship, 454 of 38,991, show no "?"); under it,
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
