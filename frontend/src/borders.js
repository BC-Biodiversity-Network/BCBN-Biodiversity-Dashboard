// What it does: The country and province border lines over the hexagons.
// Where you see it: Species map: the grey border lines.
// Used by: HexMap.jsx
// Details: see the comment just below.
//
// Country, province and state borders on the species map, drawn above the
// hexagons so a visitor can see where BC ends.
//
// No new data: the lines come from the basemap's own vector tiles (the
// OpenMapTiles "boundary" layer of OpenFreeMap's "openmaptiles" source,
// the same tiles the basemap style draws). The style's own border layers
// (boundary_2, boundary_3, boundary_disputed) sit under the hexagons and
// are left as they are; these two layers draw the same lines again, on top
// (see BorderLayers in HexMap.jsx). They are MapLibre layers, which deck.gl
// never picks, so a click on a border reaches the hexagon under it.

// The basemap's vector source and the layer in it that holds the borders,
// as the OpenFreeMap "bright" style names them (read by Lucia from
// https://tiles.openfreemap.org/styles/bright, December 2026).
export const BORDER_SOURCE = 'openmaptiles'
export const BORDER_SOURCE_LAYER = 'boundary'

// The two layers' ids: the white casing first, the grey line on top of it.
export const BORDER_CASING_LAYER_ID = 'borders-casing'
export const BORDER_LINE_LAYER_ID = 'borders-line'

// OpenMapTiles' admin_level for a country border (2) and for a province or
// state border (4). Levels 3, 5 and 6 are left out: in BC, level 6 would
// draw the regional districts.
export const COUNTRY_LEVEL = 2
export const PROVINCE_LEVEL = 4

// Which border lines are drawn: country and province or state borders on
// land. Sea borders (maritime 1) are left out, as they would cross the
// water off the coast. Disputed borders are kept and look the same.
export const BORDER_FILTER = [
  'all',
  ['match', ['get', 'admin_level'], [COUNTRY_LEVEL, PROVINCE_LEVEL], true, false],
  ['!=', ['get', 'maritime'], 1],
]

// The border line's colour: gray70 (#b3b3b3), a light grey, so the borders
// stay in the background. Evan's choice (Dec 7, 2026); it was dark grey
// (#333333) before.
export const BORDER_LINE_COLOR = '#b3b3b3'

// How the borders look: a light grey line (BORDER_LINE_COLOR) on a wider
// white casing, so the line still shows on dark hexagon colours. The
// widths are in screen pixels, [at BORDER_WIDTH_ZOOMS[0], at
// BORDER_WIDTH_ZOOMS[1]], in between growing in a straight line and staying
// the same past either end. Country borders are a little wider than
// province and state borders. Both stay thinner than an area's outline
// (SHAPE_OUTLINE in areaLayers.js: 2 px dark on 4.5 px white), so a drawn
// area still stands out where it runs along a border.
export const BORDER_STYLE = {
  // The line's colour: gray70 (BORDER_LINE_COLOR), much lighter than the
  // area outline and the open hexagon's outline (#1a1a1a).
  line: BORDER_LINE_COLOR,
  // The casing's colour: white, like the hexagon edges.
  casing: '#ffffff',
  // The grey line's width for a country border and for a province or state border.
  countryWidth: [1.5, 2],
  provinceWidth: [1, 1.5],
  // How much wider the casing is than the line it sits under: 0.75 px of
  // white on each side.
  casingExtra: 1.5,
}

// The zooms the widths above are given for: 4, just wider than the page's
// first view of BC (4.5), and 9, about where the smallest hexagons show.
export const BORDER_WIDTH_ZOOMS = [4, 9]

/**
 * The line-width value for the borders: grows with the zoom between
 * BORDER_WIDTH_ZOOMS, wider for country borders than for province and
 * state borders, with extra pixels added to every width (0 for the grey
 * line, BORDER_STYLE.casingExtra for the casing).
 */
export function borderWidth(extra = 0) {
  const [low, high] = BORDER_WIDTH_ZOOMS
  const byLevel = (index) => [
    'match', ['get', 'admin_level'],
    COUNTRY_LEVEL, BORDER_STYLE.countryWidth[index] + extra,
    BORDER_STYLE.provinceWidth[index] + extra,
  ]
  return ['interpolate', ['linear'], ['zoom'], low, byLevel(0), high, byLevel(1)]
}

// Round joins and ends, so the lines have no notches where they bend.
const BORDER_LAYOUT = { 'line-join': 'round', 'line-cap': 'round' }

/**
 * The props of the two border layers, bottom to top: the white casing,
 * then the grey line (BORDER_LINE_COLOR). Each reads the basemap's
 * boundary layer with BORDER_FILTER, at every zoom (no minzoom). Neither
 * sets an opacity or a dash pattern, so both are solid and fully opaque.
 */
export function borderLayers() {
  const shared = {
    type: 'line', source: BORDER_SOURCE, 'source-layer': BORDER_SOURCE_LAYER, filter: BORDER_FILTER,
    layout: BORDER_LAYOUT,
  }
  return [
    { ...shared, id: BORDER_CASING_LAYER_ID, paint: { 'line-color': BORDER_STYLE.casing, 'line-width': borderWidth(BORDER_STYLE.casingExtra) } },
    { ...shared, id: BORDER_LINE_LAYER_ID, paint: { 'line-color': BORDER_STYLE.line, 'line-width': borderWidth() } },
  ]
}

// The border layers' props, made once: the map is given the same objects
// on every render, so react-map-gl never sets their paint again.
export const BORDER_LAYERS = borderLayers()
