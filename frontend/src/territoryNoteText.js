// What it does: All the words of the Indigenous territories note.
// Where you see it: Hexagon and area panels: "Indigenous territories".
// Used by: TerritoryNote.jsx
// Details: see the comment just below.
//
// The words of the "Indigenous territories" note in the hexagon and area
// panels (see TerritoryNote.jsx), all in one place.
//
// Draft for Evan to review, Dec 15, 2026.
//
// The note reads, for example:
//   Indigenous territories
//   This area overlaps the traditional territories of A, B and C, as mapped
//   by Native Land Digital. These are not official or legal boundaries. If
//   you use these data for research, we recommend reaching out to these
//   Nations.
// with "Native Land Digital" linked to Native Land's site (in a new tab).

// The note's heading.
export const TERRITORY_NOTE_TITLE = 'Indigenous territories'

// The text before the names, "This area" as in the reserve note.
export const TERRITORY_NOTE_BEFORE_NAMES = 'This area overlaps the traditional territories of '

// The text between the names and the link, and the link's words.
export const TERRITORY_NOTE_BEFORE_LINK = ', as mapped by '
export const TERRITORY_NOTE_LINK_TEXT = 'Native Land Digital'

// The text after the link.
export const TERRITORY_NOTE_AFTER_LINK = '. These are not official or legal boundaries. If you use these data '
  + 'for research, we recommend reaching out to these Nations.'

// How the names are joined: "A, B and C".
export const TERRITORY_NAMES_SEPARATOR = ', '
export const TERRITORY_NAMES_LAST_SEPARATOR = ' and '

// The most territory names the note lists; after them it ends with
// "and N more" (territoryNamesMore).
export const TERRITORY_NOTE_MAX_NAMES = 10

// The end of the list when there are more names than the note shows.
export function territoryNamesMore(count) {
  return ` and ${count.toLocaleString('en-US')} more`
}
