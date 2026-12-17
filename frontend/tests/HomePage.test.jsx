// What it checks: The home page shows its texts word for word and in order,
//   with working links to the map, the Datasets page and the Indigenous data
//   sovereignty page.
// Tests: frontend/src/HomePage.jsx, frontend/src/homeText.js
// Test data: none; the page switch (navigate) is a stand-in.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/HomePage.test.jsx

import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import HomePage from '../src/HomePage'
import {
  HOME_DATASETS_BUTTON, HOME_DATASETS_LINE, HOME_INDIGENOUS_LINE, HOME_INDIGENOUS_LINK, HOME_LINK_TEXT,
  HOME_MAP_BUTTON, HOME_MAP_LINE, HOME_TAGLINE, HOME_TITLE,
} from '../src/homeText'

afterEach(cleanup)

// Shows the home page with a stand-in navigate, and returns it.
function showHome() {
  const navigate = vi.fn()
  const { container } = render(<HomePage navigate={navigate} />)
  return { navigate, container }
}

// The home page's texts, checked word for word, so any change to the
// wording (a draft for Evan to review) is a deliberate one.
describe("the home page's words", () => {
  it('are the draft texts, word for word', () => {
    expect(HOME_TITLE).toBe('Explore biodiversity data for British Columbia')
    expect(HOME_TAGLINE).toBe(
      'See where species have been recorded in BC, find research datasets, and go straight to the original data.')
    expect(HOME_MAP_BUTTON).toBe('Explore species occurrences')
    expect(HOME_MAP_LINE).toBe('Search a species or click a hexagon to see what has been recorded there. '
      + 'The maps show where people have recorded wildlife, not species ranges.')
    expect(HOME_DATASETS_BUTTON).toBe('Browse research datasets')
    expect(HOME_DATASETS_LINE).toBe(
      'Find research datasets about BC and follow the link to the repository that holds the data.')
    expect(HOME_INDIGENOUS_LINK).toBe('Indigenous data sovereignty')
    expect(HOME_INDIGENOUS_LINE).toBe(
      'Read how we approach Indigenous data and First Nations reserve land on this site.')
    expect(HOME_LINK_TEXT).toBe('Home')
  })

  it('show on the page in order: heading, tagline, the two buttons with their lines, the Indigenous link', () => {
    const { container } = showHome()
    // The page's text without the picture (the SVG's own line breaks).
    const main = screen.getByRole('main').cloneNode(true)
    main.querySelector('.home-picture').remove()
    expect(main.textContent).toBe(HOME_TITLE + HOME_TAGLINE + HOME_MAP_BUTTON + HOME_MAP_LINE
      + HOME_DATASETS_BUTTON + HOME_DATASETS_LINE + HOME_INDIGENOUS_LINK + HOME_INDIGENOUS_LINE)
    expect(container.querySelector('.home-tagline').textContent).toBe(HOME_TAGLINE)
  })
})

describe('the home page', () => {
  it('has a single h1, the title, on the dark blue band with the picture of BC', () => {
    const { container } = showHome()
    const headings = screen.getAllByRole('heading', { level: 1 })
    expect(headings).toHaveLength(1)
    expect(headings[0].textContent).toBe(HOME_TITLE)
    const hero = container.querySelector('.home-hero')
    expect(hero.contains(headings[0])).toBe(true)
    // The picture is the BC hexagons SVG, decoration hidden from screen readers.
    const picture = hero.querySelector('.home-picture')
    expect(picture.getAttribute('aria-hidden')).toBe('true')
    expect(picture.querySelector('svg')).not.toBeNull()
    // A logo, not data (Lucia, Dec 15, 2026): every hexagon the same colour,
    // so no part of the picture has a fill of its own.
    expect(picture.querySelectorAll('svg [fill]')).toHaveLength(0)
    expect(picture.querySelector('svg').getAttribute('fill')).toMatch(/^#[0-9a-f]{6}$/)
  })

  it('makes the two big buttons real links, each described by the line under it', () => {
    showHome()
    const cases = [
      [HOME_MAP_BUTTON, '?view=map', HOME_MAP_LINE],
      [HOME_DATASETS_BUTTON, '?view=datasets', HOME_DATASETS_LINE],
    ]
    for (const [name, href, line] of cases) {
      const link = screen.getByRole('link', { name })
      expect(link.tagName).toBe('A')
      expect(link.getAttribute('href')).toBe(href)
      expect(link.className).toBe('home-button')
      const lineId = link.getAttribute('aria-describedby')
      expect(document.getElementById(lineId).textContent).toBe(line)
    }
    // Side by side or stacked, they are one list of two.
    expect(within(screen.getByRole('list')).getAllByRole('listitem')).toHaveLength(2)
  })

  it('opens a page in place on a plain click, and leaves a click with a modifier key to the browser', () => {
    const { navigate } = showHome()
    fireEvent.click(screen.getByRole('link', { name: HOME_MAP_BUTTON }))
    expect(navigate).toHaveBeenLastCalledWith('?view=map')
    fireEvent.click(screen.getByRole('link', { name: HOME_DATASETS_BUTTON }))
    expect(navigate).toHaveBeenLastCalledWith('?view=datasets')
    fireEvent.click(screen.getByRole('link', { name: HOME_INDIGENOUS_LINK }))
    expect(navigate).toHaveBeenLastCalledWith('?view=indigenous')
    navigate.mockClear()
    fireEvent.click(screen.getByRole('link', { name: HOME_MAP_BUTTON }), { ctrlKey: true })
    expect(navigate).not.toHaveBeenCalled()
  })

  it('links to the Indigenous data sovereignty page with a smaller link and its line', () => {
    const { container } = showHome()
    const link = screen.getByRole('link', { name: HOME_INDIGENOUS_LINK })
    expect(link.getAttribute('href')).toBe('?view=indigenous')
    expect(link.className).toBe('home-indigenous-link')
    expect(container.querySelector('.home-indigenous-line').textContent).toBe(HOME_INDIGENOUS_LINE)
  })

  it('ends with the same footer as the species map: "About this data", closed, and the Alliance line', () => {
    showHome()
    const footer = screen.getByRole('contentinfo')
    expect(footer.querySelector('summary').textContent).toBe('About this data')
    expect(footer.querySelector('details').open).toBe(false)
    expect(footer.textContent).toContain('Digital Research Alliance of Canada')
    expect(footer.textContent).toContain('GBIF.org')
  })
})
