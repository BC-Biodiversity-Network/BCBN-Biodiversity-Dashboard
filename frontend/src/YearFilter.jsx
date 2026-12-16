// What it does: The year control: two year boxes, "All years" and a slider.
// Where you see it: Species map, top-left controls.
// Used by: HexMap.jsx
// Details: see the comments above YearFilter and YearSlider.

import { useEffect, useId, useRef, useState } from 'react'

import {
  SLIDER_PAGE_STEP, endPosition, endYear, incompleteShare, incompleteYearsNote, readYearBoxes, sameYears,
  sliderLabel, sliderMax, startPosition, startYear, yearsKey,
} from './yearRange'

// Writes a range's two ends into the two boxes' text.
function boxTexts(years) {
  return [years?.from == null ? '' : String(years.from), years?.to == null ? '' : String(years.to)]
}

// The year control: two boxes to type the first and last year, an "All
// years" button that clears them, and under them a slider with two handles
// (YearSlider) for the same range. It applies to whichever map is shown.
//
// The data runs from the 1780s but almost all of it is from after 2000, so
// a slider running evenly across all 240 years would make the years people
// want hard to hit. The slider (asked for on 2026-11-25 and built
// 2026-12-06) therefore runs evenly from 1950 only (SLIDER_FIRST_YEAR, 99.4%
// of the records), with "Earliest" as its leftmost stop, and the boxes stay
// for any exact year, earlier ones included. The boxes are applied when
// Enter is pressed or the control is left, not on every key, so typing
// "2005" does not ask for 2, 20 and 200 on the way, and moving from one box
// to the other does not apply half a range; the slider is applied when a
// handle is let go. The up and down arrow keys step one year in a box. An
// empty box is an open end: only a first year means "from then on".
//
// years is the range in use (null for all years); bounds is { firstYear,
// lastYear } from /api/meta, or null while it has not arrived or if the API
// cannot be reached, which turns the control off (the filter needs the API).
// onChange is called with the new range, or null for all years.
export default function YearFilter({ years, bounds, onChange }) {
  const id = useId()
  const [[fromText, toText], setTexts] = useState(() => boxTexts(years))
  const [problem, setProblem] = useState(null)

  // Shows the range in use whenever it changes from outside the boxes.
  useEffect(() => {
    setTexts(boxTexts(years))
    setProblem(null)
  }, [years])

  // Reads both boxes and applies the range, or says what is wrong with it.
  function apply(nextFrom = fromText, nextTo = toText) {
    if (!bounds) {
      return
    }
    const result = readYearBoxes(nextFrom, nextTo, bounds.firstYear, bounds.lastYear)
    if (result.problem) {
      setProblem(result.problem)
      return
    }
    setProblem(null)
    if (!sameYears(result.years, years)) {
      onChange(result.years)
    }
  }

  // Clears both boxes: back to all years.
  function showAllYears() {
    setTexts(['', ''])
    setProblem(null)
    if (years !== null) {
      onChange(null)
    }
  }

  const disabled = !bounds
  return (
    <form
      className="year-filter"
      aria-label="Years shown on the map"
      onSubmit={(event) => event.preventDefault()}
      // Enter is handled here: a form with two boxes and no submit button is
      // not submitted by Enter in a browser.
      onKeyDown={(event) => {
        if (event.key === 'Enter' && event.target.tagName === 'INPUT') {
          event.preventDefault()
          apply()
        }
      }}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) {
          apply()
        }
      }}
    >
      <div className="year-filter-row">
        <label htmlFor={`${id}-from`}>Years</label>
        <input
          id={`${id}-from`}
          className="year-box"
          type="number"
          inputMode="numeric"
          aria-label="First year"
          placeholder={bounds ? String(bounds.firstYear) : ''}
          min={bounds?.firstYear}
          max={bounds?.lastYear}
          value={fromText}
          disabled={disabled}
          onChange={(event) => setTexts([event.target.value, toText])}
        />
        <span aria-hidden="true">to</span>
        <input
          className="year-box"
          type="number"
          inputMode="numeric"
          aria-label="Last year"
          placeholder={bounds ? String(bounds.lastYear) : ''}
          min={bounds?.firstYear}
          max={bounds?.lastYear}
          value={toText}
          disabled={disabled}
          onChange={(event) => setTexts([fromText, event.target.value])}
        />
        <button
          type="button"
          className="year-reset"
          onClick={showAllYears}
          disabled={disabled || (years === null && fromText === '' && toText === '')}
        >
          All years
        </button>
      </div>
      {bounds && <YearSlider years={years} lastYear={bounds.lastYear} onChange={onChange} />}
      {problem && <p className="year-filter-problem" role="alert">{problem}</p>}
      {disabled && <p className="year-filter-note">The year filter needs the species API.</p>}
      {bounds && <p className="year-filter-note">{incompleteYearsNote(bounds.lastYear)}</p>}
    </form>
  )
}

// How long the slider waits after the last key press before applying the
// range, in milliseconds, so stepping through years with the keyboard asks
// for one range, not one per key.
export const SLIDER_KEY_DELAY_MS = 400

/**
 * A share of the slider's track (0 to 1) as a CSS percentage.
 */
function percent(share) {
  return `${share * 100}%`
}

/**
 * The year slider under the boxes: two handles, the first year and the last
 * year, on one track (see SLIDER_FIRST_YEAR in yearRange.js: "Earliest",
 * then 1950 to lastYear, the data's last year from /api/meta). years is the
 * range in use (null for all years), which the handles show; onChange(range)
 * applies a new one, as the boxes do.
 *
 * While a handle is dragged only the line above the track changes (a
 * draft); letting go applies the range once, so the address, the map and
 * the panels change once. With the keyboard (the arrow keys one year,
 * PageUp and PageDown SLIDER_PAGE_STEP years, Home and End the two ends)
 * the range is applied SLIDER_KEY_DELAY_MS after the last key. The handles
 * never cross; where they sit on the same stop, the first movement decides
 * which one moves (left the first year, right the last), so either can be
 * dragged away. The years marked incomplete (from INCOMPLETE_FROM_YEAR, as
 * in the note) are lighter on the track.
 */
export function YearSlider({ years, lastYear, onChange }) {
  const max = sliderMax(lastYear)
  // The range being dragged or stepped, not applied yet ({ from, to }, each
  // a year or null for an open end), or null while the slider shows years.
  const [draft, setDraft] = useState(null)
  const draftRef = useRef(null)
  const yearsRef = useRef(years)
  yearsRef.current = years
  // Which handle a pointer is dragging ('from', 'to', or 'either' while the
  // two overlap and the first movement has not chosen), the stop they
  // overlapped on, and the timer that applies keyboard steps.
  const grabbed = useRef(null)
  const overlapAt = useRef(null)
  const timer = useRef(null)

  const shown = draft ?? { from: years?.from ?? null, to: years?.to ?? null }
  const fromPos = startPosition(shown.from)
  const toPos = endPosition(shown.to, lastYear)

  // A range applied from outside (typed, "All years", Back) replaces any
  // draft, and a pending keyboard step is dropped.
  useEffect(() => {
    clearTimeout(timer.current)
    draftRef.current = null
    setDraft(null)
  }, [yearsKey(years)])

  // Nothing is left waiting when the control goes.
  useEffect(() => () => clearTimeout(timer.current), [])

  /** Keeps a new draft range, for the line above the track and for applying. */
  function keepDraft(next) {
    draftRef.current = next
    setDraft(next)
  }

  /**
   * Applies the draft range, once: calls onChange when it differs from the
   * range in use, and goes back to showing the range in use.
   */
  function apply() {
    clearTimeout(timer.current)
    timer.current = null
    const next = draftRef.current
    if (!next) {
      return
    }
    keepDraft(null)
    const range = next.from === null && next.to === null ? null : { from: next.from, to: next.to }
    if (!sameYears(range, yearsRef.current)) {
      onChange(range)
    }
  }

  /**
   * Moves one handle (which, 'from' or 'to') to a position, kept on its own
   * side of the other handle. The other end of the range stays as it is, so
   * a first year typed before 1950 is kept while the last year moves; a
   * handle that does not move keeps its year too.
   */
  function move(which, position) {
    const base = draftRef.current ?? { from: yearsRef.current?.from ?? null, to: yearsRef.current?.to ?? null }
    const from0 = startPosition(base.from)
    const to0 = endPosition(base.to, lastYear)
    if (which === 'from') {
      const at = Math.min(Math.max(position, 0), to0)
      keepDraft({ ...base, from: at === from0 ? base.from : startYear(at) })
    } else {
      const at = Math.min(Math.max(position, Math.max(from0, 1)), max)
      keepDraft({ ...base, to: at === to0 ? base.to : endYear(at, lastYear) })
    }
  }

  /** Applies the keyboard's steps SLIDER_KEY_DELAY_MS after the last one. */
  function applySoon() {
    clearTimeout(timer.current)
    timer.current = setTimeout(apply, SLIDER_KEY_DELAY_MS)
  }

  /**
   * A pointer pressed on a handle (which): remembers which one it drags
   * ('either' where the two overlap), and applies the range when the
   * pointer is let go, wherever it is by then.
   */
  function startDrag(which) {
    clearTimeout(timer.current)
    grabbed.current = fromPos === toPos ? 'either' : which
    overlapAt.current = fromPos
    function release() {
      window.removeEventListener('pointerup', release)
      window.removeEventListener('pointercancel', release)
      grabbed.current = null
      apply()
    }
    window.addEventListener('pointerup', release)
    window.addEventListener('pointercancel', release)
  }

  /**
   * A handle's input moved (which, to position): by a pointer, the handle
   * it drags moves; otherwise (anything but the keys handled below) it
   * moves and is applied after a pause, as with the keys.
   */
  function slide(which, position) {
    if (grabbed.current === 'either') {
      if (position === overlapAt.current) {
        return
      }
      grabbed.current = position < overlapAt.current ? 'from' : 'to'
    }
    move(grabbed.current ?? which, position)
    if (grabbed.current === null) {
      applySoon()
    }
  }

  /**
   * The keys on a handle (which): the arrow keys one year, PageUp and
   * PageDown SLIDER_PAGE_STEP years, Home and End the two ends, applied
   * after a pause. Other keys (Tab) do what they always do.
   */
  function stepKey(which, event) {
    const at = which === 'from' ? fromPos : toPos
    const steps = {
      ArrowLeft: at - 1, ArrowDown: at - 1, ArrowRight: at + 1, ArrowUp: at + 1,
      PageDown: at - SLIDER_PAGE_STEP, PageUp: at + SLIDER_PAGE_STEP, Home: 0, End: max,
    }
    if (!(event.key in steps)) {
      return
    }
    event.preventDefault()
    move(which, steps[event.key])
    applySoon()
  }

  const incomplete = incompleteShare(lastYear)
  return (
    <div className="year-slider">
      <p className="year-slider-label">{sliderLabel(shown.from, shown.to, lastYear)}</p>
      <div className="year-slider-track">
        <div className="year-slider-rail" aria-hidden="true">
          <div className="year-slider-range"
            style={{ left: percent(fromPos / max), width: percent((toPos - fromPos) / max) }} />
          {incomplete && (
            <div className="year-slider-incomplete"
              style={{ left: percent(incomplete.left), width: percent(incomplete.width) }} />
          )}
        </div>
        <input type="range" className="year-slider-input" min={0} max={max} step={1} value={fromPos}
          aria-label="First year" aria-valuetext={shown.from === null ? 'Earliest' : String(shown.from)}
          onPointerDown={() => startDrag('from')} onChange={(event) => slide('from', Number(event.target.value))}
          onKeyDown={(event) => stepKey('from', event)} />
        <input type="range" className="year-slider-input" min={0} max={max} step={1} value={toPos}
          aria-label="Last year" aria-valuetext={String(shown.to ?? lastYear)}
          onPointerDown={() => startDrag('to')} onChange={(event) => slide('to', Number(event.target.value))}
          onKeyDown={(event) => stepKey('to', event)} />
      </div>
      <div className="year-slider-ends" aria-hidden="true">
        <span>Earliest</span>
        <span>{lastYear}</span>
      </div>
    </div>
  )
}
