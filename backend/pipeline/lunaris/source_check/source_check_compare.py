"""
What it does: Compares each shown Lunaris dataset's harvested values
  (access, embargo, licence, link, exists, title, date) with the answers
  source_check_fetch.py cached from its original catalogue and from
  DataCite, and writes the table and lists L10 reads. Sends no requests.
When to run: With a new Lunaris harvest, after source_check_fetch.py and
  before L10 (export_dataset_source_checks.py). Last run in November
  2026; a rerun compares embargo dates with the day it runs.
Where it runs: the Mac.
Input:
  - --cache (default raw_cache/ in RESULTS_DIR/SOURCE_CHECK_DIR,
    lunaris_settings.py). Written by source_check_fetch.py.
  - lunaris_datasets.parquet in EXPORT_DIR (now data/lunaris_export/),
    through source_check_common.py. Written by export_lunaris_datasets.py
    (L9).
  - --hand: Lucia's hand checks (SOURCE_CHECK_HAND_FILE, now
    hand_check_2026-11-02.csv in this folder, in git); the datasets with
    a row there are left out of the hand list.
Output: in --out (default RESULTS_DIR/SOURCE_CHECK_DIR, the folder that
  holds the cache):
  - source_check_table.csv (one row per dataset) and not_checked.csv.
    Read by export_dataset_source_checks.py (L10).
  - pages_to_check_by_hand.txt, canwin_not_found.txt and
    report_details.txt, for a person to read (report.txt is written by
    hand from report_details.txt).
Rules:
  1. Each field gets match, mismatch or unknown by the rules in
     README.md ("Rules: access" to "Rules: date"), on the harvested side
     as the site shows it.
  2. DataCite (every DOI) is a second source, in its own columns.
  3. A dataset that could not be checked (no usable API, terms that do
     not allow it, blocked, error, never fetched) is listed in
     not_checked.csv with the reason.
  4. Stops if --out holds any of the five output files already, unless
     --replace; stops when RESULTS_DIR is empty and --cache or --out is
     not given.
Details: below.

Reads the cached API answers of source_check_fetch.py and writes, in the
source check folder, the comparison of harvested and source values (the
rules are in README.md): source_check_table.csv (one row per dataset),
not_checked.csv, pages_to_check_by_hand.txt, canwin_not_found.txt and
report_details.txt (the counts and grouped mismatches; report.txt is
written by hand from it).
Makes no requests.
Copied on 2026-12-17 from lunaris_source_check_2026-11/ in Lucia's Results
folder; only the header, the folder options (it wrote next to itself),
--hand, --replace, --set and "README.md" (now README.md) were changed.

Run, from backend/:
    python pipeline/lunaris/source_check/source_check_compare.py --set RESULTS_DIR=<folder> \
        [--cache <cache folder>] [--out <folder>]
"""

import argparse
import difflib
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import pandas as pd

import source_check_common as common
from source_check_common import settings

DATACITE_NS = {"d": "http://datacite.org/schema/kernel-4"}
# How many examples report_details.txt gives per catalogue and value.
EXAMPLES = 5
FIELDS = ["access", "embargo", "licence", "link", "exists", "title", "date"]
# The source access values that go with a harvested "restricted".
NOT_OPEN = {"some files locked", "restricted", "request only", "embargoed", "not downloadable", "no files"}
# Place names of the city and municipal Open Government Licences, as they
# appear in names or links (checked before BC and Canada).
OGL_PLACES = {
    "vancouver": "Vancouver", "victoria": "Victoria", "surrey": "Surrey", "kelowna": "Kelowna",
    "abbotsford": "Abbotsford", "prince george": "Prince George", "princegeorge": "Prince George",
    "penticton": "Penticton", "port moody": "Port Moody", "portmoody": "Port Moody",
    "new westminster": "New Westminster", "newwestcity": "New Westminster", "maple ridge": "Maple Ridge",
    "mapleridge": "Maple Ridge", "kamloops": "Kamloops", "squamish": "Squamish", "white rock": "White Rock",
    "whiterock": "White Rock", "peachland": "Peachland", "sunshine coast": "Sunshine Coast", "scrd": "Sunshine Coast",
    "north cowichan": "North Cowichan", "nanaimo": "Nanaimo", "manitoba": "Manitoba",
}


# --- Licences ----------------------------------------------------------------

def licence_family(name, uri):
    """Return (family, version) for one licence entry (see README.md), or None when no family fits."""
    text = " ".join(html.unescape(f"{name or ''} {uri or ''}").lower().split())
    flat = text.replace("_", "-")
    if "access only" in flat:
        return ("Access Only", None)
    if "statistics canada open licen" in flat or "licence ouverte de statistique canada" in flat:
        return ("Statistics Canada Open Licence", None)
    if flat.strip() == "custom terms":
        return ("custom terms", None)
    if "pddl" in flat or "public domain dedication and licen" in flat or "opendatacommons.org/licenses/pddl" in flat:
        return ("PDDL", None)
    if "odbl" in flat or "open database licen" in flat:
        return ("ODbL", None)
    if "odc-by" in flat or "opendatacommons.org/licenses/by" in flat or "open data commons attribution" in flat:
        return ("ODC-By", None)
    if "publicdomain/mark" in flat or "public domain mark" in flat:
        return ("CC PDM", None)
    if ("publicdomain/zero" in flat or re.search(r"\bcc[ -]?0\b", flat) or "cc-zero" in flat
            or "creative commons zero" in flat or "public domain dedication" in flat):
        return ("CC0", None)
    path = re.search(r"creativecommons\.org/licenses/([a-z-]+)/(\d\.\d)?", flat)
    if path or re.search(r"\bcc[ -]?by\b", flat) or "creative commons attribution" in flat or (
            flat.strip().startswith("attribution") and ("creativecommons" in flat or "international" in flat)):
        parts = path.group(1).split("-") if path else []
        nc = "nc" in parts or "noncommercial" in flat or "non-commercial" in flat or re.search(r"\bby[ -]nc\b", flat)
        nd = "nd" in parts or "noderiv" in flat or "no derivatives" in flat or re.search(r"\b(?:nc|by)[ -]nd\b", flat)
        sa = "sa" in parts or "sharealike" in flat or "share alike" in flat or re.search(r"\b(?:nc|by)[ -]sa\b", flat)
        family = "CC BY" + ("-NC" if nc else "") + ("-SA" if sa else "") + ("-ND" if nd else "")
        version = path.group(2) if path and path.group(2) else None
        if not version:
            found = re.search(r"\b(\d\.\d)\b", flat)
            version = found.group(1) if found else None
        return (family, version)
    if "open government licen" in flat or re.search(r"\bogl\b", flat) or "ca-ogl-lgo" in flat \
            or "gouvernement ouvert" in flat:
        for key, place in OGL_PLACES.items():
            if key in flat:
                return (f"OGL-{place}", None)
        if "british columbia" in flat or "ogl-bc" in flat or "gov.bc.ca" in flat:
            return ("OGL-BC", None)
        if "canada" in flat or "ca-ogl-lgo" in flat:
            return ("OGL-Canada", None)
        return ("OGL (place not named)", None)
    return None


# How much of a licence text is compared when no family fits.
TEXT_PREFIX = 80


def licence_links(text):
    """Return the web links in a licence entry, written without the scheme, "www." or a trailing slash."""
    links = re.findall(r"https?://[^\s'\"<>]+", text or "")
    return frozenset(re.sub(r"^https?://(www\.)?", "", link).rstrip("/.").lower() for link in links)


def licence_key(name, uri):
    """
    Return a comparable key for one licence entry: (kind, family or text,
    version, links). kind is "family" when a family fits, else "text" with
    the first TEXT_PREFIX characters written the search way (HTML tags
    removed, so a link split between name and URI reads as its words).
    """
    # A name that ends inside an HTML tag ("<a href='") goes on straight into
    # its URI; otherwise the two are separate words.
    name, uri = name or "", uri or ""
    gap = "" if name.rstrip().endswith(("=", "'", '"')) else " "
    joined = html.unescape(name + gap + uri)
    links = licence_links(joined)
    family = licence_family(name, uri)
    if family:
        return ("family", family[0], family[1], links)
    words = common.search_way(re.sub(r"<[^>]+>", " ", joined))
    return ("text", words[:TEXT_PREFIX], None, links)


def licence_label(keys):
    """Return licence keys as short text, for the family columns."""
    return "; ".join(f"{k[1]} {k[2]}".strip() if k[0] == "family" else f"(text) {k[1][:60]}" for k in keys)


def licence_flag(harvested, source):
    """Compare two lists of licence keys (see README.md): match, mismatch or unknown. source None = not given."""
    if source is None:
        return "unknown"
    if not harvested and not source:
        return "match"
    if not harvested or not source:
        return "mismatch"

    def same(a, b):
        """Return True when two keys are the same licence: same family (and version), same text, or a shared link."""
        if a[3] & b[3]:
            return True
        if a[0] != b[0] or a[1] != b[1] or not a[1]:
            return False
        return a[2] is None or b[2] is None or a[2] == b[2]

    if all(any(same(h, s) for s in source) for h in harvested) and all(any(same(s, h) for h in harvested) for s in source):
        return "match"
    if any(k[0] == "text" for k in harvested + source):
        return "unknown"
    return "mismatch"


def pairs_text(pairs):
    """Return licence (name, uri) pairs as one line of text, without HTML tags."""
    return " | ".join(" ".join(re.sub(r"<[^>]+>", " ", html.unescape(f"{name} {uri}")).split())[:200]
                      for name, uri in pairs)


# --- Dates and titles ----------------------------------------------------------

def day_of(value):
    """Return a date value as YYYY-MM-DD, or YYYY when only the year is given, or None."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and value > 10**11:  # ArcGIS milliseconds
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()
    text = str(value).strip()
    match = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if match:
        return match.group(1)
    match = re.match(r"^(\d{4})$", text)
    return match.group(1) if match else None


def date_flag(harvested, candidates):
    """Compare the harvested date with the source's candidate dates: (flag, the label that matched)."""
    days = [(label, day_of(value)) for label, value in candidates]
    days = [(label, day) for label, day in days if day]
    if not days:
        return "unknown", ""
    for label, day in days:
        if day == harvested or (len(day) == 4 and harvested.startswith(day)):
            return "match", label
    return "mismatch", ""


def dates_text(candidates):
    """Return the candidate dates as one line of text."""
    return "; ".join(f"{label}={day_of(value)}" for label, value in candidates if day_of(value))


def title_flag(harvested, source, alternates=()):
    """Compare two titles written the search way, also against the source's other-language titles: (flag, similarity)."""
    if not source:
        return "unknown", None
    a = common.search_way(harvested)
    best = max(round(difflib.SequenceMatcher(None, a, common.search_way(b)).ratio(), 3)
               for b in [source, *alternates] if b)
    exact = any(a == common.search_way(b) for b in [source, *alternates] if b)
    return ("match" if exact else "mismatch"), (1.0 if exact else best)


# --- Access and embargo --------------------------------------------------------

def access_flag(harvested, source):
    """Compare the harvested access code with the source's access value (see README.md)."""
    if source in ("unknown", "withdrawn", None, ""):
        return "unknown"
    if harvested == "open":
        return "match" if source == "open" else "mismatch"
    if harvested == "restricted":
        return "match" if source in NOT_OPEN else "mismatch"
    return "unknown"


def embargo_flag(harvested_access, embargo, source_access):
    """Compare the harvest with the source's embargo (see README.md): match, mismatch, unknown or none."""
    if embargo in ("unknown", None):
        return "unknown"
    if embargo == "none":
        return "none"
    if embargo.startswith("until"):
        return "match" if harvested_access == "restricted" else "mismatch"
    if embargo.startswith("ended"):
        if harvested_access == "restricted" and source_access == "open":
            return "mismatch"
        return "match"
    return "unknown"


def embargo_from(dates, today):
    """Return the embargo text from a list of embargo end dates: none, until <latest> or ended <latest>."""
    dates = sorted(d for d in dates if d)
    if not dates:
        return "none"
    active = [d for d in dates if d > today]
    return f"until {active[-1]}" if active else f"ended {dates[-1]}"


# --- Reading each platform's answer --------------------------------------------

def blank():
    """Return an empty source reading: every value unknown."""
    return {"exists": "unknown", "access": "unknown", "embargo": "unknown", "licence": None, "title": "",
            "dates": [], "note": ""}


def gone(note):
    """Return the reading of an answer that says the dataset is not there."""
    reading = blank()
    reading.update(exists="no", access="withdrawn", note=note)
    return reading


def read_borealis(answer, today):
    """Read a Borealis (Dataverse) version answer."""
    body = common.as_json(answer) or {}
    if answer["status"] == 404 or body.get("status") == "ERROR":
        return gone(f"Borealis: {body.get('message', 'not found')}"[:200])
    data = body.get("data") or {}
    reading = blank()
    if data.get("versionState") == "DEACCESSIONED":
        reading.update(exists="no", access="withdrawn",
                       note=f"deaccessioned: {data.get('deaccessionNote') or ''}"[:200])
    else:
        reading["exists"] = "yes"
        files = data.get("files") or []
        embargo_dates = [(f.get("dataFile") or {}).get("embargo", {}).get("dateAvailable") for f in files]
        active = [d for d in embargo_dates if d and d > today]
        locked = [f for f, d in zip(files, embargo_dates) if f.get("restricted") or (d and d > today)]
        if not files:
            access = "no files"
        elif len(locked) == len(files):
            access = "embargoed" if active else "restricted"
        elif locked:
            access = "some files locked"
        else:
            access = "open"
        reading["access"] = access
        reading["embargo"] = embargo_from(embargo_dates, today)
        notes = [f"{len(locked)} of {len(files)} files locked"] if files else ["no files"]
        if data.get("termsOfAccess"):
            notes.append(f"terms of access: {' '.join(str(data['termsOfAccess']).split())[:120]}")
        reading["note"] = "; ".join(notes)
    licence = data.get("license")
    if licence:
        reading["licence"] = [(licence.get("name") or "", licence.get("uri") or "")]
    elif data.get("termsOfUse"):
        reading["licence"] = [(" ".join(re.sub(r"<[^>]+>", " ", html.unescape(str(data["termsOfUse"]))).split()), "")]
    else:
        reading["licence"] = []
    fields = ((data.get("metadataBlocks") or {}).get("citation") or {}).get("fields") or []
    by_name = {field.get("typeName"): field.get("value") for field in fields}
    reading["title"] = by_name.get("title") or ""
    reading["dates"] = [("publicationDate", data.get("publicationDate")), ("releaseTime", data.get("releaseTime")),
                        ("distributionDate", by_name.get("distributionDate") or data.get("distributionDate"))]
    return reading


def read_dryad(answer, today):
    """Read a Dryad API answer."""
    if answer["status"] in (404, 410):
        reading = blank()
        reading.update(exists="no", note="Dryad: not found or not public (Dryad hides datasets that are not public)")
        return reading
    body = common.as_json(answer) or {}
    reading = blank()
    status = (body.get("curationStatus") or "").lower()
    reading["exists"] = "no" if "withdrawn" in status else "yes"
    if "withdrawn" in status:
        reading["access"] = "withdrawn"
    elif "embargo" in status:
        reading["access"] = "embargoed"
    elif body.get("visibility") == "public":
        reading["access"] = "open"
    reading["embargo"] = "unknown"
    reading["licence"] = [("", body.get("license") or "")] if body.get("license") else []
    reading["title"] = body.get("title") or ""
    reading["dates"] = [("publicationDate", body.get("publicationDate"))]
    reading["note"] = f"curationStatus {body.get('curationStatus')}, visibility {body.get('visibility')}"
    return reading


def read_zenodo(answer, today):
    """Read a Zenodo record answer."""
    if answer["status"] in (404, 410):
        return gone(f"Zenodo: HTTP {answer['status']}")
    body = common.as_json(answer) or {}
    meta = body.get("metadata") or {}
    reading = blank()
    reading["exists"] = "yes"
    right = meta.get("access_right")
    reading["access"] = {"open": "open", "embargoed": "embargoed", "restricted": "request only",
                         "closed": "restricted"}.get(right, "unknown")
    reading["embargo"] = embargo_from([meta.get("embargo_date")], today)
    licence = meta.get("license") or {}
    reading["licence"] = [(licence.get("id") or "", "")] if licence.get("id") else []
    reading["title"] = meta.get("title") or body.get("title") or ""
    reading["dates"] = [("publication_date", meta.get("publication_date")), ("created", body.get("created"))]
    reading["note"] = f"access_right {right}"
    return reading


def read_datacite_xml(answer, today):
    """Read PANGAEA's DataCite XML."""
    if answer["status"] in (404, 410):
        return gone(f"PANGAEA: HTTP {answer['status']}")
    try:
        root = ET.fromstring(answer.get("body") or "")
    except ET.ParseError:
        reading = blank()
        reading["note"] = "PANGAEA: the answer is not DataCite XML"
        return reading
    reading = blank()
    reading["exists"] = "yes"
    rights = [(r.text or "", r.get("rightsURI") or "") for r in root.findall("d:rightsList/d:rights", DATACITE_NS)]
    reading["access"], reading["embargo"] = access_from_rights(rights, [], today)
    reading["licence"] = [(n, u) for n, u in rights if not (u.startswith(common.ACCESS_PREFIX) and not n)]
    title = root.find("d:titles/d:title", DATACITE_NS)
    reading["title"] = title.text if title is not None else ""
    year = root.find("d:publicationYear", DATACITE_NS)
    reading["dates"] = [(f"date {d.get('dateType')}", d.text) for d in root.findall("d:dates/d:date", DATACITE_NS)]
    reading["dates"].append(("publicationYear", year.text if year is not None else None))
    return reading


def access_from_rights(rights, dates, today):
    """Return (access, embargo) from DataCite rights entries and dates (see README.md, DataCite)."""
    codes = {u[len(common.ACCESS_PREFIX):] for n, u in rights if u.startswith(common.ACCESS_PREFIX)}
    # A future Available date is an embargo end; a past one may be just the
    # release date, so it says nothing about an embargo.
    future = [day_of(d) for t, d in dates if t == "Available" and day_of(d) and len(day_of(d)) == 10 and day_of(d) > today]
    embargo = f"until {max(future)}" if future else "unknown"
    if "embargoedAccess" in codes or future:
        return "embargoed", embargo
    if "openAccess" in codes:
        return "open", embargo
    if codes & {"restrictedAccess", "closedAccess", "metadataOnlyAccess"}:
        return "restricted", embargo
    return "unknown", embargo


def find_dates(record):
    """Return (label, value) for every date in a CKAN record whose field or type holds "publi" or "issued"."""
    found = []

    def walk(value, path):
        """Look through nested values for date-like text under a publication or issued label."""
        if isinstance(value, dict):
            label = " ".join(str(value.get(k, "")) for k in ("type", "key", "date_type", "role")).lower()
            for key, item in value.items():
                walk(item, f"{path}.{key}" if path else key)
                if isinstance(item, str) and re.search(r"publi|issued", label) and day_of(item):
                    found.append((f"{path} ({label.strip()})", item))
        elif isinstance(value, list):
            for item in value:
                walk(item, path)
        elif isinstance(value, str) and re.search(r"publi|issued", path.lower()) and day_of(value):
            found.append((path, value))

    walk(record, "")
    unique = []
    for label, value in found:
        if (label, value) not in unique:
            unique.append((label, value))
    return unique[:6]


def access_fields(record, today):
    """Return (access, embargo, note) from any CKAN field whose name holds "access" or "embargo" (CanWIN, CIOOS)."""
    items = [(k, v) for k, v in record.items() if re.search(r"access|embargo", k, re.I)]
    items += [(e.get("key", ""), e.get("value")) for e in record.get("extras") or []
              if re.search(r"access|embargo", e.get("key", ""), re.I)]
    access, embargo_dates = "unknown", []
    for key, value in items:
        text = " ".join(str(value).split()).lower()
        if "embargo" in key.lower():
            embargo_dates += [day_of(text)] if day_of(text) and len(day_of(text)) == 10 else []
        elif re.search(r"\b(open|public)\b", text):
            access = "open"
        elif re.search(r"restricted|request|private", text):
            access = "restricted"
    embargo = embargo_from(embargo_dates, today) if embargo_dates else "unknown"
    if embargo.startswith("until"):
        access = "embargoed"
    note = "; ".join(f"{k}={' '.join(str(v).split())[:60]}" for k, v in items)
    return access, embargo, note


def read_ckan(answer, platform, today):
    """Read a CKAN package_show answer (BC Data Catalogue, Open Canada, Hakai, CanWIN, CIOOS)."""
    body = common.as_json(answer) or {}
    if answer["status"] == 404:
        return gone(f"{platform}: package_show says Not found")
    if answer["status"] == 403:
        return gone(f"{platform}: 403 (deleted or private; CKAN does not tell them apart)")
    record = body.get("result") or {}
    reading = blank()
    archived = str(record.get("publish_state", "")).upper() == "ARCHIVED"
    reading["exists"] = "no" if record.get("state") == "deleted" or archived or record.get("private") else "yes"
    title, url = record.get("license_title") or "", record.get("license_url") or ""
    # CKAN's placeholders for no licence count as none, as the harvest's "None" does.
    if not url and title.strip().lower() in ("none", "license not specified", "notspecified"):
        title = ""
    reading["licence"] = [(title, url)] if (title or url) else []
    reading["title"] = record.get("title") or ""
    translated = record.get("title_translated")
    reading["alt_titles"] = [t for t in translated.values() if isinstance(t, str)] if isinstance(translated, dict) else []
    reading["dates"] = [("metadata_created", record.get("metadata_created"))]
    notes = [f"state {record.get('state')}"]
    if platform == "BC Data Catalogue":
        audience = record.get("download_audience") or ""
        reading["access"] = {"Public": "open", "Not downloadable": "not downloadable"}.get(audience, "unknown")
        if audience in ("Government", "Government and Business BCeID", "Named users"):
            reading["access"] = "restricted"
        reading["dates"] = [("record_publish_date", record.get("record_publish_date"))] + reading["dates"] + [
            (f"dates ({d.get('type')})", d.get("date")) for d in record.get("dates") or [] if isinstance(d, dict)]
        notes.append(f"download_audience {audience}, view_audience {record.get('view_audience')}, "
                     f"publish_state {record.get('publish_state')}")
        reading["embargo"] = "unknown"
    elif platform == "Open Canada":
        restrictions = record.get("restrictions")
        reading["access"] = "unknown" if not restrictions else ("open" if restrictions == "unrestricted" else "restricted")
        reading["dates"] = [("date_published", record.get("date_published"))] + reading["dates"]
        notes.append(f"restrictions {restrictions}")
        reading["embargo"] = "unknown"
        if not reading["title"] and isinstance(record.get("title_translated"), dict):
            reading["title"] = record["title_translated"].get("en", "")
    elif platform == "Hakai":
        text = " ".join(str(record.get(k, "")) for k in ("notes", "notes_translated")).lower()
        asks = "request" in text and ("form" in text or "permission" in text)
        reading["access"] = "request only" if asks else "unknown"
        reading["dates"] += find_dates(record)
        reading["embargo"] = "unknown"
    else:  # CanWIN, CIOOS
        reading["access"], reading["embargo"], found = access_fields(record, today)
        reading["dates"] += find_dates(record)
        if found:
            notes.append(f"access fields: {found}")
    reading["note"] = "; ".join(notes)
    return reading


def read_vancouver(answer, today):
    """Read a City of Vancouver (Opendatasoft) answer."""
    if answer["status"] in (404, 410):
        return gone("City of Vancouver: not found (deleted or not public)")
    body = common.as_json(answer) or {}
    meta = (body.get("metas") or {}).get("default") or {}
    reading = blank()
    reading["exists"] = "yes"
    reading["access"] = "open" if body.get("data_visible") else "unknown"
    reading["embargo"] = "unknown"
    reading["licence"] = [(meta.get("license") or "", meta.get("license_url") or "")] \
        if (meta.get("license") or meta.get("license_url")) else []
    reading["title"] = meta.get("title") or ""
    reading["dates"] = [("modified", meta.get("modified")), ("data_processed", meta.get("data_processed")),
                        ("metadata_processed", meta.get("metadata_processed"))]
    reading["note"] = f"data_visible {body.get('data_visible')}, has_records {body.get('has_records')}"
    return reading


def read_arcgis(answer, today):
    """Read an ArcGIS item answer (errors come inside a normal answer)."""
    body = common.as_json(answer) or {}
    if "error" in body:
        error = body["error"]
        return gone(f"ArcGIS: {error.get('code')} {error.get('messageCode', '')} {error.get('message', '')}".strip())
    reading = blank()
    reading["exists"] = "yes"
    access = body.get("access")
    reading["access"] = "open" if access == "public" else ("restricted" if access in ("org", "shared", "private") else "unknown")
    reading["embargo"] = "unknown"
    info = body.get("licenseInfo") or ""
    link = re.search(r"href=['\"]\s*([^'\"]+)", info)
    text = " ".join(re.sub(r"<[^>]+>", " ", html.unescape(info)).split())
    reading["licence"] = [(text[:300], link.group(1).strip() if link else "")] if (text or link) else []
    reading["title"] = body.get("title") or ""
    reading["dates"] = [("created", body.get("created")), ("modified", body.get("modified"))]
    reading["note"] = f"access {access}, type {body.get('type')}"
    return reading


def read_datacite(answer, today):
    """Read a DataCite REST API answer (the second source, and the only one for FRDR and DataStream)."""
    if answer["status"] == 404:
        reading = blank()
        reading.update(exists="no", note="DataCite: 404 (the DOI is not findable)")
        return reading
    body = common.as_json(answer) or {}
    attributes = (body.get("data") or {}).get("attributes") or {}
    reading = blank()
    reading["state"] = attributes.get("state") or ""
    reading["exists"] = "yes" if reading["state"] == "findable" else ("no" if reading["state"] else "unknown")
    rights = [(r.get("rights") or "", r.get("rightsUri") or "") for r in attributes.get("rightsList") or []]
    dates = [(d.get("dateType"), d.get("date")) for d in attributes.get("dates") or []]
    reading["access"], reading["embargo"] = access_from_rights(rights, dates, today)
    reading["licence"] = [(n, u) for n, u in rights if not (u.startswith(common.ACCESS_PREFIX) and not n)]
    titles = attributes.get("titles") or []
    reading["title"] = titles[0].get("title", "") if titles else ""
    reading["dates"] = [(f"date {t}", d) for t, d in dates] + [("publicationYear", attributes.get("publicationYear")),
                                                                ("published", attributes.get("published"))]
    reading["note"] = f"DataCite state {reading['state']}"
    return reading


def read_canwin_copy(answer, has_job, missing, today):
    """
    Return (reading, checked_with) for a CanWIN dataset, read from the
    open.canada.ca record of the same id (see README.md, follow-up). The
    reading is None when the id is CanWIN's own, open.canada.ca does not
    find it, or the request has no usable answer (missing says why).
    """
    if not has_job:
        return None, "not checked: CanWIN's own id, not an open.canada.ca id (CanWIN is not contacted)"
    if answer is None:
        return None, missing
    status = answer.get("status")
    if status == 404:
        return None, "not found on open.canada.ca (package_show says Not found); CanWIN is not contacted"
    if status is None or status >= 500 or (answer.get("error") and status < 400):
        return None, f"error: {answer.get('error') or status}"
    return read_ckan(answer, "Open Canada", today), "open.canada.ca CKAN package_show (same id as the CanWIN copy)"


def read_canwin_record(answer, today):
    """
    Read one of CanWIN's own records (second follow-up, see README.md):
    CanWIN keeps the licence in Rights and rightsURI and the embargo in
    embargoDate; its general accessTerms and useTerms go in the note only.
    """
    record = (common.as_json(answer) or {}).get("result") or {}
    reading = blank()
    reading["exists"] = "no" if record.get("state") == "deleted" or record.get("private") else "yes"
    title, url = record.get("license_title") or "", record.get("license_url") or ""
    if not url and title.strip().lower() in ("none", "license not specified", "notspecified"):
        title = ""
    if not (title or url):
        title, url = record.get("Rights") or "", record.get("rightsURI") or ""
    reading["licence"] = [(title, url)] if (title or url) else []
    embargo = day_of(record.get("embargoDate"))
    if "embargoDate" not in record:
        reading["embargo"] = "unknown"
    elif not embargo:
        reading["embargo"] = "none"
    else:
        reading["embargo"] = f"until {embargo}" if embargo > today else f"ended {embargo}"
    if embargo and embargo > today:
        reading["access"] = "embargoed"
    elif record.get("private"):
        reading["access"] = "restricted"
    elif not record.get("resources"):
        reading["access"] = "no files"
    else:
        reading["access"] = "open"
    reading["title"] = record.get("title") or ""
    translated = record.get("title_translated")
    reading["alt_titles"] = [t for t in translated.values() if isinstance(t, str)] if isinstance(translated, dict) else []
    dates = [("metadata_created", record.get("metadata_created")),
             (f"Date ({record.get('dateType') or 'no type'})", record.get("Date")),
             ("PublicationYear", record.get("PublicationYear"))] + find_dates(record)
    reading["dates"] = [d for i, d in enumerate(dates) if d not in dates[:i]]
    short = lambda value: " ".join(str(value or "").split())[:80]
    reading["note"] = (f"state {record.get('state')}, private {record.get('private')}, "
                       f"{len(record.get('resources') or [])} resources; licenceType {record.get('licenceType')}; "
                       f"rightsIdentifier {record.get('rightsIdentifier')}; accessTerms: {short(record.get('accessTerms'))}; "
                       f"useTerms: {short(record.get('useTerms'))}")
    return reading


def read_canwin_own(answers, missing, today):
    """
    Return (reading, checked_with) for a CanWIN dataset with a name id: the
    name id's answer when found, else the link UUID's (see README.md,
    second follow-up). missing says why a request has no answer.
    """
    for kind, label in (("source", "name id"), ("fallback", "link UUID")):
        answer = answers.get(kind)
        if answer is None:
            return None, (missing(kind) if kind == "source" else
                          "not found by CanWIN's API (name id Not found; link UUID not asked)")
        status = answer.get("status")
        if status == 200 and (common.as_json(answer) or {}).get("success"):
            return read_canwin_record(answer, today), f"CanWIN CKAN package_show ({label})"
        if status != 404:
            return None, f"error: {answer.get('error') or status}"
    return None, "not found by CanWIN's API (name id and link UUID both Not found)"


READERS = {"Borealis": read_borealis, "Dryad": read_dryad, "Zenodo": read_zenodo, "PANGAEA": read_datacite_xml,
           "City of Vancouver": read_vancouver, "ArcGIS": read_arcgis}


def link_reading(answer):
    """Return works, broken or unknown from a doi.org handle answer or a HEAD answer."""
    if answer is None or answer.get("status") is None:
        return "unknown"
    if answer["method"] == "GET":  # doi.org handle API
        code = (common.as_json(answer) or {}).get("responseCode")
        return "works" if code == 1 else ("broken" if code == 100 else "unknown")
    status = answer["status"]
    return "works" if status < 400 else ("broken" if status in (404, 410) else "unknown")


# --- One row per dataset --------------------------------------------------------

def compare_row(row, cache, stopped, today):
    """Return the table row of one dataset."""
    harvested_pairs = common.harvested_licences(row["licences"])
    harvested = {"access": common.harvested_access(row["licences"]), "embargo": "not in the harvest",
                 "licence": pairs_text(harvested_pairs), "link": row["link"], "exists": "listed",
                 "title": row["title"] or "", "date": row["issued"] or ""}
    out = {"id": row["id"], "title": row["title"], "catalogue": row["source_name"],
           "frontend_group": row["frontend_group"], "platform": row["platform"], "link": row["link"]}
    for field in FIELDS:
        out[f"harvested_{field}"] = harvested[field]
        out[f"source_{field}"] = ""
        out[f"{field}_flag"] = "unknown"
    out.update(title_similarity="", date_matched_on="", harvested_licence_family="", source_licence_family="",
               datacite_state="", datacite_access="", datacite_licence="", datacite_title="", datacite_date="",
               note="")
    for field in ("access", "licence", "exists", "title", "date"):
        out[f"datacite_{field}_flag"] = ""
    harvested_keys = [licence_key(n, u) for n, u in harvested_pairs]
    out["harvested_licence_family"] = licence_label(harvested_keys)

    if row["source"] in common.NOT_CHECKED:
        out["checked_with"] = common.NOT_CHECKED[row["source"]]
        return out

    jobs = common.jobs_for(row, cache)
    answers = {kind: common.read_cached(cache, method, url) for kind, (method, url) in jobs.items()}

    def why_missing(kind):
        """Return why a request has no answer: the site was stopped, or it was never made."""
        host = common.host_of(jobs[kind][1])
        return f"site stopped: {stopped[host].removeprefix('stopped: ')}" if host in stopped else "not fetched"

    datacite = read_datacite(answers["datacite"], today) if answers.get("datacite") else None
    if datacite:
        flags = fill_from(out, harvested, harvested_keys, datacite, prefix="datacite_")
        out["datacite_state"] = datacite.get("state", "")

    source_host = common.host_of(jobs["source"][1]) if "source" in jobs else None
    if row["platform"] in ("FRDR", "DataStream"):
        reading, out["checked_with"] = datacite, ("DataCite only (FRDR terms ban automated access to its site)"
                                                  if row["platform"] == "FRDR" else "DataCite only (no DataStream key)")
        if datacite is None:
            out["checked_with"] = why_missing("datacite")
    elif row["platform"] == "CanWIN" and common.open_canada_id(row):
        reading, out["checked_with"] = read_canwin_copy(answers.get("source"), True, why_missing("source"), today)
    elif row["platform"] == "CanWIN" and stopped.get(common.CANWIN, "").startswith("blocked"):
        # CanWIN blocked us: none of its answers is trusted.
        reading, out["checked_with"] = None, f"site stopped: {stopped[common.CANWIN]}"
    elif row["platform"] == "CanWIN":
        reading, out["checked_with"] = read_canwin_own(answers, why_missing, today)
    elif source_host in common.CAREFUL_SITES and source_host in stopped:
        # CanWIN or CIOOS stopped: none of their answers is trusted.
        reading = None
        out["checked_with"] = why_missing("source")
    elif "source" in answers and answers["source"] is not None:
        answer = answers["source"]
        status = answer.get("status")
        if status is None or status >= 500 or (answer.get("error") and status < 400):
            reading = None
            out["checked_with"] = f"error: {answer.get('error') or answer.get('status')}"
        elif row["platform"] in READERS:
            reading = READERS[row["platform"]](answer, today)
            out["checked_with"] = f"{row['platform']} API"
        else:
            reading = read_ckan(answer, row["platform"], today)
            out["checked_with"] = f"{row['platform']} CKAN package_show"
    else:
        reading = None
        out["checked_with"] = why_missing("source") if "source" in jobs else "no source request"

    if reading:
        fill_from(out, harvested, harvested_keys, reading, prefix="")
        out["note"] = reading.get("note", "")
    link_answer = answers.get("link")
    if "link" in jobs:
        out["source_link"] = link_reading(link_answer) if link_answer else why_missing("link")
        out["link_flag"] = {"works": "match", "broken": "mismatch"}.get(out["source_link"], "unknown")
        if row["platform"] == "CanWIN":
            # The site links to the CanWIN page, which is not requested.
            out["source_link"] = f"CanWIN page not requested; open.canada.ca page of the same id: {out['source_link']}"
            out["link_flag"] = "unknown"
    else:
        out["source_link"] = "not tested (no web page requests to this site)"
    return out


def fill_from(out, harvested, harvested_keys, reading, prefix):
    """Fill the source values and flags of one row from a reading, in the plain columns or the datacite_ ones."""
    source_keys = None if reading["licence"] is None else [licence_key(n, u) for n, u in reading["licence"]]
    title_result, similarity = title_flag(harvested["title"], reading["title"], reading.get("alt_titles", ()))
    date_result, matched_on = date_flag(harvested["date"], reading["dates"])
    values = {
        "access": (reading["access"], access_flag(harvested["access"], reading["access"])),
        "licence": ("(not given)" if reading["licence"] is None else pairs_text(reading["licence"]),
                    licence_flag(harvested_keys, source_keys)),
        "exists": (reading["exists"], {"yes": "match", "no": "mismatch"}.get(reading["exists"], "unknown")),
        "title": (reading["title"], title_result),
        "date": (dates_text(reading["dates"]), date_result),
    }
    if prefix:
        for field, (value, flag) in values.items():
            out[f"datacite_{field}"] = value if field in ("access", "licence", "title", "date") else out.get(f"datacite_{field}", "")
            out[f"datacite_{field}_flag"] = flag
        return values
    for field, (value, flag) in values.items():
        out[f"source_{field}"] = value
        out[f"{field}_flag"] = flag
    out["source_embargo"] = reading["embargo"]
    out["embargo_flag"] = embargo_flag(harvested["access"], reading["embargo"], reading["access"])
    out["title_similarity"] = similarity if similarity is not None else ""
    out["date_matched_on"] = matched_on
    out["source_licence_family"] = "" if source_keys is None else licence_label(source_keys)
    return values


# --- Writing ------------------------------------------------------------------

def polar_record_id(link):
    """Return the doi_id of a Polar Data Catalogue search link (the record number to search for)."""
    return (parse_qs(urlsplit(link).query).get("doi_id") or [""])[0]


# Lucia's hand checks, and the groups the hand list sums them up in, with
# the day each group was checked.
HAND_CHECK_FILE = settings.SOURCE_CHECK_HAND
HAND_GROUPS = {"Polar Data Catalogue": "2 November 2026", "Abacus": "2 November 2026",
               "cIRcle (UBC Library)": "2 November 2026", "FRDR": "3 November 2026",
               "Columbia Basin Water Hub (CanWIN copies)": "3 November 2026", "PANGAEA": "3 November 2026"}


def hand_group(catalogue):
    """Return the HAND_GROUPS group of a hand check's catalogue label; stop on a label not known."""
    if catalogue == "CanWIN (own datasets)":
        return "Columbia Basin Water Hub (CanWIN copies)"
    if catalogue.endswith("(FRDR)"):
        return "FRDR"
    if catalogue.startswith("Abacus"):
        return "Abacus"
    if catalogue in HAND_GROUPS:
        return catalogue
    raise SystemExit(f"ERROR: a hand check from a catalogue the hand list does not know: {catalogue}")


def hand_checked_ids(hand, datasets):
    """
    Return the ids of the datasets with a hand check row: by record id for
    the Water Hub copies (the CanWIN name id) and PANGAEA (doi:10.1594/...),
    by link for the rest, as the site's export matches them.
    """
    by_link = {link.replace("http://", "https://"): rid for rid, link in zip(datasets["id"], datasets["link"])}
    ids = set()
    for _, row in hand.iterrows():
        if row["catalogue"] == "CanWIN (own datasets)":
            ids.add(f"oai:{common.CANWIN}:{row['record_id']}")
        elif row["catalogue"] == "PANGAEA":
            ids.add("oai:pangaea.de:" + row["record_id"].removeprefix("doi:"))
        else:
            rid = by_link.get(row["link_checked"].replace("http://", "https://"))
            if rid is not None:
                ids.add(rid)
    return ids


def write_hand_list(datasets, path, checked_nowhere=None, hand=None):
    """
    Write pages_to_check_by_hand.txt: the datasets still to check by hand,
    leaving out every dataset with a row in Lucia's hand checks (hand, read
    from HAND_CHECK_FILE when not given): the PANGAEA datasets (their access
    is not in PANGAEA's metadata), the CanWIN copies of Columbia Basin Water
    Hub records in checked_nowhere (the ids of the datasets not checked),
    and the datasets of Polar Data Catalogue, Abacus and cIRcle. When none is
    left it says so. Then the hand-checked groups, with their counts and days.
    """
    if hand is None:
        hand = pd.read_csv(HAND_CHECK_FILE, dtype=str, keep_default_na=False)
    datasets = datasets[~datasets["id"].isin(hand_checked_ids(hand, datasets))]
    sections = []
    pangaea = datasets[datasets["source"] == "pangaea.de"].sort_values("title")
    if len(pangaea):
        lines = [f"PANGAEA (access not in the metadata the check reads; Lunaris marks every record restricted): "
                 f"{len(pangaea)}", ""]
        for _, row in pangaea.iterrows():
            lines += [f"- {row['title']}", f"  link: {row['link']}", ""]
        sections.append(lines)
    canwin = datasets[(datasets["source"] == common.CANWIN)
                      & datasets.apply(lambda row: common.open_canada_id(row) is None, axis=1)]
    canwin = canwin[canwin["id"].isin(checked_nowhere or set())].sort_values("title")
    if len(canwin):
        lines = [f"Columbia Basin Water Hub copies (terms prohibit crawling; Lucia checks by hand, see "
                 f"cbwh_pages_to_check.txt): {len(canwin)}", ""]
        for _, row in canwin.iterrows():
            lines += [f"- {row['title']}", f"  record id: {common.canwin_record_id(row)}",
                      f"  CanWIN link: {row['link']}", ""]
        sections.append(lines)
    for source, heading in (("polardata.ca", "Polar Data Catalogue (terms need formal authorization for API use)"),
                            ("abacus.library.ubc.ca-dataverse-statcan-public", "Abacus: Statistics Canada public files (UBC only)"),
                            ("abacus.library.ubc.ca-dataverse-abacus-open", "Abacus Open Data (UBC only)"),
                            ("circle.library.ubc.ca", "cIRcle, UBC Library (bot-checked; API key needed)")):
        rows = datasets[datasets["source"] == source]
        if not len(rows):
            continue
        lines = [f"{heading}: {len(rows)}", ""]
        for _, row in rows.iterrows():
            lines.append(f"- {row['title']}")
            lines.append(f"  link: {row['link']}")
            if source == "polardata.ca":
                lines.append(f"  record id (doi_id): {polar_record_id(row['link'])}; search for the title above")
            lines.append(f"  harvested access: {common.harvested_access(row['licences']) or '(none)'}; "
                         f"licence: {pairs_text(common.harvested_licences(row['licences'])) or '(none)'}; "
                         f"published {row['issued']}")
            lines.append("")
        sections.append(lines)

    lines = ["Datasets to check by hand", "=========================", ""]
    if sections:
        lines += [f"Not checked by the source check and not yet checked by hand: {len(sections)} groups.", ""]
        lines += [line for section in sections for line in section]
    else:
        lines += ["No datasets are left to check by hand. Lucia checked them all (hand_check_2026-11-02.csv),",
                  "and the site uses her checks.", ""]
    counts = Counter(hand_group(catalogue) for catalogue in hand["catalogue"])
    lines += [f"Checked by hand by Lucia ({len(hand)} datasets):", ""]
    lines += [f"- {group}: {counts[group]}, on {day}" for group, day in HAND_GROUPS.items() if counts[group]]
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


# Why the CanWIN datasets with name ids are not checked by script (see
# README.md, "Columbia Basin Water Hub").
CBWH_REASON = ("These CanWIN records with name ids are copies of Columbia Basin Water Hub records "
               "(data.cbwaterhub.ca). They are not checked by script: the Water Hub's Terms of Use (section "
               "2.7.9) prohibit crawling and scraping. Lucia checks them by hand (hand_check_2026-11-02.csv; "
               "list in cbwh_pages_to_check.txt).")


def id_shape(record):
    """Return what a CanWIN record id looks like: a UUID (with its version digit) or a name."""
    if re.match(common.UUID, record):
        return f"UUID (version {record[14]})"
    if re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", record):
        return "a name in lower case with hyphens (CanWIN's own)"
    return "other"


def write_canwin_list(table, datasets, path):
    """Write canwin_not_found.txt: every CanWIN dataset not checked, with title and link, grouped by what its id looks like."""
    canwin = datasets[datasets["source"] == common.CANWIN]
    rows = table[(table["platform"] == "CanWIN") & (table["reason"] != "")].copy()
    rows["record"] = [common.canwin_record_id({"source": common.CANWIN, "id": i}) for i in rows["id"]]
    rows["shape"] = rows["record"].map(id_shape)
    lines = ["CanWIN datasets not checked anywhere",
             "====================================", "", CBWH_REASON, "",
             "The copies of open.canada.ca records were checked there; the datasets with a name id were",
             "asked of CanWIN's own API (README.md, second follow-up).", "",
             f"{len(rows)} of {len(canwin)} CanWIN datasets. Grouped by what the record id looks like (the part",
             f"after \"oai:{common.CANWIN}:\"), then by why they were not checked.", ""]
    for (shape, reason), group in rows.groupby(["shape", "reason"]):
        lines += [f"{shape}; {reason}: {len(group)}", ""]
        for _, row in group.sort_values("title").iterrows():
            lines.append(f"- {row['title']}")
            lines.append(f"  record id: {row['record']}")
            lines.append(f"  link: {row['link']}")
            lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def reason_group(checked_with):
    """Return the group of a dataset that could not be checked: no API, terms do not allow, blocked or error."""
    text = checked_with.lower()
    if "canwin's own id" in text:
        return "CanWIN's own id (not an open.canada.ca id)"
    if text.startswith("not found by canwin's api"):
        return "not found by CanWIN's API"
    if text.startswith("not found on open.canada.ca"):
        return "CanWIN copy not found on open.canada.ca"
    if text.startswith("not checked"):
        return "terms do not allow (checked by hand instead)" if "terms" in text else "no usable API (checked by hand instead)"
    if "blocked" in text or "not normal ckan" in text or "not json" in text:
        return "blocked"
    if "does not seem to know our ids" in text:
        return "not asked: CanWIN stopped after 20 'Not found' answers in a row"
    if text == "not fetched":
        return "not fetched (no new requests were made for the 2026-11-02 update)"
    if text.startswith("error") or "stopped" in text or "not fetched" in text:
        return "error"
    return ""


# What main writes in --out.
OUTPUTS = ["source_check_table.csv", "not_checked.csv", "pages_to_check_by_hand.txt", "canwin_not_found.txt",
           "report_details.txt"]


def main():
    """Read the cache, compare every dataset, and write the table, the lists and the report."""
    parser = argparse.ArgumentParser(
        description="Compare the cached answers of the Lunaris source check with the harvest (see README.md).")
    parser.add_argument("--cache", default=settings.SOURCE_CHECK_CACHE,
                        help="the cache of source_check_fetch.py (default: raw_cache/ in "
                             "RESULTS_DIR/SOURCE_CHECK_DIR, lunaris_settings.py)")
    parser.add_argument("--out", default=settings.SOURCE_CHECK,
                        help="the folder the table, lists and report go to (default: RESULTS_DIR/SOURCE_CHECK_DIR)")
    parser.add_argument("--hand", default=HAND_CHECK_FILE,
                        help="Lucia's hand checks (default: SOURCE_CHECK_HAND_FILE in lunaris_settings.py)")
    parser.add_argument("--replace", action="store_true", help="write over the output files already in --out")
    settings.add_set_option(parser)
    args = parser.parse_args()
    args.cache = settings.require_results(args.cache, "The cache of source_check_fetch.py", "--cache")
    if not args.out:
        settings.require_results(None, "The folder to write the table and lists to", "--out")
    settings.require_file(args.hand, "The hand checks", "SOURCE_CHECK_HAND_FILE", "--hand")
    there = [name for name in OUTPUTS if os.path.exists(os.path.join(args.out, name))]
    if there and not args.replace:
        raise SystemExit(f"STOPPED: {args.out} already holds {', '.join(there)}; give another --out, "
                         f"or --replace to write over them")
    os.makedirs(args.out, exist_ok=True)
    out = args.out
    hand = pd.read_csv(args.hand, dtype=str, keep_default_na=False)
    today = common.run_date()
    datasets = common.read_datasets()
    stopped = common.read_stopped(args.cache)
    rows = [compare_row(row, args.cache, stopped, today) for _, row in datasets.iterrows()]
    table = pd.DataFrame(rows)
    first = ["id", "title", "catalogue", "frontend_group", "platform", "link", "checked_with"]
    per_field = [c for f in FIELDS for c in (f"harvested_{f}", f"source_{f}", f"{f}_flag")]
    rest = ["title_similarity", "date_matched_on", "harvested_licence_family", "source_licence_family",
            "datacite_state"] + [c for f in ("access", "licence", "exists", "title", "date")
                                 for c in (f"datacite_{f}", f"datacite_{f}_flag")] + ["note"]
    table = table[first + per_field + rest]
    table.to_csv(os.path.join(out, "source_check_table.csv"), index=False)

    table["reason"] = table["checked_with"].map(reason_group)
    not_checked = table[table["reason"] != ""][["reason", "id", "title", "catalogue", "link", "checked_with"]]
    not_checked.sort_values(["reason", "catalogue", "title"]).to_csv(os.path.join(out, "not_checked.csv"), index=False)
    write_hand_list(datasets, os.path.join(out, "pages_to_check_by_hand.txt"), set(not_checked["id"]), hand)
    write_canwin_list(table, datasets, os.path.join(out, "canwin_not_found.txt"))
    write_report(table, not_checked, stopped, args.cache, today, out)
    print(f"wrote the table ({len(table)} rows), not_checked.csv ({len(not_checked)}), pages_to_check_by_hand.txt, "
          f"canwin_not_found.txt and report_details.txt in {out}")
    return 0


def write_report(table, not_checked, stopped, cache, today, out):
    """Write report_details.txt in out: what was checked, the flags by platform, the mismatches by catalogue, and what was not checked."""
    lines = [f"Lunaris source check: details (run {today})", "=" * 47, "",
             f"Datasets: {len(table)}. Raw answers cached in: {cache}", ""]
    checked = table[table["reason"] == ""]
    lines.append(f"Checked against a source: {len(checked)}; not checked: {len(not_checked)}.")
    lines.append("")
    lines.append("Sites stopped during the fetch:")
    lines += [f"  {host}: {reason}" for host, reason in stopped.items()] or ["  none"]
    if common.CANWIN in stopped:
        lines.append(f"  ({common.CANWIN}: this is the stop of its latest run, the second follow-up in README.md)")
    lines.append("")
    canwin = table[table["platform"] == "CanWIN"]
    lines.append(f"CanWIN datasets (follow-ups: copies asked on open.canada.ca, name ids asked of CanWIN): {len(canwin)}")
    lines += [f"  {count:5}  {value}" for value, count in canwin["checked_with"].value_counts().items()]
    lines.append("")
    lines.append("Flags by platform (match / mismatch / unknown; for embargo also none):")
    for field in FIELDS:
        lines.append(f"\n  {field}:")
        counts = checked.groupby("platform")[f"{field}_flag"].value_counts().unstack(fill_value=0)
        for platform, row in counts.iterrows():
            lines.append(f"    {platform:20} " + ", ".join(f"{k} {v}" for k, v in row.items() if v))
    lines.append("")
    lines.append("DataCite as second source (DOIs only), access / licence / exists flags:")
    has_dc = checked[checked["datacite_state"] != ""]
    for field in ("access", "licence", "exists"):
        lines.append(f"  {field}: " + ", ".join(f"{k} {v}" for k, v in has_dc[f"datacite_{field}_flag"].value_counts().items()))
    lines.append("")
    for field, label in (("access", "Access mismatches"), ("exists", "Datasets no longer there"),
                         ("link", "Broken links"), ("embargo", "Embargo mismatches")):
        rows = checked[checked[f"{field}_flag"] == "mismatch"]
        lines.append(f"{label}: {len(rows)} (by catalogue and source value, up to {EXAMPLES} examples each; "
                     f"all in the table where {field}_flag is mismatch)")
        for (catalogue, value), group in rows.groupby(["catalogue", f"source_{field}"]):
            lines.append(f"  {catalogue}, source says {value}: {len(group)}")
            for _, row in group.head(EXAMPLES).iterrows():
                lines.append(f"    - {row['title'][:90]}")
                lines.append(f"      {row['link']}")
                lines.append(f"      harvested: {row[f'harvested_{field}']}; {row['note'][:150]}")
        lines.append("")
    licence = checked[checked["licence_flag"] == "mismatch"]
    lines.append(f"Licence mismatches: {len(licence)} (by catalogue, with the families compared)")
    for (catalogue, h, s), group in licence.groupby(["catalogue", "harvested_licence_family", "source_licence_family"]):
        lines.append(f"  {catalogue}: harvested [{h or 'none'}] vs source [{s or 'none'}]: {len(group)}")
    lines.append("")
    title = checked[(checked["title_flag"] == "mismatch")]
    far = title[pd.to_numeric(title["title_similarity"], errors="coerce") < 0.8]
    lines.append(f"Title mismatches: {len(title)}, of which {len(far)} with similarity under 0.8 (listed):")
    for _, row in far.iterrows():
        lines.append(f"  - [{row['catalogue']}] {row['harvested_title'][:80]}  /  {str(row['source_title'])[:80]} "
                     f"({row['title_similarity']})")
    lines.append("")
    date = checked[checked["date_flag"] == "mismatch"]
    lines.append(f"Date mismatches: {len(date)} (by catalogue; details in the table)")
    for catalogue, count in date["catalogue"].value_counts().items():
        lines.append(f"  {catalogue}: {count}")
    lines.append("")
    lines.append(f"Not checked: {len(not_checked)} (all listed in not_checked.csv)")
    for reason, group in not_checked.groupby("reason"):
        lines.append(f"  {reason}: {len(group)}")
        for catalogue, count in group["catalogue"].value_counts().items():
            lines.append(f"    {catalogue}: {count}")
    with open(os.path.join(out, "report_details.txt"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
