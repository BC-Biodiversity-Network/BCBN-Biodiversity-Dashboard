// What it does: BC's outline: which territories touch BC, the fade outside.
// Where you see it: Species map, while the Native Land layer is on.
// Used by: HexMap.jsx, TerritoryNote.jsx, nativeLand.js
// Details: see the comment just below.
//
// BC's outline on the species map, for the "Indigenous territories (Native
// Land)" layer: which territories touch BC (only those are drawn), and the
// white veil that fades the map outside BC while that layer is on.
//
// The outline is geo/bc_boundary_gbif.wkt, the polygon our GBIF download
// used (BC's boundary pushed out 2 km and simplified; one ring of 266
// points, counter-clockwise; see geo/README.md). Every record behind the
// hexagons was chosen with it, so it is the area the map's data covers.
//
// No geometry package is used: the API on the VM has none that can test
// polygons (no shapely, no DuckDB spatial), and the front end has none
// either, so the few tests needed are written out below in plain code.
// They only look at shapes; they never change one.

import BC_BOUNDARY_WKT from './geo/bc_boundary_gbif.wkt?raw'

// Reads the points of a one-ring WKT POLYGON as [lng, lat] pairs, in order
// (the last point repeats the first, as WKT writes it).
export function wktRing(wkt) {
  return [...wkt.matchAll(/(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)/g)].map((match) => [Number(match[1]), Number(match[2])])
}

// BC's outline as a closed ring of [lng, lat] points.
export const BC_RING = wktRing(BC_BOUNDARY_WKT)

// The box around a ring: [west, south, east, north].
export function ringBounds(ring) {
  let west = Infinity
  let south = Infinity
  let east = -Infinity
  let north = -Infinity
  for (const [lng, lat] of ring) {
    west = Math.min(west, lng)
    south = Math.min(south, lat)
    east = Math.max(east, lng)
    north = Math.max(north, lat)
  }
  return [west, south, east, north]
}

// The box around BC's outline.
export const BC_BOUNDS = ringBounds(BC_RING)

// Whether two boxes ([west, south, east, north]) overlap or touch.
function boxesMeet(a, b) {
  return a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3]
}

// Which side of the line from a to b the point c is on: positive for left,
// negative for right, 0 when the three are in a line.
function side(a, b, c) {
  return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
}

// Whether the point c, already known to be in line with a and b, lies on
// the segment between them.
function onSegment(a, b, c) {
  return Math.min(a[0], b[0]) <= c[0] && c[0] <= Math.max(a[0], b[0])
    && Math.min(a[1], b[1]) <= c[1] && c[1] <= Math.max(a[1], b[1])
}

// Whether the segment p1-p2 crosses or touches the segment p3-p4.
export function segmentsMeet(p1, p2, p3, p4) {
  const d1 = side(p3, p4, p1)
  const d2 = side(p3, p4, p2)
  const d3 = side(p1, p2, p3)
  const d4 = side(p1, p2, p4)
  if (((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) && ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))) {
    return true
  }
  return (d1 === 0 && onSegment(p3, p4, p1)) || (d2 === 0 && onSegment(p3, p4, p2))
    || (d3 === 0 && onSegment(p1, p2, p3)) || (d4 === 0 && onSegment(p1, p2, p4))
}

// Whether the point is inside the closed ring (ray casting: count how many
// of the ring's edges a line going east from the point crosses).
export function pointInRing(point, ring) {
  const [x, y] = point
  let inside = false
  for (let i = 0; i < ring.length - 1; i += 1) {
    const [x0, y0] = ring[i]
    const [x1, y1] = ring[i + 1]
    if ((y0 > y) !== (y1 > y) && x < x0 + ((y - y0) / (y1 - y0)) * (x1 - x0)) {
      inside = !inside
    }
  }
  return inside
}

// A ring closed: the first point repeated at the end if it is not already
// (area shapes are written open; BC's outline and h3's hexagons closed).
export function closedRing(ring) {
  const first = ring[0]
  const last = ring[ring.length - 1]
  return first && last && first[0] === last[0] && first[1] === last[1] ? ring : [...ring, first]
}

// An outline to test territories against (BC's, a hexagon's, or one of an
// area's shapes), from its ring of [lng, lat] points: the ring closed, its
// box, and each edge with its own box, worked out once, so an edge far from
// another can be passed over quickly.
export function outlineOf(ring) {
  const closed = closedRing(ring)
  const edges = closed.slice(0, -1).map((point, i) => {
    const next = closed[i + 1]
    return { from: point, to: next, box: ringBounds([point, next]) }
  })
  return { ring: closed, bounds: ringBounds(closed), edges }
}

// BC's outline, ready for the tests below.
const BC_OUTLINE = outlineOf(BC_RING)

// Whether any edge of the ring crosses or touches any edge of the outline.
function ringMeetsEdges(ring, outline) {
  for (let i = 0; i < ring.length - 1; i += 1) {
    const box = ringBounds([ring[i], ring[i + 1]])
    if (!boxesMeet(box, outline.bounds)) {
      continue
    }
    for (const edge of outline.edges) {
      if (boxesMeet(box, edge.box) && segmentsMeet(ring[i], ring[i + 1], edge.from, edge.to)) {
        return true
      }
    }
  }
  return false
}

// Whether a ring is a usable list of at least 4 [lng, lat] points.
function isRing(ring) {
  return Array.isArray(ring) && ring.length >= 4
    && ring.every((point) => Array.isArray(point) && Number.isFinite(point[0]) && Number.isFinite(point[1]))
}

// Whether one GeoJSON polygon (its rings: the outline, then any holes)
// overlaps or touches an outline (see outlineOf):
//   - any of its edges crosses or touches the outline's edge; else (no
//     edges meet, so each shape is wholly inside or wholly outside the
//     other)
//   - it lies inside the outline (its first point is inside); or
//   - the outline lies inside it, and not wholly inside one of its holes.
// Only looks at the shapes; never changes either.
export function polygonTouchesOutline(rings, outline) {
  if (!Array.isArray(rings) || !rings.every(isRing)) {
    return false
  }
  const [shape, ...holes] = rings
  if (!boxesMeet(ringBounds(shape), outline.bounds)) {
    return false
  }
  if (rings.some((ring) => ringMeetsEdges(ring, outline))) {
    return true
  }
  if (pointInRing(shape[0], outline.ring)) {
    return true
  }
  const outlinePoint = outline.ring[0]
  return pointInRing(outlinePoint, shape) && !holes.some((hole) => pointInRing(outlinePoint, hole))
}

// Whether a GeoJSON geometry (Polygon or MultiPolygon) overlaps or touches
// an outline (see outlineOf). Any other geometry, or none, does not.
export function geometryTouchesOutline(geometry, outline) {
  if (geometry?.type === 'Polygon') {
    return polygonTouchesOutline(geometry.coordinates, outline)
  }
  if (geometry?.type === 'MultiPolygon' && Array.isArray(geometry.coordinates)) {
    return geometry.coordinates.some((polygon) => polygonTouchesOutline(polygon, outline))
  }
  return false
}

// Whether one GeoJSON polygon overlaps or touches BC's outline.
export function polygonTouchesBc(rings) {
  return polygonTouchesOutline(rings, BC_OUTLINE)
}

// Whether a GeoJSON geometry (Polygon or MultiPolygon) overlaps or touches
// BC's outline. Any other geometry, or none, does not.
export function geometryTouchesBc(geometry) {
  return geometryTouchesOutline(geometry, BC_OUTLINE)
}

// How strongly the map outside BC is faded while the Native Land layer is
// on: the opacity of a white veil over it, 0 (no fade) to 1 (all white).
// 0.6 (Evan's decision, Dec 15, 2026, to fade outside BC; the value is a
// first try) leaves the territory lines, borders and place names outside BC
// visible but clearly in the background.
export const OUTSIDE_BC_FADE_OPACITY = 0.6

// The veil's colour.
export const OUTSIDE_BC_FADE_COLOUR = '#ffffff'

// The area to fade: a rectangle over the whole map (to latitude 85, as far
// as the map goes) with BC's outline cut out of it as a hole. The hole is
// written clockwise, the opposite way to the rectangle, which is how
// MapLibre tells a hole from a second shape.
export const OUTSIDE_BC = {
  type: 'Feature',
  properties: {},
  geometry: {
    type: 'Polygon',
    coordinates: [
      [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]],
      [...BC_RING].reverse(),
    ],
  },
}
