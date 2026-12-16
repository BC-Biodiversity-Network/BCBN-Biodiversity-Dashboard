// What it does: The year range used by the maps and cards: rules, wording.
// Where you see it: Year boxes and slider; the year lines on cards and panels.
// Used by: App.jsx, HexMap.jsx, HexagonPanel.jsx, RankCard.jsx,
//   SpeciesCard.jsx, YearFilter.jsx, speciesHexes.js
// Details: see the comment just below.
//
// The year range shared by all three maps: what it looks like, how it is
// written, and which recent years are still incomplete.
//
// A range is null for all years (no filter, the default), or { from, to },
// where either may be null for an open end: from the first year in the data,
// or up to the last.

// The first year whose records are still clearly incomplete, checked against
// the GBIF download of 4 October 2026 (records per year in species_hex):
// 2023 had 3.92 million, 2024 4.18 million, then 2025 only 0.68 million and
// 2026 0.48 million so far. Records keep reaching GBIF a year or more after
// they are made, so recheck this after every new download.
export const INCOMPLETE_FROM_YEAR = 2025

// The short note shown under the year boxes. lastYear is the last year in
// the data (from /api/meta).
export function incompleteYearsNote(lastYear) {
  const years = lastYear > INCOMPLETE_FROM_YEAR
    ? `${INCOMPLETE_FROM_YEAR} and ${lastYear}`
    : String(INCOMPLETE_FROM_YEAR)
  return `Records from ${years} are still incomplete: many reach GBIF a year or more after they are made.`
}

// A short text that names a range, for cache keys and layer ids: "all" for
// all years, otherwise the two ends with an empty end left blank, as
// "2000-2020" or "2000-".
export function yearsKey(years) {
  return years ? `${years.from ?? ''}-${years.to ?? ''}` : 'all'
}

// The years an answer actually counted, as people write them: "2000 to
// 2020", or one year on its own. yearsCounted is the API's years_counted
// ([from, to] with open ends filled in).
export function yearsLabel(yearsCounted) {
  const [from, to] = yearsCounted
  return from === to ? String(from) : `${from} to ${to}`
}

// Reads one year box. Returns { year } (null for an empty box, meaning an
// open end) or { problem } with a sentence saying what is wrong.
export function readYearBox(text, firstYear, lastYear) {
  const trimmed = text.trim()
  if (trimmed === '') {
    return { year: null }
  }
  const year = Number(trimmed)
  if (!/^\d{4}$/.test(trimmed) || year < firstYear || year > lastYear) {
    return { problem: `Years run from ${firstYear} to ${lastYear}.` }
  }
  return { year }
}

// Turns the two year boxes into a range, or a problem. Two empty boxes mean
// all years (null).
export function readYearBoxes(fromText, toText, firstYear, lastYear) {
  const from = readYearBox(fromText, firstYear, lastYear)
  const to = readYearBox(toText, firstYear, lastYear)
  if (from.problem || to.problem) {
    return { problem: from.problem ?? to.problem }
  }
  if (from.year !== null && to.year !== null && from.year > to.year) {
    return { problem: 'The first year must not be after the last.' }
  }
  if (from.year === null && to.year === null) {
    return { years: null }
  }
  return { years: { from: from.year, to: to.year } }
}

// Whether two ranges are the same.
export function sameYears(a, b) {
  return yearsKey(a) === yearsKey(b)
}

// The year slider (YearFilter.jsx): two handles on one track. Its leftmost
// stop is "Earliest", no start limit (as an empty first-year box); the rest
// runs evenly, one stop a year, from SLIDER_FIRST_YEAR to the data's last
// year, and its rightmost stop is no end limit (as an empty last-year box),
// shown as that last year. Years before SLIDER_FIRST_YEAR are typed in the
// boxes.

// The first year with a stop of its own on the slider. 99.4% of the records
// are from 1950 on (40.5 of 40.8 million in species_hex, checked 2026-12-06),
// while the data starts in 1784: a track running evenly from 1784 would give
// four fifths of its length to under 4% of the records.
export const SLIDER_FIRST_YEAR = 1950

// The step PageUp and PageDown move a handle by, in years.
export const SLIDER_PAGE_STEP = 10

/**
 * The slider's last position for data ending in lastYear: 0 is "Earliest",
 * 1 is SLIDER_FIRST_YEAR, and one more for each year up to lastYear.
 */
export function sliderMax(lastYear) {
  return lastYear - SLIDER_FIRST_YEAR + 1
}

/**
 * The position of a year on the slider, ignoring open ends: 0 for a year
 * before SLIDER_FIRST_YEAR, else 1 for SLIDER_FIRST_YEAR and one more each
 * year.
 */
function yearPosition(year) {
  return year < SLIDER_FIRST_YEAR ? 0 : year - SLIDER_FIRST_YEAR + 1
}

/**
 * Where the first-year handle sits for a range's first year (from, null for
 * no start limit): "Earliest" (0) for no limit or a year before
 * SLIDER_FIRST_YEAR (typed in the box), else that year's position.
 */
export function startPosition(from) {
  return from === null || from === undefined ? 0 : yearPosition(from)
}

/**
 * Where the last-year handle sits for a range's last year (to, null for no
 * end limit) in data ending in lastYear: the right end for no limit, else
 * that year's position, never "Earliest" (a last year typed before
 * SLIDER_FIRST_YEAR puts it on SLIDER_FIRST_YEAR).
 */
export function endPosition(to, lastYear) {
  return to === null || to === undefined ? sliderMax(lastYear) : Math.max(yearPosition(to), 1)
}

/**
 * The first year a position of the first-year handle stands for: null (no
 * start limit) on "Earliest", else its year.
 */
export function startYear(position) {
  return position <= 0 ? null : SLIDER_FIRST_YEAR + position - 1
}

/**
 * The last year a position of the last-year handle stands for, in data
 * ending in lastYear: null (no end limit) on the right end, else its year.
 */
export function endYear(position, lastYear) {
  return position >= sliderMax(lastYear) ? null : SLIDER_FIRST_YEAR + position - 1
}

/**
 * The line above the slider: the range it shows, with the real years (a
 * first year typed before SLIDER_FIRST_YEAR shows as itself), "Earliest"
 * for no start limit and lastYear for no end limit: "Earliest to 2026",
 * "2000 to 2020", or one year on its own.
 */
export function sliderLabel(from, to, lastYear) {
  const first = from ?? 'Earliest'
  const last = to ?? lastYear
  return first === last ? String(last) : `${first} to ${last}`
}

/**
 * The part of the slider's track to mark as incomplete, as shares of its
 * length ({ left, width }, 0 to 1), for data ending in lastYear: from
 * INCOMPLETE_FROM_YEAR to the end, by the same rule as incompleteYearsNote;
 * null when the data ends before INCOMPLETE_FROM_YEAR.
 */
export function incompleteShare(lastYear) {
  if (lastYear < INCOMPLETE_FROM_YEAR) {
    return null
  }
  const max = sliderMax(lastYear)
  // Half a stop before the first incomplete year, so its own stop is inside.
  const left = (yearPosition(INCOMPLETE_FROM_YEAR) - 0.5) / max
  return { left, width: 1 - left }
}
