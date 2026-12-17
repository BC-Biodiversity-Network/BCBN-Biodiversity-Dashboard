"""
What it does: Shared code of the Lunaris source check (the check of each
  shown dataset against its original catalogue): reading the shown
  datasets and their harvested values, working out which requests each
  one needs, the request cache, and the small helpers the comparison
  rules use.
When to run: Never run on its own; imported by source_check_fetch.py and
  source_check_compare.py (in this folder).
Where it runs: the Mac.
Input: lunaris_datasets.parquet in EXPORT_DIR (lunaris_settings.py, now
  data/lunaris_export/). Written by export_lunaris_datasets.py (L9).
Output: none; it gives the two scripts the datasets, the requests, the
  cache paths and the helpers.
Rules:
  1. The datasets file and the User-Agent come from
     pipeline/lunaris/lunaris_settings.py (EXPORT_DIR, USER_AGENT);
     no path or contact is written here.
  2. Polar Data Catalogue, Abacus and cIRcle get no request at all
     (NOT_CHECKED: their terms or access do not allow it; they are checked
     by hand); FRDR and DataStream are asked only through DataCite and
     doi.org.
  3. A CanWIN dataset whose record id is a UUID is asked on
     open.canada.ca; one with a name id is asked of CanWIN's own API.
     Nothing is ever asked of data.cbwaterhub.ca (its terms prohibit
     crawling; README.md, "Columbia Basin Water Hub").
Details: below.

Shared code for the Lunaris source check (see README.md): reading the shown
datasets and their harvested values, working out which requests each one
needs, the request cache, and the small helpers the comparison rules use.
Copied on 2026-12-17 from lunaris_source_check_2026-11/ in Lucia's Results
folder; only the header, the two settings below and "README.txt" (now
README.md) were changed.
"""

import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import date
from urllib.parse import quote, urlsplit

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lunaris_settings as settings  # noqa: E402

# The shown datasets (L9's export) and the User-Agent of every request, from
# lunaris_settings.py. (In November 2026 the export was in data/api/ and the
# User-Agent named a personal contact; see README.md.)
DATASETS = settings.in_backend(settings.EXPORT_DATASETS)
USER_AGENT = settings.USER_AGENT
ACCESS_PREFIX = "info:eu-repo/semantics/"

# Seconds between two requests to the same site, at the start. Zenodo and
# Dryad allow fewer requests without an account.
PACE = {"zenodo.org": 2.0, "datadryad.org": 2.0}
DEFAULT_PACE = 1.0

# Sites asked 3 times first; any answer that is not normal CKAN JSON stops
# them for good.
CAREFUL_SITES = {"canwin-datahub.ad.umanitoba.ca", "catalogue.cioos.ca"}

# The catalogues not checked at all, with the reason (see
# pages_to_check_by_hand.txt).
NOT_CHECKED = {
    "polardata.ca": "not checked: its terms need formal authorization for API use; to check by hand",
    "abacus.library.ubc.ca-dataverse-statcan-public": "not checked: UBC only; to check by hand from a UBC account",
    "abacus.library.ubc.ca-dataverse-abacus-open": "not checked: UBC only; to check by hand from a UBC account",
    "circle.library.ubc.ca": "not checked: bot-checked site, API key needed; to check by hand from a UBC account",
}

# A CanWIN dataset whose record id is a UUID is a copy of the Open Canada
# record with that id, and is asked on open.canada.ca instead (see
# README.md, follow-up). Only the datasets with a name id are asked of
# CanWIN (second follow-up).
CANWIN = "canwin-datahub.ad.umanitoba.ca"
UUID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"

# The CKAN catalogues: our source id, the API base and the pattern of our links.
CKAN = {
    "catalogue.data.gov.bc.ca": ("https://catalogue.data.gov.bc.ca/api/3/action/package_show?id=",
                                 r"^https://catalogue\.data\.gov\.bc\.ca/dataset/([^/?#]+)$"),
    "open.canada.ca": ("https://open.canada.ca/data/en/api/3/action/package_show?id=",
                       r"^https://open\.canada\.ca/data/(?:en|fr)/dataset/([^/?#]+)$"),
    "catalogue.hakai.org": ("https://catalogue.hakai.org/api/3/action/package_show?id=",
                            r"^https://catalogue\.hakai\.org/dataset/([^/?#]+)$"),
    "canwin-datahub.ad.umanitoba.ca": ("https://canwin-datahub.ad.umanitoba.ca/data/api/3/action/package_show?id=",
                                       r"^https://canwin-datahub\.ad\.umanitoba\.ca/data/dataset/([^/?#]+)$"),
    "catalogue.cioos.ca": ("https://catalogue.cioos.ca/api/3/action/package_show?id=",
                           r"^https://catalogue\.cioos\.ca/dataset/([^/?#]+)$"),
}
# Landing pages that get one HEAD request (not CanWIN or CIOOS).
HEAD_SITES = {"catalogue.data.gov.bc.ca", "open.canada.ca", "catalogue.hakai.org", "opendata.vancouver.ca", "arcgis"}

ARCGIS_LINK = r"^https://www\.arcgis\.com/home/item\.html\?id=([0-9a-f]{32})$"
VANCOUVER_LINK = r"^https://opendata\.vancouver\.ca/explore/dataset/([^/?#]+)/?$"
DOI_LINK = r"^https://doi\.org/(10\.\d+/.+)$"


def platform_of(source):
    """Return the platform a catalogue (our source id) runs on."""
    if source.startswith("borealisdata.ca"):
        return "Borealis"
    if source.startswith("abacus.library.ubc.ca"):
        return "Abacus"
    if source.startswith("frdr-dfdr.ca"):
        return "FRDR"
    return {"datadryad.org": "Dryad", "https-zenodo.org": "Zenodo", "pangaea.de": "PANGAEA",
            "datastream.org": "DataStream", "polardata.ca": "Polar Data Catalogue", "circle.library.ubc.ca": "cIRcle",
            "catalogue.data.gov.bc.ca": "BC Data Catalogue", "open.canada.ca": "Open Canada",
            "catalogue.hakai.org": "Hakai", "canwin-datahub.ad.umanitoba.ca": "CanWIN", "catalogue.cioos.ca": "CIOOS",
            "opendata.vancouver.ca": "City of Vancouver"}.get(source, "ArcGIS")


def read_datasets(path=DATASETS):
    """Return the shown datasets with the columns the check needs, in file order."""
    columns = ["id", "title", "source", "source_name", "frontend_group", "link", "link_type", "licences", "issued"]
    table = pd.read_parquet(path, columns=columns)
    table["platform"] = table["source"].map(platform_of)
    return table


def harvested_access(licences):
    """Return "open" or "restricted" from a record's access code, or "" when it has none."""
    codes = {entry["uri"][len(ACCESS_PREFIX):] for entry in licences
             if not entry["name"] and (entry["uri"] or "").startswith(ACCESS_PREFIX)}
    if "openAccess" in codes:
        return "open"
    return "restricted" if "restrictedAccess" in codes else ""


def harvested_licences(licences):
    """Return the record's licence entries as (name, uri) pairs: no access codes, and the placeholder "None" left out."""
    pairs = []
    for entry in licences:
        name, uri = entry["name"], entry["uri"]
        if not name and (uri or "").startswith(ACCESS_PREFIX):
            continue
        if name == "None" and not uri:
            continue
        if not (name or "").strip() and not (uri or "").strip():
            continue  # an empty rights entry is no licence
        pairs.append((name or "", uri or ""))
    return pairs


def doi_of(link):
    """Return the DOI in a https://doi.org/ link, or None."""
    match = re.match(DOI_LINK, link or "")
    return match.group(1) if match else None


def canwin_record_id(row):
    """Return the part of a CanWIN record id after "oai:canwin-datahub.ad.umanitoba.ca:" (for other catalogues, None)."""
    if row["source"] != CANWIN:
        return None
    return row["id"].split(f"oai:{CANWIN}:", 1)[-1]


def open_canada_id(row):
    """Return the open.canada.ca id to ask for a CanWIN dataset (its record id, when that is a UUID), or None."""
    record = canwin_record_id(row)
    return record if record and re.match(UUID, record) else None


def link_uuid(row):
    """Return the UUID at the end of a CanWIN dataset link, or None."""
    last = (row["link"] or "").rstrip("/").rsplit("/", 1)[-1]
    return last if re.match(UUID, last) else None


def jobs_for(row, cache=None):
    """
    Return the requests one dataset needs, as a dict of kind to (method,
    url): "source" (its platform's API), "link" (the DOI check or the HEAD
    of its landing page) and "datacite" (every DOI). Catalogues that are not
    checked, FRDR and DataStream get no "source" request. CanWIN datasets
    with a UUID id are asked on open.canada.ca (package_show and a HEAD of
    the Open Canada page of that id). The others are asked of CanWIN by
    their name id, and, when cache holds a "Not found" answer for that,
    also by the UUID in their link ("fallback").
    """
    jobs = {}
    source, link = row["source"], row["link"]
    doi = doi_of(link)
    if source in NOT_CHECKED:
        return jobs
    if doi:
        jobs["link"] = ("GET", f"https://doi.org/api/handles/{quote(doi, safe='/')}")
        jobs["datacite"] = ("GET", f"https://api.datacite.org/dois/{quote(doi, safe='/')}")
    platform = row["platform"]
    if platform == "Borealis":
        jobs["source"] = ("GET", "https://borealisdata.ca/api/datasets/:persistentId/versions/:latest-published"
                                 f"?persistentId=doi:{quote(doi, safe='/')}&includeDeaccessioned=true")
    elif platform == "Dryad":
        jobs["source"] = ("GET", f"https://datadryad.org/api/v2/datasets/{quote('doi:' + doi, safe='')}")
    elif platform == "Zenodo":
        jobs["source"] = ("GET", f"https://zenodo.org/api/records/{doi.rsplit('zenodo.', 1)[1]}")
    elif platform == "PANGAEA":
        jobs["source"] = ("GET", f"https://doi.pangaea.de/{doi}?format=metadata_datacite4")
    elif source == CANWIN:
        record = open_canada_id(row)
        if record:
            jobs["source"] = ("GET", CKAN["open.canada.ca"][0] + record)
            jobs["link"] = ("HEAD", f"https://open.canada.ca/data/en/dataset/{record}")
        else:
            jobs["source"] = ("GET", CKAN[CANWIN][0] + quote(canwin_record_id(row), safe=""))
            answer = read_cached(cache, *jobs["source"]) if cache else None
            if answer and answer.get("status") == 404 and link_uuid(row):
                jobs["fallback"] = ("GET", CKAN[CANWIN][0] + link_uuid(row))
    elif source in CKAN:
        base, pattern = CKAN[source]
        jobs["source"] = ("GET", base + re.match(pattern, link).group(1))
        if source in HEAD_SITES:
            jobs["link"] = ("HEAD", link)
    elif platform == "City of Vancouver":
        dataset_id = re.match(VANCOUVER_LINK, link).group(1)
        jobs["source"] = ("GET", f"https://opendata.vancouver.ca/api/explore/v2.1/catalog/datasets/{dataset_id}")
        jobs["link"] = ("HEAD", link)
    elif platform == "ArcGIS":
        item = re.match(ARCGIS_LINK, link).group(1)
        jobs["source"] = ("GET", f"https://www.arcgis.com/sharing/rest/content/items/{item}?f=json")
        jobs["link"] = ("HEAD", link)
    return jobs


def host_of(url):
    """Return the host of a URL (the queue it goes in)."""
    return urlsplit(url).hostname


def cache_path(cache, method, url):
    """Return the cache file of one request."""
    key = hashlib.sha1(f"{method} {url}".encode()).hexdigest()
    return os.path.join(cache, host_of(url), f"{key}.json")


def read_cached(cache, method, url):
    """Return the cached answer of one request (a dict), or None if it was never made."""
    path = cache_path(cache, method, url)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def read_stopped(cache):
    """Return {host: reason} for the sites the fetch step stopped."""
    path = os.path.join(cache, "_stopped_sites.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def as_json(answer):
    """Return an answer's body read as JSON, or None when it is not JSON."""
    if not answer or answer.get("body") is None:
        return None
    try:
        return json.loads(answer["body"])
    except ValueError:
        return None


def search_way(text):
    """Write text the search way: no HTML tags, lower case, no accents, punctuation as spaces, single spaces."""
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"['’‘`]", "", text)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def run_date():
    """Return today's date (the run date the embargo rules compare with)."""
    return date.today().isoformat()
