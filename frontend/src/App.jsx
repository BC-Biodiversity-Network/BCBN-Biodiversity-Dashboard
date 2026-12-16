// What it does: Runs the species map page and decides what shows on it.
// Where you see it: The "Species map" tab: the whole page around the map.
// Used by: Site.jsx
// Details: see the comment just below.
//
// The species map page's "conductor". It does not draw the map (HexMap.jsx
// does). It keeps what the visitor is looking at (species, rank, hexagon,
// area, years, layer switches) in the address through route.js, loads the
// shared data (overview files, /api/meta, reserves, territories) and decides
// which card or panel shows on the right; the rules are above App, below.
import { useEffect, useMemo, useRef, useState } from 'react'

import { fetchMeta, fetchReserves } from './api'
import { addPastedShapes } from './areaPaste'
import { areaText as writeAreaText, areaTextProblem, boxShapeOf } from './areaShapes'
import { pickedSizeProblem, sizedArea } from './areaSize'
import AreaPanel from './AreaPanel'
import HexagonPanel from './HexagonPanel'
import HexMap from './HexMap'
import { loadHexData } from './loadHexData'
import { TERRITORIES_FAILED_MESSAGE, loadTerritories } from './nativeLand'
import RankCard from './RankCard'
import RankName from './RankName'
import {
  AREA_LIST, CELL_LIST, INDIGENOUS_PAGE_SEARCH, PANEL_FROM_CLICK, areaBackSteps, clearAreaMove, isPlainMap,
  keptListChoices, mapSearch, rankKey, readArea, readAreaPanelOpen, readCell, readList, readMapYears, readRank,
  readReservesShown, readSpeciesKey, readTerritoriesShown, speciesDatasetsSearch, withAreaHistory, withReserves,
  withTerritories, withYears,
} from './route'
import SearchBox from './SearchBox'
import SiteFooter from './SiteFooter'
import SpeciesCard from './SpeciesCard'
import { yearsKey } from './yearRange'
import { RESOLUTIONS } from './zoomTiers'

// Where the four overview hexagon files live, one per resolution.
//
// All four are fetched at startup. Together they are about 469 KB, which is
// less than a single photograph, so fetching only the one the current zoom
// needs would add code and a loading pause for no real saving. Please do not
// add lazy loading here without a measurement showing it is worth it.
const HEX_DATA_URLS = {
  4: 'data/bc_hex_r4.csv.gz',
  5: 'data/bc_hex_r5.csv.gz',
  6: 'data/bc_hex_r6.csv.gz',
  7: 'data/bc_hex_r7.csv.gz',
}

// The species map page: the map of BC in hexagons, with the search box, the
// cards and the panels down the right side, and the footer below. The map
// shows every species (the overview), one species, or one rank (a genus, a
// family and so on).
//
// The side panel under the search box shows one thing at a time, the first
// of these that applies:
//   1. a hexagon's panel, when a hexagon has been clicked;
//   2. the area panel, when there is an area and its panel is open;
//   3. the species card, when a species is open;
//   4. the rank card, when a rank is open;
//   5. nothing (the plain overview).
// Anything covered stays loaded underneath and shows again when the top one
// closes.
//
// All of this lives in the address (see route.js): links share it, Back works.
//
// Hexagons
//   - The first click on a hexagon adds a history entry, so Back closes the
//     panel; clicking other hexagons while it is open replaces that entry.
//   - Clicking the hexagon that is already open does nothing.
//   - The panel keeps the map under it: on a species' map it shows that
//     species, on a rank's map that rank's species; an area stays.
//   - The panel's x works like Back when a click in this visit opened it;
//     a panel from a shared link is closed in place instead.
//   - Either way, whatever the panel covered shows again (see the list above).
//   - Opening a species from the panel's list adds an entry; its card then
//     has a "Back to this hexagon's species" link, which works like Back.
//   - "Show all species" on a species' or a rank's map adds an entry for the
//     overview's panel of the same hexagon, so Back returns to the first one.
//   - That overview panel's x then closes it in place, not like Back.
//   - Picking a species in the search box replaces the entry and closes any
//     hexagon panel or rank; an area stays.
//
// Ranks
//   - Opening a rank (from the search box, a card's classification line or a
//     rank card) adds an entry that remembers where it came from.
//   - A rank's map is the overview limited to the rank's species.
//   - Opening the rank already shown, with no hexagon panel open, only moves
//     the map back to it.
//   - Opening a species from a rank card adds an entry; its card then has a
//     "Back to <rank>" link, which works like Back.
//   - Closing a rank (its card's x, or the x on the map's "Showing ..."
//     label) shows all species again.
//   - That works like Back when the rank was opened from the plain map in this
//     visit and no hexagon panel or area is open; otherwise it is in place.
//
// Species lists
//   - The lists of the hexagon panel, the rank card and the area panel keep
//     their name filter, order, BC statuses and page in the address.
//   - Changing them replaces the entry and keeps its history marks, so Back
//     and the x's still work as described here.
//   - A new hexagon, rank or area keeps its list's order and statuses, but
//     starts with no name filter, on page 1.
//
// Areas (made in the map's "Create an area of interest" panel)
//   - An area is one or more shapes: a box or polygon drawn, polygons pasted
//     (WKT or GeoJSON) or a GeoJSON file uploaded.
//   - It selects every hexagon any shape touches, all at one hexagon size at
//     every zoom: Auto, or a size the visitor picks (see areaSize.js).
//   - One shape at a time (Evan's decision): each box, polygon, paste or
//     upload replaces the whole area, at Auto, as a new entry.
//   - A paste of several polygons gives one area of several shapes; an old
//     link with several shapes still shows them all.
//   - A new area closes any hexagon panel and opens the area panel. Drawing
//     the area that is already there adds no entry.
//   - Removing a shape (its x) and picking a hexagon size are new entries
//     too, so Back undoes each; removing the last shape leaves no area.
//   - A shape or size the API would refuse is not used: the panel says why,
//     in the API's own words (see areaShapes.js and areaSize.js).
//   - After a paste, an upload or "Previous area" the map moves to show the
//     shapes; drawing, "Clear area", Back and Forward leave the map still.
//   - "Previous area" goes back, like Back, to the area before its last
//     change (see areaBackSteps in route.js).
//   - The years and layer switches of that earlier entry come back with it.
//   - It is greyed out when there is no earlier area, or when going back
//     would show a different species.
//   - The area stays through every other move (a hexagon, a species, a rank,
//     the years) until "Clear area".
//   - "Clear area" also takes the area out of the history, so no x or Back
//     brings it back (see clearAreaMove in route.js); a hexagon panel stays.
//   - The area panel's x only hides the panel, in place; the map's "Show
//     area" button opens it again.
//   - A hexagon's panel opens on top of the area panel; its x or Back shows
//     the area panel again.
//   - Opening a species from the area's list adds an entry; its card then
//     has a "Back to this area's species" link, which works like Back.
//   - On a species' map the area panel is about that species, on top of its
//     card; closing the card shows the area's list of every species.
//   - There, "Show all species in this area" adds an entry, so Back returns
//     to the species in the area.
//   - An address whose shapes fit no hexagon size (only a hand-made link)
//     shows no area.
//
// Years and layers
//   - The year range and the reserves and territories switches are in the
//     address, and stay the same through every move between maps and panels.
//   - Changing them replaces the entry and keeps its history marks, so Back
//     and the x's still work.
//   - The map, the species card, the rank card and both panels count only
//     the years chosen (see yearRange.js).
//   - The year control needs /api/meta (the first and last years), fetched
//     once; it also gives the species card its GBIF download citation.
//
// Reserves
//   - The outlines come from /api/reserves, fetched once; if that fails, the
//     map has no reserve layer and no switch for it.
//   - They can be seen but not clicked (see reserves.js).
//   - The panels name the reserves their hexagons touch and link to the
//     Indigenous data page, as a new entry, so Back returns to the map.
//
// Native Land
//   - The territories layer is off unless the address says territories=on.
//   - The territories are loaded once per page load, by whichever needs them
//     first: the switch, or the note in a hexagon or area panel.
//   - They are kept in memory only, never in the browser's storage (see
//     nativeLand.js).
//   - If loading fails, the map says so and the switch turns back off;
//     turning it on again tries again (the panels never retry).
//   - Territory names stay on screen only, never in the address or a CSV
//     (see TerritoryNote.jsx).
//
// What the page is given
//   - search is the address's query string; navigate changes it, adding or
//     replacing a history entry.
//   - goBack is the browser's Back; historyState reads the current entry's
//     history state (the browser's own, or one the tests give).
export default function App({
  search = '', navigate: navigateTo = () => {}, goBack = () => window.history.back(),
  historyState = () => window.history.state,
}) {
  // Every move below goes through navigate, which adds the area's place in
  // the history to the new or replaced entry's state when the address holds
  // an area (see withAreaHistory in route.js), so "Clear area" can find
  // every entry that holds it.
  function navigate(target, { replace = false, state = null } = {}) {
    navigateTo(target, {
      replace,
      state: withAreaHistory(state, { target, replace, currentSearch: search, currentState: historyState() }),
    })
  }

  const [overviewRows, setOverviewRows] = useState({})
  const [overviewError, setOverviewError] = useState(null)
  // The species whose card is open, or null for the plain overview:
  // { key, name, id }. key is the key the card and map are opened with; when
  // an old merged key was typed it is that old key, so the card can say it
  // was merged. name is the scientific name for the map legend (null until
  // the card arrives, for a species opened from the address). id changes
  // every time a species is picked, so the map moves to it again even when
  // the same species is picked twice.
  const addressKey = readSpeciesKey(search)
  const addressCell = readCell(search)
  const addressRank = readRank(search)
  const addressRankKey = rankKey(addressRank)
  const addressRankList = readList(search)
  const addressCellList = readList(search, CELL_LIST)
  // The area in the address ({ shapes, res }), kept on every map until it is
  // cleared, and whether its panel is open; the area shown (addressArea), on
  // every map, a single species' map too (where its panel is about that
  // species). areaText stands for it, so its hexagons are worked out again
  // only when the area changes.
  const keptArea = readArea(search)
  const areaPanelOpen = readAreaPanelOpen(search)
  const addressArea = keptArea
  const areaText = addressArea ? `${addressArea.res ?? 'auto'}:${writeAreaText(addressArea.shapes)}` : null
  const addressAreaList = readList(search, AREA_LIST)
  // What every move but drawing and clearing keeps of the area, for mapSearch.
  const keepArea = { area: keptArea, areaList: addressAreaList, areaPanelOpen }
  // The area's hexagon size and its hexagons, each once: the size picked, or
  // the one Auto chooses (see sizedArea in areaSize.js), worked out once per
  // area. An address whose shapes fit no size (only a hand-made one) shows
  // no area.
  const sized = useMemo(() => (addressArea ? sizedArea(addressArea.shapes, addressArea.res) : null), [areaText])
  // The area shown: { shapes, res, picked } (res the size used, picked
  // whether the visitor picked it), or null.
  const shownArea = sized && !sized.problem
    ? { shapes: addressArea.shapes, res: sized.res, picked: addressArea.res !== null } : null
  const areaCells = shownArea ? sized.cells : null
  // The area as the map draws it: its shapes, its size and its hexagons,
  // the same object for the same area.
  const mapArea = useMemo(() => (shownArea ? { ...shownArea, cells: areaCells } : null), [areaText])
  // What was wrong with the last shape drawn (the API's words), or null.
  const [areaMessage, setAreaMessage] = useState(null)
  // The shapes the map was last asked to fit in view ({ shapes, id }, id new
  // for each request; see fitArea in HexMap.jsx), or null. Only a paste (an
  // upload is one too) and the panel's "Previous area" ask (see fitMapTo):
  // a box or polygon drawn is in view already, "Clear area" leaves the map
  // where it is, and so do the browser's own Back and Forward buttons.
  const [areaFit, setAreaFit] = useState(null)
  // The address "Previous area" left from, while the page waits for the
  // browser to finish going back (it does so a moment later, see
  // useLocationSearch in route.js), or null. Only "Previous area" sets it,
  // so the browser's own Back and Forward never move the map.
  const backFrom = useRef(null)

  /**
   * Asks the map to fit shapes in view, clear of the panels, with the same
   * margins and the same 900 ms move every time (fitMapToShapes in
   * HexMap.jsx): after a paste or an upload, and after "Previous area".
   * Each call is a new request, even for the same shapes.
   */
  function fitMapTo(shapes) {
    setAreaFit((last) => ({ shapes, id: (last?.id ?? 0) + 1 }))
  }

  // Once "Previous area" has arrived (the address is no longer the one it
  // left from), fits the area it brought back in view, as after a paste. If
  // it brought back no area, the map stays where it is.
  useEffect(() => {
    if (backFrom.current === null || search === backFrom.current) {
      return
    }
    backFrom.current = null
    if (shownArea) {
      fitMapTo(shownArea.shapes)
    }
  }, [search])
  // Whether the area panel is open and on screen (a hexagon's panel covers
  // it), and whether either panel takes the side panel (covering the cards).
  const areaPanelShown = Boolean(shownArea && areaPanelOpen && !addressCell)
  const panelOpen = Boolean(addressCell || areaPanelShown)
  const [species, setSpecies] = useState(() => (addressKey ? { key: addressKey, name: null, id: 0 } : null))
  const picks = useRef(0)
  // What the data is and where it comes from (/api/meta), for the GBIF
  // download citation on the card; null until it arrives or if it fails.
  const [meta, setMeta] = useState(null)
  // The year range for whichever map is shown, and for the rank card: null
  // for all years (the default, so the site looks as it always has until it
  // is changed), or { from, to } (see yearRange.js). It is kept in the
  // address (year_from and year_to, see route.js), so a shared link or the
  // back button shows the same years, and it stays the same when a card or
  // a hexagon is opened or closed. The same range always gives the same
  // object, so the map and the year boxes only react to a real change.
  const addressYears = readMapYears(search)
  const addressYearsKey = yearsKey(addressYears)
  // addressYearsKey stands for addressYears, which is a new object each time.
  const years = useMemo(() => addressYears, [addressYearsKey])
  // Whether the reserve layer is on, from the address (reserves=off), kept
  // like the years on every move, and the map's view settings together, as
  // every move between maps, cards and hexagons passes them on.
  const reservesShown = readReservesShown(search)
  // Whether the "Indigenous territories (Native Land)" layer is on, from the
  // address (territories=on), kept in the same way.
  const territoriesShown = readTerritoriesShown(search)
  const view = { years, reservesShown, territoriesShown }
  // The reserve layer from /api/reserves, fetched once: null until it
  // arrives, and if it fails (the map then simply has no reserves).
  const [reserves, setReserves] = useState(null)
  // The Native Land territories (a GeoJSON FeatureCollection) once loaded,
  // null before; in memory only, never in the browser's storage (Native
  // Land's terms). territoriesMessage is TERRITORIES_FAILED_MESSAGE after a
  // failed load, until the switch is turned on again.
  const [territories, setTerritories] = useState(null)
  const [territoriesMessage, setTerritoriesMessage] = useState(null)
  const territoriesLoading = territoriesShown && !territories && !territoriesMessage
  // The species last opened from a hexagon's list or a rank card ({ key,
  // rank }: rank null for a hexagon's list), so its card can offer the way
  // back; null when none was.
  const [openedFrom, setOpenedFrom] = useState(null)
  // The rank whose page is open, or null: { rank, name, path, id }, from the
  // address; id changes every time a rank is opened, so the map moves to it.
  const [rankOpen, setRankOpen] = useState(() => (addressRank ? { ...addressRank, id: 0 } : null))

  // Fetches /api/meta once, when the page first appears. If the API is not
  // there, the overview still works and the card says the citation is loading.
  useEffect(() => {
    fetchMeta()
      .then(setMeta)
      .catch((metaError) => console.error(metaError))
  }, [])

  // Fetches the reserve layer once, when the page first appears. If the API
  // is not there, or has no reserve files, the map has no reserve layer and
  // no switch for it.
  useEffect(() => {
    fetchReserves()
      .then(setReserves)
      .catch((reservesError) => console.error(reservesError))
  }, [])

  // Loads the Native Land territories the first time the switch is on (at
  // most once per page load: loadTerritories keeps them). On a failure the
  // map shows TERRITORIES_FAILED_MESSAGE and the switch goes back off,
  // unless it was already turned off while they loaded.
  useEffect(() => {
    if (!territoriesShown || territories) {
      return undefined
    }
    let wanted = true
    setTerritoriesMessage(null)
    loadTerritories()
      .then((collection) => {
        if (wanted) {
          setTerritories(collection)
        }
      })
      .catch((territoriesError) => {
        console.error(territoriesError)
        if (wanted) {
          setTerritoriesMessage(TERRITORIES_FAILED_MESSAGE)
          turnTerritoriesOff.current()
        }
      })
    return () => {
      wanted = false
    }
  }, [territoriesShown, territories])

  // Downloads the four overview files once, when the page first appears, and
  // keeps them for the whole visit, so zooming never waits on the network.
  useEffect(() => {
    Promise.all(RESOLUTIONS.map((r) => loadHexData(HEX_DATA_URLS[r])))
      .then((loaded) => {
        const byResolution = {}
        RESOLUTIONS.forEach((r, index) => {
          byResolution[r] = loaded[index]
        })
        setOverviewRows(byResolution)
      })
      .catch((loadError) => {
        console.error(loadError)
        setOverviewError(loadError.message)
      })
  }, [])

  // When the address names another species than the open one (the back or
  // forward button), opens that one, or closes the card when it names none.
  useEffect(() => {
    const id = picks.current + 1
    setSpecies((open) => {
      if ((open?.key ?? null) === addressKey) {
        return open
      }
      picks.current = id
      return addressKey ? { key: addressKey, name: null, id } : null
    })
  }, [addressKey])

  // When the address names another rank than the open one (the back or
  // forward button, or a link), opens that one, or closes it when it names
  // none.
  useEffect(() => {
    const id = picks.current + 1
    setRankOpen((open) => {
      if (rankKey(open) === addressRankKey) {
        return open
      }
      picks.current = id
      return addressRank ? { ...addressRank, id } : null
    })
    // addressRankKey stands for addressRank, which is a new object each time.
  }, [addressRankKey])

  // Opens the card and the map of a species picked in the search box, and
  // puts it in the address in place of the current entry, so picking species
  // one after another does not fill the back button's history.
  function pickSpecies(result) {
    picks.current += 1
    const key = result.merged_from ?? result.specieskey
    setSpecies({ key, name: result.col_name, id: picks.current })
    navigate(mapSearch({ species: key, ...keepArea, ...view }), { replace: true })
  }

  /**
   * Closes the card, back to the overview, and to the area's list of species
   * when there is an area: its panel opens again, as on a species' map it
   * has to be closed (its x) before the card under it can be.
   */
  function closeCard() {
    setSpecies(null)
    navigate(mapSearch({ ...keepArea, areaPanelOpen: true, ...view }), { replace: true })
  }

  // Changes the year range (null for all years) in place, keeping
  // everything else in the address and the entry's history state, so Back
  // and the x's work as before.
  function changeYears(next) {
    navigate(withYears(search, next), { replace: true, state: historyState() })
  }

  // Switches the reserve layer on or off in place, in the same way.
  function changeReservesShown(shown) {
    navigate(withReserves(search, shown), { replace: true, state: historyState() })
  }

  // Switches the Native Land territory layer on or off in place, in the same
  // way.
  function changeTerritoriesShown(shown) {
    navigate(withTerritories(search, shown), { replace: true, state: historyState() })
  }

  // Turns the territory layer off after a failed load, from the address as
  // it is when the failure arrives (the visitor may have moved on while it
  // loaded), so nothing else they did is undone. Set again on every render.
  const turnTerritoriesOff = useRef(() => {})
  turnTerritoriesOff.current = () => {
    if (readTerritoriesShown(search)) {
      changeTerritoriesShown(false)
    }
  }

  // Opens the Indigenous data page (the panels' reminder links to it), as a
  // new address entry, so Back returns to the map as it was.
  function openIndigenousPage() {
    navigate(INDIGENOUS_PAGE_SEARCH)
  }

  // Opens the panel of a clicked hexagon, keeping the species map if one is
  // open, and the area (its panel goes on top of the area panel): a new
  // address entry for the first click, marked as added by a click; the same
  // entry replaced, with its mark kept, while a hexagon's panel is already
  // open (see the top of this component).
  function openCell(cell) {
    if (cell === addressCell) {
      return
    }
    const target = mapSearch({
      species: addressKey, rank: addressRank, rankList: addressRankList, cell,
      cellList: keptListChoices(addressCellList), ...keepArea, ...view,
    })
    if (addressCell) {
      navigate(target, { replace: true, state: historyState() })
    } else {
      navigate(target, { state: PANEL_FROM_CLICK })
    }
  }

  // Closes the hexagon panel: like Back when a click in this visit added its
  // entry, else in place. Either way what was under it shows again: the area
  // panel, the overview, or the species card on a species map.
  function closeCell() {
    if (historyState()?.panelFromClick) {
      goBack()
    } else {
      navigate(mapSearch({ species: addressKey, rank: addressRank, rankList: addressRankList, ...keepArea, ...view }),
        { replace: true })
    }
  }

  /**
   * Moves to the area made of shapes (at the hexagon size picked, res, or
   * Auto, res null; no shapes for no area) as a new address entry, so the
   * browser's back button undoes it, keeping a single species' map (its
   * species), a rank map's rank, the area list's order and statuses and the
   * map's view settings (years, the reserve layer's switch), and closing an
   * open hexagon panel. navigate records the area's place in the history
   * (see withAreaHistory in route.js), so "Clear area" can still take the
   * whole area out of it.
   */
  function moveToShapes(shapes, res) {
    navigate(mapSearch({
      species: addressKey, rank: addressRank, rankList: addressRankList, area: shapes.length ? { shapes, res } : null,
      areaList: keptListChoices(addressAreaList), ...view,
    }))
  }

  // What is wrong with the area's shapes at its size, or null: at the size
  // picked (res, with a hint about another size), or at Auto (res null, the
  // message of autoSize when no size works). The map's zoom plays no part.
  function sizeProblem(shapes, res) {
    return res === null ? sizedArea(shapes, null).problem ?? null : pickedSizeProblem(shapes, res)
  }

  /**
   * Puts new shapes (a box or a polygon drawn, or every polygon of one
   * paste) in place of the whole area, as one new entry the back button
   * undoes, at Auto: a size picked for the old area is not kept, and Back
   * brings the old area back with its own size. Shapes the API would
   * refuse (too small, too big, too many points) leave the area as it was,
   * and the reason is returned in the API's words; null when they took the
   * area's place. The same area again, at Auto, adds no entry.
   */
  function replaceArea(shapes) {
    const res = null
    const problem = areaTextProblem(writeAreaText(shapes)) ?? sizeProblem(shapes, res)
    if (problem) {
      return problem
    }
    setAreaMessage(null)
    // Drawing the area that is already there changes nothing, so no entry
    // is added for it.
    if (!keptArea || keptArea.res !== res || writeAreaText(keptArea.shapes) !== writeAreaText(shapes)) {
      moveToShapes(shapes, res)
    }
    return null
  }

  // Puts a box drawn on the map in place of the area (see replaceArea); a
  // box refused leaves the area as it was, and the panel says why.
  function drawArea(box) {
    setAreaMessage(replaceArea([boxShapeOf(box)]))
  }

  /**
   * Puts a finished polygon drawn on the map (ring, its [lng, lat] points,
   * already rounded) in place of the area as one shape (see replaceArea).
   * Only a closed polygon gets here: one cancelled while drawn never does,
   * so the area stays as it was. Returns null, or why it was refused, which
   * the panel shows while the polygon is still being drawn, so it can be
   * fixed (the area stays as it was meanwhile).
   */
  function addPolygon(ring) {
    return replaceArea([{ ring, isBox: false, box: null }])
  }

  /**
   * Puts the shapes of a text pasted in the panel's Paste tab (WKT or
   * GeoJSON, see areaPaste.js) in place of the area, all at once as one new
   * entry, so the back button brings the area before the paste back; a
   * MULTIPOLYGON or a FeatureCollection gives several shapes. The map then
   * moves so that all of them are in view (fitMapTo). Returns null,
   * or why nothing was put in its place (shown under the text box).
   */
  function pasteArea(text) {
    const { shapes, problem } = addPastedShapes(text, [], null)
    const refused = problem ?? replaceArea(shapes)
    if (!refused) {
      // The map moves to the pasted shapes, which may be anywhere.
      fitMapTo(shapes)
    }
    return refused
  }

  // Changes the area's hexagon size (the panel's "Hexagon size"): res a size
  // picked, or null for Auto, as a new entry the back button undoes. A size
  // at which the shapes do not pass is refused, and the panel says why.
  function changeAreaSize(res) {
    if (!keptArea || res === keptArea.res) {
      return
    }
    const problem = sizeProblem(keptArea.shapes, res)
    setAreaMessage(problem)
    if (!problem) {
      moveToShapes(keptArea.shapes, res)
    }
  }

  // Removes one shape (its place in the list, from the panel's x) as a new
  // entry the back button undoes.
  // Removing a shape never makes an area the API would refuse at a size
  // picked; at Auto the size is chosen again.
  function removeShape(index) {
    if (!keptArea) {
      return
    }
    setAreaMessage(null)
    moveToShapes(keptArea.shapes.filter((_, place) => place !== index), keptArea.res)
  }

  // How many entries the area panel's "Previous area" goes back (see
  // areaBackSteps in route.js), or null when there is no earlier area that
  // is not empty to go back to, which greys the button out.
  const areaBack = shownArea ? areaBackSteps(historyState(), addressKey) : null

  /**
   * The area panel's "Previous area": goes back in the history to the
   * earlier area as it was before the last change (the shape drawn, pasted
   * or removed, or the size picked), as the browser's back button would, so
   * Forward brings the change back. That entry keeps its own view settings
   * (reserves=off, the years) as they were. Only offered when there is
   * such an area (areaBack is not null). Once there, the map moves to show
   * the area it brought back, as after a paste (see backFrom).
   */
  function goBackArea() {
    setAreaMessage(null)
    backFrom.current = search
    navigateTo(null, { back: areaBack })
  }

  // Removes the area ("Clear area") from the address and from the history
  // (see clearAreaMove in route.js): no earlier entry still holds it, so
  // closing a hexagon's panel or pressing Back afterwards never brings it
  // back. A hexagon's panel open on top of the area stays open.
  function clearArea() {
    setAreaMessage(null)
    // The map's view settings (years, the reserve layer's switch) stay,
    // as on every other move.
    const target = mapSearch({
      species: addressKey, rank: addressRank, rankList: addressRankList, cell: addressCell,
      cellList: addressCellList, ...view,
    })
    const move = clearAreaMove(target, historyState())
    navigateTo(move.search, { back: move.back, replace: move.replace, state: move.state })
  }

  /**
   * Closes the area panel (its x) or opens it again (the map's "Show
   * area"), keeping the area on the map, and the species' map, rank or
   * hexagon panel under it, in place of the current entry.
   */
  function setAreaPanelOpen(open) {
    navigate(mapSearch({
      species: addressKey, rank: addressRank, rankList: addressRankList, cell: addressCell,
      cellList: addressCellList, ...keepArea, areaPanelOpen: open, ...view,
    }), { replace: true, state: historyState() })
  }

  /**
   * Changes the options of the area panel's list (name filter, order, BC
   * statuses, page), in place of the current entry, keeping the species'
   * map or rank it is on.
   */
  function changeAreaList(list) {
    navigate(mapSearch({
      species: addressKey, rank: addressRank, rankList: addressRankList, ...keepArea, areaList: list, ...view,
    }), { replace: true, state: historyState() })
  }

  // The addresses the links in the panels and cards lead to. Each link's
  // href and its plain click both come from the same function below, so a
  // link opened in a new tab (or copied) shows exactly what a plain click
  // shows: the area, the year range, the reserve layer's switch and the
  // list choices a plain click keeps.

  /**
   * The address a species opened from a list (a hexagon's, the area's or a
   * rank card's) leads to: its card and map, keeping the area and the map's
   * view settings.
   */
  function speciesSearch(key) {
    return mapSearch({ species: key, ...keepArea, ...view })
  }

  /**
   * The address "Show all species in this hexagon" leads to: the open
   * hexagon's panel on the overview, with the list's order and statuses
   * kept, and the area and the map's view settings.
   */
  function showAllSpeciesSearch() {
    return mapSearch({ cell: addressCell, cellList: keptListChoices(addressCellList), ...keepArea, ...view })
  }

  /**
   * Whether opening rankRef would only move the map to it again: it is the
   * rank already shown, with no hexagon's panel open (see openRank).
   */
  function rankShownAlready(rankRef) {
    return rankKey(rankRef) === addressRankKey && !addressCell
  }

  /**
   * The address opening a rank (rankRef) leads to: its rank page, with the
   * rank list's order and statuses kept, and the area and the map's view
   * settings; for the rank already shown, the address as it is now, since
   * the page stays where it is.
   */
  function rankSearch(rankRef) {
    if (rankShownAlready(rankRef)) {
      return search
    }
    return mapSearch({ rank: rankRef, rankList: keptListChoices(addressRankList), ...keepArea, ...view })
  }

  /**
   * The address "Show all species in this area" leads to, from the area
   * panel on a single species' map: the area's list of every species, with
   * the same area, its list options and the map's view settings (years, the
   * reserve layer's switch), without the species.
   */
  function areaSpeciesListSearch() {
    return mapSearch({ ...keepArea, ...view })
  }

  /**
   * "Show all species in this area": closes the species and shows the
   * area's list of every species, as a new address entry, so Back returns
   * to the species in the area.
   */
  function showAllAreaSpecies() {
    setSpecies(null)
    navigate(areaSpeciesListSearch())
  }

  // Switches from a species map's hexagon panel to every species in the same
  // hexagon on the overview, as a new address entry, so Back returns to the
  // species panel. It is not marked as a click's entry: the x on the
  // overview's panel then closes it in place rather than going back to the
  // species panel.
  function showAllSpecies() {
    navigate(showAllSpeciesSearch())
  }

  // Changes the options of the rank card's species list, or of the hexagon
  // panel's, in place (see the top of this component).
  function changeRankList(list) {
    navigate(mapSearch({
      rank: addressRank, rankList: list, cell: addressCell, cellList: addressCellList, ...keepArea, ...view,
    }), { replace: true, state: historyState() })
  }
  function changeCellList(list) {
    navigate(mapSearch({
      species: addressKey, rank: addressRank, rankList: addressRankList, cell: addressCell, cellList: list,
      ...keepArea, ...view,
    }), { replace: true, state: historyState() })
  }

  // Opens a species picked from a hexagon's list or a rank card (from, the
  // rank, or null for a hexagon's list): its card and map, as a new address
  // entry, so Back returns to the list or the card.
  function openSpeciesFrom(key, from = null, fromArea = false) {
    picks.current += 1
    setSpecies({ key, name: null, id: picks.current })
    setOpenedFrom({ key, rank: from, area: fromArea })
    navigate(speciesSearch(key))
  }

  // Opens a rank's page (see the top of this component), as a new address
  // entry that remembers the address it came from; for the rank already
  // shown, only moves the map to it again.
  function openRank(rankRef) {
    if (rankShownAlready(rankRef)) {
      picks.current += 1
      const id = picks.current
      setRankOpen((open) => ({ ...open, id }))
      return
    }
    navigate(rankSearch(rankRef), { state: { rankOpenedFrom: search } })
  }

  // Closes the rank, back to all species (see the top of this component).
  function closeRank() {
    const from = historyState()?.rankOpenedFrom
    if (from !== undefined && isPlainMap(from) && !addressCell && !keptArea) {
      goBack()
    } else {
      navigate(mapSearch({ cell: addressCell, cellList: addressCellList, ...keepArea, ...view }), { replace: true })
    }
  }

  // Keeps the scientific name of a species opened from the address, for the
  // map legend, once its card arrives.
  function cardLoaded(card) {
    setSpecies((open) => (open && !open.name && open.key === card.requested_key
      ? { ...open, name: card.name.col_name }
      : open))
  }

  const overview = {
    rows: overviewRows,
    loading: !overviewError && Object.keys(overviewRows).length === 0,
    error: overviewError,
  }
  // The years the filter allows: those of the whole dataset, once
  // /api/meta has arrived.
  const yearBounds = meta ? { firstYear: meta.first_year, lastYear: meta.last_year } : null

  // The map with its controls fills the window above the footer, so the
  // footer never covers the legend, the controls or the map credits.
  return (
    <div className="app-layout">
      <div className="map-area">
        <HexMap
          overview={overview}
          species={species}
          years={years}
          yearBounds={yearBounds}
          onYearsChange={changeYears}
          selectedCell={addressCell}
          onCellClick={openCell}
          rank={species ? null : rankOpen}
          rankId={species ? null : rankKey(rankOpen)}
          onCloseRank={closeRank}
          selectedArea={mapArea}
          onAreaDrawn={drawArea}
          onAreaPasted={pasteArea}
          onAreaPolygon={addPolygon}
          onAreaSizeChange={changeAreaSize}
          onRemoveShape={removeShape}
          onAreaBack={areaBack === null ? null : goBackArea}
          fitArea={areaFit}
          areaMessage={areaMessage}
          onDismissAreaMessage={() => setAreaMessage(null)}
          onClearArea={shownArea ? clearArea : null}
          onShowArea={shownArea && !areaPanelOpen && !addressCell ? () => setAreaPanelOpen(true) : null}
          reserves={reserves}
          reservesShown={reservesShown}
          onReservesShownChange={changeReservesShown}
          territories={territories}
          territoriesShown={territoriesShown}
          territoriesLoading={territoriesLoading}
          territoriesMessage={territoriesMessage}
          onTerritoriesShownChange={changeTerritoriesShown}
        />

        <div className="top-right-controls">
          <SearchBox onSelect={pickSpecies} onSelectRank={openRank} />
          {addressCell && (
            <HexagonPanel
              key={addressCell}
              cell={addressCell}
              years={years}
              species={species}
              rank={species ? null : rankOpen}
              list={addressCellList}
              onListChange={changeCellList}
              onClose={closeCell}
              onOpenSpecies={(key) => openSpeciesFrom(key)}
              speciesHref={speciesSearch}
              onShowAllSpecies={showAllSpecies}
              showAllHref={showAllSpeciesSearch()}
              onOpenIndigenousPage={openIndigenousPage}
            />
          )}
          {/* The area panel stays loaded under a hexagon's panel, so closing
              that one shows it again at once. */}
          {shownArea && areaPanelOpen && (
            <div className="card-holder area-holder" hidden={Boolean(addressCell)}>
              <AreaPanel
                key={areaText}
                area={shownArea}
                cellCount={areaCells.length}
                years={years}
                species={species}
                onShowAllSpecies={species ? showAllAreaSpecies : null}
                showAllHref={species ? areaSpeciesListSearch() : null}
                rank={species ? null : rankOpen}
                list={addressAreaList}
                onListChange={changeAreaList}
                onClose={() => setAreaPanelOpen(false)}
                onOpenSpecies={(key) => openSpeciesFrom(key, null, true)}
                speciesHref={speciesSearch}
                onOpenIndigenousPage={openIndigenousPage}
              />
            </div>
          )}
          {species && !addressCell && openedFrom?.key === species.key && (
            <button type="button" className="text-button panel-back" onClick={goBack}>
              {openedFrom.rank
                ? <>Back to {openedFrom.rank.rank} <RankName rank={openedFrom.rank.rank} name={openedFrom.rank.name} /></>
                : <>Back to this {openedFrom.area ? 'area' : 'hexagon'}&apos;s species</>}
            </button>
          )}
          {!species && rankOpen && (
            <div className="card-holder" hidden={panelOpen}>
              <RankCard
                rankRef={rankOpen}
                years={years}
                list={addressRankList}
                onListChange={changeRankList}
                onClose={closeRank}
                onOpenSpecies={(key) => openSpeciesFrom(key, rankOpen)}
                speciesHref={speciesSearch}
                onOpenRank={openRank}
                rankHref={rankSearch}
              />
            </div>
          )}
          {/* The area panel, when open, covers the species card as it does a
              rank card; its x shows the card again. */}
          {species && (
            <div className="card-holder" hidden={panelOpen}>
              <SpeciesCard
                requestedKey={species.key}
                years={years}
                meta={meta}
                onClose={closeCard}
                onLoaded={cardLoaded}
                onOpenDatasets={(key) => navigate(speciesDatasetsSearch(key))}
                onOpenRank={openRank}
                rankHref={rankSearch}
              />
            </div>
          )}
        </div>
      </div>
      <SiteFooter />
    </div>
  )
}
