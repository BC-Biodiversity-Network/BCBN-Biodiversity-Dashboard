// What it does: Writes a species' name: English (scientific), or scientific.
// Where you see it: Datasets page, wherever a species is named.
// Used by: DatasetDetail.jsx, DatasetsPage.jsx
// species is { col_name, english_name } as the API sends it.
export default function SpeciesName({ species }) {
  return species.english_name
    ? <>{species.english_name} (<i>{species.col_name}</i>)</>
    : <i>{species.col_name}</i>
}

// The same name as plain text, for a button's label.
export function speciesLabel(species) {
  return species.english_name ? `${species.english_name} (${species.col_name})` : species.col_name
}
