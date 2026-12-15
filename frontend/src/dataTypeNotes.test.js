import { describe, expect, it } from 'vitest'

import { DATASETS_NOTE, LEGEND_NOTE } from './dataTypeNotes'

// The two notes about what kind of data the site shows, checked word for
// word, so any change to the wording is a deliberate one.
describe('the notes on the types of data', () => {
  it('says the maps are records, not species ranges', () => {
    expect(LEGEND_NOTE).toBe(
      'These maps show where people have recorded wildlife, not where wildlife is, so they are not species ranges. '
      + 'A hexagon with no records does not mean a species is absent. Records cluster where people go.')
  })

  it('says the Datasets page lists datasets, not species records', () => {
    expect(DATASETS_NOTE).toBe('These are research datasets about BC, not individual species records.')
  })
})
