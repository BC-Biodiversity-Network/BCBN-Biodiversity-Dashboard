import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// The whole site, with the species map page (App) real but its map, search
// box and card swapped for stand-ins, as in App.test.jsx. The Datasets page
// is a stand-in too. The map and Datasets stand-ins keep the props they were
// given, so a test can say "the page is ready" (onReady) when it wants, and
// see which species the map shows.
const seen = vi.hoisted(() => ({ map: null, datasets: null }))

vi.mock('./HexMap', () => ({
  // A stand-in map that only records its props.
  default: function HexMap(props) {
    seen.map = props
    return null
  },
}))
vi.mock('./SearchBox', () => ({
  // A stand-in search box that shows nothing.
  default: function SearchBox() {
    return null
  },
}))
vi.mock('./SpeciesCard', () => ({
  // A stand-in card that names the species it was asked for.
  default: function SpeciesCard({ requestedKey }) {
    return <p>Card for {requestedKey}</p>
  },
}))
vi.mock('./loadHexData', () => ({
  // The overview files, empty.
  loadHexData: async () => [],
}))
vi.mock('./DatasetsPage', () => ({
  // A stand-in for the Datasets page that shows the address it was given
  // and records its props.
  default: function DatasetsPage(props) {
    seen.datasets = props
    return <p>Datasets for {props.search}</p>
  },
}))

// The browser's localStorage swapped for a stand-in (the pretend browser
// page cannot provide the real one): items holds what is stored, and a
// test can make the storage missing altogether, or its reads or writes
// fail, as blocked site data or a private mode can.
const store = vi.hoisted(() => ({ items: {}, missing: false, readFails: false, writeFails: false }))
vi.mock('./browserStorage', () => ({
  /** The stand-in storage, or an error when it is made missing. */
  getBrowserStorage() {
    if (store.missing) {
      throw new Error('SecurityError: site data is blocked')
    }
    return {
      /** What is stored under key, or null; fails when reads are made to. */
      getItem(key) {
        if (store.readFails) {
          throw new Error('SecurityError: reading is blocked')
        }
        return key in store.items ? store.items[key] : null
      },
      /** Stores value (as text) under key; fails when writes are made to. */
      setItem(key, value) {
        if (store.writeFails) {
          throw new Error('QuotaExceededError: storage is full')
        }
        store.items[key] = String(value)
      },
    }
  },
}))

// Imported after the stand-ins above, which vitest puts in place first.
import Site from './Site'
import { SPLASH_FADE_MS, SPLASH_MAX_MS, SPLASH_MIN_MS } from './Splash'
import { SPLASH_STORAGE_KEY, SPLASH_VERSION } from './splashMemory'

/**
 * Opens the site at an address, as a fresh visit: every request to the API
 * answered with an empty object, then the site drawn and its first
 * requests settled.
 */
async function openSite(address) {
  window.history.replaceState(null, '', address)
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => ({}) })))
  render(<Site />)
  await act(async () => {})
}

/** The splash screen, or null once it has gone. */
function splash() {
  return document.querySelector('.splash')
}

/** Whether the splash is fading out. */
function fading() {
  return splash().classList.contains('fading')
}

/** Moves the fake clock on by ms milliseconds, running the timers due. */
function wait(ms) {
  act(() => vi.advanceTimersByTime(ms))
}

beforeEach(() => {
  vi.useFakeTimers()
  seen.map = null
  seen.datasets = null
  // Each test starts as a first visit: nothing stored, storage working.
  store.items = {}
  store.missing = false
  store.readFails = false
  store.writeFails = false
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  window.history.replaceState(null, '', '/')
})

describe('the splash screen', () => {
  it.each([
    ['the Species map', '/'],
    ['the Datasets page', '/?view=datasets'],
    ['the Indigenous data sovereignty page', '/?view=indigenous'],
  ])('shows when the site is first opened on %s, with the page loading behind it', async (_page, address) => {
    await openSite(address)
    expect(splash()).toBeTruthy()
    expect(fading()).toBe(false)
    // The page is there behind it, and the address is as it was.
    expect(screen.getByRole('navigation', { name: 'Pages' })).toBeTruthy()
    expect(window.location.pathname + window.location.search).toBe(address)
  })

  it('says, word for word, what the site is for, under the picture of BC', async () => {
    await openSite('/')
    expect(splash().querySelector('.splash-picture svg')).toBeTruthy()
    expect(splash().querySelector('.splash-title').textContent).toBe('Explore biodiversity data for British Columbia')
    expect(splash().querySelector('.splash-tagline').textContent).toBe(
      'See where species have been recorded in BC, find research datasets, and go straight to the original data.')
    expect(splash().querySelector('.splash-footer').textContent).toBe('BC Biodiversity Network')
  })

  it('is hidden from screen readers and takes no keyboard focus', async () => {
    await openSite('/')
    expect(splash().getAttribute('aria-hidden')).toBe('true')
    expect(splash().querySelectorAll('a, button, input, [tabindex]')).toHaveLength(0)
    expect(splash().contains(document.activeElement)).toBe(false)
  })

  it('does not hold the page back: the map is asked for straight away', async () => {
    await openSite('/?species=59PMB')
    expect(splash()).toBeTruthy()
    expect(seen.map).not.toBeNull()
    expect(seen.map.species.key).toBe('59PMB')
  })

  it('stays the full 2 seconds even when the page is ready at once', async () => {
    await openSite('/')
    act(() => seen.map.onReady())
    wait(SPLASH_MIN_MS - 1)
    expect(splash()).toBeTruthy()
    expect(fading()).toBe(false)
  })

  it('fades out at 2 seconds when the page was ready before, and is gone half a second later', async () => {
    await openSite('/')
    act(() => seen.map.onReady())
    wait(SPLASH_MIN_MS)
    expect(fading()).toBe(true)
    wait(SPLASH_FADE_MS - 1)
    expect(splash()).toBeTruthy()
    wait(1)
    expect(splash()).toBeNull()
  })

  it('fades out as soon as the page is ready when that is after 2 seconds', async () => {
    await openSite('/?view=datasets')
    wait(3000)
    expect(fading()).toBe(false)
    act(() => seen.datasets.onReady())
    expect(fading()).toBe(true)
    wait(SPLASH_FADE_MS)
    expect(splash()).toBeNull()
  })

  it('fades out at 6 seconds if the page never becomes ready', async () => {
    await openSite('/')
    wait(SPLASH_MAX_MS - 1)
    expect(fading()).toBe(false)
    wait(1)
    expect(fading()).toBe(true)
    wait(SPLASH_FADE_MS)
    expect(splash()).toBeNull()
  })

  it('on the Indigenous data sovereignty page, goes right after the 2 seconds', async () => {
    await openSite('/?view=indigenous')
    wait(SPLASH_MIN_MS - 1)
    expect(fading()).toBe(false)
    wait(1)
    expect(fading()).toBe(true)
    wait(SPLASH_FADE_MS)
    expect(splash()).toBeNull()
  })

  it('fades out at once when clicked', async () => {
    await openSite('/')
    fireEvent.click(splash())
    expect(fading()).toBe(true)
    wait(SPLASH_FADE_MS)
    expect(splash()).toBeNull()
  })

  it.each([['Esc', 'Escape'], ['Enter', 'Enter'], ['Space', ' ']])(
    'fades out at once on %s, and the key does not also press anything behind it',
    async (_name, key) => {
      await openSite('/')
      // fireEvent gives false when the key's usual action was stopped.
      expect(fireEvent.keyDown(window, { key })).toBe(false)
      expect(fading()).toBe(true)
      wait(SPLASH_FADE_MS)
      expect(splash()).toBeNull()
    })

  it('fades out at once on Tab, and Tab still moves keyboard focus as usual', async () => {
    await openSite('/')
    // fireEvent gives true when the key's usual action (moving focus) was
    // left alone.
    expect(fireEvent.keyDown(window, { key: 'Tab' })).toBe(true)
    expect(fading()).toBe(true)
    wait(SPLASH_FADE_MS)
    expect(splash()).toBeNull()
  })

  it('does not go on other keys', async () => {
    await openSite('/')
    expect(fireEvent.keyDown(window, { key: 'a' })).toBe(true)
    expect(fireEvent.keyDown(window, { key: 'Shift' })).toBe(true)
    expect(fading()).toBe(false)
  })

  it('with reduced motion, disappears without the fade', async () => {
    vi.stubGlobal('matchMedia', vi.fn((query) => ({ matches: query === '(prefers-reduced-motion: reduce)' })))
    await openSite('/')
    fireEvent.click(splash())
    expect(splash()).toBeNull()
  })

  it('with reduced motion, also disappears without the fade when its time is up', async () => {
    vi.stubGlobal('matchMedia', vi.fn((query) => ({ matches: query === '(prefers-reduced-motion: reduce)' })))
    await openSite('/?view=indigenous')
    wait(SPLASH_MIN_MS)
    expect(splash()).toBeNull()
  })

  it('does not show again when the site is opened again from scratch: the first visit is remembered', async () => {
    await openSite('/')
    fireEvent.click(splash())
    wait(SPLASH_FADE_MS)
    expect(splash()).toBeNull()
    cleanup()
    await openSite('/')
    expect(splash()).toBeNull()
    // Only the localStorage marker is kept: no cookie.
    expect(document.cookie).toBe('')
  })

  it('does not come back when moving between pages after it has gone', async () => {
    await openSite('/')
    fireEvent.click(splash())
    wait(SPLASH_FADE_MS)
    fireEvent.click(screen.getByRole('link', { name: 'Datasets' }))
    expect(screen.getByText('Datasets for ?view=datasets')).toBeTruthy()
    expect(splash()).toBeNull()
    fireEvent.click(screen.getByRole('link', { name: 'Indigenous data sovereignty' }))
    expect(splash()).toBeNull()
    wait(SPLASH_MAX_MS)
    expect(splash()).toBeNull()
  })

  it('keeps a species link: the species is still selected once it has gone, and the address is unchanged', async () => {
    await openSite('/?species=59PMB')
    act(() => seen.map.onReady())
    // Two steps: the fade's own clock only starts once the fade has begun.
    wait(SPLASH_MIN_MS)
    wait(SPLASH_FADE_MS)
    expect(splash()).toBeNull()
    expect(window.location.search).toBe('?species=59PMB')
    expect(seen.map.species.key).toBe('59PMB')
    expect(screen.getByText('Card for 59PMB')).toBeTruthy()
  })
})

// Shown on a visitor's first visit only: a marker in localStorage (see
// splashMemory.js) keeps it away afterwards, until the site's data is
// cleared or SPLASH_VERSION is raised.
describe('the splash screen on later visits', () => {
  it('shows when nothing is stored, and saves the marker as soon as it appears', async () => {
    await openSite('/')
    expect(splash()).toBeTruthy()
    expect(store.items).toEqual({ [SPLASH_STORAGE_KEY]: String(SPLASH_VERSION) })
    expect(store.items['bcbn-splash-seen']).toBe('1')
  })

  it.each([['the Species map', '/'], ['the Datasets page', '/?view=datasets'],
    ['the Indigenous data sovereignty page', '/?view=indigenous']])(
    'does not show at all on %s when the marker holds the current version', async (_page, address) => {
      store.items[SPLASH_STORAGE_KEY] = String(SPLASH_VERSION)
      // Watched from the very first drawing, so even a flash would be seen.
      // Every element ever added is looked at, even one removed again at once.
      const appeared = []
      const watcher = new MutationObserver((records) => {
        for (const record of records) {
          for (const node of record.addedNodes) {
            if (node.nodeType === 1 && (node.matches('.splash') || node.querySelector('.splash'))) {
              appeared.push(node)
            }
          }
        }
      })
      watcher.observe(document.body, { childList: true, subtree: true })
      await openSite(address)
      watcher.disconnect()
      expect(appeared).toEqual([])
      expect(splash()).toBeNull()
      // The page is there as usual.
      expect(screen.getByRole('navigation', { name: 'Pages' })).toBeTruthy()
      // Nothing waits for it: no clock left running.
      expect(vi.getTimerCount()).toBe(0)
    })

  it('shows again when the stored value is an older version, and stores the current one', async () => {
    store.items[SPLASH_STORAGE_KEY] = String(SPLASH_VERSION - 1)
    await openSite('/')
    expect(splash()).toBeTruthy()
    expect(store.items[SPLASH_STORAGE_KEY]).toBe(String(SPLASH_VERSION))
  })

  it('shows when the stored value is something else', async () => {
    store.items[SPLASH_STORAGE_KEY] = 'yes'
    await openSite('/')
    expect(splash()).toBeTruthy()
  })

  it('shows when storage cannot be read', async () => {
    store.items[SPLASH_STORAGE_KEY] = String(SPLASH_VERSION)
    store.readFails = true
    await openSite('/')
    expect(splash()).toBeTruthy()
  })

  it('shows when there is no storage at all', async () => {
    store.missing = true
    await openSite('/')
    expect(splash()).toBeTruthy()
  })

  it('carries on as usual when storage cannot be written', async () => {
    store.writeFails = true
    await openSite('/')
    expect(splash()).toBeTruthy()
    act(() => seen.map.onReady())
    wait(SPLASH_MIN_MS)
    wait(SPLASH_FADE_MS)
    expect(splash()).toBeNull()
    expect(store.items).toEqual({})
    // With nothing stored, the next visit shows it again.
    cleanup()
    await openSite('/')
    expect(splash()).toBeTruthy()
  })
})
