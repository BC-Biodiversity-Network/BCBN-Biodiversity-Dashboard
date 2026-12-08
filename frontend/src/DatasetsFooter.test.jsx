import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import DatasetsFooter from './DatasetsFooter'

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

// Renders the footer and waits for /api/meta; returns its text, spaces collapsed.
async function footerText() {
  render(<DatasetsFooter />)
  await act(async () => {})
  return screen.getByRole('contentinfo').textContent.replace(/\s+/g, ' ')
}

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

  it('ends with the same acknowledgement of the Alliance as the species map footer, as plain text', async () => {
    stubMeta()
    const text = (await footerText()).trim()
    expect(text.endsWith('© OpenStreetMap contributors. Supported by the Digital Research Alliance of Canada.'))
      .toBe(true)
    expect(screen.queryByRole('link', { name: /Alliance/ })).toBeNull()
    expect(screen.getByRole('contentinfo').querySelector('img')).toBeNull()
  })
})
