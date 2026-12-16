// What it does: The Indigenous data sovereignty page and its text.
// Where you see it: The "Indigenous data sovereignty" tab in the top bar.
// Used by: Site.jsx
// Details: see the comment just below (how to change the text).
//
// THE TEXT OF THE INDIGENOUS DATA SOVEREIGNTY PAGE LIVES IN THIS FILE.
// To change the wording, edit the heading and the three paragraphs below:
// the first paragraph is TERRITORY_TEXT; the second and third are written
// out inside IndigenousDataPage, around their links. The test in
// frontend/tests/reserves.test.jsx checks the text word for word, so update
// it too.
//
// The page (?view=indigenous) is linked from the top bar, from the home
// page and from the reserve reminder in the hexagon and area panels. Its
// text is Evan's (added 2026-12-08), shown word for word. Evan asked on
// Dec 15, 2026 to remove the line that said the page was a draft.

// The Native Land map of traditional territories, linked in the second
// paragraph, and BCBN's email address, linked in the third.
export const NATIVE_LAND_URL = 'https://native-land.ca/maps/native-land'
export const BCBN_EMAIL = 'bcbn@biodiversity.ubc.ca'

// The first paragraph, which has no links.
const TERRITORY_TEXT = 'The entirety of British Columbia is on the traditional, ancestral, and unceded '
  + 'territory of the First Nations and Métis peoples. Therefore, all data, including biodiversity data, '
  + 'collected in British Columbia concerns Indigenous peoples. With this in mind, we as the BC Biodiversity '
  + 'Network respect Indigenous data sovereignty. Here, we display First Nations Reserves, which do not '
  + 'represent the entirety of the traditional, ancestral, and unceded territories for any individual Nation, '
  + 'using data from the Government of Canada. If using the information from the dashboard on Indigenous '
  + 'lands for research purposes, we recommend reaching out to co-located nations to obtain consent or form '
  + 'research partnerships.'

/**
 * The Indigenous data page: the site's heading, then the three paragraphs
 * of Evan's text. The Native
 * Land address opens in a new tab, as the footer's outside links do, and
 * the email address opens the visitor's email program. Both links carry
 * the class indigenous-page-link, which keeps each on one line.
 */
export default function IndigenousDataPage() {
  return (
    <main className="indigenous-page">
      <h1>Indigenous data on this site</h1>
      <p>{TERRITORY_TEXT}</p>
      <p>
        More information on traditional territories can be found at{' '}
        <a className="indigenous-page-link" href={NATIVE_LAND_URL} target="_blank" rel="noreferrer">
          {NATIVE_LAND_URL}
        </a>. The Native Land map
        does not represent or intend to represent official or legal boundaries of any Indigenous nations.
      </p>
      <p>
        If you have questions or concerns about the data displayed here, please reach out to{' '}
        <a className="indigenous-page-link" href={`mailto:${BCBN_EMAIL}`}>{BCBN_EMAIL}</a>.
      </p>
    </main>
  )
}
