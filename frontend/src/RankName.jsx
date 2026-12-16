// What it does: Writes a rank's name: a genus in italics, others plain.
// Where you see it: Wherever a rank is named: cards, panels, search, the map.
// Used by: App.jsx, AreaPanel.jsx, HexMap.jsx, HexagonPanel.jsx, RankCard.jsx,
//   SearchBox.jsx
export default function RankName({ rank, name }) {
  return rank === 'genus' ? <i>{name}</i> : name
}

// A rank's word with a capital, for the start of a title: "Genus".
export function rankTitle(rank) {
  return rank.charAt(0).toUpperCase() + rank.slice(1)
}
