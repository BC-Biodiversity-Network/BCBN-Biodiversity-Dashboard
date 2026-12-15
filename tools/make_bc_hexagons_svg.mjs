/**
 * Makes the picture at the top of the home page (HomePage.jsx): British
 * Columbia drawn as hexagons, from the overview counts already in the repo.
 * (It was made for the splash screen, which the home page replaced on
 * Dec 15, 2026; this file was make_splash_svg.mjs then.)
 *
 * Reads  frontend/public/data/bc_hex_r4.csv.gz  (one row per resolution-4
 * hexagon: h3_cell, occurrences, distinct_species)
 * Writes frontend/src/bc-hexagons.svg   (a static SVG, no data loaded at
 * run time, so the picture shows at once)
 *
 * To make it again (for example after the overview files are rebuilt), from
 * the repository's top folder:
 *
 *     node tools/make_bc_hexagons_svg.mjs
 *
 * It uses h3-js from frontend/node_modules (run `npm install` in frontend/
 * first if that folder is missing). Nothing is downloaded.
 *
 * How it is drawn:
 * - Each hexagon's corners come from h3-js and are projected with BC Albers
 *   (the province's usual map projection, EPSG:3005), so BC has its familiar
 *   shape rather than the stretched look of a web map.
 * - Hexagons are shaded by how many records they hold, in five groups with
 *   about the same number of hexagons each: the more records, the lighter,
 *   from a mid blue to white. The blues are the overview legend's own
 *   (frontend/src/colours.js), so the picture reads on the home page's dark
 *   blue background (the legend's darkest blue, #0d366b).
 * - A thin line in the background colour around every hexagon shows the
 *   hexagon grid.
 * - Coordinates are rounded to one decimal and each shade is one <path>, to
 *   keep the file small.
 */
import { readFileSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const INPUT = join(ROOT, 'frontend/public/data/bc_hex_r4.csv.gz')
const OUTPUT = join(ROOT, 'frontend/src/bc-hexagons.svg')

// h3-js is installed for the front end, so it is loaded from there.
const require = createRequire(join(ROOT, 'frontend/package.json'))
const { cellToBoundary } = require('h3-js')

// The width of the picture in SVG units; the height follows from BC's shape.
const WIDTH = 600
// Space left around the hexagons, in SVG units.
const MARGIN = 4
// The home page's top background (the legend's darkest blue), used for the
// grid lines.
const BACKGROUND = '#0d366b'
// The five shades, fewest records first: legend blues, then white.
const SHADES = ['#4e91e7', '#77adee', '#a4c8f5', '#cde2fb', '#ffffff']

/**
 * Reads the overview file and returns its rows as [{ cell, occurrences }].
 */
function readRows(path) {
  const lines = gunzipSync(readFileSync(path)).toString('utf8').trim().split('\n')
  const header = lines[0].split(',')
  const cellAt = header.indexOf('h3_cell')
  const countAt = header.indexOf('occurrences')
  return lines.slice(1).map((line) => {
    const fields = line.split(',')
    return { cell: fields[cellAt], occurrences: Number(fields[countAt]) }
  })
}

/**
 * Projects a [lat, lng] point in degrees with BC Albers (equal-area conic,
 * standard parallels 50° and 58.5° N, centred on 126° W, origin 45° N), on a
 * sphere, which is close enough for a picture. Returns [x, y] with y up.
 */
function bcAlbers([lat, lng]) {
  const rad = Math.PI / 180
  const [lat1, lat2, lat0, lng0] = [50 * rad, 58.5 * rad, 45 * rad, -126 * rad]
  const n = (Math.sin(lat1) + Math.sin(lat2)) / 2
  const c = Math.cos(lat1) ** 2 + 2 * n * Math.sin(lat1)
  const rho0 = Math.sqrt(c - 2 * n * Math.sin(lat0)) / n
  const rho = Math.sqrt(c - 2 * n * Math.sin(lat * rad)) / n
  const theta = n * (lng * rad - lng0)
  return [rho * Math.sin(theta), rho0 - rho * Math.cos(theta)]
}

/**
 * The shade group (0 to SHADES.length - 1) of each count: the counts sorted
 * and cut into groups with about the same number of hexagons each. Returns a
 * function from a count to its group.
 */
function shadeGroups(counts) {
  const sorted = [...counts].sort((a, b) => a - b)
  const cuts = SHADES.slice(1).map((_, i) => sorted[Math.floor(((i + 1) * sorted.length) / SHADES.length)])
  return (count) => cuts.filter((cut) => count >= cut).length
}

/** Rounds to one decimal and drops a trailing ".0", to keep the file small. */
function short(value) {
  return String(Math.round(value * 10) / 10)
}

/**
 * Builds the SVG text: one path per shade, each hexagon a closed outline.
 */
function buildSvg(rows) {
  const shapes = rows.map((row) => ({ ...row, corners: cellToBoundary(row.cell).map(bcAlbers) }))
  const xs = shapes.flatMap((shape) => shape.corners.map(([x]) => x))
  const ys = shapes.flatMap((shape) => shape.corners.map(([, y]) => y))
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const scale = (WIDTH - 2 * MARGIN) / (maxX - minX)
  const height = Math.ceil((maxY - minY) * scale + 2 * MARGIN)

  const groupOf = shadeGroups(rows.map((row) => row.occurrences))
  const paths = SHADES.map(() => [])
  for (const shape of shapes) {
    const points = shape.corners.map(([x, y]) => `${short((x - minX) * scale + MARGIN)} ${short((maxY - y) * scale + MARGIN)}`)
    paths[groupOf(shape.occurrences)].push(`M${points.join('L')}Z`)
  }

  const body = SHADES.map((shade, i) => `<path fill="${shade}" d="${paths[i].join('')}"/>`).join('\n')
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${WIDTH} ${height}" `
    + `stroke="${BACKGROUND}" stroke-width="1" stroke-linejoin="round">\n${body}\n</svg>\n`
}

const rows = readRows(INPUT)
const svg = buildSvg(rows)
writeFileSync(OUTPUT, svg)
console.log(`${rows.length} hexagons, ${Buffer.byteLength(svg)} bytes -> ${OUTPUT}`)
