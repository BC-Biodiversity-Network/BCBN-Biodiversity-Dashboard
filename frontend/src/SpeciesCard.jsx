// What it does: The species card: names, statuses, records, links, sources.
// Where you see it: Species map, right side, after a species is picked.
// Used by: App.jsx
// Details: see the comment above SpeciesCard below.

import { Fragment, useEffect, useState } from 'react'

import { fetchSpecies } from './api'
import { BCSEE_LIST_HELP_URL, bcseeDefinition } from './bcseeDefinitions'
import InfoTip from './InfoTip'
import { ClassificationLine } from './RankCard'
import OglBcStatement from './OglBcStatement'
import { yearsKey, yearsLabel } from './yearRange'
import { RANKS, speciesDatasetsSearch } from './route'
import { BCSEE_URL, bcseeCitation, bcseeCitationEnd, citationDate, colRelease } from './sources'
import { GBIF_COUNT_NOTE, gbifBcSearchUrl } from './gbifLinks'
import { notCountedText } from './HexagonPanel'

// The BCSEE values that are conservation statuses, each with its own chip
// colour. Every other value (Not Reviewed, Unknown, Accidental, No Status,
// ...) gets a grey chip.
const SHOWN_STATUSES = ['Red', 'Blue', 'Yellow', 'Exotic']

// How BCSEE's levels below the species are written in a sentence, one and
// several.
const LEVEL_WORDS = {
  Subspecies: ['subspecies', 'subspecies'],
  Variety: ['variety', 'varieties'],
  Population: ['population', 'populations'],
}

// The explanation behind the "?" next to the name and authorship, using this
// card's own authorship and scientific name, both exactly as stored. The
// sentence about parentheses is only added when the authorship has them.
function AuthorshipHelp({ name }) {
  return (
    <>
      “{name.col_authorship}” is the authorship of the scientific name{' '}
      <i>{name.col_name}</i>: who first named this species and, if a year is shown, the
      year they named it.
      {name.col_authorship.includes('(') && (
        <span className="tip-paragraph">
          Parentheses around the authorship, as in “(Linnaeus, 1766)”, mean the species was
          first described under a different name, usually in a different genus, and later
          given its current name.
        </span>
      )}
    </>
  )
}

// The species card panel. requestedKey is the key to show: the one picked in
// search, or the old merged key that was typed, so the API can say it was
// merged. meta is /api/meta (or null while it loads), for the GBIF download
// citation. onClose returns to the plain overview. onLoaded(card), if
// given, is called when the card arrives. onOpenDatasets(key), if given,
// opens the Datasets page for the species, in place of following the link.
// onOpenRank(rankRef) opens a rank of the classification line, and
// rankHref(rankRef), if given, is the address each rank's link points to,
// built by the page with the same function as the address onOpenRank goes
// to (without it, the rank's plain address; see ClassificationLine). years
// is the map's year range ({ from, to }, or null for all years): the card
// asks for it, so its record numbers count only those years, as the map
// does (see RecordsSection).
export default function SpeciesCard({
  requestedKey, meta, onClose, onLoaded, onOpenDatasets, onOpenRank = () => {}, rankHref, years = null,
}) {
  // The card as { request, key, card } once it arrives, or { request, key,
  // error } if it fails; request is the species and the years asked for.
  // Keeping them with it means a card is only ever shown for the species
  // that was asked for, never a previous one, and its record numbers only
  // for the years asked for.
  const [loaded, setLoaded] = useState(null)
  const request = JSON.stringify([requestedKey, yearsKey(years)])

  // Fetches the card whenever a different species or year range is asked
  // for, and cancels the request for the previous one if it has not
  // arrived yet.
  useEffect(() => {
    const controller = new AbortController()
    fetchSpecies(requestedKey, { signal: controller.signal, years })
      .then((card) => {
        setLoaded({ request, key: requestedKey, card })
        onLoaded?.(card)
      })
      .catch((error) => {
        if (error.name !== 'AbortError') {
          console.error(error)
          setLoaded({ request, key: requestedKey, error })
        }
      })
    return () => controller.abort()
    // request holds the species and the years, all the fetch depends on.
  }, [request])

  const loadedHere = loaded?.request === request ? loaded : null
  // While another year range loads for the same species, the card stays
  // (its name, photo and status do not depend on the years), but its
  // records section says it is loading rather than show the old numbers.
  const sameSpecies = loaded?.key === requestedKey && loaded.card ? loaded : null
  const current = loadedHere ?? sameSpecies
  const recordsLoading = !loadedHere

  return (
    <aside className="species-card" aria-label="Species card" aria-busy={recordsLoading}>
      <button type="button" className="card-close" onClick={onClose}
        aria-label="Close the species card and return to the overview">
        ×
      </button>
      {!current && <p className="card-message">Loading the species card...</p>}
      {current?.error && <CardError error={current.error} requestedKey={requestedKey} />}
      {current?.card && (
        <CardBody card={current.card} meta={meta} onOpenDatasets={onOpenDatasets} onOpenRank={onOpenRank}
          rankHref={rankHref} recordsLoading={recordsLoading} />
      )}
    </aside>
  )
}

// The message shown instead of a card: the key has no card, the API cannot
// be reached, or something else went wrong.
function CardError({ error, requestedKey }) {
  let message = `The species card could not be loaded: ${error.message}`
  if (error.status === 404) {
    message = `No species card for key ${requestedKey}: there are no records of it in BC.`
  } else if (error.kind === 'unreachable') {
    message = 'The species card is not available: the API could not be reached.'
  }
  return <p className="card-message error">{message}</p>
}

// Everything on a loaded card, top to bottom (rankHref: see SpeciesCard).
// recordsLoading is true while the card for a new year range loads (see
// RecordsSection).
function CardBody({ card, meta, onOpenDatasets, onOpenRank, rankHref, recordsLoading = false }) {
  return (
    <>
      <CardTitle card={card} onOpenRank={onOpenRank} rankHref={rankHref} />
      {card.merged_from && <MergedKeyNote card={card} />}
      <SpeciesImage image={card.image} name={card.name.col_name} />
      <BcseeSection bcsee={card.bcsee} />
      <DatasetsLine card={card} onOpen={onOpenDatasets} />
      <RecordsSection card={card} loading={recordsLoading} />
      <SourcesSection card={card} meta={meta} />
    </>
  )
}

// How many datasets of the Datasets page (BC data, as it shows by default;
// Lunaris and DataONE) mention this species, linked to that page filtered to
// it; or a line saying none do. Nothing for an API from before the links.
// Named "BC research datasets from Lunaris and DataONE" so they are not
// taken for the GBIF datasets of the Records section.
export function DatasetsLine({ card, onOpen }) {
  const count = card.mentioned_in_datasets?.count
  if (count == null) {
    return null
  }
  if (count === 0) {
    return <p className="card-datasets-line">No BC research datasets from Lunaris and DataONE mention this species</p>
  }
  const text = `${count.toLocaleString()} BC research ${count === 1 ? 'dataset' : 'datasets'} from Lunaris and DataONE `
    + `${count === 1 ? 'mentions' : 'mention'} this species`
  return (
    <p className="card-datasets-line">
      <a
        href={speciesDatasetsSearch(card.specieskey)}
        onClick={(event) => {
          if (!onOpen || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) {
            return
          }
          event.preventDefault()
          onOpen(card.specieskey)
        }}
      >
        {text}
      </a>
    </p>
  )
}

// The names of the keys merged into this card under another name (the
// Catalogue of Life lists each as a synonym of this species), by key. Empty
// for a card with only same-name merges, and for an API from before
// merged_names.
function synonymNames(card) {
  return new Map((card.name.merged_names ?? []).map((merged) => [merged.key, merged]))
}

// A name with its authorship, the name in italics.
function NameWithAuthor({ name }) {
  return (
    <>
      <i>{name.col_name}</i>
      {name.col_authorship && ` ${name.col_authorship}`}
    </>
  )
}

// Said when the card was opened from an old key that was merged into it:
// why it was merged. Placeholder wording until it is decided.
function MergedKeyNote({ card }) {
  const synonym = synonymNames(card).get(card.merged_from)
  return (
    <p className="card-note">
      You searched for {card.merged_from}, an old key that was merged into{' '}
      {card.specieskey}:{' '}
      {synonym
        ? <>the Catalogue of Life lists its name, <NameWithAuthor name={synonym} />, as a
          synonym of this species.</>
        : 'both keys have exactly the same species name.'}
    </p>
  )
}

// The top of the card: the Catalogue of Life name in italics, exactly as
// stored (a subgenus in brackets included), with its authorship as stored
// and a "?" explaining what the authorship is (no "?" when the card has no
// authorship, as 454 of 38,992 cards had in October 2026, since there is
// then nothing to explain); the classification from
// kingdom to genus, each rank opening its page (onOpenRank, its link
// pointing to rankHref(rankRef), see SpeciesCard); and the
// species' own common name from BCSEE when there
// is one. When BCSEE lists separate species on this key, the API sends no
// common name, so none is shown here; each BCSEE entry shows its own.
function CardTitle({ card, onOpenRank, rankHref }) {
  const { name } = card
  return (
    <header className="card-title">
      <h2>
        <span className="scientific-name">{name.col_name}</span>
        {name.col_authorship && (
          <>
            <span className="card-authorship"> {name.col_authorship}</span>
            <InfoTip label="?" className="help-button" ariaLabel="What is the authorship?">
              <AuthorshipHelp name={name} />
            </InfoTip>
          </>
        )}
      </h2>
      {/* The old names of keys merged into this card. Placeholder wording
          until it is decided. */}
      {[...synonymNames(card).values()].map((merged) => (
        <p className="card-previous-name" key={merged.key}>
          Previously known as: <NameWithAuthor name={merged} />
        </p>
      ))}
      <ClassificationLine path={taxonomyPath(card.taxonomy)} onOpenRank={onOpenRank} rankHref={rankHref} />
      {card.english_name && (
        <p className="card-common-name">
          {card.english_name}
          <span className="card-tag">Common name from BCSEE</span>
        </p>
      )}
    </header>
  )
}

// The card's classification as a rank path, kingdom to genus, a rank GBIF
// leaves out as null (see ClassificationLine).
function taxonomyPath(taxonomy) {
  return RANKS.map((rank) => ({ rank, name: taxonomy[rank] || null }))
}

// The species photo with its full credit: creator, licence with its link,
// and a link to the original. The API only sends a photo when all of these
// are known. The whole photo is always shown, never cropped, which an ND
// licence requires. For a licence other than CC0 or the Public Domain Mark
// the copyright holder is shown too. If the photo fails to load, a note
// replaces it.
function SpeciesImage({ image, name }) {
  const [failed, setFailed] = useState(false)

  if (!image) {
    return <p className="card-no-image">No fully credited photo available.</p>
  }

  const publicDomain = image.license_code === 'CC0_1_0' || image.license_code === 'PDM_1_0'
  const holder = image.rightsholder || image.creator

  return (
    <figure className="card-image">
      {failed ? (
        <p className="card-no-image">
          The photo could not be loaded.{' '}
          <a href={image.page_url} target="_blank" rel="noreferrer">See the original</a>.
        </p>
      ) : (
        <img
          src={image.url}
          alt={`Photo of ${name}`}
          className={image.no_derivatives ? 'whole-image no-derivatives' : 'whole-image'}
          onError={() => setFailed(true)}
        />
      )}
      <figcaption className="card-credit">
        Photo: {image.creator}
        {!publicDomain && holder && ` · © ${holder}`}
        {' · '}
        {image.license_url ? (
          <a href={image.license_url} target="_blank" rel="noreferrer">{image.license_label}</a>
        ) : (
          image.license_label
        )}
        {' · '}
        <a href={image.page_url} target="_blank" rel="noreferrer">View original</a>
      </figcaption>
    </figure>
  )
}

// What a BCSEE entry applies to: 'whole' (the whole species), 'separate' (a
// species BCSEE lists separately, though the Catalogue of Life counts it as
// part of this one) or 'part' (a subspecies, variety or population). Uses
// BCSEE's own level for the entry; for a card from an older file without it,
// falls back on is_species_level.
export function entryScope(entry, separate) {
  const level = entry.classification_level
  const speciesLevel = level ? level === 'Species' : entry.is_species_level || separate
  if (!speciesLevel) {
    return 'part'
  }
  return separate ? 'separate' : 'whole'
}

// The word for an entry's level below the species ("subspecies", "variety",
// "population"), or a general phrase when the level is not known.
function levelWord(entry, plural = false) {
  const words = LEVEL_WORDS[entry.classification_level]
  if (!words) {
    return plural ? 'subspecies, varieties or populations' : 'subspecies, variety or population'
  }
  return words[plural ? 1 : 0]
}

// Works out how the BCSEE section describes what its statuses apply to. If
// every entry has the same scope, it is said once at the top; if they
// differ, a line goes under each entry. Returns { heading, intro,
// perEntry }.
export function scopeSummary(entries, separate) {
  const scopes = entries.map((entry) => entryScope(entry, separate))
  const allSame = scopes.every((scope) => scope === scopes[0])
  const separateCount = scopes.filter((scope) => scope === 'separate').length

  let heading = 'BC conservation status'
  if (allSame && scopes[0] === 'whole') {
    heading = 'BC conservation status (applies to the whole species)'
  }

  let intro = null
  if (separateCount > 0) {
    // Entries below the species can sit on the same card (a subspecies of one
    // of the separate BCSEE species); they are counted too, so the number
    // matches the list.
    const parts = entries.filter((entry, index) => scopes[index] === 'part')
    const partWords = [...new Set(parts.map((entry) => levelWord(entry, parts.length > 1)))]
    const alsoParts = parts.length > 0 ? ` and ${parts.length} ${partWords.join(' and ')}` : ''
    intro = 'This card follows the Catalogue of Life, which treats these as one species. ' +
      `BCSEE lists them as ${separateCount} separate species${alsoParts}, each with its own status:`
  } else if (allSame && scopes[0] === 'part') {
    const words = [...new Set(entries.map((entry) => levelWord(entry, entries.length > 1)))]
    intro = entries.length === 1
      ? `BCSEE has no entry for the species as a whole, only for this ${words[0]}:`
      : `BCSEE has no entry for the species as a whole, only for these ${words.join(' and ')}:`
  }

  return { heading, intro, perEntry: !allSame }
}

// DRAFT for Evan to review: the note shown once in the BC status section
// when at least one entry has a federal status. exportDate is the date of
// the BCSEE export in words ("May 5, 2026"), so the note follows the data.
export const FEDERAL_NOTE = (exportDate) =>
  `Federal statuses as recorded in BCSEE (export of ${exportDate}). COSEWIC assesses species ` +
  'at risk in Canada; SARA Schedule 1 is the legal list under the Species at Risk Act. For ' +
  'the current federal listing, see the Species at Risk Public Registry.'

// Whether a federal field has a value: the API sends null when BCSEE's
// cell is empty, and an older API leaves the field out.
function present(value) {
  return value !== null && value !== undefined && value !== ''
}

// The year of a federal date as BCSEE stores it ("2014-05-01" gives
// "2014"), or null when there is no date. A date in any other shape is
// shown as it is rather than dropped.
function dateYear(date) {
  if (!present(date)) {
    return null
  }
  const year = /^(\d{4})-/.exec(date)
  return year ? year[1] : date
}

// The federal status lines of one BCSEE entry, worded as on the card and
// with the values word for word from BCSEE (a combined value such as
// "Endangered / Threatened" stays whole):
//   "COSEWIC: Endangered (2014)"
//   "SARA Schedule 1: Threatened (2003)", or "SARA Schedule 3 (2005)" when
//   the schedule has no status.
// The year is left out when there is no date. An entry with no federal
// value gives an empty list, so nothing extra is shown.
export function federalLines(entry) {
  const withYear = (text, date) => (dateYear(date) ? `${text} (${dateYear(date)})` : text)
  const lines = []
  if (present(entry.cosewic)) {
    lines.push(withYear(`COSEWIC: ${entry.cosewic}`, entry.cosewic_date))
  }
  if (present(entry.sara_schedule)) {
    const status = present(entry.sara_status) ? `: ${entry.sara_status}` : ''
    lines.push(withYear(`SARA Schedule ${entry.sara_schedule}${status}`, entry.sara_date))
  } else if (present(entry.sara_status)) {
    // Not in the current data: a SARA status with no schedule. Shown
    // rather than hidden, without inventing a schedule.
    lines.push(withYear(`SARA: ${entry.sara_status}`, entry.sara_date))
  }
  return lines
}

// The BCSEE export date ("2026-05-05") in words for the federal note
// ("May 5, 2026"); the date as it is if it cannot be read.
export function exportDateWords(isoDate) {
  const date = new Date(`${isoDate}T00:00:00Z`)
  if (Number.isNaN(date.getTime())) {
    return isoDate
  }
  return date.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
}

// React's key for one BCSEE entry in the card's list, which must be
// different for every entry. The name and status are not enough: two
// entries can share both (two Sockeye populations with the same English
// name and the same status, for example). Each entry's BCSEE element codes
// are its own (the pipeline gives every element code to exactly one entry),
// so they are the key when the API sends them; otherwise the entry's place
// in the list, with its name.
export function bcseeEntryKey(entry, index) {
  const codes = entry.element_codes ?? []
  return codes.length > 0 ? `codes:${codes.join(' ')}` : `entry ${index}:${entry.scientific_label}`
}

// The conservation status section. Everything in it comes from BCSEE, and
// every status chip says so; the source and its dates are in the Sources
// section at the bottom. Each entry shows its federal status under it when
// BCSEE has one, and the federal note is added once, only when at least
// one entry has a federal value.
function BcseeSection({ bcsee }) {
  const entries = bcsee.entries
  const separate = bcsee.has_separate_bcsee_species
  const { heading, intro, perEntry } = entries.length > 0
    ? scopeSummary(entries, separate)
    : { heading: 'BC conservation status', intro: null, perEntry: false }
  const anyFederal = entries.some((entry) => federalLines(entry).length > 0)

  return (
    <section className="card-section" aria-label="BC conservation status">
      <h3>{heading}</h3>
      {bcsee.state === 'not_in_bcsee' && (
        <p className="bcsee-summary">Not in BCSEE: it has no entry for this species.</p>
      )}
      {bcsee.state === 'unknown' && (
        <p className="bcsee-summary">BCSEE status not known for this species.</p>
      )}
      {intro && <p className="bcsee-summary">{intro}</p>}
      {entries.length > 0 && (
        <ul className="bcsee-entries">
          {entries.map((entry, index) => (
            <BcseeEntry
              key={bcseeEntryKey(entry, index)}
              entry={entry}
              scope={perEntry ? entryScope(entry, separate) : null}
            />
          ))}
        </ul>
      )}
      {anyFederal && (
        <p className="bcsee-federal-note">{FEDERAL_NOTE(exportDateWords(bcsee.status_source_date))}</p>
      )}
    </section>
  )
}

// One BCSEE entry: its value as a chip that names BCSEE and opens BCSEE's
// definition, its scientific name in italics with its common name, its
// federal status lines when BCSEE has any (see federalLines), and, when
// the entries on the card apply to different things, what this one
// applies to (scope; null when it is said once at the top).
function BcseeEntry({ entry, scope }) {
  const isStatus = SHOWN_STATUSES.includes(entry.status)
  const chipClass = isStatus ? `status-chip status-${entry.status.toLowerCase()}` : 'status-chip status-none'

  return (
    <li className="bcsee-entry">
      <InfoTip
        label={`BCSEE: ${entry.status}`}
        className={chipClass}
        ariaLabel={`BCSEE: ${entry.status}. What does this mean?`}
      >
        <strong>{entry.status}</strong> (BCSEE): {bcseeDefinition(entry.status)}
      </InfoTip>
      <span className="bcsee-label">
        <span className="scientific-name">{entry.scientific_label}</span>
        {entry.common_label && ` (common name: ${entry.common_label})`}
      </span>
      {federalLines(entry).map((line) => (
        <span key={line} className="bcsee-federal">{line}</span>
      ))}
      {scope && <ScopeLine entry={entry} scope={scope} />}
    </li>
  )
}

// The short line under an entry saying what it applies to.
function ScopeLine({ entry, scope }) {
  if (scope === 'whole') {
    return <span className="bcsee-scope">Applies to the whole species.</span>
  }
  if (scope === 'separate') {
    return (
      <span className="bcsee-scope">
        Applies to the separate BCSEE species{' '}
        <span className="scientific-name">{entry.scientific_label}</span> only.
      </span>
    )
  }
  return (
    <span className="bcsee-scope">
      Applies to {levelWord(entry)} <span className="scientific-name">{entry.scientific_label}</span> only.
    </span>
  )
}

/**
 * " (all years)" after a number of the card that stays for all years while
 * a year range is set (field, as the API names it in all_years, such as
 * "records.n_datasets"), or "" when the card has no year range or the
 * number follows it.
 */
export function allYearsMark(card, field) {
  return card.all_years?.includes(field) ? ' (all years)' : ''
}

/**
 * The line at the top of the records section when a year range is set,
 * worded like the rank card's, or null for all years.
 */
export function cardYearsText(card) {
  return card.years_counted
    ? `Record numbers on this card count only the records from ${yearsLabel(card.years_counted)}, as on the map; `
      + 'dataset numbers are for all years.'
    : null
}

// The sentence about records with no date, or nothing when there are none.
export function noDateSentence(count) {
  if (!count) {
    return null
  }
  return count === 1
    ? '1 of these records has no date.'
    : `${count.toLocaleString()} of these records have no date.`
}

// A list of names in italics, joined the way a sentence lists them: "A",
// "A and B", "A, B and C". The key has the name's place in the list as
// well as the name, because two merged keys can have the same name (the
// same name by different authors, for example).
function ItalicNames({ names }) {
  return names.map((name, index) => (
    <Fragment key={`${index}:${name}`}>
      {index > 0 && (index === names.length - 1 ? ' and ' : ', ')}
      <i>{name}</i>
    </Fragment>
  ))
}

// How many records came from keys merged into this card, and why each was
// merged. A key merged because the Catalogue of Life lists its name as a
// synonym of this species is named by that name (from merged_names, in
// italics, without authorship); a key with exactly the same species name is
// named by its key, since the names are identical. Placeholder wording until
// it is decided.
function MergedRecordsNote({ card }) {
  const { records } = card
  const synonyms = synonymNames(card)
  const sameName = records.merged_keys.filter((key) => !synonyms.has(key))
  const synonymNamesList = records.merged_keys.filter((key) => synonyms.has(key))
    .map((key) => synonyms.get(key).col_name)
  const count = (
    <>
      Includes {records.merged_record_count.toLocaleString()}{' '}
      {records.merged_record_count === 1 ? 'record' : 'records'}
      {allYearsMark(card, 'records.merged_record_count')} filed under{' '}
    </>
  )
  const keys = `${sameName.length === 1 ? 'key' : 'keys'} ${sameName.join(', ')}`
  const nameWord = synonymNamesList.length === 1 ? 'the name' : 'the names'
  const SAME = 'because the species name is exactly the same'
  const synonymWhy = synonymNamesList.length === 1
    ? 'because the Catalogue of Life lists that name as a synonym of this species'
    : 'because the Catalogue of Life lists those names as synonyms of this species'

  if (synonymNamesList.length === 0) {
    return <p className="card-note">{count}{keys}, merged into this species {SAME}.</p>
  }
  if (sameName.length === 0) {
    return (
      <p className="card-note">
        {count}{nameWord} <ItalicNames names={synonymNamesList} />, merged into this
        species {synonymWhy}.
      </p>
    )
  }
  // Both kinds on one card: the record count cannot be split by key, so one
  // sentence names both and says why for each.
  return (
    <p className="card-note">
      {count}{keys} and {nameWord} <ItalicNames names={synonymNamesList} />, merged into
      this species: {sameName.join(', ')} {SAME}, <ItalicNames names={synonymNamesList} />{' '}
      {synonymWhy}.
    </p>
  )
}

// The records section: how many, over which years, from how many datasets,
// how many have no date, and the GBIF datasets with the most records of the
// species. Says how many records came from keys merged into this one, and
// links to the species' BC records on GBIF (see BcRecordsOnGbif).
// The GBIF download the records were counted from is cited in the Sources
// section, so it is not repeated here. With a year range (the card's
// years_counted), the record count and the years count only those years,
// a line at the top says so, records with no date are said not to be
// counted, and the numbers the API lists in all_years get "(all years)".
// While the card for a new year range loads (loading), only the heading
// and a loading line, never the old numbers.
function RecordsSection({ card, loading = false }) {
  const { records } = card
  if (loading) {
    return (
      <section className="card-section" aria-label="Records">
        <h3>Records in BC</h3>
        <p className="card-message">Loading the records for these years...</p>
      </section>
    )
  }
  const years = records.first_year === null ? '' : `, ${records.first_year} to ${records.last_year}`
  const noDate = card.years_counted
    ? notCountedText(records.records_no_year_left_out)
    : noDateSentence(records.records_no_year)
  const yearsLine = cardYearsText(card)
  return (
    <section className="card-section" aria-label="Records">
      <h3>Records in BC</h3>
      {yearsLine && <p className="rank-years">{yearsLine}</p>}
      <p>
        <strong>{records.record_count.toLocaleString()}</strong>{' '}
        {records.record_count === 1 ? 'record' : 'records'}{years}, from{' '}
        {records.n_datasets.toLocaleString()} GBIF {records.n_datasets === 1 ? 'dataset' : 'datasets'}
        {allYearsMark(card, 'records.n_datasets')}.
        {noDate && ` ${noDate}`}
      </p>
      {records.merged_keys.length > 0 && <MergedRecordsNote card={card} />}
      <BcRecordsOnGbif card={card} />
      {card.top_datasets.length > 0 && (
        <>
          <h4>GBIF datasets with the most records of this species{allYearsMark(card, 'top_datasets')}</h4>
          <ul className="card-datasets">
            {card.top_datasets.map((dataset) => (
              <li key={dataset.datasetkey}>
                <a href={`https://www.gbif.org/dataset/${dataset.datasetkey}`}
                  target="_blank" rel="noreferrer">
                  {dataset.title || dataset.datasetkey}
                </a>
                <span className="dataset-count">{dataset.records.toLocaleString()}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

// The link to the species' BC records on GBIF, in a new tab: a GBIF
// search for the card's own key and every key merged into it (the same
// keys the hexagon panel's link uses), inside the polygon our GBIF
// download used, every year, or the card's year range when it has one
// (years_counted, as the hexagon panel's link carries its years), which
// the link then names. Under it, the same note as the hexagon panel's:
// GBIF's count is its current one, without our cleaning.
function BcRecordsOnGbif({ card }) {
  const keys = [card.specieskey, ...card.records.merged_keys]
  const years = card.years_counted ?? null
  return (
    <>
      <p className="card-gbif-link">
        <a href={gbifBcSearchUrl({ keys, years })} target="_blank" rel="noopener noreferrer">
          See this species&apos; BC records {years ? `from ${yearsLabel(years)} ` : ''}on GBIF
        </a>
      </p>
      <p className="card-gbif-note">{GBIF_COUNT_NOTE}</p>
    </>
  )
}

// Where everything on the card comes from, in small text at the bottom:
// names and authorship (with the Catalogue of Life's own citation and
// licence), the classification, the conservation status (cited the way
// the BC Conservation Data Centre asks, with the Open Government Licence –
// British Columbia attribution statement), the occurrence records (the GBIF
// download, cited the way GBIF asks) and the species key.
function SourcesSection({ card, meta }) {
  const { name, bcsee } = card
  const col = colRelease(name.col_release)
  const download = meta?.gbif_download

  return (
    <section className="card-sources" aria-label="Sources">
      <h3>Sources</h3>
      <p>
        <strong>Names and authorship:</strong> {name.name_source}, {name.col_release}.
        {col && (
          <>
            {' '}{col.authors} <i>{col.title}</i> {col.rest}{' '}
            <a href={col.doiUrl} target="_blank" rel="noreferrer">{col.doiUrl}</a>. Licence:{' '}
            <a href={col.licenceUrl} target="_blank" rel="noreferrer">{col.licenceLabel}</a>.
          </>
        )}
      </p>
      <p>
        <strong>Classification:</strong> as on this species&apos; GBIF occurrence records,
        which GBIF matches to the Catalogue of Life ({name.col_release}).
      </p>
      <p>
        <strong>Conservation status:</strong> {bcseeCitation(bcsee.status_source_date)}{' '}
        <a href={BCSEE_URL} target="_blank" rel="noreferrer">{BCSEE_URL}</a>{' '}
        {bcseeCitationEnd(bcsee.status_source_date, bcsee.status_pulled_on)} <OglBcStatement />{' '}
        Status definitions:{' '}
        <a href={BCSEE_LIST_HELP_URL} target="_blank" rel="noreferrer">BCSEE help, B.C. List</a>.
      </p>
      <p>
        <strong>Occurrence records:</strong>{' '}
        {download ? (
          <>
            GBIF.org ({citationDate(download.date)}) GBIF Occurrence Download{' '}
            <a href={download.doi_url} target="_blank" rel="noreferrer">{download.doi_url}</a>
          </>
        ) : (
          'GBIF.org (citation loading).'
        )}
      </p>
      <p>
        <strong>Species key:</strong> {card.specieskey}
      </p>
    </section>
  )
}
