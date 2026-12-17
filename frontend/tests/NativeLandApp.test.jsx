// What it checks: The page asks for the Indigenous territories only once the
//   switch is on, once per visit, and turns the switch off with a message if
//   that fails.
// Tests: frontend/src/App.jsx, frontend/src/nativeLand.js
// Test data: answers made in this file; the map, the search box and the
//   overview files are stand-ins.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/NativeLandApp.test.jsx

import { act, cleanup, render } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

// The page's side of the "Indigenous territories (Native Land)" layer
// (App.jsx): it asks our API for the territories only once the switch is
// on, once per page load, and turns the switch back off with a message
// when that fails. The map is a stand-in that records its props, as in
// App.test.jsx.
const seen = vi.hoisted(() => ({ map: null }))

vi.mock('../src/HexMap', () => ({
  // A stand-in map that only records its props.
  default: function HexMap(props) {
    seen.map = props
    return null
  },
}))
vi.mock('../src/SearchBox', () => ({
  // A stand-in search box with nothing in it.
  default: function SearchBox() {
    return null
  },
}))
vi.mock('../src/loadHexData', () => ({
  // The overview files, empty.
  loadHexData: async () => [],
}))

// Imported after the stand-ins above, which vitest puts in place first.
import App from '../src/App'
import { TERRITORIES_FAILED_MESSAGE, forgetTerritories } from '../src/nativeLand'
import { useLocationSearch } from '../src/route'

// The page as the site shows it: the address read and changed through the
// browser's history.
function Page() {
  const [search, navigate] = useLocationSearch()
  return <App search={search} navigate={navigate} />
}

// A made-up Native Land answer: one territory.
const ANSWER = [{
  type: 'Feature', properties: { Name: 'Test territory', color: '#A1B2C3' },
  geometry: { type: 'Polygon', coordinates: [[[-123, 49], [-122, 49], [-122, 50], [-123, 49]]] },
}]

// A stand-in for fetch: the territories answer with territories (an object
// with status and body), everything else with an empty JSON object.
// Returns the mock, to count the territory requests.
function stubFetch(territories = { status: 200, body: ANSWER }) {
  const fetchMock = vi.fn(async (url) => {
    if (url.endsWith('/native-land/territories')) {
      return { ok: territories.status < 400, status: territories.status, json: async () => territories.body }
    }
    return { ok: true, status: 200, json: async () => ({}) }
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

// How many times fetchMock was asked for the territories.
function territoryRequests(fetchMock) {
  return fetchMock.mock.calls.filter(([url]) => url.endsWith('/native-land/territories')).length
}

afterEach(() => {
  cleanup()
  forgetTerritories()
  vi.unstubAllGlobals()
})

describe('the Native Land layer on the page', () => {
  it('asks nothing while the switch is off (the default)', async () => {
    const fetchMock = stubFetch()
    window.history.replaceState(null, '', '/?view=map')
    render(<Page />)
    await act(async () => {})
    expect(seen.map.territoriesShown).toBe(false)
    expect(seen.map.territories).toBeNull()
    expect(territoryRequests(fetchMock)).toBe(0)
  })

  it('loads once when switched on, keeps it in the address, and asks no more when switched off and on', async () => {
    const fetchMock = stubFetch()
    window.history.replaceState(null, '', '/?year_from=2000')
    render(<Page />)
    await act(async () => {})

    act(() => seen.map.onTerritoriesShownChange(true))
    expect(window.location.search).toBe('?year_from=2000&territories=on')
    expect(seen.map.territoriesShown).toBe(true)
    expect(seen.map.territoriesLoading).toBe(true)
    await act(async () => {})
    expect(seen.map.territoriesLoading).toBe(false)
    expect(seen.map.territories.features).toEqual(ANSWER)
    expect(territoryRequests(fetchMock)).toBe(1)

    act(() => seen.map.onTerritoriesShownChange(false))
    expect(window.location.search).toBe('?year_from=2000')
    act(() => seen.map.onTerritoriesShownChange(true))
    await act(async () => {})
    expect(territoryRequests(fetchMock)).toBe(1)
    expect(seen.map.territories.features).toEqual(ANSWER)
  })

  it('opens with the layer on from a shared link', async () => {
    const fetchMock = stubFetch()
    window.history.replaceState(null, '', '/?territories=on')
    render(<Page />)
    await act(async () => {})
    expect(seen.map.territoriesShown).toBe(true)
    expect(seen.map.territories.features).toEqual(ANSWER)
    expect(territoryRequests(fetchMock)).toBe(1)
  })

  it.each([
    ['the server has no key (503)', { status: 503, body: { detail: 'Native Land layer is not set up on this server' } }],
    ['Native Land failed (502)', { status: 502, body: { detail: 'Native Land could not be reached.' } }],
    ['the answer is not map data', { status: 200, body: { error: 'x' } }],
  ])('says it could not be loaded and switches off when %s', async (_, territories) => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    stubFetch(territories)
    window.history.replaceState(null, '', '/?year_from=2000')
    render(<Page />)
    await act(async () => {})
    act(() => seen.map.onTerritoriesShownChange(true))
    await act(async () => {})
    expect(seen.map.territoriesMessage).toBe(TERRITORIES_FAILED_MESSAGE)
    expect(TERRITORIES_FAILED_MESSAGE).toBe('The Native Land layer could not be loaded.')
    expect(seen.map.territoriesShown).toBe(false)
    expect(seen.map.territoriesLoading).toBe(false)
    expect(window.location.search).toBe('?year_from=2000')
    vi.restoreAllMocks()
  })

  it('tries again when switched on after a failure, and the message goes', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const fetchMock = stubFetch({ status: 502, body: { detail: 'down' } })
    window.history.replaceState(null, '', '/?view=map')
    render(<Page />)
    await act(async () => {})
    act(() => seen.map.onTerritoriesShownChange(true))
    await act(async () => {})
    expect(seen.map.territoriesMessage).toBe(TERRITORIES_FAILED_MESSAGE)

    vi.unstubAllGlobals()
    const working = stubFetch()
    act(() => seen.map.onTerritoriesShownChange(true))
    await act(async () => {})
    expect(territoryRequests(fetchMock)).toBe(1)
    expect(territoryRequests(working)).toBe(1)
    expect(seen.map.territoriesMessage).toBeNull()
    expect(seen.map.territories.features).toEqual(ANSWER)
    vi.restoreAllMocks()
  })
})
