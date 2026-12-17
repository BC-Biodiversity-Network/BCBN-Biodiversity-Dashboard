// What it checks: Country, province and state borders are drawn on every map,
//   above the hexagons and below the reserves and the area outline, and never
//   catch a click.
// Tests: frontend/src/HexMap.jsx, frontend/src/borders.js
// Test data: made in this file; the map (MapLibre, deck.gl) is a stand-in that
//   records what it is given.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/BordersMap.test.jsx

import { cleanup, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// The country, province and state borders on the map (HexMap.jsx): that
// every map gets both layers, and where they sit among the other layers.
// The real map and deck.gl need a graphics card, so, as in
// ReservesMap.test.jsx, stand-ins record what the map is given: mapLayers
// (each MapLibre layer's props, by id, in the order the map is given them)
// and deckLayers (the layers handed to deck.gl).
const mapState = vi.hoisted(() => ({ mapLayers: {}, deckLayers: [] }))

vi.mock('react-map-gl/maplibre', async () => {
  const React = await import('react')
  // A stand-in for the map: renders its children.
  const Map = React.forwardRef(function Map(props, ref) {
    React.useImperativeHandle(ref, () => ({
      fitBounds: () => {}, getContainer: () => ({ clientWidth: 1280, clientHeight: 800 }), loaded: () => true,
      getBounds: () => ({ contains: () => true }), easeTo: () => {}, jumpTo: () => {},
    }))
    mapState.mapLayers = {}
    return React.createElement('div', { 'data-testid': 'map' }, props.children)
  })
  // A stand-in for a GeoJSON source: renders its layers.
  function Source({ children }) {
    return React.createElement(React.Fragment, null, children)
  }
  // A stand-in for a MapLibre layer: records its props.
  function Layer(props) {
    mapState.mapLayers[props.id] = props
    return null
  }
  // A stand-in for useControl: keeps the overlay's latest layers.
  function useControl() {
    return { setProps: (props) => { mapState.deckLayers = props.layers } }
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
import { boxShapeOf } from '../src/areaShapes'
import { BORDER_CASING_LAYER_ID, BORDER_FILTER, BORDER_LINE_LAYER_ID } from '../src/borders'
import HexMap from '../src/HexMap'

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

// A made-up /api/reserves answer with one reserve.
const RESERVES = {
  available: true,
  source: { source_title: 'Test' },
  outlines: {
    type: 'FeatureCollection',
    features: [{
      type: 'Feature', properties: { alcode: '90001', name: 'Test Reserve 1' },
      geometry: { type: 'Polygon', coordinates: [[[-123, 49], [-122.9, 49], [-122.9, 49.1], [-123, 49]]] },
    }],
  },
}

// An area of one box.
const AREA = {
  shapes: [boxShapeOf({ west: -123, south: 49, east: -122, north: 50 })], res: 6, cells: [],
  outline: { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] } },
}

// A genus, as a rank map is opened with.
const TURDUS = { rank: 'genus', name: 'Turdus', id: 1, path: [
  { rank: 'kingdom', name: 'Animalia' }, { rank: 'phylum', name: 'Chordata' }, { rank: 'class', name: 'Aves' },
  { rank: 'order', name: 'Passeriformes' }, { rank: 'family', name: 'Turdidae' }, { rank: 'genus', name: 'Turdus' },
] }

// Every map HexMap shows, by name, with the props that open it.
const MAPS = {
  overview: {},
  'year range': { years: { from: 2000, to: 2020 } },
  rank: { rank: TURDUS, rankId: 'genus:Turdus' },
  'single species': { species: { key: '59PMB', name: 'Turdus migratorius', id: 1 } },
  'overview with an area': { selectedArea: AREA },
  'rank with an area': { rank: TURDUS, rankId: 'genus:Turdus', selectedArea: AREA },
}

// The map with these props, with the reserves available.
function show(props = {}) {
  return render(<HexMap overview={OVERVIEW} species={null} reserves={RESERVES} reservesShown {...props} />)
}

// The ids of the MapLibre layers, in the order the map is given them.
function mapLayerOrder() {
  return Object.keys(mapState.mapLayers)
}

beforeEach(() => {
  // No request leaves the test: every API call waits forever.
  vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('the border layers on the map', () => {
  for (const [name, props] of Object.entries(MAPS)) {
    it(`are on the ${name} map, reading the basemap boundary data with the border filter`, () => {
      show(props)
      for (const id of [BORDER_CASING_LAYER_ID, BORDER_LINE_LAYER_ID]) {
        const layer = mapState.mapLayers[id]
        expect(layer).toBeTruthy()
        expect(layer.type).toBe('line')
        expect(layer.source).toBe('openmaptiles')
        expect(layer['source-layer']).toBe('boundary')
        expect(layer.filter).toEqual(BORDER_FILTER)
      }
    })
  }

  it('have the filter for admin levels 2 and 4, without sea borders', () => {
    show()
    expect(mapState.mapLayers[BORDER_LINE_LAYER_ID].filter).toEqual([
      'all',
      ['match', ['get', 'admin_level'], [2, 4], true, false],
      ['!=', ['get', 'maritime'], 1],
    ])
  })

  it('come after the hexagons: no beforeId, while every hexagon layer sits before the basemap labels', () => {
    show({ selectedCell: '8528c9b7fffffff' })
    // With no beforeId the map adds a layer on top of every basemap layer;
    // the hexagons go just before the basemap's first label layer.
    expect(mapState.mapLayers[BORDER_CASING_LAYER_ID].beforeId).toBeUndefined()
    expect(mapState.mapLayers[BORDER_LINE_LAYER_ID].beforeId).toBeUndefined()
    const hexagons = mapState.deckLayers.filter((layer) => !layer.id.startsWith('selected-cell'))
    expect(hexagons.length).toBeGreaterThan(0)
    for (const layer of hexagons) {
      expect(layer.props.beforeId).toBe('waterway_line_label')
    }
    // The open hexagon's outline has no beforeId either: deck.gl keeps it
    // on top of the map, above the borders.
    const selected = mapState.deckLayers.find((layer) => layer.id.startsWith('selected-cell'))
    expect(selected).toBeTruthy()
    expect(selected.props.beforeId).toBeUndefined()
  })

  it('come before the reserves and the area outline, casing first', () => {
    show({ selectedArea: AREA })
    const order = mapLayerOrder()
    const casing = order.indexOf(BORDER_CASING_LAYER_ID)
    const line = order.indexOf(BORDER_LINE_LAYER_ID)
    expect(casing).toBeGreaterThanOrEqual(0)
    expect(casing).toBeLessThan(line)
    for (const id of ['reserves-fill', 'reserves-line', 'reserves-label', 'area-box-edge', 'area-box-line']) {
      expect(order.indexOf(id)).toBeGreaterThan(line)
    }
  })

  it('stay when the reserves are switched off or not available', () => {
    show({ reservesShown: false })
    expect(mapState.mapLayers[BORDER_LINE_LAYER_ID]).toBeTruthy()
    expect(mapState.mapLayers[BORDER_LINE_LAYER_ID].layout.visibility).toBeUndefined()
    cleanup()
    show({ reserves: null })
    expect(mapState.mapLayers[BORDER_LINE_LAYER_ID]).toBeTruthy()
  })

  it('take no click or hover handler, so clicks reach the hexagon under them', () => {
    show()
    for (const id of [BORDER_CASING_LAYER_ID, BORDER_LINE_LAYER_ID]) {
      expect(Object.keys(mapState.mapLayers[id]).filter((name) => name.startsWith('on'))).toEqual([])
    }
    expect(mapState.deckLayers.some((layer) => layer.id.includes('border'))).toBe(false)
  })
})
