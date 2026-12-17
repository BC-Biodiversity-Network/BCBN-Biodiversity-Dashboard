// What it checks: The species card shows the name, classification, photo, BC
//   and federal statuses, records and datasets correctly, with working links.
// Tests: frontend/src/SpeciesCard.jsx, frontend/src/gbifLinks.js
// Test data: made-up answers to /api/species/{key} and /api/meta in this file,
//   and the real BC polygon file frontend/src/geo/bc_boundary_gbif.wkt.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/SpeciesCard.test.jsx

import { readFileSync } from 'node:fs'

import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { gbifBcSearchUrl } from '../src/gbifLinks'
import SpeciesCard, {
  FEDERAL_NOTE, bcseeEntryKey, entryScope, exportDateWords, federalLines, noDateSentence, scopeSummary,
} from '../src/SpeciesCard'

// The BC polygon file the species card's GBIF link must carry unchanged
// (read from frontend/, where the tests run).
const BC_FILE = readFileSync('src/geo/bc_boundary_gbif.wkt', 'utf8')

const BCSEE = 'BC Species and Ecosystems Explorer (BCSEE)'
const SOURCE = { status_source: BCSEE, status_source_date: '2026-05-05', status_pulled_on: '2026-09-26' }

const META = {
  gbif_download: {
    download_key: '0009771-260928105237408', doi: '10.15468/dl.ge9ypx',
    doi_url: 'https://doi.org/10.15468/dl.ge9ypx', date: '2026-10-04T06:24:04Z',
  },
}

// One BCSEE entry as the API sends it. level is BCSEE's own level for it.
// codes are its BCSEE element codes. Real codes are different for every
// entry, so two entries on one card that share a name and a status (the
// caribou populations below) must each be given their own.
function entry(status, label, common,
  { level = 'Species', speciesLevel = level === 'Species', codes = [`${label}-${status}`] } = {}) {
  return {
    status, scientific_label: label, scientific_label_source: 'GBIF', common_label: common,
    classification_level: level, is_species_level: speciesLevel, is_gbif_synonym: false,
    element_codes: codes, ...SOURCE,
  }
}

// A BCSEE block as the API sends it.
function bcsee(state, entries, { separate = false } = {}) {
  return {
    state, ...SOURCE, has_separate_bcsee_species: separate, entries,
    statuses: entries.map((e) => e.status).filter((s) => ['Red', 'Blue', 'Yellow', 'Exotic'].includes(s)),
  }
}

// A species card in the shape the API sends, based on the robin; a test
// changes only the parts it is about.
function makeCard(overrides = {}) {
  return {
    specieskey: '59PMB',
    requested_key: '59PMB',
    merged_from: null,
    name: {
      col_name: 'Turdus migratorius', col_authorship: 'Linnaeus, 1766',
      scientificname: 'Turdus migratorius Linnaeus, 1766',
      name_source: 'Catalogue of Life, via GBIF', col_release: 'COL26.6 XR (ChecklistBank 315557)',
    },
    english_name: 'American Robin',
    english_name_source: BCSEE,
    taxonomy: { kingdom: 'Animalia', phylum: 'Chordata', class: 'Aves', order: 'Passeriformes',
                family: 'Turdidae', genus: 'Turdus' },
    records: { record_count: 964801, records_no_year: 18, first_year: 1861, last_year: 2026,
               n_datasets: 41, merged_keys: [], merged_record_count: 0 },
    extent: { min_lat: 48.265765, max_lat: 60.002457, min_lon: -137.8949, max_lon: -114.057976 },
    image: {
      url: 'https://inaturalist-open-data.s3.amazonaws.com/photos/736813177/medium.jpg',
      page_url: 'https://www.inaturalist.org/photos/736813177', creator: 'anidamk',
      rightsholder: 'anidamk', license_code: 'CC0_1_0', license_label: 'CC0 1.0',
      license_url: 'https://creativecommons.org/publicdomain/zero/1.0/', no_derivatives: false,
    },
    top_datasets: [
      { datasetkey: 'd-ebird', title: 'EOD – eBird Observation Dataset', records: 940502 },
      { datasetkey: 'd-inat', title: 'iNaturalist Research-grade Observations', records: 20119 },
    ],
    bcsee: bcsee('listed', [entry('Yellow', 'Turdus migratorius', 'American Robin')]),
    ...overrides,
  }
}

// Replaces fetch with one that answers every card request with this card.
function stubCard(card) {
  const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => card }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

// Shows the card for key and waits until it has loaded; returns the card
// element and the close function given to it.
async function showCard(card, { key = card.specieskey, meta = META, onOpenRank = vi.fn() } = {}) {
  stubCard(card)
  const onClose = vi.fn()
  render(<SpeciesCard requestedKey={key} meta={meta} onClose={onClose} onOpenRank={onOpenRank} />)
  await screen.findByRole('heading', { level: 2 })
  return { panel: screen.getByRole('complementary'), onClose }
}

// The BCSEE section and the Sources section of the card.
function bcseeSection() {
  return screen.getByRole('region', { name: 'BC conservation status' })
}
function sourcesText() {
  return screen.getByRole('region', { name: 'Sources' }).textContent
}

// The text of each BCSEE entry on the card, in order.
function entryTexts(panel) {
  return [...panel.querySelectorAll('.bcsee-entry')].map((li) => li.textContent)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the top of the card', () => {
  it('shows the name in italics exactly as stored, and the authorship as stored', async () => {
    const { panel } = await showCard(makeCard({
      name: { ...makeCard().name, col_name: 'Culex (Culex) pipiens', col_authorship: 'Linnaeus, 1758' },
    }))
    const title = panel.querySelector('.card-title h2')
    expect(title.querySelector('.scientific-name').textContent).toBe('Culex (Culex) pipiens')
    expect(title.querySelector('.card-authorship').textContent).toBe(' Linnaeus, 1758')
  })

  it('puts the classification right under the name, then the common name from BCSEE', async () => {
    const { panel } = await showCard(makeCard())
    const header = panel.querySelector('.card-title')
    const parts = [...header.children].map((el) => el.className || el.tagName)
    expect(parts).toEqual(['H2', 'card-taxonomy', 'card-common-name'])
    expect(header.querySelector('.card-taxonomy').textContent)
      .toBe('Animalia › Chordata › Aves › Passeriformes › Turdidae › Turdus')
    expect(header.querySelector('.card-common-name').textContent).toBe('American RobinCommon name from BCSEE')
  })

  it('links each classification name to its rank, named on hover, opening it in place of following the link',
    async () => {
      const onOpenRank = vi.fn()
      await showCard(makeCard(), { onOpenRank })
      const aves = screen.getByRole('link', { name: 'Class Aves' })
      expect(aves.getAttribute('title')).toBe('Class Aves')
      expect(aves.getAttribute('href')).toBe('?rank=class&kingdom=Animalia&phylum=Chordata&class=Aves')
      const turdus = screen.getByRole('link', { name: 'Genus Turdus' })
      expect(turdus.querySelector('i').textContent).toBe('Turdus')
      fireEvent.click(aves)
      expect(onOpenRank).toHaveBeenCalledWith({ rank: 'class', name: 'Aves', path: [
        { rank: 'kingdom', name: 'Animalia' }, { rank: 'phylum', name: 'Chordata' }, { rank: 'class', name: 'Aves' },
      ] })
    })

  it('shows a rank GBIF leaves out as such, not as a link, and keeps it in the path of the ranks below', async () => {
    const onOpenRank = vi.fn()
    const { panel } = await showCard(makeCard({ taxonomy: { kingdom: 'Animalia', phylum: 'Arthropoda',
      class: 'Insecta', order: null, family: 'Apidae', genus: null } }), { onOpenRank })
    const line = panel.querySelector('.card-taxonomy')
    expect(line.textContent).toBe('Animalia › Arthropoda › Insecta › no order › Apidae › no genus')
    expect([...line.querySelectorAll('.rank-missing')].map((el) => el.textContent)).toEqual(['no order', 'no genus'])
    expect(line.querySelectorAll('a')).toHaveLength(4)
    const apidae = screen.getByRole('link', { name: 'Family Apidae' })
    expect(apidae.getAttribute('href')).toBe('?rank=family&kingdom=Animalia&phylum=Arthropoda&class=Insecta'
      + '&family=Apidae')
    fireEvent.click(apidae)
    expect(onOpenRank.mock.calls[0][0].path[3]).toEqual({ rank: 'order', name: null })
  })

  it('says "common name", never "English name", and no source lines in the card body', async () => {
    const { panel } = await showCard(makeCard())
    expect(panel.textContent).not.toMatch(/English name/)
    expect(panel.textContent).not.toContain('BCBN does not set')
    expect(panel.querySelector('.card-title').textContent).not.toContain('Catalogue of Life')
    expect(bcseeSection().textContent).not.toContain('Source:')
  })

  it('the "?" explains the authorship on hover, with the keyboard and on a tap', async () => {
    await showCard(makeCard())
    const help = screen.getByRole('button', { name: 'What is the authorship?' })
    expect(screen.queryByRole('tooltip')).toBeNull()
    fireEvent.mouseEnter(help.parentElement)
    expect(screen.getByRole('tooltip')).toBeTruthy()
    fireEvent.mouseLeave(help.parentElement)
    expect(screen.queryByRole('tooltip')).toBeNull()
    fireEvent.click(help)
    expect(screen.getByRole('tooltip')).toBeTruthy()
    fireEvent.keyDown(help, { key: 'Escape' })
    expect(screen.queryByRole('tooltip')).toBeNull()
    act(() => help.focus())
    expect(screen.getByRole('tooltip')).toBeTruthy()
  })

  // Opens the authorship "?" on a card with this name and authorship, and
  // returns the tip.
  async function authorshipTip(colName, colAuthorship) {
    await showCard(makeCard({ name: { ...makeCard().name, col_name: colName, col_authorship: colAuthorship } }))
    fireEvent.click(screen.getByRole('button', { name: 'What is the authorship?' }))
    return screen.getByRole('tooltip')
  }

  const FIRST_SENTENCE_END = ': who first named this species and, if a year is shown, the year they named it.'
  const PARENTHESES_SENTENCE = 'Parentheses around the authorship, as in “(Linnaeus, 1766)”, mean the species was '
    + 'first described under a different name, usually in a different genus, and later given its current name.'

  it('names the authorship and the scientific name, with no note on parentheses when there are none', async () => {
    const tip = await authorshipTip('Turdus migratorius', 'Linnaeus, 1766')
    expect(tip.textContent).toBe(
      `“Linnaeus, 1766” is the authorship of the scientific name Turdus migratorius${FIRST_SENTENCE_END}`)
    expect(tip.querySelector('i').textContent).toBe('Turdus migratorius')
    expect(tip.textContent).not.toContain('Parentheses')
    expect(tip.textContent).not.toContain('abbreviated')
  })

  it('adds the note on parentheses when the authorship has them', async () => {
    const tip = await authorshipTip('Setophaga petechia', '(Linnaeus, 1766)')
    expect(tip.textContent).toBe(
      `“(Linnaeus, 1766)” is the authorship of the scientific name Setophaga petechia${FIRST_SENTENCE_END}`
      + PARENTHESES_SENTENCE)
    expect(tip.querySelector('.tip-paragraph').textContent).toBe(PARENTHESES_SENTENCE)
  })

  it('shows a plant authorship exactly as stored, with the note on parentheses', async () => {
    const tip = await authorshipTip('Acmispon parviflorus', '(Benth.) D.D.Sokoloff')
    expect(tip.textContent).toContain(
      '“(Benth.) D.D.Sokoloff” is the authorship of the scientific name Acmispon parviflorus:')
    expect(tip.querySelector('i').textContent).toBe('Acmispon parviflorus')
    expect(tip.querySelector('.tip-paragraph').textContent).toBe(PARENTHESES_SENTENCE)
    expect(tip.textContent).not.toContain('abbreviated')
  })

  it('shows no "?" and no authorship when the card has none', async () => {
    const { panel } = await showCard(makeCard({ name: { ...makeCard().name, col_authorship: '' } }))
    expect(screen.queryByRole('button', { name: 'What is the authorship?' })).toBeNull()
    expect(panel.querySelector('.card-authorship')).toBeNull()
    expect(panel.querySelector('.scientific-name').textContent).toBe('Turdus migratorius')
  })

  it('does not show the extent box coordinates', async () => {
    const { panel } = await showCard(makeCard())
    expect(panel.textContent).not.toMatch(/48\.26|60\.00|137\.89|114\.05/)
  })
})

describe('the photo', () => {
  it('shows the photo whole, with creator, licence link and a link to the original', async () => {
    const { panel } = await showCard(makeCard())
    const img = screen.getByRole('img', { name: 'Photo of Turdus migratorius' })
    expect(img.getAttribute('src')).toContain('/medium.jpg')
    expect(img.className).toContain('whole-image')
    expect(panel.querySelector('.card-credit').textContent).toBe('Photo: anidamk · CC0 1.0 · View original')
    expect(screen.getByRole('link', { name: 'CC0 1.0' }).href)
      .toBe('https://creativecommons.org/publicdomain/zero/1.0/')
    expect(screen.getByRole('link', { name: 'View original' }).href)
      .toBe('https://www.inaturalist.org/photos/736813177')
  })

  it('never crops an ND photo, and shows the copyright holder for a CC BY licence', async () => {
    await showCard(makeCard({ image: { ...makeCard().image, license_label: 'CC BY-ND 4.0',
      license_code: 'CC_BY_ND_4_0', license_url: 'https://creativecommons.org/licenses/by-nd/4.0/',
      no_derivatives: true, creator: 'Andrea Benville', rightsholder: 'Andrea Benville' } }))
    const img = screen.getByRole('img')
    expect(img.className).toContain('whole-image')
    expect(img.className).toContain('no-derivatives')
    expect(screen.getByRole('figure').textContent).toContain(
      'Photo: Andrea Benville · © Andrea Benville · CC BY-ND 4.0 · View original')
  })

  it('shows a short note, not a broken image, when there is no photo', async () => {
    const { panel } = await showCard(makeCard({ image: null }))
    expect(screen.queryByRole('img')).toBeNull()
    expect(panel.textContent).toContain('No fully credited photo available.')
  })

  it('replaces a photo that fails to load with a note and the link to the original', async () => {
    await showCard(makeCard())
    fireEvent.error(screen.getByRole('img'))
    expect(screen.queryByRole('img')).toBeNull()
    expect(screen.getByRole('link', { name: 'See the original' }).href)
      .toBe('https://www.inaturalist.org/photos/736813177')
  })
})

describe('what each BCSEE status applies to', () => {
  it('one whole-species entry: said once in the heading, nothing under the entry', async () => {
    const { panel } = await showCard(makeCard())
    expect(within(bcseeSection()).getByRole('heading').textContent)
      .toBe('BC conservation status (applies to the whole species)')
    expect(entryTexts(panel)).toEqual(['BCSEE: YellowTurdus migratorius (common name: American Robin)'])
    expect(panel.querySelector('.bcsee-scope')).toBeNull()
  })

  it('separate BCSEE species: one sentence at the top, nothing under each entry, no common name under the title', async () => {
    const card = makeCard({
      specieskey: '66H6W', english_name: null, english_name_source: null,
      name: { ...makeCard().name, col_name: 'Amsinckia menziesii', col_authorship: '(Lehm.) A.Nelson & J.F.Macbr.' },
      bcsee: bcsee('listed', [
        entry('Yellow', 'Amsinckia menziesii', 'small-flowered fiddleneck', { speciesLevel: false }),
        entry('Unknown', 'Amsinckia intermedia', 'common fiddleneck', { speciesLevel: false }),
      ], { separate: true }),
    })
    const { panel } = await showCard(card)
    expect(panel.querySelector('.card-common-name')).toBeNull()
    expect(within(bcseeSection()).getByRole('heading').textContent).toBe('BC conservation status')
    expect(bcseeSection().querySelector('.bcsee-summary').textContent).toBe(
      'This card follows the Catalogue of Life, which treats these as one species. ' +
      'BCSEE lists them as 2 separate species, each with its own status:')
    expect(entryTexts(panel)).toEqual([
      'BCSEE: YellowAmsinckia menziesii (common name: small-flowered fiddleneck)',
      'BCSEE: UnknownAmsinckia intermedia (common name: common fiddleneck)',
    ])
    expect(panel.querySelector('.bcsee-scope')).toBeNull()
  })

  it('mixed scopes: a short line under each entry', async () => {
    const card = makeCard({
      bcsee: bcsee('listed', [
        entry('Yellow', 'Aegolius acadicus', 'Northern Saw-whet Owl'),
        entry('Blue', 'Aegolius acadicus brooksi', 'Northern Saw-whet Owl, brooksi subspecies',
          { level: 'Subspecies' }),
      ]),
    })
    const { panel } = await showCard(card)
    expect(within(bcseeSection()).getByRole('heading').textContent).toBe('BC conservation status')
    const scopes = [...panel.querySelectorAll('.bcsee-scope')].map((el) => el.textContent)
    expect(scopes).toEqual([
      'Applies to the whole species.',
      'Applies to subspecies Aegolius acadicus brooksi only.',
    ])
  })

  it('only entries below the species: said once at the top, with their level', () => {
    const entries = [
      entry('Red', 'Acipenser transmontanus pop. 1', 'White Sturgeon (Upper Kootenay River Population)', { level: 'Population' }),
      entry('Red', 'Acipenser transmontanus pop. 2', 'White Sturgeon (Upper Columbia River Population)', { level: 'Population' }),
    ]
    expect(scopeSummary(entries, false)).toEqual({
      heading: 'BC conservation status',
      intro: 'BCSEE has no entry for the species as a whole, only for these populations:',
      perEntry: false,
    })
  })

  it('separate species and subspecies on one card: both counted at the top, a line under each', () => {
    const entries = [
      entry('Yellow', 'Arceuthobium laricis', 'larch dwarf mistletoe', { speciesLevel: false }),
      entry('Unknown', 'Arceuthobium campylopodum', 'western dwarf mistletoe', { speciesLevel: false }),
      entry('Blue', 'Arceuthobium tsugense ssp. mertensianae', '', { level: 'Subspecies' }),
      entry('Yellow', 'Arceuthobium tsugense ssp. contortae', '', { level: 'Subspecies' }),
    ]
    expect(scopeSummary(entries, true)).toEqual({
      heading: 'BC conservation status',
      intro: 'This card follows the Catalogue of Life, which treats these as one species. ' +
        'BCSEE lists them as 2 separate species and 2 subspecies, each with its own status:',
      perEntry: true,
    })
  })

  it('a separate BCSEE species and a subspecies on one card are told apart by BCSEE level', () => {
    expect(entryScope(entry('Yellow', 'Arceuthobium laricis', ''), true)).toBe('separate')
    expect(entryScope(entry('Blue', 'Arceuthobium tsugense ssp. mertensianae', '', { level: 'Subspecies' }), true))
      .toBe('part')
    // A card from an older file without the level falls back on is_species_level.
    const old = { ...entry('Yellow', 'Turdus migratorius', ''), classification_level: undefined }
    expect(entryScope(old, false)).toBe('whole')
  })

  it('lists entries without a status under a listed species, each with its own BCSEE value', async () => {
    const card = makeCard()
    card.bcsee.entries.push(entry('Not Reviewed', 'Turdus migratorius caurinus', '', { level: 'Subspecies' }))
    const { panel } = await showCard(card)
    const chips = [...panel.querySelectorAll('.status-chip')]
    expect(chips.map((chip) => chip.textContent)).toEqual(['BCSEE: Yellow', 'BCSEE: Not Reviewed'])
    expect(chips[1].className).toContain('status-none')
    expect(entryTexts(panel)[1]).toBe(
      'BCSEE: Not ReviewedTurdus migratorius caurinusApplies to subspecies Turdus migratorius caurinus only.')
  })
})

// One BCSEE entry with federal fields, as the API sends them (null where
// BCSEE's cell is empty).
function federalEntry(status, label, common, federal, options) {
  return {
    ...entry(status, label, common, options),
    cosewic: null, cosewic_date: null, sara_schedule: null, sara_status: null, sara_date: null,
    ...federal,
  }
}

// The federal status lines under each entry, in order, one list per entry.
function federalTexts(panel) {
  return [...panel.querySelectorAll('.bcsee-entry')].map(
    (li) => [...li.querySelectorAll('.bcsee-federal')].map((el) => el.textContent))
}

// The caribou card's BCSEE entries as the API sends them (real values,
// apart from the element codes, which are made up here but, as in BCSEE,
// different for each population).
function caribou() {
  const population = (status, name, federal) =>
    federalEntry(status, 'Rangifer tarandus', `Caribou (${name} Population)`, federal,
      { level: 'Population', codes: [`caribou-${name}`] })
  return makeCard({
    specieskey: '4RF6J', english_name: 'Caribou',
    bcsee: bcsee('listed', [
      federalEntry('No Status', 'Rangifer tarandus', 'Caribou', {}),
      population('Red', 'Southern Mountain', { cosewic: 'Endangered', cosewic_date: '2014-05-01',
        sara_schedule: '1', sara_status: 'Threatened', sara_date: '2003-06-01' }),
      population('Red', 'Central Mountain', { cosewic: 'Endangered', cosewic_date: '2014-12-01' }),
    ]),
  })
}

describe('federal status (COSEWIC, SARA) on each BCSEE entry', () => {
  it('shows COSEWIC and SARA under an entry with both, COSEWIC only under one without SARA, and nothing under one with neither', async () => {
    const { panel } = await showCard(caribou())
    expect(federalTexts(panel)).toEqual([
      [],
      ['COSEWIC: Endangered (2014)', 'SARA Schedule 1: Threatened (2003)'],
      ['COSEWIC: Endangered (2014)'],
    ])
  })

  it('puts the federal lines under the entry’s BC status and names, before the scope line', async () => {
    const { panel } = await showCard(caribou())
    expect(entryTexts(panel)[1]).toBe(
      'BCSEE: RedRangifer tarandus (common name: Caribou (Southern Mountain Population))' +
      'COSEWIC: Endangered (2014)SARA Schedule 1: Threatened (2003)' +
      'Applies to population Rangifer tarandus only.')
  })

  it('writes Schedule 3 with no SARA status as "SARA Schedule 3 (year)"', async () => {
    const { panel } = await showCard(makeCard({
      bcsee: bcsee('listed', [federalEntry('Yellow', 'Epipactis gigantea', 'Giant Helleborine', {
        cosewic: 'Not at Risk', cosewic_date: '1998-05-01', sara_schedule: '3', sara_date: '2005-01-01' })]),
    }))
    expect(federalTexts(panel)).toEqual([['COSEWIC: Not at Risk (1998)', 'SARA Schedule 3 (2005)']])
  })

  it('shows a combined COSEWIC value word for word', async () => {
    const { panel } = await showCard(makeCard({
      bcsee: bcsee('in_bcsee_no_status', [federalEntry('No Status', 'Acipenser transmontanus',
        'White Sturgeon', { cosewic: 'Endangered / Threatened', cosewic_date: '2012-11-01' })]),
    }))
    expect(federalTexts(panel)).toEqual([['COSEWIC: Endangered / Threatened (2012)']])
  })

  it('adds the federal note once, with the export date, when an entry has a federal value', async () => {
    const { panel } = await showCard(caribou())
    const notes = [...panel.querySelectorAll('.bcsee-federal-note')]
    expect(notes).toHaveLength(1)
    expect(notes[0].textContent).toBe(
      'Federal statuses as recorded in BCSEE (export of May 5, 2026). COSEWIC assesses species at ' +
      'risk in Canada; SARA Schedule 1 is the legal list under the Species at Risk Act. For the ' +
      'current federal listing, see the Species at Risk Public Registry.')
    expect(notes[0].querySelector('a')).toBeNull()
    expect(bcseeSection().contains(notes[0])).toBe(true)
  })

  it('has no federal lines and no note when no entry has a federal value, also from an older API without the fields', async () => {
    const { panel } = await showCard(makeCard({
      bcsee: bcsee('listed', [
        federalEntry('Yellow', 'Turdus migratorius', 'American Robin', {}),
        entry('Not Reviewed', 'Turdus migratorius caurinus', '', { level: 'Subspecies' }),
      ]),
    }))
    expect(panel.querySelector('.bcsee-federal')).toBeNull()
    expect(panel.querySelector('.bcsee-federal-note')).toBeNull()
    expect(bcseeSection().textContent).not.toContain('COSEWIC')
  })

  it('words the lines and dates as planned', () => {
    expect(federalLines({ cosewic: 'Special Concern', cosewic_date: null })).toEqual(['COSEWIC: Special Concern'])
    expect(federalLines({ sara_schedule: '1', sara_status: 'Endangered', sara_date: '2003-06-01' }))
      .toEqual(['SARA Schedule 1: Endangered (2003)'])
    expect(federalLines({ sara_status: 'Threatened', sara_date: '2005-01-01' })).toEqual(['SARA: Threatened (2005)'])
    expect(federalLines({})).toEqual([])
    expect(exportDateWords('2026-05-05')).toBe('May 5, 2026')
    expect(FEDERAL_NOTE('May 5, 2026')).toContain('(export of May 5, 2026)')
  })
})

describe('BCSEE entries that share a name and a status', () => {
  // Two Sockeye populations with the same names and the same status, told
  // apart only by their element codes (codes made up here), or by nothing
  // at all when the API sends no codes.
  const SOCKEYE = 'Sockeye Salmon (Lake Population)'
  function twoSockeye(codesA, codesB) {
    return makeCard({
      specieskey: '5FJYV', english_name: 'Sockeye Salmon',
      bcsee: bcsee('listed', [
        entry('Red', 'Oncorhynchus nerka', SOCKEYE, { level: 'Population', codes: codesA }),
        entry('Red', 'Oncorhynchus nerka', SOCKEYE, { level: 'Population', codes: codesB }),
      ]),
    })
  }

  // The messages React wrote to console.error while the card was shown
  // that say two items in a list had the same key.
  function sameKeyWarnings(errorSpy) {
    return errorSpy.mock.calls.map((args) => args.join(' ')).filter((text) => text.includes('same key'))
  }

  it('shows both entries, with no duplicate-key warning, when each has its own element codes', async () => {
    const errors = vi.spyOn(console, 'error')
    const { panel } = await showCard(twoSockeye(['sockeye-a'], ['sockeye-b']))
    const texts = entryTexts(panel)
    expect(texts).toHaveLength(2)
    texts.forEach((text) => expect(text).toContain(`BCSEE: RedOncorhynchus nerka (common name: ${SOCKEYE})`))
    expect(sameKeyWarnings(errors)).toEqual([])
  })

  it('shows both entries, with no duplicate-key warning, when the API sends no element codes', async () => {
    const errors = vi.spyOn(console, 'error')
    const { panel } = await showCard(twoSockeye([], []))
    expect(entryTexts(panel)).toHaveLength(2)
    expect(sameKeyWarnings(errors)).toEqual([])
  })

  it('keys an entry by its element codes, or else by its place in the list and its name', () => {
    expect(bcseeEntryKey({ element_codes: ['A1', 'A2'], scientific_label: 'X' }, 0)).toBe('codes:A1 A2')
    expect(bcseeEntryKey({ element_codes: [], scientific_label: 'Oncorhynchus nerka' }, 0))
      .toBe('entry 0:Oncorhynchus nerka')
    expect(bcseeEntryKey({ scientific_label: 'Oncorhynchus nerka' }, 1)).toBe('entry 1:Oncorhynchus nerka')
  })
})

describe('the BCSEE cases', () => {
  it('in BCSEE without a status (Pacific herring): no extra sentence, the chip says it', async () => {
    const card = makeCard({
      specieskey: 'WCTM', english_name: 'Pacific Herring',
      bcsee: bcsee('in_bcsee_no_status', [entry('Not Reviewed', 'Clupea pallasii', 'Pacific Herring')]),
    })
    await showCard(card)
    const text = bcseeSection().textContent
    expect(text).not.toContain('with no conservation status')
    expect(text).not.toContain('Not in BCSEE')
    expect(text).toContain('BCSEE: Not Reviewed')
    expect(within(bcseeSection()).getByRole('heading').textContent)
      .toBe('BC conservation status (applies to the whole species)')
  })

  it('not in BCSEE says so, clearly different from no status', async () => {
    await showCard(makeCard({ english_name: null, english_name_source: null,
      bcsee: bcsee('not_in_bcsee', []) }))
    expect(bcseeSection().textContent).toBe(
      'BC conservation statusNot in BCSEE: it has no entry for this species.')
  })

  it('each chip opens BCSEE’s own definition on hover, with the keyboard and on a tap, and Escape closes it', async () => {
    await showCard(makeCard({ bcsee: bcsee('in_bcsee_no_status', [entry('Not Reviewed', 'Clupea pallasii', '')]) }))
    const chip = screen.getByRole('button', { name: 'BCSEE: Not Reviewed. What does this mean?' })
    fireEvent.mouseEnter(chip.parentElement)
    expect(screen.getByRole('tooltip').textContent).toBe(
      'Not Reviewed (BCSEE): Species and ecological communities that have not undergone a ' +
      'conservation status assessment.')
    expect(chip.getAttribute('aria-describedby')).toBe(screen.getByRole('tooltip').id)
    fireEvent.mouseLeave(chip.parentElement)
    expect(screen.queryByRole('tooltip')).toBeNull()
    // A tap (click) keeps it open; a second tap closes it.
    fireEvent.click(chip)
    expect(screen.getByRole('tooltip')).toBeTruthy()
    fireEvent.click(chip)
    expect(screen.queryByRole('tooltip')).toBeNull()
    // Reached with the keyboard (real focus, which counts as :focus-visible),
    // it opens; Escape closes it.
    act(() => chip.focus())
    expect(screen.getByRole('tooltip')).toBeTruthy()
    fireEvent.keyDown(chip, { key: 'Escape' })
    expect(screen.queryByRole('tooltip')).toBeNull()
  })

  it('shows no definition text on the card until a chip is opened', async () => {
    const { panel } = await showCard(makeCard())
    expect(panel.textContent).not.toContain('apparently secure')
  })
})

describe('records and merged keys', () => {
  it('shows the records, years and datasets, and the no-date sentence on its own', async () => {
    const { panel } = await showCard(makeCard())
    const records = within(panel).getByRole('region', { name: 'Records' }).textContent
    expect(records).toContain('964,801 records, 1861 to 2026, from 41 GBIF datasets. 18 of these records have no date.')
    expect(records).toContain('EOD – eBird Observation Dataset940,502')
    expect(screen.getByRole('link', { name: 'EOD – eBird Observation Dataset' }).href)
      .toBe('https://www.gbif.org/dataset/d-ebird')
  })

  it('heads the datasets "GBIF datasets with the most records of this species", with no line under it', async () => {
    const { panel } = await showCard(makeCard())
    const records = within(panel).getByRole('region', { name: 'Records' })
    const heading = within(records).getByRole('heading', { level: 4 })
    expect(heading.textContent).toBe('GBIF datasets with the most records of this species')
    expect(records.textContent).not.toContain('Largest datasets')
    // The list comes straight after the heading: the download is cited in
    // Sources only, never in the Records section.
    expect(heading.nextElementSibling.className).toBe('card-datasets')
    expect(records.textContent).not.toContain('GBIF download')
    expect(within(records).queryByRole('link', { name: META.gbif_download.doi_url })).toBe(null)
  })

  it('links to the species\' BC records on GBIF, in a new tab, with the note under it', async () => {
    const { panel } = await showCard(makeCard())
    const records = within(panel).getByRole('region', { name: 'Records' })
    const link = within(records).getByRole('link', { name: "See this species' BC records on GBIF" })
    expect(link.getAttribute('target')).toBe('_blank')
    expect(link.getAttribute('rel')).toBe('noopener noreferrer')
    const url = new URL(link.href)
    expect(url.origin + url.pathname).toBe('https://www.gbif.org/occurrence/search')
    expect(url.searchParams.getAll('taxonKey')).toEqual(['59PMB'])
    // The whole BC polygon, exactly as in the file our download used.
    expect(url.searchParams.get('geometry')).toBe(BC_FILE)
    expect(url.searchParams.get('occurrenceStatus')).toBe('PRESENT')
    expect(url.searchParams.has('year')).toBe(false)
    expect(records.textContent).toContain(
      'GBIF shows its current data, without the cleaning of our snapshot, so its count may differ a little from ours.')
    // Under the record count, above the GBIF datasets.
    const order = [...records.querySelectorAll('p, h4')].map((element) => element.className || element.tagName)
    expect(order.indexOf('card-gbif-link')).toBeGreaterThan(0)
    expect(order.indexOf('card-gbif-note')).toBe(order.indexOf('card-gbif-link') + 1)
    expect(order.indexOf('H4')).toBeGreaterThan(order.indexOf('card-gbif-note'))
  })

  it('gives the BC records link one taxonKey per key, the merged keys included', async () => {
    const card = makeCard({
      specieskey: 'CVW5J', requested_key: 'CVW5J',
      records: { record_count: 104703, records_no_year: 9, first_year: 1887, last_year: 2026,
                 n_datasets: 25, merged_keys: ['VP2T6', 'OLD1'], merged_record_count: 670 },
    })
    const { panel } = await showCard(card)
    const link = within(panel).getByRole('link', { name: "See this species' BC records on GBIF" })
    expect(new URL(link.href).searchParams.getAll('taxonKey')).toEqual(['CVW5J', 'VP2T6', 'OLD1'])
    expect(new URL(link.href).searchParams.get('geometry')).toBe(BC_FILE)
  })

  it('writes the no-date sentence for one, several and none', () => {
    expect(noDateSentence(1)).toBe('1 of these records has no date.')
    expect(noDateSentence(1234)).toBe('1,234 of these records have no date.')
    expect(noDateSentence(0)).toBeNull()
  })

  it('asks for the old key, says it was merged, and how many records came from merged keys', async () => {
    const card = makeCard({
      specieskey: '79DVG', requested_key: 'VM8MB', merged_from: 'VM8MB',
      records: { record_count: 714, records_no_year: 0, first_year: 1885, last_year: 2026,
                 n_datasets: 17, merged_keys: ['VM8MB'], merged_record_count: 116 },
    })
    const fetchMock = stubCard(card)
    render(<SpeciesCard requestedKey="VM8MB" meta={META} onClose={() => {}} />)
    await screen.findByRole('heading', { level: 2 })
    expect(fetchMock.mock.calls[0][0]).toBe('/api/species/VM8MB')
    const panel = screen.getByRole('complementary')
    expect(panel.textContent).toContain('You searched for VM8MB, an old key that was merged into 79DVG')
    expect(panel.textContent).toContain('Includes 116 records filed under key VM8MB, merged into this species')
    expect(panel.textContent).not.toContain('no date')
    expect(panel.querySelector('.card-previous-name')).toBeNull()
  })

  // Cooper's Hawk after VP2T6 (Accipiter cooperii) was merged into CVW5J.
  function hawkCard(overrides = {}) {
    return makeCard({
      specieskey: 'CVW5J', requested_key: 'CVW5J',
      name: {
        col_name: 'Astur cooperii', col_authorship: '(Bonaparte, 1828)',
        scientificname: 'Astur cooperii (Bonaparte, 1828)',
        name_source: 'Catalogue of Life, via GBIF', col_release: 'COL26.6 XR (ChecklistBank 315557)',
        merged_names: [{ key: 'VP2T6', col_name: 'Accipiter cooperii', col_authorship: '(Bonaparte, 1828)' }],
      },
      records: { record_count: 104703, records_no_year: 9, first_year: 1887, last_year: 2026,
                 n_datasets: 25, merged_keys: ['VP2T6'], merged_record_count: 667 },
      ...overrides,
    })
  }

  it('shows the old name of a key merged as a synonym, and says why it was merged', async () => {
    const { panel } = await showCard(hawkCard())
    expect(panel.querySelector('.card-previous-name').textContent)
      .toBe('Previously known as: Accipiter cooperii (Bonaparte, 1828)')
    expect(panel.querySelector('.card-previous-name i').textContent).toBe('Accipiter cooperii')
    const records = within(panel).getByRole('region', { name: 'Records' })
    expect(records.textContent).toContain('Includes 667 records filed under the name Accipiter ' +
      'cooperii, merged into this species because the Catalogue of Life lists that name as a ' +
      'synonym of this species.')
    // The name is in italics, without its authorship, and the key is not named.
    expect(records.querySelector('.card-note i').textContent).toBe('Accipiter cooperii')
    expect(records.querySelector('.card-note').textContent).not.toContain('VP2T6')
    expect(records.querySelector('.card-note').textContent).not.toContain('Bonaparte')
    expect(records.textContent).not.toContain('exactly the same')
  })

  it('says "record" for a single record filed under the old name', async () => {
    const card = hawkCard()
    card.records = { ...card.records, merged_record_count: 1 }
    const { panel } = await showCard(card)
    expect(within(panel).getByRole('region', { name: 'Records' }).textContent).toContain(
      'Includes 1 record filed under the name Accipiter cooperii, merged into this species')
  })

  it('says the old key was a synonym when it was typed', async () => {
    stubCard(hawkCard({ requested_key: 'VP2T6', merged_from: 'VP2T6' }))
    render(<SpeciesCard requestedKey="VP2T6" meta={META} onClose={() => {}} />)
    await screen.findByRole('heading', { level: 2 })
    expect(screen.getByRole('complementary').textContent).toContain(
      'You searched for VP2T6, an old key that was merged into CVW5J: the Catalogue of Life lists ' +
      'its name, Accipiter cooperii (Bonaparte, 1828), as a synonym of this species.')
  })

  it('names the reason for each key when same-name and synonym merges are mixed', async () => {
    const card = hawkCard()
    card.records = { ...card.records, merged_keys: ['OLD1', 'VP2T6'], merged_record_count: 670 }
    const { panel } = await showCard(card)
    expect(within(panel).getByRole('region', { name: 'Records' }).textContent).toContain(
      'Includes 670 records filed under key OLD1 and the name Accipiter cooperii, merged into this ' +
      'species: OLD1 because the species name is exactly the same, Accipiter cooperii because the ' +
      'Catalogue of Life lists that name as a synonym of this species.')
  })
})

describe('the datasets that mention the species', () => {
  it('links "N BC research datasets from Lunaris and DataONE mention this species" to the Datasets page filtered to it, after the BCSEE part', async () => {
    const { panel } = await showCard(makeCard({ mentioned_in_datasets: { count: 50, frontend_group: ['bc_data'] } }))
    const link = screen.getByRole('link', { name: '50 BC research datasets from Lunaris and DataONE mention this species' })
    expect(link.getAttribute('href')).toBe('?view=datasets&species=59PMB')
    const sections = [...panel.querySelectorAll('section, .card-datasets-line')].map((el) => el.className)
    expect(sections.slice(0, 2)).toEqual(['card-section', 'card-datasets-line'])
  })

  it('opens the Datasets page in place when given a way to, and says "1 BC research dataset ... mentions"', async () => {
    const card = makeCard({ mentioned_in_datasets: { count: 1, frontend_group: ['bc_data'] } })
    stubCard(card)
    const onOpenDatasets = vi.fn()
    const onLoaded = vi.fn()
    render(<SpeciesCard requestedKey="59PMB" meta={META} onClose={() => {}} onLoaded={onLoaded}
      onOpenDatasets={onOpenDatasets} />)
    fireEvent.click(await screen.findByRole('link', { name: '1 BC research dataset from Lunaris and DataONE mentions this species' }))
    expect(onOpenDatasets).toHaveBeenCalledWith('59PMB')
    expect(onLoaded).toHaveBeenCalledWith(card)
  })

  it('says "No BC research datasets from Lunaris and DataONE mention this species", with no link, when none do', async () => {
    await showCard(makeCard({ mentioned_in_datasets: { count: 0, frontend_group: ['bc_data'] } }))
    expect(screen.getByText('No BC research datasets from Lunaris and DataONE mention this species')).toBeTruthy()
    expect(screen.queryByRole('link', { name: /mention/ })).toBeNull()
  })

  it('shows nothing for an API from before the links', async () => {
    await showCard(makeCard())
    expect(screen.queryByText(/mention/)).toBeNull()
  })
})

describe('the Sources section', () => {
  it('cites the names, classification, status, records and key, each the way its source asks', async () => {
    await showCard(makeCard({ specieskey: '7NFJR' }))
    const text = sourcesText()
    expect(text).toContain('Names and authorship: Catalogue of Life, via GBIF, COL26.6 XR (ChecklistBank 315557).')
    expect(text).toContain('Catalogue of Life (2026-06-19 XR). Catalogue of Life Foundation, Amsterdam, Netherlands.')
    expect(text).toContain('https://doi.org/10.48580/dgy8b')
    expect(text).toContain('Licence: CC BY 4.0.')
    expect(text).toContain("Classification: as on this species' GBIF occurrence records, which GBIF matches to the Catalogue of Life (COL26.6 XR (ChecklistBank 315557)).")
    expect(text).toContain('Conservation status: B.C. Conservation Data Centre. 2026. BC Species and Ecosystems Explorer. ' +
      'B.C. Government, Victoria B.C. Available: http://a100.gov.bc.ca/pub/eswp/ (provincial export of 2026-05-05, accessed 2026-09-26).')
    expect(text).toContain('(provincial export of 2026-05-05, accessed 2026-09-26). ' +
      'Contains information licensed under the Open Government Licence \u2013 British Columbia. Status definitions:')
    expect(screen.getByRole('link', { name: 'Open Government Licence \u2013 British Columbia' }).href).toBe(
      'https://www2.gov.bc.ca/gov/content/data/policy-standards/data-policies/open-data/open-government-licence-bc')
    expect(text).toContain('Occurrence records: GBIF.org (4 October 2026) GBIF Occurrence Download https://doi.org/10.15468/dl.ge9ypx')
    expect(text).toContain('Species key: 7NFJR')
    expect(screen.getByRole('link', { name: 'https://doi.org/10.15468/dl.ge9ypx' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'CC BY 4.0' }).href).toBe('https://creativecommons.org/licenses/by/4.0/')
  })

  it('leaves out the Catalogue of Life citation for a release it does not know', async () => {
    await showCard(makeCard({ name: { ...makeCard().name, col_release: 'COL27.1 XR (ChecklistBank 999999)' } }))
    expect(sourcesText()).toContain('Names and authorship: Catalogue of Life, via GBIF, COL27.1 XR (ChecklistBank 999999).')
    expect(sourcesText()).not.toContain('dgy8b')
  })

  it('shows a placeholder citation while /api/meta has not arrived', async () => {
    await showCard(makeCard(), { meta: null })
    expect(sourcesText()).toContain('Occurrence records: GBIF.org (citation loading).')
  })
})

describe('loading, errors and closing', () => {
  it('says it is loading until the card arrives', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    render(<SpeciesCard requestedKey="59PMB" meta={META} onClose={() => {}} />)
    expect(screen.getByText('Loading the species card...')).toBeTruthy()
  })

  it('says when a key has no card (404)', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 404,
      json: async () => ({ detail: "No species with key 'ZZZZ' in the BC data" }) })))
    render(<SpeciesCard requestedKey="ZZZZ" meta={META} onClose={() => {}} />)
    expect(await screen.findByText('No species card for key ZZZZ: there are no records of it in BC.')).toBeTruthy()
  })

  it('says when the API cannot be reached', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => {
      throw new TypeError('Failed to fetch')
    }))
    render(<SpeciesCard requestedKey="59PMB" meta={META} onClose={() => {}} />)
    expect(await screen.findByText('The species card is not available: the API could not be reached.')).toBeTruthy()
  })

  it('the close button returns to the overview', async () => {
    const { onClose } = await showCard(makeCard())
    fireEvent.click(screen.getByRole('button', { name: /Close the species card/ }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})

describe("the species card's rank links", () => {
  it("point to the page's address for each rank, as built by the page", async () => {
    // The page builds the address with the same function as the address a
    // plain click goes to, here with the reserve layer off and a year range.
    const VIEW = '&year_from=2000&year_to=2010&reserves=off'
    stubCard(makeCard())
    render(<SpeciesCard requestedKey="59PMB" meta={META} onClose={vi.fn()} onOpenRank={vi.fn()}
      rankHref={(rankRef) => `?rank=${rankRef.rank}&${rankRef.rank}=${rankRef.name}${VIEW}`} />)
    await screen.findByRole('heading', { level: 2 })
    expect(screen.getByRole('link', { name: 'Class Aves' }).getAttribute('href')).toBe(`?rank=class&class=Aves${VIEW}`)
    expect(screen.getByRole('link', { name: 'Genus Turdus' }).getAttribute('href'))
      .toBe(`?rank=genus&genus=Turdus${VIEW}`)
  })
})

describe('the species card and the year range', () => {
  // The robin's card as the API sends it for 2000 to 2026: the record count
  // and years for those years only, the records with no date left out, and
  // the numbers that stay for all years listed.
  function rangedCard(overrides = {}) {
    const card = makeCard({
      records: { record_count: 128289, records_no_year: 18, first_year: 2000, last_year: 2026, n_datasets: 41,
                 merged_keys: ['OLD1'], merged_record_count: 670, records_no_year_left_out: 18,
                 records_outside_years: 836494 },
      year_from: 2000, year_to: 2026, years_counted: [2000, 2026],
      all_years: ['records.n_datasets', 'records.merged_record_count', 'top_datasets', 'extent'],
      ...overrides,
    })
    return card
  }

  // A pretend fetch answering each card request with answerFor(url), and
  // the addresses asked for.
  function stubCards(answerFor) {
    const fetchMock = vi.fn(async (url) => {
      const body = answerFor(url)
      return { ok: true, status: 200, json: async () => body }
    })
    vi.stubGlobal('fetch', fetchMock)
    return () => fetchMock.mock.calls.map(([url]) => url)
  }

  // The card for the robin, at years (null for all years).
  function renderCard(years) {
    return render(<SpeciesCard requestedKey="59PMB" meta={META} onClose={vi.fn()} years={years} />)
  }

  // The records section's text.
  function recordsText() {
    return screen.getByRole('region', { name: 'Records' }).textContent
  }

  it('asks for the year range, and for nothing more with all years', async () => {
    const urls = stubCards((url) => (url.includes('year_from') ? rangedCard() : makeCard()))
    renderCard({ from: 2000, to: 2026 })
    await screen.findByRole('heading', { level: 2 })
    cleanup()
    renderCard(null)
    await screen.findByRole('heading', { level: 2 })
    expect(urls()).toEqual(['/api/species/59PMB?year_from=2000&year_to=2026', '/api/species/59PMB'])
  })

  it('asks again when the range changes, never showing the old numbers meanwhile', async () => {
    let answer
    const urls = stubCards((url) => (url.includes('year_from') ? new Promise((resolve) => {
      answer = () => resolve(rangedCard())
    }) : makeCard()))
    const { rerender } = renderCard(null)
    await screen.findByText('964,801')
    rerender(<SpeciesCard requestedKey="59PMB" meta={META} onClose={vi.fn()} years={{ from: 2000, to: 2026 }} />)
    // The name and the photo stay; the records say they are loading.
    expect(screen.getByRole('heading', { level: 2 }).textContent).toContain('Turdus migratorius')
    expect(recordsText()).toBe('Records in BCLoading the records for these years...')
    expect(screen.queryByText('964,801')).toBeNull()
    await waitFor(() => expect(answer).toBeTypeOf('function'))
    await act(async () => answer())
    expect(await screen.findByText('128,289')).toBeTruthy()
    expect(urls()).toEqual(['/api/species/59PMB', '/api/species/59PMB?year_from=2000&year_to=2026'])
  })

  it('says which years the records count and marks the numbers for all years, only with a range', async () => {
    stubCards(() => rangedCard())
    renderCard({ from: 2000, to: 2026 })
    await screen.findByText('128,289')
    const section = screen.getByRole('region', { name: 'Records' })
    expect(section.querySelector('.rank-years').textContent).toBe('Record numbers on this card count only the '
      + 'records from 2000 to 2026, as on the map; dataset numbers are for all years.')
    expect(section.querySelector('p:not(.rank-years)').textContent).toBe('128,289 records, 2000 to 2026, from 41 '
      + 'GBIF datasets (all years). 18 records with no date are not counted.')
    expect(screen.getByRole('heading', { name: 'GBIF datasets with the most records of this species (all years)' }))
      .toBeTruthy()
    expect(section.querySelector('.card-note').textContent).toMatch(/^Includes 670 records \(all years\) filed under/)
  })

  it('says nothing about years and marks nothing with all years, as before', async () => {
    stubCards(() => makeCard({ records: { ...makeCard().records, merged_keys: ['OLD1'], merged_record_count: 670 } }))
    renderCard(null)
    await screen.findByText('964,801')
    const section = screen.getByRole('region', { name: 'Records' })
    expect(section.querySelector('.rank-years')).toBeNull()
    expect(recordsText()).not.toContain('all years')
    expect(section.querySelector('p').textContent).toBe('964,801 records, 1861 to 2026, from 41 GBIF datasets. '
      + '18 of these records have no date.')
    expect(screen.getByRole('heading', { name: 'GBIF datasets with the most records of this species' })).toBeTruthy()
    expect(section.querySelector('.card-note').textContent).toMatch(/^Includes 670 records filed under/)
    const link = screen.getByRole('link', { name: "See this species' BC records on GBIF" })
    expect(new URL(link.href).searchParams.has('year')).toBe(false)
  })

  it("carries the years in the GBIF link, and names them", async () => {
    stubCards(() => rangedCard())
    renderCard({ from: 2000, to: 2026 })
    await screen.findByText('128,289')
    const link = screen.getByRole('link', { name: "See this species' BC records from 2000 to 2026 on GBIF" })
    expect(link.href).toBe(gbifBcSearchUrl({ keys: ['59PMB', 'OLD1'], years: [2000, 2026] }))
    expect(new URL(link.href).searchParams.get('year')).toBe('2000,2026')
  })

  it('says "No date" records are not counted in the singular too, and gives no years with no records', async () => {
    stubCards(() => rangedCard({ records: { ...rangedCard().records, record_count: 0, first_year: null,
      last_year: null, records_no_year_left_out: 1 } }))
    renderCard({ from: 2000, to: 2026 })
    await screen.findByText('0')
    const section = screen.getByRole('region', { name: 'Records' })
    expect(section.querySelector('p:not(.rank-years)').textContent).toBe('0 records, from 41 GBIF datasets '
      + '(all years). 1 record with no date is not counted.')
  })
})
