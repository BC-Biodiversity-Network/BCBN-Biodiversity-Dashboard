"""
What it does: Writes the table of DataONE datasets the site shows, in
  the form of the Lunaris table, with copy groups, and a second table
  of the DataONE records that are copies of a Lunaris dataset.
When to run: With a new DataONE harvest, step D9 (how often is not
  decided yet), after D8d and after the Lunaris export (L9). Then, every
  month, the DataONE link step D10: it must follow every GBIF update,
  because the species it links to come from species_card_gbif.parquet.
  DataONE has no link script of its own; D10 runs the Lunaris L11a and
  L11c scripts on this table (from backend/):
    ../.venv/bin/python pipeline/lunaris/match_dataset_species.py
      --datasets data/dataone/export/dataone_datasets.parquet
      --out data/dataone/export/dataone_dataset_species_matches.parquet
      --report-dir <a folder without sample30.csv>
    ../.venv/bin/python pipeline/lunaris/export_dataset_species_links.py
      --matches data/dataone/export/dataone_dataset_species_matches.parquet
      --datasets data/dataone/export/dataone_datasets.parquet
      --out data/dataone/export/dataone_dataset_species_links.parquet
  (each command on one line; from the top of
  exploration/dataone/report_dataone_species_links.py).
Where it runs: the Mac.
Input:
  - data/dataone/filter3/filter3_final.parquet. Written by
    build_filter3_final.py (D8d).
  - data/dataone/filter2_results/filter2_union.parquet and the filter 2
    run folders' merged CSVs (with the cut reruns), for the organisms.
    Written by build_filter2_union.py (D7c) and merge_results.py (L3c).
  - filter2_hand_decisions.csv and dataone_repository_names.csv next to
    this script. Hand-kept, in git.
  - In data/dataone/harvest_2026_11_18/: the versions file (D2),
    dataone_lunaris_match.parquet (D6), dataone_multibox_groups.parquet
    (D4), originals_boxes.parquet and originals/ (D3).
  - pass1/ of data/dataone/filter3_runs/
    dataone_needs_llm_qwen3.6-35b-a3b_nofa (D8c), for the place names.
  - data/lunaris_export/lunaris_datasets.parquet. Written by
    export_lunaris_datasets.py (L9).
  - --bc-boundary (default frontend/src/geo/bc_boundary_gbif.wkt).
Output: in data/dataone/export/ (stops if a file exists, unless
  --replace).
  - dataone_datasets.parquet: one row per shown DataONE dataset. Read by
    the D10 link step, pipeline/build_api_datasets.py and
    dataone_node_list.py.
  - dataone_lunaris_copies.parquet: the DataONE copies of Lunaris
    datasets. Read by pipeline/build_api_datasets.py.
Rules:
  1. Starts from filter 3's records in bc_data or pending; drops a
     record with a filter 2 hand "no".
  2. A record matched to Lunaris by DOI or UUID, or with no DOI but the
     same title and abstract as a Lunaris copy, goes to the copies
     table, not the shown table.
  3. Copy groups inside DataONE (copy_groups.py): same DOI, or same
     title and abstract with the weak-text safeguard; one row per group,
     for the shown record.
  4. Text is cleaned by markup_clean.py (and repaired by
     text_repair.py); the harvested text is kept in *_harvested columns.
  5. Links by source_links.py; licences by dataone_licences.py.
  6. A multi-box record lists only the boxes and points that touch BC.
  7. Stops if a record has no latest version, a file names a record or
     repository twice, a Lunaris-route record has no DOI or UUID match,
     a repository has no readable name, or the row count is not the
     number of groups.
  8. The harvest folder harvest_2026_11_18 and the run folder
     dataone_needs_llm_qwen3.6-35b-a3b_nofa are written into the code: a
     new harvest needs these changed.
Details: below.

Writes the DataONE datasets table for the website, with copy groups, in
the form of the Lunaris table (backend/data/lunaris_export/lunaris_datasets.parquet,
made by pipeline/lunaris/export_lunaris_datasets.py), so the API and the
Datasets page can later read both tables the same way. It does not touch
the API or the front end. It reads only files already on this machine,
sends no request, and writes two files under data/dataone/export/:

  dataone_datasets.parquet        one row per DataONE dataset shown
  dataone_lunaris_copies.parquet  the DataONE records that are copies of a
                                  Lunaris dataset; they get no row of their
                                  own, so a later step can list them under
                                  the Lunaris record as other copies

The steps, in order (Lucia's task of 2026-11-30); the script prints how
many records are left after each:
  1. The final records: filter 3's records in bc_data or pending
     (data/dataone/filter3/filter3_final.parquet).
  2. Filter 2 hand decisions: a record with a filter 2 hand decision "no"
     in filter2_hand_decisions.csv is dropped (the SARS-CoV-2 Omicron
     record sha256:fe7dbd96..., added 2026-11-30).
  3. Lunaris copies: records matched to Lunaris by DOI or UUID
     (dataone_lunaris_match.parquet, the matches the filter 2 reuse rule
     used), and records with no DOI whose title and abstract equal a
     Lunaris copy's (copy_groups.text_key, with the same safeguard as in
     step 4). They go to the Lunaris-copies table.
  4. Copy groups inside DataONE (copy_groups.py): same DOI, or same title
     and abstract (with the safeguard), merged; one row per group, for the
     shown record (copy_groups.shown_order); the others are its
     other_copies.

The columns
  The Lunaris columns, in the Lunaris order (see export_lunaris_datasets.py),
  filled from DataONE as follows:
  id                   the DataONE record id
  title, abstract, subjects, creators, places
                       for the page: title, abstract, keywords, origin
                       (the authors), and the place names (namedLocation,
                       then placeKey, then site, each value once; site
                       values that are only boilerplate, as in the filter
                       3 prompt, left out), cleaned by markup_clean.py:
                       HTML entities decoded, broken accents repaired
                       (text_repair.py), then HTML tags, a language tag at
                       the end ("@en"), escaped quotes and Markdown taken
                       out. A record the repair cannot fully fix is not
                       repaired at all, but its markup is still cleaned.
                       In the title and each keyword, line breaks and runs
                       of spaces become one space and the ends are trimmed,
                       as the Lunaris export does (Lucia, 2026-11-30: 19
                       titles and 87 keywords in 68 records on the
                       2026-11-18 harvest); title_harvested and
                       subjects_harvested keep the text as it was.
                       A keyword of several terms joined by "|" with no
                       space ("BIOMASS|QUADRAT SAMPLING FRAME|FIELD
                       INVESTIGATION", 35 ORNL DAAC records) is split into
                       its terms, each trimmed, empty ones dropped, and in
                       such a record each keyword kept once (Lucia,
                       2026-11-30); a "|" with a space next to it is part of
                       the keyword ("intertidal zone | flore côtière").
                       A keyword with no letter or digit (only punctuation,
                       such as a lone "|") is left out of subjects (Lucia,
                       2026-11-30; none on the 2026-11-18 harvest);
                       subjects_harvested keeps every keyword
  publisher            empty: DataONE's index has no publisher field
  issued               pubDate's day (YYYY-MM-DD) when there is one, else ""
                       (never dateUploaded or dateModified)
  source, source_name  the member repository (datasource without
                       "urn:node:") and its readable name
                       (dataone_repository_names.csv)
  link, link_type      by source_links.record_link (Lucia's rules of
                       2026-11-30): https://doi.org/<DOI> ("doi") for a DOI in
                       the id or seriesId, or for a tDAR id that writes its
                       DOI with ":" (the link only; the copy groups never
                       use it); else a web page at the original source
                       picked from webUrl, seriesId and id, exactly as stored
                       ("url", as for Lunaris); else the DataONE page
                       https://search.dataone.org/view/<id> ("dataone_page").
                       The links in other_copies follow the same rules
  licences             the licence values as harvested, as {name, uri}: a
                       licenseUrl value as uri, any other value as name;
                       values that are only a placeholder (copyright,
                       restricted, ...) are left out (dataone_licences.py).
                       A value given both as a name and as a licenseUrl
                       (1,089 records on 2026-11-30, nearly all licenseName
                       and licenseUrl) is kept once (Lucia, 2026-11-30): as
                       uri when it is a web address the page links (http or
                       https), else as name, where the page shows its full
                       text; every other value is kept as it is.
                       licences_harvested keeps every value
  final_class, frontend_group   from filter 3, for the shown record
  location_type, location_source, boxes, points, looked_up_places, the
  box_ flags, box_shared_by, mappable
                       as Lunaris, with these DataONE rules: a box whose
                       four numbers make one point is a point; a record
                       with several boxes lists only the boxes and points
                       that touch BC (the others are counted and their
                       extent kept, see below), as the filter 3 prompt did
                       (decided 2026-11-23); box_shared_by counts records of
                       the same repository in the whole harvest
  organisms_4b, organisms_35b, organism_level_4b, organism_level_35b,
  organisms, organism_level
                       DataONE filter 2's answers (the rerun's answer for
                       a prompt that was cut), empty when the model failed
  copy_count, other_copies   as Lunaris ({id, source, source_name, link})
  New columns:
  catalogue            "DataONE"
  title_harvested, abstract_harvested, subjects_harvested,
  creators_harvested, places_harvested
                       the same text exactly as harvested (places: every
                       namedLocation, placeKey and site value, each once)
  text_repaired        True when the page text was repaired by us
  markup_cleaned       True when markup_clean.py changed the page text
                       (entities, tags, a language tag, escaped quotes,
                       Markdown, non-breaking spaces or extra line breaks);
                       for counting only, not for the page
  added_to_dataone     for a Dryad record with no pubDate that is a first
                       version (obsoletes nothing) uploaded on or after
                       2020-07-01: dateUploaded's day, the day it was added
                       to DataONE (not a publication date); else ""
  licences_harvested   every licence value, {field, value}, as harvested
  licence_class, licence_rule   the class and rule of dataone_licences.py;
                       placeholder-only records are "none"
  access_restricted, access_restricted_source
                       True and "our_reading" when a licenseDescription
                       value says the data are not public or must be
                       requested (never for an "unsure" record)
  boxes_total          how many different boxes and points the record has
  boxes_not_listed, boxes_not_listed_extent
                       for a record with several boxes, how many do not
                       touch BC and the smallest box around all their
                       numbers as recorded (null when none)
  boxes_unreadable     boxes of the original document with an edge missing
  copy_rule            what joined the group: doi, title_abstract,
                       doi+title_abstract, or "" for a record alone

Run, from backend/:
    ../.venv/bin/python pipeline/dataone/export_dataone_datasets.py
"""

import argparse
import os
import re
import sys

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris"))
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris", "llm"))
import copy_groups as cg  # noqa: E402
import dataone_licences as lic  # noqa: E402
import export_lunaris_datasets as lunaris_export  # noqa: E402
import markup_clean  # noqa: E402
import source_links  # noqa: E402
from bc_filter_rules import load_bc_shape  # noqa: E402
from build_filter2_union import HAND_CSV, RERUN_DIRS, RUN_DIRS, find_trial, read_hand_decisions  # noqa: E402
from classify_multibox_records import BOXES, HARVEST, VERSIONS  # noqa: E402
from filter3_records import read_geo_records  # noqa: E402
from geo_record_text import distinct_boxes, field_values, touches_bc  # noqa: E402

FINAL = os.path.join(BACKEND, "data", "dataone", "filter3", "filter3_final.parquet")
UNION = os.path.join(BACKEND, "data", "dataone", "filter2_results", "filter2_union.parquet")
MATCH = os.path.join(HARVEST, "dataone_lunaris_match.parquet")
MULTIBOX = os.path.join(HARVEST, "dataone_multibox_groups.parquet")
ORIGINALS = os.path.join(HARVEST, "originals")
FILTER3_RUN = os.path.join(BACKEND, "data", "dataone", "filter3_runs", "dataone_needs_llm_qwen3.6-35b-a3b_nofa")
LUNARIS = os.path.join(BACKEND, "data", "lunaris_export", "lunaris_datasets.parquet")
NAMES_CSV = os.path.join(HERE, "dataone_repository_names.csv")
BC_BOUNDARY = os.path.join(BACKEND, "..", "frontend", "src", "geo", "bc_boundary_gbif.wkt")
OUT_DIR = os.path.join(BACKEND, "data", "dataone", "export")
OUT = os.path.join(OUT_DIR, "dataone_datasets.parquet")
OUT_COPIES = os.path.join(OUT_DIR, "dataone_lunaris_copies.parquet")

SHOWN = ["bc_data", "pending"]
GROUPS = ["bc_data", "pending", "dropped"]
CATALOGUE = "DataONE"
NODE_PREFIX = "urn:node:"
# Lunaris routes of filter 3: records that took the Lunaris answer.
LUNARIS_ROUTES = {"lunaris", "lunaris_either_yes"}
STRONG_MATCH = {"doi", "uuid"}
# Dryad's records were loaded into DataONE in two big batches (2019-09 and
# 2020-06), so an upload date before this day says when the batch ran, not
# when the dataset was added (check_dryad_accents_dates.py, 2026-11-27).
DRYAD = "DRYAD"
DRYAD_BULK_LOAD_END = "2020-07-01"

# webUrl is read only for the links (source_links.py), never for the copy groups.
HARVEST_COLUMNS = ["id", "seriesId", "title", "abstract", "keywords", "origin", "pubDate", "dateUploaded",
                   "obsoletes", "namedLocation", "placeKey", "site", "webUrl", *lic.INDEX_FIELDS, "version_status"]

HARVESTED_LICENCE = pa.struct([("field", pa.string()), ("value", pa.string())])
NEW_FIELDS = [
    ("catalogue", pa.string()),
    ("title_harvested", pa.string()), ("abstract_harvested", pa.string()),
    ("subjects_harvested", pa.list_(pa.string())), ("creators_harvested", pa.list_(pa.string())),
    ("places_harvested", pa.list_(pa.string())), ("text_repaired", pa.bool_()), ("markup_cleaned", pa.bool_()),
    ("added_to_dataone", pa.string()),
    ("licences_harvested", pa.list_(HARVESTED_LICENCE)), ("licence_class", pa.string()),
    ("licence_rule", pa.string()), ("access_restricted", pa.bool_()), ("access_restricted_source", pa.string()),
    ("boxes_total", pa.int64()), ("boxes_not_listed", pa.int64()),
    ("boxes_not_listed_extent", lunaris_export.BOX), ("boxes_unreadable", pa.int64()),
    ("copy_rule", pa.string()),
]
SCHEMA = pa.schema(list(lunaris_export.SCHEMA) + [pa.field(name, kind) for name, kind in NEW_FIELDS])
COPIES_SCHEMA = pa.schema([
    ("lunaris_id", pa.string()), ("lunaris_matched_id", pa.string()), ("lunaris_on_site", pa.string()),
    ("dataone_id", pa.string()), ("dataone_link", pa.string()), ("matched_by", pa.string()),
    ("matched_through", pa.string()), ("source", pa.string()), ("source_name", pa.string()),
    ("frontend_group", pa.string()), ("title", pa.string()),
])


# --- Small helpers ---------------------------------------------------------------

def dataone_page(record_id):
    """Return a record's DataONE page: https://search.dataone.org/view/ and the URL-encoded id."""
    return source_links.dataone_page(record_id)


def link_of(record):
    """
    Return (link, link_type) for one record of the prepared table (a dict
    with record_id, datasource, doi, seriesId and webUrl), by
    source_links.record_link: a DOI link, a page at the original source, or
    the DataONE page.
    """
    link, link_type, _rule = source_links.record_link(
        {"id": record["record_id"], "datasource": record["datasource"], "doi": record["doi"],
         "seriesId": record["seriesId"], "webUrl": record["webUrl"]})
    return link, link_type


def day_of(value):
    """Return the day part (YYYY-MM-DD) of a harvested date text, or '' when there is none."""
    return value[:10] if isinstance(value, str) and value.strip() else ""


def present(value):
    """Return True if a harvested value is there: not None, not NaN, not empty text."""
    if value is None or (isinstance(value, float) and value != value):
        return False
    return not isinstance(value, str) or bool(value.strip())


def text_or_none(value):
    """Return a harvested text as text, or None when it is missing."""
    return value if isinstance(value, str) else None


def place_values(row, drop_boilerplate):
    """
    Return a record's place names: namedLocation, then placeKey, then site
    values, each value once, in that order; with drop_boilerplate, site
    values that are only boilerplate are left out (geo_record_text.field_values).
    """
    values = (field_values(row["namedLocation"]) + field_values(row["placeKey"])
              + field_values(row["site"], drop_boilerplate=drop_boilerplate))
    return list(dict.fromkeys(values))


# --- Reading ------------------------------------------------------------------------

def read_final(path=FINAL, versions=VERSIONS):
    """
    Return the final records (step 1): filter 3's records in bc_data or
    pending, with their latest harvested fields (HARVEST_COLUMNS). Stops if
    a record has no latest version or is listed twice.
    """
    final = pd.read_parquet(path, columns=["record_id", "datasource", "route", "final_class", "frontend_group"])
    final = final[final["frontend_group"].isin(SHOWN)].reset_index(drop=True)
    if final["record_id"].duplicated().any():
        raise SystemExit(f"ERROR: {path} holds a record twice")
    harvest = pq.read_table(versions, columns=HARVEST_COLUMNS,
                            filters=[("id", "in", final["record_id"].tolist())]).to_pandas()
    harvest = harvest[harvest["version_status"] == "latest"].drop_duplicates("id").set_index("id")
    missing = set(final["record_id"]) - set(harvest.index)
    if missing:
        raise SystemExit(f"ERROR: {len(missing)} records have no latest version, for example {sorted(missing)[0]}")
    return final.join(harvest.drop(columns="version_status"), on="record_id")


def read_match(ids, path=MATCH):
    """
    Return {record id: (Lunaris ids, how)} for the given records that match
    Lunaris by DOI or UUID: the Lunaris ids of those matches, and "doi" if
    any of them is a DOI match, else "uuid".
    """
    match = pd.read_parquet(path, columns=["id", "lunaris_ids", "lunaris_match_by"], filters=[("id", "in", list(ids))])
    found = {}
    for record_id, lunaris_ids, ways in zip(match["id"], match["lunaris_ids"], match["lunaris_match_by"]):
        strong = [(i, set(w.split("+"))) for i, w in zip(lunaris_ids, ways) if set(w.split("+")) & STRONG_MATCH]
        if strong:
            how = "doi" if any("doi" in w for _i, w in strong) else "uuid"
            found[record_id] = (sorted({i for i, _w in strong}), how)
    return found


def read_lunaris_shown(path=LUNARIS):
    """Return {Lunaris record id: the id of the row the site shows for its copy group} from lunaris_datasets.parquet."""
    lunaris = pd.read_parquet(path, columns=["id", "other_copies"])
    shown_of = {}
    for shown_id, others in zip(lunaris["id"], lunaris["other_copies"]):
        shown_of[shown_id] = shown_id
        for other in others:
            shown_of.setdefault(other["id"], shown_id)
    return shown_of


def read_repository_names(path=NAMES_CSV):
    """Return {repository code: readable name} from dataone_repository_names.csv."""
    names = pd.read_csv(path, dtype=str, keep_default_na=False)
    if names["source"].duplicated().any():
        raise SystemExit(f"ERROR: {path} names a repository twice")
    return dict(zip(names["source"], names["name"]))


def read_organisms(ids, union_path=UNION):
    """
    Return {model: {record id: (organisms list, organism_level)}} from the
    DataONE filter 2 runs, for the given records: the full run's answer,
    or the rerun's for a record whose cut prompt was run again; nothing for
    a record the model failed on (failure_<model> not empty in the union).
    """
    union = pd.read_parquet(union_path, columns=["id", "failure_4b", "rerun_4b", "failure_35b", "rerun_35b"],
                            filters=[("id", "in", list(ids))]).set_index("id")
    found = {}
    for model in ("4b", "35b"):
        answers = {}
        for folder, rerun in ((RUN_DIRS[model], False), (RERUN_DIRS[model], True)):
            path, _run = find_trial(folder)
            trial = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig",
                                usecols=["record_id", "organisms", "organism_level", "model_error"])
            wanted = union[(union[f"failure_{model}"] == "") & (union[f"rerun_{model}"] == rerun)].index
            trial = trial[trial["record_id"].isin(set(wanted)) & (trial["model_error"] == "")]
            for record_id, organisms, level in zip(trial["record_id"], trial["organisms"], trial["organism_level"]):
                answers[record_id] = (lunaris_export.organism_list(organisms), level)
        found[model] = answers
    return found


def read_box_counts(path=VERSIONS, boxes_path=BOXES, multibox_path=MULTIBOX):
    """
    Return {(repository, w, e, s, n): number of records} over every latest
    record of the harvest: for each repository and exact box, how many
    records have that box (a record with the same box twice counts once).
    A multi-box record's boxes come from its original document, as in
    filter3_records.read_multibox; any other record's from the index.
    """
    index = pq.read_table(path, columns=["id", "datasource", "westBoundCoord", "eastBoundCoord", "southBoundCoord",
                                          "northBoundCoord", "version_status"]).to_pandas()
    index = index[index["version_status"] == "latest"].drop_duplicates("id")
    index["source"] = index["datasource"].str.replace(NODE_PREFIX, "", regex=False)
    multi = set(pd.read_parquet(multibox_path, columns=["id"])["id"])
    single = index[~index["id"].isin(multi)].rename(columns={"westBoundCoord": "w", "eastBoundCoord": "e",
                                                             "southBoundCoord": "s", "northBoundCoord": "n"})
    single = single.dropna(subset=["w", "e", "s", "n"])
    boxes = pd.read_parquet(boxes_path)
    boxes = boxes[boxes["id"].isin(multi) & boxes[["north", "south", "east", "west"]].notna().all(axis=1)
                  & (boxes["flag"].fillna("") == "")]
    boxes = boxes.rename(columns={"west": "w", "east": "e", "south": "s", "north": "n"})
    boxes["source"] = boxes["id"].map(index.set_index("id")["source"])
    both = pd.concat([single[["id", "source", "w", "e", "s", "n"]], boxes[["id", "source", "w", "e", "s", "n"]]])
    both = both.drop_duplicates(["id", "w", "e", "s", "n"])
    counts = both.groupby(["source", "w", "e", "s", "n"]).size()
    return {key: int(n) for key, n in counts.items()}


# --- Steps 2 to 4 ------------------------------------------------------------------------

def drop_hand_no(records, hand):
    """Step 2: return (records kept, records dropped): drop each record with a filter 2 hand decision "no"."""
    no = set(hand.loc[hand["kept"] == "no", "record_id"])
    dropped = records["record_id"].isin(no)
    return records[~dropped].reset_index(drop=True), records[dropped].reset_index(drop=True)


def lunaris_copies(records, match, shown_of):
    """
    Step 3: return (records kept, copies table rows). A record is a Lunaris
    copy when it matches Lunaris by DOI or UUID (match: read_match's
    answer), or when it has no DOI and its title and abstract equal a DOI
    or UUID copy's (text_key; a weak key also needs same_dataset_evidence).
    Stops if a record of a Lunaris route of filter 3 has no such match.
    records must be copy_groups.prepare()'s table. shown_of maps each
    Lunaris id to the id of the row the site shows for it.
    """
    routed = set(records.loc[records["route"].isin(LUNARIS_ROUTES), "record_id"])
    if routed - set(match):
        raise SystemExit(f"ERROR: {len(routed - set(match))} records of a Lunaris route have no DOI or UUID match")
    by_id = records.set_index("record_id", drop=False)
    rows = []
    for record_id in sorted(set(match) & set(records["record_id"])):
        ids, how = match[record_id]
        rows.append(copy_row(by_id.loc[record_id], ids, how, "", shown_of))
    strong = by_id.loc[[r["dataone_id"] for r in rows]]
    by_key = {}
    for record in strong[strong["text_key"] != ""].to_dict("records"):
        by_key.setdefault(record["text_key"], []).append(record)
    for record in records[~records["record_id"].isin(strong.index)].to_dict("records"):
        if record["dois"] or record["text_key"] not in by_key:
            continue
        equal = [c for c in by_key[record["text_key"]] if not record["weak"] or cg.same_dataset_evidence(record, c)]
        if not equal:
            continue
        through = min(equal, key=lambda c: c["record_id"])
        ids, _how = match[through["record_id"]]
        rows.append(copy_row(by_id.loc[record["record_id"]], ids, "title_abstract", through["record_id"], shown_of))
    copied = {r["dataone_id"] for r in rows}
    return records[~records["record_id"].isin(copied)].reset_index(drop=True), rows


def copy_row(record, lunaris_ids, how, through, shown_of):
    """
    Return one row of the Lunaris-copies table: the Lunaris row the site
    shows (lunaris_id; '' when the Lunaris record is not on the site), the
    Lunaris record matched, and the DataONE record with its DataONE page.
    """
    targets = sorted({shown_of[i] for i in lunaris_ids if i in shown_of})
    on_site = "not_on_site" if not targets else ("shown_copy" if targets[0] in lunaris_ids else "other_copy")
    if len(targets) > 1:
        on_site = "several_shown_datasets"
    return {"lunaris_id": targets[0] if targets else "", "lunaris_matched_id": "; ".join(lunaris_ids),
            "lunaris_on_site": on_site, "dataone_id": record["record_id"],
            "dataone_link": dataone_page(record["record_id"]), "matched_by": how, "matched_through": through,
            "source": record["datasource"], "source_name": None, "frontend_group": record["frontend_group"],
            "title": text_or_none(record["title"])}


def run_steps(final, hand, match, shown_of):
    """
    Run steps 2 to 4 on the final records (read_final's table) and return
    (counts, kept, copies, groups, how): the records left after each step,
    the records kept after step 3 (copy_groups.prepare()'s table), the
    Lunaris-copies rows, {record id: group id} and {group id: copy_rule}.
    """
    counts = [("1. final records (bc_data and pending)", len(final))]
    records, _dropped = drop_hand_no(final, hand)
    counts.append(("2. after the filter 2 hand decisions", len(records)))
    records, copies = lunaris_copies(cg.prepare(records), match, shown_of)
    counts.append(("3. after the Lunaris copies", len(records)))
    by_doi = cg.assign_groups(records, use_text=False)
    counts.append(("4a. after same-DOI groups (one per group)", len(set(by_doi.values()))))
    groups = cg.assign_groups(records)
    counts.append(("4b-c. after title-abstract groups, merged with 4a", len(set(groups.values()))))
    return counts, records, copies, groups, cg.how_grouped(records, groups)


def cleaned_grouping_changes(records):
    """
    Return (only_now, only_if_cleaned): the copy groups of two or more
    records that the grouping on the current (harvested) text makes but the
    grouping on cleaned text would not, and the other way round, each as a
    sorted list of sorted id lists. Cleaned text is the title, abstract and
    authors passed through markup_clean.clean_value one value at a time.
    Only reported: the export keeps grouping on the current text (copy_groups.py
    is not changed).
    """
    def clean(value):
        """Return one harvested value cleaned (a list value by item), None and NaN as they are."""
        if isinstance(value, str):
            return markup_clean.clean_value(value)[0]
        if value is None or (isinstance(value, float) and value != value):
            return value
        return [markup_clean.clean_value(str(v))[0] for v in value]

    cleaned = records.copy()
    for column in ("title", "abstract", "origin"):
        cleaned[column] = cleaned[column].map(clean)

    def partition(groups):
        """Return the groups of two or more records as a set of frozensets of ids."""
        found = {}
        for record_id, group in groups.items():
            found.setdefault(group, set()).add(record_id)
        return {frozenset(ids) for ids in found.values() if len(ids) > 1}

    now, if_cleaned = partition(cg.assign_groups(records)), partition(cg.assign_groups(cg.prepare(cleaned)))
    return sorted(sorted(g) for g in now - if_cleaned), sorted(sorted(g) for g in if_cleaned - now)


# --- One shown record ------------------------------------------------------------------

def repaired_text(row):
    """
    Return (page text, harvested text, repaired, could not fix, markup
    kinds) for one record: the texts are dicts of title, abstract,
    subjects, creators and places. The page text is the harvested text
    cleaned by markup_clean.clean_record: HTML entities decoded, broken
    accents repaired, then HTML tags, language tags, escaped quotes and
    Markdown taken out. When any value cannot be fully repaired, no value of
    the record is repaired (repaired False), but its markup is still
    cleaned. markup kinds is the set of markup_clean.KINDS that changed the
    page text (empty when nothing did).
    """
    harvested = {"title": text_or_none(row["title"]), "abstract": text_or_none(row["abstract"]),
                 "subjects": cg.as_list(row["keywords"]), "creators": cg.as_list(row["origin"]),
                 "places": place_values(row, drop_boilerplate=False)}
    page = dict(harvested, places=place_values(row, drop_boilerplate=True))
    cleaned, kinds, repaired, failed = markup_clean.clean_record(page)
    # Line breaks and runs of spaces in the title and the keywords become one
    # space, as in the Lunaris export.
    cleaned["title"] = single_spaced(cleaned["title"])
    cleaned["subjects"] = None if cleaned["subjects"] is None else [single_spaced(k) for k in cleaned["subjects"]]
    # Keywords joined by a bare "|" become separate keywords, and keywords
    # that are only punctuation say nothing on the page; the harvested list
    # keeps every keyword as it was.
    cleaned["subjects"] = keywords_with_words(split_joined_keywords(cleaned["subjects"]))
    return cleaned, harvested, repaired, failed, kinds


def single_spaced(text):
    """
    Return text with every run of white space (line breaks, tabs, repeated
    spaces, non-breaking spaces) made one space and the ends trimmed, as
    the Lunaris export writes titles; for example "Snow, \\n   Chionoecetes"
    gives "Snow, Chionoecetes". None stays None.
    """
    if text is None:
        return None
    # str.split() with no argument splits on any run of white space.
    return " ".join(text.split())


def is_joined_keyword(keyword):
    """
    Return True for a keyword of several terms joined by "|" with no space
    on either side of any "|" (as ORNL DAAC writes "BIOMASS|WEIGHING
    BALANCE|FIELD INVESTIGATION"). A "|" with a space next to it ("intertidal
    zone | flore côtière") is read as part of one keyword, so that keyword
    is not split.
    """
    return "|" in keyword and " |" not in keyword and "| " not in keyword


def split_joined_keywords(keywords):
    """
    Return the keywords with each joined keyword (is_joined_keyword) split
    into its terms. When a record has a joined keyword, every keyword is
    trimmed, empty ones ("||" gives one) are dropped, and each keyword is
    kept once, at its first place, since the split terms repeat a lot
    ("FIELD INVESTIGATION" in most of them). A record with no joined
    keyword is returned exactly as it was, repeats and all. None stays None.
    """
    if keywords is None or not any(is_joined_keyword(keyword) for keyword in keywords):
        return keywords
    terms = []
    for keyword in keywords:
        parts = keyword.split("|") if is_joined_keyword(keyword) else [keyword]
        for part in (part.strip() for part in parts):
            # Empty parts and terms already listed are left out.
            if part and part not in terms:
                terms.append(part)
    return terms


def keywords_with_words(keywords):
    """
    Return the keywords that have at least one letter or digit, in their
    order, leaving out any keyword that is only punctuation or spaces (such
    as a lone "|"). A keyword with words and punctuation, such as
    "intertidal zone | flore côtière", is kept as it is. None stays None.
    """
    if keywords is None:
        return None
    # str.isalnum is true for letters and digits of any script ("é", "ø", "中").
    return [keyword for keyword in keywords if any(character.isalnum() for character in keyword)]


def added_to_dataone(row):
    """
    Return the day a Dryad record was added to DataONE (dateUploaded's day)
    when it has no pubDate, is a first version (obsoletes nothing) and was
    uploaded on or after DRYAD_BULK_LOAD_END; else ''.
    """
    if row["datasource"] != DRYAD or present(row["pubDate"]) or present(row["obsoletes"]):
        return ""
    day = day_of(row["dateUploaded"])
    return day if day >= DRYAD_BULK_LOAD_END else ""


def licence_columns(values):
    """
    Return the licence columns of one record from its licence values, a
    list of (field, raw value): licences ({name, uri}, placeholders left
    out), licences_harvested, licence_class, licence_rule, access_restricted
    and access_restricted_source.
    """
    cls, rule, flag, _conflict = lic.decide(values)
    shown = [(f, v) for f, v in values if lic.map_value(v)[0] != "placeholder"]
    restricted = bool(flag) and cls != "unsure"
    return {
        "licences": licence_entries(shown),
        "licences_harvested": [{"field": f, "value": v} for f, v in values],
        "licence_class": "none" if cls == "placeholder" else cls,
        "licence_rule": rule + (" (counted as no licence)" if cls == "placeholder" else ""),
        "access_restricted": restricted, "access_restricted_source": "our_reading" if restricted else "",
    }


# An address the page makes a link: http or https, with no space or quote
# (isWebLink in frontend/src/datasetText.js, which trims the value first).
WEB_LINK = re.compile(r"^https?://[^\s'\"<>]+$", re.IGNORECASE)


def licence_entries(shown):
    """
    Return the licences of one record as {name, uri}, from its shown values,
    a list of (field, value) with the placeholders already left out: a
    licenseUrl value as uri, any other value as name. A value given both as
    a name and as a licenseUrl (the same text exactly) is kept once, where
    it first appears: as uri when the page would link it (WEB_LINK), else
    as name, so the page shows its whole text. Every other value is kept as
    it is, in its order, even when it repeats.
    """
    as_name = {value for field, value in shown if field != "licenseUrl"}
    as_uri = {value for field, value in shown if field == "licenseUrl"}
    twice = as_name & as_uri
    entries, kept = [], set()
    for field, value in shown:
        if value in twice:
            # A value given both ways is written at its first place only.
            if value in kept:
                continue
            kept.add(value)
            link = bool(WEB_LINK.match(value.strip()))
            entries.append({"name": None, "uri": value} if link else {"name": value, "uri": None})
        else:
            entries.append({"name": None, "uri": value} if field == "licenseUrl" else {"name": value, "uri": None})
    return entries


def as_box(box):
    """Return a box as plain floats {w, e, s, n}."""
    return {k: float(box[k]) for k in ("w", "e", "s", "n")}


def location_columns(geo, source, places, shape, box_counts):
    """
    Return the location columns of one record from its filter 3 record
    (read_geo_records: boxes, unreadable_boxes): with several different
    boxes, only those touching BC are listed and the rest are counted with
    their extent; a box whose four numbers make one point is a point.
    """
    every = [as_box(b) for b in distinct_boxes(geo["boxes"])]
    listed, rest = every, []
    if len(every) > 1:
        listed = [b for b in every if touches_bc(b, shape)]
        rest = [b for b in every if not touches_bc(b, shape)]
    points = [{"lat": b["s"], "lon": b["w"]} for b in listed if b["w"] == b["e"] and b["s"] == b["n"]]
    boxes = [b for b in listed if not (b["w"] == b["e"] and b["s"] == b["n"])]
    flags = set().union(*(lunaris_export.box_flags(b, shape) for b in boxes)) if boxes else set()
    kind, location_source = lunaris_export.location_type(boxes, points, places)
    extent = None
    if rest:
        lons = [v for b in rest for v in (b["w"], b["e"])]
        lats = [v for b in rest for v in (b["s"], b["n"])]
        extent = {"w": min(lons), "e": max(lons), "s": min(lats), "n": max(lats)}
    return {
        "location_type": kind, "location_source": location_source,
        "boxes": boxes, "points": points, "looked_up_places": places,
        "box_swapped": "swapped" in flags, "box_zero_width": "zero_width" in flags,
        "box_most_of_world": "most_of_world" in flags,
        "box_matches_bc_rectangle": "matches_bc_rectangle" in flags,
        "box_matches_canada_extent": "matches_canada_extent" in flags,
        "box_shared_by": [box_counts.get((source, b["w"], b["e"], b["s"], b["n"]), 1) for b in boxes],
        "mappable": lunaris_export.is_mappable(boxes, points, places, shape),
        "boxes_total": len(every), "boxes_not_listed": len(rest), "boxes_not_listed_extent": extent,
        "boxes_unreadable": int(geo.get("unreadable_boxes") or 0),
    }


def organism_columns(record_id, organisms):
    """Return the filter 2 organism columns of one record, as Lunaris fills them (read_organisms' answer)."""
    found = {m: organisms[m].get(record_id, ([], "")) for m in ("4b", "35b")}
    return {"organisms_4b": found["4b"][0], "organisms_35b": found["35b"][0],
            "organism_level_4b": found["4b"][1], "organism_level_35b": found["35b"][1],
            "organisms": lunaris_export.merged_names(found["4b"][0], found["35b"][0]),
            "organism_level": lunaris_export.combined_level(found["4b"][1], found["35b"][1])}


def build_rows(records, groups, how, context):
    """
    Return (rows, notes): one row per copy group, in the order of SCHEMA,
    for its shown record; notes lists what the report needs (records whose
    text could not be fixed, groups whose records are in different front
    end groups). context holds names, geo, places, organisms, originals,
    shape and box_counts.
    """
    names = context["names"]
    missing = sorted(set(records["datasource"]) - set(names))
    if missing:
        raise SystemExit(f"ERROR: no readable name in {NAMES_CSV} for: {', '.join(missing)}")
    records = records.assign(group=records["record_id"].map(groups))
    rows, notes = [], {"not_fixed": [], "mixed_frontend": [], "markup_kinds": {}}
    for group_id, members in records.groupby("group", sort=True):
        order = cg.shown_order(members)
        row = order.iloc[0]
        record_id = row["record_id"]
        if members["frontend_group"].nunique() > 1:
            notes["mixed_frontend"].append(group_id)
        page, harvested, repaired, failed, kinds = repaired_text(row)
        if failed:
            notes["not_fixed"].append(record_id)
        notes["markup_kinds"][record_id] = kinds
        link, link_type = link_of(row)
        values = lic.index_values(row) + context["originals"].get(record_id, [])
        out = {
            "id": record_id, "title": page["title"], "abstract": page["abstract"], "subjects": page["subjects"],
            "creators": page["creators"], "publisher": None, "places": page["places"],
            "issued": day_of(row["pubDate"]), "source": row["datasource"], "source_name": names[row["datasource"]],
            "link": link, "link_type": link_type,
            "final_class": row["final_class"], "frontend_group": row["frontend_group"],
            **location_columns(context["geo"][record_id], row["datasource"], context["places"].get(record_id, []),
                               context["shape"], context["box_counts"]),
            **organism_columns(record_id, context["organisms"]),
            "copy_count": len(members),
            "other_copies": [{"id": o["record_id"], "source": o["datasource"], "source_name": names[o["datasource"]],
                              "link": link_of(o)[0]}
                             for o in order.iloc[1:].sort_values("record_id").to_dict("records")],
            "catalogue": CATALOGUE,
            "title_harvested": harvested["title"], "abstract_harvested": harvested["abstract"],
            "subjects_harvested": harvested["subjects"], "creators_harvested": harvested["creators"],
            "places_harvested": harvested["places"], "text_repaired": repaired, "markup_cleaned": bool(kinds),
            "added_to_dataone": added_to_dataone(row),
            **licence_columns(values),
            "copy_rule": how[group_id],
        }
        rows.append(out)
    return rows, notes


# --- Report ----------------------------------------------------------------------------

def print_report(counts, rows, copies, notes, dropped):
    """Print the step counts and the tables the report needs."""
    frame = pd.DataFrame(rows)
    print("\nRECORDS LEFT AFTER EACH STEP")
    for label, n in counts:
        print(f"  {label}: {n:,}")
    print(f"  dropped in step 2: {', '.join(dropped)}")
    copies_frame = pd.DataFrame(copies)
    print("\nLUNARIS COPIES:", copies_frame["matched_by"].value_counts().to_dict(),
          "; on the site:", copies_frame["lunaris_on_site"].value_counts().to_dict())
    print("\nGROUPS: by copy_rule", frame.loc[frame["copy_count"] > 1, "copy_rule"].value_counts().to_dict(),
          "; sizes", frame["copy_count"].value_counts().sort_index().to_dict())
    print(f"  groups whose records are in different front end groups: {len(notes['mixed_frontend'])}")
    print(f"  records whose text could not be fully repaired (not repaired; markup still cleaned): "
          f"{len(notes['not_fixed'])}")
    groups = frame.set_index("id")["frontend_group"]
    kinds = pd.DataFrame([{"id": i, "kind": k} for i, ks in notes["markup_kinds"].items() for k in sorted(ks)])
    print("\nMARKUP CLEANED (rows, by what changed):")
    if len(kinds):
        kinds["frontend_group"] = kinds["id"].map(groups)
        print(pd.crosstab(kinds["kind"], kinds["frontend_group"], margins=True, margins_name="total").to_string())
    print("  rows with markup_cleaned:", frame.loc[frame["markup_cleaned"], "frontend_group"].value_counts().to_dict())
    print("\nROWS per frontend_group and final_class:")
    print(pd.crosstab(frame["final_class"], frame["frontend_group"], margins=True, margins_name="total").to_string())
    for column in ("location_type", "link_type", "licence_class", "text_repaired", "access_restricted", "mappable"):
        print(f"\nrows per {column}:")
        print(pd.crosstab(frame[column], frame["frontend_group"], margins=True, margins_name="total").to_string())
    added = frame["added_to_dataone"] != ""
    print("\nrows with added_to_dataone:", frame.loc[added, "frontend_group"].value_counts().to_dict(),
          "; rows with issued:", frame.loc[frame["issued"] != "", "frontend_group"].value_counts().to_dict())
    several = frame["boxes_total"] > 1
    print(f"rows with several boxes: {int(several.sum())}; of these with none listed (none touches BC): "
          f"{int((several & (frame['boxes'].map(len) + frame['points'].map(len) == 0)).sum())}")


# --- Main ------------------------------------------------------------------------------

def write_table(rows, schema, path):
    """Write rows (a list of dicts) as a parquet file with the given schema."""
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), path)


def main():
    """Read everything, run the steps, build the two tables, write them and print the report."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--bc-boundary", default=BC_BOUNDARY, help="BC's outline as WKT (bc_boundary_gbif.wkt)")
    parser.add_argument("--out", default=OUT)
    parser.add_argument("--copies-out", default=OUT_COPIES)
    parser.add_argument("--replace", action="store_true", help="write over existing output files")
    args = parser.parse_args()
    for path in (args.out, args.copies_out):
        if os.path.exists(path) and not args.replace:
            raise SystemExit(f"ERROR: {path} already exists; pass --replace to write over it")

    final = read_final()
    hand = read_hand_decisions(HAND_CSV)
    match = read_match(final["record_id"])
    counts, records, copies, groups, how = run_steps(final, hand, match, read_lunaris_shown())
    only_now, only_if_cleaned = cleaned_grouping_changes(records)
    titles = records.set_index("record_id")["title"]
    print(f"copy groups on cleaned text instead of the current text (reported only, grouping not changed): "
          f"{len(only_now)} groups would no longer be made, {len(only_if_cleaned)} new ones would be")
    for label, changed in (("no longer made", only_now), ("new", only_if_cleaned)):
        for ids in changed:
            print(f"  {label}: {ids} | {str(titles[ids[0]])[:90]}")
    dropped = sorted(set(final["record_id"]) - set(records["record_id"]) - {c["dataone_id"] for c in copies})
    names = read_repository_names()
    for row in copies:
        row["source_name"] = names.get(row["source"])

    ids = list(records["record_id"])
    print("reading boxes, places, filter 2 answers and licence documents ...")
    context = {
        "names": names, "shape": load_bc_shape(args.bc_boundary), "geo": read_geo_records(ids),
        "places": {k: v for k, v in lunaris_export.read_pass1_places([FILTER3_RUN]).items() if k in set(ids)},
        "organisms": read_organisms(ids), "originals": lic.read_original_texts(ORIGINALS, set(ids)),
        "box_counts": read_box_counts(),
    }
    rows, notes = build_rows(records, groups, how, context)
    if len(rows) != counts[-1][1]:
        raise SystemExit(f"ERROR: {len(rows)} rows, but step 4 left {counts[-1][1]} groups")
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    write_table(rows, SCHEMA, args.out)
    write_table(copies, COPIES_SCHEMA, args.copies_out)
    print_report(counts, rows, copies, notes, dropped)
    print(f"\nwrote {args.out} ({len(rows):,} rows) and {args.copies_out} ({len(copies):,} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
