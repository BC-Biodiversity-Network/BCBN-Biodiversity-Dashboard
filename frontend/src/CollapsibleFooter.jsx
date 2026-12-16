// What it does: The footer frame: text folded under "About this data".
// Where you see it: Bottom of the species map, home page and Datasets page.
// Used by: DatasetsFooter.jsx, SiteFooter.jsx
// Details: see the comment above CollapsibleFooter below.

import { ALLIANCE_ACKNOWLEDGEMENT } from './sources'

// The words on the line that opens and closes the footer text.
export const FOOTER_SUMMARY = 'About this data'

/**
 * The footer frame three pages share: the species map and the home page
 * (through SiteFooter) and the Datasets page (through DatasetsFooter). It
 * holds the page's footer text (children),
 * folded away under an "About this data" line that is closed when the page
 * opens, and below it the acknowledgement of the Digital Research Alliance
 * of Canada (ALLIANCE_ACKNOWLEDGEMENT), which always shows.
 *
 * The folding uses the browser's own <details> and <summary>, so the line
 * can be opened with a click, a tap, or the keyboard (Tab to it, then
 * Enter or Space), and screen readers announce it as a button that is
 * expanded or collapsed, with nothing extra written here.
 *
 * The map above the footer gets taller or shorter as the text opens and
 * closes; MapLibre notices that by itself (it watches its own box for size
 * changes), so nothing here tells the map to resize.
 */
export default function CollapsibleFooter({ children }) {
  return (
    <footer className="site-footer">
      {/* Closed by default: no "open" attribute. */}
      <details className="site-footer-details">
        <summary className="site-footer-summary">{FOOTER_SUMMARY}</summary>
        {/* The footer text itself, unchanged, shown only once opened. */}
        <div className="site-footer-text">{children}</div>
      </details>
      {/* Outside the <details>, so it shows whether the text is open or not. */}
      <p className="site-footer-alliance">{ALLIANCE_ACKNOWLEDGEMENT}</p>
    </footer>
  )
}
