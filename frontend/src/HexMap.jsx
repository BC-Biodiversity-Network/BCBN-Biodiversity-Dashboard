// What it does: Draws the map: base map, hexagons, layers and map controls.
// Where you see it: The species map itself; its base map is on Datasets too.
// Used by: App.jsx, DatasetMap.jsx
// Details: see the comment just below.
//
// The map itself, on the species map page: the base map, the coloured
// hexagons and the layers over them, and the controls on the map. The page
// (App.jsx) decides what to show; this file draws it and reports clicks.
//
// Layers, bottom to top:
//   1. the base map (OpenFreeMap), up to its place names;
//   2. the hexagons, deck.gl layers: the overview, a rank's or a species' map
//      (colours from colours.js, hexagon size from zoomTiers.js);
//   3. the base map's place names;
//   4. country and province borders (borders.js);
//   5. Native Land territories and names (nativeLand.js), then the white fade
//      outside BC (bcOutline.js), both only while that layer is on;
//   6. First Nations reserves and their names (reserves.js);
//   7. the area's shape outlines (areaLayers.js), then a polygon being drawn;
//   8. the open hexagon's dark outline, always on top.
//
// On the map: top-left controls (rank label, hexagon size, Species/Records,
// years from YearFilter.jsx, the area button and panel from
// AreaOfInterest.jsx, the reserves and territories switches); the legend
// (Legend.jsx); the hover box (hexTooltip.js); the credits, bottom right.
//
// It tells the page: a hexagon clicked, the rank closed, new years, every
// change to the area, and the two layer switches (see the props below).

import { useEffect, useMemo, useRef, useState } from 'react'
import Map, { Layer, Source, useControl } from 'react-map-gl/maplibre'
import { MapboxOverlay } from '@deck.gl/mapbox'
import { H3HexagonLayer } from '@deck.gl/geo-layers'
import { cellToBoundary, cellToLatLng, getResolution } from 'h3-js'

// MapLibre ships its own stylesheet. Without it the map still draws, but the
// credit line in the corner comes out unstyled.
import 'maplibre-gl/dist/maplibre-gl.css'

import { boxFromCorners, selectionTest } from './area'
import {
  SHAPE_OUTLINE, areaId, areaLegendNote, hexagonSizeText, lockedResolution, shapesBounds,
} from './areaLayers'
import AreaOfInterest from './AreaOfInterest'
import { BORDER_LAYERS } from './borders'
import { drawingFeatures, useAreaPolygon } from './areaPolygon'
import { COLOUR_SCHEMES, HEXAGON_OUTLINE, OVERVIEW_SCHEMES, hexagonColour, outlineOpacity } from './colours'
import { getSpeciesTooltip, getTooltip } from './hexTooltip'
import { OUTSIDE_BC, OUTSIDE_BC_FADE_COLOUR, OUTSIDE_BC_FADE_OPACITY } from './bcOutline'
import InfoTip from './InfoTip'
import Legend from './Legend'
import {
  NATIVE_LAND_ATTRIBUTION, NATIVE_LAND_NOTE, NO_TERRITORIES, TERRITORIES_LOADING_MESSAGE, TERRITORIES_SWITCH_LABEL,
  TERRITORY_LABEL_MIN_ZOOM, TERRITORY_STYLE, territoryLabelPoints,
} from './nativeLand'
import RankName from './RankName'
import { RESERVE_LABEL_MIN_ZOOM, RESERVE_STYLE, reserveLabelPoints, reserveOutlines } from './reserves'
import { useOverviewHexes, useRankHexes, useSpeciesHexes } from './speciesHexes'
import YearFilter from './YearFilter'
import { yearsLabel } from './yearRange'
import {
  FIT_MAX_ZOOM, MAX_ZOOM, RESOLUTIONS, hexagonWidthPixels, pickResolution, zoomShowingResolution,
} from './zoomTiers'

// The basemap style. Swap this one line to change providers (the Datasets
// page map uses it too).
export const BASEMAP_STYLE = 'https://tiles.openfreemap.org/styles/bright'

// Where the map sits when the page opens: the middle of British Columbia,
// zoomed out far enough to see the whole province.
export const INITIAL_VIEW_STATE = {
  longitude: -125,
  latitude: 54.5,
  zoom: 4.5,
}

// Which overview scale the map opens on.
//
// Species, because it reads as a pattern where records read as noise. Measured
// at resolution 5: records run 11,231 times from the middle cell to the
// largest, while species run only 125 times, so the species surface is about
// ninety times flatter.
const DEFAULT_SCHEME = 'species'

// The basemap's place names start at this layer. Drawing the hexagons
// immediately before it puts them underneath every label, so city names stay
// readable through the semi-transparent fill.
const FIRST_LABEL_LAYER_ID = 'waterway_line_label'

// The width of the species card panel on the right (see .top-right-controls
// in index.css) plus its margins, so a species is never fitted under it.
const CARD_PANEL_PX = 380 + 12 + 24

// Layer ids: every hexagon layer has its own id, one per map and per size.
//   - deck.gl matches layers between redraws by id and carries their shapes
//     over, so a shared id would draw one size's hexagons at another size.
//   - So the overview has one id per size, a species' map one per species
//     and size, and the two below one per year range too.
export function overviewLayerId(resolution) {
  return `bc-hexagons-r${resolution}`
}
export function speciesLayerId(speciesKey, resolution) {
  return `species-${speciesKey}-r${resolution}`
}
// The overview for a year range, from the API, gets its own id for each
// range and resolution, for the same reason.
export function filteredOverviewLayerId(yearsCounted, resolution) {
  return `overview-${yearsCounted.join('-')}-r${resolution}`
}
// A rank's map gets its own id for each rank, year range and resolution,
// for the same reason. rankId is rankKey(rank) (route.js).
export function rankLayerId(rankId, yearsCounted, resolution) {
  return `rank-${rankId}-${yearsCounted ? yearsCounted.join('-') : 'all'}-r${resolution}`
}

// Builds one hexagon layer: rows of { h3Cell, ... } coloured by a scale.
// schemeName tells deck.gl when the colours must be worked out again, and
// outline is how strong the white outline is, 0 to 1 (see outlineOpacity).
// selection is null, or { test, key } while an area is selected: test(cell)
// says whether a hexagon is in it (see selectionTest in area.js), and every
// other hexagon is faded (fadedColour); key names the area.
function buildHexagonLayer(id, rows, visible, schemeName, outline, selection = null) {
  const scheme = COLOUR_SCHEMES[schemeName]

  return new H3HexagonLayer({
    id,
    data: rows,
    visible,
    getHexagon: (hexagon) => hexagon.h3Cell,
    getFillColor: (hexagon) => {
      const colour = hexagonColour(hexagon, scheme)
      return selection && !selection.test(hexagon.h3Cell) ? fadedColour(colour) : colour
    },
    // DO NOT DELETE THIS. It looks redundant and is not.
    //   - deck.gl works out each hexagon's colour once and keeps it on the
    //     graphics card.
    //   - It works the colours out again only when the data changes, or when
    //     updateTriggers names something else that has.
    //   - Switching Species/Records gives a new colour function but the same
    //     data, so without this line the hexagons would keep their old colours.
    //   - The selected area's key does the same when an area is selected,
    //     changed or cleared.
    updateTriggers: { getFillColor: [schemeName, selection?.key ?? null] },
    // Left at 1 because the opacity that matters is the one carried per hexagon
    // by getFillColor above. deck.gl multiplies the two together, so anything
    // less than 1 here would scale every bin down at once and undo the ramp.
    opacity: 1,
    filled: true,
    // The white outline (see HEXAGON_OUTLINE), in screen pixels, faded out
    // when hexagons get too small for it.
    stroked: outline > 0,
    getLineColor: [...HEXAGON_OUTLINE.rgb, Math.round(outline * 255)],
    getLineWidth: HEXAGON_OUTLINE.widthPixels,
    lineWidthUnits: 'pixels',
    extruded: false,
    pickable: true,
    beforeId: FIRST_LABEL_LAYER_ID,
  })
}

// The outline of the hexagon whose panel is open: dark and thicker than the
// white outline of every hexagon, so it shows on any colour.
export const SELECTED_OUTLINE = { rgb: [26, 26, 26], widthPixels: 3 }

// The layer that outlines the clicked hexagon (cell, an H3 id). It has its
// own id for each hexagon, so deck.gl never carries one hexagon's geometry
// over to another (see buildLayers). It is drawn above the hexagons and is
// not pickable, so clicks go through to the hexagon under it.
export function selectedCellLayer(cell) {
  return new H3HexagonLayer({
    id: `selected-cell-${cell}`,
    data: [{ h3Cell: cell }],
    getHexagon: (hexagon) => hexagon.h3Cell,
    filled: false,
    stroked: true,
    getLineColor: SELECTED_OUTLINE.rgb,
    getLineWidth: SELECTED_OUTLINE.widthPixels,
    lineWidthUnits: 'pixels',
    extruded: false,
    pickable: false,
  })
}

// While an area is selected, every hexagon outside it keeps this share of
// its usual opacity, so the selected ones, in their normal colours, stand
// out.
export const FADED_SHARE = 0.3

// A hexagon's fill colour ([r, g, b, a]) faded for being outside the
// selected area: the same colour, FADED_SHARE of its opacity.
export function fadedColour([red, green, blue, alpha]) {
  return [red, green, blue, Math.round(alpha * FADED_SHARE)]
}

// A box ({ west, south, east, north }) as a GeoJSON outline, for the map to
// draw the box itself, while it is dragged and once it is drawn.
export function boxOutline({ west, south, east, north }) {
  return {
    type: 'Feature',
    properties: {},
    geometry: {
      type: 'LineString',
      coordinates: [[west, south], [east, south], [east, north], [west, north], [west, south]],
    },
  }
}

// The area's shapes, and the box being dragged (or null), as GeoJSON lines
// for the map to draw (see SHAPE_OUTLINE in areaLayers.js): each ring closed
// by going back to its first corner.
export function shapesOutline(shapes, dragged = null) {
  const rings = shapes.map((shape) => shape.ring)
  const features = rings.map((ring) => ({
    type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: [...ring, ring[0]] },
  }))
  if (dragged) {
    features.push(boxOutline(dragged))
  }
  return { type: 'FeatureCollection', features }
}

// How long after a box is drawn a click on the map is ignored, in
// milliseconds, so letting go of the mouse never also opens a hexagon.
const CLICK_AFTER_DRAW_MS = 400

// Builds every hexagon layer the map holds (deck.gl layers).
//
// The overview from the shipped files (all years)
//   - All four sizes are always built; at most one is visible: the size the
//     map shows now.
//   - None is visible while a species or a rank is open (even while its map
//     loads or has failed), or while a year range is set.
//   - The hidden ones stay on the graphics card, so changing size, closing a
//     card or going back to all years needs no new upload.
//
// The maps from the API, each added once its data has arrived
//   - a rank's map (rankOpen, rankData; rankId names the rank): the
//     overview's two views, colours and bins, for the rank's species only;
//   - the overview for a year range (overviewFiltered, filteredOverview);
//   - a species' map (speciesData), in the species map's own colours.
//
// Also
//   - While an area is selected (selection), every hexagon outside it is
//     faded, on every map; resolution is then the area's (areaLayers.js).
//   - The open hexagon's outline (selectedCell) comes last, above the rest.
//   - A layer object is only a description: make new ones each time and never
//     hand an old one back, or hexagons of one size show under another.
export function buildLayers({
  overviewRows, resolution, schemeName, speciesOpen, speciesData, outline = 1,
  overviewFiltered = false, filteredOverview = null, selectedCell = null,
  rankOpen = false, rankData = null, rankId = null, selection = null,
}) {
  const layers = RESOLUTIONS.map((r) => {
    const rows = overviewRows[r]
    if (!rows || rows.length === 0) {
      return null
    }
    const visible = !speciesOpen && !rankOpen && !overviewFiltered && r === resolution
    return buildHexagonLayer(overviewLayerId(r), rows, visible, schemeName, outline, selection)
  })

  if (!speciesOpen && rankOpen && rankData) {
    layers.push(buildHexagonLayer(
      rankLayerId(rankId, rankData.yearsCounted, rankData.resolution), rankData.rows, true, schemeName, outline,
      selection))
  }

  if (!speciesOpen && !rankOpen && overviewFiltered && filteredOverview) {
    layers.push(buildHexagonLayer(
      filteredOverviewLayerId(filteredOverview.yearsCounted, filteredOverview.resolution),
      filteredOverview.rows, true, schemeName, outline, selection))
  }

  if (speciesOpen && speciesData) {
    // Faded outside an area as the other maps are; the colour scale stays
    // the species map's own.
    layers.push(buildHexagonLayer(
      speciesLayerId(speciesData.specieskey, speciesData.resolution),
      speciesData.rows, true, 'speciesMap', outline, selection))
  }

  if (selectedCell) {
    layers.push(selectedCellLayer(selectedCell))
  }

  return layers.filter((layer) => layer !== null)
}

// The first word of a rank map's legend title, for each view: "Species of
// Turdus per hexagon", "Records of Turdus per hexagon".
const RANK_CAPTION_WORDS = { species: 'Species', records: 'Records' }

// The hover box for whichever map the pointer is over.
function tooltipFor(info) {
  return info.layer?.id.startsWith('species-') ? getSpeciesTooltip(info) : getTooltip(info)
}

// The box around a set of hexagons, as [[west, south], [east, north]], from
// the corners of every hexagon, so the whole of each hexagon fits.
export function boundsOfCells(rows) {
  let west = Infinity
  let south = Infinity
  let east = -Infinity
  let north = -Infinity
  for (const row of rows) {
    for (const [lat, lng] of cellToBoundary(row.h3Cell)) {
      west = Math.min(west, lng)
      east = Math.max(east, lng)
      south = Math.min(south, lat)
      north = Math.max(north, lat)
    }
  }
  return [[west, south], [east, north]]
}

// The space to leave around a species when the map is fitted to it: room for
// the card panel on the right when the window is wide enough to have the
// panel beside the map, and for the legend at the bottom. On a narrow screen
// the panel covers the map anyway, so only a small margin is kept.
export function fitPadding(width, height) {
  const right = width > 2.2 * CARD_PANEL_PX ? CARD_PANEL_PX : 24
  const bottom = height > 500 ? 150 : 24
  return { top: 24, left: 24, right, bottom }
}

// The least width of map, in pixels, to keep free between the panels when
// the map is fitted to an area; below it the panels' widths are not left
// free (they cover most of the map anyway, as on a phone).
export const AREA_FIT_MIN_MAP_PX = 200

// The margin left between an area's shapes and the panel beside them.
const AREA_FIT_MARGIN_PX = 24

/**
 * The space to leave around an area's shapes when the map is fitted to them
 * (width and height: the map's size in pixels).
 *   - It starts from fitPadding.
 *   - The left side is widened past the top-left controls and panel
 *     (leftCovered: how far in from the left edge they reach), plus a margin.
 *   - The right side is widened past the top-right panels (rightCovered).
 *   - If that would leave less than AREA_FIT_MIN_MAP_PX of map between them,
 *     fitPadding alone is used, so the shapes can still fit.
 */
export function areaFitPadding(width, height, leftCovered, rightCovered) {
  const base = fitPadding(width, height)
  const left = Math.max(base.left, leftCovered > 0 ? leftCovered + AREA_FIT_MARGIN_PX : 0)
  const right = Math.max(base.right, rightCovered > 0 ? rightCovered + AREA_FIT_MARGIN_PX : 0)
  if (width - left - right < AREA_FIT_MIN_MAP_PX) {
    return base
  }
  return { ...base, left, right }
}

/**
 * How far in from the map's left and right edges the panels over it reach,
 * in pixels: { left, right }. container is the map's element.
 *   - left: the top-left controls, with the area panel when it is open.
 *   - right: everything at the top right: the search box and the card or
 *     panel under it.
 *   - 0 for a side with nothing on screen, or when it cannot be measured.
 */
export function panelsCover(container) {
  const page = container?.closest?.('.map-area')
  const map = container?.getBoundingClientRect?.()
  if (!page || !map) {
    return { left: 0, right: 0 }
  }
  // The part of the map one element covers, from the edge it sits on.
  const reach = (selector, fromLeft) => {
    const box = page.querySelector(selector)?.getBoundingClientRect()
    if (!box || box.width === 0) {
      return 0
    }
    return Math.max(0, fromLeft ? box.right - map.left : map.right - box.left)
  }
  return { left: reach('.top-left-controls', true), right: reach('.top-right-controls', false) }
}

/**
 * Moves the map so that every shape of an area (shapes, see areaShapes.js)
 * is in view, however far apart they are, clear of the panels on either
 * side (see areaFitPadding), over duration milliseconds (0 to jump).
 */
export function fitMapToShapes(map, shapes, duration) {
  const container = map.getContainer()
  const cover = panelsCover(container)
  map.fitBounds(shapesBounds(shapes), {
    padding: areaFitPadding(container.clientWidth, container.clientHeight, cover.left, cover.right),
    duration,
  })
}

// No hover box over a hexagon (while drawing).
function noTooltip() {
  return null
}

// The cursor while drawing a box: a crosshair over the whole map.
function crosshairCursor() {
  return 'crosshair'
}

// The cursor otherwise: deck.gl's own, a hand that grabs while dragging.
function dragCursor({ isDragging }) {
  return isDragging ? 'grabbing' : 'grab'
}

// The "First Nations reserves" switch in the top-left controls: a checkbox
// styled as a switch, with a small swatch in the layer's colours. Its label
// says "First Nations" because "Reserves" alone means little to most
// visitors (Evan's decision). shown is whether the layer is on;
// onChange(shown) changes it.
export function ReservesSwitch({ shown, onChange }) {
  return (
    <label className="reserves-switch">
      <input type="checkbox" role="switch" checked={shown} onChange={(event) => onChange(event.target.checked)} />
      <span className="reserves-swatch" aria-hidden="true"
        style={{ borderColor: RESERVE_STYLE.line, background: RESERVE_STYLE.fill }} />
      First Nations reserves
    </label>
  )
}

// The "Indigenous territories (Native Land)" switch, under the reserves'
// switch. shown is whether the layer is on; onChange(shown) changes it.
//   - It is the same kind of switch, with a dashed swatch in the layer's
//     colour.
//   - A "?" opens NATIVE_LAND_NOTE (Native Land's notes on their map); it sits
//     outside the label, so clicking it never flips the switch.
//   - Under it: a line while the territories load (loading), or the failure
//     message (message, or null).
export function TerritoriesSwitch({ shown, loading = false, message = null, onChange }) {
  return (
    <div className="territories-control">
      <div className="reserves-switch territories-switch">
        <label className="territories-switch-label">
          <input type="checkbox" role="switch" checked={shown} onChange={(event) => onChange(event.target.checked)} />
          <span className="territories-swatch" aria-hidden="true" style={{ borderColor: TERRITORY_STYLE.line }} />
          {TERRITORIES_SWITCH_LABEL}
        </label>
        <InfoTip label="?" className="help-button" ariaLabel="About the Native Land territories">
          {NATIVE_LAND_NOTE}
        </InfoTip>
      </div>
      {shown && loading && <div className="territories-note" role="status">{TERRITORIES_LOADING_MESSAGE}</div>}
      {message && <div className="territories-note territories-error" role="alert">{message}</div>}
    </div>
  )
}

// The country, province and state borders (see borders.js): a white casing
// with a light grey line on it, MapLibre layers from the base map's own data.
//   - With no beforeId they go on top of the base map, so above the hexagons
//     and the place names.
//   - They are given to the map before the territories, reserves and area
//     outline, so those are drawn above them.
//   - The open hexagon's outline is still above them: deck.gl puts it back
//     on top each time it updates.
//   - They take no clicks, so a click on a border reaches the hexagon under it.
function BorderLayers() {
  return (
    <>
      {BORDER_LAYERS.map((layer) => <Layer key={layer.id} {...layer} />)}
    </>
  )
}

// The reserve layer, MapLibre layers above the hexagons: a faint fill, the
// outline, and the names from RESERVE_LABEL_MIN_ZOOM.
//   - outlines is a GeoJSON FeatureCollection (see reserveOutlines); labels
//     is one point per reserve with its name (see reserveLabelPoints).
//   - shown is whether they are visible.
//   - They take no clicks or hover, so both reach the hexagon underneath.
//   - The names are shown exactly as the source writes them, case included.
function ReserveLayers({ outlines, labels, shown }) {
  const visibility = shown ? 'visible' : 'none'
  return (
    <>
      <Source id="reserves" type="geojson" data={outlines}>
        <Layer id="reserves-fill" type="fill" layout={{ visibility }}
          paint={{ 'fill-color': RESERVE_STYLE.fill, 'fill-opacity': RESERVE_STYLE.fillOpacity }} />
        <Layer id="reserves-line" type="line" layout={{ visibility }}
          paint={{ 'line-color': RESERVE_STYLE.line, 'line-width': RESERVE_STYLE.lineWidth }} />
      </Source>
      <Source id="reserve-labels" type="geojson" data={labels}>
        <Layer id="reserves-label" type="symbol" minzoom={RESERVE_LABEL_MIN_ZOOM}
          layout={{
            visibility,
            'text-field': ['get', 'name'],
            'text-font': RESERVE_STYLE.font,
            'text-size': RESERVE_STYLE.textSize,
            'text-max-width': 8,
          }}
          paint={{ 'text-color': RESERVE_STYLE.text, 'text-halo-color': RESERVE_STYLE.textHalo, 'text-halo-width': 1.5 }} />
      </Source>
    </>
  )
}

// The Native Land territories, MapLibre layers above the hexagons and the
// borders and under the reserves. shown is whether they are visible.
//   - Outlines: a thin dashed line with no fill, exactly as Native Land sent
//     them (outlines, or NO_TERRITORIES before they load).
//   - Names from TERRITORY_LABEL_MIN_ZOOM (labels: one point per territory,
//     see territoryLabelPoints).
//   - Like the reserves, they take no clicks or hover.
//   - The source carries Native Land Digital's credit, which MapLibre shows
//     in the map's corner only while these layers are visible.
//
// The fade outside BC (Evan's decision)
//   - Last, above the lines and names: a white veil over everything outside
//     BC's outline (OUTSIDE_BC and its opacity are in bcOutline.js).
//   - Shown only with the territories, so their parts outside BC stay
//     visible but faded; nothing is cut.
//   - It covers nothing inside BC, sits under the reserves and the area's
//     outline, and takes no clicks.
function TerritoryLayers({ outlines, labels, shown }) {
  const visibility = shown ? 'visible' : 'none'
  return (
    <>
      <Source id="native-land-territories" type="geojson" data={outlines} attribution={NATIVE_LAND_ATTRIBUTION}>
        <Layer id="native-land-line" type="line" layout={{ visibility }}
          paint={{
            'line-color': TERRITORY_STYLE.line, 'line-width': TERRITORY_STYLE.lineWidth,
            'line-dasharray': TERRITORY_STYLE.lineDash,
          }} />
      </Source>
      <Source id="native-land-labels" type="geojson" data={labels}>
        <Layer id="native-land-label" type="symbol" minzoom={TERRITORY_LABEL_MIN_ZOOM}
          layout={{
            visibility,
            'text-field': ['get', 'name'],
            'text-font': TERRITORY_STYLE.font,
            'text-size': TERRITORY_STYLE.textSize,
            'text-max-width': 8,
          }}
          paint={{
            'text-color': TERRITORY_STYLE.text, 'text-halo-color': TERRITORY_STYLE.textHalo, 'text-halo-width': 1.5,
          }} />
      </Source>
      <Source id="outside-bc-fade" type="geojson" data={OUTSIDE_BC}>
        <Layer id="outside-bc-fade" type="fill" layout={{ visibility }}
          paint={{ 'fill-color': OUTSIDE_BC_FADE_COLOUR, 'fill-opacity': OUTSIDE_BC_FADE_OPACITY }} />
      </Source>
    </>
  )
}

// Puts the deck.gl layers onto the MapLibre map.
//
// useControl is react-map-gl's way of adding something to the map and taking
// it away again when the map goes. "interleaved: true" asks deck.gl to draw
// into the same canvas as the basemap, which is what lets a layer sit between
// the basemap's roads and its labels.
function DeckGLOverlay(props) {
  const overlay = useControl(() => new MapboxOverlay(props))

  // The overlay is created once, so it has to be told about new layers
  // whenever they change.
  overlay.setProps(props)

  return null
}

// The two buttons that choose what the overview hexagons are coloured by.
function SchemeToggle({ current, onChange }) {
  return (
    <div className="variable-toggle">
      {OVERVIEW_SCHEMES.map((name) => (
        <button
          key={name}
          type="button"
          className={name === current ? 'toggle-button selected' : 'toggle-button'}
          onClick={() => onChange(name)}
        >
          {COLOUR_SCHEMES[name].buttonLabel}
        </button>
      ))}
    </div>
  )
}

// The summary under a legend, for map data from the API, for example
// "964,801 records in 17,412 hexagons", with the years when a range was
// counted: "467,303 records in 13,278 hexagons, 2000 to 2020". The years are
// the ones of the map on screen, which while a new range loads is still the
// previous one.
export function hexesSummary(data) {
  const records = `${data.recordsShown.toLocaleString()} ${data.recordsShown === 1 ? 'record' : 'records'}`
  const hexagons = `${data.hexagonCount.toLocaleString()} ${data.hexagonCount === 1 ? 'hexagon' : 'hexagons'}`
  const years = data.yearsCounted ? `, ${yearsLabel(data.yearsCounted)}` : ''
  return `${records} in ${hexagons}${years}`
}

// The note under the summary when records with no date were left out of a
// year range, or null when none were.
export function noDateNote(data) {
  const count = data?.recordsNoYearLeftOut ?? 0
  if (!data?.yearsCounted || count === 0) {
    return null
  }
  return `${count.toLocaleString()} ${count === 1 ? 'record' : 'records'} with no date ${count === 1 ? 'is' : 'are'} not shown.`
}

// The status line under a legend for map data from the API: loading, a
// failure (what names what failed to load), or null.
function apiStatus(hexes, what) {
  if (hexes.error) {
    return `Could not load ${what}: ${hexes.error.message}`
  }
  return hexes.loading ? 'Loading hexagons...' : null
}

// The map. What it draws is summed up at the top of this file; its props,
// by topic:
//
// The maps shown
//   - overview: { rows: { 4: [...], ... }, loading, error }, the overview
//     files the page loaded.
//   - species: null, or { key, name, id } for the species whose card is
//     open; name is its scientific name, for the legend.
//   - The key may be an old merged key; id changes on every pick, so the map
//     moves to the species even when it is picked twice.
//   - rank: null, or { rank, name, path, id } for the open rank (never with a
//     species); rankId is rankKey(rank) from route.js.
//   - A rank's map is the overview limited to the rank's species, with a
//     "Showing genus Turdus" label whose x calls onCloseRank.
//   - The rank's id changes on every opening, so the map moves to it again.
//   - The Species/Records toggle shows on the overview and on a rank's map,
//     not on a species' map.
//
// Years
//   - years: the range for whichever map is shown, or null for all years
//     (the overview then uses the shipped files).
//   - yearBounds: { firstYear, lastYear } from /api/meta, or null;
//     onYearsChange sets a new range (see YearFilter.jsx).
//
// Hexagons
//   - selectedCell: the id of the hexagon whose panel is open (or null),
//     outlined on the map.
//   - onCellClick(cell): called when a hexagon is clicked, on any map.
//
// Area of interest (the panel itself is AreaOfInterest.jsx)
//   - selectedArea: { shapes, res, cells }, or null. While there is one, the
//     map shows the area's hexagon size at every zoom (see areaLayers.js).
//   - Every hexagon outside the area is faded, and each shape is outlined.
//   - "Box": dragging draws a box instead of moving the map; Esc or "Box"
//     again cancels; letting go calls onAreaDrawn(box, res).
//   - The page does not use that res: the area's size is its own, Auto or
//     picked in the panel (onAreaSizeChange(res, or null for Auto)).
//   - "Polygon": each click adds a point and dragging still moves the map
//     (see areaPolygon.js).
//   - Clicking the first point, Enter, a double-click or "Finish" calls
//     onAreaPolygon(ring): null if it was used, or why not (drawing goes on).
//   - onAreaPasted(text): from the Paste and Upload tabs; null if it was
//     used, or why not.
//   - onRemoveShape(index), onAreaBack ("Previous area") and onClearArea
//     change the area; the last two are null when there is nothing to do.
//   - onShowArea: the "Show area" button; null while the area panel is open
//     or covered.
//   - areaMessage: why the last shape was refused (or null), with an x that
//     calls onDismissAreaMessage.
//   - fitArea: { shapes, id }; each new one moves the map to show all the
//     shapes. A shared link's area is fitted when the map loads.
//
// Reserves
//   - reserves: the /api/reserves answer, or null while it loads or if it
//     failed; unless it says available, there is no switch and no layer.
//   - reservesShown: whether the layer is on; onReservesShownChange(shown)
//     switches it.
//
// Native Land territories
//   - The switch is always there; territoriesShown says whether it is on, and
//     onTerritoriesShownChange(shown) switches it.
//   - territories: their FeatureCollection once loaded, else null;
//     territoriesLoading and territoriesMessage give the line under the switch.
//   - The lines and the fade are drawn only once loaded and switched on.
export default function HexMap({
  overview, species, years = null, yearBounds = null, onYearsChange = () => {}, selectedCell = null,
  onCellClick = () => {}, rank = null, rankId = null, onCloseRank = () => {},
  selectedArea = null, onAreaDrawn = () => {}, areaMessage = null, onDismissAreaMessage = () => {},
  onClearArea = null, onShowArea = null, onRemoveShape = () => {}, onAreaBack = null, fitArea = null,
  onAreaPasted = () => null, onAreaSizeChange = () => {}, onAreaPolygon = () => null, reserves = null,
  reservesShown = true, onReservesShownChange = () => {}, territories = null, territoriesShown = false,
  territoriesLoading = false, territoriesMessage = null, onTerritoriesShownChange = () => {},
}) {
  const mapRef = useRef(null)
  // The size the zoom chooses, the size an area locks the map to (null for
  // none, see lockedResolution), and the size the map shows: the area's
  // while there is one, else the zoom's.
  const [zoomResolution, setResolution] = useState(() => pickResolution(INITIAL_VIEW_STATE.zoom, null))
  const lockedRes = lockedResolution(selectedArea)
  const resolution = lockedRes ?? zoomResolution
  const [schemeName, setSchemeName] = useState(DEFAULT_SCHEME)
  // How strong the hexagon outline is, 0 to 1, from how big hexagons of the
  // size shown are on screen at the map's zoom (zoomNow; see outlineOpacity).
  // Only changes in quarter steps.
  const zoomNow = useRef(INITIAL_VIEW_STATE.zoom)
  const [outline, setOutline] = useState(
    () => outlineOpacity(hexagonWidthPixels(resolution, INITIAL_VIEW_STATE.zoom)))
  const speciesHexes = useSpeciesHexes(species?.key ?? null, years, resolution)
  const speciesData = species ? speciesHexes.data : null
  // The rank's map, only asked for while a rank (and no species) is open.
  const rankOpen = Boolean(rank) && !species
  const rankHexes = useRankHexes(rankOpen ? rank : null, years, resolution)
  const rankData = rankOpen ? rankHexes.data : null
  // The overview for a year range, only asked for while no species or rank
  // is open.
  const overviewHexes = useOverviewHexes(species || rankOpen ? null : years, resolution)
  const overviewFiltered = years !== null
  // The id of the species the map was last moved to.
  const fittedFor = useRef(null)
  // Whether the user is drawing a box, the drag so far ({ from, to }, each
  // [lng, lat], or null before it starts), and when the last box was drawn.
  const [drawing, setDrawing] = useState(false)
  const [drag, setDrag] = useState(null)
  const lastDrawn = useRef(0)
  // The polygon being drawn (see areaPolygon.js).
  const polygon = useAreaPolygon({
    onFinish: finishPolygon,
    project: (lngLat) => mapRef.current.project(lngLat),
  })
  const drawingAny = drawing || polygon.active
  // Whether the "Create an area of interest" panel is open.
  const [areaPanelOpen, setAreaPanelOpen] = useState(false)
  // While an area is selected: which hexagons are in it (see
  // buildHexagonLayer), worked out once per area.
  const selection = useMemo(
    () => (selectedArea ? { test: selectionTest(selectedArea.cells, selectedArea.res), key: areaId(selectedArea) } : null),
    [selectedArea])

  // The outline's strength for a new size shown without the map moving (an
  // area added, cleared or resized).
  useEffect(() => {
    setOutline(outlineOpacity(hexagonWidthPixels(resolution, zoomNow.current)))
  }, [resolution])

  // The reserve outlines and one label point per reserve, worked out once
  // per answer from /api/reserves.
  const reserveShapes = useMemo(() => {
    const outlines = reserveOutlines(reserves)
    return { outlines, labels: reserveLabelPoints(outlines) }
  }, [reserves])

  // The territory outlines and one label point per territory, worked out once
  // per load (the outlines themselves are passed on untouched).
  const territoryShapes = useMemo(() => {
    const outlines = territories ?? NO_TERRITORIES
    return { outlines, labels: territoryLabelPoints(outlines) }
  }, [territories])

  const layers = useMemo(
    () => buildLayers({
      overviewRows: overview.rows, resolution, schemeName, speciesOpen: Boolean(species), speciesData, outline,
      overviewFiltered, filteredOverview: overviewHexes.data, selectedCell, rankOpen, rankData, rankId, selection,
    }),
    [overview.rows, resolution, schemeName, species, speciesData, outline, overviewFiltered, overviewHexes.data,
      selectedCell, rankOpen, rankData, rankId, selection],
  )

  // Esc cancels drawing a box. (Opening another species, rank, hexagon or
  // area ends drawing too: see pageKey below.)
  useEffect(() => {
    if (!drawing) {
      return undefined
    }
    function cancelOnEscape(event) {
      if (event.key === 'Escape') {
        stopDrawing()
      }
    }
    window.addEventListener('keydown', cancelOnEscape)
    return () => window.removeEventListener('keydown', cancelOnEscape)
  }, [drawing])

  // Ends drawing whenever the map turns to another page: another species,
  // rank, hexagon or area, whether by Back or Forward, a link, a list or a
  // panel's x. Drawing belongs to the page it was started on, so after Back
  // the map never stays waiting for a box the visitor no longer expects.
  // (A box drawn changes the area too, which ends drawing as it should.)
  const pageKey = [species?.id ?? null, rankId, selectedCell, selectedArea ? areaId(selectedArea) : null].join('|')
  useEffect(() => {
    stopDrawing()
  }, [pageKey])

  // Moves the map to a newly picked species once its first hexagons arrive.
  //   - It fits them in view beside the card, but no closer than FIT_MAX_ZOOM,
  //     so one or two records do not fill the screen.
  //   - Only the hexagons are used to move the map; no coordinates are shown.
  //   - It does not move while a hexagon's panel is open: the map stays there.
  //   - It does not move while an area is shown: the visitor is looking at the
  //     area (a link with an area is fitted to it by handleLoad).
  //   - Either way the species counts as moved to, so closing the panel or
  //     clearing the area later does not make the map jump.
  useEffect(() => {
    const map = mapRef.current
    if (!species || !speciesData || speciesData.rows.length === 0 || !map
        || fittedFor.current === species.id) {
      return
    }
    fittedFor.current = species.id
    if (selectedCell || selectedArea) {
      return
    }
    const container = map.getContainer()
    map.fitBounds(boundsOfCells(speciesData.rows), {
      padding: fitPadding(container.clientWidth, container.clientHeight),
      maxZoom: FIT_MAX_ZOOM,
      duration: 900,
    })
  }, [species, speciesData, selectedCell, selectedArea])

  // Moves the map to a newly opened rank once its first hexagons arrive, by
  // the same rules as for a species (above): not while a hexagon's panel is
  // open or an area is shown, and no jump later.
  const rankFittedFor = useRef(null)
  useEffect(() => {
    const map = mapRef.current
    if (!rankOpen || !rankData || rankData.rows.length === 0 || !map || rankFittedFor.current === rank.id) {
      return
    }
    rankFittedFor.current = rank.id
    if (selectedCell || selectedArea) {
      return
    }
    const container = map.getContainer()
    map.fitBounds(boundsOfCells(rankData.rows), {
      padding: fitPadding(container.clientWidth, container.clientHeight),
      maxZoom: FIT_MAX_ZOOM,
      duration: 900,
    })
  }, [rankOpen, rank, rankData, selectedCell, selectedArea])

  // For the effect below, without making it run on every zoom:
  //   - mapReady: whether the map has loaded (handleLoad has run).
  //   - resolutionNow: the size of the hexagons on screen now.
  //   - That can differ from the zoom's size: a map from the API keeps its last
  //     hexagons while those of a new size load.
  const mapReady = useRef(false)
  const resolutionNow = useRef(resolution)
  const shownData = species ? speciesData : rankOpen ? rankData : overviewFiltered ? overviewHexes.data : null
  resolutionNow.current = shownData?.resolution ?? resolution

  // Shows the open hexagon as it was when clicked, whenever the address names
  // a hexagon the map does not show that way (for example after Back).
  //   - The map moves to it when it is off screen.
  //   - It zooms to hexagons of its size when the map shows another size.
  //   - While an area locks the size, zooming would not help, so the map only
  //     moves.
  //   - A hexagon just clicked is on screen at its size, so the map stays
  //     still.
  //   - The outline comes from the address (selectedCell), so the panel and the
  //     outline always name the same hexagon.
  //   - Before the map has loaded, handleLoad places it instead.
  //   - It checks mapReady, not map.loaded(): MapLibre says false while a
  //     source updates, as one does right after Back, and the map would stay.
  useEffect(() => {
    const map = mapRef.current
    if (!selectedCell || !map || !mapReady.current) {
      return
    }
    const [lat, lng] = cellToLatLng(selectedCell)
    const cellResolution = getResolution(selectedCell)
    const otherSize = cellResolution !== resolutionNow.current
    if (otherSize || !map.getBounds().contains([lng, lat])) {
      const zoom = otherSize && lockedRes === null ? { zoom: zoomShowingResolution(cellResolution) } : {}
      map.easeTo({ center: [lng, lat], ...zoom, duration: 900 })
    }
  }, [selectedCell, species?.id])

  // Moves the map so all the shapes in fitArea ({ shapes, id }) are in view,
  // clear of the panels; each new id asks again (see fitMapTo in App.jsx).
  //   - The page sets it after a paste, an upload or "Previous area".
  //   - A box or polygon drawn is on screen already; "Clear area", Back and
  //     Forward leave the map where it is.
  //   - Before the map has loaded, handleLoad fits the area instead.
  useEffect(() => {
    const map = mapRef.current
    if (!fitArea || !map || !mapReady.current) {
      return
    }
    fitMapToShapes(map, fitArea.shapes, 900)
  }, [fitArea])

  // When the page opens with a hexagon in the address (a shared link), moves
  // the map to it, at a zoom where hexagons of its size are shown; with an
  // area, fits all its shapes in view, clear of the panels (fitMapToShapes).
  function handleLoad() {
    mapReady.current = true
    const map = mapRef.current
    if (map && selectedArea) {
      fitMapToShapes(map, selectedArea.shapes, 0)
      return
    }
    if (!selectedCell || !map) {
      return
    }
    const [lat, lng] = cellToLatLng(selectedCell)
    map.jumpTo({ center: [lng, lat], zoom: zoomShowingResolution(getResolution(selectedCell)) })
  }

  // Opens the panel of the hexagon under a click, on either map; not while
  // drawing a box or a polygon, nor just after one is drawn (letting go of
  // the mouse, or the click that closes a polygon).
  function handleClick(info) {
    const cell = info.object?.h3Cell
    if (cell && !drawingAny && Date.now() - lastDrawn.current > CLICK_AFTER_DRAW_MS) {
      onCellClick(cell)
    }
  }

  // Opens or closes the "Create an area of interest" panel; closing it
  // stops drawing and drops any message about the last shape.
  function openAreaPanel(open) {
    setAreaPanelOpen(open)
    if (!open) {
      stopDrawing()
      onDismissAreaMessage()
    }
  }

  // Starts or cancels drawing a box (the panel's "Box" button). Starting
  // clears any message about the last shape.
  function toggleDrawing() {
    if (drawing) {
      stopDrawing()
    } else {
      onDismissAreaMessage()
      setDrawing(true)
    }
  }

  // Stops drawing without a box, and drops a polygon being drawn.
  function stopDrawing() {
    setDrawing(false)
    setDrag(null)
    polygon.cancel()
  }

  /**
   * Hands a finished polygon (ring, [lng, lat] points) on to be put in
   * place of the area; returns null, or why it was refused (see
   * onAreaPolygon).
   */
  function finishPolygon(ring) {
    const problem = onAreaPolygon(ring)
    if (!problem) {
      lastDrawn.current = Date.now()
    }
    return problem
  }

  /** A click on the map: a point for the polygon being drawn. */
  function clickMap(event) {
    polygon.click([event.lngLat.lng, event.lngLat.lat], event.point)
  }

  /** The mouse over the map: stretches a box, or follows a polygon. */
  function moveOverMap(event) {
    stretchBox(event)
    if (polygon.active && event.lngLat) {
      polygon.move([event.lngLat.lng, event.lngLat.lat])
    }
  }

  // The [lng, lat] under a mouse or touch event, or null for a touch with
  // more than one finger (left to the map, which is not moved meanwhile).
  function pointOf(event) {
    if (event.points && event.points.length > 1) {
      return null
    }
    return event.lngLat ? [event.lngLat.lng, event.lngLat.lat] : null
  }

  // Starts a box where the mouse button or finger goes down.
  function startBox(event) {
    const point = drawing ? pointOf(event) : null
    if (point) {
      event.preventDefault?.()
      setDrag({ from: point, to: point })
    }
  }

  // Stretches the box to where the mouse or finger is.
  function stretchBox(event) {
    const point = drag ? pointOf(event) : null
    if (point) {
      setDrag((current) => (current ? { ...current, to: point } : current))
    }
  }

  // Finishes the box where the mouse button or finger comes up, and hands it
  // on (see onAreaDrawn; the page does not use the size passed with it).
  function finishBox(event) {
    if (!drag) {
      return
    }
    const to = pointOf(event) ?? drag.to
    const box = boxFromCorners(drag.from, to)
    lastDrawn.current = Date.now()
    stopDrawing()
    onAreaDrawn(box, resolution)
  }

  // Called whenever the map moves. Only stores a new resolution when the tier
  // actually changes, and a new outline strength when it moves to another
  // quarter step, so panning and ordinary zooming do not redraw the page.
  // While an area locks the size, the tier is still followed (for when the
  // area is cleared), and the outline is for the locked size.
  function handleMove(event) {
    const { zoom } = event.viewState
    zoomNow.current = zoom
    const wanted = pickResolution(zoom, zoomResolution)
    if (wanted !== zoomResolution) {
      setResolution(wanted)
    }
    const wantedOutline = outlineOpacity(hexagonWidthPixels(lockedRes ?? wanted, zoom))
    if (wantedOutline !== outline) {
      setOutline(wantedOutline)
    }
  }

  const overviewReady = !overview.loading && !overview.error
  // The legend's line while an area locks the map's size, or null.
  const areaNote = areaLegendNote(lockedRes)

  // The legend, chosen in this order: a rank's map, a species' map, the
  // overview for a year range, then the plain overview, which waits for the
  // overview files to load.
  let legend = null
  if (rankOpen) {
    legend = (
      <Legend
        scheme={COLOUR_SCHEMES[schemeName]}
        caption={<>{RANK_CAPTION_WORDS[schemeName]} of <RankName rank={rank.rank} name={rank.name} /> per hexagon</>}
        summary={rankData ? hexesSummary(rankData) : null}
        leftOut={noDateNote(rankData)}
        status={apiStatus(rankHexes, `the map of this ${rank.rank}`)}
        statusIsError={Boolean(rankHexes.error)}
        areaNote={areaNote}
      />
    )
  } else if (species) {
    legend = (
      <Legend
        scheme={COLOUR_SCHEMES.speciesMap}
        caption={species.name
          ? <>Records of <i>{species.name}</i> per hexagon</>
          : 'Records of this species per hexagon'}
        summary={speciesData ? hexesSummary(speciesData) : null}
        leftOut={noDateNote(speciesData)}
        status={apiStatus(speciesHexes, 'the map of this species')}
        statusIsError={Boolean(speciesHexes.error)}
        areaNote={areaNote}
      />
    )
  } else if (overviewFiltered) {
    const data = overviewHexes.data
    legend = (
      <Legend
        scheme={COLOUR_SCHEMES[schemeName]}
        caption={COLOUR_SCHEMES[schemeName].legendCaption}
        summary={data ? hexesSummary(data) : null}
        leftOut={noDateNote(data)}
        status={apiStatus(overviewHexes, 'the map for these years')}
        statusIsError={Boolean(overviewHexes.error)}
        areaNote={areaNote}
      />
    )
  } else if (overviewReady) {
    legend = (
      <Legend scheme={COLOUR_SCHEMES[schemeName]} caption={COLOUR_SCHEMES[schemeName].legendCaption}
        areaNote={areaNote} />
    )
  }

  return (
    <>
      {!species && !rankOpen && overview.error && (
        <div className="status-message">Could not load the data: {overview.error}</div>
      )}
      {!species && !rankOpen && overview.loading && <div className="status-message">Loading hexagons...</div>}

      {/* The top-left controls wait for the overview files, unless a species
          or rank is open. The Species/Records choice (schemeName) is kept
          only in the map, not in the address. */}
      {(species || rankOpen || overviewReady) && (
        <div className="top-left-controls">
          {rankOpen && (
            <div className="rank-showing">
              <span>Showing {rank.rank} <RankName rank={rank.rank} name={rank.name} /></span>
              <button type="button" className="rank-showing-close" onClick={onCloseRank}
                aria-label="Stop showing this rank and show all species">
                ×
              </button>
            </div>
          )}
          <div className="hex-size-label">{hexagonSizeText(resolution, lockedRes !== null)}</div>
          {!species && <SchemeToggle current={schemeName} onChange={setSchemeName} />}
          <YearFilter years={years} bounds={yearBounds} onChange={onYearsChange} />
          <AreaOfInterest open={areaPanelOpen} onOpenChange={openAreaPanel}
            shapes={selectedArea?.shapes ?? []} drawing={drawing} onDrawBox={toggleDrawing}
            polygon={polygon}
            onPaste={onAreaPasted}
            size={selectedArea ? { res: selectedArea.res, picked: selectedArea.picked } : null}
            onSizeChange={onAreaSizeChange}
            onRemoveShape={onRemoveShape} onBack={onAreaBack} onClear={onClearArea ?? (() => {})}
            message={areaMessage} onDismissMessage={onDismissAreaMessage}
            onShow={onShowArea} />
          {reserves?.available && <ReservesSwitch shown={reservesShown} onChange={onReservesShownChange} />}
          <TerritoriesSwitch shown={territoriesShown} loading={territoriesLoading} message={territoriesMessage}
            onChange={onTerritoriesShownChange} />
        </div>
      )}

      {legend}

      <Map
        ref={mapRef}
        initialViewState={INITIAL_VIEW_STATE}
        mapStyle={BASEMAP_STYLE}
        style={{ width: '100%', height: '100%' }}
        // The map's own credit (© OpenMapTiles, © OpenStreetMap contributors)
        // stays written out in its corner and never shrinks to the "i"
        // button: the footer's base map credit is folded away under "About
        // this data", so this is the one visitors always see.
        attributionControl={{ compact: false }}
        onMove={handleMove}
        onLoad={handleLoad}
        maxZoom={MAX_ZOOM}
        // While drawing, a drag draws the box instead of moving the map.
        dragPan={!drawing}
        dragRotate={!drawing}
        touchZoomRotate={!drawing}
        touchPitch={!drawing}
        // While drawing a polygon, a double-click finishes it.
        doubleClickZoom={!drawingAny}
        boxZoom={!drawing}
        cursor={drawingAny ? 'crosshair' : undefined}
        onClick={clickMap}
        onDblClick={polygon.active ? polygon.finish : undefined}
        onMouseDown={startBox}
        onMouseMove={moveOverMap}
        onMouseUp={finishBox}
        onTouchStart={startBox}
        onTouchMove={stretchBox}
        onTouchEnd={finishBox}
      >
        <DeckGLOverlay layers={layers} interleaved={true} getTooltip={drawingAny ? noTooltip : tooltipFor}
          onClick={handleClick} getCursor={drawingAny ? crosshairCursor : dragCursor} />
        {/* The country, province and state borders, on every map: added
            before the reserves, so the reserves and the area's outline are
            drawn above them, and above the hexagons (see BorderLayers). */}
        <BorderLayers />
        {/* The Native Land territories, always given to the map (empty
            until switched on and loaded), after the borders and before the
            reserves, so the reserves and the area's outline are drawn above
            them. */}
        <TerritoryLayers outlines={territoryShapes.outlines} labels={territoryShapes.labels}
          shown={territoriesShown && Boolean(territories)} />
        {/* The reserves, always given to the map (empty until they arrive)
            and before the area's outline, so it stays on top. */}
        <ReserveLayers outlines={reserveShapes.outlines} labels={reserveShapes.labels}
          shown={Boolean(reserves?.available) && reservesShown} />
        {/* Each of the area's shapes outlined (and the box being dragged),
            the area's only outline: added again (a new key) whenever the
            area changes, so it always sits above the hexagons, last. */}
        {(drag || selectedArea) && (
          <Source key={selectedArea ? `shapes-${areaId(selectedArea)}` : 'shapes'} id="area-box" type="geojson"
            data={shapesOutline(selectedArea?.shapes ?? [], drag ? boxFromCorners(drag.from, drag.to) : null)}>
            {/* A white edge under a dark solid line, so the shapes show on
                light and dark hexagons alike. */}
            <Layer id="area-box-edge" type="line"
              paint={{ 'line-color': SHAPE_OUTLINE.light, 'line-width': SHAPE_OUTLINE.lightWidth }} />
            <Layer id="area-box-line" type="line"
              paint={{ 'line-color': SHAPE_OUTLINE.dark, 'line-width': SHAPE_OUTLINE.darkWidth }} />
          </Source>
        )}
        {/* The polygon being drawn, last: its edges and the line to the
            mouse (dashed) on a white edge, and its points, the first larger,
            as clicking it closes the polygon. */}
        {polygon.active && (
          <Source id="area-polygon" type="geojson" data={drawingFeatures(polygon.points, polygon.mouse)}>
            <Layer id="area-polygon-edge" type="line" filter={['!=', ['get', 'kind'], 'point']}
              paint={{ 'line-color': SHAPE_OUTLINE.light, 'line-width': SHAPE_OUTLINE.lightWidth }} />
            <Layer id="area-polygon-line" type="line" filter={['==', ['get', 'kind'], 'edges']}
              paint={{ 'line-color': SHAPE_OUTLINE.dark, 'line-width': SHAPE_OUTLINE.darkWidth }} />
            <Layer id="area-polygon-next" type="line" filter={['==', ['get', 'kind'], 'next']}
              paint={{ 'line-color': SHAPE_OUTLINE.dark, 'line-width': 1.5, 'line-dasharray': [2, 2] }} />
            <Layer id="area-polygon-points" type="circle" filter={['==', ['get', 'kind'], 'point']}
              paint={{
                'circle-radius': ['case', ['get', 'first'], 6, 4], 'circle-color': SHAPE_OUTLINE.light,
                'circle-stroke-color': SHAPE_OUTLINE.dark, 'circle-stroke-width': 2,
              }} />
          </Source>
        )}
      </Map>
    </>
  )
}
