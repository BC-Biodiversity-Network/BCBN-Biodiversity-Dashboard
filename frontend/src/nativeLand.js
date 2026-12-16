// What it does: The Native Land territories layer: loading, look, labels.
// Where you see it: Species map: the "Indigenous territories" switch and layer.
// Used by: App.jsx, HexMap.jsx, TerritoryNote.jsx, route.js
// Details: see the rules just below.
//
// The "Indigenous territories (Native Land)" layer on the species map: the
// territories Native Land Digital (native-land.ca) maps in and around BC,
// drawn as outlines with their names.
//
// The rules (Evan agreed, Dec 15, 2026; Native Land's terms, read the same
// day):
//   - The data comes from our own API (/api/native-land/territories), which
//     asks Native Land with the server's key, so the key is never in the
//     website (see backend/api/native_land.py).
//   - Native Land's terms forbid storing their data and altering the
//     boundaries. The page asks for it once per page load, when the switch
//     is first turned on or a panel's territory note first needs it (see
//     loadTerritories), and keeps it in memory only (never in the browser's
//     storage); the outlines and names are drawn exactly as sent.
//   - The layer can be seen but not clicked: like the reserves, it is drawn
//     with MapLibre's own layers, which deck.gl never picks and the map
//     gives no click or hover handlers, so a click reaches the hexagon under
//     it.
//   - Native Land Digital is credited with a link in the map's corner while
//     the layer is on (the source's attribution, which MapLibre shows only
//     while a layer using it is visible) and in the footer, with the note
//     that the map is not official or legal boundaries and that Indigenous
//     communities are the rightful stewards of their data.
//   - It is in no CSV, not in the reserve reminder and not on the Datasets
//     page.
//   - Only the territories that touch BC are drawn, each whole, and the map
//     outside BC is faded while the layer is on (Evan's decision, Dec 15,
//     2026; see territoriesTouchingBc and bcOutline.js). No territory is cut
//     or changed: Native Land's Data Sovereignty Treaty says not to "Modify
//     or alter Indigenous land boundaries".

import { fetchNativeLandTerritories } from './api'
import { geometryTouchesBc } from './bcOutline'
import { labelPointOfRing } from './reserves'
import { NATIVE_LAND_DIGITAL_URL } from './sources'

// Whether the layer is shown when the address does not say: off. The
// address only records a choice that differs from it (territories=on; see
// readTerritoriesShown in route.js).
export const TERRITORIES_SHOWN_BY_DEFAULT = false

// The switch's words.
export const TERRITORIES_SWITCH_LABEL = 'Indigenous territories (Native Land)'

// The note next to the switch (Lucia's wording, Dec 15, 2026, from Native
// Land's terms).
export const NATIVE_LAND_NOTE = 'Territories from Native Land Digital (native-land.ca). This map does not represent '
  + 'or intend to represent official or legal boundaries of any Indigenous nations. Indigenous communities are '
  + 'the rightful stewards of their data.'

// Shown under the switch while the territories load, and when they could
// not be loaded (the switch is then turned off).
export const TERRITORIES_LOADING_MESSAGE = 'Loading the Native Land layer…'
export const TERRITORIES_FAILED_MESSAGE = 'The Native Land layer could not be loaded.'

// The credit in the map's corner while the layer is on (MapLibre writes it
// as HTML).
export const NATIVE_LAND_ATTRIBUTION =
  `<a href="${NATIVE_LAND_DIGITAL_URL}" target="_blank" rel="noreferrer">Native Land Digital</a>`

// How the territories look: a thin dashed dark green line, no fill, so the
// hexagons, the reserves and the other territories show through. One colour
// for all, rather than the colour Native Land gives each territory, as
// theirs would clash with the hexagon ramps. The green was checked against
// every step of the three ramps (colours.js) by CIEDE2000: its closest step
// is the darkest blue, 46.3 apart; it is 24.4 from the reserves' brown line
// (which is itself 20.6 from its closest ramp step), 35.7 from the borders'
// grey and 35.8 from the area outline. The dashes also tell it apart from
// the reserves' solid line.
export const TERRITORY_STYLE = {
  line: '#1b7837',
  lineWidth: 1.2,
  lineDash: [3, 2],
  // The names: darker green on a white halo, in the basemap's own font, as
  // the reserve names are.
  text: '#0f4d22',
  textHalo: '#ffffff',
  textSize: 11,
  font: ['Noto Sans Regular'],
}

// The zoom from which the names show. Territories are large (tens to
// hundreds of kilometres) and overlap, so below this their names would
// cover the map. Names that would overlap each other or the basemap's
// labels are left out by the map itself.
export const TERRITORY_LABEL_MIN_ZOOM = 6

// The layer's data when there is nothing to draw (switched off, loading, or
// failed). The map always has the source, so the layer keeps its place
// under the reserves.
export const NO_TERRITORIES = { type: 'FeatureCollection', features: [] }

// The territories as a GeoJSON FeatureCollection for the map, from our
// API's answer, which is Native Land's own: a list of features (wrapped,
// not changed) or a FeatureCollection (used as it is). Anything else gives
// null.
export function territoryCollection(answer) {
  if (Array.isArray(answer)) {
    return { type: 'FeatureCollection', features: answer }
  }
  if (answer?.type === 'FeatureCollection' && Array.isArray(answer.features)) {
    return answer
  }
  return null
}

// A territory's name exactly as Native Land writes it (their features call
// it Name; name is read too, in case that ever changes), or '' for none.
export function territoryName(feature) {
  const properties = feature?.properties ?? {}
  return properties.Name ?? properties.name ?? ''
}

// The area of a ring of [lng, lat] points, by the shoelace formula, in
// plain degrees: only used to find a territory's largest part.
function ringArea(ring) {
  let twiceArea = 0
  for (let i = 0; i < ring.length - 1; i += 1) {
    twiceArea += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
  }
  return Math.abs(twiceArea / 2)
}

// One label point per named territory, for the names: the map would
// otherwise put a name on every map tile a large territory crosses. The
// point is inside the territory's largest part (labelPointOfRing in
// reserves.js) and carries only the name. Only these points are made; the
// outlines themselves are drawn as Native Land sent them.
export function territoryLabelPoints(collection) {
  const features = []
  for (const feature of collection.features) {
    const name = territoryName(feature)
    const { type, coordinates } = feature?.geometry ?? {}
    const polygons = type === 'Polygon' ? [coordinates] : type === 'MultiPolygon' ? coordinates : []
    const rings = polygons.map((polygon) => polygon?.[0]).filter((ring) => Array.isArray(ring) && ring.length >= 4)
    if (!name || rings.length === 0) {
      continue
    }
    const largest = rings.reduce((best, ring) => (ringArea(ring) > ringArea(best) ? ring : best))
    features.push({
      type: 'Feature',
      properties: { name },
      geometry: { type: 'Point', coordinates: labelPointOfRing(largest) },
    })
  }
  return { type: 'FeatureCollection', features }
}

// The territories to draw: only those whose shape overlaps or touches BC's
// outline (bcOutline.js), each kept exactly as Native Land sent it (the
// same feature object: same coordinates, same properties). Evan's decision
// (Slack, Dec 15, 2026): drop the territories that do not touch BC at all,
// as their lines ran far into Alberta, Saskatchewan, Alaska and the US and
// made the map busy. A territory is kept or dropped whole, never cut to
// BC's edge: Native Land's Data Sovereignty Treaty says not to "Modify or
// alter Indigenous land boundaries". A feature with no polygon is dropped,
// as there is nothing of it to draw. Done here, in the browser, because
// the outline is already in the front end (the fade needs it too), the API
// has no geometry package, and the API then keeps passing Native Land's
// answer on byte for byte.
export function territoriesTouchingBc(collection) {
  return { ...collection, features: collection.features.filter((feature) => geometryTouchesBc(feature?.geometry)) }
}

// The territories once asked for: a promise of their FeatureCollection, kept
// in memory for the rest of the page load and shared by the map layer and
// the panels' territory note, so turning the switch off and on again,
// moving between maps or opening panels asks only once. After a failure it
// is forgotten, so the next switch-on tries again; the failure itself is
// kept (failedRequest), so the panels, which never retry, do not ask again
// each time one opens (for example when the server has no key).
let territoriesRequest = null
let failedRequest = null

// Gets the territories from our API, once per page load (see
// territoriesRequest), and resolves to the FeatureCollection of those that
// touch BC (territoriesTouchingBc). Rejects when the API fails or the
// answer is not map data. retryAfterFailure false (the panels) gives the
// last failure again instead of asking once more; true (the map switch)
// asks again. fetcher is only replaced by the tests.
export function loadTerritories(fetcher = fetchNativeLandTerritories, { retryAfterFailure = true } = {}) {
  if (!territoriesRequest && failedRequest && !retryAfterFailure) {
    return failedRequest
  }
  if (!territoriesRequest) {
    const request = fetcher().then((answer) => {
      const collection = territoryCollection(answer)
      if (!collection) {
        throw new Error('The Native Land answer was not map data.')
      }
      return territoriesTouchingBc(collection)
    })
    territoriesRequest = request
    request.then(() => {
      failedRequest = null
    }, () => {
      if (territoriesRequest === request) {
        territoriesRequest = null
      }
      failedRequest = request
    })
  }
  return territoriesRequest
}

// Forgets the territories, as a new page load would: only for the tests.
export function forgetTerritories() {
  territoriesRequest = null
  failedRequest = null
}
