// What it checks: Each web address opens the right page (home, map, Datasets),
//   and the top bar and its links switch between pages correctly.
// Tests: frontend/src/Site.jsx, frontend/src/route.js
// Test data: none; the map page and the Datasets page are stand-ins.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/Site.test.jsx

import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

// The two pages swapped for stand-ins, so only the top bar, the home page
// and the switching between pages are tested here.
vi.mock('../src/App', () => ({
  // A stand-in for the species map page that shows the address it was given.
  default: function App({ search }) {
    return <p>The species map{search && ` for ${search}`}</p>
  },
}))
vi.mock('../src/DatasetsPage', () => ({
  // A stand-in for the Datasets page that shows the address it was given.
  default: function DatasetsPage({ search }) {
    return <p>Datasets for {search}</p>
  },
}))

// Imported after the stand-ins above, which vitest puts in place first.
import Site from '../src/Site'

// The home page's heading, as homeText.js has it.
const HOME_HEADING = 'Explore biodiversity data for British Columbia'

afterEach(() => {
  cleanup()
  window.history.replaceState(null, '', '/')
})

// Opens the site at an address ('' for none).
function openSite(search) {
  window.history.replaceState(null, '', `/${search}`)
  render(<Site />)
}

// The top bar (the "Pages" navigation).
function topBar() {
  return screen.getByRole('navigation', { name: 'Pages' })
}

// A link in the top bar, by its words.
function topBarLink(name) {
  return within(topBar()).getByRole('link', { name })
}

// Says whether the home page is showing: its one heading.
function homeShown() {
  return screen.queryByRole('heading', { level: 1, name: HOME_HEADING }) !== null
}

// Goes back or forward to an address, as the browser's buttons would.
function popTo(search) {
  act(() => {
    window.history.replaceState(null, '', `/${search}`)
    window.dispatchEvent(new PopStateEvent('popstate'))
  })
}

describe('the home page', () => {
  it('opens for the address with no query, with the home links marked and no tab marked', () => {
    openSite('')
    expect(homeShown()).toBe(true)
    expect(screen.queryByText(/The species map/)).toBeNull()
    expect(topBarLink('BC Biodiversity').getAttribute('aria-current')).toBe('page')
    expect(topBarLink('Home').getAttribute('aria-current')).toBe('page')
    for (const tab of ['Species map', 'Datasets', 'Indigenous data sovereignty']) {
      expect(topBarLink(tab).getAttribute('aria-current')).toBeNull()
    }
  })

  it('opens for an unknown view or a link carrying only tracking parameters', () => {
    openSite('?view=other')
    expect(homeShown()).toBe(true)
    cleanup()
    openSite('?utm_source=newsletter')
    expect(homeShown()).toBe(true)
  })

  it('has a big link to the species map at ?view=map, which opens it in place', () => {
    openSite('')
    const button = screen.getByRole('link', { name: 'Explore species occurrences' })
    expect(button.getAttribute('href')).toBe('?view=map')
    fireEvent.click(button)
    expect(window.location.search).toBe('?view=map')
    expect(screen.getByText('The species map for ?view=map')).toBeTruthy()
    expect(topBarLink('Species map').getAttribute('aria-current')).toBe('page')
  })

  it('has a big link to the Datasets page, which opens it in place', () => {
    openSite('')
    const button = screen.getByRole('link', { name: 'Browse research datasets' })
    expect(button.getAttribute('href')).toBe('?view=datasets')
    fireEvent.click(button)
    expect(window.location.search).toBe('?view=datasets')
    expect(screen.getByText('Datasets for ?view=datasets')).toBeTruthy()
  })

  it('has a smaller link to the Indigenous data sovereignty page', () => {
    openSite('')
    const link = within(screen.getByRole('main')).getByRole('link', { name: 'Indigenous data sovereignty' })
    expect(link.getAttribute('href')).toBe('?view=indigenous')
    fireEvent.click(link)
    expect(window.location.search).toBe('?view=indigenous')
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Indigenous data on this site')
  })

  it('is where the back button returns from the map', () => {
    openSite('')
    fireEvent.click(screen.getByRole('link', { name: 'Explore species occurrences' }))
    expect(homeShown()).toBe(false)
    popTo('')
    expect(homeShown()).toBe(true)
  })
})

describe('the links home in the top bar', () => {
  it('"BC Biodiversity" links home from every page, and opens it in place', () => {
    for (const search of ['?view=map', '?species=49JFH', '?view=datasets', '?view=indigenous']) {
      openSite(search)
      const name = topBarLink('BC Biodiversity')
      expect(name.getAttribute('href'), search).toBe('/')
      fireEvent.click(name)
      expect(window.location.search, search).toBe('')
      expect(homeShown(), search).toBe(true)
      cleanup()
    }
  })

  it('the short "Home" link for narrow screens does the same', () => {
    openSite('?species=49JFH&cell=872800b30ffffff')
    const home = topBarLink('Home')
    expect(home.getAttribute('href')).toBe('/')
    expect(home.className).toContain('top-bar-home')
    fireEvent.click(home)
    expect(window.location.search).toBe('')
    expect(homeShown()).toBe(true)
  })

  it('come first in the top bar, before the tabs', () => {
    openSite('?view=map')
    const links = within(topBar()).getAllByRole('link').map((link) => link.textContent)
    expect(links).toEqual(['BC Biodiversity', 'Home', 'Species map', 'Datasets', 'Indigenous data sovereignty'])
  })
})

describe('old links into the map', () => {
  // Links shared before the home page existed (Dec 15, 2026) name what is
  // open on the map, with no view=, and must open the map exactly as before.
  it('open the species map with the address unchanged: species, hexagon, area, rank, years, reserves', () => {
    for (const old of [
      '?species=49JFH',
      '?cell=872800b30ffffff',
      '?species=59PMB&cell=872800b30ffffff',
      '?area=-120.6,50.55,-120.1,50.8&area_res=6',
      '?area=b:-120.6,50.55,-120.1,50.8;b:-123,53.8,-122.5,54&area_panel=closed',
      '?rank=genus&kingdom=Animalia&phylum=Chordata&class=Aves&order=Passeriformes&family=Turdidae&genus=Turdus',
      '?year_from=2000&year_to=2010',
      '?reserves=off',
    ]) {
      openSite(old)
      expect(screen.getByText(`The species map for ${old}`), old).toBeTruthy()
      expect(window.location.search, old).toBe(old)
      expect(topBarLink('Species map').getAttribute('aria-current'), old).toBe('page')
      expect(homeShown(), old).toBe(false)
      cleanup()
    }
  })

  it('gives the species map the address, so a card can be opened from it and the back button returns to it', () => {
    openSite('?species=49JFH')
    expect(screen.getByText('The species map for ?species=49JFH')).toBeTruthy()
    act(() => {
      window.history.pushState(null, '', '/?view=datasets&species=49JFH')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(screen.getByText('Datasets for ?view=datasets&species=49JFH')).toBeTruthy()
    popTo('?species=49JFH')
    expect(screen.getByText('The species map for ?species=49JFH')).toBeTruthy()
  })
})

describe('the top bar', () => {
  it('switches from the home page to the datasets, then to the plain map at ?view=map', () => {
    openSite('')
    fireEvent.click(topBarLink('Datasets'))
    expect(screen.getByText('Datasets for ?view=datasets')).toBeTruthy()
    expect(window.location.search).toBe('?view=datasets')

    fireEvent.click(topBarLink('Species map'))
    expect(screen.getByText('The species map for ?view=map')).toBeTruthy()
    expect(window.location.search).toBe('?view=map')
  })

  it('follows the back button', () => {
    openSite('?view=datasets&q=eagle')
    expect(screen.getByText('Datasets for ?view=datasets&q=eagle')).toBeTruthy()
    popTo('?view=map')
    expect(screen.getByText('The species map for ?view=map')).toBeTruthy()
    popTo('')
    expect(homeShown()).toBe(true)
  })

  it('links to the Indigenous data page after Datasets, and opens it', () => {
    openSite('?view=map')
    fireEvent.click(topBarLink('Indigenous data sovereignty'))
    expect(window.location.search).toBe('?view=indigenous')
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Indigenous data on this site')
    expect(topBarLink('Indigenous data sovereignty').getAttribute('aria-current')).toBe('page')
  })

  // The tab was renamed from "Indigenous data" (Diane, Dec 11, 2026); its
  // address was not, so a link saved before the rename still opens the
  // page, with the renamed tab marked as the page shown. The page keeps its
  // own heading.
  it('names the tab "Indigenous data sovereignty", and an old ?view=indigenous link still opens the page', () => {
    openSite('?view=indigenous')
    const tab = topBarLink('Indigenous data sovereignty')
    expect(tab.getAttribute('href')).toBe('?view=indigenous')
    expect(tab.getAttribute('aria-current')).toBe('page')
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Indigenous data on this site')
    // No link keeps the old name.
    expect(screen.queryByRole('link', { name: 'Indigenous data' })).toBeNull()
  })

  it('keeps ?view=datasets as it was', () => {
    openSite('?view=datasets&q=eagle&page=2')
    expect(screen.getByText('Datasets for ?view=datasets&q=eagle&page=2')).toBeTruthy()
    expect(topBarLink('Datasets').getAttribute('aria-current')).toBe('page')
  })
})

describe("the top bar's links", () => {
  it('point to the page a plain click opens: the page shown as it is, the others plain', () => {
    // The species map with a species open, the reserve layer off and years.
    const here = '?species=49JFH&year_from=2000&year_to=2010&reserves=off'
    openSite(here)
    // A plain click on the page shown changes nothing, so its link (opened
    // in a new tab or copied) is the address as it is.
    const speciesMap = topBarLink('Species map')
    expect(speciesMap.getAttribute('href')).toBe(here)
    fireEvent.click(speciesMap)
    expect(window.location.search).toBe(here)
    // The other pages open plain, as a plain click opens them.
    expect(topBarLink('Datasets').getAttribute('href')).toBe('?view=datasets')
    expect(topBarLink('Indigenous data sovereignty').getAttribute('href')).toBe('?view=indigenous')
    fireEvent.click(topBarLink('Datasets'))
    expect(window.location.search).toBe('?view=datasets')
  })

  it('send the Species map tab to ?view=map from the home page, and home to the bare address', () => {
    openSite('')
    expect(topBarLink('Species map').getAttribute('href')).toBe('?view=map')
    expect(topBarLink('Datasets').getAttribute('href')).toBe('?view=datasets')
    // On the home page, its own links point to the address as it is.
    expect(topBarLink('BC Biodiversity').getAttribute('href')).toBe('/')
  })

  it('open in a new tab untouched with a modifier key: the page does not switch', () => {
    openSite('')
    fireEvent.click(topBarLink('Datasets'), { metaKey: true })
    expect(window.location.search).toBe('')
    expect(homeShown()).toBe(true)
  })
})
