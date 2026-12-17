// What it checks: The two notes saying the maps show records and the Datasets
//   page lists datasets stay word for word.
// Tests: frontend/src/dataTypeNotes.js
// Test data: none.
// Run with: npm test (from frontend/); only this file:
//   npm test -- tests/dataTypeNotes.test.js

import { describe, expect, it } from 'vitest'

import { DATASETS_NOTE, LEGEND_NOTE } from '../src/dataTypeNotes'

// The two notes about what kind of data the site shows, checked word for
// word, so any change to the wording is a deliberate one.
describe('the notes on the types of data', () => {
  it('says the maps are records, not species ranges', () => {
    expect(LEGEND_NOTE).toBe(
      'These maps show where people have recorded wildlife, not where wildlife is, so they are not species ranges. '
      + 'A hexagon with no records does not mean a species is absent.')
  })

  it('says the Datasets page lists datasets, not species records', () => {
    expect(DATASETS_NOTE).toBe('These are research datasets about BC, not individual species records.')
  })
})
