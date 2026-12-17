// What it checks: The note naming the Indigenous territories a hexagon or area
//   overlaps is right, and territory names never go into CSVs or web
//   addresses.
// Tests: frontend/src/TerritoryNote.jsx, frontend/src/territoryNoteText.js,
//   AreaPanel.jsx, HexagonPanel.jsx, nativeLand.js
// Test data: made-up territories in this file; it also reads the code of
//   backend/api/export.py, CsvDownload.jsx, route.js and api.js as text.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/TerritoryNote.test.jsx

import { readFileSync } from 'node:fs'

import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { cellToLatLng } from 'h3-js'
import { afterEach, describe, expect, it, vi } from 'vitest'

import AreaPanel, { AreaSpeciesPanel } from '../src/AreaPanel'
import { boxShapeOf } from '../src/areaShapes'
import HexagonPanel from '../src/HexagonPanel'
import { forgetTerritories, loadTerritories } from '../src/nativeLand'
import { NO_LIST } from '../src/route'
import { overlappingTerritoryNames, territoryNamesText } from '../src/TerritoryNote'
import { TERRITORY_NOTE_MAX_NAMES } from '../src/territoryNoteText'

// The "Indigenous territories" note in the hexagon and area panels
// (TerritoryNote.jsx; Evan's decision, Dec 15, 2026). Every territory here
// is made up.

// A hexagon at Kamloops (res 7) and an area (a box) around it.
const CELL = '8712d0326ffffff'
const [CELL_LAT, CELL_LNG] = cellToLatLng(CELL)
const KAMLOOPS = { west: -120.6, south: 50.55, east: -120.1, north: 50.8 }
const AREA = { shapes: [boxShapeOf(KAMLOOPS)], res: 6 }

// A made-up territory: a box from (west, south) to (east, north), with
// Native Land's properties.
function territory(name, west, south, east, north) {
  return {
    type: 'Feature',
    properties: { Name: name, ID: 1, Slug: 'x', description: 'https://native-land.ca/x', color: '#ABCDEF' },
    geometry: { type: 'Polygon', coordinates: [[[west, south], [east, south], [east, north], [west, north], [west, south]]] },
  }
}

// Territories around the hexagon (and in the area), one that only touches
// the area's box on its east edge, and one far away (in BC, near Prince
// George), so not in either.
const AROUND = territory('Secwépemćulecw', CELL_LNG - 1, CELL_LAT - 1, CELL_LNG + 1, CELL_LAT + 1)
const ALSO_AROUND = territory('ʔamaʔ Test', CELL_LNG - 0.5, CELL_LAT - 0.5, CELL_LNG + 0.5, CELL_LAT + 0.5)
const EDGE_OF_AREA = territory('Edge Nation', -120.1, 50.6, -119.9, 50.7)
const FAR = territory('Far Away Nation', -123, 53.8, -122.6, 54)

// The words of the note around the names.
const BEFORE = 'This area overlaps the traditional territories of '
const AFTER = ', as mapped by Native Land Digital. These are not official or legal boundaries. If you use these '
  + 'data for research, we recommend reaching out to these Nations.'

// A pretend /api/hexes/{cell} answer (all species), with reserve_names.
function cellAnswer(names = [], fields = {}) {
  return {
    cell: CELL, res: 7, year_from: null, year_to: null, years_counted: null, records: 6, species: 1,
    records_no_year_left_out: 0, records_outside_years: 0, q: null, matching: 1, offset: 0, limit: 50,
    english_name_source: 'BC Species and Ecosystems Explorer (BCSEE)',
    results: [{ specieskey: '59PMB', col_name: 'Turdus migratorius', name_source: 'Catalogue of Life, via GBIF',
      english_name: 'American Robin', statuses: [], records: 6 }],
    species_asked_for: null, sensitive_max_res: null, status: [], sort: 'most_records',
    status_counts: { red: 0, blue: 0, yellow: 0, exotic: 0, none: 1 }, reserve_names: names,
    ...fields,
  }
}

// A pretend /api/area answer, with reserve_names.
function areaAnswer(names = []) {
  return {
    ...cellAnswer(names), box: KAMLOOPS, res: 6, box_area_km2: 979.4, shape_count: 1, minimum_area_km2: 20.6,
    hexagon_count: 45, rank: null,
  }
}

// A pretend fetch: the territories request gets territories ({ status,
// body }, or a promise of one, to keep it loading), everything else panel.
// Returns the mock, to count the requests.
function stubFetch(panel, territories = { status: 200, body: [AROUND, ALSO_AROUND, EDGE_OF_AREA, FAR] }) {
  const fetchMock = vi.fn(async (url) => {
    if (url.endsWith('/native-land/territories')) {
      const { status, body } = await territories
      return { ok: status < 400, status, json: async () => body }
    }
    return { ok: true, status: 200, json: async () => panel }
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

// How many times the territories were asked for.
function territoryRequests(fetchMock) {
  return fetchMock.mock.calls.filter(([url]) => url.endsWith('/native-land/territories')).length
}

// The note on the page, or null.
function note() {
  return document.querySelector('.territory-note')
}

// The all-species hexagon panel, once its list has arrived and any
// territories have been looked at.
async function showHexagon(props = {}) {
  const view = render(<HexagonPanel cell={CELL} years={null} species={null} list={NO_LIST} onClose={vi.fn()}
    onOpenSpecies={vi.fn()} {...props} />)
  await screen.findByText('Turdus migratorius')
  await act(async () => {})
  return view
}

// The area panel, in the same way.
async function showArea(props = {}) {
  const view = render(<AreaPanel area={AREA} cellCount={45} years={null} list={NO_LIST} onListChange={vi.fn()}
    onClose={vi.fn()} onOpenSpecies={vi.fn()} {...props} />)
  await screen.findByText('Turdus migratorius')
  await act(async () => {})
  return view
}

afterEach(() => {
  cleanup()
  forgetTerritories()
  vi.unstubAllGlobals()
})

describe('the names', () => {
  it('are joined "A", "A and B", "A, B and C"', () => {
    expect(territoryNamesText(['A'])).toBe('A')
    expect(territoryNamesText(['A', 'B'])).toBe('A and B')
    expect(territoryNamesText(['A', 'B', 'C'])).toBe('A, B and C')
  })

  it('show at most 10, then "and N more"', () => {
    expect(TERRITORY_NOTE_MAX_NAMES).toBe(10)
    const ten = 'ABCDEFGHIJ'.split('')
    expect(territoryNamesText(ten)).toBe('A, B, C, D, E, F, G, H, I and J')
    expect(territoryNamesText([...ten, 'K', 'L'])).toBe('A, B, C, D, E, F, G, H, I, J and 2 more')
    expect(territoryNamesText([...ten, 'K'])).toBe('A, B, C, D, E, F, G, H, I, J and 1 more')
  })

  it('are the overlapping territories\' names exactly as sent, sorted alphabetically, once each', () => {
    const outlines = [{ ring: [], bounds: [0, 0, 0, 0], edges: [] }]
    expect(overlappingTerritoryNames({ features: [] }, outlines)).toEqual([])
    const twice = { ...AROUND, properties: { ...AROUND.properties } }
    const collection = { features: [AROUND, FAR, twice, ALSO_AROUND, { ...ALSO_AROUND, properties: { Name: 'bella' } }] }
    // Sorted ignoring case and accents: "ʔamaʔ" sorts by its letters.
    const names = overlappingTerritoryNames(collection, [
      { ring: [[CELL_LNG, CELL_LAT], [CELL_LNG + 0.01, CELL_LAT], [CELL_LNG, CELL_LAT + 0.01], [CELL_LNG, CELL_LAT]],
        bounds: [CELL_LNG, CELL_LAT, CELL_LNG + 0.01, CELL_LAT + 0.01],
        edges: [] },
    ])
    expect(names).toEqual(['bella', 'Secwépemćulecw', 'ʔamaʔ Test'].sort(new Intl.Collator('en', { sensitivity: 'base' }).compare))
    expect(names).not.toContain('Far Away Nation')
    expect(new Set(names).size).toBe(names.length)
    // The shapes are not changed.
    expect(AROUND.geometry.coordinates[0][0]).toEqual([CELL_LNG - 1, CELL_LAT - 1])
  })
})

describe('the note in the hexagon panel', () => {
  it('names the territories the hexagon overlaps, links Native Land, and sits right under the reserve note', async () => {
    stubFetch(cellAnswer(['ALPHA 1']))
    await showHexagon()
    const names = overlappingTerritoryNames({ features: [AROUND, ALSO_AROUND] }, [
      { ring: [[CELL_LNG, CELL_LAT], [CELL_LNG, CELL_LAT]], bounds: [CELL_LNG, CELL_LAT, CELL_LNG, CELL_LAT], edges: [] }])
    expect(note().querySelector('h3').textContent).toBe('Indigenous territories')
    expect(note().querySelector('p').textContent).toBe(`${BEFORE}${territoryNamesText(names)}${AFTER}`)
    expect(note().textContent).not.toContain('Edge Nation')
    expect(note().textContent).not.toContain('Far Away Nation')
    const link = screen.getByRole('link', { name: 'Native Land Digital' })
    expect(link.getAttribute('href')).toBe('https://native-land.ca/')
    expect(link.getAttribute('target')).toBe('_blank')
    // Right below the reserve note, which keeps the one page link.
    const reserve = document.querySelector('.reserve-reminder')
    expect(reserve.nextElementSibling).toBe(note())
    expect(screen.getAllByRole('link', { name: 'Indigenous data sovereignty' })).toHaveLength(1)
    expect(reserve.contains(screen.getByRole('link', { name: 'Indigenous data sovereignty' }))).toBe(true)
  })

  it('carries the page link itself when there is no reserve note', async () => {
    stubFetch(cellAnswer([]))
    const onOpenIndigenousPage = vi.fn()
    await showHexagon({ onOpenIndigenousPage })
    expect(document.querySelector('.reserve-reminder')).toBeNull()
    const pageLink = screen.getByRole('link', { name: 'Indigenous data sovereignty' })
    expect(note().contains(pageLink)).toBe(true)
    fireEvent.click(pageLink)
    expect(onOpenIndigenousPage).toHaveBeenCalledTimes(1)
  })

  it('shows on a species map\'s panel too', async () => {
    const asked = {
      specieskey: '59PMB', requested_key: '59PMB', merged_from: null, col_name: 'Turdus migratorius',
      english_name: 'American Robin', records: 6, records_per_year: [{ year: 2020, records: 6 }], first_year: 2020,
      last_year: 2020, records_no_year: 0, gbif_keys: ['59PMB'],
    }
    stubFetch(cellAnswer([], { species_asked_for: asked }))
    render(<HexagonPanel cell={CELL} years={null} species={{ key: '59PMB', name: 'Turdus migratorius', id: 1 }}
      onClose={vi.fn()} onOpenSpecies={vi.fn()} />)
    await screen.findByText(/records? in this/)
    await act(async () => {})
    expect(note().textContent).toContain('Secwépemćulecw')
  })

  it('shows nothing when no territory overlaps the hexagon', async () => {
    stubFetch(cellAnswer([]), { status: 200, body: [FAR] })
    await showHexagon()
    expect(note()).toBeNull()
  })

  it('shows nothing while the territories load', async () => {
    stubFetch(cellAnswer([]), new Promise(() => {}))
    await showHexagon()
    expect(note()).toBeNull()
  })

  it.each([
    ['503 (no key on the server)', 503, { detail: 'Native Land layer is not set up on this server' }],
    ['502 (Native Land failing)', 502, { detail: 'Native Land could not be reached.' }],
  ])('shows nothing, and no error, on %s', async (_, status, body) => {
    const fetchMock = stubFetch(cellAnswer([]), { status, body })
    await showHexagon()
    expect(note()).toBeNull()
    expect(document.body.textContent).not.toMatch(/Native Land|could not|not set up/)
    // Another panel does not ask again after the failure.
    cleanup()
    await showHexagon()
    expect(territoryRequests(fetchMock)).toBe(1)
  })
})

describe('the note in the area panel', () => {
  it('names the territories any of the area\'s shapes overlaps or touches', async () => {
    stubFetch(areaAnswer([]))
    const { container } = await showArea()
    expect(note().textContent).toContain('Edge Nation')
    expect(note().textContent).toContain('Secwépemćulecw')
    expect(note().textContent).not.toContain('Far Away Nation')
    const list = container.querySelector('.hexagon-species')
    expect(list.compareDocumentPosition(note()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('shows on the area panel for one species', async () => {
    stubFetch({ ...areaAnswer([]), species_asked_for: {
      specieskey: '59PMB', requested_key: '59PMB', merged_from: null, col_name: 'Turdus migratorius',
      name_source: 'Catalogue of Life, via GBIF', english_name: 'American Robin', statuses: [], records: 6,
      records_per_year: [{ year: 2020, records: 6 }], first_year: 2020, last_year: 2020, records_no_year: 0,
      gbif_keys: ['59PMB'], hexagons_with_records: 3, gbif_link: 'https://x',
    }, shapes: [], area_gbif_link: 'https://x' })
    render(<AreaSpeciesPanel area={AREA} cellCount={45} years={null} species={{ key: '59PMB', name: 'x', id: 1 }}
      onClose={vi.fn()} />)
    await screen.findByText(/in this area, /)
    await act(async () => {})
    expect(note().textContent).toContain('Edge Nation')
  })

  it('shows nothing when no territory overlaps the area', async () => {
    stubFetch(areaAnswer([]), { status: 200, body: [FAR] })
    await showArea()
    expect(note()).toBeNull()
  })
})

describe('one request for the map and the panels', () => {
  it('asks the API once when both the map layer and panels need the territories', async () => {
    const fetchMock = stubFetch(cellAnswer([]))
    // The map's switch (App.jsx calls loadTerritories), then two panels.
    const forMap = loadTerritories()
    await showHexagon()
    cleanup()
    await showArea()
    const loaded = await forMap
    expect(territoryRequests(fetchMock)).toBe(1)
    expect(loaded.features.map((feature) => feature.properties.Name)).toContain('Secwépemćulecw')
    // And the switch again, later: still once.
    await loadTerritories()
    expect(territoryRequests(fetchMock)).toBe(1)
  })

  it('lets the map switch try again after a panel saw a failure', async () => {
    const fetchMock = stubFetch(cellAnswer([]), { status: 503, body: { detail: 'not set up' } })
    await showHexagon()
    expect(territoryRequests(fetchMock)).toBe(1)
    await expect(loadTerritories()).rejects.toThrow()
    expect(territoryRequests(fetchMock)).toBe(2)
  })
})

describe('never stored or passed on', () => {
  it('the CSV export code and the address code know nothing of territories', () => {
    // Native Land's terms do not allow passing their data on; CSVs are
    // downloaded and kept, and addresses are shared.
    const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf-8')
    for (const path of ['../../backend/api/export.py', '../src/CsvDownload.jsx']) {
      expect(read(path)).not.toMatch(/territor|native.?land/i)
    }
    // The address code only knows the layer's on/off switch, never a name.
    const route = read('../src/route.js')
    expect(route).not.toMatch(/TerritoryNote|territoryNoteText|territoryName|overlappingTerritoryNames/)
    // api.js's export addresses take no territory either.
    const api = read('../src/api.js')
    for (const match of api.matchAll(/export function \w*Export\w*\([^)]*\)/g)) {
      expect(match[0]).not.toMatch(/territor/i)
    }
  })

  it('a panel showing the note leaves the address and the CSV link without names', async () => {
    stubFetch(cellAnswer([]))
    const before = window.location.search
    await showHexagon()
    expect(note().textContent).toContain('Secwépemćulecw')
    expect(window.location.search).toBe(before)
    for (const link of document.querySelectorAll('a[href]')) {
      if (link.closest('.territory-note')) {
        continue
      }
      expect(decodeURIComponent(link.getAttribute('href'))).not.toMatch(/Secwépemc|ʔamaʔ|Edge Nation/)
    }
  })
})
