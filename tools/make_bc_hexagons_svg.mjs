/**
 * Makes the picture at the top of the home page (HomePage.jsx): British
 * Columbia drawn as hexagons, as a logo. (It was made for the splash screen,
 * which the home page replaced on Dec 15, 2026; this file was
 * make_splash_svg.mjs then.)
 *
 * The picture is a logo, not data (Lucia, Dec 15, 2026): every hexagon has
 * the same colour. It used to shade hexagons by record counts, which looked
 * like real data but did not match the map's colours.
 *
 * Reads  frontend/public/data/bc_hex_r4.csv.gz, only its h3_cell column, as
 *        the list of resolution-4 hexagons that make up BC's shape (record
 *        and species counts are not read)
 * Writes frontend/src/bc-hexagons.svg   (a static SVG, no data loaded at
 *        run time, so the picture shows at once)
 *
 * To make it again, from the repository's top folder:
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
 * - Every hexagon has the same fill (FILL) and a thin outline in a slightly
 *   darker blue (OUTLINE), so the hexagon grid still shows. Both are chosen
 *   to read on the home page's dark blue band (#0d366b).
 * - Coordinates are rounded to one decimal and all hexagons are one <path>,
 *   to keep the file small.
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
// The colours. The picture is a logo, not data (Lucia, Dec 15, 2026), so
// every hexagon is the same: a light blue fill that stands out on the home
// page's dark blue band (#0d366b, set in index.css), with an outline one step
// darker so the hexagons stay visible without looking like shades of a
// legend. Both blues are from the overview legend (frontend/src/colours.js),
// so they belong with the rest of the site.
// The fill of every hexagon.
const FILL = '#a4c8f5'
// The thin line around every hexagon.
const OUTLINE = '#77adee'

/**
 * Reads the overview file and returns its hexagon ids (the h3_cell column),
 * the cells that make up BC's shape. No counts are read.
 */
function readCells(path) {
  const lines = gunzipSync(readFileSync(path)).toString('utf8').trim().split('\n')
  const cellAt = lines[0].split(',').indexOf('h3_cell')
  return lines.slice(1).map((line) => line.split(',')[cellAt])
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

/** Rounds to one decimal and drops a trailing ".0", to keep the file small. */
function short(value) {
  return String(Math.round(value * 10) / 10)
}

/**
 * Builds the SVG text: one path holding every hexagon, each a closed outline.
 */
function buildSvg(cells) {
  const shapes = cells.map((cell) => cellToBoundary(cell).map(bcAlbers))
  const xs = shapes.flatMap((corners) => corners.map(([x]) => x))
  const ys = shapes.flatMap((corners) => corners.map(([, y]) => y))
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const scale = (WIDTH - 2 * MARGIN) / (maxX - minX)
  const height = Math.ceil((maxY - minY) * scale + 2 * MARGIN)

  const d = shapes.map((corners) => {
    const points = corners.map(([x, y]) => `${short((x - minX) * scale + MARGIN)} ${short((maxY - y) * scale + MARGIN)}`)
    return `M${points.join('L')}Z`
  }).join('')

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${WIDTH} ${height}" `
    + `fill="${FILL}" stroke="${OUTLINE}" stroke-width="1" stroke-linejoin="round">\n<path d="${d}"/>\n</svg>\n`
}

const cells = readCells(INPUT)
const svg = buildSvg(cells)
writeFileSync(OUTPUT, svg)
console.log(`${cells.length} hexagons, ${Buffer.byteLength(svg)} bytes -> ${OUTPUT}`)
