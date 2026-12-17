"""
What it does: Finds which DataONE records are copies of one dataset, and
  which copy the Datasets page shows.
When to run: Never run on its own; used by export_dataone_datasets.py
  (D9) and pipeline/build_api_datasets.py.
Where it runs: the Mac.
Input: none (the records come from the caller).
Output: none; it returns the groups.
Rules:
  1. Same DOI (in the id or seriesId) puts two records in one group.
  2. Same title and same abstract (lower case, spaces squashed), both
     not empty, also do; but when the text is weak (an abstract of 10
     words or fewer, or a title of 3 words or fewer, 25 characters or
     fewer, or with no space) only if the authors are the same or they
     share a source id.
  3. Groups joined by either rule are merged.
  4. The shown record: one with a DOI first; then the newest (for LTER
     the highest revision number, otherwise the latest dateUploaded);
     then the lowest id.
Details: below.

Copy groups inside DataONE, for the export (export_dataone_datasets.py):
which DataONE records are copies of one dataset, and which copy the
Datasets page shows.

Two records are in one group when (Lucia's rules of 2026-11-30):
  a. DOI: they share a DOI found by the DOI rule, dataone_dois(id, seriesId)
     in match_lunaris.py (a DOI in the id or in the seriesId);
  b. title and abstract: squash(title) and squash(abstract) are both equal
     and both non-empty, squash() being the Lunaris copy rule's clean-up
     (build_label_sample.py: lower case, every run of white space made one
     space). A record without an abstract is never grouped by this rule.
     Safeguard: when the text is weak (weak_text: the abstract has 10 words
     or fewer, or the title has 3 words or fewer, 25 characters or fewer,
     or no space at all, so it looks like a code), two records are joined
     only if they also have the same authors (name_key) or share a source
     id (source_ids);
  c. a record in a DOI group and in a title-abstract group joins the two
     into one group (union-find over both rules).

The shown record of a group (shown_order): a record with a DOI first; then
the newest: for a group of LTER records, the highest revision number in
the id (lter_revision); otherwise the latest dateUploaded; then the lowest
id, so the choice never depends on file order.

The check of 2026-11-30 (exploration/dataone/check_internal_copies.py)
tested rule b on the 3,525 new records: 68 groups, 73 records removable.
name_key, loose_words and SOURCE_IDS are copied from the exploration
scripts check_dryad_accents_dates.py and check_internal_copies.py, which
stay as they were.
"""

import html
import os
import re
import sys
import unicodedata

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris"))
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris", "llm"))
from build_label_sample import squash  # noqa: E402  (the Lunaris copy rule's text clean-up)
from dataone_common import DOI_RE, RW_STYLE, norm_doi  # noqa: E402
from match_lunaris import dataone_dois  # noqa: E402  (the DOI rule)

# The safeguard's limits (weak_text).
SHORT_ABSTRACT_WORDS = 10
SHORT_TITLE_WORDS = 3
SHORT_TITLE_CHARS = 25

# Dataset numbers from source repositories (source_ids): the same number
# in two records says they are one dataset.
SOURCE_IDS = [
    ("lter/knb package", re.compile(r"((?:knb-lter-[a-z]+|[a-z][a-z0-9_]*))[./](\d+)(?:[./]\d+)?$", re.I)),
    ("bco-dmo dataset", re.compile(r"bco-dmo\.(\d+)|lod\.bco-dmo\.org/id/dataset/(\d+)", re.I)),
    ("hydroshare resource", re.compile(r"(?:hydroshare\.org/resource/|hs\.)([0-9a-f]{32})", re.I)),
    ("dryad doi", re.compile(r"10\.5061/(dryad\.[0-9a-z]+)", re.I)),
]
LTER_PREFIX = "https://pasta.lternet.edu/package/metadata/eml/"
# An LTER package id with its revision: scope, number and revision, joined
# by slashes (PASTA links) or dots (knb-lter-hfr.168.6).
LTER_REVISION = re.compile(r"([a-z][a-z0-9_-]*)[./](\d+)[./](\d+)$", re.I)


# --- Small helpers -------------------------------------------------------------

def as_text(value):
    """Return a text field as text: '' when it is missing (None or NaN)."""
    return value if isinstance(value, str) else ""


def as_list(value):
    """Return a field as a list of strings: [] when missing, [text] for one text, the list for a list."""
    if value is None or (isinstance(value, float) and value != value):
        return []
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value]


class UnionFind:
    """Union-find over keys: items joined directly or through a chain end up in one group."""

    def __init__(self):
        """Start with no groups."""
        self.parent = {}

    def find(self, item):
        """Return the root of an item's group (an item never seen is its own group)."""
        while self.parent.setdefault(item, item) != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def join(self, a, b):
        """Put two items in one group."""
        root_a, root_b = self.find(a), self.find(b)
        if root_a != root_b:
            self.parent[root_a] = root_b


# --- Keys ------------------------------------------------------------------------

def main_doi(record_id, series_id):
    """
    Return the record's own DOI for its link, found as the DOI rule finds
    it (dataone_dois) but in the letter case the record writes it: the DOI
    in its id first, then the one in its seriesId; '' when it has none.
    """
    match = RW_STYLE.match(str(record_id))
    if match:
        return f"{match.group(1)}/{match.group(2)}"
    for value in (record_id, series_id):
        if norm_doi(value):
            return DOI_RE.search(str(value)).group(0).rstrip(".,;)]}")
    return ""


def text_key(title, abstract):
    """Return the title-abstract key: squash(title) + ' || ' + squash(abstract), or '' when either is empty."""
    t, a = squash(as_text(title)), squash(as_text(abstract))
    return f"{t} || {a}" if t and a else ""


def weak_text(title, abstract):
    """
    Return why a title and abstract are too weak to show on their own that
    two records are one dataset ('' when they are not): a short abstract
    (10 words or fewer), a short title (3 words or fewer, or 25 characters
    or fewer) or a title with no space (one word or a code).
    """
    t, a = squash(as_text(title)), squash(as_text(abstract))
    reasons = []
    if len(a.split()) <= SHORT_ABSTRACT_WORDS:
        reasons.append("short abstract")
    if len(t.split()) <= SHORT_TITLE_WORDS or len(t) <= SHORT_TITLE_CHARS:
        reasons.append("short title")
    if " " not in t:
        reasons.append("title is one word or a code")
    return "; ".join(reasons)


def loose_words(text):
    """Return text for comparing names: HTML entities undone, Unicode composed (NFC), curly quotes straight, commas dropped, spaces collapsed, lower case."""
    text = unicodedata.normalize("NFC", html.unescape(text or ""))
    text = text.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'}))
    return re.sub(r"\s+", " ", text.replace(",", " ")).strip().casefold()


def name_key(names):
    """Return a list of names as a sorted tuple of their sorted words (so 'Medina, Iliana' and 'Iliana Medina' match)."""
    return tuple(sorted(" ".join(sorted(loose_words(n).split())) for n in names))


def source_ids(record_id, series_id, obsoletes):
    """Return the set of source-repository dataset numbers found in a record's id, seriesId and obsoletes."""
    found = set()
    for value in (record_id, series_id, obsoletes):
        if not isinstance(value, str):
            continue
        cleaned = value.replace(LTER_PREFIX, "").rstrip("/")
        for name, pattern in SOURCE_IDS:
            match = pattern.search(cleaned)
            if match:
                found.add(name + ":" + ":".join(g.lower() for g in match.groups() if g))
    return found


def same_dataset_evidence(a, b):
    """Return True if two records (dicts with authors_key and source_ids) have the same authors or share a source id."""
    return (bool(a["authors_key"]) and a["authors_key"] == b["authors_key"]) or bool(a["source_ids"] & b["source_ids"])


def lter_revision(record_id):
    """Return the revision number in an LTER package id (knb-lter-hfr/168/10 gives 10), or None when it has none."""
    match = LTER_REVISION.search(str(record_id).replace(LTER_PREFIX, "").rstrip("/"))
    return int(match.group(3)) if match else None


# --- Groups ------------------------------------------------------------------------

def prepare(records):
    """
    Return the records (a DataFrame with record_id, seriesId, title,
    abstract, origin and obsoletes) with the columns the rules need:
    dois, doi, text_key, weak, authors_key and source_ids.
    """
    out = records.copy()
    out["dois"] = [sorted(dataone_dois(r, s)) for r, s in zip(out["record_id"], out["seriesId"])]
    out["doi"] = [main_doi(r, s) for r, s in zip(out["record_id"], out["seriesId"])]
    out["text_key"] = [text_key(t, a) for t, a in zip(out["title"], out["abstract"])]
    out["weak"] = [weak_text(t, a) for t, a in zip(out["title"], out["abstract"])]
    out["authors_key"] = [name_key(as_list(o)) for o in out["origin"]]
    out["source_ids"] = [source_ids(r, s, o) for r, s, o in zip(out["record_id"], out["seriesId"], out["obsoletes"])]
    return out


def text_links(records):
    """
    Return the pairs of record ids joined by the title-abstract rule (b),
    with the safeguard: records sharing a non-empty text key are joined;
    when the key is weak, a pair is joined only with same_dataset_evidence.
    records is prepare()'s table.
    """
    links = []
    rows = records[records["text_key"] != ""]
    for _key, part in rows.groupby("text_key", sort=True):
        if len(part) < 2:
            continue
        members = part.sort_values("record_id").to_dict("records")
        if not members[0]["weak"]:
            links += [(members[0]["record_id"], m["record_id"]) for m in members[1:]]
            continue
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if same_dataset_evidence(a, b):
                    links.append((a["record_id"], b["record_id"]))
    return links


def weak_pairs_left_apart(records):
    """Return the pairs of records with the same weak text key that the safeguard keeps apart, as (key, id a, id b)."""
    apart = []
    rows = records[(records["text_key"] != "") & (records["weak"] != "")]
    for key, part in rows.groupby("text_key", sort=True):
        members = part.sort_values("record_id").to_dict("records")
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if not same_dataset_evidence(a, b):
                    apart.append((key, a["record_id"], b["record_id"]))
    return apart


def assign_groups(records, use_doi=True, use_text=True):
    """
    Return {record id: group id} over the given records (prepare()'s
    table), by the DOI rule (a), the title-abstract rule (b) or both (c).
    A group id is the lowest record id in the group, so it does not depend
    on file order. A record in no group is a group of its own.
    """
    finder = UnionFind()
    for record_id, dois in zip(records["record_id"], records["dois"]):
        finder.find(record_id)
        if use_doi:
            for doi in dois:
                finder.join(record_id, "doi:" + doi)
    if use_text:
        for a, b in text_links(records):
            finder.join(a, b)
    members = {}
    for record_id in records["record_id"]:
        members.setdefault(finder.find(record_id), []).append(record_id)
    return {record_id: min(ids) for ids in members.values() for record_id in ids}


def how_grouped(records, groups):
    """
    Return {group id: 'doi', 'title_abstract', 'doi+title_abstract' or ''}:
    which rules joined the records of each group ('' for a record alone).
    """
    by_doi = assign_groups(records, use_text=False)
    by_text = assign_groups(records, use_doi=False)
    found = {}
    for group_id, part in pd.Series(groups).groupby(lambda i: groups[i]):
        ids = list(part.index)
        if len(ids) == 1:
            found[group_id] = ""
            continue
        doi = len({by_doi[i] for i in ids}) < len(ids)
        text = len({by_text[i] for i in ids}) < len(ids)
        found[group_id] = "+".join(name for name, used in (("doi", doi), ("title_abstract", text)) if used)
    return found


# --- The shown record ------------------------------------------------------------------

def shown_order(members):
    """
    Return the records of one group (a DataFrame with record_id, datasource,
    doi and dateUploaded) in the order the shown record is picked: a record
    with a DOI first; then, for a group of LTER records that all have a
    revision number, the highest revision, otherwise the latest dateUploaded;
    then the lowest id. The first row is the shown record.
    """
    order = members.copy()
    order["_no_doi"] = (order["doi"] == "").astype(int)
    revisions = order["record_id"].map(lter_revision)
    by_revision = bool((order["datasource"] == "LTER").all() and revisions.notna().all())
    if by_revision:
        order["_newest"] = -revisions.astype(float)
    else:
        uploaded = pd.to_datetime(order["dateUploaded"], errors="coerce", utc=True)
        order["_newest"] = -uploaded.map(lambda d: d.timestamp() if pd.notna(d) else float("-inf"))
    order = order.sort_values(["_no_doi", "_newest", "record_id"])
    return order.drop(columns=["_no_doi", "_newest"])
