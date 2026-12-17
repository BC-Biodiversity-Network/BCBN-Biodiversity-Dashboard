// What it checks: The area panel gives the area's size and hexagons, lists its
//   species, links to GBIF and downloads the whole list as a CSV.
// Tests: frontend/src/AreaPanel.jsx, frontend/src/gbifLinks.js
// Test data: boxes around Kamloops and Prince George and answers to /api/area,
//   made in this file.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/AreaPanel.test.jsx

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import AreaPanel, { CSV_LINK_ONCE_NOTE, areaSizeText, wholeHexagonsNote } from '../src/AreaPanel'
import { boxShapeOf, readAreaText } from '../src/areaShapes'
import {
  AREA_BC_ONLY_NOTE, AREA_GBIF_NOTE, GBIF_COUNT_NOTE, areaGbifNote, gbifAreaSearchUrl, gbifBoxSearchUrl,
} from '../src/gbifLinks'
import { NO_LIST } from '../src/route'

// A box around Kamloops at resolution 6 (45 hexagons), the same box with a
// box near Prince George, and the genus Turdus.
const KAMLOOPS = { west: -120.6, south: 50.55, east: -120.1, north: 50.8 }
const AREA = { shapes: [boxShapeOf(KAMLOOPS)], res: 6 }
const TWO = { shapes: readAreaText('b:-120.6,50.55,-120.1,50.8;b:-123,53.8,-122.5,54'), res: 6 }
const TURDUS = { rank: 'genus', name: 'Turdus', path: [
  { rank: 'kingdom', name: 'Animalia' }, { rank: 'phylum', name: 'Chordata' }, { rank: 'class', name: 'Aves' },
  { rank: 'order', name: 'Passeriformes' }, { rank: 'family', name: 'Turdidae' }, { rank: 'genus', name: 'Turdus' },
] }

// A pretend answer from /api/area, with fields changed as given.
function answer(fields = {}) {
  return {
    box: KAMLOOPS, res: 6, box_area_km2: 979.4, shape_count: 1, minimum_area_km2: 20.6, hexagon_count: 45,
    year_from: null, year_to: null, years_counted: null, records: 312234, species: 2,
    records_no_year_left_out: 0, records_outside_years: 0, q: null, status: [], sort: 'most_records',
    matching: 2, status_counts: { red: 0, blue: 0, yellow: 1, exotic: 0, none: 1 }, offset: 0, limit: 50,
    english_name_source: 'BC Species and Ecosystems Explorer (BCSEE)',
    results: [
      { specieskey: '59PMB', col_name: 'Turdus migratorius', name_source: 'Catalogue of Life, via GBIF',
        english_name: 'American Robin', statuses: ['Yellow'], records: 5000, gbif_link: 'https://www.gbif.org/x' },
      { specieskey: 'CCCC', col_name: 'Bombus (Pyrobombus) vosnesenskii', name_source: 'Catalogue of Life, via GBIF',
        english_name: null, statuses: [], records: 10, gbif_link: 'https://www.gbif.org/y' },
    ],
    rank: null, sensitive_max_res: null,
    ...fields,
  }
}

// A pretend fetch answering with answerFor(url) (status 200, or the status
// it gives), recording the addresses asked for.
function stubArea(answerFor) {
  const fetchMock = vi.fn(async (url) => {
    const { status = 200, body } = answerFor(url)
    return { ok: status < 300, status, json: async () => body }
  })
  vi.stubGlobal('fetch', fetchMock)
  return () => fetchMock.mock.calls.map(([url]) => url)
}

// The panel with its list options held as the page holds them in the address.
function Controlled({ list: first = NO_LIST, ...props }) {
  const [list, setList] = useState(first)
  return <AreaPanel {...props} list={list} onListChange={setList} />
}

// The panel for AREA with these props.
function show(props = {}) {
  const onClose = vi.fn()
  render(<Controlled area={AREA} cellCount={45} years={null} onClose={onClose} onOpenSpecies={vi.fn()} {...props} />)
  return onClose
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the area panel', () => {
  it('names the area, its size and its hexagons, and says whole hexagons count', async () => {
    stubArea(() => ({ body: answer() }))
    show()
    expect(screen.getByRole('heading', { level: 2 }).textContent).toBe('Species in this area')
    expect(screen.getByText(areaSizeText(AREA, 45))).toBeTruthy()
    expect(areaSizeText(AREA, 45)).toBe('A box of about 979 km² touching 45 hexagons of about 36 km² each.')
    expect(screen.getByText(wholeHexagonsNote(AREA))).toBeTruthy()
    expect(wholeHexagonsNote(AREA)).toBe('It counts the whole of every hexagon the box touches, so the area counted '
      + 'is larger than the box.')
    await screen.findByText('312,234 records of 2 species, all years')
  })

  it('names an area of several shapes by how many there are', async () => {
    stubArea(() => ({ body: answer({ box: null, shape_count: 2, hexagon_count: 77 }) }))
    show({ area: TWO, cellCount: 77 })
    expect(areaSizeText(TWO, 77)).toBe('2 shapes touching 77 hexagons of about 36 km² each.')
    expect(screen.getByText('2 shapes touching 77 hexagons of about 36 km² each.')).toBeTruthy()
    expect(screen.getByText('It counts the whole of every hexagon the shapes touch, so the area counted is larger '
      + 'than the shapes.')).toBeTruthy()
    const link = await screen.findByRole('link', { name: 'See these records on GBIF' })
    expect(link.getAttribute('href')).toBe(gbifAreaSearchUrl({ rings: TWO.shapes.map((shape) => shape.ring) }))
    expect(new URL(link.getAttribute('href')).searchParams.getAll('geometry')).toHaveLength(2)
    expect(screen.getByText(areaGbifNote(2))).toBeTruthy()
    expect(areaGbifNote(2)).toBe('GBIF searches only inside the shapes you drew. Our numbers include every hexagon '
      + 'the shapes touch, so GBIF usually shows fewer records.')
  })

  it('lists the species with the hexagon panel\'s controls, and asks for the area and the page', async () => {
    const urls = stubArea(() => ({ body: answer() }))
    show({ years: { from: 2000, to: null }, list: { q: 'robin', sort: 'english', status: ['yellow'], page: 1 } })
    await screen.findByText('Turdus migratorius')
    expect(screen.getByRole('searchbox')).toBeTruthy()
    expect(screen.getByRole('combobox')).toBeTruthy()
    expect(urls()[0]).toBe('/api/area?offset=0&limit=50&area=b%3A-120.6%2C50.55%2C-120.1%2C50.8&res=6'
      + '&year_from=2000&q=robin&status=yellow&sort=english')
  })

  it('says beside Download CSV when the CSV gives the GBIF link once, and not otherwise', async () => {
    stubArea(() => ({ body: answer({ csv_link_once: true }) }))
    show()
    const link = await screen.findByRole('link', { name: 'Download the species in this area as a CSV file' })
    expect(link.closest('.csv-download').nextElementSibling.textContent).toBe(CSV_LINK_ONCE_NOTE)
    expect(CSV_LINK_ONCE_NOTE).toBe('This area is detailed, so the CSV gives the GBIF link once at the top instead of '
      + 'on every row.')
    cleanup()
    stubArea(() => ({ body: answer({ csv_link_once: false }) }))
    show()
    await screen.findByRole('link', { name: 'Download the species in this area as a CSV file' })
    expect(screen.queryByText(CSV_LINK_ONCE_NOTE)).toBeNull()
  })

  it('downloads the whole list, never one page of it', async () => {
    stubArea(() => ({ body: answer({ offset: 50, matching: 60 }) }))
    show({ list: { q: 'robin', sort: 'english', status: ['yellow'], page: 2 } })
    const link = await screen.findByRole('link', { name: 'Download the species in this area as a CSV file' })
    expect(link.getAttribute('href')).toBe('/api/export/area?area=b%3A-120.6%2C50.55%2C-120.1%2C50.8&res=6'
      + '&q=robin&status=yellow&sort=english')
  })

  it("gives several shapes the size of one hexagon at the area's level, never the shapes' areas", () => {
    // Kamloops (about 979 km²) and Prince George (about 729 km²) at level 6:
    // the hexagons are about 36 km² each, as for one box at that level.
    expect(areaSizeText(TWO, 79)).toBe('2 shapes touching 79 hexagons of about 36 km² each.')
    expect(areaSizeText(AREA, 45)).toMatch(/ hexagons of about 36 km² each\.$/)
    // The size follows the level only: the same shapes at level 4 and 7.
    expect(areaSizeText({ ...TWO, res: 4 }, 61)).toBe('2 shapes touching 61 hexagons of about 1,770 km² each.')
    expect(areaSizeText({ ...TWO, res: 7 }, 400)).toBe('2 shapes touching 400 hexagons of about 5.2 km² each.')
    // Bigger shapes at the same level: the same size per hexagon.
    const bigger = { shapes: readAreaText('b:-121,50,-119,51.5;b:-124,53,-122,54.5'), res: 6 }
    expect(areaSizeText(bigger, 1000)).toBe('2 shapes touching 1,000 hexagons of about 36 km² each.')
  })

  it('asks for every shape of an area of several shapes', async () => {
    const urls = stubArea(() => ({ body: answer({ box: null, shape_count: 2 }) }))
    show({ area: TWO, cellCount: 45 })
    await screen.findByText('Turdus migratorius')
    expect(new URL(urls()[0], 'http://x').searchParams.get('area'))
      .toBe('b:-120.6,50.55,-120.1,50.8;b:-123,53.8,-122.5,54')
  })

  it('links to the box\'s records on GBIF for the years, with the two notes', async () => {
    stubArea(() => ({ body: answer({ years_counted: [2000, 2026] }) }))
    show({ years: { from: 2000, to: null } })
    const link = await screen.findByRole('link', { name: 'See these records on GBIF' })
    expect(link.getAttribute('href')).toBe(gbifBoxSearchUrl({ box: KAMLOOPS, years: [2000, 2026] }))
    expect(link.getAttribute('target')).toBe('_blank')
    expect(screen.getByText(AREA_GBIF_NOTE)).toBeTruthy()
    // Always, right under the link: the area may reach past BC.
    expect(AREA_BC_ONLY_NOTE).toBe("BCBN's data covers BC only; GBIF also shows records outside BC.")
    expect(link.closest('p').nextElementSibling.textContent).toBe(AREA_BC_ONLY_NOTE)
    expect(screen.getByText(GBIF_COUNT_NOTE)).toBeTruthy()
    expect(screen.queryByText(/GBIF shows every species in the box/)).toBeNull()
  })

  it('on a rank map, lists only the rank\'s species and says GBIF shows them all', async () => {
    const urls = stubArea(() => ({ body: answer({ rank: { rank: 'genus', name: 'Turdus', path: TURDUS.path } }) }))
    show({ rank: TURDUS })
    await screen.findByText('Turdus migratorius')
    expect(screen.getByRole('heading', { level: 2 }).textContent).toBe('Genus Turdus in this area')
    expect(urls()[0]).toContain('&rank=genus&kingdom=Animalia&phylum=Chordata&class=Aves&order=Passeriformes'
      + '&family=Turdidae&genus=Turdus')
    expect(screen.getByText('GBIF shows every species in the box, not only this genus.')).toBeTruthy()
  })

  it('says how many records with no date a year range left out', async () => {
    stubArea(() => ({ body: answer({ years_counted: [2000, 2020], records_no_year_left_out: 21 }) }))
    show({ years: { from: 2000, to: 2020 } })
    await screen.findByText('21 records with no date are not counted.')
  })

  it('shows the API\'s own message for a box it refused', async () => {
    stubArea(() => ({ status: 400, body: { detail: 'The box is about 9.9 km², smaller than the minimum of 20.6 km². Draw a larger box.' } }))
    show()
    await screen.findByText('The box is about 9.9 km², smaller than the minimum of 20.6 km². Draw a larger box.')
    expect(screen.queryByRole('link', { name: /CSV/ })).toBeNull()
  })

  it('warns in the console when the API counts other hexagons than the map', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    stubArea(() => ({ body: answer({ hexagon_count: 44 }) }))
    show()
    await screen.findByText('Turdus migratorius')
    await waitFor(() => expect(warn).toHaveBeenCalled())
    expect(warn.mock.calls[0][0]).toContain('the API counted 44 hexagons')
    expect(warn.mock.calls[0][0]).toContain('the map outlines 45')
  })

  it('does not warn when the counts agree', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    stubArea(() => ({ body: answer() }))
    show()
    await screen.findByText('Turdus migratorius')
    expect(warn).not.toHaveBeenCalled()
  })

  it('closes with its x', async () => {
    stubArea(() => ({ body: answer() }))
    const onClose = show()
    fireEvent.click(screen.getByRole('button', { name: 'Close the list of species in this area' }))
    expect(onClose).toHaveBeenCalled()
  })
})

describe("the area panel's species links", () => {
  it("point to the page's address for each species, as built by the page", async () => {
    // The page builds the address with the same function as the address a
    // plain click goes to, here with the reserve layer off and a year range.
    const VIEW = '&year_from=2000&year_to=2010&reserves=off'
    stubArea(() => ({ body: answer() }))
    show({ speciesHref: (key) => `?species=${key}${VIEW}` })
    await screen.findByText('312,234 records of 2 species, all years')
    const links = [...document.querySelectorAll('.hexagon-row a')].map((link) => link.getAttribute('href'))
    expect(links).toEqual([`?species=59PMB${VIEW}`, `?species=CCCC${VIEW}`])
  })

  it('point to the plain species address when the page gives none, as before', async () => {
    stubArea(() => ({ body: answer() }))
    show()
    await screen.findByText('312,234 records of 2 species, all years')
    const links = [...document.querySelectorAll('.hexagon-row a')].map((link) => link.getAttribute('href'))
    expect(links).toEqual(['?species=59PMB', '?species=CCCC'])
  })
})
