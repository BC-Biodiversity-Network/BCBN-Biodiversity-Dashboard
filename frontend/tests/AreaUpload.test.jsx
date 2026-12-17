// What it checks: The Upload tab reads a GeoJSON file into the area exactly as
//   a paste would, and refuses a wrong, too big or broken file with a clear
//   message.
// Tests: frontend/src/AreaOfInterest.jsx, frontend/src/areaUpload.js,
//   frontend/src/areaPaste.js
// Test data: small GeoJSON files made in this file.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/AreaUpload.test.jsx

import { useState } from 'react'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import AreaOfInterest from '../src/AreaOfInterest'
import { PASTE_MAX_CHARACTERS, addPastedShapes } from '../src/areaPaste'
import { areaText, boxShapeOf, readAreaText } from '../src/areaShapes'
import {
  UPLOAD_HELP, UPLOAD_MAX_BYTES, UPLOAD_NOT_JSON, UPLOAD_WRONG_TYPE, uploadCrsText, uploadTooLargeText,
} from '../src/areaUpload'

// The "Upload" tab of the area of interest panel: a GeoJSON file read in
// the browser and handed to the same function as a paste.

// The panel as the page uses it, with the paste's own checks: a file's
// text goes to onPaste, which, as App.jsx's pasteArea does, puts the
// pasted shapes in place of the area (all or nothing) or returns why not.
// pasted records every text onPaste was given.
function Page({ pasted }) {
  const [shapes, setShapes] = useState([])
  function onPaste(text) {
    pasted(text)
    const { shapes: next, problem } = addPastedShapes(text, [], null)
    if (problem) {
      return problem
    }
    setShapes(next)
    return null
  }
  return (
    <AreaOfInterest open shapes={shapes} drawing={false} message={null} onPaste={onPaste}
      onOpenChange={() => {}} onDrawBox={() => {}} onRemoveShape={() => {}} onBack={null} onClear={() => setShapes([])}
      onDismissMessage={() => {}} />
  )
}

// The panel with its Upload tab open. Returns the mock that records what
// was handed to onPaste.
function showUploadTab() {
  const pasted = vi.fn()
  render(<Page pasted={pasted} />)
  fireEvent.click(screen.getByRole('tab', { name: 'Upload' }))
  return pasted
}

// The Upload tab's hidden file input.
function fileInput() {
  return document.querySelector('#aoi-pane-upload input[type="file"]')
}

// Chooses a file in the picker: name and text (or a File given whole).
function choose(nameOrFile, text = '') {
  const file = nameOrFile instanceof File ? nameOrFile : new File([text], nameOrFile, { type: 'application/json' })
  fireEvent.change(fileInput(), { target: { files: [file] } })
  return file
}

// The panel's status line about the file, once the file has been read.
async function fileLine(start) {
  return waitFor(() => {
    const line = screen.getByRole('status')
    expect(line.textContent.startsWith(start)).toBe(true)
    return line.textContent
  })
}

// A polygon around Kamloops (the Paste tab's example), as GeoJSON.
const POLYGON = { type: 'Polygon', coordinates: [[[-121, 50], [-119.2, 50], [-119, 51], [-120.4, 51.2], [-121, 50]]] }

// Two features, each with a polygon in BC.
const COLLECTION = {
  type: 'FeatureCollection',
  features: [
    { type: 'Feature', properties: { name: 'A' }, geometry: POLYGON },
    {
      type: 'Feature', properties: { name: 'B' },
      geometry: { type: 'Polygon', coordinates: [[[-124, 53], [-123, 53], [-123, 54], [-124, 54], [-124, 53]]] },
    },
  ],
}

beforeEach(() => {
  // Nothing may leave the browser or be stored.
  vi.stubGlobal('fetch', vi.fn())
  vi.spyOn(Storage.prototype, 'setItem')
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the Upload tab', () => {
  it('comes third, after Draw and Paste, and works like them from the keyboard', () => {
    showUploadTab()
    const tabs = screen.getAllByRole('tab')
    expect(tabs.map((tab) => tab.textContent)).toEqual(['Draw', 'Paste', 'Upload'])
    // Tabs are buttons, as the other two are: Tab reaches them, Enter or
    // Space opens them.
    expect(tabs[2].tagName).toBe('BUTTON')
    expect(tabs[2].getAttribute('aria-selected')).toBe('true')
    expect(tabs[2].getAttribute('aria-controls')).toBe('aoi-pane-upload')
    expect(screen.getByRole('tabpanel').id).toBe('aoi-pane-upload')
    expect(screen.getByText(UPLOAD_HELP).textContent)
      .toBe('GeoJSON files only (.geojson or .json), with longitude and latitude coordinates.')
    // The browser's input is hidden and out of the Tab order; the button
    // opens it.
    const input = fileInput()
    expect(input.accept).toBe('.geojson,.json')
    expect(input.hidden).toBe(true)
    expect(input.tabIndex).toBe(-1)
    const click = vi.spyOn(input, 'click').mockImplementation(() => {})
    fireEvent.click(screen.getByRole('button', { name: 'Choose a file' }))
    expect(click).toHaveBeenCalledTimes(1)
  })

  it('shows the area of a good Polygon file at once, naming the file, through the paste', async () => {
    const pasted = showUploadTab()
    const text = JSON.stringify(POLYGON)
    choose('kamloops.geojson', text)
    expect(await fileLine('Loaded')).toBe('Loaded kamloops.geojson')
    // The file's own text, handed on as a paste.
    expect(pasted).toHaveBeenCalledWith(text)
    expect(screen.getByText('Your area')).toBeTruthy()
    expect(screen.getByRole('listitem').textContent).toBe('Polygon (4 points)')
    expect(screen.queryByRole('alert')).toBeNull()
    // Read in the browser only: nothing sent, nothing stored.
    expect(fetch).not.toHaveBeenCalled()
    expect(Storage.prototype.setItem).not.toHaveBeenCalled()
  })

  it('shows every polygon of a good FeatureCollection file, with a WGS 84 crs', async () => {
    const pasted = showUploadTab()
    const text = JSON.stringify({ ...COLLECTION, crs: { type: 'name', properties: { name: 'urn:ogc:def:crs:OGC:1.3:CRS84' } } })
    choose('two parks.JSON', text)
    expect(await fileLine('Loaded')).toBe('Loaded two parks.JSON')
    expect(pasted).toHaveBeenCalledTimes(1)
    expect(screen.getByText('Your area: 2 shapes')).toBeTruthy()
  })

  it('refuses a file that is not .geojson or .json, saying which types it takes', async () => {
    const pasted = showUploadTab()
    choose('area.kml', '<kml></kml>')
    await fileLine('Not used')
    expect(screen.getByRole('status').textContent).toBe('Not used: area.kml')
    expect(screen.getByRole('alert').textContent).toBe(UPLOAD_WRONG_TYPE)
    expect(UPLOAD_WRONG_TYPE).toContain('.geojson or .json')
    expect(pasted).not.toHaveBeenCalled()
    expect(screen.getByText('No area yet')).toBeTruthy()
  })

  it('refuses a file over the character limit, with the limit and what to do', async () => {
    const pasted = showUploadTab()
    // Read, then counted: 200,001 characters of property and more.
    const long = JSON.stringify({ type: 'Feature', properties: { note: 'a'.repeat(PASTE_MAX_CHARACTERS) }, geometry: POLYGON })
    choose('big.geojson', long)
    await fileLine('Not used')
    const message = screen.getByRole('alert').textContent
    expect(message).toBe(uploadTooLargeText(long.length))
    expect(message).toContain('too large')
    expect(message).toContain('200,000 characters')
    expect(message).toContain('Simplify the shape in a GIS program')
    expect(pasted).not.toHaveBeenCalled()
  })

  it('refuses a file too big to be worth reading, unread', async () => {
    const pasted = showUploadTab()
    choose('huge.geojson', ' '.repeat(UPLOAD_MAX_BYTES + 1))
    await fileLine('Not used')
    expect(screen.getByRole('alert').textContent).toBe(uploadTooLargeText())
    expect(pasted).not.toHaveBeenCalled()
  })

  it('says so when the file is not valid JSON', async () => {
    const pasted = showUploadTab()
    choose('broken.geojson', '{"type": "Polygon", "coordinates": [[[-121, 50]')
    await fileLine('Not used')
    expect(screen.getByRole('alert').textContent).toBe(UPLOAD_NOT_JSON)
    expect(pasted).not.toHaveBeenCalled()
  })

  it('refuses a crs that is not WGS 84, without converting anything', async () => {
    const pasted = showUploadTab()
    const albers = { type: 'name', properties: { name: 'urn:ogc:def:crs:EPSG::3005' } }
    choose('albers.geojson', JSON.stringify({ ...POLYGON, crs: albers }))
    await fileLine('Not used')
    const message = screen.getByRole('alert').textContent
    expect(message).toBe(uploadCrsText('urn:ogc:def:crs:EPSG::3005'))
    expect(message).toContain('must be longitude and latitude (WGS84)')
    expect(pasted).not.toHaveBeenCalled()
    // A crs on one feature of a collection is refused too.
    cleanup()
    showUploadTab()
    const features = [COLLECTION.features[0], { ...COLLECTION.features[1], crs: albers }]
    choose('mixed.geojson', JSON.stringify({ ...COLLECTION, features }))
    await fileLine('Not used')
    expect(screen.getByRole('alert').textContent).toBe(uploadCrsText('urn:ogc:def:crs:EPSG::3005'))
  })

  it("shows the paste's own message for anything the paste checks refuse", async () => {
    const pasted = showUploadTab()
    choose('road.geojson', JSON.stringify({ type: 'LineString', coordinates: [[-121, 50], [-120, 51]] }))
    await fileLine('Not used')
    expect(pasted).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('alert').textContent).toBe('Only polygons can be added; this is a LineString.')
    expect(screen.getByText('No area yet')).toBeTruthy()
  })

  it('takes the same file chosen twice in a row', async () => {
    const pasted = showUploadTab()
    const file = new File([JSON.stringify(POLYGON)], 'kamloops.geojson', { type: 'application/geo+json' })
    // The picker must be emptied after each file, so a browser reports the
    // same file again as a new choice. jsdom keeps a file input's value
    // empty whatever happens, so the emptying itself is watched.
    const emptied = vi.fn()
    Object.defineProperty(fileInput(), 'value', { configurable: true, get: () => '', set: emptied })
    choose(file)
    await fileLine('Loaded')
    expect(emptied).toHaveBeenLastCalledWith('')
    choose(file)
    await waitFor(() => expect(pasted).toHaveBeenCalledTimes(2))
    expect(await fileLine('Loaded')).toBe('Loaded kamloops.geojson')
    expect(emptied).toHaveBeenCalledTimes(2)
  })
})

// The panel with an area history, as the page keeps it: every area is an
// entry of area text (as in the address; '' for no area), and the shapes
// the panel gets are read from the current entry's text on every render
// (a new list each time, as the map's are). onPaste works as App.jsx's
// pasteArea (the same area again adds no entry), "Box" puts a box in place
// at once (as if one had been drawn), "Previous area" goes one entry back,
// "Clear area" and a shape's x add an entry, and "Open a link" (outside
// the panel) stands for the address changing on its own, as with the
// browser's back button or a link.
function HistoryPage() {
  const [entries, setEntries] = useState([''])
  const [place, setPlace] = useState(0)
  const current = entries[place]
  const shapes = current ? readAreaText(current) : []

  // Adds an entry for an area (shapes) after the current one, as a move to
  // a new address does; the same area again adds none.
  function moveTo(next) {
    const text = areaText(next)
    if (text === current) {
      return
    }
    setEntries([...entries.slice(0, place + 1), text])
    setPlace(place + 1)
  }

  // The paste's checks, then the shapes in place of the area.
  function onPaste(text) {
    const { shapes: next, problem } = addPastedShapes(text, [], null)
    if (problem) {
      return problem
    }
    moveTo(next)
    return null
  }

  return (
    <>
      <AreaOfInterest open shapes={shapes} drawing={false} message={null} onPaste={onPaste}
        onOpenChange={() => {}} onDrawBox={() => moveTo([boxShapeOf({ west: -125, south: 49, east: -124, north: 50 })])}
        onRemoveShape={(index) => moveTo(shapes.filter((_, at) => at !== index))}
        onBack={place > 0 ? () => setPlace(place - 1) : null} onClear={() => moveTo([])}
        onDismissMessage={() => {}} />
      <button type="button" onClick={() => moveTo([boxShapeOf({ west: -123, south: 50, east: -122, north: 51 })])}>
        Open a link
      </button>
    </>
  )
}

// The second polygon of COLLECTION on its own, as a file of its own.
const OTHER_POLYGON = COLLECTION.features[1].geometry

// Opens the history page on its Upload tab.
function showHistoryPage() {
  render(<HistoryPage />)
  fireEvent.click(screen.getByRole('tab', { name: 'Upload' }))
}

// Uploads a file (name, GeoJSON object) and waits for its line.
async function upload(name, geojson, start = 'Loaded') {
  choose(name, JSON.stringify(geojson))
  return fileLine(start)
}

// Whether the Upload tab shows a line about a file (or its red message).
function uploadLineShown() {
  return screen.queryByRole('status') !== null || screen.queryByRole('alert') !== null
}

describe("the Upload tab's line follows the area", () => {
  it('shows "Loaded ..." right after a good upload, and keeps it while the area stays', async () => {
    showHistoryPage()
    expect(await upload('kamloops.geojson', POLYGON)).toBe('Loaded kamloops.geojson')
    expect(screen.getByText('Your area')).toBeTruthy()
    // Another tab and back: the area has not changed, so the line stays.
    fireEvent.click(screen.getByRole('tab', { name: 'Draw' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Upload' }))
    expect(screen.getByRole('status').textContent).toBe('Loaded kamloops.geojson')
    // The same file again leaves the area as it is: still its line.
    expect(await upload('kamloops.geojson', POLYGON)).toBe('Loaded kamloops.geojson')
  })

  it('clears "Loaded B" when "Previous area" brings back the area of file A', async () => {
    showHistoryPage()
    await upload('a.geojson', POLYGON)
    expect(await upload('b.geojson', OTHER_POLYGON)).toBe('Loaded b.geojson')
    fireEvent.click(screen.getByRole('button', { name: 'Previous area' }))
    expect(screen.getByRole('listitem').textContent).toBe('Polygon (4 points)')
    expect(screen.queryByText(/Loaded/)).toBeNull()
    expect(uploadLineShown()).toBe(false)
  })

  it('clears the line when a box is drawn after an upload', async () => {
    showHistoryPage()
    await upload('kamloops.geojson', POLYGON)
    fireEvent.click(screen.getByRole('tab', { name: 'Draw' }))
    fireEvent.click(screen.getByRole('button', { name: 'Box' }))
    expect(screen.getByRole('listitem').textContent).toBe('Box')
    fireEvent.click(screen.getByRole('tab', { name: 'Upload' }))
    expect(uploadLineShown()).toBe(false)
  })

  it('clears the line when a shape is pasted after an upload', async () => {
    showHistoryPage()
    await upload('kamloops.geojson', POLYGON)
    fireEvent.click(screen.getByRole('tab', { name: 'Paste' }))
    fireEvent.change(screen.getByRole('textbox'), { target: { value: JSON.stringify(OTHER_POLYGON) } })
    fireEvent.click(screen.getByRole('button', { name: 'Use this shape' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Upload' }))
    expect(uploadLineShown()).toBe(false)
  })

  it('clears the line with "Clear area"', async () => {
    showHistoryPage()
    await upload('kamloops.geojson', POLYGON)
    fireEvent.click(screen.getByRole('button', { name: 'Clear area' }))
    expect(screen.getByText('No area yet')).toBeTruthy()
    expect(uploadLineShown()).toBe(false)
  })

  it("clears the line when a shape's x removes it, or the address changes", async () => {
    showHistoryPage()
    expect(await upload('two.geojson', COLLECTION)).toBe('Loaded two.geojson')
    fireEvent.click(screen.getByRole('button', { name: 'Remove shape 1' }))
    expect(screen.getByText('Your area')).toBeTruthy()
    expect(uploadLineShown()).toBe(false)
    // Again, then the address changes on its own (a link, the back button).
    await upload('two.geojson', COLLECTION)
    fireEvent.click(screen.getByRole('button', { name: 'Open a link' }))
    expect(uploadLineShown()).toBe(false)
  })

  it('does not bring the line back when the area of the file comes back later', async () => {
    showHistoryPage()
    await upload('kamloops.geojson', POLYGON)
    fireEvent.click(screen.getByRole('tab', { name: 'Draw' }))
    fireEvent.click(screen.getByRole('button', { name: 'Box' }))
    fireEvent.click(screen.getByRole('tab', { name: 'Upload' }))
    fireEvent.click(screen.getByRole('button', { name: 'Previous area' }))
    expect(screen.getByRole('listitem').textContent).toBe('Polygon (4 points)')
    expect(uploadLineShown()).toBe(false)
  })

  it('clears "Not used ..." and its message when "Previous area" changes the area', async () => {
    showHistoryPage()
    await upload('a.geojson', POLYGON)
    await upload('b.geojson', OTHER_POLYGON)
    // A file refused leaves the area as it was, and says so.
    choose('broken.geojson', '{"type": "Polygon"')
    expect(await fileLine('Not used')).toBe('Not used: broken.geojson')
    expect(screen.getByRole('alert').textContent).toBe(UPLOAD_NOT_JSON)
    fireEvent.click(screen.getByRole('button', { name: 'Previous area' }))
    expect(uploadLineShown()).toBe(false)
  })
})
