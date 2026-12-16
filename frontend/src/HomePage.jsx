// What it does: The home page: picture of BC, title and links to each page.
// Where you see it: The site's address with nothing after it.
// Used by: Site.jsx
// Details: see the comment above HomePage below.

import { useId } from 'react'

// The picture: BC as hexagons, all the same colour (a logo, not data), a
// static SVG made by tools/make_bc_hexagons_svg.mjs. "?raw" puts the SVG's
// text into the page's own code, so it shows at once, with nothing more to
// load.
import bcHexagons from './bc-hexagons.svg?raw'
import { InPageLink } from './HexagonPanel'
import {
  HOME_DATASETS_BUTTON, HOME_DATASETS_LINE, HOME_INDIGENOUS_LINE, HOME_INDIGENOUS_LINK, HOME_MAP_BUTTON,
  HOME_MAP_LINE, HOME_TAGLINE, HOME_TITLE,
} from './homeText'
import { DATASETS_PAGE_SEARCH, INDIGENOUS_PAGE_SEARCH, MAP_PAGE_SEARCH } from './route'
import SiteFooter from './SiteFooter'

/**
 * One big button on the home page (a real link, styled as a button) with
 * its line of explanation under it. The line is tied to the link
 * (aria-describedby), so a screen reader reads it with the link. A plain
 * click opens the page in place (navigate); with a modifier key, or opened
 * in a new tab, it works as an ordinary link.
 */
function BigLink({ search, navigate, label, line }) {
  const lineId = useId()
  return (
    <li className="home-choice">
      <InPageLink className="home-button" href={search} onFollow={() => navigate(search)}
        aria-describedby={lineId}>
        {label}
      </InPageLink>
      <p id={lineId} className="home-choice-line">{line}</p>
    </li>
  )
}

/**
 * The home page (the site's address with no query, see readView in
 * route.js), which took the place of the splash screen on Dec 15, 2026
 * (Evan: a page visitors can come back to, not a pop-up that fades by
 * itself). From the top:
 *   - a dark blue band (the legend's darkest blue, as the splash had) with
 *     the picture of BC in hexagons, the page's only heading (h1) and the
 *     tagline;
 *   - two big links, side by side on wide screens and one above the other
 *     on narrow ones: to the species map and to the Datasets page, each
 *     with a line saying what is there;
 *   - a smaller link to the Indigenous data sovereignty page, with its line;
 *   - the species map's footer (SiteFooter: the "About this data" fold and
 *     the Alliance line), as the home page leads into the map and its data.
 * Every word comes from homeText.js. The picture is a logo, not data (every
 * hexagon the same colour), so it is decoration, hidden from screen readers.
 */
export default function HomePage({ navigate }) {
  return (
    <div className="home-page">
      <main className="home-main">
        <section className="home-hero">
          <div className="home-picture" aria-hidden="true" dangerouslySetInnerHTML={{ __html: bcHexagons }} />
          <h1 className="home-title">{HOME_TITLE}</h1>
          <p className="home-tagline">{HOME_TAGLINE}</p>
        </section>
        <ul className="home-choices">
          <BigLink search={MAP_PAGE_SEARCH} navigate={navigate} label={HOME_MAP_BUTTON} line={HOME_MAP_LINE} />
          <BigLink search={DATASETS_PAGE_SEARCH} navigate={navigate} label={HOME_DATASETS_BUTTON}
            line={HOME_DATASETS_LINE} />
        </ul>
        <p className="home-indigenous">
          <InPageLink className="home-indigenous-link" href={INDIGENOUS_PAGE_SEARCH}
            onFollow={() => navigate(INDIGENOUS_PAGE_SEARCH)}>
            {HOME_INDIGENOUS_LINK}
          </InPageLink>
          <span className="home-indigenous-line">{HOME_INDIGENOUS_LINE}</span>
        </p>
      </main>
      <SiteFooter />
    </div>
  )
}
