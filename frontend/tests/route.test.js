// What it checks: Every page state is written into the web address and read
//   back the same, so shared links and the back button work.
// Tests: frontend/src/route.js
// Test data: made in this file.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/route.test.js

import { describe, expect, it } from 'vitest'

import {
  NO_FILTERS, activeFilterCount, datasetsSearch, readDatasetsState, readSpeciesKey, readView, shownSort,
  CELL_LIST, MAP_PAGE_SEARCH, NO_LIST, PANEL_FROM_CLICK, areaBackSteps, areaKey, clearAreaMove, isPlainMap, keptListChoices, mapSearch, rankKey, readCell,
  readList, readMapYears, readRank, sameAddress, speciesDatasetsSearch, speciesMapSearch, withAreaHistory,
  withReserves, withYears,
} from '../src/route'

// The state of a plain Datasets page.
const PLAIN = {
  q: '', sort: '', catalogues: [], yearFrom: null, yearTo: null, organism: '', access: [], mappable: false,
  species: '', wider: false, page: 1, dataset: null,
}

describe('the page state in the address', () => {
  // Since Dec 15, 2026 the address with no query is the home page, and the
  // plain species map is ?view=map. Every link made before then still opens
  // the page it always did.
  it('opens the home page for no query, an unknown view, or only tracking parameters', () => {
    expect(readView('')).toBe('home')
    expect(readView('?')).toBe('home')
    expect(readView('?view=other')).toBe('home')
    expect(readView('?utm_source=newsletter&utm_medium=email')).toBe('home')
    expect(readView('?fbclid=IwAR0abc')).toBe('home')
  })

  it('opens the species map for ?view=map and for any old map link, with or without view', () => {
    expect(MAP_PAGE_SEARCH).toBe('?view=map')
    expect(readView('?view=map')).toBe('species')
    for (const old of [
      '?species=59PMB', '?cell=872800b30ffffff', '?species=59PMB&cell=872800b30ffffff',
      '?rank=genus&kingdom=Animalia&genus=Turdus', '?rank=genus&kingdom=Animalia&genus=Turdus&q=thrush&page=2',
      '?area=-120.6,50.55,-120.1,50.8&area_res=6', '?area=b:-120.6,50.55,-120.1,50.8&area_panel=closed',
      '?year_from=2000&year_to=2020', '?reserves=off', '?species=59PMB&utm_source=newsletter',
      '?view=other&species=59PMB',
    ]) {
      expect(readView(old), old).toBe('species')
    }
  })

  it('opens the Datasets and Indigenous data sovereignty pages as before', () => {
    expect(readView('?view=datasets')).toBe('datasets')
    expect(readView('?view=datasets&q=eagle&species=49JFH')).toBe('datasets')
    expect(readView('?view=indigenous')).toBe('indigenous')
  })

  it('writes the plain map as ?view=map, never as an empty address, and other map addresses as before', () => {
    expect(mapSearch()).toBe('?view=map')
    expect(mapSearch({ species: '59PMB' })).toBe('?species=59PMB')
    // view=map goes once the address names something on the map, and comes
    // back when nothing is left.
    expect(withYears('?view=map', { from: 2000, to: null })).toBe('?year_from=2000')
    expect(withYears('?year_from=2000', null)).toBe('?view=map')
    expect(withReserves('?view=map', false)).toBe('?reserves=off')
    expect(withReserves('?reserves=off', true)).toBe('?view=map')
    // A tracking parameter alone does not make a map address.
    expect(withYears('?utm_source=x&year_from=2000', null)).toBe('?utm_source=x&view=map')
  })

  it('reads the defaults from a plain address', () => {
    expect(readDatasetsState('?view=datasets')).toEqual(PLAIN)
  })

  it('writes and reads back every value, with repeated filters and an id with a slash', () => {
    const state = {
      q: 'bald eagle', sort: 'oldest', catalogues: ['catalogue.data.gov.bc.ca', 'datadryad.org'],
      yearFrom: 2010, yearTo: 2020, organism: 'Haliaeetus', access: ['open', 'restricted'], mappable: true,
      species: '49JFH', wider: true, page: 3, dataset: 'oai:datadryad.org:doi:10.5061/dryad.x',
    }
    const search = datasetsSearch(state)
    expect(search).toContain('catalogue=catalogue.data.gov.bc.ca&catalogue=datadryad.org')
    expect(readDatasetsState(search)).toEqual(state)
  })

  it('leaves defaults out of the address and ignores an odd page', () => {
    expect(datasetsSearch({ ...PLAIN, q: ' ', organism: ' ' })).toBe('?view=datasets')
    expect(readDatasetsState('?view=datasets&page=-2').page).toBe(1)
    expect(readDatasetsState('?view=datasets&sort=random&year_from=20x&year_to=12').sort).toBe('')
    expect(readDatasetsState('?view=datasets&year_from=20x&year_to=12')).toMatchObject({ yearFrom: null, yearTo: null })
    // The page has no class filter, so an old link's class is ignored.
    expect(readDatasetsState('?view=datasets&class=bc_only')).not.toHaveProperty('classes')
  })

  it('shows relevance only with a search, and newest by default without one', () => {
    expect(shownSort(PLAIN)).toBe('newest')
    expect(shownSort({ ...PLAIN, q: 'eagle' })).toBe('relevance')
    expect(shownSort({ ...PLAIN, sort: 'relevance' })).toBe('newest')
    expect(shownSort({ ...PLAIN, q: 'eagle', sort: 'title' })).toBe('title')
  })

  it('links a species to its datasets and to its card', () => {
    expect(speciesDatasetsSearch('49JFH')).toBe('?view=datasets&species=49JFH')
    expect(readDatasetsState(speciesDatasetsSearch('49JFH'))).toEqual({ ...PLAIN, species: '49JFH' })
    expect(speciesMapSearch('49JFH')).toBe('?species=49JFH')
    expect(readSpeciesKey(speciesMapSearch('49JFH'))).toBe('49JFH')
    expect(readView(speciesMapSearch('49JFH'))).toBe('species')
    expect(speciesMapSearch(null)).toBe('?view=map')
    expect(readSpeciesKey('')).toBeNull()
  })

  it('puts the open hexagon in the address, with or without a species', () => {
    expect(speciesMapSearch(null, '872800b30ffffff')).toBe('?cell=872800b30ffffff')
    expect(speciesMapSearch('59PMB', '872800b30ffffff')).toBe('?species=59PMB&cell=872800b30ffffff')
    expect(readCell('?species=59PMB&cell=872800b30ffffff')).toBe('872800b30ffffff')
    expect(readSpeciesKey('?species=59PMB&cell=872800b30ffffff')).toBe('59PMB')
    expect(readView('?cell=872800b30ffffff')).toBe('species')
    expect(readCell('?cell=872800B30FFFFFF')).toBe('872800b30ffffff')
    for (const bad of ['', '?cell=', '?cell=abc', '?cell=882800b30ffffff', '?cell=832800bffffffff']) {
      expect(readCell(bad)).toBeNull()
    }
  })

  it('puts a rank in the address as its full path, a missing rank left out', () => {
    const turdus = readRank('?rank=genus&kingdom=Animalia&phylum=Chordata&class=Aves&order=Passeriformes'
      + '&family=Turdidae&genus=Turdus')
    expect(turdus).toEqual({ rank: 'genus', name: 'Turdus', path: [
      { rank: 'kingdom', name: 'Animalia' }, { rank: 'phylum', name: 'Chordata' }, { rank: 'class', name: 'Aves' },
      { rank: 'order', name: 'Passeriformes' }, { rank: 'family', name: 'Turdidae' }, { rank: 'genus', name: 'Turdus' },
    ] })
    expect(mapSearch({ rank: turdus })).toBe('?rank=genus&kingdom=Animalia&phylum=Chordata&class=Aves'
      + '&order=Passeriformes&family=Turdidae&genus=Turdus')
    expect(readRank(mapSearch({ rank: turdus, cell: '872800b30ffffff' }))).toEqual(turdus)
    expect(readCell(mapSearch({ rank: turdus, cell: '872800b30ffffff' }))).toBe('872800b30ffffff')
    // A bee family GBIF files with no order: the order is left out, and read
    // back as missing.
    const apidae = readRank('?rank=family&kingdom=Animalia&phylum=Arthropoda&class=Insecta&family=Apidae')
    expect(apidae.path[3]).toEqual({ rank: 'order', name: null })
    expect(mapSearch({ rank: apidae })).toBe('?rank=family&kingdom=Animalia&phylum=Arthropoda&class=Insecta'
      + '&family=Apidae')
    // Ranks below the rank are ignored; a species wins over a rank.
    expect(readRank('?rank=kingdom&kingdom=Plantae&genus=Turdus')).toEqual({ rank: 'kingdom', name: 'Plantae',
      path: [{ rank: 'kingdom', name: 'Plantae' }] })
    expect(mapSearch({ species: '59PMB', rank: turdus })).toBe('?species=59PMB')
    for (const bad of ['', '?rank=genus', '?rank=species&genus=Turdus', '?rank=genus&genus=',
      '?rank=genus&genus=Turdus&species=59PMB']) {
      expect(readRank(bad)).toBeNull()
    }
  })

  it('tells two ranks of the same name apart by their path', () => {
    const plant = readRank('?rank=genus&kingdom=Plantae&phylum=Tracheophyta&class=Magnoliopsida&order=Lamiales'
      + '&family=Lamiaceae&genus=Prunella')
    const bird = readRank('?rank=genus&kingdom=Animalia&phylum=Chordata&class=Aves&order=Passeriformes'
      + '&family=Prunellidae&genus=Prunella')
    expect(rankKey(plant)).not.toBe(rankKey(bird))
    expect(rankKey(plant)).toBe(rankKey(readRank(mapSearch({ rank: plant, cell: '872800b30ffffff' }))))
    expect(rankKey(null)).toBeNull()
    // A family named like an order is not the order.
    const missing = readRank('?rank=family&kingdom=A&phylum=B&class=C&family=D')
    const named = readRank('?rank=family&kingdom=A&phylum=B&class=C&order=D')
    expect(named).toBeNull()
    expect(rankKey(missing)).not.toBe(rankKey(readRank('?rank=order&kingdom=A&phylum=B&class=C&order=D')))
  })

  it('keeps the options of a rank card\'s and a hexagon panel\'s species lists, the defaults left out', () => {
    const turdus = readRank('?rank=genus&kingdom=Animalia&genus=Turdus')
    const search = mapSearch({
      rank: turdus, rankList: { q: 'thrush', sort: 'english', status: ['red', 'none'], page: 2 },
      cell: '872800b30ffffff', cellList: { q: '', sort: 'most_records', status: ['blue'], page: 1 },
    })
    expect(search).toBe('?rank=genus&kingdom=Animalia&genus=Turdus&q=thrush&sort=english&status=red&status=none'
      + '&page=2&cell=872800b30ffffff&cell_status=blue')
    expect(readList(search)).toEqual({ q: 'thrush', sort: 'english', status: ['red', 'none'], page: 2 })
    expect(readList(search, CELL_LIST)).toEqual({ ...NO_LIST, status: ['blue'] })
    expect(readRank(search)).toEqual(turdus)
    expect(mapSearch({ rank: turdus, rankList: NO_LIST })).toBe('?rank=genus&kingdom=Animalia&genus=Turdus')
    // A list goes with its rank or its hexagon only.
    expect(mapSearch({ rankList: { ...NO_LIST, q: 'x' }, cellList: { ...NO_LIST, q: 'y' } })).toBe('?view=map')
  })

  it('reads a list\'s options leniently: unknown values are the defaults, statuses in their usual order', () => {
    expect(readList('')).toEqual(NO_LIST)
    expect(readList('?sort=newest&status=purple&status=none&status=red&status=red&page=0&q=%20bee%20'))
      .toEqual({ q: 'bee', sort: 'most_records', status: ['red', 'none'], page: 1 })
    expect(readList('?cell_page=x&cell_sort=scientific', CELL_LIST)).toEqual({ ...NO_LIST, sort: 'scientific' })
  })

  it('carries a list\'s order and statuses to the next one, without its name filter or page', () => {
    expect(keptListChoices({ q: 'bee', sort: 'english', status: ['red'], page: 3 }))
      .toEqual({ q: '', sort: 'english', status: ['red'], page: 1 })
  })

  it('keeps the map\'s year range in the address, an open end left out', () => {
    const turdus = readRank('?rank=genus&kingdom=Animalia&genus=Turdus')
    const search = mapSearch({ rank: turdus, cell: '872800b30ffffff', years: { from: 2000, to: 2020 } })
    expect(search).toBe('?rank=genus&kingdom=Animalia&genus=Turdus&cell=872800b30ffffff&year_from=2000&year_to=2020')
    expect(readMapYears(search)).toEqual({ from: 2000, to: 2020 })
    expect(readRank(search)).toEqual(turdus)
    expect(mapSearch({ years: { from: null, to: 1999 } })).toBe('?year_to=1999')
    expect(readMapYears('?year_to=1999')).toEqual({ from: null, to: 1999 })
    expect(readMapYears('')).toBeNull()
    expect(readMapYears('?year_from=abc&year_to=')).toBeNull()
    // A year range alone is still the plain map.
    expect(isPlainMap('?year_from=2000')).toBe(true)
  })

  it('changes the year range of an address, keeping everything else', () => {
    const search = '?rank=genus&kingdom=Animalia&genus=Turdus&q=thrush&year_from=1990'
    expect(withYears(search, { from: 2000, to: 2020 })).toBe(
      '?rank=genus&kingdom=Animalia&genus=Turdus&q=thrush&year_from=2000&year_to=2020')
    expect(withYears(search, null)).toBe('?rank=genus&kingdom=Animalia&genus=Turdus&q=thrush')
    expect(withYears('?year_from=1990', null)).toBe('?view=map')
  })

  it('knows the plain map: no species, rank or hexagon', () => {
    expect(isPlainMap('')).toBe(true)
    expect(isPlainMap('?')).toBe(true)
    expect(isPlainMap('?view=map')).toBe(true)
    expect(isPlainMap('?species=59PMB')).toBe(false)
    expect(isPlainMap('?cell=872800b30ffffff')).toBe(false)
    expect(isPlainMap('?rank=kingdom&kingdom=Plantae')).toBe(false)
  })

  it('counts each filter in use once, and clears them all', () => {
    expect(activeFilterCount(PLAIN)).toBe(0)
    // The species filter is a chip, not part of the Filters panel.
    expect(activeFilterCount({ ...PLAIN, species: '49JFH' })).toBe(0)
    const busy = { ...PLAIN, catalogues: ['a', 'b'], yearTo: 2020, organism: 'salmon', access: ['open'], mappable: true }
    expect(activeFilterCount(busy)).toBe(5)
    expect(activeFilterCount({ ...busy, ...NO_FILTERS })).toBe(0)
  })
})

describe("an area's place in the history", () => {
  const AREA = '?area=-120.6,50.55,-120.1,50.8&area_res=6'
  const CELL = '872800b30ffffff'

  it('compares addresses whatever the order of their parameters', () => {
    expect(sameAddress('', '?')).toBe(true)
    // The plain map, with or without view=map, as the map page compares it.
    expect(sameAddress('?view=map', '')).toBe(true)
    expect(sameAddress('?view=map&cell=a', '?cell=a')).toBe(true)
    expect(sameAddress('?year_to=2020&year_from=2000', '?year_from=2000&year_to=2020')).toBe(true)
    expect(sameAddress('?cell=a', '')).toBe(false)
  })

  it('starts at the first entry with an area and counts the entries after it', () => {
    const drawn = withAreaHistory(null, { target: AREA, replace: false, currentSearch: '', currentState: null })
    expect(drawn).toEqual({ areaDepth: 0, areaBefore: '' })
    const clicked = withAreaHistory(PANEL_FROM_CLICK,
      { target: `?cell=${CELL}&${AREA.slice(1)}`, replace: false, currentSearch: AREA, currentState: drawn })
    expect(clicked).toEqual({ panelFromClick: true, areaDepth: 1, areaBefore: '' })
    // A replaced entry keeps its place, even when no state is asked for.
    expect(withAreaHistory(null, { target: AREA, replace: true, currentSearch: AREA, currentState: clicked }))
      .toEqual({ areaDepth: 1, areaBefore: '' })
    // An area that came with the page has nothing before it.
    expect(withAreaHistory(null, { target: AREA, replace: false, currentSearch: AREA, currentState: null }))
      .toEqual({ areaDepth: 1 })
    // An address without an area has no place, and keeps its own marks.
    expect(withAreaHistory(clicked, { target: `?cell=${CELL}`, replace: true, currentSearch: AREA, currentState: clicked }))
      .toEqual(PANEL_FROM_CLICK)
    expect(withAreaHistory({ areaDepth: 2 }, { target: '?', replace: true, currentSearch: AREA, currentState: null }))
      .toBeNull()
  })

  it('counts the entries since the area last changed, for the panel\'s Previous area', () => {
    const OTHER = '?area=b:-123,53.8,-122.5,54&area_res=6'
    // 1. No area yet: nothing to go back to.
    expect(areaBackSteps(null)).toBeNull()
    expect(withAreaHistory(null, { target: '?', replace: false, currentSearch: '', currentState: null })).toBeNull()
    // 2. The first area after none: going back would only show no area.
    const drawn = withAreaHistory(null, { target: AREA, replace: false, currentSearch: '', currentState: null })
    expect(areaBackSteps(drawn)).toBeNull()
    // Nor after a hexagon clicked over it (the same area).
    expect(areaBackSteps(withAreaHistory(PANEL_FROM_CLICK,
      { target: `?cell=${CELL}&${AREA.slice(1)}`, replace: false, currentSearch: AREA, currentState: drawn }))).toBeNull()
    // 4. A new area in place of the first: one step back, to it.
    const replaced = withAreaHistory(null, { target: OTHER, replace: false, currentSearch: AREA, currentState: drawn })
    expect(replaced).toEqual({ areaDepth: 1, areaBefore: '', areaSince: 0, areaSinceSpecies: '' })
    expect(areaBackSteps(replaced)).toBe(1)
    // Back at the first area its own state is drawn's again: greyed out.
    expect(areaBackSteps(drawn)).toBeNull()
    // A hexagon clicked over it: the same area, one entry further on.
    const clicked = withAreaHistory(PANEL_FROM_CLICK,
      { target: `?cell=${CELL}&${OTHER.slice(1)}`, replace: false, currentSearch: OTHER, currentState: replaced })
    expect(areaBackSteps(clicked)).toBe(2)
    // A size picked is a change too.
    const resized = withAreaHistory(null,
      { target: '?area=b:-123,53.8,-122.5,54&area_res=5', replace: false, currentSearch: OTHER, currentState: replaced })
    expect(resized.areaSince).toBe(0)
    // An old link's w,s,e,n box and the same box written anew are the same area.
    expect(areaKey(AREA)).toBe(areaKey('?area=b:-120.6,50.55,-120.1,50.8&area_res=6'))
    expect(areaKey(AREA)).not.toBe(areaKey(OTHER))
    expect(areaKey('?')).toBeNull()
    // 3. An area that came with the page: no earlier area to go back to,
    // until it changes.
    const shared = withAreaHistory(null, { target: AREA, replace: false, currentSearch: AREA, currentState: null })
    expect(areaBackSteps(shared)).toBeNull()
    expect(areaBackSteps(withAreaHistory(null,
      { target: OTHER, replace: false, currentSearch: AREA, currentState: shared }))).toBe(1)
  })

  it('keeps "Previous area" on the same species: greyed out after a switch until the area changes there', () => {
    // The example: area A, then B, then a species opened over B (a new
    // entry), then C on the species' map. Previous area once: back to B on
    // the species' map; there it is greyed out, as going back again would
    // leave the species' map.
    const A = '?area=b:-120.6,50.55,-120.1,50.8'
    const B = '?area=b:-123,53.8,-122.5,54'
    const SPECIES_B = '?species=CCCC&area=b:-123,53.8,-122.5,54'
    const SPECIES_C = '?species=CCCC&area=b:-120.3,50.7,-119.8,50.95'
    const atA = withAreaHistory(null, { target: A, replace: false, currentSearch: '', currentState: null })
    const atB = withAreaHistory(null, { target: B, replace: false, currentSearch: A, currentState: atA })
    expect(atB.areaSinceSpecies).toBe('')
    expect(areaBackSteps(atB, null)).toBe(1)
    // The species opened: the same area, but going back would leave it.
    const speciesAtB = withAreaHistory(null, { target: SPECIES_B, replace: false, currentSearch: B, currentState: atB })
    expect(speciesAtB).toEqual({ areaDepth: 2, areaBefore: '', areaSince: 1, areaSinceSpecies: '' })
    expect(areaBackSteps(speciesAtB, 'CCCC')).toBeNull()
    // C on the species' map: offered, one step back, to B on that map.
    const speciesAtC = withAreaHistory(null,
      { target: SPECIES_C, replace: false, currentSearch: SPECIES_B, currentState: speciesAtB })
    expect(speciesAtC.areaSinceSpecies).toBe('CCCC')
    expect(areaBackSteps(speciesAtC, 'CCCC')).toBe(1)
    // Back at B on the species' map (its own state again): greyed out.
    expect(areaBackSteps(speciesAtB, 'CCCC')).toBeNull()
    // Another species picked in place (the search box): greyed out too.
    const otherAtC = withAreaHistory(null,
      { target: '?species=59PMB&area=b:-120.3,50.7,-119.8,50.95', replace: true, currentSearch: SPECIES_C,
        currentState: speciesAtC })
    expect(otherAtC.areaSince).toBe(0)
    expect(areaBackSteps(otherAtC, '59PMB')).toBeNull()
    // The card closed over C (in place, no species now): going back would
    // open the species' map, so greyed out as well.
    expect(areaBackSteps(speciesAtC, null)).toBeNull()
    // With no species on either side it is as before.
    expect(areaBackSteps(speciesAtB, null)).toBe(2)
  })

  it('reads an entry recorded before the species was kept as one with no species', () => {
    expect(areaBackSteps({ areaDepth: 1, areaSince: 0 })).toBe(1)
    expect(areaBackSteps({ areaDepth: 1, areaSince: 0 }, 'CCCC')).toBeNull()
  })

  it('clears an area by going back past every entry that holds it', () => {
    // Drawn, then cleared straight away: only back.
    expect(clearAreaMove('?', { areaDepth: 0, areaBefore: '' }))
      .toEqual({ back: 1, search: null, replace: false, state: null })
    // Drawn, a hexagon clicked over it, then cleared: back to before the
    // area, then the hexagon as a click's entry after it.
    expect(clearAreaMove(`?cell=${CELL}`, { panelFromClick: true, areaDepth: 1, areaBefore: '' }))
      .toEqual({ back: 2, search: `?cell=${CELL}`, replace: false, state: PANEL_FROM_CLICK })
    // The same, when the entry before the area showed another hexagon: the
    // x then closes the panel in place.
    expect(clearAreaMove(`?cell=${CELL}`, { panelFromClick: true, areaDepth: 1, areaBefore: '?cell=8728c9b40ffffff' }))
      .toEqual({ back: 2, search: `?cell=${CELL}`, replace: false, state: null })
    // A rank opened over the area: its entry remembers where it came from.
    expect(clearAreaMove('?rank=kingdom&kingdom=Plantae', { rankOpenedFrom: AREA, areaDepth: 1, areaBefore: '' }))
      .toEqual({ back: 2, search: '?rank=kingdom&kingdom=Plantae', replace: false, state: { rankOpenedFrom: '' } })
    // A shared area: in place on its own entry, keeping the entry's marks;
    // else back to that entry, replacing it.
    expect(clearAreaMove(`?cell=${CELL}`, { panelFromClick: true, areaDepth: 0 }))
      .toEqual({ back: 0, search: `?cell=${CELL}`, replace: true, state: PANEL_FROM_CLICK })
    expect(clearAreaMove(`?cell=${CELL}`, null)).toEqual({ back: 0, search: `?cell=${CELL}`, replace: true, state: null })
    expect(clearAreaMove(`?cell=${CELL}`, { panelFromClick: true, areaDepth: 1 }))
      .toEqual({ back: 1, search: `?cell=${CELL}`, replace: true, state: null })
  })
})

describe('a shared link to a dataset', () => {
  it('keeps DataONE ids whole: "//", braces, colons and slashes', () => {
    for (const id of ['https://pasta.lternet.edu/package/metadata/eml/edi/1014/1',
      '{0B421D34-F76B-4E5B-9FDF-679E8C57C5A3}', 'sha256:b7d926478c3504a730f40624f776432977b1d1c1c45b48ad5d8c6dfb517f9834',
      'oai:datadryad.org:doi:10.5061/dryad.x']) {
      const search = datasetsSearch({ ...PLAIN, dataset: id })
      expect(readDatasetsState(search).dataset).toBe(id)
    }
    // As typed in a browser, without encoding, the id still reads whole.
    expect(readDatasetsState('?view=datasets&dataset=https://pasta.lternet.edu/package/metadata/eml/edi/1014/1').dataset)
      .toBe('https://pasta.lternet.edu/package/metadata/eml/edi/1014/1')
    expect(readDatasetsState('?view=datasets&dataset={0B421D34-F76B-4E5B-9FDF-679E8C57C5A3}').dataset)
      .toBe('{0B421D34-F76B-4E5B-9FDF-679E8C57C5A3}')
  })
})
