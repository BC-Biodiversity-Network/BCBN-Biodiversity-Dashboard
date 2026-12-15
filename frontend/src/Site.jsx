import { useCallback, useState } from 'react'

import App from './App'
import DatasetsPage from './DatasetsPage'
import IndigenousDataPage from './IndigenousDataPage'
import { INDIGENOUS_PAGE_LABEL, INDIGENOUS_PAGE_SEARCH, readView, useLocationSearch } from './route'
import Splash from './Splash'

// The pages the top bar switches between, with the query string each one
// opens on.
const PAGES = [
  { view: 'species', label: 'Species map', search: '?' },
  { view: 'datasets', label: 'Datasets', search: '?view=datasets' },
  { view: 'indigenous', label: INDIGENOUS_PAGE_LABEL, search: INDIGENOUS_PAGE_SEARCH },
]

// The page shown for each view.
const PAGE_COMPONENTS = { species: App, datasets: DatasetsPage, indigenous: IndigenousDataPage }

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
 * or '?'), so the link does not end in a bare "?".
 */
function hrefOf(search) {
  return search === '?' || search === '' ? window.location.pathname : search
}

// The bar along the top of every page: the site name and a link to each
// page, the current one marked. The links are real links (they work when
// opened in a new tab) that switch page without reloading it; the link to
// the page shown points to the address as it is (see topBarTarget).
function TopBar({ view, search, onNavigate }) {
  return (
    <nav className="top-bar" aria-label="Pages">
      <span className="top-bar-name">BC Biodiversity</span>
      {PAGES.map((page) => (
        <a
          key={page.view}
          href={hrefOf(topBarTarget(page, view, search))}
          className={page.view === view ? 'top-bar-link current' : 'top-bar-link'}
          aria-current={page.view === view ? 'page' : undefined}
          onClick={(event) => {
            if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) {
              return
            }
            event.preventDefault()
            if (page.view !== view) {
              onNavigate(topBarTarget(page, view, search))
            }
          }}
        >
          {page.label}
        </a>
      ))}
    </nav>
  )
}

// The pages with nothing to wait for: the splash may leave as soon as its
// shortest stay is over.
const PAGES_READY_AT_ONCE = ['indigenous']

/**
 * The whole site: the top bar, then the page the address asks for. The
 * species map page is the App component; it opens fresh each time it is
 * chosen, with the species card the address names (if any) open.
 *
 * On a visitor's first visit (see splashMemory.js), the splash screen
 * covers it all when the site is opened, and
 * goes once the page behind is ready (see Splash.jsx). Each page says when
 * it is ready through onReady: the species map once it has drawn its first
 * hexagons, the Datasets page once its first list has loaded; the
 * Indigenous data sovereignty page has nothing to load. Site is never
 * opened again while the site is open, so moving between pages does not
 * bring the splash back.
 */
export default function Site() {
  const [search, navigate] = useLocationSearch()
  const view = readView(search)
  const Page = PAGE_COMPONENTS[view]
  const [pageReady, setPageReady] = useState(false)
  const markReady = useCallback(() => setPageReady(true), [])

  return (
    <div className="site">
      <TopBar view={view} search={search} onNavigate={navigate} />
      <Page search={search} navigate={navigate} onReady={markReady} />
      <Splash ready={pageReady || PAGES_READY_AT_ONCE.includes(view)} />
    </div>
  )
}
