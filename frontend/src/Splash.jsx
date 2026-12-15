import { useEffect, useState } from 'react'

// The picture: BC as hexagons, a static SVG made by tools/make_splash_svg.mjs.
// "?raw" puts the SVG's text into the page's own code, so it shows at once,
// with nothing more to load.
import bcHexagons from './splash-bc-hexagons.svg?raw'
import { hasSeenSplash, rememberSplashSeen } from './splashMemory'
import { SPLASH_FOOTER, SPLASH_TAGLINE, SPLASH_TITLE } from './splashText'

// The shortest time the splash stays, even when the page is ready sooner.
export const SPLASH_MIN_MS = 2000
// How long the fade out takes.
export const SPLASH_FADE_MS = 500
// The longest the splash waits for the page before it starts to fade, even
// if the page's data is slow or fails to load.
export const SPLASH_MAX_MS = 6000

// The keys that send the splash away at once and are used up, so they do
// not also press whatever is behind it.
const DISMISS_KEYS = ['Escape', 'Enter', ' ']
// Tab sends it away at once too, but still moves keyboard focus as usual.
const PASS_THROUGH_DISMISS_KEYS = ['Tab']

/**
 * Whether the visitor's system asks for less motion (prefers-reduced-motion).
 * The splash then disappears without fading. False where the browser cannot
 * tell (the pretend browser page the tests run in has no matchMedia).
 */
export function prefersReducedMotion() {
  return typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/**
 * The splash screen: a full-screen picture of BC made of hexagons, the
 * site's title and tagline, and the network's name at the foot. It covers
 * the page for a moment on a visitor's first visit only: when it appears, a
 * marker is saved in localStorage, and on later visits it is not drawn at
 * all (see splashMemory.js). It comes back once the visitor clears the
 * site's data, or when SPLASH_VERSION is raised. If storage cannot be read,
 * it is shown.
 *
 * ready says the page behind has something to show (see Site.jsx). The
 * splash stays at least SPLASH_MIN_MS, then fades out over SPLASH_FADE_MS
 * once ready is true; it starts to fade at SPLASH_MAX_MS whatever happens.
 * A click or tap on it, or Esc, Enter, Space or Tab, sends it away at once
 * (Tab still moving keyboard focus as usual). With
 * reduced motion it disappears without the fade.
 *
 * The page behind loads as usual the whole time, and the address is never
 * touched. The splash is decoration: it is hidden from screen readers and
 * takes no keyboard focus, so they read the page itself straight away.
 */
export default function Splash({ ready }) {
  // Decided once, before anything is drawn, so a returning visitor never
  // sees it, not even for a moment.
  const [showing] = useState(() => !hasSeenSplash())
  // 'shown', then 'fading', then 'gone' (nothing drawn).
  const [phase, setPhase] = useState(showing ? 'shown' : 'gone')
  const [minimumPassed, setMinimumPassed] = useState(false)

  /** Starts the fade, or removes the splash at once with reduced motion. Only from 'shown'. */
  function leave() {
    setPhase((now) => {
      if (now !== 'shown') {
        return now
      }
      return prefersReducedMotion() ? 'gone' : 'fading'
    })
  }

  // When it appears: note that this browser has seen it, and start the two
  // clocks, the shortest stay and the longest. Nothing to do when it is
  // not shown.
  useEffect(() => {
    if (!showing) {
      return undefined
    }
    rememberSplashSeen()
    const minimum = setTimeout(() => setMinimumPassed(true), SPLASH_MIN_MS)
    const maximum = setTimeout(leave, SPLASH_MAX_MS)
    return () => {
      clearTimeout(minimum)
      clearTimeout(maximum)
    }
  }, [])

  // Leaves once both the shortest stay is over and the page is ready.
  useEffect(() => {
    if (minimumPassed && ready) {
      leave()
    }
  }, [minimumPassed, ready])

  // Once fading, removed when the fade is over.
  useEffect(() => {
    if (phase !== 'fading') {
      return undefined
    }
    const done = setTimeout(() => setPhase('gone'), SPLASH_FADE_MS)
    return () => clearTimeout(done)
  }, [phase])

  // While it is shown, Esc, Enter, Space or Tab sends it away. Esc, Enter
  // and Space are used up (preventDefault), so they do not also press
  // whatever is behind; Tab is not, so it moves keyboard focus as usual.
  useEffect(() => {
    if (phase !== 'shown') {
      return undefined
    }
    /**
     * Leaves on one of the DISMISS_KEYS (using the key up) or the
     * PASS_THROUGH_DISMISS_KEYS (leaving the key to do its usual job).
     */
    function leaveOnKey(event) {
      if (DISMISS_KEYS.includes(event.key)) {
        event.preventDefault()
        leave()
      } else if (PASS_THROUGH_DISMISS_KEYS.includes(event.key)) {
        leave()
      }
    }
    window.addEventListener('keydown', leaveOnKey)
    return () => window.removeEventListener('keydown', leaveOnKey)
  }, [phase])

  if (phase === 'gone') {
    return null
  }

  return (
    <div
      className={phase === 'fading' ? 'splash fading' : 'splash'}
      style={{ transitionDuration: `${SPLASH_FADE_MS}ms` }}
      aria-hidden="true"
      onClick={leave}
    >
      <div className="splash-main">
        <div className="splash-picture" dangerouslySetInnerHTML={{ __html: bcHexagons }} />
        <p className="splash-title">{SPLASH_TITLE}</p>
        <p className="splash-tagline">{SPLASH_TAGLINE}</p>
      </div>
      <p className="splash-footer">{SPLASH_FOOTER}</p>
    </div>
  )
}
