// What it does: The Datasets page footer text: sources, licences, credits.
// Where you see it: Bottom of the Datasets page, under "About this data".
// Used by: DatasetsPage.jsx
// Details: see the comment above DatasetsFooter below.

import { Fragment, useEffect, useState } from 'react'

import { fetchMeta } from './api'
import CollapsibleFooter from './CollapsibleFooter'
import { issuedLabel } from './datasetText'
import { DATASETS_OGL_LICENCES } from './sources'

// Each dataset catalogue's harvest date, { Lunaris: 'YYYY-MM-DD', DataONE:
// 'YYYY-MM-DD' }, from /api/meta (dataset_harvests, which the API reads from
// datasets_info.json), fetched once when the footer first appears; null
// while it loads, or when the API does not answer or gives no dates.
function useDatasetHarvests() {
  const [harvests, setHarvests] = useState(null)
  useEffect(() => {
    const controller = new AbortController()
    fetchMeta({ signal: controller.signal })
      .then((meta) => setHarvests(meta?.dataset_harvests ?? null))
      .catch((error) => {
        // A page left before the answer came is not an error worth logging.
        if (error?.name !== 'AbortError') {
          console.error(error)
        }
      })
    return () => controller.abort()
  }, [])
  return harvests
}

// ", harvested 20 October 2026" for a harvest date (YYYY-MM-DD), or nothing
// when the date is not known (yet), so the credit still reads well.
function harvestedOn(date) {
  return date ? `, harvested ${issuedLabel(date)}` : ''
}

/**
 * The footer of the Datasets page: where the dataset descriptions come
 * from (Lunaris and DataONE, each with its harvest date from the API), the
 * attribution the Open Government Licences of their catalogues ask for,
 * that each dataset belongs to its own repository, that which datasets
 * count as BC data is BCBN's own judgement, and the base map credit.
 *
 * As on the species map, all of that sits inside CollapsibleFooter, under
 * an "About this data" line that is closed when the page opens (Lucia,
 * Dec 10, 2026), and the same line saying the site is supported by the
 * Digital Research Alliance of Canada comes after it and always shows.
 * The harvest dates are still fetched when the page opens, so they are
 * ready by the time someone opens the text.
 */
export default function DatasetsFooter() {
  const harvests = useDatasetHarvests()
  return (
    <CollapsibleFooter>
      Dataset descriptions from{' '}
      <a href="https://www.lunaris.ca/" target="_blank" rel="noreferrer">Lunaris</a> (lunaris.ca)
      {harvestedOn(harvests?.Lunaris)}{harvests?.Lunaris ? ', and' : ' and'}{' '}
      <a href="https://www.dataone.org/" target="_blank" rel="noreferrer">DataONE</a> (dataone.org)
      {harvestedOn(harvests?.DataONE)}. Contains information licensed under{' '}
      {DATASETS_OGL_LICENCES.map((licence, i) => (
        <Fragment key={licence.name}>
          {i === 0 ? 'the ' : i === DATASETS_OGL_LICENCES.length - 1 ? ' and the ' : ', the '}
          {licence.url
            ? <a href={licence.url} target="_blank" rel="noreferrer">{licence.name}</a>
            : licence.name}
        </Fragment>
      ))}. Each dataset belongs to its original repository; follow its link to view and
      download it under that repository's terms. Which datasets count as BC data is BCBN's own judgement,
      worked out from the record text. Base map:{' '}
      <a href="https://openfreemap.org/" target="_blank" rel="noreferrer">OpenFreeMap</a>,{' '}
      <a href="https://openmaptiles.org/" target="_blank" rel="noreferrer">© OpenMapTiles</a>,{' '}
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
        © OpenStreetMap contributors
      </a>.
    </CollapsibleFooter>
  )
}
