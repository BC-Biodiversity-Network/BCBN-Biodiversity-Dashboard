// What it does: Reads a GeoJSON file chosen in the Upload tab, and checks it.
// Where you see it: The Upload tab of the "Create an area of interest" panel.
// Used by: AreaOfInterest.jsx
// Details: see the comment just below.
//
// A GeoJSON file loaded in the "Create an area of interest" panel's Upload
// tab (Evan asked for file upload on 2026-11-10; GeoJSON only for now).
//
// The file is read in the browser only: it is never sent to the API and
// never stored (nothing in localStorage, nothing in the address but the
// area text a paste puts there). This file checks what is only about a
// file (its type, its size, that it reads as text and as JSON, and its
// "crs"), then the panel hands the file's text to the same function as a
// paste (onPaste, App.jsx's pasteArea, see areaPaste.js), so the shapes go
// through exactly the paste's checks, all or nothing, with the same
// 200,000-character limit and the same history step.

import { PASTE_MAX_CHARACTERS, addPastedShapes, otherCrs } from './areaPaste.js'
import { areaText } from './areaShapes.js'

// The file types the picker offers and the tab accepts.
export const UPLOAD_ACCEPT = '.geojson,.json'

// The endings of the file names the tab accepts (lower case).
const UPLOAD_ENDINGS = ['.geojson', '.json']

// The line under "Choose a file".
export const UPLOAD_HELP = 'GeoJSON files only (.geojson or .json), with longitude and latitude coordinates.'

// A file bigger than this many bytes is refused without being read. In
// UTF-8 one character of a JavaScript string (one UTF-16 unit) takes at
// most 3 bytes, so a file this big always has more than
// PASTE_MAX_CHARACTERS characters (unless almost all of it is spaces at
// its start or end, which no real GeoJSON file is).
export const UPLOAD_MAX_BYTES = 3 * PASTE_MAX_CHARACTERS

// The messages the Upload tab shows (the paste's own messages are shown as
// they are for anything the paste checks refuse).
export const UPLOAD_WRONG_TYPE = 'Only GeoJSON files can be uploaded: choose a .geojson or .json file.'
export const UPLOAD_UNREADABLE = 'This file could not be read as text.'
export const UPLOAD_EMPTY = 'This file is empty.'
export const UPLOAD_NOT_JSON = 'This file could not be read as JSON (look for a missing bracket, comma or quote).'
export const UPLOAD_NOT_GEOJSON = 'This file is JSON but not GeoJSON: it should hold a Polygon, MultiPolygon, '
  + 'Feature or FeatureCollection.'

/**
 * The message for a file that is too large: the limit, how many characters
 * the file has when it was read (characters, or null when it was refused
 * unread for its size), and what to do about it.
 */
export function uploadTooLargeText(characters = null) {
  const limit = PASTE_MAX_CHARACTERS.toLocaleString('en-US')
  const has = characters === null ? '' : ` This one has ${characters.toLocaleString('en-US')}.`
  return `This file is too large: at most ${limit} characters can be read.${has} Simplify the shape in a GIS `
    + 'program (such as QGIS) first, then upload it again.'
}

/**
 * The message for a GeoJSON whose "crs" names a coordinate system other
 * than longitude and latitude on WGS 84 (name, or null when it names none
 * that can be read). The coordinates are never converted.
 */
export function uploadCrsText(name) {
  const system = name ? `"${name}"` : 'another coordinate system'
  return `This file's coordinates are in ${system}. Coordinates must be longitude and latitude (WGS84); `
    + 'files in other systems are not converted.'
}

/**
 * Whether a file's name ends in one of the accepted endings (.geojson or
 * .json, in any case). The picker only offers these, but a visitor can
 * still pick another file (with "All files" in the picker).
 */
export function hasUploadEnding(name) {
  const lower = (name ?? '').toLowerCase()
  return UPLOAD_ENDINGS.some((ending) => lower.endsWith(ending))
}

/**
 * Reads a file (a File from the picker) as UTF-8 text in the browser.
 * Resolves with its text, without a byte order mark at the start; rejects
 * when the browser cannot read it.
 */
export function readFileText(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    // \ufeff is the byte order mark some programs put at the start of a file.
    reader.onload = () => resolve(String(reader.result ?? '').replace(/^\ufeff/, ''))
    reader.onerror = () => reject(reader.error ?? new Error('The file could not be read.'))
    reader.readAsText(file, 'utf-8')
  })
}

/**
 * What is wrong with an uploaded file's text before the paste's checks:
 * empty, too long, not JSON, JSON that is not an object, or a "crs" (on the
 * whole file or on any of a FeatureCollection's features) other than
 * WGS 84. Returns the message, or null when the text can go on to the
 * paste's checks.
 */
export function uploadTextProblem(text) {
  const trimmed = text.trim()
  if (!trimmed) {
    return UPLOAD_EMPTY
  }
  // The same count the paste's limit uses: the text without spaces at its
  // start and end.
  if (trimmed.length > PASTE_MAX_CHARACTERS) {
    return uploadTooLargeText(trimmed.length)
  }
  let value
  try {
    value = JSON.parse(trimmed)
  } catch {
    return UPLOAD_NOT_JSON
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return UPLOAD_NOT_GEOJSON
  }
  const features = value.type === 'FeatureCollection' && Array.isArray(value.features) ? value.features : []
  for (const crs of [value.crs, ...features.map((feature) => feature?.crs)]) {
    const other = otherCrs(crs)
    if (other) {
      return uploadCrsText(other.name)
    }
  }
  return null
}

/**
 * Reads and checks a file chosen in the Upload tab: its name's ending, its
 * size, that it reads as text, then uploadTextProblem. Resolves with
 * { text } (the file's text, for the paste's checks) or { problem } (the
 * message for the visitor). Never sends the file anywhere.
 */
export async function readUploadedFile(file) {
  if (!hasUploadEnding(file.name)) {
    return { problem: UPLOAD_WRONG_TYPE }
  }
  if (file.size > UPLOAD_MAX_BYTES) {
    return { problem: uploadTooLargeText() }
  }
  let text
  try {
    text = await readFileText(file)
  } catch {
    return { problem: UPLOAD_UNREADABLE }
  }
  const problem = uploadTextProblem(text)
  return problem ? { problem } : { text }
}

/**
 * The area text (areaText in areaShapes.js, as the address writes it) of
 * the area a file's text becomes once the paste has taken it, or null when
 * the paste's own checks refuse it. The panel uses it to know which area
 * its "Loaded ..." line is about: App.jsx's pasteArea makes the area from
 * the same addPastedShapes, so the area shown afterwards has this text.
 */
export function uploadedAreaText(text) {
  const { shapes } = addPastedShapes(text, [], null)
  return shapes ? areaText(shapes) : null
}
