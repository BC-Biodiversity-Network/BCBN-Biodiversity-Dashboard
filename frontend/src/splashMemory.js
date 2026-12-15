import { getBrowserStorage } from './browserStorage'

// Whether this browser has seen the splash screen (see Splash.jsx) is kept
// in localStorage under this key. It stays until the visitor clears the
// site's data.
export const SPLASH_STORAGE_KEY = 'bcbn-splash-seen'

// The splash's version, stored under SPLASH_STORAGE_KEY when it is shown.
// The splash is skipped only when the stored value equals this number, so
// raising it (2, 3, ...) after changing the splash makes every visitor see
// the new one once more; a browser holding an older number sees it again.
export const SPLASH_VERSION = 1

/**
 * Whether this browser has already seen the current splash: true only when
 * localStorage holds SPLASH_VERSION under SPLASH_STORAGE_KEY. When storage
 * cannot be read (private modes, blocked site data, none at all), false, so
 * the splash is shown.
 */
export function hasSeenSplash() {
  try {
    return getBrowserStorage().getItem(SPLASH_STORAGE_KEY) === String(SPLASH_VERSION)
  } catch {
    return false
  }
}

/**
 * Notes in localStorage that this browser has seen the current splash. If
 * storage cannot be written, nothing happens: the splash simply shows again
 * on the next visit.
 */
export function rememberSplashSeen() {
  try {
    getBrowserStorage().setItem(SPLASH_STORAGE_KEY, String(SPLASH_VERSION))
  } catch {
    // Storage is blocked or full: carry on without the marker.
  }
}
