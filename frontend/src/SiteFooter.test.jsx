import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'

import SiteFooter from './SiteFooter'

afterEach(cleanup)

describe('the page footer', () => {
  it('says where the data comes from and that BCBN does not set statuses', () => {
    render(<SiteFooter />)
    const text = screen.getByRole('contentinfo').textContent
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
    render(<SiteFooter />)
    expect(screen.getByRole('contentinfo').textContent).toContain('British Columbia. '
      + 'All taxonomic information is derived from the GBIF backbone via the Catalogue of Life. '
      + 'When downloading records from GBIF, you can choose another taxonomic backbone (e.g. the Canadian '
      + 'National Vegetation Classification). Occurrence records come from GBIF.org.')
  })

  it('no longer carries the earlier taxonomy wording', () => {
    render(<SiteFooter />)
    const text = screen.getByRole('contentinfo').textContent
    expect(text).not.toContain('Species names and authorship come from')
    expect(text).not.toContain('Other species lists, including Canadian and BC ones')
    expect(text).not.toContain('GBIF Backbone Taxonomy instead')
  })

  it('links "Catalogue of Life" in the taxonomy note to its site, in a new tab like the other links', () => {
    render(<SiteFooter />)
    const link = screen.getByRole('link', { name: 'Catalogue of Life' })
    expect(link.href).toBe('https://www.catalogueoflife.org/')
    expect(link.getAttribute('target')).toBe('_blank')
    expect(link.getAttribute('rel')).toBe('noreferrer')
    // The link text is only the name, inside the taxonomy sentence.
    expect(link.parentElement.textContent).toContain('derived from the GBIF backbone via the Catalogue of Life.')
  })

  it('carries the OGL-BC attribution statement, worded exactly, with a link to the licence', () => {
    render(<SiteFooter />)
    // Right after the BCSEE sentences, so it is clear which data it is about.
    expect(screen.getByRole('contentinfo').textContent).toContain(
      'does not assess or set conservation statuses. ' +
      'Contains information licensed under the Open Government Licence \u2013 British Columbia. All taxonomic')
    expect(screen.getByRole('link', { name: 'Open Government Licence \u2013 British Columbia' }).href).toBe(
      'https://www2.gov.bc.ca/gov/content/data/policy-standards/data-policies/open-data/open-government-licence-bc')
  })

  it('links each source', () => {
    render(<SiteFooter />)
    expect(screen.getByRole('link', { name: 'BC Species and Ecosystems Explorer' }).href)
      .toBe('http://a100.gov.bc.ca/pub/eswp/')
    expect(screen.getByRole('link', { name: 'Catalogue of Life' }).href).toBe('https://www.catalogueoflife.org/')
    expect(screen.getByRole('link', { name: 'GBIF.org' }).href).toBe('https://www.gbif.org/')
  })

  it('credits the base map, with links, so the credit is always visible', () => {
    render(<SiteFooter />)
    expect(screen.getByRole('contentinfo').textContent).toContain(
      'Base map: OpenFreeMap, © OpenMapTiles, © OpenStreetMap contributors.')
    expect(screen.getByRole('link', { name: 'OpenFreeMap' }).href).toBe('https://openfreemap.org/')
    expect(screen.getByRole('link', { name: '© OpenMapTiles' }).href).toBe('https://openmaptiles.org/')
    expect(screen.getByRole('link', { name: '© OpenStreetMap contributors' }).href)
      .toBe('https://www.openstreetmap.org/copyright')
  })

  it('ends with the acknowledgement of the Digital Research Alliance of Canada, word for word, as plain text', () => {
    // Evan (Dec 7, 2026): just say the site is supported by the Alliance.
    render(<SiteFooter />)
    const footer = screen.getByRole('contentinfo')
    const text = footer.textContent.replace(/\s+/g, ' ').trim()
    // The last sentence of the footer, right after the "not an official
    // government source" sentence.
    expect(text.endsWith('this site is not an official government source. '
      + 'Supported by the Digital Research Alliance of Canada.')).toBe(true)
    // No link and no logo.
    expect(screen.queryByRole('link', { name: /Alliance/ })).toBeNull()
    expect(footer.querySelector('img')).toBeNull()
  })
})
