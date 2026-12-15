import { useEffect, useMemo, useRef, useState } from 'react'

import { MIN_SEARCH_CHARACTERS, datasetsExportUrl, fetchDataset, fetchDatasets, searchWords, searchableLength } from './api'
import CsvDownload from './CsvDownload'
import DatasetDetail from './DatasetDetail'
import SortAndFilters from './DatasetFilters'
import DatasetMap from './DatasetMap'
import { DATASETS_NOTE } from './dataTypeNotes'
import DatasetsFooter from './DatasetsFooter'
import {
  addedToDataoneLabel, describeLocation, issuedLabel, licenceListLabel, plainText, repositoryLabel,
} from './datasetText'
import Paging from './PageButtons'
import { datasetsSearch, readDatasetsState, speciesMapSearch } from './route'
import SpeciesName, { speciesLabel } from './SpeciesName'
import { MayIncludeBcTag, SHOW_WIDER_SWITCH, WiderSwitch } from './widerDatasets'

// What to say when a request to the API fails, by the kind of failure (see
// ApiError in api.js).
function errorText(error) {
  if (error.kind === 'unreachable') {
    return 'The datasets could not be loaded: the site\'s API did not answer. Please try again later.'
  }
  if (error.kind === 'rejected') {
    return error.message
  }
  return `The datasets could not be loaded: ${error.message}`
}

// The keyword search box. It sends the search when Enter is pressed or the
// button clicked, and says so when a search is too short to send. Emptying
// the box (deleting the text, or the browser's clear button) removes the
// applied search at once, without Enter. initial is the applied search: when
// it changes from outside (the search chip, the back button), the box shows it.
function SearchForm({ initial, onSearch }) {
  const [text, setText] = useState(initial)
  const [tooShort, setTooShort] = useState(false)

  useEffect(() => {
    setText(initial)
    setTooShort(false)
  }, [initial])

  // Keeps what is typed; an empty box removes the applied search, if any.
  function change(value) {
    setText(value)
    if (!value.trim()) {
      setTooShort(false)
      if (initial.trim()) {
        onSearch('')
      }
    }
  }

  // Sends the search, unless it has text that is too short.
  function submit(event) {
    event.preventDefault()
    if (text.trim() && searchableLength(text) < MIN_SEARCH_CHARACTERS) {
      setTooShort(true)
      return
    }
    setTooShort(false)
    onSearch(text)
  }

  return (
    <form className="datasets-search" role="search" onSubmit={submit}>
      <label htmlFor="datasets-query" className="visually-hidden">Search datasets</label>
      <input
        id="datasets-query"
        className="search-input"
        type="search"
        placeholder="Search titles, abstracts and keywords, for example wetland or Fraser River"
        value={text}
        onChange={(event) => change(event.target.value)}
        autoComplete="off"
      />
      <button type="submit" className="datasets-search-button">Search</button>
      {tooShort && (
        <p className="datasets-note">Type at least {MIN_SEARCH_CHARACTERS} letters or digits.</p>
      )}
    </form>
  )
}

// One dataset in the list: its title (a link that opens its details), its
// repository with the catalogue it came through ("Dryad (via DataONE)"),
// published date (the record's issued date; else, for a DataONE record,
// "Added to DataONE: YYYY-MM-DD", never as a published date) and licence, the
// start of its abstract, and the "May include BC" tag for a dataset that is
// not BC data. With
// showOrganisms (while the Organisms filter is in use), also the organism
// names stored for it, so it is clear why it matched.
function ResultItem({ result, href, onOpen, showOrganisms }) {
  const issued = issuedLabel(result.issued)
  const added = issued ? null : addedToDataoneLabel(result.added_to_dataone)
  return (
    <li className="dataset-item">
      <a
        className="dataset-item-title"
        href={href}
        onClick={(event) => {
          if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) {
            return
          }
          event.preventDefault()
          onOpen(result.id)
        }}
      >
        {plainText(result.title) || 'Untitled dataset'}
      </a>
      <p className="dataset-meta">
        {repositoryLabel(result.source_name, result.catalogue)}
        {issued && <> · Published {issued}</>}
        {added && <> · {added}</>}
        {' · '}{licenceListLabel(result.licences, result.checked_licences,
          Boolean(result.record_licence_set_aside))}
      </p>
      <MayIncludeBcTag frontendGroup={result.frontend_group} />
      {showOrganisms && result.organisms?.length > 0 && (
        <p className="dataset-meta">Organisms: {result.organisms.join(', ')}</p>
      )}
      {result.abstract_preview && <p className="dataset-preview">{plainText(result.abstract_preview)}</p>}
    </li>
  )
}

// One word of the applied search, as a chip that removes it: Search: "eagle" ×.
// The search needs every word on its own, so each word has its own chip.
function SearchChip({ word, onRemove }) {
  return (
    <span className="datasets-chip">
      <span>Search: “{word}”</span>
      <button type="button" className="datasets-chip-remove" onClick={onRemove}
        aria-label={`Remove ${word} from the search`}>
        ×
      </button>
    </span>
  )
}

// The species filter, as a chip that removes it: "Species: Sockeye Salmon
// (Oncorhynchus nerka) ×". named is the species as the API's answer names
// it (filters.species), or null while that answer is for another species
// or has not come; the key is shown then.
function SpeciesChip({ speciesKey, named, onRemove }) {
  const label = named ? speciesLabel(named) : speciesKey
  return (
    <span className="datasets-chip">
      <span>Species: {named ? <SpeciesName species={named} /> : speciesKey}</span>
      <button type="button" className="datasets-chip-remove" onClick={onRemove}
        aria-label={`Remove the species filter (${label})`}>
        ×
      </button>
    </span>
  )
}

// Fetches one page of datasets for a state, again whenever the search, the
// filters or the page change. Returns { data, error, loading, exportUrl };
// data stays the last answer while a new one loads, so the list does not
// flash empty. exportUrl is the CSV download of the whole list, made from
// the very state the list is fetched with.
function useDatasets(state) {
  const [answer, setAnswer] = useState({ data: null, error: null, loading: true })
  // The state without the selected dataset: opening a dataset does not
  // fetch the list again.
  const key = datasetsSearch({ ...state, dataset: null })

  useEffect(() => {
    const controller = new AbortController()
    setAnswer((old) => ({ ...old, loading: true }))
    fetchDatasets(readDatasetsState(key), { signal: controller.signal })
      .then((data) => setAnswer({ data, error: null, loading: false }))
      .catch((error) => {
        if (error.name !== 'AbortError') {
          setAnswer({ data: null, error, loading: false })
        }
      })
    return () => controller.abort()
  }, [key])

  const exportUrl = useMemo(() => datasetsExportUrl(readDatasetsState(key)), [key])
  return { ...answer, exportUrl }
}

// Fetches the selected dataset, or nothing when none is selected. Returns
// { data, error, loading }.
function useDataset(id) {
  const [answer, setAnswer] = useState({ data: null, error: null, loading: false })

  useEffect(() => {
    if (!id) {
      setAnswer({ data: null, error: null, loading: false })
      return undefined
    }
    const controller = new AbortController()
    setAnswer({ data: null, error: null, loading: true })
    fetchDataset(id, { signal: controller.signal })
      .then((data) => setAnswer({ data, error: null, loading: false }))
      .catch((error) => {
        if (error.name !== 'AbortError') {
          setAnswer({ data: null, error, loading: false })
        }
      })
    return () => controller.abort()
  }, [id])

  return answer
}

// The Datasets page: datasets about BC from Lunaris and DataONE, to find one and follow its
// link to the original site (we do not host the data). On the left the
// search, filters and list, or the selected dataset; on the right a map of
// the selected dataset only. Everything the page shows comes from the
// address (see route.js): search is the query string and navigate changes
// it, so links can be shared and the back button works.
//
// onReady is called once, when the first list of datasets has loaded (or
// failed to load, its error then on screen), so the splash screen can go.
export default function DatasetsPage({ search, navigate, onReady = () => {} }) {
  const state = readDatasetsState(search)
  if (!SHOW_WIDER_SWITCH) {
    state.wider = false
  }
  const list = useDatasets(state)
  const readySent = useRef(false)
  useEffect(() => {
    if (!list.loading && !readySent.current) {
      readySent.current = true
      onReady()
    }
  }, [list.loading, onReady])
  const detail = useDataset(state.dataset)
  const panelRef = useRef(null)
  const listTopRef = useRef(null)
  const location = useMemo(() => (detail.data ? describeLocation(detail.data) : null), [detail.data])

  // Goes to a new state of the page, as a new history entry. Changing the
  // search or a filter goes back to page 1.
  function go(changes) {
    navigate(datasetsSearch({ ...state, ...changes }))
  }
  // Changes the search or a filter: back to page 1, no dataset selected.
  function filter(changes) {
    go({ ...changes, page: 1, dataset: null })
  }
  // Applies a search, or removes it when q is empty. Relevance needs a
  // search, so removing it also drops a relevance sort (back to newest).
  function applySearch(q) {
    filter(!q.trim() && state.sort === 'relevance' ? { q, sort: '' } : { q })
  }

  // The words of the applied search, one chip each (see searchWords).
  const words = searchWords(state.q)
  // Removes one word from the search and searches again with the others, as
  // typed; what is left is no search when it is too short to send.
  function removeWord(word) {
    const left = words.filter((other) => other.word !== word)
    const length = left.reduce((sum, other) => sum + other.word.length, 0)
    applySearch(length >= MIN_SEARCH_CHARACTERS ? left.map((other) => other.typed).join(' ') : '')
  }

  // Goes to another page of the list, and back to the top of the list (the
  // result count), wherever the page or the panel was scrolled to.
  function goToPage(page) {
    go({ page })
    listTopRef.current?.scrollIntoView?.({ block: 'start' })
  }

  // Opens a dataset's details at the top of the panel.
  function openDataset(id) {
    go({ dataset: id })
    if (panelRef.current) {
      panelRef.current.scrollTop = 0
    }
  }

  const data = list.data
  const options = data?.options

  let mapMessage = null
  if (!state.dataset) {
    mapMessage = 'Select a dataset to see its location here.'
  } else if (detail.loading) {
    mapMessage = 'Loading the dataset...'
  } else if (location && location.boxes.length + location.matchingBoxes.length + location.points.length === 0) {
    mapMessage = 'Nothing to draw for this dataset. See Location for why.'
  }

  return (
    <div className="datasets-page">
      <div className="datasets-main">
        <div className="datasets-panel" ref={panelRef}>
          {state.dataset ? (
            <>
              {detail.loading && <p className="datasets-note">Loading the dataset...</p>}
              {detail.error && (
                <p className="datasets-error">
                  {detail.error.status === 404 ? 'This dataset is not on the site.' : errorText(detail.error)}
                </p>
              )}
              {(detail.error || detail.loading) && (
                <button type="button" className="text-button" onClick={() => go({ dataset: null })}>
                  Back to the list
                </button>
              )}
              {detail.data && (
                <DatasetDetail dataset={detail.data} location={location} onBack={() => go({ dataset: null })}
                  onOpenSpecies={(key) => navigate(speciesMapSearch(key))} />
              )}
            </>
          ) : (
            <>
              <h1 className="datasets-heading">Datasets about BC</h1>
              <p className="datasets-intro">
                Datasets from research and government catalogues, gathered by Lunaris and DataONE. Find
                one and follow its link to view and download it on the original site.
              </p>
              {/* What kind of data this list is: datasets, not records. */}
              <p className="datasets-intro">{DATASETS_NOTE}</p>
              <SearchForm initial={state.q} onSearch={applySearch} />
              <WiderSwitch checked={state.wider} onChange={(wider) => filter({ wider })} />
              <SortAndFilters state={state} options={options ?? null} onChange={filter} />
              {(words.length > 0 || state.species) && (
                <div className="datasets-chips">
                  {words.map(({ word, typed }) => (
                    <SearchChip key={word} word={typed} onRemove={() => removeWord(word)} />
                  ))}
                  {state.species && (
                    <SpeciesChip
                      speciesKey={state.species}
                      named={data?.filters?.species?.requested_key === state.species ? data.filters.species : null}
                      onRemove={() => filter({ species: '' })}
                    />
                  )}
                </div>
              )}

              {list.error && <p className="datasets-error">{errorText(list.error)}</p>}
              {data && (
                <>
                  <p className="datasets-total" aria-live="polite" ref={listTopRef}>
                    {data.total === 0
                      ? 'No datasets match.'
                      : `${data.total.toLocaleString()} ${data.total === 1 ? 'dataset' : 'datasets'}`}
                    {list.loading && ' (updating...)'}
                  </p>
                  <CsvDownload href={list.exportUrl} disabled={list.loading || data.total === 0}
                    label="Download these datasets as a CSV file" />
                  <ol className="dataset-list">
                    {data.results.map((result) => (
                      <ResultItem
                        key={result.id}
                        result={result}
                        href={datasetsSearch({ ...state, dataset: result.id })}
                        onOpen={openDataset}
                        showOrganisms={Boolean(state.organism)}
                      />
                    ))}
                  </ol>
                  <Paging page={state.page} pages={data.pages} onPage={goToPage} />

                </>
              )}
              {!data && list.loading && <p className="datasets-note">Loading datasets...</p>}
            </>
          )}
        </div>
        <DatasetMap
          location={location}
          datasetId={detail.data?.id ?? null}
          sourceName={detail.data?.source_name ?? ''}
          message={mapMessage}
        />
      </div>
      <DatasetsFooter />
    </div>
  )
}
