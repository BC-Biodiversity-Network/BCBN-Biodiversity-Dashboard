// What it checks: Dragging the year slider on the page changes the web address
//   only once, when the handle is let go.
// Tests: frontend/src/App.jsx, frontend/src/route.js
// Test data: an answer to /api/meta made in this file; the map is a stand-in
//   showing only the year control, and the overview files load as empty.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/YearSliderPage.test.jsx

import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

// The year slider on the page, with the real address and history: the map
// is a stand-in that shows only the year control, wired as HexMap wires it,
// and the overview files load as empty.
vi.mock('../src/HexMap', async () => {
  const { default: YearFilter } = await import('../src/YearFilter')
  return {
    // A stand-in map: only the year control, as HexMap passes it.
    default: function HexMap({ years, yearBounds, onYearsChange }) {
      return <YearFilter years={years} bounds={yearBounds} onChange={onYearsChange} />
    },
  }
})
vi.mock('../src/loadHexData', () => ({
  // The overview files, empty.
  loadHexData: async () => [],
}))

// Imported after the stand-ins above, which vitest puts in place first.
import App from '../src/App'
import { useLocationSearch } from '../src/route'

// The page as the site shows it: the address read and changed through the
// browser's history.
function Page() {
  const [search, navigate] = useLocationSearch()
  return <App search={search} navigate={navigate} />
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('the year slider and the address', () => {
  it('leaves the address alone while dragging, then replaces the entry once when let go', async () => {
    // /api/meta gives the data's years; the slider's right end is its last.
    vi.stubGlobal('fetch', vi.fn(async () => ({
      ok: true, status: 200, json: async () => ({ first_year: 1784, last_year: 2030 }),
    })))
    window.history.replaceState(null, '', '/?reserves=off')
    render(<Page />)
    const from = await screen.findByRole('slider', { name: 'First year' })
    expect(screen.getByRole('slider', { name: 'Last year' }).max).toBe('81')
    const pushes = vi.spyOn(window.history, 'pushState')
    const replaces = vi.spyOn(window.history, 'replaceState')
    const length = window.history.length

    fireEvent.pointerDown(from)
    fireEvent.change(from, { target: { value: '40' } })
    fireEvent.change(from, { target: { value: '51' } })
    expect(window.location.search).toBe('?reserves=off')
    expect(replaces).not.toHaveBeenCalled()

    await act(async () => {
      fireEvent.pointerUp(window)
    })
    expect(new URLSearchParams(window.location.search).get('year_from')).toBe('2000')
    expect(new URLSearchParams(window.location.search).get('year_to')).toBeNull()
    expect(new URLSearchParams(window.location.search).get('reserves')).toBe('off')
    expect(replaces).toHaveBeenCalledTimes(1)
    expect(pushes).not.toHaveBeenCalled()
    expect(window.history.length).toBe(length)
    // The boxes and the slider show the range now in the address.
    expect(screen.getByRole('spinbutton', { name: 'First year' }).value).toBe('2000')
    expect(document.querySelector('.year-slider-label').textContent).toBe('2000 to 2030')
  })
})
