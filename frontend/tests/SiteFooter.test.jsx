// What it checks: The species map footer keeps its exact wording, sources,
//   licence statements and links, folded under "About this data".
// Tests: frontend/src/SiteFooter.jsx
// Test data: the expected footer text, kept in this file.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/SiteFooter.test.jsx

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import SiteFooter from '../src/SiteFooter'

afterEach(cleanup)

// The whole footer text as it read before it was folded under "About this
// data" (commit 3590378), Alliance line included, spaces collapsed. The
// folded text plus the Alliance line must still read exactly like this.
const FOOTER_TEXT_BEFORE_FOLDING = 'Conservation statuses come from the BC Species and Ecosystems Explorer (BCSEE), '
  + 'maintained by the BC Conservation Data Centre. BCBN shows them as published and does not assess or set '
  + 'conservation statuses. Contains information licensed under the Open Government Licence – British Columbia. '
  + 'All taxonomic information is derived from the GBIF backbone via the Catalogue of Life. When downloading '
  + 'records from GBIF, you can choose another taxonomic backbone (e.g. the Canadian National Vegetation '
  + 'Classification). Occurrence records come from GBIF.org. First Nations reserve outlines: Aboriginal Lands of '
  + 'Canada Legislative Boundaries, Natural Resources Canada, simplified for display; not to be used for defining '
  + 'boundaries. Contains information licensed under the Open Government Licence – Canada. '
  // The Native Land credit and notes (added Dec 15, 2026, with the map's
  // "Indigenous territories (Native Land)" layer).
  + 'Indigenous territories (a map layer you can switch on): Native Land Digital. This map does not represent '
  + 'or intend to represent official or legal boundaries of any Indigenous nations. Indigenous communities are '
  + 'the rightful stewards of their data. Base map: OpenFreeMap, '
  + '© OpenMapTiles, © OpenStreetMap contributors. These sources, and the photographers whose photos are shown, '
  + 'do not endorse BCBN or this site, and this site is not an official government source. '
  + 'Supported by the Digital Research Alliance of Canada.'

/**
 * Renders the footer and opens its "About this data" text the way a
 * visitor would, by clicking the summary line. Returns the <details>
 * element, so a test can read the opened text from it.
 */
function renderOpened() {
  render(<SiteFooter />)
  // Click "About this data", as a visitor does, before reading the text.
  fireEvent.click(screen.getByText('About this data'))
  const details = screen.getByRole('contentinfo').querySelector('details')
  expect(details.open).toBe(true)
  return details
}

describe('the page footer', () => {
  it('says where the data comes from and that BCBN does not set statuses', () => {
    const text = renderOpened().textContent
    expect(text).toContain('Conservation statuses come from the BC Species and Ecosystems Explorer (BCSEE), ' +
      'maintained by the BC Conservation Data Centre.')
    expect(text).toContain('BCBN shows them as published and does not assess or set conservation statuses.')
    expect(text).toContain('All taxonomic information is derived from the GBIF backbone via the Catalogue of Life.')
    expect(text).toContain('Occurrence records come from GBIF.org.')
    expect(text).toContain('These sources, and the photographers whose photos are shown, do not ' +
      'endorse BCBN or this site, and this site is not an official government source.')
  })

  it('carries the taxonomy note, word for word, between the OGL-BC statement and the GBIF sentence', () => {
    // Evan's edited text (Slack, Dec 7, 2026): the taxonomy is the GBIF
    // backbone via the Catalogue of Life, and a GBIF download can use
    // another backbone.
    expect(renderOpened().textContent).toContain('British Columbia. '
      + 'All taxonomic information is derived from the GBIF backbone via the Catalogue of Life. '
      + 'When downloading records from GBIF, you can choose another taxonomic backbone (e.g. the Canadian '
      + 'National Vegetation Classification). Occurrence records come from GBIF.org.')
  })

  it('no longer carries the earlier taxonomy wording', () => {
    const text = renderOpened().textContent
    expect(text).not.toContain('Species names and authorship come from')
    expect(text).not.toContain('Other species lists, including Canadian and BC ones')
    expect(text).not.toContain('GBIF Backbone Taxonomy instead')
  })

  it('links "Catalogue of Life" in the taxonomy note to its site, in a new tab like the other links', () => {
    renderOpened()
    const link = screen.getByRole('link', { name: 'Catalogue of Life' })
    expect(link.href).toBe('https://www.catalogueoflife.org/')
    expect(link.getAttribute('target')).toBe('_blank')
    expect(link.getAttribute('rel')).toBe('noreferrer')
    // The link text is only the name, inside the taxonomy sentence.
    expect(link.parentElement.textContent).toContain('derived from the GBIF backbone via the Catalogue of Life.')
  })

  it('carries the OGL-BC attribution statement, worded exactly, with a link to the licence', () => {
    const details = renderOpened()
    // Right after the BCSEE sentences, so it is clear which data it is about.
    expect(details.textContent).toContain(
      'does not assess or set conservation statuses. ' +
      'Contains information licensed under the Open Government Licence \u2013 British Columbia. All taxonomic')
    expect(screen.getByRole('link', { name: 'Open Government Licence \u2013 British Columbia' }).href).toBe(
      'https://www2.gov.bc.ca/gov/content/data/policy-standards/data-policies/open-data/open-government-licence-bc')
  })

  it('links each source', () => {
    renderOpened()
    expect(screen.getByRole('link', { name: 'BC Species and Ecosystems Explorer' }).href)
      .toBe('http://a100.gov.bc.ca/pub/eswp/')
    expect(screen.getByRole('link', { name: 'Catalogue of Life' }).href).toBe('https://www.catalogueoflife.org/')
    expect(screen.getByRole('link', { name: 'GBIF.org' }).href).toBe('https://www.gbif.org/')
  })

  it('credits the base map, with links, once the text is opened', () => {
    // While the text is closed, the map's own credit in its corner is the
    // one on show.
    expect(renderOpened().textContent).toContain(
      'Base map: OpenFreeMap, © OpenMapTiles, © OpenStreetMap contributors.')
    expect(screen.getByRole('link', { name: 'OpenFreeMap' }).href).toBe('https://openfreemap.org/')
    expect(screen.getByRole('link', { name: '© OpenMapTiles' }).href).toBe('https://openmaptiles.org/')
    expect(screen.getByRole('link', { name: '© OpenStreetMap contributors' }).href)
      .toBe('https://www.openstreetmap.org/copyright')
  })

  it('keeps the acknowledgement of the Alliance, word for word, as plain text, after the folded text', () => {
    // Evan (Dec 7, 2026): just say the site is supported by the Alliance.
    render(<SiteFooter />)
    const footer = screen.getByRole('contentinfo')
    const alliance = screen.getByText('Supported by the Digital Research Alliance of Canada.')
    // Outside the <details>, so it shows while the text is closed, and
    // after it, so it still comes last.
    expect(footer.contains(alliance)).toBe(true)
    expect(alliance.closest('details')).toBeNull()
    expect(footer.lastElementChild).toBe(alliance)
    // The folded text ends with the "not an official government source"
    // sentence, as the footer did before the Alliance line.
    expect(footer.querySelector('details').textContent.replace(/\s+/g, ' ').trim()
      .endsWith('this site is not an official government source.')).toBe(true)
    // No link and no logo.
    expect(screen.queryByRole('link', { name: /Alliance/ })).toBeNull()
    expect(footer.querySelector('img')).toBeNull()
  })
})

describe('the folded footer text', () => {
  it('shows an "About this data" summary line, closed when the page opens', () => {
    render(<SiteFooter />)
    const summary = screen.getByText('About this data')
    expect(summary.tagName).toBe('SUMMARY')
    const details = summary.closest('details')
    expect(details.parentElement).toBe(screen.getByRole('contentinfo'))
    expect(details.open).toBe(false)
    expect(details.hasAttribute('open')).toBe(false)
  })

  it('keeps all the old footer text, unchanged, inside the details', () => {
    render(<SiteFooter />)
    const footer = screen.getByRole('contentinfo')
    const folded = footer.querySelector('.site-footer-text')
    expect(folded.closest('details')).toBe(footer.querySelector('details'))
    // The folded text, then the Alliance line, read exactly as before.
    expect(`${folded.textContent} ${footer.querySelector('.site-footer-alliance').textContent}`
      .replace(/\s+/g, ' ').trim()).toBe(FOOTER_TEXT_BEFORE_FOLDING)
    // Every link is inside the details too.
    for (const link of footer.querySelectorAll('a')) {
      expect(folded.contains(link)).toBe(true)
    }
  })

  it('opens when the summary is clicked, and closes on a second click', () => {
    render(<SiteFooter />)
    const summary = screen.getByText('About this data')
    const details = summary.closest('details')
    fireEvent.click(summary)
    expect(details.open).toBe(true)
    fireEvent.click(summary)
    expect(details.open).toBe(false)
  })
})
