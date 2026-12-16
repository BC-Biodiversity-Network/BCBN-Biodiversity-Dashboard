// What it does: The little box shown when the pointer is over a hexagon.
// Where you see it: Species map, on hover.
// Used by: HexMap.jsx
// Details: see the comment just below.
//
// The little box that appears when the pointer is over a hexagon. Which of
// the two boxes below is shown is chosen in HexMap.jsx (tooltipFor): the
// second on a single species' map, the first on every other map.
//
// The first box, on the overview map and on a rank's map (a genus, family
// and so on), with or without a year range: the number of records and of
// species in the hexagon. Returning null means no hexagon is under the
// pointer, so no box is shown.
//
// The hexagon's H3 cell id is not shown: it means nothing to a visitor.
export function getTooltip({ object }) {
  if (!object) {
    return null
  }

  return {
    html: `
      <div><strong>${object.occurrences.toLocaleString()}</strong> records</div>
      <div><strong>${object.distinctSpecies.toLocaleString()}</strong> species</div>
    `,
  }
}

// The second box, on a single species' map (with or without a year range):
// how many records of this species are in the hexagon. Returning null
// means no hexagon is under the pointer, so no box is shown.
export function getSpeciesTooltip({ object }) {
  if (!object) {
    return null
  }

  const count = object.occurrences
  return {
    html: `<div><strong>${count.toLocaleString()}</strong> ${count === 1 ? 'record' : 'records'} of this species</div>`,
  }
}
