// What it does: The colour key: what is shown, the colours and their numbers.
// Where you see it: Species map, bottom left.
// Used by: HexMap.jsx
// Details: see the comment above Legend below.

import { binColours, legendEdgeLabels } from './colours'
import { LEGEND_NOTE } from './dataTypeNotes'

// The colour key, bottom left: a caption saying what is shown, a strip of the
// colours with the number each one starts at underneath (the last with a "+",
// as it has no upper limit), an optional line of status or summary under it,
// and the note that the maps show recording effort, not species ranges
// (LEGEND_NOTE in dataTypeNotes.js).
//
// Each swatch is drawn exactly as its bin is drawn on the map, with the same
// opacity, over the basemap's land colour (set on .legend-swatches in
// index.css), so a swatch looks like a hexagon of that bin on bare land.
//
// scheme is one of COLOUR_SCHEMES; caption can hold markup (the species name
// in italics); summary, leftOut (how many records with no date a year range
// left out), status and areaNote (about an area's own hexagons drawn on the
// map, see areaLegendNote in areaLayers.js) are short lines of text, or null.
export default function Legend({
  scheme, caption, summary = null, leftOut = null, status = null, statusIsError = false, areaNote = null,
}) {
  return (
    <div className="legend">
      <div className="legend-caption">{caption}</div>

      <div className="legend-strip legend-swatches">
        {binColours(scheme).map(([red, green, blue, alpha], index) => (
          <div
            key={index}
            className="legend-swatch"
            style={{ background: `rgba(${red}, ${green}, ${blue}, ${(alpha / 255).toFixed(3)})` }}
          />
        ))}
      </div>

      <div className="legend-strip">
        {legendEdgeLabels(scheme.binEdges).map((label) => (
          <div key={label} className="legend-edge">
            {label}
          </div>
        ))}
      </div>

      {areaNote && <div className="legend-area">{areaNote}</div>}
      {summary && <div className="legend-summary">{summary}</div>}
      {leftOut && <div className="legend-left-out">{leftOut}</div>}
      {status && (
        <div className={statusIsError ? 'legend-status error' : 'legend-status'} role="status">
          {status}
        </div>
      )}

      <div className="legend-note">{LEGEND_NOTE}</div>
    </div>
  )
}
