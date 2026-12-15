// The browser's localStorage, handed out by one small function so the
// tests can swap in a stand-in (vi.mock('./browserStorage')) and never
// depend on the real one, which their pretend browser page cannot provide.

/**
 * The browser's localStorage. Even this can fail: some browsers throw when
 * site data is blocked, and it is missing where there is none, so every
 * caller wraps its use in try/catch (see splashMemory.js).
 */
export function getBrowserStorage() {
  return window.localStorage
}
