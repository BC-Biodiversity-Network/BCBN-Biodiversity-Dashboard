// What it checks: On one species' map, the area panel shows that species'
//   records in the area, counts only the chosen years and links to the same
//   records on GBIF.
// Tests: frontend/src/AreaPanel.jsx (AreaSpeciesPanel),
//   frontend/src/gbifLinks.js
// Test data: a box over southern BC and answers to /api/area?species=, made in
//   this file.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/AreaSpeciesPanel.test.jsx

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import AreaPanel, { AreaSpeciesPanel, areaSizeText, hexagonsWithRecordsText, wholeHexagonsNote } from '../src/AreaPanel'
import { boxShapeOf } from '../src/areaShapes'
import { AREA_BC_ONLY_NOTE, GBIF_COUNT_NOTE, areaGbifNote } from '../src/gbifLinks'

// The area panel on a single species' map: one species in an area, from
// /api/area with species= (App.jsx shows it when an area is open on a
// species' map).

// The box over southern BC from step 1 (49 to 51 N, 125 to 116 W), at
// hexagons of about 7 km (resolution 7), and how many hexagons it touches.
const SOUTH_BC = { shapes: [boxShapeOf({ west: -125, south: 49, east: -116, north: 51 })], res: 7 }
const SOUTH_BC_CELLS = 32271
const ROBIN = { key: '59PMB', name: 'Turdus migratorius' }

// GBIF's search for the robin in the box, as the API gives it.
const GBIF_LINK = 'https://www.gbif.org/occurrence/search?checklistKey=7ddf754f-d193-4cc9-b351-99906754a03b'
  + '&taxonKey=59PMB&geometry=POLYGON%28%28-125.000000+49.000000%2C-116.000000+49.000000%2C-116.000000+51.000000'
  + '%2C-125.000000+51.000000%2C-125.000000+49.000000%29%29&occurrenceStatus=PRESENT'

// The API's answer for the robin in the box, with all years: the real
// totals (596,414 records in 7,300 hexagons, 1861 to 2026, 15 with no
// date), with only a few of its 125 years listed; fields changed as given.
function answer(asked = {}, fields = {}) {
  return {
    box: { west: -125, south: 49, east: -116, north: 51 }, res: 7, box_area_km2: 143050.3, minimum_area_km2: 20.6,
    hexagon_count: SOUTH_BC_CELLS, shape_count: 1, shapes: [], area_gbif_link: 'https://www.gbif.org/x',
    year_from: null, year_to: null, years_counted: null, reserve_names: [],
    species_asked_for: {
      specieskey: '59PMB', requested_key: '59PMB', merged_from: null, col_name: 'Turdus migratorius',
      name_source: 'Catalogue of Life, via GBIF', english_name: 'American Robin', statuses: ['Yellow'],
      records: 596414, hexagons_with_records: 7300,
      records_per_year: [{ year: 1861, records: 1 }, { year: 2000, records: 9000 }, { year: 2026, records: 40000 }],
      first_year: 1861, last_year: 2026, records_no_year: 15, gbif_keys: ['59PMB'], gbif_link: GBIF_LINK,
      ...asked,
    },
    ...fields,
  }
}

// The answer for 2000 to 2026: 571,371 records in 7,140 hexagons, the 15
// with no date and 25,028 from other years left out.
function rangedAnswer(asked = {}, fields = {}) {
  return answer({
    records: 571371, hexagons_with_records: 7140,
    records_per_year: [{ year: 2000, records: 9000 }, { year: 2026, records: 40000 }], first_year: 2000,
    records_no_year_left_out: 15, records_outside_years: 25028, gbif_link: `${GBIF_LINK}&year=2000%2C2026`, ...asked,
  }, { year_from: 2000, year_to: 2026, years_counted: [2000, 2026], ...fields })
}

// A pretend fetch answering every request with body, and the addresses
// asked for.
function stubArea(body) {
  const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => body }))
  vi.stubGlobal('fetch', fetchMock)
  // The panel's Indigenous territories note also asks for the territories
  // (see TerritoryNote.jsx); that request is not about the area, so it is
  // left out here.
  return () => fetchMock.mock.calls.map(([url]) => url).filter((url) => !url.endsWith('/native-land/territories'))
}

// The panel for the robin in the box, with these props, once its answer
// has arrived.
async function show(props = {}) {
  const view = render(<AreaSpeciesPanel area={SOUTH_BC} cellCount={SOUTH_BC_CELLS} years={null} species={ROBIN}
    onClose={vi.fn()} {...props} />)
  await screen.findByText(/in this area, /)
  return view
}

// The panel's text, one line per paragraph or heading, for reading whole.
function lines(container) {
  return [...container.querySelectorAll('h2, p')].map((element) => element.textContent)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the area panel for one species', () => {
  it('asks the API for the species in the area, with the years only when set', async () => {
    // The area text b:-125,49,-116,51, written as a query string writes it.
    const all = stubArea(answer())
    await show()
    expect(all()).toEqual(['/api/area?area=b%3A-125%2C49%2C-116%2C51&res=7&species=59PMB'])
    cleanup()
    const ranged = stubArea(rangedAnswer())
    await show({ years: { from: 2000, to: 2026 } })
    expect(ranged()).toEqual(['/api/area?area=b%3A-125%2C49%2C-116%2C51&res=7&year_from=2000&year_to=2026'
      + '&species=59PMB'])
  })

  it('shows the species in the area with all years, as the hexagon panel shows a species', async () => {
    stubArea(answer())
    const { container } = await show()
    expect(lines(container)).toEqual([
      'Turdus migratorius American Robin in this area',
      'Yellow',
      'A box of about 143,050 km² touching 32,271 hexagons of about 5.2 km² each.',
      'It counts the whole of every hexagon the box touches, so the area counted is larger than the box.',
      "596,414 records in this area, all years, in 7,300 of the area's 32,271 hexagons.",
      'First record 1861, last 2026.',
      'Records per year (hover a year)',
      '15 of these records have no date, so they are not in the chart.',
      'See these 596,414 records on GBIF',
      AREA_BC_ONLY_NOTE,
      areaGbifNote(1, true),
      GBIF_COUNT_NOTE,
      'Name from the Catalogue of Life, via GBIF. Records counted after merging keys, as on the maps.',
    ])
    expect(screen.getByRole('heading', { level: 2 }).querySelector('i').textContent).toBe('Turdus migratorius')
    expect(container.querySelector('.year-bars svg').getAttribute('aria-label'))
      .toMatch(/^Records per year in this area, 1861 to 2026\./)
    expect(areaSizeText(SOUTH_BC, SOUTH_BC_CELLS)).toBe(lines(container)[2])
    expect(wholeHexagonsNote(SOUTH_BC)).toBe(lines(container)[3])
  })

  it('counts only the years of a range, and says the records with no date are not counted', async () => {
    stubArea(rangedAnswer())
    const { container } = await show({ years: { from: 2000, to: 2026 } })
    expect(container.querySelector('.hexagon-totals').textContent)
      .toBe("571,371 records in this area, 2000 to 2026, in 7,140 of the area's 32,271 hexagons.")
    expect(screen.getByText('15 records with no date are not counted.')).toBeTruthy()
    expect(screen.getByText('First record 2000, last 2026.')).toBeTruthy()
  })

  it('links to the same records on GBIF with the link the API gives', async () => {
    stubArea(rangedAnswer())
    await show({ years: { from: 2000, to: 2026 } })
    const link = screen.getByRole('link', { name: 'See these 571,371 records on GBIF' })
    expect(link.getAttribute('href')).toBe(`${GBIF_LINK}&year=2000%2C2026`)
    expect(link.getAttribute('target')).toBe('_blank')
  })

  it('says when the species has no records in the area, and gives no GBIF link', async () => {
    stubArea(rangedAnswer({ records: 0, hexagons_with_records: 0, records_per_year: [], first_year: null,
      last_year: null, records_no_year: 3, records_no_year_left_out: 3, records_outside_years: 12 }))
    render(<AreaSpeciesPanel area={SOUTH_BC} cellCount={SOUTH_BC_CELLS} years={{ from: 2000, to: 2026 }}
      species={ROBIN} onClose={vi.fn()} />)
    const none = await screen.findByText(/^No records of/)
    expect(none.textContent).toBe('No records of Turdus migratorius in this area, 2000 to 2026.')
    expect(screen.getByText('3 records with no date are not counted.')).toBeTruthy()
    expect(screen.queryByRole('link', { name: /on GBIF/ })).toBeNull()
  })

  it('keeps the name and status of a hidden species and says its records are not shown', async () => {
    stubArea(answer({ records: null, hexagons_with_records: null, records_per_year: null, first_year: null,
      last_year: null, records_no_year: null, gbif_keys: null, gbif_link: null }))
    const { container } = render(<AreaSpeciesPanel area={SOUTH_BC} cellCount={SOUTH_BC_CELLS} years={null}
      species={ROBIN} onClose={vi.fn()} />)
    await screen.findByText('Records of this species are not shown for this area.')
    expect(screen.getByRole('heading', { level: 2 }).textContent).toBe('Turdus migratorius American Robin in this area')
    expect(container.querySelector('.status-chip').textContent).toBe('Yellow')
    expect(screen.queryByRole('link', { name: /on GBIF/ })).toBeNull()
    expect(container.querySelector('.year-bars')).toBeNull()
  })

  it('shows the reserve reminder for the reserves the area touches', async () => {
    stubArea(answer({}, { reserve_names: ['Kamloops 1', 'Neskonlith 1'] }))
    await show()
    const reminder = screen.getByRole('region', { name: 'First Nations reserve land' })
    expect(reminder.textContent).toContain('This area includes First Nations reserve land (')
    expect(reminder.textContent).toContain('Kamloops 1')
    expect(reminder.textContent).toContain('Neskonlith 1')
    expect(screen.getByRole('link', { name: 'Indigenous data sovereignty' })).toBeTruthy()
  })

  it('has no CSV download', async () => {
    stubArea(answer())
    const { container } = await show()
    expect(container.querySelector('.csv-download-button')).toBeNull()
    expect(screen.queryByText(/Download/)).toBeNull()
  })

  it('offers "Show all species in this area" only when the page gives it, in place of following the link', async () => {
    stubArea(answer())
    await show()
    expect(screen.queryByRole('link', { name: 'Show all species in this area' })).toBeNull()
    cleanup()
    stubArea(answer())
    const onShowAllSpecies = vi.fn()
    await show({ onShowAllSpecies, showAllHref: '?area=b:-125,49,-116,51' })
    const link = screen.getByRole('link', { name: 'Show all species in this area' })
    expect(link.getAttribute('href')).toBe('?area=b:-125,49,-116,51')
    fireEvent.click(link)
    expect(onShowAllSpecies).toHaveBeenCalledTimes(1)
  })

  it('shows a loading line, not old numbers, while another year range loads', async () => {
    stubArea(answer())
    const { rerender } = await show()
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    rerender(<AreaSpeciesPanel area={SOUTH_BC} cellCount={SOUTH_BC_CELLS} years={{ from: 2000, to: 2026 }}
      species={ROBIN} onClose={vi.fn()} />)
    expect(screen.getByText('Loading this species in this area...')).toBeTruthy()
    expect(screen.queryByText(/596,414/)).toBeNull()
  })

  it('is what the area panel shows when it is given a species', async () => {
    stubArea(answer())
    render(<AreaPanel area={SOUTH_BC} cellCount={SOUTH_BC_CELLS} years={null} species={ROBIN} onClose={vi.fn()} />)
    expect(await screen.findByRole('link', { name: 'See these 596,414 records on GBIF' })).toBeTruthy()
    expect(screen.getByRole('complementary', { name: 'This species in this area' })).toBeTruthy()
  })
})

describe('where the records are in the area', () => {
  it('names the hexagons with records out of the area\'s', () => {
    expect(hexagonsWithRecordsText(7300, 32271)).toBe("in 7,300 of the area's 32,271 hexagons")
    expect(hexagonsWithRecordsText(1, 45)).toBe("in 1 of the area's 45 hexagons")
    expect(hexagonsWithRecordsText(1, 1)).toBe("in the area's one hexagon")
  })
})
