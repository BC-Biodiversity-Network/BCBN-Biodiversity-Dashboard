// What it checks: The border lines are valid map layers that keep country and
//   province or state borders on land and leave out sea borders.
// Tests: frontend/src/borders.js
// Test data: made-up boundary features in this file, checked with MapLibre's
//   own style tools.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/borders.test.js

import { describe, expect, it } from 'vitest'
// MapLibre's own style rules and expression evaluator (installed with
// maplibre-gl), so the tests check the layers the way the map reads them.
import { createPropertyExpression, featureFilter, latest, validateStyleMin } from '@maplibre/maplibre-gl-style-spec'

import {
  BORDER_CASING_LAYER_ID, BORDER_FILTER, BORDER_LAYERS, BORDER_LINE_LAYER_ID, BORDER_SOURCE, BORDER_SOURCE_LAYER,
  BORDER_LINE_COLOR,
  BORDER_STYLE,
} from '../src/borders'

// A line feature from the boundary layer with these properties, as the
// filter sees it.
function boundary(properties) {
  return { type: 2, properties }
}

// Whether the borders' filter keeps a boundary feature with these
// properties.
function kept(properties) {
  return featureFilter(BORDER_FILTER).filter({ zoom: 6 }, boundary(properties))
}

// The width a border layer's line-width gives at a zoom for a border of
// this admin_level.
function widthAt(layer, zoom, adminLevel) {
  const parsed = createPropertyExpression(layer.paint['line-width'], latest.paint_line['line-width'])
  expect(parsed.result).toBe('success')
  return parsed.value.evaluate({ zoom }, boundary({ admin_level: adminLevel }))
}

describe('the border layers', () => {
  it('are a white casing, then a gray70 line, both lines on the basemap boundary layer', () => {
    expect(BORDER_LAYERS.map((layer) => layer.id)).toEqual([BORDER_CASING_LAYER_ID, BORDER_LINE_LAYER_ID])
    for (const layer of BORDER_LAYERS) {
      expect(layer.type).toBe('line')
      expect(layer.source).toBe('openmaptiles')
      expect(layer['source-layer']).toBe('boundary')
      expect(layer.filter).toEqual(BORDER_FILTER)
      // Every zoom: no minzoom or maxzoom.
      expect(layer.minzoom).toBeUndefined()
      expect(layer.maxzoom).toBeUndefined()
    }
    expect(BORDER_SOURCE).toBe('openmaptiles')
    expect(BORDER_SOURCE_LAYER).toBe('boundary')
    expect(BORDER_LAYERS[0].paint['line-color']).toBe('#ffffff')
    // The line is gray70, Evan's choice (Dec 7, 2026), set in one constant.
    expect(BORDER_LINE_COLOR).toBe('#b3b3b3')
    expect(BORDER_LAYERS[1].paint['line-color']).toBe(BORDER_LINE_COLOR)
  })

  it('change only the line colour: no opacity or dash pattern on either layer', () => {
    for (const layer of BORDER_LAYERS) {
      expect(layer.paint['line-opacity']).toBeUndefined()
      expect(layer.paint['line-dasharray']).toBeUndefined()
      expect(Object.keys(layer.paint).sort()).toEqual(['line-color', 'line-width'])
    }
  })

  it('are valid MapLibre layers', () => {
    const style = {
      version: 8,
      sources: { openmaptiles: { type: 'vector', url: 'https://example.invalid/tiles.json' } },
      layers: BORDER_LAYERS,
    }
    expect(validateStyleMin(style)).toEqual([])
  })

  it('keep country and province or state borders on land, disputed ones too', () => {
    expect(kept({ admin_level: 2, maritime: 0, disputed: 0 })).toBe(true)
    expect(kept({ admin_level: 4, maritime: 0, disputed: 0 })).toBe(true)
    expect(kept({ admin_level: 2, maritime: 0, disputed: 1 })).toBe(true)
    expect(kept({ admin_level: 4 })).toBe(true)
  })

  it('leave out sea borders and admin levels 3, 5 and 6', () => {
    expect(kept({ admin_level: 2, maritime: 1 })).toBe(false)
    expect(kept({ admin_level: 4, maritime: 1 })).toBe(false)
    for (const level of [3, 5, 6, 8]) {
      expect(kept({ admin_level: level, maritime: 0 })).toBe(false)
    }
  })

  it('are wider for countries than for provinces and states, and the casing wider than the line', () => {
    const [casing, line] = BORDER_LAYERS
    for (const zoom of [4.5, 6, 9]) {
      expect(widthAt(line, zoom, 2)).toBeGreaterThan(widthAt(line, zoom, 4))
      expect(widthAt(casing, zoom, 2)).toBeGreaterThan(widthAt(casing, zoom, 4))
      for (const level of [2, 4]) {
        expect(widthAt(casing, zoom, level)).toBeCloseTo(widthAt(line, zoom, level) + BORDER_STYLE.casingExtra)
      }
    }
    // The widths named in BORDER_STYLE, at the zooms they are given for.
    expect(widthAt(line, 4, 2)).toBe(BORDER_STYLE.countryWidth[0])
    expect(widthAt(line, 9, 2)).toBe(BORDER_STYLE.countryWidth[1])
    expect(widthAt(line, 4, 4)).toBe(BORDER_STYLE.provinceWidth[0])
    expect(widthAt(line, 9, 4)).toBe(BORDER_STYLE.provinceWidth[1])
  })
})
