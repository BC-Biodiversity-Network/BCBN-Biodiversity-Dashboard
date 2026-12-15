import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

// The "Indigenous territories (Native Land)" layer on the map (HexMap.jsx,
// nativeLand.js): the switch, its note, loading and failure lines, the
// outlines and names handed to the map, the corner credit, and that the
// layer cannot be clicked. As in ReservesMap.test.jsx, stand-ins record
// what the map is given: sources (each GeoJSON source's props, by id),
// mapLayers (each MapLibre layer's props, in the order given), deckLayers
// (the layers handed to deck.gl) and the overlay's click handler.
const mapState = vi.hoisted(() => ({ sources: {}, mapLayers: {}, deckLayers: [], props: {}, onClick: null }))

vi.mock('react-map-gl/maplibre', async () => {
  const React = await import('react')
  // A stand-in for the map: renders its children and keeps its props.
  const Map = React.forwardRef(function Map(props, ref) {
    React.useImperativeHandle(ref, () => ({
      fitBounds: () => {}, getContainer: () => ({ clientWidth: 1280, clientHeight: 800 }), loaded: () => true,
      getBounds: () => ({ contains: () => true }), easeTo: () => {}, jumpTo: () => {},
    }))
    mapState.props = props
    mapState.sources = {}
    mapState.mapLayers = {}
    return React.createElement('div', { 'data-testid': 'map' }, props.children)
  })
  // A stand-in for a GeoJSON source: records all its props.
  function Source({ children, ...props }) {
    mapState.sources[props.id] = props
    return React.createElement(React.Fragment, null, children)
  }
  // A stand-in for a MapLibre layer: records its props.
  function Layer(props) {
    mapState.mapLayers[props.id] = props
    return null
  }
  // A stand-in for useControl: keeps the overlay's latest layers.
  function useControl() {
    return {
      setProps: (props) => {
        mapState.deckLayers = props.layers
        mapState.onClick = props.onClick
      },
    }
  }
  return { default: Map, Layer, Source, useControl }
})
vi.mock('@deck.gl/mapbox', () => ({ MapboxOverlay: class {} }))
vi.mock('@deck.gl/geo-layers', () => ({
  // A stand-in layer that only keeps what it was given.
  H3HexagonLayer: class {
    constructor(props) {
      this.props = props
      this.id = props.id
    }
  },
}))

// Imported after the stand-ins above, which vitest puts in place first.
import DatasetsFooter from './DatasetsFooter'
import HexMap from './HexMap'
import {
  NATIVE_LAND_ATTRIBUTION, NATIVE_LAND_NOTE, NO_TERRITORIES, TERRITORIES_FAILED_MESSAGE,
  TERRITORIES_LOADING_MESSAGE, TERRITORIES_SHOWN_BY_DEFAULT, TERRITORY_LABEL_MIN_ZOOM, TERRITORY_STYLE,
  forgetTerritories, loadTerritories, territoryCollection, territoryLabelPoints, territoryName,
} from './nativeLand'
import { mapSearch, readTerritoriesShown, withReserves, withTerritories, withYears } from './route'
import SiteFooter from './SiteFooter'

// One overview hexagon per size, real H3 cells in BC.
const OVERVIEW = {
  rows: {
    4: [{ h3Cell: '8428c9bffffffff', occurrences: 120, distinctSpecies: 40 }],
    5: [{ h3Cell: '8528c9b7fffffff', occurrences: 50, distinctSpecies: 20 }],
    6: [{ h3Cell: '8628c9b47ffffff', occurrences: 10, distinctSpecies: 5 }],
    7: [{ h3Cell: '8728c9b40ffffff', occurrences: 3, distinctSpecies: 2 }],
  },
  loading: false,
  error: null,
}

// A made-up Native Land answer, as their API sends it: a list of features,
// with names using letters the labels must show, their own colours and
// fields, one territory in two parts and one with no geometry.
const ANSWER = [
  {
    type: 'Feature',
    properties: { Name: 'Sḵwx̱wú7mesh Úxwumixw', ID: 1, Slug: 'squamish', color: '#A1B2C3',
      description: 'https://native-land.ca/maps/territories/squamish' },
    geometry: { type: 'Polygon', coordinates: [[[-123.5, 49.2], [-122.9, 49.2], [-122.9, 50.1], [-123.5, 49.2]]] },
  },
  {
    type: 'Feature',
    properties: { Name: 'Tŝilhqot’in', color: '#123456' },
    geometry: {
      type: 'MultiPolygon',
      coordinates: [
        [[[-124, 51], [-123.9, 51], [-123.9, 51.1], [-124, 51]]],
        [[[-125, 51], [-123, 51], [-123, 53], [-125, 53], [-125, 51]]],
      ],
    },
  },
  { type: 'Feature', properties: { Name: 'No shape' }, geometry: null },
]
const TERRITORIES = territoryCollection(ANSWER)

// A made-up /api/reserves answer with one reserve.
const RESERVES = {
  available: true,
  source: { source_title: 'Test' },
  outlines: {
    type: 'FeatureCollection',
    features: [{
      type: 'Feature', properties: { alcode: '90001', name: 'Test 1' },
      geometry: { type: 'Polygon', coordinates: [[[-123, 49], [-122.9, 49], [-122.9, 49.1], [-123, 49]]] },
    }],
  },
}

// The map with these props.
function show(props = {}) {
  return render(<HexMap overview={OVERVIEW} species={null} {...props} />)
}

// The territories switch.
function territoriesSwitch() {
  return screen.queryByRole('switch', { name: 'Indigenous territories (Native Land)' })
}

afterEach(() => {
  cleanup()
  forgetTerritories()
  vi.unstubAllGlobals()
})

describe('the Native Land switch', () => {
  it('is always there, off by default, next to (under) the reserves switch', () => {
    const { container } = show({ reserves: RESERVES })
    expect(TERRITORIES_SHOWN_BY_DEFAULT).toBe(false)
    expect(territoriesSwitch().checked).toBe(false)
    const controls = [...container.querySelector('.top-left-controls').children].map((el) => el.className)
    expect(controls.slice(-2)).toEqual(['reserves-switch', 'territories-control'])
    // Without reserves it is still there.
    cleanup()
    show({ reserves: null })
    expect(territoriesSwitch()).toBeTruthy()
  })

  it('switches the layer on and off', () => {
    const onChange = vi.fn()
    const { rerender } = render(<HexMap overview={OVERVIEW} species={null} onTerritoriesShownChange={onChange} />)
    fireEvent.click(territoriesSwitch())
    expect(onChange).toHaveBeenLastCalledWith(true)
    rerender(<HexMap overview={OVERVIEW} species={null} territoriesShown onTerritoriesShownChange={onChange} />)
    expect(territoriesSwitch().checked).toBe(true)
    fireEvent.click(territoriesSwitch())
    expect(onChange).toHaveBeenLastCalledWith(false)
  })

  it('has a "?" beside it with Native Land\'s note, word for word, which does not flip the switch', () => {
    const onChange = vi.fn()
    show({ onTerritoriesShownChange: onChange })
    expect(NATIVE_LAND_NOTE).toBe('Territories from Native Land Digital (native-land.ca). This map does not '
      + 'represent or intend to represent official or legal boundaries of any Indigenous nations. Indigenous '
      + 'communities are the rightful stewards of their data.')
    const help = screen.getByRole('button', { name: 'About the Native Land territories' })
    expect(help.closest('label')).toBeNull()
    fireEvent.click(help)
    expect(screen.getByRole('tooltip').textContent).toBe(NATIVE_LAND_NOTE)
    expect(onChange).not.toHaveBeenCalled()
  })

  it('shows a loading line while the territories load, and the failure message', () => {
    show({ territoriesShown: true, territoriesLoading: true })
    expect(screen.getByRole('status').textContent).toBe(TERRITORIES_LOADING_MESSAGE)
    cleanup()
    show({ territoriesShown: false, territoriesMessage: TERRITORIES_FAILED_MESSAGE })
    expect(screen.getByRole('alert').textContent).toBe('The Native Land layer could not be loaded.')
    expect(screen.queryByRole('status')).toBeNull()
  })
})

describe('the Native Land layer', () => {
  it('hands Native Land\'s features to the map as they came, a thin dashed line with no fill', () => {
    show({ territories: TERRITORIES, territoriesShown: true })
    const source = mapState.sources['native-land-territories']
    expect(source.data).toBe(TERRITORIES)
    // The very feature objects of the answer, not copies.
    expect(source.data.features[0]).toBe(ANSWER[0])
    const line = mapState.mapLayers['native-land-line']
    expect(line.type).toBe('line')
    expect(line.paint['line-color']).toBe(TERRITORY_STYLE.line)
    expect(line.paint['line-width']).toBeLessThanOrEqual(1.5)
    expect(line.paint['line-dasharray']).toEqual([3, 2])
    expect(line.layout.visibility).toBe('visible')
    expect(Object.values(mapState.mapLayers).some((layer) => layer.id.startsWith('native-land')
      && layer.type === 'fill')).toBe(false)
  })

  it('names each territory once, exactly as Native Land writes it, from a zoom', () => {
    show({ territories: TERRITORIES, territoriesShown: true })
    expect(mapState.sources['native-land-labels'].data.features.map((feature) => feature.properties))
      .toEqual([{ name: 'Sḵwx̱wú7mesh Úxwumixw' }, { name: 'Tŝilhqot’in' }])
    const label = mapState.mapLayers['native-land-label']
    expect(label.type).toBe('symbol')
    expect(label.minzoom).toBe(TERRITORY_LABEL_MIN_ZOOM)
    expect(label.layout['text-field']).toEqual(['get', 'name'])
    expect(label.layout['text-transform']).toBeUndefined()
    expect(label.layout.visibility).toBe('visible')
  })

  it('draws nothing while off, or before the territories arrive', () => {
    show({ territories: TERRITORIES, territoriesShown: false })
    expect(mapState.mapLayers['native-land-line'].layout.visibility).toBe('none')
    expect(mapState.mapLayers['native-land-label'].layout.visibility).toBe('none')
    cleanup()
    show({ territories: null, territoriesShown: true })
    expect(mapState.sources['native-land-territories'].data).toEqual(NO_TERRITORIES)
    expect(mapState.mapLayers['native-land-line'].layout.visibility).toBe('none')
  })

  it('credits Native Land Digital with a link in the map\'s corner, through its source', () => {
    // MapLibre shows a source's attribution only while a layer using it is
    // visible, so the credit is there exactly while the layer is on.
    show({ territories: TERRITORIES, territoriesShown: true })
    expect(mapState.sources['native-land-territories'].attribution).toBe(NATIVE_LAND_ATTRIBUTION)
    expect(NATIVE_LAND_ATTRIBUTION)
      .toBe('<a href="https://native-land.ca/" target="_blank" rel="noreferrer">Native Land Digital</a>')
  })

  it('sits above the borders and under the reserves and the area outline', () => {
    show({ territories: TERRITORIES, territoriesShown: true, reserves: RESERVES, reservesShown: true })
    const ids = Object.keys(mapState.mapLayers)
    const borders = ids.filter((id) => !id.startsWith('native-land') && !id.startsWith('reserves'))
    expect(ids.indexOf('native-land-line')).toBeGreaterThan(Math.max(...borders.map((id) => ids.indexOf(id))))
    expect(ids.indexOf('native-land-label')).toBeLessThan(ids.indexOf('reserves-fill'))
  })

  it('cannot be clicked: a click reaches the hexagon under it, on or off', () => {
    const click = { object: { h3Cell: '8728c9b40ffffff' }, layer: { id: 'bc-hexagons-r7' } }
    for (const territoriesShown of [true, false]) {
      const onCellClick = vi.fn()
      show({ territories: TERRITORIES, territoriesShown, onCellClick })
      expect(mapState.deckLayers.some((layer) => layer.id.includes('native'))).toBe(false)
      expect(mapState.props.interactiveLayerIds).toBeUndefined()
      for (const layer of Object.values(mapState.mapLayers)) {
        expect(Object.keys(layer).filter((name) => name.startsWith('on'))).toEqual([])
      }
      act(() => mapState.onClick(click))
      expect(onCellClick).toHaveBeenLastCalledWith('8728c9b40ffffff')
      cleanup()
    }
  })
})

describe('the territories from the answer', () => {
  it('wraps Native Land\'s list of features without changing it, and takes a FeatureCollection as it is', () => {
    const collection = territoryCollection(ANSWER)
    expect(collection.type).toBe('FeatureCollection')
    expect(collection.features).toBe(ANSWER)
    const already = { type: 'FeatureCollection', features: [] }
    expect(territoryCollection(already)).toBe(already)
    expect(territoryCollection({ error: 'x' })).toBeNull()
    expect(territoryCollection(null)).toBeNull()
  })

  it('reads the name as Native Land writes it, and puts each label inside the largest part', () => {
    expect(territoryName(ANSWER[1])).toBe('Tŝilhqot’in')
    expect(territoryName({ properties: { name: 'lower' } })).toBe('lower')
    const [, second] = territoryLabelPoints(TERRITORIES).features
    const [lng, lat] = second.geometry.coordinates
    expect(lng).toBeGreaterThan(-125)
    expect(lng).toBeLessThan(-123)
    expect(lat).toBeGreaterThan(51)
    expect(lat).toBeLessThan(53)
  })
})

describe('loading the territories', () => {
  it('asks once per page load, and keeps them in memory only', async () => {
    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const fetcher = vi.fn(async () => ANSWER)
    const first = await loadTerritories(fetcher)
    const second = await loadTerritories(fetcher)
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(second).toBe(first)
    expect(first.features).toBe(ANSWER)
    expect(setItem).not.toHaveBeenCalled()
    setItem.mockRestore()
  })

  it('tries again after a failure, and refuses an answer that is not map data', async () => {
    const failing = vi.fn(async () => {
      throw new Error('down')
    })
    await expect(loadTerritories(failing)).rejects.toThrow('down')
    const notMapData = vi.fn(async () => ({ error: 'x' }))
    await expect(loadTerritories(notMapData)).rejects.toThrow('not map data')
    const working = vi.fn(async () => ANSWER)
    await expect(loadTerritories(working)).resolves.toEqual(TERRITORIES)
  })

  it('asks our own API, never native-land.ca, so no key is in the page', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => ANSWER }))
    vi.stubGlobal('fetch', fetchMock)
    await loadTerritories()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0][0]).toBe('/api/native-land/territories')
    expect(fetchMock.mock.calls[0][0]).not.toMatch(/key=|native-land\.ca/)
  })
})

describe('the territory layer\'s setting in the address', () => {
  it('is off by default and reads territories=on and territories=off', () => {
    expect(readTerritoriesShown('')).toBe(false)
    expect(readTerritoriesShown('?view=map')).toBe(false)
    expect(readTerritoriesShown('?territories=on')).toBe(true)
    expect(readTerritoriesShown('?territories=off')).toBe(false)
    expect(readTerritoriesShown('?territories=yes')).toBe(false)
  })

  it('is only written when on, and kept by every map address', () => {
    expect(mapSearch({})).toBe('?view=map')
    expect(mapSearch({ territoriesShown: true })).toBe('?territories=on')
    expect(mapSearch({ species: '49JFH', territoriesShown: true, reservesShown: false }))
      .toBe('?species=49JFH&reserves=off&territories=on')
  })

  it('is switched in place, keeping everything else, and survives other changes', () => {
    expect(withTerritories('?species=49JFH&cell=8428c9bffffffff', true))
      .toBe('?species=49JFH&cell=8428c9bffffffff&territories=on')
    expect(withTerritories('?species=49JFH&territories=on', false)).toBe('?species=49JFH')
    expect(withTerritories('?territories=on', false)).toBe('?view=map')
    expect(withYears('?territories=on', { from: 2000, to: null })).toBe('?territories=on&year_from=2000')
    expect(withReserves('?territories=on', false)).toBe('?territories=on&reserves=off')
  })
})

describe('the credits', () => {
  it('the footer credits Native Land Digital with a link and its notes', () => {
    render(<SiteFooter />)
    const link = screen.getByRole('link', { name: 'Native Land Digital' })
    expect(link.getAttribute('href')).toBe('https://native-land.ca/')
    expect(link.getAttribute('target')).toBe('_blank')
    const text = screen.getByRole('contentinfo').textContent.replace(/\s+/g, ' ')
    expect(text).toContain('does not represent or intend to represent official or legal boundaries of any '
      + 'Indigenous nations.')
    expect(text).toContain('Indigenous communities are the rightful stewards of their data.')
  })

  it('the Datasets page\'s footer does not mention Native Land', () => {
    render(<DatasetsFooter />)
    expect(screen.getByRole('contentinfo').textContent).not.toMatch(/Native Land/i)
  })
})
