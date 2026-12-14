import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

// The two pages swapped for stand-ins, so only the top bar and the switching
// between pages are tested here.
vi.mock('./App', () => ({
  // A stand-in for the species map page that shows the address it was given.
  default: function App({ search }) {
    return <p>The species map{search && ` for ${search}`}</p>
  },
}))
vi.mock('./DatasetsPage', () => ({
  // A stand-in for the Datasets page that shows the address it was given.
  default: function DatasetsPage({ search }) {
    return <p>Datasets for {search}</p>
  },
}))

// Imported after the stand-ins above, which vitest puts in place first.
import Site from './Site'

afterEach(() => {
  cleanup()
  window.history.replaceState(null, '', '/')
})

describe('links between the pages', () => {
  it('gives the species map the address, so a card can be opened from it and the back button returns to it', () => {
    window.history.replaceState(null, '', '/?species=49JFH')
    render(<Site />)
    expect(screen.getByText('The species map for ?species=49JFH')).toBeTruthy()
    act(() => {
      window.history.pushState(null, '', '/?view=datasets&species=49JFH')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(screen.getByText('Datasets for ?view=datasets&species=49JFH')).toBeTruthy()
    act(() => {
      window.history.replaceState(null, '', '/?species=49JFH')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(screen.getByText('The species map for ?species=49JFH')).toBeTruthy()
  })
})

describe('the top bar', () => {
  it('opens on the species map, unchanged, and switches to the datasets and back', () => {
    render(<Site />)
    expect(screen.getByText('The species map')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Species map' }).getAttribute('aria-current')).toBe('page')

    fireEvent.click(screen.getByRole('link', { name: 'Datasets' }))
    expect(screen.getByText('Datasets for ?view=datasets')).toBeTruthy()
    expect(window.location.search).toBe('?view=datasets')

    fireEvent.click(screen.getByRole('link', { name: 'Species map' }))
    expect(screen.getByText('The species map')).toBeTruthy()
    expect(window.location.search).toBe('')
  })

  it('follows the back button', () => {
    window.history.replaceState(null, '', '/?view=datasets&q=eagle')
    render(<Site />)
    expect(screen.getByText('Datasets for ?view=datasets&q=eagle')).toBeTruthy()
    act(() => {
      window.history.replaceState(null, '', '/')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(screen.getByText('The species map')).toBeTruthy()
  })

  it('links to the Indigenous data page after Datasets, and opens it', () => {
    render(<Site />)
    const links = screen.getAllByRole('link').map((link) => link.textContent)
    expect(links).toEqual(['Species map', 'Datasets', 'Indigenous data sovereignty'])
    fireEvent.click(screen.getByRole('link', { name: 'Indigenous data sovereignty' }))
    expect(window.location.search).toBe('?view=indigenous')
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Indigenous data on this site')
    expect(screen.getByRole('link', { name: 'Indigenous data sovereignty' }).getAttribute('aria-current'))
      .toBe('page')
  })

  // The tab was renamed from "Indigenous data" (Diane, Dec 11, 2026); its
  // address was not, so a link saved before the rename still opens the
  // page, with the renamed tab marked as the page shown. The page keeps its
  // own heading.
  it('names the tab "Indigenous data sovereignty", and an old ?view=indigenous link still opens the page', () => {
    window.history.replaceState(null, '', '/?view=indigenous')
    render(<Site />)
    const tab = screen.getByRole('link', { name: 'Indigenous data sovereignty' })
    expect(tab.getAttribute('href')).toBe('?view=indigenous')
    expect(tab.getAttribute('aria-current')).toBe('page')
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Indigenous data on this site')
    // No link keeps the old name.
    expect(screen.queryByRole('link', { name: 'Indigenous data' })).toBeNull()
  })
})

describe("the top bar's links", () => {
  it('point to the page a plain click opens: the page shown as it is, the others plain', () => {
    // The species map with a species open, the reserve layer off and years.
    const here = '?species=49JFH&year_from=2000&year_to=2010&reserves=off'
    window.history.replaceState(null, '', `/${here}`)
    render(<Site />)
    // A plain click on the page shown changes nothing, so its link (opened
    // in a new tab or copied) is the address as it is.
    const speciesMap = screen.getByRole('link', { name: 'Species map' })
    expect(speciesMap.getAttribute('href')).toBe(here)
    fireEvent.click(speciesMap)
    expect(window.location.search).toBe(here)
    // The other pages open plain, as a plain click opens them.
    expect(screen.getByRole('link', { name: 'Datasets' }).getAttribute('href')).toBe('?view=datasets')
    expect(screen.getByRole('link', { name: 'Indigenous data sovereignty' }).getAttribute('href'))
      .toBe('?view=indigenous')
    fireEvent.click(screen.getByRole('link', { name: 'Datasets' }))
    expect(window.location.search).toBe('?view=datasets')
  })

  it('look as before on a plain page', () => {
    render(<Site />)
    expect(screen.getByRole('link', { name: 'Species map' }).getAttribute('href')).toBe('/')
    expect(screen.getByRole('link', { name: 'Datasets' }).getAttribute('href')).toBe('?view=datasets')
  })
})
