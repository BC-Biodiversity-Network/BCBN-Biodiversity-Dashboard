// What it does: The panel for a clicked hexagon, plus parts others borrow.
// Where you see it: Species map, right side, after a hexagon is clicked.
// Used by: App.jsx, AreaPanel.jsx, HomePage.jsx, RankCard.jsx, SpeciesCard.jsx
// Details: see just below, and above HexagonPanel at the bottom.
//
// The panel for one clicked hexagon (HexagonPanel, at the bottom of this
// file). This file also holds small parts that other files borrow: the
// in-page link (HomePage.jsx, RankCard.jsx, AreaPanel.jsx), the species row
// (RankCard.jsx, AreaPanel.jsx), the area size text (AreaPanel.jsx), the
// "records with no date not counted" line (SpeciesCard.jsx, AreaPanel.jsx),
// and the panel's list pieces that the area panel reuses (AreaPanel.jsx).
import { useEffect, useId, useMemo, useState } from 'react'
import { cellArea } from 'h3-js'

import { cellExportUrl, fetchCell } from './api'
import CsvDownload from './CsvDownload'
import { GBIF_COUNT_NOTE, gbifCellSearchUrl, gbifLeftOutNote } from './gbifLinks'
import RankName, { rankTitle } from './RankName'
import { reminderNamesText } from './reserves'
import {
  INDIGENOUS_PAGE_LABEL, INDIGENOUS_PAGE_SEARCH, NO_LIST, mapSearch, rankKey, speciesMapSearch,
} from './route'
import SpeciesListControls, { SpeciesListPaging, noMatchText, shownText } from './SpeciesListControls'
import { TerritoryNote, areaOutlines, hexagonOutlines } from './TerritoryNote'
import YearBars from './YearBars'
import { yearsLabel } from './yearRange'

// How many species one page of the all-species list holds.
export const PAGE_SIZE = 50

// The statuses that get a coloured chip, as on the species card.
const STATUS_CLASSES = { Red: 'status-red', Blue: 'status-blue', Yellow: 'status-yellow', Exotic: 'status-exotic' }

// A hexagon's size in words, from its id: "Hexagon of about 5.2 km²". The
// area is the hexagon's own (hexagons vary a little in size), to one decimal
// below 10 km² and to the nearest km² above. Visitors are told the size,
// never H3's resolution number.
export function hexagonSizeText(cell) {
  return `Hexagon of about ${km2Text(cellArea(cell, 'km2'))}`
}

// Writes an area for visitors: to one decimal below 10 km², else to the
// nearest km², with commas ("5.2 km²", "1,504 km²").
export function km2Text(value) {
  return value < 10 ? `${value.toFixed(1)} km²` : `${Math.round(value).toLocaleString('en-US')} km²`
}

// The hexagon's totals in words: "6 records of 2 species, all years" or
// "3 records of 1 species, 2018 to 2020".
export function totalsText(data) {
  const records = `${data.records.toLocaleString()} ${data.records === 1 ? 'record' : 'records'}`
  const species = `${data.species.toLocaleString()} species`
  const years = data.years_counted ? yearsLabel(data.years_counted) : 'all years'
  return `${records} of ${species}, ${years}`
}

// "1 record" or "12 records".
function recordsWord(count) {
  return `${count.toLocaleString()} ${count === 1 ? 'record' : 'records'}`
}

// The note when a year range left out records with no date (count of them),
// or null.
export function notCountedText(count) {
  return count ? `${recordsWord(count)} with no date ${count === 1 ? 'is' : 'are'} not counted.` : null
}

// A species' name for the list: the scientific name in italics, then the
// English name from BCSEE when it has one. The area panel's heading for one
// species uses it too.
export function SpeciesNameText({ item }) {
  return (
    <>
      <i>{item.col_name}</i>
      {item.english_name && <span className="hexagon-english"> {item.english_name}</span>}
    </>
  )
}

// A link that calls onFollow() in place of following it (a plain click
// only; with a modifier key it opens as a normal link). Other props (a
// title, an aria-label) go on the link.
export function InPageLink({ href, onFollow, children, ...rest }) {
  return (
    <a
      {...rest}
      href={href}
      onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) {
          return
        }
        event.preventDefault()
        onFollow()
      }}
    >
      {children}
    </a>
  )
}

// The reserve reminder, under a species list: a quiet note (not a pop-up)
// that the hexagons chosen include First Nations reserve land, naming the
// reserves (names, from the API's reserve_names, shown exactly as given; the
// first few, see reminderNamesText), and linking to the Indigenous data page
// under its tab's name, INDIGENOUS_PAGE_LABEL (onOpenPage opens it in place
// of following the link). Nothing at all
// when names is empty or missing. Placeholder wording (Evan, 2026-11-10)
// for the steering committee: it asks visitors to think about how the data
// were collected and about Indigenous data governance, and does not send
// them to contact a Nation, which could flood Nations with requests they
// have no capacity for. The CSV downloads say the same (RESERVE_NOTE in
// backend/api/export.py).
export function ReserveReminder({ names, onOpenPage }) {
  // The title's id, its own in each panel (the area panel can be on the
  // page, hidden, under a hexagon's).
  const titleId = useId()
  if (!names || names.length === 0) {
    return null
  }
  return (
    <section className="reserve-reminder" aria-labelledby={titleId}>
      <h3 id={titleId} className="reserve-reminder-title">First Nations reserve land</h3>
      <p>
        This area includes First Nations reserve land ({reminderNamesText(names)}). Some of these records may
        have been collected on reserve land. Consider how the data were collected, and follow Indigenous data
        governance principles such as OCAP and CARE.
      </p>
      <p>
        <InPageLink href={INDIGENOUS_PAGE_SEARCH} onFollow={onOpenPage}>{INDIGENOUS_PAGE_LABEL}</InPageLink>
      </p>
    </section>
  )
}

// The Indigenous notes under a panel's list: the First Nations reserve note
// (ReserveReminder, for reserveNames, the API's reserve_names), and right
// below it the Indigenous territories note (TerritoryNote) for the hexagon
// (cell) or the area (area), in the same kind of box. The link to the
// Indigenous data sovereignty page is given once: in the reserve note when
// it shows, else at the end of the territory note. onOpenPage opens that
// page in place of following the link.
export function IndigenousNotes({ reserveNames, cell = null, area = null, onOpenPage }) {
  // The area's shapes as text, so the outlines are only worked out again
  // when the shapes change, not each time the panel draws.
  const areaKey = area ? JSON.stringify(area.shapes.map((shape) => shape.ring)) : null
  const outlines = useMemo(
    () => (cell ? hexagonOutlines(cell) : area ? areaOutlines(area) : []),
    // area is read through areaKey, which changes exactly when its shapes do.
    [cell, areaKey])
  const reserveShown = Boolean(reserveNames && reserveNames.length > 0)
  return (
    <>
      <ReserveReminder names={reserveNames} onOpenPage={onOpenPage} />
      <TerritoryNote outlines={outlines} pageLink={reserveShown ? null : (
        <InPageLink href={INDIGENOUS_PAGE_SEARCH} onFollow={onOpenPage}>{INDIGENOUS_PAGE_LABEL}</InPageLink>
      )} />
    </>
  )
}

// Loads one hexagon's answer from /api/hexes/{cell} for the options given
// (see fetchCell), again whenever they change (see useListAnswer).
function useCellAnswer(cell, options) {
  return useListAnswer([cell, options], (signal) => fetchCell(cell, { ...options, signal }))
}

// Loads an answer with a list of species (a hexagon's, an area's) for what
// asking describes (anything that can be written as JSON: the same asking
// gives the same answer), with load(signal), again whenever asking changes;
// a newer request cancels an older one, so a slow answer can never replace
// a newer one. Returns { current, data }: current is the answer (or
// { error }) for this asking, or null while it loads; data is the last
// answer that arrived, kept on screen while a new one loads.
export function useListAnswer(asking, load) {
  const [loaded, setLoaded] = useState(null)
  const request = JSON.stringify(asking)

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
      .then((data) => setLoaded({ request, data }))
      .catch((error) => {
        if (error.name !== 'AbortError') {
          console.error(error)
          setLoaded({ request, error })
        }
      })
    return () => controller.abort()
    // request holds everything the fetch depends on, so it is the only
    // dependency.
  }, [request])

  const current = loaded?.request === request ? loaded : null
  return { current, data: current?.data ?? loaded?.data ?? null }
}

// The message when the answer could not be loaded.
function LoadError({ error }) {
  return (
    <p className="card-message error">
      {error.kind === 'unreachable'
        ? 'This hexagon is not available: the API could not be reached.'
        : `This hexagon could not be loaded: ${error.message}`}
    </p>
  )
}

/**
 * A species' BC statuses (statuses, as the API gives them, such as
 * ["Yellow"]) as coloured chips, each named on hover: in a species list's
 * rows and beside the area panel's heading for one species.
 */
export function StatusChips({ statuses }) {
  return (statuses ?? []).map((status) => (
    <span key={status} className={`status-chip hexagon-chip ${STATUS_CLASSES[status]}`}
      title={`BCSEE status: ${status}`}>
      {status}
    </span>
  ))
}

/**
 * One species in a species list (a hexagon's, the area's or a rank card's):
 * its names (a link that opens its card and map), its BCSEE status chips and
 * its records. onOpen(key) opens it in place of following the link (a plain
 * click); href(key) is the address the link points to, which the page builds
 * with the same function as the address onOpen goes to, so the link opened
 * in a new tab shows the same page. Without href, the species' plain map
 * address.
 */
export function SpeciesRow({ item, onOpen, href = speciesMapSearch }) {
  return (
    <li className="hexagon-row">
      <div className="hexagon-row-line">
        <span className="hexagon-row-names">
          <InPageLink href={href(item.specieskey)} onFollow={() => onOpen(item.specieskey)}>
            <SpeciesNameText item={item} />
          </InPageLink>
          <StatusChips statuses={item.statuses} />
        </span>
        <span className="hexagon-records" title="Records of this species in the hexagon">
          {item.records.toLocaleString()}
        </span>
      </div>
    </li>
  )
}

// The panel on the overview: the hexagon's records and species for the
// chosen years, and its species, a page of PAGE_SIZE at a time, with a
// filter by name and by BC status and a choice of order (see
// SpeciesListControls.jsx). list holds those options ({ q, sort, status,
// page }, from the address) and onListChange(list) changes them.
// onOpenSpecies(key) opens a species' card and map, and speciesHref(key) is
// the address its link points to. On a rank map (rank is { rank, name,
// path }), only the rank's species, with a link to every species in the
// hexagon (onShowAllSpecies, pointing to showAllHref). Under the list, the
// reserve reminder when the hexagon touches a reserve (onOpenIndigenousPage
// opens the page it links to).
function AllSpeciesPanel({
  cell, years, rank = null, list, onListChange, onClose, onOpenSpecies, speciesHref, onShowAllSpecies, showAllHref,
  onOpenIndigenousPage,
}) {
  // The list's options: the same ones give the page shown and the CSV
  // download of the whole list.
  const options = {
    years, q: list.q, status: list.status, sort: list.sort, rank: rank ? { rank: rank.rank, path: rank.path } : null,
  }
  const { current, data } = useCellAnswer(cell, { ...options, offset: (list.page - 1) * PAGE_SIZE, limit: PAGE_SIZE })
  const shown = data ? shownText(data, list) : null
  const notCounted = data?.years_counted ? notCountedText(data.records_no_year_left_out) : null

  return (
    <aside className="species-card hexagon-panel" aria-label="Species in this hexagon" aria-busy={!current}>
      <button type="button" className="card-close" onClick={onClose} aria-label="Close the list of species in this hexagon">
        ×
      </button>
      <h2 className="hexagon-title">
        {rank ? <>{rankTitle(rank.rank)} <RankName rank={rank.rank} name={rank.name} /> in this hexagon</>
          : 'Species in this hexagon'}
      </h2>
      <p className="hexagon-size">{hexagonSizeText(cell)}</p>
      {current?.error && <LoadError error={current.error} />}
      {!data && !current?.error && <p className="card-message">Loading the species in this hexagon...</p>}
      {data && (
        <>
          <p className="hexagon-totals">{totalsText(data)}</p>
          {notCounted && <p className="hexagon-note">{notCounted}</p>}
          {data.species > 0 && (
            <>
              <SpeciesListControls list={list} data={data} onChange={onListChange}
                filterLabel="Filter the species in this hexagon by name" />
              {shown && <p className="species-list-shown">{shown}</p>}
              {/* The whole list as a CSV file, for the options asked for;
                  not while they load, after an error, or with nothing to list. */}
              <CsvDownload href={cellExportUrl(cell, options)}
                disabled={!current || Boolean(current.error) || data.matching === 0}
                label="Download the species in this hexagon as a CSV file" />
              {data.matching === 0
                ? <p className="hexagon-note">{noMatchText(list)}</p>
                : (
                  <ol className="hexagon-species" start={data.offset + 1}>
                    {data.results.map((item) => (
                      <SpeciesRow key={item.specieskey} item={item} onOpen={onOpenSpecies} href={speciesHref} />
                    ))}
                  </ol>
                )}
              <SpeciesListPaging data={data} list={list} onChange={onListChange} />
            </>
          )}
          {rank && data.species === 0 && (
            <p className="hexagon-note">
              No species of this {rank.rank} in this hexagon{data.years_counted ? ' for these years' : ''}.
            </p>
          )}
          <IndigenousNotes reserveNames={data.reserve_names} cell={cell} onOpenPage={onOpenIndigenousPage} />
          {rank && (
            <p className="hexagon-show-all">
              <InPageLink href={showAllHref} onFollow={onShowAllSpecies}>
                Show all species in this hexagon
              </InPageLink>
            </p>
          )}
          <HexagonGbifLink cell={cell} yearsCounted={data.years_counted} rank={rank} list={list} />
          <p className="hexagon-sources">
            Scientific names from the Catalogue of Life, via GBIF; English names and statuses
            from {data.english_name_source}. Records counted after merging keys, as on the maps.
          </p>
        </>
      )}
    </aside>
  )
}

// The all-species panel's link to every record in the hexagon on GBIF, in a
// new tab: the hexagon's own outline as GBIF's location, every species, and
// the years the answer counted (yearsCounted, [from, to], or null for all
// years). Under it, what GBIF's count may differ by, and, when the list has
// filters the link cannot carry (a rank, a name filter, a BC status filter;
// rank and list as the panel has them), a note naming them.
function HexagonGbifLink({ cell, yearsCounted, rank, list }) {
  const leftOut = gbifLeftOutNote({ place: 'hexagon', rank, list })
  return (
    <>
      <p className="hexagon-gbif">
        <a href={gbifCellSearchUrl({ cell, years: yearsCounted })} target="_blank" rel="noopener noreferrer">
          See these records on GBIF
        </a>
      </p>
      <p className="hexagon-note">{GBIF_COUNT_NOTE}</p>
      {leftOut && <p className="hexagon-note">{leftOut}</p>}
    </>
  )
}

/**
 * The records of one species in a hexagon (or, for the area panel, in an
 * area), when it has some: how many and when, the chart by year, the note
 * about records with no date, and the link to the same records on GBIF.
 * place is the word after "in this" ("hexagon" or "area"); spread, if
 * given, follows the years in the same sentence ("in 12 of the area's 45
 * hexagons"); gbifHref is the GBIF link (by default the hexagon's own
 * search, from cell) and gbifNotes the notes under it (by default the GBIF
 * count note alone). With the defaults it shows exactly what the hexagon
 * panel always has.
 */
export function SpeciesRecords({
  asked, cell = null, yearsCounted, place = 'hexagon', spread = null, gbifHref = null, gbifNotes = [GBIF_COUNT_NOTE],
}) {
  const range = yearsCounted ? yearsLabel(yearsCounted) : 'all years'
  const noDate = asked.records_no_year
  const noDateNote = yearsCounted
    ? notCountedText(noDate)
    : noDate > 0 && `${noDate.toLocaleString()} of these records ${noDate === 1 ? 'has' : 'have'} no date, so `
      + `${noDate === 1 ? 'it is' : 'they are'} not in the chart.`
  const datedRecords = asked.records_per_year.reduce((sum, item) => sum + item.records, 0)

  return (
    <>
      <p className="hexagon-totals">
        <strong>{asked.records.toLocaleString()}</strong> {asked.records === 1 ? 'record' : 'records'} in
        this {place}, {range}{spread ? `, ${spread}` : ''}.
      </p>
      {datedRecords > 0 && (
        <p className="hexagon-years">
          {asked.first_year === asked.last_year
            ? `All from ${asked.first_year}.`
            : `First record ${asked.first_year}, last ${asked.last_year}.`}
        </p>
      )}
      {datedRecords > 0 && <YearBars perYear={asked.records_per_year} span={yearsCounted} place={place} />}
      {noDateNote && <p className="hexagon-note">{noDateNote}</p>}
      <p className="hexagon-gbif">
        <a href={gbifHref ?? gbifCellSearchUrl({ keys: asked.gbif_keys, cell, years: yearsCounted })}
          target="_blank" rel="noopener noreferrer">
          See these {recordsWord(asked.records)} on GBIF
        </a>
      </p>
      {gbifNotes.map((note) => <p key={note} className="hexagon-note">{note}</p>)}
    </>
  )
}

/**
 * What a species' panel says instead of its records: that the
 * sensitive-species rule hides them at this size (asked.records null), or
 * that it has none in this place ("hexagon" or "area") for the years, with
 * the records with no date a year range left out (yearsCounted, or null for
 * all years). Nothing when it has records.
 */
export function NoSpeciesRecords({ asked, place, yearsCounted }) {
  if (asked.records === null) {
    return <p className="hexagon-totals">Records of this species are not shown for this {place}.</p>
  }
  if (asked.records > 0) {
    return null
  }
  const noDate = yearsCounted ? notCountedText(asked.records_no_year) : null
  return (
    <>
      <p className="hexagon-totals">
        No records of <i>{asked.col_name}</i> in this {place}
        {yearsCounted ? `, ${yearsLabel(yearsCounted)}` : ''}.
      </p>
      {noDate && <p className="hexagon-note">{noDate}</p>}
    </>
  )
}

// The panel on a species map: that species alone in the hexagon, its
// records for the chosen years (or that it has none, or, when the
// sensitive-species rule hides it at this size, nothing about them), and a
// link to show every species in the hexagon on the overview
// (onShowAllSpecies, pointing to showAllHref), then the reserve reminder
// when the hexagon touches a reserve.
function SpeciesPanel({ cell, years, species, onClose, onShowAllSpecies, showAllHref, onOpenIndigenousPage }) {
  const { current, data } = useCellAnswer(cell, { years, species: species.key, limit: 1 })
  const asked = data?.species_asked_for ?? null
  const name = asked?.col_name ?? species.name

  return (
    <aside className="species-card hexagon-panel" aria-label="This species in this hexagon" aria-busy={!current}>
      <button type="button" className="card-close" onClick={onClose} aria-label="Close this hexagon">
        ×
      </button>
      <h2 className="hexagon-title">{name ? <i>{name}</i> : 'This species'} in this hexagon</h2>
      <p className="hexagon-size">{hexagonSizeText(cell)}</p>
      {current?.error && <LoadError error={current.error} />}
      {!data && !current?.error && <p className="card-message">Loading this hexagon...</p>}
      {asked && <NoSpeciesRecords asked={asked} place="hexagon" yearsCounted={data.years_counted} />}
      {asked && asked.records > 0 && <SpeciesRecords asked={asked} cell={cell} yearsCounted={data.years_counted} />}
      {data && data.species > 0 && (
        <p className="hexagon-show-all">
          <InPageLink href={showAllHref} onFollow={onShowAllSpecies}>
            Show all {data.species.toLocaleString()} species in this hexagon
          </InPageLink>
        </p>
      )}
      {data && !current?.error && (
        <IndigenousNotes reserveNames={data.reserve_names} cell={cell} onOpenPage={onOpenIndigenousPage} />
      )}
      {asked && (
        <p className="hexagon-sources">
          Name from the Catalogue of Life, via GBIF. Records counted after merging keys, as on the maps.
        </p>
      )}
    </aside>
  )
}

// The panel for one clicked hexagon, in the side panel where the species
// card goes. On the overview (species and rank null) it lists every species
// in the hexagon (see AllSpeciesPanel); on a species map (species is { key,
// name, ... }) it is about that species alone (see SpeciesPanel); on a rank
// map (rank is { rank, name, path }) it lists that rank's species in the
// hexagon, with a link to every species there. onOpenSpecies(key) opens a
// species' card and map, onShowAllSpecies switches to the overview's panel
// for the same hexagon, and onClose closes the panel. speciesHref(key) and
// showAllHref are the addresses those two links point to: the page builds
// them with the same functions as the addresses a plain click goes to, so a
// link opened in a new tab or copied shows the same page (the area, the
// years, the reserve layer's switch). Without them, the plain addresses of
// the species' map and of the hexagon on the overview. list and
// onListChange are the options of its species list (see AllSpeciesPanel).
// onOpenIndigenousPage opens the Indigenous data page, from the reserve
// reminder. The page gives the panel the hexagon id as its React key, so
// each hexagon starts afresh.
export default function HexagonPanel({
  cell, years, species, rank = null, list = NO_LIST, onListChange = () => {}, onClose, onOpenSpecies,
  speciesHref = speciesMapSearch, onShowAllSpecies, showAllHref = null, onOpenIndigenousPage = () => {},
}) {
  const showAll = showAllHref ?? mapSearch({ cell })
  if (species) {
    return (
      <SpeciesPanel cell={cell} years={years} species={species} onClose={onClose} onShowAllSpecies={onShowAllSpecies}
        showAllHref={showAll} onOpenIndigenousPage={onOpenIndigenousPage} />
    )
  }
  return (
    <AllSpeciesPanel key={rank ? rankKey(rank) : 'all'} cell={cell} years={years} rank={rank} list={list}
      onListChange={onListChange} onClose={onClose} onOpenSpecies={onOpenSpecies} speciesHref={speciesHref}
      onShowAllSpecies={onShowAllSpecies} showAllHref={showAll} onOpenIndigenousPage={onOpenIndigenousPage} />
  )
}
