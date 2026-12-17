// What it checks: The year slider shows the right years and applies a range
//   only once a handle is let go.
// Tests: frontend/src/YearFilter.jsx, frontend/src/yearRange.js
// Test data: made in this file.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/YearSlider.test.jsx

import { useState } from 'react'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import YearFilter, { SLIDER_KEY_DELAY_MS } from '../src/YearFilter'
import {
  SLIDER_FIRST_YEAR, endPosition, endYear, incompleteShare, sliderLabel, sliderMax, startPosition, startYear,
} from '../src/yearRange'

// The year slider under the year boxes: two handles, applied when let go.

const BOUNDS = { firstYear: 1784, lastYear: 2026 }

// The control as the page holds it: the range in use is kept as onChange
// gives it, and every call is recorded in changes.
function Controlled({ first = null, changes, bounds = BOUNDS }) {
  const [years, setYears] = useState(first)
  return (
    <YearFilter years={years} bounds={bounds} onChange={(next) => {
      changes(next)
      setYears(next)
    }} />
  )
}

// Shows the control with a first range, and returns the mock recording
// what it applied.
function show(first = null, bounds = BOUNDS) {
  const changes = vi.fn()
  render(<Controlled first={first} changes={changes} bounds={bounds} />)
  return changes
}

// The two handles, the line above them, and the two year boxes.
function handles() {
  return [screen.getByRole('slider', { name: 'First year' }), screen.getByRole('slider', { name: 'Last year' })]
}
function label() {
  return document.querySelector('.year-slider-label').textContent
}
function boxes() {
  return [screen.getByRole('spinbutton', { name: 'First year' }), screen.getByRole('spinbutton', { name: 'Last year' })]
}

// Drags a handle with a pointer to positions, one after another, without
// letting go; then letGo() lets go, as the browser says it on the window.
function dragTo(handle, ...positions) {
  fireEvent.pointerDown(handle)
  for (const position of positions) {
    fireEvent.change(handle, { target: { value: String(position) } })
  }
}
function letGo() {
  fireEvent.pointerUp(window)
}

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('slider positions and years', () => {
  it('runs from "Earliest", then one stop a year from 1950 to the last year in the data', () => {
    expect(SLIDER_FIRST_YEAR).toBe(1950)
    expect(sliderMax(2026)).toBe(77)
    expect(sliderMax(2030)).toBe(81)
    // The first-year handle: no limit and years before 1950 on "Earliest".
    expect([null, 1784, 1900, 1949, 1950, 2000, 2026].map(startPosition)).toEqual([0, 0, 0, 0, 1, 51, 77])
    expect([0, 1, 51, 77].map(startYear)).toEqual([null, 1950, 2000, 2026])
    // The last-year handle: no limit at the right end, never on "Earliest".
    expect([null, 2026, 2020, 1950, 1930].map((year) => endPosition(year, 2026))).toEqual([77, 77, 71, 1, 1])
    expect([77, 76, 71, 1].map((position) => endYear(position, 2026))).toEqual([null, 2025, 2020, 1950])
    // Each year's stop gives the year back.
    for (let year = 1950; year <= 2025; year++) {
      expect(startYear(startPosition(year))).toBe(year)
      expect(endYear(endPosition(year, 2026), 2026)).toBe(year)
    }
  })

  it('names the range with the real years, "Earliest" for no start and the last year for no end', () => {
    expect(sliderLabel(null, null, 2026)).toBe('Earliest to 2026')
    expect(sliderLabel(1900, 2020, 2026)).toBe('1900 to 2020')
    expect(sliderLabel(2000, null, 2026)).toBe('2000 to 2026')
    expect(sliderLabel(2020, 2020, 2026)).toBe('2020')
  })

  it('marks the incomplete years by the note\'s rule, from 2025 to the end', () => {
    // 2025's stop is 76 of 77; the mark starts half a stop before it.
    expect(incompleteShare(2026)).toEqual({ left: 75.5 / 77, width: 1 - 75.5 / 77 })
    expect(incompleteShare(2025)).toEqual({ left: 75.5 / 76, width: 1 - 75.5 / 76 })
    expect(incompleteShare(2024)).toBeNull()
  })
})

describe('the year slider', () => {
  it('shows all years at first: the handles at both ends, named, with "Earliest" and the last year', () => {
    show()
    const [from, to] = handles()
    expect([from.value, to.value]).toEqual(['0', '77'])
    expect([from.min, from.max, to.max]).toEqual(['0', '77', '77'])
    expect(from.getAttribute('aria-valuetext')).toBe('Earliest')
    expect(to.getAttribute('aria-valuetext')).toBe('2026')
    expect(label()).toBe('Earliest to 2026')
    expect([...document.querySelectorAll('.year-slider-ends span')].map((end) => end.textContent))
      .toEqual(['Earliest', '2026'])
  })

  it('changes only the line while a handle is dragged, and applies the range once when let go', () => {
    const changes = show()
    const [from] = handles()
    dragTo(from, 30, 45, 51)
    expect(label()).toBe('2000 to 2026')
    expect(from.getAttribute('aria-valuetext')).toBe('2000')
    expect(changes).not.toHaveBeenCalled()
    expect(boxes()[0].value).toBe('')
    letGo()
    expect(changes).toHaveBeenCalledTimes(1)
    expect(changes).toHaveBeenCalledWith({ from: 2000, to: null })
    // The boxes follow: the first year typed in, the last left open.
    expect(boxes().map((box) => box.value)).toEqual(['2000', ''])
    // Let go where it started: nothing new is applied.
    dragTo(from, 50, 51)
    letGo()
    expect(changes).toHaveBeenCalledTimes(1)
  })

  it('applies keyboard steps once, 0.4 s after the last key', () => {
    vi.useFakeTimers()
    const changes = show()
    const [from, to] = handles()
    // PageUp twice and one step right from "Earliest": 1970.
    fireEvent.keyDown(from, { key: 'PageUp' })
    fireEvent.keyDown(from, { key: 'PageUp' })
    fireEvent.keyDown(from, { key: 'ArrowRight' })
    expect(label()).toBe('1970 to 2026')
    act(() => vi.advanceTimersByTime(SLIDER_KEY_DELAY_MS - 1))
    expect(changes).not.toHaveBeenCalled()
    act(() => vi.advanceTimersByTime(1))
    expect(changes).toHaveBeenCalledTimes(1)
    expect(changes).toHaveBeenCalledWith({ from: 1970, to: null })
    // Down and PageDown on the last year, then Home sends it as far left as
    // it can go: onto the first year, never past it.
    fireEvent.keyDown(to, { key: 'ArrowDown' })
    expect(label()).toBe('1970 to 2025')
    fireEvent.keyDown(to, { key: 'PageDown' })
    expect(label()).toBe('1970 to 2015')
    fireEvent.keyDown(to, { key: 'Home' })
    expect(label()).toBe('1970')
    fireEvent.keyDown(to, { key: 'End' })
    act(() => vi.advanceTimersByTime(SLIDER_KEY_DELAY_MS))
    // Back at the end: the range in use, so nothing new.
    expect(changes).toHaveBeenCalledTimes(1)
    // Other keys are left alone.
    fireEvent.keyDown(from, { key: 'Tab' })
    act(() => vi.advanceTimersByTime(SLIDER_KEY_DELAY_MS))
    expect(changes).toHaveBeenCalledTimes(1)
  })

  it('follows the boxes: a typed range moves the handles, a year before 1950 putting the first on "Earliest"', () => {
    show()
    const [fromBox, toBox] = boxes()
    fireEvent.change(fromBox, { target: { value: '1900' } })
    fireEvent.change(toBox, { target: { value: '2020' } })
    fireEvent.keyDown(toBox, { key: 'Enter' })
    const [from, to] = handles()
    expect([from.value, to.value]).toEqual(['0', '71'])
    expect(from.getAttribute('aria-valuetext')).toBe('1900')
    expect(label()).toBe('1900 to 2020')
  })

  it('keeps a first year before 1950 when only the last year is dragged', () => {
    const changes = show({ from: 1900, to: null })
    const [, to] = handles()
    dragTo(to, 60)
    letGo()
    expect(changes).toHaveBeenCalledWith({ from: 1900, to: 2009 })
    expect(boxes().map((box) => box.value)).toEqual(['1900', '2009'])
  })

  it('never lets the handles cross', () => {
    const changes = show({ from: 2000, to: 2020 })
    const [from, to] = handles()
    dragTo(from, 60, 75)
    expect(from.value).toBe('71')
    expect(label()).toBe('2020')
    letGo()
    expect(changes).toHaveBeenLastCalledWith({ from: 2020, to: 2020 })
    cleanup()
    const again = show({ from: 2000, to: 2020 })
    const [, end] = handles()
    dragTo(end, 40, 10)
    expect(end.value).toBe('51')
    letGo()
    expect(again).toHaveBeenLastCalledWith({ from: 2000, to: 2000 })
  })

  it('lets either handle be dragged away where the two overlap', () => {
    const changes = show({ from: 2010, to: 2010 })
    const [from, to] = handles()
    expect([from.value, to.value]).toEqual(['61', '61'])
    // The last-year handle lies on top; dragging it left moves the first year.
    dragTo(to, 61, 55)
    expect([from.value, to.value]).toEqual(['55', '61'])
    letGo()
    expect(changes).toHaveBeenLastCalledWith({ from: 2004, to: 2010 })
    cleanup()
    const again = show({ from: 2010, to: 2010 })
    const [, end] = handles()
    dragTo(end, 66)
    letGo()
    expect(again).toHaveBeenLastCalledWith({ from: 2010, to: 2015 })
  })

  it('goes back to both ends with "All years"', () => {
    const changes = show({ from: 2000, to: 2020 })
    fireEvent.click(screen.getByRole('button', { name: 'All years' }))
    expect(changes).toHaveBeenCalledWith(null)
    const [from, to] = handles()
    expect([from.value, to.value]).toEqual(['0', '77'])
    expect(label()).toBe('Earliest to 2026')
    expect(boxes().map((box) => box.value)).toEqual(['', ''])
  })

  it('marks the incomplete years lighter on the track and keeps the note', () => {
    show()
    const mark = document.querySelector('.year-slider-incomplete')
    expect(mark.style.left).toBe(`${(75.5 / 77) * 100}%`)
    expect(mark.style.width).toBe(`${(1 - 75.5 / 77) * 100}%`)
    expect(screen.getByText('Records from 2025 and 2026 are still incomplete: many reach GBIF a year or more '
      + 'after they are made.')).toBeTruthy()
    cleanup()
    show(null, { firstYear: 1784, lastYear: 2024 })
    expect(document.querySelector('.year-slider-incomplete')).toBeNull()
    expect(handles()[1].max).toBe('75')
  })

  it('draws the chosen years between the handles', () => {
    show({ from: 2000, to: 2020 })
    const range = document.querySelector('.year-slider-range')
    expect(range.style.left).toBe(`${(51 / 77) * 100}%`)
    expect(range.style.width).toBe(`${(20 / 77) * 100}%`)
  })

  it('has no slider while the data\'s years are not known (no API)', () => {
    render(<YearFilter years={null} bounds={null} onChange={() => {}} />)
    expect(screen.queryByRole('slider')).toBeNull()
  })
})
