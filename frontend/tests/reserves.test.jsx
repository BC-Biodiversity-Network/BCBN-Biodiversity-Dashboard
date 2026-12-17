// What it checks: The reserve reminder in the panels, the reserve setting in
//   the web address, the Indigenous data page and the footer's reserve credit.
// Tests: frontend/src/reserves.js, HexagonPanel.jsx, AreaPanel.jsx,
//   IndigenousDataPage.jsx, SiteFooter.jsx, route.js
// Test data: made-up reserves and answers to /api/hexes/{cell} and /api/area,
//   in this file.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/reserves.test.jsx

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import AreaPanel from '../src/AreaPanel'
import { boxShapeOf } from '../src/areaShapes'
import HexagonPanel, { ReserveReminder } from '../src/HexagonPanel'
import IndigenousDataPage from '../src/IndigenousDataPage'
import {
  REMINDER_MAX_NAMES, RESERVES_SHOWN_BY_DEFAULT, labelPointOfRing, reminderNamesText, reserveLabelPoints, reserveOutlines,
} from '../src/reserves'
import {
  INDIGENOUS_PAGE_SEARCH, NO_LIST, mapSearch, readReservesShown, readView, withReserves, withYears,
} from '../src/route'
import SiteFooter from '../src/SiteFooter'

// The reserve reminder in the hexagon and area panels, the reserve layer's
// setting in the address, the Indigenous data page, and the footer's credit.
// Every reserve name here is made up.

const CELL = '872800b30ffffff'
const KAMLOOPS = { west: -120.6, south: 50.55, east: -120.1, north: 50.8 }
const AREA = { shapes: [boxShapeOf(KAMLOOPS)], res: 6 }

// Made-up names using the letters the real ones do.
const SEVEN = ['ALPHA 1', 'K’IT TSAḎẔE', 'WǪCHIIGII NANÉɁ', 'Made-up Creek 2', 'GAT TAH KWĄ', 'SIXTH 6', 'SEVENTH 7']

// The words of the reminder before and after the names.
const BEFORE = 'This area includes First Nations reserve land ('
const AFTER = '). Some of these records may have been collected on reserve land. Consider how the data were '
  + 'collected, and follow Indigenous data governance principles such as OCAP and CARE.'

// A pretend /api/hexes/{cell} answer (all species), with reserve_names.
function cellAnswer(names, fields = {}) {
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

// The species asked for on a species map's panel, with records here.
const ASKED = {
  specieskey: '59PMB', requested_key: '59PMB', merged_from: null, col_name: 'Turdus migratorius',
  english_name: 'American Robin', records: 6, records_per_year: [{ year: 2020, records: 6 }], first_year: 2020,
  last_year: 2020, records_no_year: 0, gbif_keys: ['59PMB'],
}

// A pretend /api/area answer, with reserve_names.
function areaAnswer(names) {
  return {
    ...cellAnswer(names), box: KAMLOOPS, res: 6, box_area_km2: 979.4, shape_count: 1, minimum_area_km2: 20.6,
    hexagon_count: 45,
    rank: null,
  }
}

// A pretend fetch answering every request with body.
function stubAnswer(body) {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => body })))
}

// The reminder on the page, or null.
function reminder() {
  return document.querySelector('.reserve-reminder')
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('the names in the reminder', () => {
  it('lists up to 5 names exactly as given, then how many more', () => {
    expect(REMINDER_MAX_NAMES).toBe(5)
    expect(reminderNamesText(['ONE 1'])).toBe('ONE 1')
    expect(reminderNamesText(SEVEN.slice(0, 5))).toBe('ALPHA 1, K’IT TSAḎẔE, WǪCHIIGII NANÉɁ, Made-up Creek 2, GAT TAH KWĄ')
    expect(reminderNamesText(SEVEN.slice(0, 6))).toBe(
      'ALPHA 1, K’IT TSAḎẔE, WǪCHIIGII NANÉɁ, Made-up Creek 2, GAT TAH KWĄ, and 1 more')
    expect(reminderNamesText(SEVEN)).toBe(
      'ALPHA 1, K’IT TSAḎẔE, WǪCHIIGII NANÉɁ, Made-up Creek 2, GAT TAH KWĄ, and 2 more')
    const many = Array.from({ length: 1205 }, (_, index) => `R ${index}`)
    expect(reminderNamesText(many)).toBe('R 0, R 1, R 2, R 3, R 4, and 1,200 more')
  })
})

describe('the reserve reminder', () => {
  it('shows nothing without names', () => {
    for (const names of [[], null, undefined]) {
      render(<ReserveReminder names={names} onOpenPage={vi.fn()} />)
      expect(reminder()).toBeNull()
      cleanup()
    }
  })

  it('has its title, the names, the words, and a link to the Indigenous data page', () => {
    const onOpenPage = vi.fn()
    render(<ReserveReminder names={SEVEN} onOpenPage={onOpenPage} />)
    expect(screen.getByRole('heading', { name: 'First Nations reserve land' })).toBeTruthy()
    expect(reminder().querySelector('p').textContent).toBe(
      `${BEFORE}ALPHA 1, K’IT TSAḎẔE, WǪCHIIGII NANÉɁ, Made-up Creek 2, GAT TAH KWĄ, and 2 more${AFTER}`)
    const link = screen.getByRole('link', { name: 'Indigenous data sovereignty' })
    expect(link.getAttribute('href')).toBe(INDIGENOUS_PAGE_SEARCH)
    fireEvent.click(link)
    expect(onOpenPage).toHaveBeenCalledTimes(1)
    // Not a pop-up or an alert.
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})

describe('the reminder in the panels', () => {
  it('shows under the all-species list when the hexagon touches a reserve, and opens the page', async () => {
    stubAnswer(cellAnswer(['ALPHA 1', 'Made-up Creek 2']))
    const onOpenIndigenousPage = vi.fn()
    const { container } = render(<HexagonPanel cell={CELL} years={null} species={null} list={NO_LIST}
      onClose={vi.fn()} onOpenSpecies={vi.fn()} onOpenIndigenousPage={onOpenIndigenousPage} />)
    await screen.findByText('Turdus migratorius')
    expect(reminder().textContent).toContain(`${BEFORE}ALPHA 1, Made-up Creek 2${AFTER}`)
    // Under the list.
    const list = container.querySelector('.hexagon-species')
    expect(list.compareDocumentPosition(reminder()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    fireEvent.click(screen.getByRole('link', { name: 'Indigenous data sovereignty' }))
    expect(onOpenIndigenousPage).toHaveBeenCalledTimes(1)
  })

  it('does not show when the hexagon touches no reserve', async () => {
    stubAnswer(cellAnswer([]))
    render(<HexagonPanel cell={CELL} years={null} species={null} list={NO_LIST} onClose={vi.fn()}
      onOpenSpecies={vi.fn()} />)
    await screen.findByText('Turdus migratorius')
    expect(reminder()).toBeNull()
  })

  it('shows on a species map\'s panel, about one species', async () => {
    stubAnswer(cellAnswer(['ALPHA 1'], { species_asked_for: ASKED }))
    render(<HexagonPanel cell={CELL} years={null} species={{ key: '59PMB', name: 'Turdus migratorius', id: 1 }}
      onClose={vi.fn()} onOpenSpecies={vi.fn()} />)
    await screen.findByText(/records? in this/)
    expect(reminder().textContent).toContain(`${BEFORE}ALPHA 1${AFTER}`)
  })

  it('does not show on a species map\'s panel without a reserve', async () => {
    stubAnswer(cellAnswer([], { species_asked_for: ASKED }))
    render(<HexagonPanel cell={CELL} years={null} species={{ key: '59PMB', name: 'Turdus migratorius', id: 1 }}
      onClose={vi.fn()} onOpenSpecies={vi.fn()} />)
    await screen.findByText(/records? in this/)
    expect(reminder()).toBeNull()
  })

  it('shows under the area panel\'s list with every reserve any hexagon touches, shortened', async () => {
    stubAnswer(areaAnswer(SEVEN))
    const { container } = render(<AreaPanel area={AREA} cellCount={45} years={null} list={NO_LIST}
      onListChange={vi.fn()} onClose={vi.fn()} onOpenSpecies={vi.fn()} />)
    await screen.findByText('Turdus migratorius')
    expect(reminder().textContent).toContain('GAT TAH KWĄ, and 2 more)')
    const list = container.querySelector('.hexagon-species')
    expect(list.compareDocumentPosition(reminder()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('does not show in the area panel without a reserve', async () => {
    stubAnswer(areaAnswer([]))
    render(<AreaPanel area={AREA} cellCount={45} years={null} list={NO_LIST} onListChange={vi.fn()}
      onClose={vi.fn()} onOpenSpecies={vi.fn()} />)
    await screen.findByText('Turdus migratorius')
    expect(reminder()).toBeNull()
  })
})

describe('the reserve layer\'s setting in the address', () => {
  it('is on by default, from one constant, and reads reserves=off and reserves=on', () => {
    expect(RESERVES_SHOWN_BY_DEFAULT).toBe(true)
    expect(readReservesShown('')).toBe(true)
    expect(readReservesShown('?reserves=off')).toBe(false)
    expect(readReservesShown('?cell=872800b30ffffff&reserves=on')).toBe(true)
    expect(readReservesShown('?reserves=maybe')).toBe(true)
  })

  it('is only written when it is not the default, and kept by every map address', () => {
    expect(mapSearch({ reservesShown: true })).toBe('?view=map')
    expect(mapSearch({ reservesShown: false })).toBe('?reserves=off')
    expect(mapSearch({ cell: CELL, years: { from: 2000, to: null }, reservesShown: false }))
      .toBe(`?cell=${CELL}&year_from=2000&reserves=off`)
  })

  it('is switched in place, keeping everything else, and survives a change of years', () => {
    const search = `?species=59PMB&cell=${CELL}&year_from=2000`
    const off = withReserves(search, false)
    expect(off).toBe(`?species=59PMB&cell=${CELL}&year_from=2000&reserves=off`)
    expect(withReserves(off, true)).toBe(search)
    expect(withYears(off, null)).toBe(`?species=59PMB&cell=${CELL}&reserves=off`)
    expect(withReserves('?area=-120.6,50.55,-120.1,50.8&area_res=6', false))
      .toBe('?area=-120.6,50.55,-120.1,50.8&area_res=6&reserves=off')
  })
})

describe('the Indigenous data page', () => {
  it('has its own address, its heading and the three paragraphs word for word, with no draft line', () => {
    expect(readView(INDIGENOUS_PAGE_SEARCH)).toBe('indigenous')
    // An unknown view opens the home page (it opened the species map
    // before the home page existed, Dec 15, 2026).
    expect(readView('?view=other')).toBe('home')
    const { container } = render(<IndigenousDataPage />)
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Indigenous data on this site')
    // Only Evan's three paragraphs: the line saying the page was a draft
    // was taken out on Dec 15, 2026, at Evan's request.
    const paragraphs = [...container.querySelectorAll('p')]
    expect(paragraphs.map((p) => p.textContent)).toEqual([
      'The entirety of British Columbia is on the traditional, ancestral, and unceded territory of the First '
        + 'Nations and Métis peoples. Therefore, all data, including biodiversity data, collected in British '
        + 'Columbia concerns Indigenous peoples. With this in mind, we as the BC Biodiversity Network respect '
        + 'Indigenous data sovereignty. Here, we display First Nations Reserves, which do not represent the '
        + 'entirety of the traditional, ancestral, and unceded territories for any individual Nation, using data '
        + 'from the Government of Canada. If using the information from the dashboard on Indigenous lands for '
        + 'research purposes, we recommend reaching out to co-located nations to obtain consent or form research '
        + 'partnerships.',
      'More information on traditional territories can be found at https://native-land.ca/maps/native-land. The '
        + 'Native Land map does not represent or intend to represent official or legal boundaries of any '
        + 'Indigenous nations.',
      'If you have questions or concerns about the data displayed here, please reach out to '
        + 'bcbn@biodiversity.ubc.ca.',
    ])
    expect(paragraphs.every((p) => p.className === '')).toBe(true)
    expect(container.textContent).not.toContain('draft')
  })

  it('links the Native Land map in a new tab, as the footer does, and the email address with mailto:', () => {
    render(<IndigenousDataPage />)
    const nativeLand = screen.getByRole('link', { name: 'https://native-land.ca/maps/native-land' })
    expect(nativeLand.getAttribute('href')).toBe('https://native-land.ca/maps/native-land')
    expect(nativeLand.getAttribute('target')).toBe('_blank')
    expect(nativeLand.getAttribute('rel')).toBe('noreferrer')
    const email = screen.getByRole('link', { name: 'bcbn@biodiversity.ubc.ca' })
    expect(email.getAttribute('href')).toBe('mailto:bcbn@biodiversity.ubc.ca')
    expect(email.getAttribute('target')).toBeNull()
    expect(screen.getAllByRole('link')).toHaveLength(2)
  })
})

describe('the footer\'s reserve credit', () => {
  it('names the source, says it is simplified and not for boundaries, and carries the licence statement', () => {
    render(<SiteFooter />)
    // The credit sits in the folded "About this data" text: open it first,
    // as a visitor would.
    fireEvent.click(screen.getByText('About this data'))
    const details = screen.getByRole('contentinfo').querySelector('details')
    expect(details.open).toBe(true)
    expect(details.textContent).toContain(
      'First Nations reserve outlines: Aboriginal Lands of Canada Legislative Boundaries, Natural Resources Canada, '
      + 'simplified '
      + 'for display; not to be used for defining boundaries. Contains information licensed under the Open '
      + 'Government Licence – Canada.')
    expect(screen.getByRole('link', { name: 'Aboriginal Lands of Canada Legislative Boundaries' }).href).toBe(
      'https://open.canada.ca/data/en/dataset/522b07b9-78e2-4819-b736-ad9208eb1067')
    expect(screen.getByRole('link', { name: 'Open Government Licence – Canada' }).href).toBe(
      'https://open.canada.ca/en/open-government-licence-canada')
  })
})

describe('the outlines from the API answer', () => {
  it('are the answer\'s when available, else none', () => {
    const outlines = { type: 'FeatureCollection', features: [{ type: 'Feature' }] }
    expect(reserveOutlines({ available: true, outlines })).toBe(outlines)
    expect(reserveOutlines({ available: false, outlines: null }).features).toEqual([])
    expect(reserveOutlines(null).features).toEqual([])
  })
})

describe('the label points', () => {
  it('put one name per reserve, inside its largest part', () => {
    const small = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
    const big = [[10, 10], [14, 10], [14, 14], [10, 14], [10, 10]]
    const points = reserveLabelPoints({ type: 'FeatureCollection', features: [
      { type: 'Feature', properties: { alcode: '1', name: 'TWO PARTS 1' },
        geometry: { type: 'MultiPolygon', coordinates: [[small], [big]] } },
      { type: 'Feature', properties: { alcode: '2', name: 'ONE PART 2' },
        geometry: { type: 'Polygon', coordinates: [small] } },
    ] })
    expect(points.features.map((feature) => feature.properties)).toEqual([{ name: 'TWO PARTS 1' }, { name: 'ONE PART 2' }])
    expect(points.features[0].geometry.coordinates).toEqual([12, 12])
    expect(points.features[1].geometry.coordinates).toEqual([0.5, 0.5])
  })

  it('keep the name on a bent shape whose centre is outside it', () => {
    // A U shape: its centroid falls in the gap between the arms.
    const u = [[0, 0], [3, 0], [3, 3], [2, 3], [2, 1], [1, 1], [1, 3], [0, 3], [0, 0]]
    const [lng, lat] = labelPointOfRing(u)
    const insideLeftArm = lng > 0 && lng < 1
    const insideRightArm = lng > 2 && lng < 3
    const insideBase = lat < 1
    expect(insideLeftArm || insideRightArm || insideBase).toBe(true)
  })
})

