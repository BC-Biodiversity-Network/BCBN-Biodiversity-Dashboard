// What it does: The footer text of the species map and the home page.
// Where you see it: Bottom of the species map and of the home page.
// Used by: App.jsx, HomePage.jsx
// Details: see the comment above SiteFooter below.

import CollapsibleFooter from './CollapsibleFooter'
import OglBcStatement from './OglBcStatement'
import { NATIVE_LAND_DIGITAL_URL, OGL_CANADA_URL, RESERVES_DATASET_URL } from './sources'

/**
 * The small footer along the bottom of two pages: the species map (below
 * the map, whether or not a card or panel is open) and the home page. The
 * Datasets page has its own footer (DatasetsFooter) and the Indigenous data
 * page has none. It says, in order: where the conservation
 * statuses come from and that BCBN does not set them; the attribution
 * statement the Open Government Licence – British Columbia asks for (the
 * BCSEE export is under it); where the taxonomy comes from (Evan's wording,
 * Slack, Dec 7, 2026: the GBIF backbone via the Catalogue of Life, and that
 * a GBIF download can use another backbone); where the occurrence records
 * and the reserve outlines come from, with the statement the Open
 * Government Licence – Canada asks for; where the map's "Indigenous
 * territories (Native Land)" layer comes from, with the notes Native Land
 * Digital's terms ask for (read Dec 15, 2026: a credit with a link, that
 * the map is not official or legal boundaries, and that Indigenous
 * communities are the rightful stewards of their data); the base map
 * credit; and that the
 * sources do not endorse the site and that it is not an official
 * government source (which their licences, the OGL-BC among them, ask
 * users not to suggest).
 *
 * All of that sits inside CollapsibleFooter, under an "About this data"
 * line that is closed when the page opens (Lucia, Dec 10, 2026); the line
 * saying the site is supported by the Digital Research Alliance of Canada
 * comes after it and always shows. While the text is closed, the base map
 * credit is the map's own credit in its corner.
 */
export default function SiteFooter() {
  return (
    <CollapsibleFooter>
      Conservation statuses come from the{' '}
      <a href="http://a100.gov.bc.ca/pub/eswp/" target="_blank" rel="noreferrer">
        BC Species and Ecosystems Explorer
      </a>{' '}
      (BCSEE), maintained by the BC Conservation Data Centre. BCBN shows them as published
      and does not assess or set conservation statuses. <OglBcStatement />{' '}
      {/* The taxonomy note: Evan's text (Slack, Dec 7, 2026), word for word. */}
      All taxonomic information is derived from the GBIF backbone via the{' '}
      <a href="https://www.catalogueoflife.org/" target="_blank" rel="noreferrer">Catalogue of Life</a>.
      When downloading records from GBIF, you can choose another taxonomic backbone (e.g. the Canadian
      National Vegetation Classification).
      Occurrence records come from{' '}
      <a href="https://www.gbif.org/" target="_blank" rel="noreferrer">GBIF.org</a>. First Nations reserve outlines:{' '}
      <a href={RESERVES_DATASET_URL} target="_blank" rel="noreferrer">
        Aboriginal Lands of Canada Legislative Boundaries
      </a>, Natural Resources Canada, simplified for display; not to be used for defining boundaries. Contains
      information licensed under the{' '}
      <a href={OGL_CANADA_URL} target="_blank" rel="noreferrer">Open Government Licence – Canada</a>.
      Indigenous territories (a map layer you can switch on):{' '}
      <a href={NATIVE_LAND_DIGITAL_URL} target="_blank" rel="noreferrer">Native Land Digital</a>. This map
      does not represent or intend to represent official or legal boundaries of any Indigenous nations.
      Indigenous communities are the rightful stewards of their data.
      Base map:{' '}
      <a href="https://openfreemap.org/" target="_blank" rel="noreferrer">OpenFreeMap</a>,{' '}
      <a href="https://openmaptiles.org/" target="_blank" rel="noreferrer">© OpenMapTiles</a>,{' '}
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
        © OpenStreetMap contributors
      </a>. These sources,
      and the photographers whose photos are shown, do not endorse BCBN or this site, and this
      site is not an official government source.
    </CollapsibleFooter>
  )
}
