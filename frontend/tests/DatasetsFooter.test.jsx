// What it checks: The Datasets page footer credits Lunaris and DataONE with
//   their harvest dates, gives the licence attributions and folds under "About
//   this data".
// Tests: frontend/src/DatasetsFooter.jsx
// Test data: answers to /api/meta made in this file.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/DatasetsFooter.test.jsx

import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import DatasetsFooter from '../src/DatasetsFooter'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

// Answers /api/meta with these dataset harvest dates (or none), recording
// the addresses asked for.
function stubMeta(harvests = { Lunaris: '2026-10-20', DataONE: '2026-11-18' }) {
  const urls = []
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    urls.push(url)
    return { ok: true, status: 200, json: async () => ({ dataset_harvests: harvests }) }
  }))
  return urls
}

/**
 * Renders the footer, waits for /api/meta, and opens the "About this data"
 * text the way a visitor would, by clicking the summary line. Returns the
 * opened text (the <details>, summary line included), spaces collapsed.
 */
async function footerText() {
  render(<DatasetsFooter />)
  await act(async () => {})
  // Click "About this data", as a visitor does, before reading the text.
  fireEvent.click(screen.getByText('About this data'))
  const details = screen.getByRole('contentinfo').querySelector('details')
  expect(details.open).toBe(true)
  return details.textContent.replace(/\s+/g, ' ')
}

// The whole footer text as it read before it was folded under "About this
// data" (commit 3590378), with stubMeta's default dates and the Alliance
// line, spaces collapsed. The folded text plus the Alliance line must still
// read exactly like this.
const FOOTER_TEXT_BEFORE_FOLDING = 'Dataset descriptions from Lunaris (lunaris.ca), harvested 20 October 2026, and '
  + 'DataONE (dataone.org), harvested 18 November 2026. Contains information licensed under the Open Government '
  + 'Licence – British Columbia, the Open Government Licence – Canada, the Open Government License – City of '
  + 'Prince George, the Open Government Licence – Port Moody, the Open Government Licence – Squamish and the Open '
  + 'Government License – City of Surrey. Each dataset belongs to its original repository; follow its link to view '
  + "and download it under that repository's terms. Which datasets count as BC data is BCBN's own judgement, worked "
  + 'out from the record text. Base map: OpenFreeMap, © OpenMapTiles, © OpenStreetMap contributors. '
  + 'Supported by the Digital Research Alliance of Canada.'

describe('the Datasets page footer', () => {
  it('credits Lunaris and DataONE, says each dataset belongs to its repository and whose judgement BC data is', async () => {
    stubMeta()
    const text = await footerText()
    expect(text).toContain('Dataset descriptions from Lunaris (lunaris.ca), harvested 20 October 2026, and DataONE '
      + '(dataone.org), harvested 18 November 2026. ')
    expect(text).toContain('Each dataset belongs to its original repository; follow its link to view and ' +
      'download it under ' +
      "that repository's terms. Which datasets count as BC data is BCBN's own judgement, worked out from " +
      'the record text.')
    expect(text).not.toContain('classes')
    expect(screen.getByRole('link', { name: 'Lunaris' }).href).toBe('https://www.lunaris.ca/')
    expect(screen.getByRole('link', { name: 'DataONE' }).href).toBe('https://www.dataone.org/')
  })

  it('reads both harvest dates from /api/meta, so none is written into the page', async () => {
    const urls = stubMeta({ Lunaris: '2027-01-02', DataONE: '2027-03-04' })
    const text = await footerText()
    expect(urls).toEqual(['/api/meta'])
    expect(text).toContain('Lunaris (lunaris.ca), harvested 2 January 2027, and DataONE (dataone.org), harvested '
      + '4 March 2027. ')
  })

  it('still credits both, without dates, while /api/meta is not there', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const text = await footerText()
    expect(text).toContain('Dataset descriptions from Lunaris (lunaris.ca) and DataONE (dataone.org). Contains')
    vi.restoreAllMocks()
  })

  it('gives the attribution the Open Government Licences ask for, each linked to its text', async () => {
    stubMeta()
    const text = await footerText()
    expect(text).toContain('harvested 18 November 2026. Contains information licensed under the Open Government '
      + 'Licence – British Columbia, the Open Government Licence – Canada, the Open Government License – City of '
      + 'Prince George, the Open Government Licence – Port Moody, the Open Government Licence – Squamish and the '
      + 'Open Government License – City of Surrey. Each dataset belongs')
    const links = {
      'Open Government Licence – British Columbia':
        'https://www2.gov.bc.ca/gov/content/data/policy-standards/data-policies/open-data/open-government-licence-bc',
      'Open Government Licence – Canada': 'https://open.canada.ca/en/open-government-licence-canada',
      'Open Government License – City of Prince George':
        'https://pgmap.princegeorge.ca/opendata/CityofPrinceGeorge_Open_Government_License_Open_Data.pdf',
      'Open Government Licence – Port Moody': 'https://www.portmoody.ca/opendatatou',
      'Open Government Licence – Squamish': 'https://data.squamish.ca/pages/terms-of-use',
      'Open Government License – City of Surrey':
        'https://opendata-surrey.hub.arcgis.com/pages/55089a19491a4fe59a41e059fd8af708',
    }
    for (const [name, url] of Object.entries(links)) {
      expect(screen.getByRole('link', { name }).href).toBe(url)
    }
  })

  it('keeps the same acknowledgement of the Alliance as the species map footer, as plain text, after the folded text',
    async () => {
      stubMeta()
      render(<DatasetsFooter />)
      await act(async () => {})
      const footer = screen.getByRole('contentinfo')
      const alliance = screen.getByText('Supported by the Digital Research Alliance of Canada.')
      // Outside the <details>, so it shows while the text is closed, and
      // after it, so it still comes last.
      expect(alliance.closest('details')).toBeNull()
      expect(footer.lastElementChild).toBe(alliance)
      // The folded text ends with the base map credit, as the footer did
      // before the Alliance line.
      expect(footer.querySelector('details').textContent.replace(/\s+/g, ' ').trim()
        .endsWith('© OpenStreetMap contributors.')).toBe(true)
      expect(screen.queryByRole('link', { name: /Alliance/ })).toBeNull()
      expect(footer.querySelector('img')).toBeNull()
    })

  it('shows an "About this data" summary line, closed when the page opens', async () => {
    stubMeta()
    render(<DatasetsFooter />)
    await act(async () => {})
    const summary = screen.getByText('About this data')
    expect(summary.tagName).toBe('SUMMARY')
    const details = summary.closest('details')
    expect(details.parentElement).toBe(screen.getByRole('contentinfo'))
    expect(details.open).toBe(false)
    expect(details.hasAttribute('open')).toBe(false)
  })

  it('keeps all the old footer text, unchanged, inside the details', async () => {
    stubMeta()
    render(<DatasetsFooter />)
    await act(async () => {})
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

  it('opens when the summary is clicked, and closes on a second click', async () => {
    stubMeta()
    render(<DatasetsFooter />)
    await act(async () => {})
    const summary = screen.getByText('About this data')
    const details = summary.closest('details')
    fireEvent.click(summary)
    expect(details.open).toBe(true)
    fireEvent.click(summary)
    expect(details.open).toBe(false)
  })
})
