// What it does: Links to GBIF's search, to see the records behind a number.
// Where you see it: Species card, hexagon panel and area panel.
// Used by: AreaPanel.jsx, HexagonPanel.jsx, SpeciesCard.jsx

import { cellToBoundary } from 'h3-js'

// BC's boundary, the polygon our GBIF download used, read as plain text
// exactly as it is in the file (see geo/README.md for where it comes from).
import BC_BOUNDARY_WKT from './geo/bc_boundary_gbif.wkt?raw'

// GBIF's occurrence search page.
export const GBIF_OCCURRENCE_SEARCH = 'https://www.gbif.org/occurrence/search'

// The Catalogue of Life checklist in GBIF's registry. Our species keys are
// ids in it (the download was made with this checklistKey; see
// backend/pipeline/gbif/request_gbif_download.py), so a search by our keys
// must name it: without it GBIF reads them as keys of its old backbone and
// finds nothing.
export const GBIF_CHECKLIST_KEY = '7ddf754f-d193-4cc9-b351-99906754a03b'

// The note that goes under every link to GBIF's records, so nobody is
// surprised when GBIF's count is not ours.
export const GBIF_COUNT_NOTE = 'GBIF shows its current data, without the cleaning of our snapshot, so its count '
  + 'may differ a little from ours.'

// BC's boundary as the link sends it: the file's text, unchanged.
export { BC_BOUNDARY_WKT }

// How many decimals of a degree the hexagon's corners keep in the link:
// six is about 0.1 m, far finer than any hexagon.
const DECIMALS = 6

// A hexagon's outline as WKT, the way GBIF takes a geometry: longitude then
// latitude, the ring closed (the first corner repeated at the end) and
// counter-clockwise, as GBIF asks for polygons. h3-js gives the corners in
// that order already.
export function cellWkt(cell) {
  const ring = cellToBoundary(cell, true)
  const corners = ring.map(([lng, lat]) => `${lng.toFixed(DECIMALS)} ${lat.toFixed(DECIMALS)}`)
  return `POLYGON((${corners.join(',')}))`
}

// The address of a GBIF occurrence search inside a hexagon, PRESENT records
// only (as in our download), for a year range ([from, to], both included)
// or every year (null). With keys (a card's own key and every key merged
// into it) it finds only that species; with none (the all-species hexagon
// panel's link) every species in the hexagon. The parameters are those of
// GBIF's occurrence search: checklistKey, taxonKey (once per key),
// geometry, occurrenceStatus and year ("from,to").
export function gbifCellSearchUrl({ keys = [], cell, years = null }) {
  return gbifSearchUrl({ keys, geometry: cellWkt(cell), years })
}

// The note beside a GBIF link for a list of species (a hexagon's), when the
// list has filters the link cannot carry, or null when it has none. The
// link carries the place and the years; a rank (rank, { rank, name }, or
// null) cannot go yet, as the site has no GBIF key for a rank, and neither
// can a name filter or a BC status filter (list, { q, status }), which are
// our own. place says where GBIF searches ("hexagon").
export function gbifLeftOutNote({ place, rank = null, list = null }) {
  const leftOut = []
  if (rank) {
    leftOut.push(`${rank.rank} ${rank.name}`)
  }
  if (list?.q) {
    leftOut.push('name filter')
  }
  if (list?.status?.length) {
    leftOut.push('BC status filter')
  }
  if (leftOut.length === 0) {
    return null
  }
  const named = leftOut.length === 1
    ? leftOut[0]
    : `${leftOut.slice(0, -1).join(', ')} and ${leftOut[leftOut.length - 1]}`
  return `GBIF shows every species in the ${place}: the link leaves out this list's ${named}.`
}

/**
 * The address of a GBIF occurrence search for some species keys (a card's
 * own key and every key merged into it) anywhere in BC: inside the polygon
 * our GBIF download used, PRESENT records only, every year, or the years
 * ([from, to]) when given. The same parameters as the hexagon's link, with
 * BC's boundary as the geometry.
 */
export function gbifBcSearchUrl({ keys, years = null }) {
  return gbifSearchUrl({ keys, geometry: BC_BOUNDARY_WKT, years })
}

// The note under the area panel's GBIF link for an area of one box: the
// link searches the box itself, while our numbers count every hexagon the
// box touches.
export const AREA_GBIF_NOTE = 'GBIF searches only the box you drew. Our numbers include every hexagon the box '
  + 'touches, so GBIF usually shows fewer records.'

// The note always under the area panel's GBIF link: an area can reach past
// BC (the sea, another province), where BCBN has no records but GBIF does.
export const AREA_BC_ONLY_NOTE = "BCBN's data covers BC only; GBIF also shows records outside BC."

// The same note for an area of shapeCount shapes (AREA_GBIF_NOTE for one
// box; for one polygon or several shapes, it names them).
export function areaGbifNote(shapeCount, isBox = true) {
  if (shapeCount === 1 && isBox) {
    return AREA_GBIF_NOTE
  }
  const what = shapeCount === 1 ? 'polygon' : 'shapes'
  const touches = shapeCount === 1 ? 'touches' : 'touch'
  return `GBIF searches only inside the ${what} you drew. Our numbers include every hexagon the ${what} `
    + `${touches}, so GBIF usually shows fewer records.`
}

// A box ({ west, south, east, north }) as WKT for GBIF: a closed 5-point
// polygon running counter-clockwise (west-south, east-south, east-north,
// west-north, west-south), longitude first, six decimals, the same text as
// box_wkt in backend/api/gbif_links.py.
export function boxWkt({ west, south, east, north }) {
  const corners = [[west, south], [east, south], [east, north], [west, north], [west, south]]
  const points = corners.map(([lng, lat]) => `${lng.toFixed(DECIMALS)} ${lat.toFixed(DECIMALS)}`)
  return `POLYGON((${points.join(',')}))`
}

// The address of a GBIF occurrence search inside a box drawn on the map,
// PRESENT records only, for a year range ([from, to]) or every year (null).
// With no keys (the area panel's link) it finds every species in the box;
// with keys, only those species (as gbif_box_search_url in
// backend/api/gbif_links.py writes each species' link).
export function gbifBoxSearchUrl({ keys = [], box, years = null }) {
  return gbifSearchUrl({ keys, geometry: boxWkt(box), years })
}

// True when a ring of [lng, lat] corners (not closed) runs clockwise on a
// map with longitude across and latitude up: its signed area (the shoelace
// sum, added up in this order, as ring_is_clockwise in
// backend/api/gbif_links.py does, so both sides get the same sign) is
// below zero.
export function ringIsClockwise(ring) {
  let total = 0
  for (let index = 0; index < ring.length; index += 1) {
    const [lng, lat] = ring[index]
    const [nextLng, nextLat] = ring[(index + 1) % ring.length]
    total += lng * nextLat - nextLng * lat
  }
  return total < 0
}

// One ring of [lng, lat] corners (not closed, as the area's shapes hold
// them) as WKT for GBIF: POLYGON((lng lat,...)), turned counter-clockwise if
// it was clockwise (keeping its first corner first), closed by repeating
// the first corner, six decimals. The same text as ring_wkt in
// backend/api/gbif_links.py.
export function ringWkt(ring) {
  let corners = [...ring]
  if (ringIsClockwise(corners)) {
    corners = [corners[0], ...corners.slice(1).reverse()]
  }
  corners.push(corners[0])
  const points = corners.map(([lng, lat]) => `${lng.toFixed(DECIMALS)} ${lat.toFixed(DECIMALS)}`)
  return `POLYGON((${points.join(',')}))`
}

// The GBIF geometry values of an area's shapes (rings, each as ringWkt
// takes it): one POLYGON per shape, in the order given. GBIF searches the
// union of several geometry parameters, where a MULTIPOLYGON of
// overlapping shapes is refused (tested on GBIF's API in November 2026).
export function ringsWkt(rings) {
  return rings.map(ringWkt)
}

// The address of a GBIF occurrence search inside an area of one or more
// shapes (rings, see ringsWkt), one geometry parameter per shape, PRESENT
// records only, for a year range ([from, to]) or every year (null). With no
// keys (the area panel's link) it finds every species there; with keys,
// only those species (as gbif_rings_search_url in
// backend/api/gbif_links.py writes each species' link). A box's ring
// (west-south, east-south, east-north, west-north) gives exactly
// gbifBoxSearchUrl's link.
export function gbifAreaSearchUrl({ keys = [], rings, years = null }) {
  return gbifSearchUrl({ keys, geometry: ringsWkt(rings), years })
}

// Writes a GBIF occurrence search address, the one place the links are
// made: the Catalogue of Life checklist, one taxonKey per species key, the
// area as WKT (one geometry, or a list of them, one parameter each),
// PRESENT records only, and the years ([from, to]) when given.
function gbifSearchUrl({ keys, geometry, years = null }) {
  const params = new URLSearchParams({ checklistKey: GBIF_CHECKLIST_KEY })
  for (const key of keys) {
    params.append('taxonKey', key)
  }
  for (const one of Array.isArray(geometry) ? geometry : [geometry]) {
    params.append('geometry', one)
  }
  // GBIF renamed this value to DETECTED in November 2026 (and ABSENT to
  // NOT_DETECTED). PRESENT was checked on 2026-12-17 and still works:
  // gbif.org reads it as "Occurrence status: Detected" and finds the
  // records. If the links start showing zero records, change PRESENT to
  // DETECTED here and in backend/api/gbif_links.py (gbif_search_url and
  // gbif_area_link_maker, which must write the same text), update the tests
  // that expect PRESENT (frontend/tests/gbifLinks.test.js,
  // SpeciesCard.test.jsx, area.test.js, AreaSpeciesPanel.test.jsx;
  // backend/tests/test_export.py, test_area.py, test_area_species.py) and
  // frontend/NOTES.md, then deploy.
  params.set('occurrenceStatus', 'PRESENT')
  if (years) {
    params.set('year', `${years[0]},${years[1]}`)
  }
  return `${GBIF_OCCURRENCE_SEARCH}?${params}`
}
