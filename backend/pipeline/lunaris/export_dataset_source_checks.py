"""
What it does: Writes what the November 2026 check of the original
  catalogues found for each shown Lunaris dataset (access, licences,
  still there), for the dataset page and the Access filter.
When to run: With a new Lunaris harvest, step L10 (how often is not
  decided yet), after L9. A new harvest also needs the source check run
  again first: this script only turns that check into the site's file.
Where it runs: the Mac.
Input:
  - --table and --not-checked: source_check_table.csv and
    not_checked.csv in the source check folder (SOURCE_CHECK_DIR in
    RESULTS_DIR, lunaris_settings.py; now lunaris_source_check_2026-11
    in the Results folder, outside the repository), from the November
    2026 source check. That check was done with three scripts that are
    NOT in this repo: source_check_fetch.py, source_check_compare.py and
    source_check_common.py, in that same folder, with its README.txt.
  - --hand: the hand checks in the same folder (SOURCE_CHECK_HAND_FILE,
    now hand_check_2026-11-02.csv): Lucia's hand checks, part of the same
    source check.
  - --datasets: lunaris_datasets.parquet in EXPORT_DIR. Written by
    export_lunaris_datasets.py (L9).
Output:
  - --out (default data/api/dataset_source_checks.parquet): one row per
    checked dataset. Read by the site's API (backend/api/db.py,
    datasets.py, dataset_licences.py).
Rules:
  1. Stops if the output file exists already (move it aside first).
  2. The API check's datasets listed in not_checked.csv are left out; a
     hand check replaces the API check's row for the same dataset.
  3. Stops if the check names a dataset the site does not show, or a
     dataset is checked twice by hand.
  4. Access words become one of 12 values; the BC Data Catalogue's
     "restricted" is split by its download_audience.
  5. A hand check is matched by record id for the Water Hub copies in
     CanWIN and for PANGAEA, by link for the rest; it stops when no
     shown dataset matches.
  6. FRDR, Water Hub and PANGAEA hand checks must say Open, or it stops;
     a hand check from a catalogue it does not know stops it.
  7. checked_on is SOURCE_CHECK_DATE (now 2026-11-02); for the FRDR,
     Water Hub and PANGAEA hand checks SOURCE_CHECK_HAND_DATE (now
     2026-11-03). The files hold no date, so these are settings.
  8. Zenodo's licence id is replaced by the name and link of Zenodo's
     own DataCite record when that names the same licence.
  9. Stops with a message naming the file when a source check file is
     not there (RESULTS_DIR empty or the file missing). A new source
     check changes the SOURCE_CHECK_ settings or gives them with --set
     NAME=value.
Details: below.

Writes backend/data/api/dataset_source_checks.parquet: what the November
2026 source check found for each shown Lunaris dataset it checked, for the
dataset page and the Access filter. One row per checked dataset; a field is
filled only when it was actually checked (null otherwise).

What it reads (read only):
  --table     the source check's one-row-per-dataset table
              (source_check_table.csv in SOURCE_CHECK_DIR)
  --not-checked  its list of the datasets it could not check (not_checked.csv)
  --hand      Lucia's hand checks (hand_check_2026-11-02.csv): the 24
              datasets the API check could not reach (Polar Data Catalogue,
              Abacus, cIRcle), the 28 FRDR datasets, which the API check
              could only read through DataCite, and (checked on 3 November)
              the 87 CanWIN copies of Columbia Basin Water Hub records, whose
              terms prohibit crawling, and the 8 PANGAEA datasets, whose API
              does not give access. A hand check replaces the API check's row
              for the same dataset.
  --datasets  lunaris_datasets.parquet, for the shown ids, links and catalogue
              names

The columns:
  dataset_id         the shown dataset's id
  catalogue_checked  the readable name of the catalogue checked: the
                     dataset's own catalogue, or, for a CanWIN copy of an
                     Open Government Portal or Columbia Basin Water Hub
                     record, that original catalogue
  checked_on         the day of the check (SOURCE_CHECK_DATE, 2026-11-02, or
                     SOURCE_CHECK_HAND_DATE, 2026-11-03, for the FRDR, Water
                     Hub and PANGAEA hand checks). The site shows
                     one date for all ("as of 3 November 2026"); this is
                     each row's real one
  checked_how        "source API", "DataCite" (FRDR and DataStream, whose
                     own sites were not asked) or "by hand"
  access             the source's access in one of ACCESS_VALUES, or null
                     when the source does not say (or was not asked)
  access_until       the date for "embargoed" and "some_files_locked", else
                     null
  access_note        what the source gave, in its own words where there is
                     one (for example "download_audience Government")
  access_matches_record  whether the source agrees with the record's own
                     access right (open with open; any not-open value with
                     restricted); null when either is missing
  licences           the source's licences, as {name, uri} like the
                     record's own rights entries, or null when not checked
                     or the source gave none. Zenodo's API gives only a
                     licence id (such as "cc-by-4.0"); when Zenodo's own
                     DataCite record of the dataset names the same licence,
                     its name and link are used instead (else the id)
  removed            true when the source no longer has the dataset (gone,
                     deleted or private), false when it does, null when not
                     checked

Run, from backend/ (RESULTS_DIR is the folder that holds the source check
folder):
    python pipeline/lunaris/export_dataset_source_checks.py --set RESULTS_DIR=<folder>
It stops if the output file exists already (move it aside first).
"""

import argparse
import html
import os
import re
import sys

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lunaris_settings as settings  # noqa: E402

# The source check's files (outside the repository, in RESULTS_DIR) and the
# day of the check, from lunaris_settings.py.
DEFAULT_TABLE = settings.SOURCE_CHECK_TABLE
DEFAULT_NOT_CHECKED = settings.SOURCE_CHECK_NOT_CHECKED
DEFAULT_HAND = settings.SOURCE_CHECK_HAND
DEFAULT_DATASETS = settings.EXPORT_DATASETS
DEFAULT_OUT = "data/api/dataset_source_checks.parquet"
CHECKED_ON = settings.SOURCE_CHECK_DATE

# The access values, and whether each counts as open for the Access filter
# (every other value counts as restricted). db.py checks the file against
# the same list.
ACCESS_VALUES = {
    "open": True, "restricted": False, "on_request": False, "embargoed": False, "not_downloadable": False,
    "government_only": False, "government_bceid_only": False, "named_users_only": False, "ubc_only": False,
    "limited": False, "no_files": False, "some_files_locked": False,
}
# The values with a date (access_until).
DATED = {"embargoed", "some_files_locked"}

# The source check's own access words, and the BC Data Catalogue's
# download_audience values behind its "restricted".
CHECK_ACCESS = {"open": "open", "restricted": "restricted", "request only": "on_request",
                "embargoed": "embargoed", "not downloadable": "not_downloadable", "no files": "no_files",
                "some files locked": "some_files_locked"}
BC_AUDIENCE = {"Government": "government_only", "Government and Business BCeID": "government_bceid_only",
               "Named users": "named_users_only"}

# Lucia's hand checks: the access each catalogue's rows get. Polar Data
# Catalogue records say "Access Constraints: Public" or "Limited"; FRDR
# pages (every FRDR collection's name ends in "(FRDR)") start "Open:" when
# they open without logging in, as all 28 did (2 of them had come out of an
# embargo, which their notes date). The Water Hub and PANGAEA pages start
# "Open:" the same way, as all 87 and all 8 did. A catalogue not named here
# stops the export.
HAND_ACCESS = {"Abacus (Statistics Canada public files)": "ubc_only", "Abacus Open Data": "ubc_only",
               "cIRcle (UBC Library)": "open"}
POLAR = "Polar Data Catalogue"
POLAR_ACCESS = {"Public": "open", "Limited": "limited"}
FRDR_SUFFIX = "(FRDR)"
WATER_HUB = "CanWIN (own datasets)"
PANGAEA = "PANGAEA"
OPEN_ONLY = {WATER_HUB, PANGAEA}

# The hand checks matched by record id instead of by link (the Water Hub
# page is not the CanWIN link the site shows): the dataset id is this prefix
# and the record id, without "doi:" (doi:10.1594/pangaea.962186 is
# oai:pangaea.de:10.1594/pangaea.962186).
BY_RECORD_ID = {WATER_HUB: "oai:canwin-datahub.ad.umanitoba.ca:", PANGAEA: "oai:pangaea.de:"}
# The catalogue a hand check names, when it is not the dataset's own: the
# CanWIN rows are copies, checked on the Columbia Basin Water Hub.
HAND_CATALOGUE = {WATER_HUB: "Columbia Basin Water Hub"}
# The hand checks done on a later day (SOURCE_CHECK_HAND_DATE; 3 November
# 2026 in the November check, FRDR among them, as Lucia's notes say); every
# other one is CHECKED_ON.
HAND_CHECKED_ON = {WATER_HUB: settings.SOURCE_CHECK_HAND_DATE, PANGAEA: settings.SOURCE_CHECK_HAND_DATE}
FRDR_CHECKED_ON = settings.SOURCE_CHECK_HAND_DATE

LICENCE = pa.struct([("name", pa.string()), ("uri", pa.string())])
SCHEMA = pa.schema([
    ("dataset_id", pa.string()), ("catalogue_checked", pa.string()), ("checked_on", pa.string()),
    ("checked_how", pa.string()), ("access", pa.string()), ("access_until", pa.string()),
    ("access_note", pa.string()), ("access_matches_record", pa.bool_()), ("licences", pa.list_(LICENCE)),
    ("removed", pa.bool_()),
])
ACCESS_PREFIX = "info:eu-repo/semantics/"
URL = re.compile(r"https?://[^\s()<>'\"|]+")
OPEN_CANADA_NAME = "Open Government Portal (Government of Canada)"


def record_access(licences):
    """Return "open" or "restricted" from a record's own access right, or None when it has none."""
    codes = {entry["uri"][len(ACCESS_PREFIX):] for entry in licences
             if not entry["name"] and (entry["uri"] or "").startswith(ACCESS_PREFIX)}
    if "openAccess" in codes:
        return "open"
    return "restricted" if "restrictedAccess" in codes else None


def matches_record(record, access):
    """Return whether a checked access agrees with the record's: open with open, any other value with restricted."""
    if record is None or access is None:
        return None
    return ACCESS_VALUES[access] == (record == "open")


def read_licence_text(text):
    """
    Return the licences of one source check cell ("name uri | name uri", as
    the check wrote them, HTML already removed) as [{name, uri}]: the uri is
    the first web address of each part, the name the rest of its text.
    """
    licences = []
    for part in (text or "").split(" | "):
        part = html.unescape(part).strip()
        if not part:
            continue
        links = URL.findall(part)
        name = " ".join(URL.sub(" ", part).split())
        licences.append({"name": name or None, "uri": links[0] if links else None})
    return licences


def zenodo_licences(row):
    """Return the licence of Zenodo's own DataCite record when it is the one Zenodo's id names, else the id."""
    own = read_licence_text(row["source_licence"])
    datacite = read_licence_text(row["datacite_licence"])
    if len(own) == 1 and len(datacite) == 1 and same_licence(own[0]["name"] or "", datacite[0]):
        return datacite
    return own


def same_licence(licence_id, entry):
    """
    Return True when a DataCite licence entry is the licence a Zenodo id
    names: a Creative Commons id ("cc-by-nc-sa-4.0") must have its path
    (creativecommons.org/licenses/by-nc-sa/4.0) in the link; any other id
    ("mit-license", "eupl-1.2") its first word in the name or link.
    """
    text = f"{entry['name'] or ''} {entry['uri'] or ''}".lower()
    creative = re.match(r"^cc-([a-z-]+)-(\d\.\d)$", licence_id)
    if creative:
        return f"creativecommons.org/licenses/{creative.group(1)}/{creative.group(2)}" in text
    if licence_id.startswith("cc"):
        return False
    return bool(licence_id) and licence_id.split("-")[0] in text


def api_rows(table, shown):
    """Return the rows for the datasets the API check reached (every row of the table not in not_checked)."""
    rows = []
    for _, row in table.iterrows():
        source = row["source_access"]
        access = CHECK_ACCESS.get(source)
        note = None
        if source == "restricted" and row["catalogue"] == "BC Data Catalogue":
            audience = re.search(r"download_audience ([^,]+)", row["note"])
            note = f"download_audience {audience.group(1)}" if audience else None
            access = BC_AUDIENCE.get(audience.group(1), "restricted") if audience else "restricted"
        elif access is not None and row["note"]:
            note = row["note"]
        until = None
        if access in DATED:
            found = re.match(r"^until (\d{4}-\d{2}-\d{2})$", row["source_embargo"])
            until = found.group(1) if found else None
        if row["source_licence"] in ("", "(not given)"):
            licences = None
        elif row["platform"] == "Zenodo":
            licences = zenodo_licences(row)
        else:
            licences = read_licence_text(row["source_licence"])
        removed = {"yes": False, "no": True}.get(row["source_exists"])
        on_open_canada = row["checked_with"].startswith("open.canada.ca")
        how = "DataCite" if row["checked_with"].startswith("DataCite only") else "source API"
        rows.append({
            "dataset_id": row["id"], "catalogue_checked": OPEN_CANADA_NAME if on_open_canada else row["catalogue"],
            "checked_on": CHECKED_ON, "checked_how": how, "access": access, "access_until": until,
            "access_note": note if access else None,
            "access_matches_record": matches_record(record_access(shown.at[row["id"], "licences"]), access),
            "licences": licences, "removed": removed,
        })
    return rows


def hand_access(row):
    """
    Return the access a hand check found: by catalogue, from Polar's access
    constraint, or open for FRDR, the Water Hub and PANGAEA (stopping when
    one of those does not say Open, or the catalogue is not known).
    """
    catalogue = row["catalogue"]
    if catalogue == POLAR:
        return POLAR_ACCESS[re.match(r"^(\w+)", row["source_access"]).group(1)]
    if catalogue.endswith(FRDR_SUFFIX) or catalogue in OPEN_ONLY:
        if not row["source_access"].startswith("Open"):
            raise SystemExit(f"ERROR: a {catalogue} hand check that does not say Open: {row['link_checked']}")
        return "open"
    if catalogue not in HAND_ACCESS:
        raise SystemExit(f"ERROR: a hand check from a catalogue this script does not know: {catalogue}")
    return HAND_ACCESS[catalogue]


def hand_licence(text):
    """
    Return a hand check's licence as {name, uri}: the first web address in
    it, and the text before a closing note in brackets ("(termsOfUse in
    Dataverse JSON)"), unless the brackets hold the licence's short name
    ("(CC BY 4.0)").
    """
    links = URL.findall(text)
    note = re.search(r"\s*\(([^()]*)\)\s*$", text)
    name = text[:note.start()] if note and not note.group(1).startswith("CC") else text
    return {"name": name.strip(), "uri": links[0] if links else None}


def hand_dataset(row, by_link, shown):
    """
    Return the shown dataset id a hand check is about: by record id for the
    Water Hub and PANGAEA, by link for the rest. Stops when no shown dataset
    has it.
    """
    prefix = BY_RECORD_ID.get(row["catalogue"])
    if prefix is not None:
        rid = prefix + row["record_id"].removeprefix("doi:")
        if rid not in shown.index:
            raise SystemExit(f"ERROR: no shown dataset has the id {rid}")
        return rid
    rid = by_link.get(row["link_checked"].replace("http://", "https://"))
    if rid is None:
        raise SystemExit(f"ERROR: no shown dataset has the link {row['link_checked']}")
    return rid


def hand_rows(hand, shown):
    """Return the rows of Lucia's hand checks, matched to the shown datasets by record id or link."""
    by_link = {link.replace("http://", "https://"): rid for rid, link in shown["link"].items()}
    rows = []
    for _, row in hand.iterrows():
        rid = hand_dataset(row, by_link, shown)
        access = hand_access(row)
        rows.append({
            "dataset_id": rid,
            "catalogue_checked": HAND_CATALOGUE.get(row["catalogue"], shown.at[rid, "source_name"]),
            "checked_on": (FRDR_CHECKED_ON if row["catalogue"].endswith(FRDR_SUFFIX)
                           else HAND_CHECKED_ON.get(row["catalogue"], CHECKED_ON)),
            "checked_how": "by hand", "access": access, "access_until": None, "access_note": row["source_access"],
            "access_matches_record": matches_record(record_access(shown.at[rid, "licences"]), access),
            "licences": [hand_licence(row["source_licence"])],
            "removed": not row["still_exists"].lower().startswith("yes"),
        })
    return rows


def build(table, not_checked, hand, shown):
    """
    Return the output rows: the API check's checked datasets, each replaced
    by the hand check of the same dataset when there is one, then the hand
    checks of datasets the API check did not reach.
    """
    table = table[~table["id"].isin(not_checked["id"])]
    unknown = sorted(set(table["id"]) - set(shown.index))
    if unknown:
        raise SystemExit(f"ERROR: the table has datasets the site does not show, for example {unknown[:3]}")
    by_hand = hand_rows(hand, shown)
    ids = [row["dataset_id"] for row in by_hand]
    if len(ids) != len(set(ids)):
        raise SystemExit("ERROR: a dataset is checked twice by hand")
    return [row for row in api_rows(table, shown) if row["dataset_id"] not in set(ids)] + by_hand


def main():
    """Read the check's files and the shown datasets, and write the parquet file."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--table", default=DEFAULT_TABLE)
    parser.add_argument("--not-checked", default=DEFAULT_NOT_CHECKED)
    parser.add_argument("--hand", default=DEFAULT_HAND)
    parser.add_argument("--datasets", default=DEFAULT_DATASETS)
    parser.add_argument("--out", default=DEFAULT_OUT)
    settings.add_set_option(parser)
    args = parser.parse_args()
    args.table = settings.require_results(args.table, "The source check table (source_check_table.csv)", "--table")
    args.not_checked = settings.require_results(args.not_checked, "The source check's not_checked.csv",
                                                "--not-checked")
    args.hand = settings.require_results(args.hand, f"The hand checks ({settings.SOURCE_CHECK_HAND_FILE})",
                                         "--hand")
    if os.path.exists(args.out):
        raise SystemExit(f"ERROR: {args.out} already exists; move it aside first")

    read = lambda path: pd.read_csv(path, dtype=str, keep_default_na=False)  # noqa: E731
    shown = pd.read_parquet(args.datasets, columns=["id", "link", "source_name", "licences"]).set_index("id")
    rows = build(read(args.table), read(args.not_checked), read(args.hand), shown)
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), args.out)

    frame = pd.DataFrame(rows)
    print(f"wrote {args.out}: {len(frame):,} of {len(shown):,} shown datasets checked")
    print("access:", frame["access"].value_counts(dropna=False).to_dict())
    print("access differs from the record:", (frame["access_matches_record"] == False).sum())  # noqa: E712
    print("removed:", int(frame["removed"].sum()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
