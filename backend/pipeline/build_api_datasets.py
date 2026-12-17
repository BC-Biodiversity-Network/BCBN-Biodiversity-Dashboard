"""
What it does: Merges the Lunaris and DataONE dataset tables and species
  links into the three files the site's API reads, after checking them.
When to run: Every month, the last step before deploying, after both
  link steps (Lunaris L11c and the DataONE link step D10, which runs the
  Lunaris L11a and L11c scripts on the DataONE table; the commands are
  at the top of export_dataone_datasets.py). It writes to
  data/api_build/; the three files must then be copied by hand to
  data/api/.
Where it runs: the Mac.
Input:
  - lunaris_datasets.parquet and dataset_species_links.parquet in the
    Lunaris export folder (EXPORT_DIR in lunaris/lunaris_settings.py, now
    data/lunaris_export). Written by export_lunaris_datasets.py
    (L9) and export_dataset_species_links.py (L11c).
  - data/dataone/export/dataone_datasets.parquet and
    dataone_lunaris_copies.parquet. Written by export_dataone_datasets.py
    (D9).
  - data/dataone/export/dataone_dataset_species_links.parquet. Written
    by export_dataset_species_links.py run on the DataONE files (D10).
  - dataone_full_harvest_versions.parquet in the DataONE harvest folder
    (HARVEST_NAME in dataone/dataone_settings.py, now harvest_2026_11_18),
    for the links of the copies inside DataONE. Written by
    mark_versions.py (D2).
Output: in data/api_build/, or --out-dir (stops if a file is there,
  unless --replace). --lunaris-links and --dataone-links read the two
  link files from elsewhere (pipeline/monthly_dataset_links.py gives all
  three, inside its run folder).
  - datasets.parquet, dataset_species_links.parquet and
    datasets_info.json. Copied by hand to data/api/, where the API reads
    them (backend/api/db.py).
Rules:
  1. Every Lunaris row, then every DataONE row; the Lunaris columns in
     their order, then DataONE's other columns; catalogue on every row.
  2. Each DataONE copy of a Lunaris dataset is added to that Lunaris
     row's other_copies, linked to its own DataONE page; copy_count goes
     up by as many.
  3. link_type of the other copies: "doi" for a https://doi.org/ link,
     "" for none, else "url"; a copy inside DataONE by the DataONE link
     rules, which must give the export's own link.
  4. Stops, listing every problem, unless: every Lunaris row equals the
     Lunaris export but for the copies added; every DataONE copy is
     attached once; ids are unique and none is both shown and a copy;
     every column the API needs is there; every species link points to
     a dataset; no dataset has two names at one position.
  5. Each catalogue's harvest date in datasets_info.json is read from
     its harvest folder's name: for DataONE from HARVEST_NAME in
     dataone/dataone_settings.py (now harvest_2026_11_18); for Lunaris
     from HARVEST_DIR in lunaris/lunaris_settings.py (now
     harvest_2026_10_20).
Details: below.

Merges the Lunaris and DataONE dataset tables into the files the API will
read (option A of the 2026-11-30 design: one datasets file and one species
links file, built and checked here, so the API only reads them). It reads
only files on this machine and sends no request.

Reads:
  data/lunaris_export/lunaris_datasets.parquet      (export_lunaris_datasets.py)
  data/lunaris_export/dataset_species_links.parquet (export_dataset_species_links.py)
  data/dataone/export/dataone_datasets.parquet       (export_dataone_datasets.py)
  data/dataone/export/dataone_lunaris_copies.parquet (the same script)
  data/dataone/export/dataone_dataset_species_links.parquet
  data/dataone/harvest_2026_11_18/dataone_full_harvest_versions.parquet
      (seriesId and webUrl of the copies inside DataONE, for their link_type)

Writes, to data/api_build/ for now (OUT_DIR; not data/api/ yet):
  datasets.parquet       every Lunaris row, then every DataONE row. The
                         columns are the 35 Lunaris columns in their order,
                         then the DataONE export's other columns in theirs
                         (null on Lunaris rows), with catalogue ("Lunaris"
                         or "DataONE") filled on every row. The *_harvested
                         columns are kept; the API can choose not to return
                         them. link and link_type stay as each export wrote
                         them (DataONE: "doi", "url" for a page at the
                         original source, or "dataone_page").
                         other_copies entries get two fields: catalogue
                         ("Lunaris" for the Lunaris copies, "DataONE" for the
                         DataONE copies) and link_type (see below).
                         The 1,081 DataONE records that are copies of a
                         Lunaris dataset (dataone_lunaris_copies.parquet) are
                         added to that Lunaris row's other_copies, after its
                         Lunaris copies, sorted by id, as {id, source,
                         source_name, link, link_type, catalogue "DataONE"},
                         each linked to its own DataONE page (link_type
                         "dataone_page"; Lucia, 2026-11-30: by the DataONE
                         link rules 1,076 of them would repeat the Lunaris
                         record's own DOI); copy_count goes up by as many.
                         link_type of the other copy entries, whose links stay
                         as the exports wrote them: a Lunaris copy "doi" when
                         its link is https://doi.org/..., "" when it has no
                         link, else "url" (the Lunaris export's rule); a copy
                         inside DataONE the type of the DataONE link rules
                         (source_links.record_link), worked out again from the
                         record's stored seriesId and webUrl, and its link
                         must come out the same as the export's.
  dataset_species_links.parquet  the Lunaris links, then the DataONE links,
                         the same columns.
  datasets_info.json     each catalogue's harvest date and rows: Lunaris's
                         from the harvest folder in lunaris_settings.py
                         (HARVEST_DIR, the one export_lunaris_datasets.py
                         reads); DataONE's from the
                         harvest folder its export reads.

Checks; the script stops with a message listing the problems if one fails,
before anything is written:
  - every Lunaris row equals its row of the Lunaris export, apart from
    other_copies and copy_count, and those only by the DataONE copies added
    (check_lunaris_rows);
  - every one of the DataONE copies is attached exactly once, to a Lunaris
    row, linked to its own DataONE page (check_copies_attached);
  - every copy inside DataONE keeps the export's link (dataone_copy_types);
  - ids are unique, and no id is both shown and another copy (check_ids);
  - every column the API reads today is there (check_columns, from
    api/db.py REQUIRED_COLUMNS);
  - every species link points to a dataset of the merged file, and no
    dataset has two names at one position (check_links).

Run, from backend/:
    ../.venv/bin/python pipeline/build_api_datasets.py [--replace]
        [--lunaris-links PATH] [--dataone-links PATH] [--out-dir FOLDER]
"""

import argparse
import json
import math
import os
import re
import sys

import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, ".."))
for folder in ("pipeline/dataone", "pipeline/lunaris", "pipeline/lunaris/llm", ""):
    sys.path.insert(0, os.path.join(BACKEND, folder))
import copy_groups as cg  # noqa: E402
import export_dataone_datasets as dataone_export  # noqa: E402
import export_lunaris_datasets as lunaris_export  # noqa: E402
import lunaris_settings  # noqa: E402
import source_links  # noqa: E402
from api.db import REQUIRED_COLUMNS  # noqa: E402

DATA = os.path.join(BACKEND, "data")
# The Lunaris export folder, from lunaris/lunaris_settings.py.
LUNARIS = lunaris_settings.in_backend(lunaris_settings.EXPORT_DATASETS)
LUNARIS_LINKS = lunaris_settings.in_backend(lunaris_settings.EXPORT_LINKS)
# The DataONE export folder, from dataone/dataone_settings.py.
DATAONE = os.path.join(dataone_export.settings.EXPORT, "dataone_datasets.parquet")
DATAONE_COPIES = os.path.join(dataone_export.settings.EXPORT, "dataone_lunaris_copies.parquet")
DATAONE_LINKS = os.path.join(dataone_export.settings.EXPORT, "dataone_dataset_species_links.parquet")
VERSIONS = dataone_export.VERSIONS
OUT_DIR = os.path.join(DATA, "api_build")
OUT_DATASETS = "datasets.parquet"
OUT_LINKS = "dataset_species_links.parquet"
OUT_INFO = "datasets_info.json"

LUNARIS_NAME, DATAONE_NAME = "Lunaris", "DataONE"
# The columns the API reads (api/db.py REQUIRED_COLUMNS for datasets.parquet).
API_COLUMNS = REQUIRED_COLUMNS["datasets.parquet"]
LINK_COLUMNS = REQUIRED_COLUMNS["dataset_species_links.parquet"]
# The columns of a Lunaris row allowed to differ from the Lunaris export.
CHANGED_BY_MERGE = {"other_copies", "copy_count", "catalogue"}
COPY = pa.struct([("id", pa.string()), ("source", pa.string()), ("source_name", pa.string()),
                  ("link", pa.string()), ("link_type", pa.string()), ("catalogue", pa.string())])
DOI_LINK = source_links.DOI_LINK
DATAONE_PAGE = "dataone_page"
HARVEST_FOLDER_DATE = re.compile(r"harvest_(\d{4})_(\d{2})_(\d{2})")


class MergeError(Exception):
    """A check of the merge failed; the message lists every problem found."""


# --- Small helpers ---------------------------------------------------------------

def same(a, b):
    """Return True if two stored values are the same, NaN equal to NaN, at any depth of lists and dicts."""
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def harvest_date(path):
    """Return the date in a harvest folder's name (harvest_2026_10_20 gives 2026-10-20); stop if there is none."""
    match = HARVEST_FOLDER_DATE.search(path)
    if not match:
        raise MergeError(f"no harvest date in {path}")
    return "-".join(match.groups())


def merged_schema(lunaris_schema, dataone_schema):
    """
    Return the merged file's schema: the Lunaris columns in their order,
    then the DataONE export's other columns in theirs, with other_copies
    entries holding a catalogue field. Stops if a shared column has two
    different types.
    """
    fields = []
    for field in lunaris_schema:
        if field.name in dataone_schema.names and dataone_schema.field(field.name).type != field.type:
            raise MergeError(f"column {field.name} is {field.type} in Lunaris but "
                             f"{dataone_schema.field(field.name).type} in DataONE")
        fields.append(pa.field("other_copies", pa.list_(COPY)) if field.name == "other_copies" else field)
    fields += [field for field in dataone_schema if field.name not in lunaris_schema.names]
    return pa.schema(fields)


# --- The merge ----------------------------------------------------------------------

def lunaris_copy_link_type(link):
    """Return the link_type of a Lunaris copy's link by the Lunaris export's rule: "doi" for https://doi.org/..., "" for none, else "url"."""
    if not link:
        return ""
    return "doi" if link.startswith(DOI_LINK) else "url"


def dataone_copy_types(dataone_rows, harvest):
    """
    Return {copy id: link_type} for the copies inside DataONE (the
    other_copies of the DataONE rows), by the DataONE link rules
    (source_links.record_link), from each copy's repository and its stored
    seriesId and webUrl (harvest: {id: {seriesId, webUrl}}). Raises
    MergeError if a link worked out again differs from the export's.
    """
    types, problems = {}, []
    for row in dataone_rows:
        for copy in row["other_copies"]:
            stored = harvest.get(copy["id"], {})
            record = {"id": copy["id"], "datasource": copy["source"], "seriesId": stored.get("seriesId"),
                      "webUrl": stored.get("webUrl"), "doi": cg.main_doi(copy["id"], stored.get("seriesId"))}
            link, link_type, _rule = source_links.record_link(record)
            if link != copy["link"]:
                problems.append(f"{copy['id']}: the export links it to {copy['link']}, the rules give {link}")
            types[copy["id"]] = link_type
    if problems:
        raise MergeError("copies inside DataONE do not keep the export's link:\n  - " + "\n  - ".join(problems))
    return types


def merge_rows(lunaris_rows, dataone_rows, copies, dataone_types, names):
    """
    Return the merged rows (dicts): every Lunaris row with catalogue
    "Lunaris", its copies marked "Lunaris" (link_type by
    lunaris_copy_link_type) and the DataONE copies of it (copies, a list of
    {lunaris_id, dataone_id, source, source_name}) added after them, sorted
    by id, each linked to its own DataONE page; then every DataONE row with
    catalogue "DataONE" and its copies marked "DataONE", their link_type
    from dataone_types ({copy id: link_type}, dataone_copy_types). names is
    every column of the merged file (missing ones become None).
    """
    attached = {}
    for copy in copies:
        attached.setdefault(copy["lunaris_id"], []).append(copy)
    rows = []
    for row in lunaris_rows:
        extra = sorted(attached.get(row["id"], []), key=lambda c: c["dataone_id"])
        other = [{**c, "link_type": lunaris_copy_link_type(c["link"]), "catalogue": LUNARIS_NAME}
                 for c in row["other_copies"]]
        other += [{"id": c["dataone_id"], "source": c["source"], "source_name": c["source_name"],
                   "link": source_links.dataone_page(c["dataone_id"]), "link_type": DATAONE_PAGE,
                   "catalogue": DATAONE_NAME} for c in extra]
        merged = {name: row.get(name) for name in names}
        rows.append({**merged, "catalogue": LUNARIS_NAME, "other_copies": other,
                     "copy_count": row["copy_count"] + len(extra)})
    for row in dataone_rows:
        merged = {name: row.get(name) for name in names}
        rows.append({**merged, "catalogue": DATAONE_NAME,
                     "other_copies": [{**c, "link_type": dataone_types[c["id"]], "catalogue": DATAONE_NAME}
                                      for c in row["other_copies"]]})
    return rows


# --- The checks -----------------------------------------------------------------------

def check_lunaris_rows(merged, lunaris_rows, copies):
    """
    Return problems: a Lunaris row that differs from its row of the Lunaris
    export in any column but other_copies, copy_count and catalogue; whose
    other_copies are not its own copies (marked Lunaris) followed by the
    DataONE copies attached to it; or whose copy_count did not go up by
    exactly as many.
    """
    attached = {}
    for copy in copies:
        attached.setdefault(copy["lunaris_id"], set()).add(copy["dataone_id"])
    shown = {row["id"]: row for row in merged if row["catalogue"] == LUNARIS_NAME}
    problems = []
    if len(shown) != len(lunaris_rows):
        problems.append(f"{len(shown)} Lunaris rows in the merged file, {len(lunaris_rows)} in the Lunaris export")
    for row in lunaris_rows:
        new = shown.get(row["id"])
        if new is None:
            problems.append(f"{row['id']}: not in the merged file")
            continue
        changed = [c for c in row if c not in CHANGED_BY_MERGE and not same(row[c], new[c])]
        if changed:
            problems.append(f"{row['id']}: {', '.join(changed)} differ from the Lunaris export")
        own = [{k: v for k, v in c.items() if k not in ("catalogue", "link_type")}
               for c in new["other_copies"][:len(row["other_copies"])]]
        added = new["other_copies"][len(row["other_copies"]):]
        if not same(own, row["other_copies"]) or any(c["catalogue"] != LUNARIS_NAME
                                                     for c in new["other_copies"][:len(row["other_copies"])]):
            problems.append(f"{row['id']}: its own copies changed")
        if {c["id"] for c in added} != attached.get(row["id"], set()) or any(c["catalogue"] != DATAONE_NAME
                                                                              for c in added):
            problems.append(f"{row['id']}: the DataONE copies added are not the ones of the copies table")
        if new["copy_count"] != row["copy_count"] + len(added):
            problems.append(f"{row['id']}: copy_count {new['copy_count']}, expected {row['copy_count'] + len(added)}")
    return problems


def check_copies_attached(merged, copies):
    """
    Return problems: a DataONE copy whose Lunaris record is not a shown
    Lunaris row, a copy attached other than exactly once, or an attached
    copy not linked to its own DataONE page (link_type "dataone_page").
    """
    lunaris_ids = {row["id"] for row in merged if row["catalogue"] == LUNARIS_NAME}
    counts, wrong_links = {}, []
    for row in merged:
        for copy in row["other_copies"]:
            if copy["catalogue"] == DATAONE_NAME and row["catalogue"] == LUNARIS_NAME:
                counts[copy["id"]] = counts.get(copy["id"], 0) + 1
                if copy["link"] != source_links.dataone_page(copy["id"]) or copy["link_type"] != DATAONE_PAGE:
                    wrong_links.append(f"{copy['id']}: attached with link {copy['link']} ({copy['link_type']}), "
                                       "not its DataONE page")
    problems = [f"{c['dataone_id']}: its Lunaris record {c['lunaris_id']!r} is not a shown Lunaris dataset"
                for c in copies if c["lunaris_id"] not in lunaris_ids]
    problems += [f"{c['dataone_id']}: attached {counts.get(c['dataone_id'], 0)} times, not once"
                 for c in copies if counts.get(c["dataone_id"], 0) != 1]
    problems += [f"{copy_id}: attached as a DataONE copy but not in the copies table"
                 for copy_id in sorted(set(counts) - {c["dataone_id"] for c in copies})]
    return problems + wrong_links


def check_ids(merged):
    """Return problems: a shown id that appears twice, a copy id that appears twice, or an id both shown and a copy."""
    problems, shown, copies = [], {}, {}
    for row in merged:
        shown[row["id"]] = shown.get(row["id"], 0) + 1
        for copy in row["other_copies"]:
            copies[copy["id"]] = copies.get(copy["id"], 0) + 1
    problems += [f"{i}: shown {n} times" for i, n in sorted(shown.items()) if n > 1]
    problems += [f"{i}: a copy of {n} datasets" for i, n in sorted(copies.items()) if n > 1]
    problems += [f"{i}: both shown and another copy" for i in sorted(set(shown) & set(copies))]
    return problems


def check_columns(schema):
    """Return problems: a column the API reads today (API_COLUMNS) that the merged file lacks, or catalogue missing."""
    return [f"column {name} is missing" for name in API_COLUMNS + ["catalogue"] if name not in schema.names]


def check_links(links, merged):
    """Return problems: a species link to a dataset not in the merged file, or two names of a dataset at one position."""
    ids = {row["id"] for row in merged}
    missing = sorted({link["dataset_id"] for link in links} - ids)
    seen, twice = set(), set()
    for link in links:
        key = (link["dataset_id"], link["position"])
        (twice if key in seen else seen).add(key)
    problems = [f"species links to {i}, which is not a dataset of the merged file" for i in missing[:10]]
    if len(missing) > 10:
        problems.append(f"and {len(missing) - 10} more datasets the species links point to")
    problems += [f"{i}: two names at position {p}" for i, p in sorted(twice)[:10]]
    return problems


def run_checks(merged, schema, lunaris_rows, copies, links):
    """Run every check and raise MergeError listing all problems, if any."""
    problems = (check_lunaris_rows(merged, lunaris_rows, copies) + check_copies_attached(merged, copies)
                + check_ids(merged) + check_columns(schema) + check_links(links, merged))
    if problems:
        shown = problems[:40] + ([f"... and {len(problems) - 40} more"] if len(problems) > 40 else [])
        raise MergeError("the merge failed its checks:\n  - " + "\n  - ".join(shown))


# --- Reading and writing --------------------------------------------------------------------

def read_copy_harvest(ids):
    """Return {id: {seriesId, webUrl}} of the latest harvested version of the given DataONE ids (the copies inside DataONE)."""
    table = pq.read_table(VERSIONS, columns=["id", "seriesId", "webUrl", "version_status"],
                          filters=[("id", "in", sorted(ids))]).to_pylist()
    return {row["id"]: row for row in table if row["version_status"] == "latest"}


def build(lunaris_path=LUNARIS, dataone_path=DATAONE, copies_path=DATAONE_COPIES, lunaris_links_path=LUNARIS_LINKS,
          dataone_links_path=DATAONE_LINKS, harvest=None):
    """
    Read the inputs, merge them, run the checks and return (datasets table,
    links table, info dict). harvest is read_copy_harvest's answer for the
    copies inside DataONE (read from the versions file when None).
    """
    lunaris, dataone = pq.read_table(lunaris_path), pq.read_table(dataone_path)
    copies = pq.read_table(copies_path).to_pylist()
    schema = merged_schema(lunaris.schema, dataone.schema)
    lunaris_rows, dataone_rows = lunaris.to_pylist(), dataone.to_pylist()
    if harvest is None:
        harvest = read_copy_harvest({c["id"] for row in dataone_rows for c in row["other_copies"]})
    merged = merge_rows(lunaris_rows, dataone_rows, copies, dataone_copy_types(dataone_rows, harvest), schema.names)
    lunaris_links, dataone_links = pq.read_table(lunaris_links_path), pq.read_table(dataone_links_path)
    if lunaris_links.schema != dataone_links.schema:
        raise MergeError("the Lunaris and DataONE species links tables have different columns or types")
    links = pa.concat_tables([lunaris_links, dataone_links])
    run_checks(merged, schema, lunaris_rows, copies, links.to_pylist())
    info = {"catalogues": {
        LUNARIS_NAME: {"harvest_date": harvest_date(lunaris_settings.HARVEST_DIR), "datasets": lunaris.num_rows},
        DATAONE_NAME: {"harvest_date": harvest_date(dataone_export.HARVEST), "datasets": dataone.num_rows,
                       "copies_of_lunaris_datasets": len(copies)}}}
    return pa.Table.from_pylist(merged, schema=schema), links, info


def write(datasets, links, info, out_dir=OUT_DIR, replace=False):
    """Write the three files to out_dir; stop if one is already there, unless replace."""
    paths = [os.path.join(out_dir, name) for name in (OUT_DATASETS, OUT_LINKS, OUT_INFO)]
    there = [p for p in paths if os.path.exists(p)]
    if there and not replace:
        raise MergeError(f"{there[0]} is already there; pass --replace to write over it")
    os.makedirs(out_dir, exist_ok=True)
    pq.write_table(datasets, paths[0])
    pq.write_table(links, paths[1])
    with open(paths[2], "w", encoding="utf-8") as handle:
        json.dump(info, handle, indent=2)
        handle.write("\n")
    return paths


def report(datasets, links, paths):
    """Print the counts by catalogue and front end group, the Lunaris rows that got DataONE copies, and the file sizes."""
    rows = datasets.select(["catalogue", "frontend_group", "other_copies"]).to_pylist()
    counts = {}
    for row in rows:
        key = (row["catalogue"], row["frontend_group"])
        counts[key] = counts.get(key, 0) + 1
    print("rows by catalogue and front end group:")
    for (catalogue, group), n in sorted(counts.items()):
        print(f"  {catalogue:8s} {group:8s} {n:,}")
    print(f"  total {datasets.num_rows:,}")
    got = [r for r in rows if r["catalogue"] == LUNARIS_NAME
           and any(c["catalogue"] == DATAONE_NAME for c in r["other_copies"])]
    print(f"Lunaris rows with DataONE copies: {len(got):,}, holding "
          f"{sum(sum(c['catalogue'] == DATAONE_NAME for c in r['other_copies']) for r in got):,} copies")
    print(f"species links: {links.num_rows:,} names")
    for path in paths:
        shown = os.path.relpath(path, BACKEND) if os.path.abspath(path).startswith(BACKEND + os.sep) else path
        print(f"wrote {shown} ({os.path.getsize(path) / 1e6:.2f} MB)")


def main():
    """Build, check, write and report the merged files."""
    parser = argparse.ArgumentParser(description="Merge the Lunaris and DataONE datasets for the API.")
    parser.add_argument("--replace", action="store_true", help="write over earlier output files")
    parser.add_argument("--lunaris-links", default=LUNARIS_LINKS,
                        help=f"the Lunaris links, from L11c (default {os.path.relpath(LUNARIS_LINKS, BACKEND)})")
    parser.add_argument("--dataone-links", default=DATAONE_LINKS,
                        help=f"the DataONE links, from D10 (default {os.path.relpath(DATAONE_LINKS, BACKEND)})")
    parser.add_argument("--out-dir", default=OUT_DIR,
                        help=f"where the three files go (default {os.path.relpath(OUT_DIR, BACKEND)})")
    dataone_export.settings.add_set_option(parser)
    args = parser.parse_args()
    try:
        datasets, links, info = build(lunaris_links_path=args.lunaris_links, dataone_links_path=args.dataone_links)
        paths = write(datasets, links, info, out_dir=args.out_dir, replace=args.replace)
    except MergeError as error:
        raise SystemExit(f"STOPPED: {error}")
    report(datasets, links, paths)
    return 0


if __name__ == "__main__":
    sys.exit(main())
