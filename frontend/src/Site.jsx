// What it does: The top bar, and which page to show for the address.
// Where you see it: The bar along the top of every page.
// Used by: main.jsx
// Details: see the comment above Site at the bottom.

import App from './App'
import DatasetsPage from './DatasetsPage'
import HomePage from './HomePage'
import { HOME_LINK_TEXT } from './homeText'
import IndigenousDataPage from './IndigenousDataPage'
import {
  DATASETS_PAGE_SEARCH, HOME_PAGE_SEARCH, INDIGENOUS_PAGE_LABEL, INDIGENOUS_PAGE_SEARCH, MAP_PAGE_SEARCH, readView,
  useLocationSearch,
} from './route'

// The site's name at the left of the top bar, a link to the home page.
export const SITE_NAME = 'BC Biodiversity'

// The pages the top bar's tabs switch between, with the query string each
// one opens on. The home page has no tab: the site's name (or, on narrow
// screens, the "Home" link) leads to it.
const PAGES = [
  { view: 'species', label: 'Species map', search: MAP_PAGE_SEARCH },
  { view: 'datasets', label: 'Datasets', search: DATASETS_PAGE_SEARCH },
  { view: 'indigenous', label: INDIGENOUS_PAGE_LABEL, search: INDIGENOUS_PAGE_SEARCH },
]

// The home page, as a page the top bar can link to (see TopBarLink).
const HOME = { view: 'home', search: HOME_PAGE_SEARCH }

// The page shown for each view (see readView in route.js).
const PAGE_COMPONENTS = { home: HomePage, species: App, datasets: DatasetsPage, indigenous: IndigenousDataPage }

/**
 * Where a top-bar link to page leads when the page shown is view and the
 * address is search: the page's own plain address, or, for the page already
 * shown (a plain click on it does nothing), the address as it is now. The
 * link's href and its plain click both use this, so the link opened in a
 * new tab or copied shows the same page as a plain click.
 */
export function topBarTarget(page, view, search) {
  return page.view === view ? search : page.search
}

/**
 * A query string as a link's href: the page's own path for no query (''
 * or '?'), so the link does not end in a bare "?". That is the home page's
 * link.
 */
function hrefOf(search) {
  return search === '?' || search === '' ? window.location.pathname : search
}

/**
 * One link in the top bar, to page (from PAGES, or HOME). It is a real link
 * (it works opened in a new tab) that switches page without reloading it;
 * a plain click on the link to the page already shown does nothing. It is
 * marked as the current page (aria-current) when that page is shown, and
 * takes the class currentClass too then (none for the site's name, which
 * looks the same on every page).
 */
function TopBarLink({ page, view, search, onNavigate, className, currentClass = '', children }) {
  const current = page.view === view
  return (
    <a
      href={hrefOf(topBarTarget(page, view, search))}
      className={current && currentClass ? `${className} ${currentClass}` : className}
      aria-current={current ? 'page' : undefined}
      onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) {
          return
        }
        event.preventDefault()
        if (!current) {
          onNavigate(topBarTarget(page, view, search))
        }
      }}
    >
      {children}
    </a>
  )
}

/**
 * The bar along the top of every page: the site's name, which links to the
 * home page; a short "Home" link that does the same on narrow screens,
 * where the name is hidden (the CSS shows one or the other); then a tab for
 * each page in PAGES, the current one marked.
 */
function TopBar({ view, search, onNavigate }) {
  const linkProps = { view, search, onNavigate }
  return (
    <nav className="top-bar" aria-label="Pages">
      <TopBarLink page={HOME} className="top-bar-name" {...linkProps}>{SITE_NAME}</TopBarLink>
      <TopBarLink page={HOME} className="top-bar-link top-bar-home" currentClass="current" {...linkProps}>
        {HOME_LINK_TEXT}
      </TopBarLink>
      {PAGES.map((page) => (
        <TopBarLink key={page.view} page={page} className="top-bar-link" currentClass="current" {...linkProps}>
          {page.label}
        </TopBarLink>
      ))}
    </nav>
  )
}

/**
 * The whole site: the top bar, then the page the address asks for (see
 * readView in route.js): the home page for the address with no query, the
 * species map (the App component) for ?view=map or any map link, the
 * Datasets page or the Indigenous data sovereignty page. The species map
 * opens fresh each time it is chosen, with the species card the address
 * names (if any) open.
 */
export default function Site() {
  const [search, navigate] = useLocationSearch()
  const view = readView(search)
  const Page = PAGE_COMPONENTS[view]

  return (
    <div className="site">
      <TopBar view={view} search={search} onNavigate={navigate} />
      <Page search={search} navigate={navigate} />
    </div>
  )
}
