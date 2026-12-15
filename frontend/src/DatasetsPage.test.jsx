import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

// The page with its map swapped for a stand-in that records what it is
// given (MapLibre cannot draw in the pretend browser page).
const seen = vi.hoisted(() => ({ map: null }))
vi.mock('./DatasetMap', () => ({
  // A stand-in map that only records its props.
  default: function DatasetMap(props) {
    seen.map = props
    return null
  },
}))

// Imported after the stand-in above, which vitest puts in place first.
import DatasetsPage from './DatasetsPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// An answer of /api/datasets: one BC dataset and one that may include BC.
const LIST = {
  total: 2,
  pages: 1,
  results: [{
    id: 'oai:catalogue.data.gov.bc.ca:eagle-nests', title: 'Bald Eagle nest survey', issued: '2020-05-01',
    source_name: 'BC Data Catalogue', final_class: 'bc_only', frontend_group: 'bc_data',
    abstract_preview: 'Nest locations.',
    licences: [{ name: 'Open Government Licence - British Columbia', uri: null }],
  }, {
    id: 'oai:datadryad.org:doi:10.5061/dryad.golden', title: 'Golden eagle tracking worldwide',
    issued: '2021-11-30', source_name: 'Dryad', final_class: 'global', frontend_group: 'pending',
    abstract_preview: 'GPS tracks.', licences: [],
    checked_licences: [{ name: 'Creative Commons Attribution 4.0 International', uri: null }],
  }],
  options: {
    catalogue: [{ value: 'catalogue.data.gov.bc.ca', name: 'BC Data Catalogue', count: 1 },
      { value: 'datadryad.org', name: 'Dryad', count: 0 }],
    final_class: [{ value: 'bc_only', count: 1 }, { value: 'global', count: 0 }],
    frontend_group: [{ value: 'bc_data', count: 1 }, { value: 'pending', count: 2 }],
    access: [{ value: 'open', count: 2 }, { value: 'restricted', count: 0 }],
    published: { years: [{ year: 2020, count: 1 }, { year: 2021, count: 1 }], no_date: 0,
      all_years: { first: 1998, last: 2026 } },
    location: [{ value: 'mappable', count: 1 }],
  },
}

// Opens the Filters panel.
function openFilters() {
  fireEvent.click(screen.getByRole('button', { name: /^Filters/ }))
}

// What /api/meta gives the footer: the dataset harvest dates.
const META = { dataset_harvests: { Lunaris: '2026-10-20', DataONE: '2026-11-18' } }

// Answers every request with LIST, recording the addresses asked for; the
// footer's /api/meta request is answered with META and not recorded.
function stubList() {
  const urls = []
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    if (url === '/api/meta') {
      return { ok: true, status: 200, json: async () => META }
    }
    urls.push(url)
    return { ok: true, status: 200, json: async () => LIST }
  }))
  return urls
}

// Renders the page for an address, with a navigate that only records.
async function showPage(search) {
  const navigate = vi.fn()
  render(<DatasetsPage search={search} navigate={navigate} />)
  await act(async () => {})
  return navigate
}

describe('the Datasets page', () => {
  it('lists the datasets with their count, date and licence, and no class', async () => {
    stubList()
    await showPage('?view=datasets&q=eagle')
    expect(screen.getByText('2 datasets')).toBeTruthy()
    expect(screen.getByText('BC Data Catalogue · Published 1 May 2020 · ' +
      'Open Government Licence - British Columbia')).toBeTruthy()
    expect(screen.queryByText(/BC only|Global/)).toBeNull()
    expect(screen.queryByText('Class')).toBeNull()
    expect(screen.getByRole('searchbox').value).toBe('eagle')
    // Only catalogues with datasets are offered; the map shows nothing yet.
    expect(screen.queryByText('Dryad')).toBeNull()
    expect(seen.map.location).toBeNull()
  })

  it('asks for BC data only by default, and the switch adds the datasets that may include BC', async () => {
    const urls = stubList()
    const navigate = await showPage('?view=datasets&q=eagle')
    expect(urls[0]).toContain('frontend_group=bc_data')
    expect(urls[0]).not.toContain('pending')
    fireEvent.click(screen.getByLabelText('Also show datasets that may include BC (national and global)'))
    expect(navigate).toHaveBeenCalledWith('?view=datasets&q=eagle&wider=1')
  })

  it('puts a search, a filter and an opened dataset in the address', async () => {
    stubList()
    const navigate = await showPage('?view=datasets&page=2')
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'salmon' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=salmon')
    openFilters()
    fireEvent.click(screen.getByRole('checkbox', { name: /^BC Data Catalogue/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&catalogue=catalogue.data.gov.bc.ca')
    fireEvent.click(screen.getByRole('link', { name: 'Bald Eagle nest survey' }))
    expect(navigate).toHaveBeenLastCalledWith(
      '?view=datasets&page=2&dataset=oai%3Acatalogue.data.gov.bc.ca%3Aeagle-nests')
  })

  it('tells the search box and the Organisms box apart', async () => {
    stubList()
    await showPage('?view=datasets')
    expect(screen.getByRole('searchbox').placeholder).toBe(
      'Search titles, abstracts and keywords, for example wetland or Fraser River')
    openFilters()
    expect(screen.getByRole('textbox', { name: 'Organism name' }).placeholder).toBe('For example salmon or Oncorhynchus')
    expect(screen.getByText('Only matches names the record uses for living things, so salmon finds the fish but ' +
      'not Salmon Arm or the Salmon River.')).toBeTruthy()
  })

  it('turns off the browser\'s own suggestions in the search box', async () => {
    stubList()
    await showPage('?view=datasets')
    // As in the species search box: no list of past entries from the browser.
    expect(screen.getByRole('searchbox').getAttribute('autocomplete')).toBe('off')
  })

  it('turns off the browser\'s own suggestions in the Organisms box', async () => {
    stubList()
    await showPage('?view=datasets')
    openFilters()
    expect(screen.getByRole('textbox', { name: 'Organism name' }).getAttribute('autocomplete')).toBe('off')
  })

  it('says under the Access options that the checked catalogue wins, with the same two labels', async () => {
    stubList()
    await showPage('?view=datasets')
    openFilters()
    const note = screen.getByText('Where BCBN checked the original catalogue (as of 3 November 2026), the filter uses what '
      + 'that catalogue says.')
    const section = note.closest('fieldset, section, div')
    expect([...section.querySelectorAll('input[type="checkbox"]')].map((box) => box.labels[0].textContent))
      .toEqual(['Open access', 'Restricted access'])
    expect(note.previousElementSibling.textContent).toBe('Restricted access')
  })

  it("names the licence BCBN found at the original catalogue when the record has none", async () => {
    stubList()
    await showPage('?view=datasets&wider=1')
    const golden = screen.getByRole('link', { name: 'Golden eagle tracking worldwide' }).closest('li')
    expect(golden.textContent).toContain('Creative Commons Attribution 4.0 International')
    expect(golden.textContent).not.toContain('No licence in the record')
  })

  it('tags only the datasets that may include BC', async () => {
    stubList()
    await showPage('?view=datasets&q=eagle&wider=1')
    const tags = screen.getAllByText('May include BC (national or global data)')
    expect(tags).toHaveLength(1)
    expect(tags[0].closest('li').textContent).toContain('Golden eagle tracking worldwide')
  })

  it('lists the catalogues with datasets in the Filters panel by name, with no counts', async () => {
    const answer = structuredClone(LIST)
    answer.options.catalogue = [
      { value: 'zenodo.org', name: 'Zenodo', count: 9 },
      { value: 'catalogue.data.gov.bc.ca', name: 'BC Data Catalogue', count: 1 },
      { value: 'canwin', name: 'Canadian Watershed Information Network (CanWIN)', count: 5 },
      { value: 'datadryad.org', name: 'Dryad', count: 0 },
    ]
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => answer })))
    await showPage('?view=datasets')
    expect(screen.queryByText('Repository')).toBeNull()
    openFilters()
    expect(screen.getByRole('heading', { name: 'Repository' })).toBeTruthy()
    expect(screen.queryByText('Source catalogue')).toBeNull()
    const panel = screen.getByRole('form', { name: 'Filters' })
    const catalogues = [...panel.querySelector('.datasets-filter-options').querySelectorAll('label')]
    expect(catalogues.map((label) => label.textContent)).toEqual(
      ['BC Data Catalogue', 'Canadian Watershed Information Network (CanWIN)', 'Zenodo'])
    // No counts anywhere in the panel; the result count stays outside it.
    expect(panel.querySelector('.datasets-count')).toBeNull()
    expect([...panel.querySelectorAll('label')].map((l) => l.textContent).join(' ')).not.toMatch(/\d/)
    expect(screen.getByText('2 datasets')).toBeTruthy()
    expect(screen.getByText(/The datasets matching your search and filters were published from 2020 to 2021\./))
      .toBeTruthy()
  })

  it('offers relevance only with a search, and keeps the default sort out of the address', async () => {
    stubList()
    let navigate = await showPage('?view=datasets')
    const sort = screen.getByRole('combobox', { name: 'Sort by' })
    expect([...sort.options].map((o) => o.textContent)).toEqual(['Newest first', 'Oldest first', 'Title A-Z'])
    expect(sort.value).toBe('newest')
    fireEvent.change(sort, { target: { value: 'title' } })
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&sort=title')
    cleanup()
    navigate = await showPage('?view=datasets&q=eagle&sort=oldest&page=3')
    const searched = screen.getByRole('combobox', { name: 'Sort by' })
    expect([...searched.options].map((o) => o.value)).toEqual(['relevance', 'newest', 'oldest', 'title'])
    fireEvent.change(searched, { target: { value: 'relevance' } })
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=eagle')
  })

  it('counts the filters in use and clears them all, keeping the search and sort', async () => {
    stubList()
    const navigate = await showPage('?view=datasets&q=eagle&sort=title&catalogue=a&catalogue=b&organism=salmon' +
      '&mappable=1')
    expect(screen.getByRole('button', { name: 'Filters (3)' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Clear all' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=eagle&sort=title')
  })

  it('gives the full year range as the placeholders after a narrowing filter, and the results\' years under', async () => {
    const narrowed = { ...LIST, options: { ...LIST.options,
      published: { years: [{ year: 2021, count: 1 }], no_date: 0, all_years: { first: 1998, last: 2026 } } } }
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => narrowed })))
    await showPage('?view=datasets&catalogue=datadryad.org')
    openFilters()
    expect(screen.getByRole('textbox', { name: 'From' }).placeholder).toBe('1998')
    expect(screen.getByRole('textbox', { name: 'to' }).placeholder).toBe('2026')
    expect(screen.getByRole('textbox', { name: 'From' }).value).toBe('')
    expect(screen.getByText(/The datasets matching your search and filters were published from 2021 to 2021\./))
      .toBeTruthy()
  })

  it('keeps every change in the panel pending, then applies them all at once and closes', async () => {
    const urls = stubList()
    const navigate = await showPage('?view=datasets&sort=title&page=2')
    openFilters()
    expect(screen.getByText(/When the record was published, not when the data were collected/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Apply' })).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'Apply' })).toHaveLength(1)

    fireEvent.click(screen.getByRole('checkbox', { name: /^BC Data Catalogue/ }))
    fireEvent.change(screen.getByRole('textbox', { name: 'From' }), { target: { value: '2010' } })
    fireEvent.change(screen.getByRole('textbox', { name: 'Organism name' }), { target: { value: 'salmon' } })
    fireEvent.click(screen.getByRole('checkbox', { name: 'Open access' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Only datasets that can be shown on the map' }))
    // Nothing is applied or fetched yet; the counts and the button still show the applied filters.
    expect(navigate).not.toHaveBeenCalled()
    expect(urls).toHaveLength(1)
    expect(screen.getByRole('checkbox', { name: 'Open access' }).checked).toBe(true)
    expect(screen.getByRole('button', { name: 'Filters' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(navigate).toHaveBeenCalledTimes(1)
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&sort=title&catalogue=catalogue.data.gov.bc.ca' +
      '&year_from=2010&organism=salmon&access=open&mappable=1')
    expect(screen.queryByRole('form', { name: 'Filters' })).toBeNull()
  })

  it.each([
    ['Cancel', () => fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))],
    ['the Filters button', () => fireEvent.click(screen.getByRole('button', { name: /^Filters/ }))],
    ['Escape', () => fireEvent.keyDown(document, { key: 'Escape' })],
  ])('closing the panel with %s drops the pending changes', async (way, closePanel) => {
    stubList()
    const navigate = await showPage('?view=datasets&access=restricted')
    openFilters()
    fireEvent.click(screen.getByRole('checkbox', { name: 'Open access' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Organism name' }), { target: { value: 'salmon' } })
    act(closePanel)
    expect(screen.queryByRole('form', { name: 'Filters' })).toBeNull()
    expect(navigate).not.toHaveBeenCalled()
    openFilters()
    expect(screen.getByRole('checkbox', { name: 'Open access' }).checked).toBe(false)
    expect(screen.getByRole('checkbox', { name: 'Restricted access' }).checked).toBe(true)
    expect(screen.getByRole('textbox', { name: 'Organism name' }).value).toBe('')
  })

  it('applies everything when Enter is pressed in the Published or Organisms box', async () => {
    stubList()
    const navigate = await showPage('?view=datasets')
    openFilters()
    fireEvent.click(screen.getByRole('checkbox', { name: 'Open access' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'to' }), { target: { value: '2020' } })
    fireEvent.submit(screen.getByRole('textbox', { name: 'to' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&year_to=2020&access=open')
    cleanup()
    const again = await showPage('?view=datasets')
    openFilters()
    fireEvent.change(screen.getByRole('textbox', { name: 'Organism name' }), { target: { value: 'Oncorhynchus' } })
    fireEvent.submit(screen.getByRole('textbox', { name: 'Organism name' }))
    expect(again).toHaveBeenLastCalledWith('?view=datasets&organism=Oncorhynchus')
  })

  it('keeps the panel open and applies nothing while a year or organism is wrong', async () => {
    stubList()
    const navigate = await showPage('?view=datasets')
    openFilters()
    fireEvent.change(screen.getByRole('textbox', { name: 'From' }), { target: { value: '2021' } })
    fireEvent.change(screen.getByRole('textbox', { name: 'to' }), { target: { value: '2015' } })
    fireEvent.change(screen.getByRole('textbox', { name: 'Organism name' }), { target: { value: 'e' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(screen.getByText('The first year must not be after the second.')).toBeTruthy()
    expect(screen.getByText('Type at least 2 letters or digits.')).toBeTruthy()
    expect(navigate).not.toHaveBeenCalled()
  })

  it('closes without a new address when nothing changed', async () => {
    stubList()
    const navigate = await showPage('?view=datasets&access=open')
    openFilters()
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(navigate).not.toHaveBeenCalled()
    expect(screen.queryByRole('form', { name: 'Filters' })).toBeNull()
  })

  it('clears the applied filters at once with "Clear all", closing the panel', async () => {
    stubList()
    const navigate = await showPage('?view=datasets&access=open&mappable=1')
    openFilters()
    fireEvent.click(screen.getByRole('checkbox', { name: /^BC Data Catalogue/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Clear all' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets')
    expect(screen.queryByRole('form', { name: 'Filters' })).toBeNull()
  })

  it('shows the organism names of each result while the organism filter is in use', async () => {
    stubList()
    LIST.results[0].organisms = ['bald eagle', 'Haliaeetus leucocephalus']
    await showPage('?view=datasets&organism=haliaeetus')
    expect(screen.getByText('Organisms: bald eagle, Haliaeetus leucocephalus')).toBeTruthy()
    delete LIST.results[0].organisms
  })

  it('shows the species filter as a chip naming the species, which removes it', async () => {
    const urls = stubList()
    LIST.filters = { species: { specieskey: '49JFH', requested_key: '49JFH', merged_from: null,
      col_name: 'Oncorhynchus nerka', english_name: 'Sockeye Salmon' } }
    const navigate = await showPage('?view=datasets&species=49JFH&q=lake')
    delete LIST.filters
    expect(urls[0]).toContain('species=49JFH')
    const chip = screen.getByText(/^Species:/)
    expect(chip.textContent).toBe('Species: Sockeye Salmon (Oncorhynchus nerka)')
    expect(chip.querySelector('i').textContent).toBe('Oncorhynchus nerka')
    // The species is not one of the Filters panel's filters.
    expect(screen.getByRole('button', { name: 'Filters' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Remove the species filter (Sockeye Salmon (Oncorhynchus nerka))' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=lake')
  })

  it('shows the key until the answer names the species, and "Clear all" keeps the species', async () => {
    stubList()
    let navigate = await showPage('?view=datasets&species=4LVR5')
    expect(screen.getByText(/^Species:/).textContent).toBe('Species: 4LVR5')
    // With no filter of the panel in use, there is nothing for "Clear all" to clear.
    expect(screen.queryByRole('button', { name: 'Clear all' })).toBeNull()
    cleanup()
    navigate = await showPage('?view=datasets&species=4LVR5&access=open')
    fireEvent.click(screen.getByRole('button', { name: 'Clear all' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&species=4LVR5')
  })

  it('says the Organisms filter matches names as written, and where the linked species are', async () => {
    stubList()
    await showPage('?view=datasets')
    openFilters()
    expect(screen.getByText('Matches the names as written in each record. To see the datasets linked to a species, ' +
      'open its card on the species map.')).toBeTruthy()
  })

  it('does not send a search that is too short', async () => {
    stubList()
    const navigate = await showPage('?view=datasets')
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'e' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(navigate).not.toHaveBeenCalled()
    expect(screen.getByText('Type at least 2 letters or digits.')).toBeTruthy()
  })

  it('removes the search as soon as the box is emptied, but waits for Enter for new text', async () => {
    stubList()
    const navigate = await showPage('?view=datasets&q=eagle&catalogue=a&sort=title&page=2')
    const box = screen.getByRole('searchbox')
    fireEvent.change(box, { target: { value: 'eagl' } })
    expect(navigate).not.toHaveBeenCalled()
    // Deleting the text, or the browser's clear button, which also leaves the box empty.
    fireEvent.change(box, { target: { value: '' } })
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&sort=title&catalogue=a')
    fireEvent.change(box, { target: { value: 'salmon' } })
    expect(navigate).toHaveBeenCalledTimes(1)
  })

  it('does nothing when an empty box is emptied again, and says nothing about a too short search', async () => {
    stubList()
    const navigate = await showPage('?view=datasets')
    const box = screen.getByRole('searchbox')
    fireEvent.change(box, { target: { value: 'e' } })
    fireEvent.submit(box)
    expect(screen.getByText(/Type at least/)).toBeTruthy()
    fireEvent.change(box, { target: { value: '' } })
    expect(screen.queryByText(/Type at least/)).toBeNull()
    expect(navigate).not.toHaveBeenCalled()
  })

  it('keeps the box in use while the search is removed, and shows a search applied from outside', async () => {
    stubList()
    const navigate = vi.fn()
    const { rerender } = render(<DatasetsPage search="?view=datasets&q=eagle" navigate={navigate} />)
    await act(async () => {})
    const box = screen.getByRole('searchbox')
    box.focus()
    fireEvent.change(box, { target: { value: '' } })
    rerender(<DatasetsPage search="?view=datasets" navigate={navigate} />)
    await act(async () => {})
    expect(screen.getByRole('searchbox')).toBe(box)
    expect(document.activeElement).toBe(box)
    rerender(<DatasetsPage search="?view=datasets&q=salmon" navigate={navigate} />)
    await act(async () => {})
    expect(box.value).toBe('salmon')
  })

  it('falls back from relevance to newest when the search is removed', async () => {
    stubList()
    let navigate = await showPage('?view=datasets&q=eagle&sort=relevance')
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: '' } })
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets')
    cleanup()
    navigate = await showPage('?view=datasets&q=eagle&sort=oldest')
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: '' } })
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&sort=oldest')
  })

  // The text of each chip above the results, in order.
  function chipTexts() {
    return [...document.querySelectorAll('.datasets-chip')].map((chip) => chip.firstChild.textContent)
  }

  it('shows each word of the applied search as its own chip, as typed, each once', async () => {
    stubList()
    await showPage('?view=datasets')
    expect(document.querySelector('.datasets-chips')).toBeNull()
    cleanup()
    await showPage(`?view=datasets&q=${encodeURIComponent('Salmon  wetland salmon, Douglas-fir')}&species=4LVR5`)
    expect(chipTexts()).toEqual(['Search: “Salmon”', 'Search: “wetland”', 'Search: “Douglas”', 'Search: “fir”',
      'Species: 4LVR5'])
  })

  it('removes one word with its chip, searching again with the others and showing them in the box', async () => {
    stubList()
    const navigate = vi.fn()
    const { rerender } = render(<DatasetsPage search="?view=datasets&q=salmon%20Wetland%20salmon&access=open&page=2"
      navigate={navigate} />)
    await act(async () => {})
    fireEvent.click(screen.getByRole('button', { name: 'Remove salmon from the search' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=Wetland&access=open')
    rerender(<DatasetsPage search="?view=datasets&q=Wetland&access=open" navigate={navigate} />)
    await act(async () => {})
    expect(screen.getByRole('searchbox').value).toBe('Wetland')
    expect(chipTexts()).toEqual(['Search: “Wetland”'])
  })

  it('treats what is left as no search when it is too short, and the last chip clears the search', async () => {
    stubList()
    let navigate = await showPage('?view=datasets&q=salmon%20b&sort=relevance')
    fireEvent.click(screen.getByRole('button', { name: 'Remove salmon from the search' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets')
    cleanup()
    navigate = await showPage('?view=datasets&q=eagle&sort=relevance&species=4LVR5')
    fireEvent.click(screen.getByRole('button', { name: 'Remove eagle from the search' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&species=4LVR5')
  })

  it('"Clear all" clears only the Filters panel, keeping the search, sort and species chips', async () => {
    stubList()
    const navigate = await showPage('?view=datasets&q=bald%20eagle&sort=oldest&access=open&organism=haliaeetus' +
      '&species=4LVR5')
    fireEvent.click(screen.getByRole('button', { name: 'Clear all' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=bald+eagle&sort=oldest&species=4LVR5')
  })

  // Answers every request with LIST as one page of `pages`.
  function stubPages(pages) {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200,
      json: async () => ({ ...LIST, total: pages * 20, pages }) })))
  }

  // What the page buttons show, in order: the text of each button and gap.
  function pageRow() {
    const nav = screen.getByRole('navigation', { name: 'Pages of results' })
    return [...nav.children].map((item) => item.textContent)
  }

  it('shows numbered page buttons, the current one marked and highlighted', async () => {
    stubPages(64)
    await showPage('?view=datasets&page=10')
    expect(pageRow()).toEqual(['« Previous', '1', '...', '9', '10', '11', '...', '64', 'Next »'])
    const current = screen.getByRole('button', { name: 'Page 10' })
    expect(current.getAttribute('aria-current')).toBe('page')
    expect(current.className).toBe('datasets-page-number current')
    expect(screen.getByRole('button', { name: 'Page 9' }).getAttribute('aria-current')).toBeNull()
    expect(screen.getByRole('button', { name: 'Previous page' }).disabled).toBe(false)
    expect(screen.getByRole('button', { name: 'Next page' }).disabled).toBe(false)
  })

  it('disables Previous on the first page and Next on the last', async () => {
    stubPages(64)
    await showPage('?view=datasets')
    expect(pageRow()).toEqual(['« Previous', '1', '2', '3', '4', '5', '...', '64', 'Next »'])
    expect(screen.getByRole('button', { name: 'Previous page' }).disabled).toBe(true)
    cleanup()
    await showPage('?view=datasets&page=64')
    expect(pageRow()).toEqual(['« Previous', '1', '...', '60', '61', '62', '63', '64', 'Next »'])
    expect(screen.getByRole('button', { name: 'Next page' }).disabled).toBe(true)
  })

  it('goes to a page, keeping the search and filters, and back to the top of the list', async () => {
    stubPages(64)
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    const navigate = await showPage('?view=datasets&q=eagle&access=open&page=10')
    fireEvent.click(screen.getByRole('button', { name: 'Page 64' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=eagle&access=open&page=64')
    expect(scrolled).toHaveBeenCalledWith({ block: 'start' })
    expect(scrolled.mock.contexts[0].textContent).toMatch(/^1,280 datasets/)
    fireEvent.click(screen.getByRole('button', { name: 'Next page' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=eagle&access=open&page=11')
    fireEvent.click(screen.getByRole('button', { name: 'Page 1' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&q=eagle&access=open')
    // The current page goes nowhere.
    fireEvent.click(screen.getByRole('button', { name: 'Page 10' }))
    expect(navigate).toHaveBeenCalledTimes(3)
    delete Element.prototype.scrollIntoView
  })

  it('shows fewer numbers when the list is narrow, as on a phone', async () => {
    stubPages(64)
    // A stand-in ResizeObserver that reports a narrow list at once.
    vi.stubGlobal('ResizeObserver', class {
      constructor(callback) {
        this.callback = callback
      }

      observe() {
        this.callback([{ contentRect: { width: 343 } }])
      }

      disconnect() {}
    })
    await showPage('?view=datasets&page=10')
    expect(pageRow()).toEqual(['« Previous', '1', '...', '10', '...', '64', 'Next »'])
  })

  it('shows no page buttons for a single page', async () => {
    stubPages(1)
    await showPage('?view=datasets')
    expect(screen.queryByRole('navigation', { name: 'Pages of results' })).toBeNull()
  })

  it('says so when the API does not answer', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    await showPage('?view=datasets')
    expect(screen.getByText(/the site's API did not answer/)).toBeTruthy()
  })
})

describe("the Datasets page's Download CSV button", () => {
  // The page's download link.
  function downloadLink() {
    return screen.queryByRole('link', { name: 'Download these datasets as a CSV file' })
  }

  it('downloads the whole list for the search and filters, never one page of it', async () => {
    stubList()
    await showPage('?view=datasets&q=salmon&sort=title&access=open&page=2')
    expect(downloadLink().getAttribute('href'))
      .toBe('/api/export/datasets?q=salmon&sort=title&access=open&frontend_group=bc_data')
    expect(screen.queryByText(/lines of notes|read\.csv/)).toBe(null)
  })

  it('is greyed out while a new list loads and when nothing matches, and gone after an error', async () => {
    // The first list arrives; the second never does.
    let calls = 0
    vi.stubGlobal('fetch', vi.fn((url) => {
      // The footer's /api/meta request is answered and not counted.
      if (url === '/api/meta') {
        return Promise.resolve({ ok: true, status: 200, json: async () => META })
      }
      calls += 1
      return calls === 1 ? Promise.resolve({ ok: true, status: 200, json: async () => LIST }) : new Promise(() => {})
    }))
    const { rerender } = render(<DatasetsPage search="?view=datasets" navigate={vi.fn()} />)
    await act(async () => {})
    expect(downloadLink().getAttribute('aria-disabled')).toBe(null)
    rerender(<DatasetsPage search="?view=datasets&q=eagle" navigate={vi.fn()} />)
    await act(async () => {})
    expect(downloadLink().getAttribute('aria-disabled')).toBe('true')
    expect(downloadLink().hasAttribute('href')).toBe(false)
    cleanup()

    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: true, status: 200, json: async () => ({ ...LIST, total: 0, pages: 0, results: [] }),
    })))
    await showPage('?view=datasets&q=nothing')
    expect(downloadLink().getAttribute('aria-disabled')).toBe('true')
    cleanup()

    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 500, json: async () => ({ detail: 'broken' }) })))
    await showPage('?view=datasets')
    expect(downloadLink()).toBe(null)
  })
})

describe('the Datasets page with DataONE datasets', () => {
  // The list with a DataONE record that has no issued date but an
  // added_to_dataone day, and one with an issued date.
  function dataoneList() {
    const answer = structuredClone(LIST)
    answer.results = [
      { ...LIST.results[0], catalogue: 'Lunaris' },
      { id: 'https://pasta.lternet.edu/package/metadata/eml/edi/1014/1', title: 'Willow leaf traits', issued: '',
        added_to_dataone: '2021-03-02', catalogue: 'DataONE', source_name: 'Dryad', frontend_group: 'bc_data',
        licences: [] },
      { id: '{0B421D34-F76B-4E5B-9FDF-679E8C57C5A3}', title: 'Ocean temperatures', issued: '2010-01-01',
        added_to_dataone: '', catalogue: 'DataONE', source_name: 'NCEI', frontend_group: 'bc_data', licences: [] },
    ]
    vi.stubGlobal('fetch', vi.fn(async (url) => ({
      ok: true, status: 200, json: async () => (url === '/api/meta' ? META : answer),
    })))
  }

  it('says both catalogues in the intro', async () => {
    stubList()
    await showPage('?view=datasets')
    expect(screen.getByText(/gathered by Lunaris and DataONE/).textContent.replace(/\s+/g, ' ')).toBe(
      'Datasets from research and government catalogues, gathered by Lunaris and DataONE. Find one and follow '
      + 'its link to view and download it on the original site.')
  })

  it('says, right under the intro, that the list is of datasets, not species records', async () => {
    stubList()
    await showPage('?view=datasets')
    const note = screen.getByText(/not individual species records/)
    expect(note.textContent).toBe('These are research datasets about BC, not individual species records.')
    // Same muted style as the intro, and the paragraph just after it.
    expect(note.className).toBe('datasets-intro')
    expect(note.previousElementSibling.textContent).toMatch(/^\s*Datasets from research/)
  })

  it('names each repository with its catalogue, and gives "Added to DataONE" only when there is no published date', async () => {
    dataoneList()
    await showPage('?view=datasets')
    const metas = [...document.querySelectorAll('.dataset-item .dataset-meta')].map((p) => p.textContent)
    expect(metas).toEqual([
      'BC Data Catalogue (via Lunaris) · Published 1 May 2020 · Open Government Licence - British Columbia',
      'Dryad (via DataONE) · Added to DataONE: 2021-03-02 · No licence in the record',
      'NCEI (via DataONE) · Published 1 January 2010 · No licence in the record',
    ])
  })

  it('links each DataONE dataset with its id kept whole in the address, "//" and braces included', async () => {
    dataoneList()
    await showPage('?view=datasets')
    const titles = screen.getAllByRole('link').filter((link) => link.classList.contains('dataset-item-title'))
    const ids = titles.map((link) => new URLSearchParams(link.getAttribute('href')).get('dataset'))
    expect(ids).toEqual(['oai:catalogue.data.gov.bc.ca:eagle-nests',
      'https://pasta.lternet.edu/package/metadata/eml/edi/1014/1', '{0B421D34-F76B-4E5B-9FDF-679E8C57C5A3}'])
  })

  it('opens a shared link to a DataONE dataset whose id has "//", asking the API by ?id=', async () => {
    const urls = []
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      urls.push(url)
      return { ok: true, status: 200, json: async () => (url === '/api/meta' ? META : LIST) }
    }))
    const id = 'https://pasta.lternet.edu/package/metadata/eml/edi/1014/1'
    await showPage(`?view=datasets&dataset=${encodeURIComponent(id)}`)
    expect(urls).toContain(`/api/dataset?id=${encodeURIComponent(id)}`)
  })

  it('offers No access information as a third access option, with a note saying DataONE datasets are under it', async () => {
    const answer = structuredClone(LIST)
    answer.options.access = [{ value: 'open', count: 1950 }, { value: 'restricted', count: 358 },
      { value: 'none', count: 984 }]
    vi.stubGlobal('fetch', vi.fn(async (url) => ({
      ok: true, status: 200, json: async () => (url === '/api/meta' ? META : answer),
    })))
    const navigate = await showPage('?view=datasets')
    openFilters()
    const panel = screen.getByRole('form', { name: 'Filters' })
    const labels = [...panel.querySelectorAll('.datasets-filter-option span')].map((span) => span.textContent)
    expect(labels.slice(-4, -1)).toEqual(['Open access', 'Restricted access', 'No access information'])
    expect(screen.getByText("DataONE datasets don't include access information; they are listed under No access "
      + 'information.')).toBeTruthy()
    fireEvent.click(screen.getByLabelText('No access information'))
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets&access=none')
  })

  it('reads access=none from the page address and asks the API for it', async () => {
    const urls = stubList()
    await showPage('?view=datasets&access=none&access=open')
    expect(urls[0]).toContain('access=none')
    expect(urls[0]).toContain('access=open')
  })
})

// The page tells the site when its first list has loaded, so the splash
// screen can go (see Splash.jsx).
describe('telling the site the page is ready', () => {
  it('says so once, when the first list has loaded', async () => {
    stubList()
    const onReady = vi.fn()
    const { rerender } = render(<DatasetsPage search="?view=datasets" navigate={vi.fn()} onReady={onReady} />)
    await act(async () => {})
    expect(screen.getByText('2 datasets')).toBeTruthy()
    expect(onReady).toHaveBeenCalledTimes(1)
    // A new search loads a new list, but the page was ready already.
    rerender(<DatasetsPage search="?view=datasets&q=eagle" navigate={vi.fn()} onReady={onReady} />)
    await act(async () => {})
    expect(onReady).toHaveBeenCalledTimes(1)
  })

  it('does not say so while the list is loading, and says so if it fails', async () => {
    let fail
    vi.stubGlobal('fetch', vi.fn((url) => (url === '/api/meta'
      ? Promise.resolve({ ok: true, status: 200, json: async () => META })
      : new Promise((resolve, reject) => { fail = reject }))))
    const onReady = vi.fn()
    render(<DatasetsPage search="?view=datasets" navigate={vi.fn()} onReady={onReady} />)
    await act(async () => {})
    expect(onReady).not.toHaveBeenCalled()
    await act(async () => fail(new TypeError('Failed to fetch')))
    expect(onReady).toHaveBeenCalledTimes(1)
  })
})
