// What it does: Names the Native Land territories a hexagon or area overlaps.
// Where you see it: Hexagon and area panels, under the reserve note.
// Used by: HexagonPanel.jsx
// Details: see the comment below the imports.

import { useEffect, useId, useMemo, useState } from 'react'
import { cellToBoundary } from 'h3-js'

import { geometryTouchesOutline, outlineOf } from './bcOutline'
import { loadTerritories, territoryName } from './nativeLand'
import { NATIVE_LAND_DIGITAL_URL } from './sources'
import {
  TERRITORY_NAMES_LAST_SEPARATOR, TERRITORY_NAMES_SEPARATOR, TERRITORY_NOTE_AFTER_LINK, TERRITORY_NOTE_BEFORE_LINK,
  TERRITORY_NOTE_BEFORE_NAMES, TERRITORY_NOTE_LINK_TEXT, TERRITORY_NOTE_MAX_NAMES, TERRITORY_NOTE_TITLE,
  territoryNamesMore,
} from './territoryNoteText'

// The "Indigenous territories" note in the hexagon and area panels (Evan's
// decision, Slack, Dec 15, 2026): the Native Land territories the hexagon
// or the area overlaps, named, under the First Nations reserve note and in
// the same kind of box. It shows whether or not the territory layer is on
// the map.
//
// The names stay on the screen only. Native Land's terms do not allow us
// to store or pass on their data, and CSV downloads are kept by whoever
// downloads them, so the names are never put in a CSV download (those are
// made by the API, which knows nothing of territories) or in the page's
// address.

// The outlines of a hexagon (cell, its H3 id) as drawn on the map, from h3
// (closed, [lng, lat]), as a list of one, for the overlap test.
export function hexagonOutlines(cell) {
  return [outlineOf(cellToBoundary(cell, true))]
}

// The outlines of an area's shapes (area.shapes, each with its ring of
// [lng, lat] corners), for the overlap test.
export function areaOutlines(area) {
  return area.shapes.map((shape) => outlineOf(shape.ring))
}

// The names of the territories (collection, a FeatureCollection) whose
// shape overlaps or touches any of the outlines (see outlineOf), each
// exactly as Native Land writes it, once, in alphabetical order (ignoring
// case and accents, then as written). The shapes are only looked at,
// never changed.
export function overlappingTerritoryNames(collection, outlines) {
  const names = new Set()
  for (const feature of collection?.features ?? []) {
    const name = territoryName(feature)
    if (name && !names.has(name)
        && outlines.some((outline) => geometryTouchesOutline(feature?.geometry, outline))) {
      names.add(name)
    }
  }
  const collator = new Intl.Collator('en', { sensitivity: 'base' })
  return [...names].sort((a, b) => collator.compare(a, b) || (a < b ? -1 : a > b ? 1 : 0))
}

// The names joined for the note: "A", "A and B", "A, B and C"; with more
// than TERRITORY_NOTE_MAX_NAMES, the first that many joined with commas,
// then " and N more".
export function territoryNamesText(names) {
  if (names.length > TERRITORY_NOTE_MAX_NAMES) {
    return names.slice(0, TERRITORY_NOTE_MAX_NAMES).join(TERRITORY_NAMES_SEPARATOR)
      + territoryNamesMore(names.length - TERRITORY_NOTE_MAX_NAMES)
  }
  if (names.length <= 1) {
    return names.join('')
  }
  return names.slice(0, -1).join(TERRITORY_NAMES_SEPARATOR) + TERRITORY_NAMES_LAST_SEPARATOR + names[names.length - 1]
}

// The territories for the note: null until they have loaded, and also when
// loading failed (503 with no key, 502, ...), in which case the panel shows
// nothing for this note and no error. Uses the same loader as the map's
// layer (loadTerritories), so the API is asked at most once per page
// visit, by whichever needs it first; a panel never asks again after a
// failure.
export function useLoadedTerritories() {
  const [collection, setCollection] = useState(null)
  useEffect(() => {
    let wanted = true
    loadTerritories(undefined, { retryAfterFailure: false })
      .then((loaded) => {
        if (wanted) {
          setCollection(loaded)
        }
      })
      // A failure shows nothing in the panel (see above).
      .catch(() => {})
    return () => {
      wanted = false
    }
  }, [])
  return collection
}

// The note itself, for the territories (loaded by useLoadedTerritories)
// that overlap the outlines (hexagonOutlines or areaOutlines). Nothing
// while they load, if they failed, or when none overlaps. pageLink (or
// null) is shown under the text: the link to the Indigenous data
// sovereignty page, given only when the reserve note above, which has the
// same link, is not shown.
export function TerritoryNote({ outlines, pageLink = null }) {
  const titleId = useId()
  const collection = useLoadedTerritories()
  const names = useMemo(
    () => (collection ? overlappingTerritoryNames(collection, outlines) : []), [collection, outlines])
  if (names.length === 0) {
    return null
  }
  return (
    <section className="territory-note" aria-labelledby={titleId}>
      <h3 id={titleId} className="territory-note-title">{TERRITORY_NOTE_TITLE}</h3>
      <p>
        {TERRITORY_NOTE_BEFORE_NAMES}{territoryNamesText(names)}{TERRITORY_NOTE_BEFORE_LINK}
        <a href={NATIVE_LAND_DIGITAL_URL} target="_blank" rel="noreferrer">{TERRITORY_NOTE_LINK_TEXT}</a>
        {TERRITORY_NOTE_AFTER_LINK}
      </p>
      {pageLink && <p>{pageLink}</p>}
    </section>
  )
}
