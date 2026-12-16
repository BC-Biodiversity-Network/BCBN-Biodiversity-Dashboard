// What it does: All the words on the home page, in one place.
// Where you see it: The home page, and the "Home" link on narrow screens.
// Used by: HomePage.jsx, Site.jsx
// Details: see the comment just below.
//
// The words on the home page (see HomePage.jsx), and the short "Home" link
// in the top bar on narrow screens. All of it is kept here, in one place,
// so the wording can be changed without touching the page itself.
//
// DRAFT for Evan to review (written Dec 15, 2026, after Evan asked for a
// home page in place of the splash screen). The title and tagline are the
// splash screen's, unchanged.

import { INDIGENOUS_PAGE_LABEL } from './route'

// The page's heading, on the dark blue band under the picture of BC.
export const HOME_TITLE = 'Explore biodiversity data for British Columbia'

// The line under the heading.
export const HOME_TAGLINE = 'See where species have been recorded in BC, find research datasets, and go '
  + 'straight to the original data.'

// The first big button, to the species map, and the line under it.
export const HOME_MAP_BUTTON = 'Explore species occurrences'
export const HOME_MAP_LINE = 'Search a species or click a hexagon to see what has been recorded there. The maps '
  + 'show where people have recorded wildlife, not species ranges.'

// The second big button, to the Datasets page, and the line under it.
export const HOME_DATASETS_BUTTON = 'Browse research datasets'
export const HOME_DATASETS_LINE = 'Find research datasets about BC and follow the link to the repository that '
  + 'holds the data.'

// The smaller link to the Indigenous data sovereignty page, and the line
// under it. The link's words are the page's tab name in the top bar
// (INDIGENOUS_PAGE_LABEL in route.js), so the two always match.
export const HOME_INDIGENOUS_LINK = INDIGENOUS_PAGE_LABEL
export const HOME_INDIGENOUS_LINE = 'Read how we approach Indigenous data and First Nations reserve land on this site.'

// The short link to the home page in the top bar, shown on narrow screens
// in place of the site's name (which is the home link on wider ones).
export const HOME_LINK_TEXT = 'Home'
