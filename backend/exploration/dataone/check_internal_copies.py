"""
Status: one-off check from 2026-11-30; not part of any update; kept for the record.

check_internal_copies.py (read only, 2026-11-30)

Looks for copies inside DataONE that the DOI rule did not catch, before the
copy groups are built.

The 5,071 shown DataONE records (bc_data or pending after filter 3) were
split on 2026-11-25 (check_licences.py, saved per record in
Results/dataone_licence_check_2026-11-25/licence_per_record.csv) into:
  - 1,080 Lunaris copies,
  - 466 DOI second copies (another record of the same DOI group), and
  - 3,525 new records.
For Lunaris our copy rule is: the same UUID, or the same title and the same
abstract (dataset_keys in pipeline/lunaris/build_label_sample.py). This
check asks whether the "same title and same abstract" half of that rule
finds more copies among the DataONE records.

How texts are compared (step 1)
  The Lunaris rule's own clean-up is reused: squash() from
  build_label_sample.py, which lower-cases the text and collapses every run
  of white space (spaces, tabs, new lines) into one space, trimmed. Nothing
  else is changed (punctuation, accents and HTML stay as they are). As in the
  Lunaris rule, a record takes part only when both its title and its
  abstract are non-empty after squash(). Two records are in one group when
  squash(title) and squash(abstract) are both equal.
  It is run twice: on the text as harvested, and with the broken accents
  repaired first (fix_runs from check_dryad_accents_dates.py, Latin-1 back
  to UTF-8, run by run), to see whether the repair changes the groups.

A record's DOIs are the ones the DOI rule used: dataone_dois(id, seriesId)
from pipeline/dataone/match_lunaris.py (a DOI in the id or the seriesId).
Kinds of group (step 2), from the DOIs of its records:
  all have DOIs (different)  every record has a DOI and they are not all the same;
  some have a DOI            at least one record has a DOI and at least one has none;
  none has a DOI             no record has a DOI.

Flags (step 4), each "yes" when the records of a group differ in it:
  box_differs          the bounding box (W, E, S, N rounded to 3 decimals; a
                       missing box counts as a value of its own);
  place_differs        the namedLocation values (as a set, after squash);
  pubdate_differs      pubDate (day); dateUploaded is not used (it says when
                       the record was loaded, which differs for nearly every copy);
  datasource_differs   the datasource;
  authors_differ       the authors (origin), compared as names: the same words
                       in any order, ignoring commas, case and curly quotes
                       (name_key from check_dryad_accents_dates.py);
  short_or_generic     the title has 3 words or fewer, or 25 characters or
                       fewer, or has no space at all (a code), or is one of a
                       few generic words; or the abstract has 10 words or fewer.
Also shown, as evidence that the records are one dataset (not a flag):
  same_source_id       the records carry the same dataset number from their
                       source repository: an LTER or KNB package (scope and
                       number, any revision), a BCO-DMO dataset number, a
                       HydroShare resource id, or a Dryad DOI suffix.

Across the line (step 3): every new record is also compared, the same way,
with the 1,080 Lunaris copies and the 466 DOI second copies.

Sample (step 5): 20 groups drawn at random with SEED, mixing the three kinds.

It only reads files already on this machine and sends no request.
Outputs: Results/dataone_internal_copies_2026-11-30/ (see main()).

Run, from backend/:
    ../.venv/bin/python exploration/dataone/check_internal_copies.py
"""

import os
import random
import re
import sys
from collections import Counter
from urllib.parse import quote

import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "dataone"))
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris"))
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris", "llm"))
import check_dryad_accents_dates as check  # noqa: E402  (the accent repair and name comparison)
from build_label_sample import squash  # noqa: E402  (the Lunaris copy rule's text clean-up)
from match_lunaris import dataone_dois  # noqa: E402  (the DOIs the DOI rule used)

RESULTS = os.path.expanduser("~/Desktop/BCBN/Results")
PER_RECORD = os.path.join(RESULTS, "dataone_licence_check_2026-11-25", "licence_per_record.csv")
VERSIONS = check.VERSIONS
OUT = os.path.join(RESULTS, "dataone_internal_copies_2026-11-30")
VIEW = "https://search.dataone.org/view/"

EXPECTED = {"new record": 3_525, "Lunaris copy": 1_080, "DOI second copy": 466}
SEED = 20261130
SAMPLE_GROUPS = 20
KINDS = ["all have DOIs (different)", "some have a DOI", "none has a DOI"]

# Titles that say nothing about the dataset on their own.
GENERIC_TITLES = {"data", "dataset", "datasets", "data set", "metadata", "readme", "test", "untitled",
                  "figure data", "supplementary data", "supplemental data", "raw data", "data files"}

# Dataset numbers from source repositories (for same_source_id).
SOURCE_IDS = [
    ("lter/knb package", re.compile(r"((?:knb-lter-[a-z]+|[a-z][a-z0-9_]*))[./](\d+)(?:[./]\d+)?$", re.I)),
    ("bco-dmo dataset", re.compile(r"bco-dmo\.(\d+)|lod\.bco-dmo\.org/id/dataset/(\d+)", re.I)),
    ("hydroshare resource", re.compile(r"(?:hydroshare\.org/resource/|hs\.)([0-9a-f]{32})", re.I)),
    ("dryad doi", re.compile(r"10\.5061/(dryad\.[0-9a-z]+)", re.I)),
]

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 60)
pd.set_option("display.max_rows", 200)


# --- Reading -----------------------------------------------------------------------

def read_records():
    """
    Return the 5,071 shown records with their group (new record, Lunaris
    copy, DOI second copy), DOI group and latest harvested fields, plus
    their DOIs as found by the DOI rule.
    """
    per = pd.read_csv(PER_RECORD, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    per = per[["record_id", "datasource", "new_or_lunaris", "doi_group"]]
    counts = per["new_or_lunaris"].value_counts().to_dict()
    if counts != EXPECTED:
        sys.exit(f"expected {EXPECTED}, found {counts}")
    columns = ["id", "seriesId", "title", "abstract", "origin", "pubDate", "dateUploaded", "namedLocation",
               "westBoundCoord", "eastBoundCoord", "southBoundCoord", "northBoundCoord", "obsoletes",
               "version_status"]
    v = pq.read_table(VERSIONS, columns=columns, filters=[("id", "in", per["record_id"].tolist())]).to_pandas()
    v = v[v["version_status"] == "latest"].drop_duplicates("id").set_index("id")
    missing = set(per["record_id"]) - set(v.index)
    if missing:
        sys.exit(f"{len(missing)} records have no latest version")
    table = per.join(v.drop(columns="version_status"), on="record_id")
    table["dois"] = [sorted(dataone_dois(rid, sid)) for rid, sid in zip(table["record_id"], table["seriesId"])]
    return table.reset_index(drop=True)


# --- Keys and groups ------------------------------------------------------------------

def as_text(value):
    """Return a text field as text: '' when it is missing (None or NaN)."""
    return value if isinstance(value, str) else ""


def text_key(title, abstract, repaired=False):
    """
    Return the comparison key of one record: squash(title) + ' || ' +
    squash(abstract), or '' when either is empty (as in the Lunaris rule).
    With repaired, broken accents are repaired first (fix_runs).
    """
    title, abstract = as_text(title), as_text(abstract)
    if repaired:
        title, abstract = check.fix_runs(title)[0], check.fix_runs(abstract)[0]
    t, a = squash(title), squash(abstract)
    return f"{t} || {a}" if t and a else ""


def groups_of(records, key_column):
    """Return {key: list of row indexes} for the keys shared by 2 or more of the given records."""
    found = {}
    for index, key in records[key_column].items():
        if key:
            found.setdefault(key, []).append(index)
    return {k: rows for k, rows in found.items() if len(rows) > 1}


def as_partition(groups, table):
    """Return the groups as a set of frozensets of record ids, so two groupings can be compared."""
    return {frozenset(table.loc[rows, "record_id"]) for rows in groups.values()}


# --- What the records of a group share or not ----------------------------------------

def box_of(row):
    """Return the record's box as (W, E, S, N) rounded to 3 decimals, or None when it has no complete box."""
    values = [row["westBoundCoord"], row["eastBoundCoord"], row["southBoundCoord"], row["northBoundCoord"]]
    if any(v is None or v != v for v in values):
        return None
    return tuple(round(float(v), 3) for v in values)


def places_of(row):
    """Return the record's namedLocation values as a sorted tuple of squashed texts."""
    return tuple(sorted(squash(p) for p in check.as_list(row["namedLocation"]) if squash(p)))


def day_of(value):
    """Return the day part (YYYY-MM-DD) of a date text, or '' when there is none."""
    return str(value)[:10] if isinstance(value, str) and value.strip() else ""


def authors_of(row):
    """Return the record's authors as a comparable name key (same words in any order)."""
    return tuple(check.name_key(check.as_list(row["origin"])))


def short_or_generic(title, abstract):
    """Return a reason when the title or abstract is too short or generic to show two records are one dataset, else ''."""
    t = squash(title)
    reasons = []
    if len(t.split()) <= 3 or len(t) <= 25:
        reasons.append("short title")
    if " " not in t:
        reasons.append("title is one word or a code")
    if t.strip(" .:") in GENERIC_TITLES:
        reasons.append("generic title")
    if len(squash(abstract).split()) <= 10:
        reasons.append("short abstract")
    return "; ".join(dict.fromkeys(reasons))


def source_ids(row):
    """Return the set of source-repository dataset numbers found in the record's id, seriesId and obsoletes."""
    found = set()
    for value in (row["record_id"], row["seriesId"], row["obsoletes"]):
        if not isinstance(value, str):
            continue
        for name, pattern in SOURCE_IDS:
            m = pattern.search(value.replace("https://pasta.lternet.edu/package/metadata/eml/", "").rstrip("/"))
            if m:
                found.add(name + ":" + ":".join(g.lower() for g in m.groups() if g))
    return found


def doi_kind(rows):
    """Return the group's kind from its records' DOIs (see KINDS)."""
    with_doi = sum(1 for dois in rows["dois"] if dois)
    if with_doi == len(rows):
        return KINDS[0]
    if with_doi:
        return KINDS[1]
    return KINDS[2]


def describe_group(rows):
    """Return one summary row for a group: size, datasources, kind, the flags and the shared-source evidence."""
    boxes = {box_of(r) for _i, r in rows.iterrows()}
    places = {places_of(r) for _i, r in rows.iterrows()}
    days = {day_of(r["pubDate"]) for _i, r in rows.iterrows()}
    authors = {authors_of(r) for _i, r in rows.iterrows()}
    ids = [source_ids(r) for _i, r in rows.iterrows()]
    shared = set.intersection(*ids) if ids else set()
    all_dois = [d for dois in rows["dois"] for d in dois]
    first = rows.iloc[0]
    return {"records": len(rows),
            "datasources": "+".join(sorted(set(rows["datasource"]))),
            "kind": doi_kind(rows),
            "same_doi_in_group": "yes" if len(all_dois) != len(set(all_dois)) else "no",
            "box_differs": "yes" if len(boxes) > 1 else "no",
            "box_missing_in_some": "yes" if None in boxes and len(boxes) > 1 else "no",
            "place_differs": "yes" if len(places) > 1 else "no",
            "pubdate_differs": "yes" if len(days) > 1 else "no",
            "datasource_differs": "yes" if rows["datasource"].nunique() > 1 else "no",
            "authors_differ": "yes" if len(authors) > 1 else "no",
            "short_or_generic": short_or_generic(first["title"], first["abstract"]),
            "same_source_id": "; ".join(sorted(shared)),
            "title": first["title"]}


def build_groups(new, key_column):
    """Return (summary table, one row per record table) for the groups among the new records, numbered by title."""
    groups = groups_of(new, key_column)
    order = sorted(groups, key=lambda k: (squash(new.loc[groups[k][0], "title"]), k))
    summary, members = [], []
    for number, key in enumerate(order, start=1):
        rows = new.loc[groups[key]].sort_values("record_id")
        summary.append({"group": number, **describe_group(rows)})
        for _i, r in rows.iterrows():
            members.append(record_row(number, r))
    return pd.DataFrame(summary), pd.DataFrame(members), groups, order


def record_row(group, r, abstract_chars=200):
    """Return one record's row for the output tables: id, datasource, DOI, title, abstract start, authors, dates, box, link."""
    box = box_of(r)
    return {"group": group, "record_id": r["record_id"], "datasource": r["datasource"],
            "shown_as": r["new_or_lunaris"], "doi": "; ".join(r["dois"]),
            "title": as_text(r["title"]), "abstract_first_200": check.spaces(as_text(r["abstract"]))[:abstract_chars],
            "authors": " | ".join(check.as_list(r["origin"])),
            "pub_date": day_of(r["pubDate"]), "date_uploaded": day_of(r["dateUploaded"]),
            "box_w_e_s_n": ", ".join(f"{v:g}" for v in box) if box else "",
            "place_names": " | ".join(check.as_list(r["namedLocation"])),
            "dataone_link": VIEW + quote(r["record_id"], safe="")}


# --- Counting ------------------------------------------------------------------------------

def counts_by(summary, column):
    """Return groups, records in groups and records removed (keeping one per group), per value of a summary column, with a total row."""
    rows = []
    for value, part in summary.groupby(column, sort=True):
        rows.append({column: value, "groups": len(part), "records": int(part["records"].sum()),
                     "removed_if_one_kept": int(part["records"].sum() - len(part))})
    rows.append({column: "total", "groups": len(summary), "records": int(summary["records"].sum()),
                 "removed_if_one_kept": int(summary["records"].sum() - len(summary))})
    return pd.DataFrame(rows)


def counts_by_datasource_records(members, summary):
    """Return, per datasource of the records, the records in groups and how many would be removed (all but one per group)."""
    kinds = summary.set_index("group")["kind"]
    m = members.assign(kind=members["group"].map(kinds))
    m["removed"] = m.duplicated("group")
    table = m.groupby("datasource").agg(groups=("group", "nunique"), records=("record_id", "size"),
                                        removed_if_one_kept=("removed", "sum")).reset_index()
    for kind in KINDS:
        table[f"records: {kind}"] = table["datasource"].map(m[m["kind"] == kind].groupby("datasource").size()).fillna(0).astype(int)
    total = {"datasource": "total", "groups": len(summary), "records": len(m), "removed_if_one_kept": int(m["removed"].sum())}
    for kind in KINDS:
        total[f"records: {kind}"] = int((m["kind"] == kind).sum())
    return pd.concat([table, pd.DataFrame([total])], ignore_index=True)


def flag_counts(summary):
    """Return how many groups have each flag, overall and per kind."""
    flags = ["box_differs", "box_missing_in_some", "place_differs", "pubdate_differs", "datasource_differs",
             "authors_differ"]
    rows = []
    for flag in flags + ["short_or_generic", "same_source_id", "any flag"]:
        if flag == "any flag":
            hit = (summary[flags] == "yes").any(axis=1) | (summary["short_or_generic"] != "")
        elif flag in ("short_or_generic", "same_source_id"):
            hit = summary[flag] != ""
        else:
            hit = summary[flag] == "yes"
        row = {"flag": flag, "groups": int(hit.sum())}
        for kind in KINDS:
            row[kind] = int((hit & (summary["kind"] == kind)).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def repair_effect(new, groups_plain, groups_fixed):
    """Return a small table comparing the groups found on harvested text and on repaired text."""
    a, b = as_partition(groups_plain, new), as_partition(groups_fixed, new)
    ids_a = set().union(*a) if a else set()
    ids_b = set().union(*b) if b else set()
    changed_keys = sum(1 for i in new.index if new.at[i, "key"] != new.at[i, "key_repaired"])
    return pd.DataFrame([
        {"what": "new records whose key changes with the repair", "value": changed_keys},
        {"what": "groups on harvested text", "value": len(a)},
        {"what": "groups on repaired text", "value": len(b)},
        {"what": "groups found only on repaired text", "value": len(b - a)},
        {"what": "groups found only on harvested text", "value": len(a - b)},
        {"what": "records in groups only on repaired text", "value": len(ids_b - ids_a)},
    ]), sorted(b - a, key=lambda s: sorted(s)), sorted(a - b, key=lambda s: sorted(s))


# --- Across the line -------------------------------------------------------------------------

def across_the_line(table, key_column):
    """
    Return one row per (new record, other record) pair with the same key,
    where the other record is a Lunaris copy or a DOI second copy, saying
    whether the two share a DOI group, plus the flags for the pair.
    """
    new = table[table["new_or_lunaris"] == "new record"]
    others = table[table["new_or_lunaris"] != "new record"]
    by_key = {}
    for i, key in others[key_column].items():
        if key:
            by_key.setdefault(key, []).append(i)
    rows = []
    for i, key in new[key_column].items():
        for j in by_key.get(key, []):
            pair = table.loc[[i, j]]
            d = describe_group(pair)
            rows.append({"new_record_id": table.at[i, "record_id"], "other_record_id": table.at[j, "record_id"],
                         "other_is": table.at[j, "new_or_lunaris"],
                         "same_doi_group": "yes" if table.at[i, "doi_group"] == table.at[j, "doi_group"] else "no",
                         "new_datasource": table.at[i, "datasource"], "other_datasource": table.at[j, "datasource"],
                         "new_doi": "; ".join(table.at[i, "dois"]), "other_doi": "; ".join(table.at[j, "dois"]),
                         **{k: d[k] for k in ("kind", "box_differs", "place_differs", "pubdate_differs",
                                              "authors_differ", "short_or_generic", "same_source_id", "title")},
                         "new_link": VIEW + quote(table.at[i, "record_id"], safe=""),
                         "other_link": VIEW + quote(table.at[j, "record_id"], safe="")})
    return pd.DataFrame(rows)


def across_counts(pairs, new_ids_in_groups):
    """Return counts for the across-the-line pairs: by kind of other record and whether they share a DOI group."""
    rows = []
    if pairs.empty:
        return pd.DataFrame([{"other_is": "none", "pairs": 0}])
    for (other, same), part in pairs.groupby(["other_is", "same_doi_group"]):
        rows.append({"other_is": other, "same_doi_group": same, "pairs": len(part),
                     "new_records": part["new_record_id"].nunique(),
                     "other_records": part["other_record_id"].nunique(),
                     "new_records_also_in_a_new_group": int(part["new_record_id"].drop_duplicates()
                                                           .isin(new_ids_in_groups).sum())})
    return pd.DataFrame(rows)


def no_abstract_side_check(table):
    """
    Return (counts of records left out because the title or abstract is
    empty, by group and datasource; one row per record of the new records
    with no abstract that share their title with another such record). The
    copy rule cannot see these records, so this shows what it misses.
    """
    left_out = table[table["key"] == ""]
    counts = left_out.groupby(["new_or_lunaris", "datasource"]).size().reset_index(name="records")
    new = left_out[left_out["new_or_lunaris"] == "new record"].copy()
    new["title_key"] = new["title"].map(lambda t: squash(as_text(t)))
    shared = new[new["title_key"].duplicated(keep=False) & (new["title_key"] != "")]
    rows = [record_row(key_number, r) for key_number, (_k, part) in
            enumerate(shared.groupby("title_key", sort=True), start=1) for _i, r in part.iterrows()]
    return counts, pd.DataFrame(rows)


# --- Sample -------------------------------------------------------------------------------

def draw_sample(summary, n=SAMPLE_GROUPS, seed=SEED):
    """
    Return n group numbers drawn at random with the seed, mixing the kinds:
    each kind gets an equal share (or all its groups if it has fewer), and
    any places left are filled at random from the groups not yet drawn.
    """
    rng = random.Random(seed)
    share = n // len(KINDS)
    drawn = []
    for kind in KINDS:
        pool = sorted(summary.loc[summary["kind"] == kind, "group"])
        drawn += rng.sample(pool, min(share, len(pool)))
    rest = sorted(set(summary["group"]) - set(drawn))
    drawn += rng.sample(rest, min(n - len(drawn), len(rest)))
    return sorted(drawn)


# --- Output --------------------------------------------------------------------------------

def write_csv(frame, name):
    """Write a table to the output folder as UTF-8 with a BOM (so Excel reads the accents)."""
    frame.to_csv(os.path.join(OUT, name), index=False, encoding="utf-8-sig")


def main():
    """Run steps 1 to 5, print the tables and write the CSV files."""
    os.makedirs(OUT, exist_ok=True)
    table = read_records()
    table["key"] = [text_key(t, a) for t, a in zip(table["title"], table["abstract"])]
    table["key_repaired"] = [text_key(t, a, repaired=True) for t, a in zip(table["title"], table["abstract"])]
    no_key = table[table["key"] == ""].groupby("new_or_lunaris").size()
    print(f"Records: {len(table):,} shown; with an empty title or abstract (left out, as in the Lunaris rule): "
          f"{no_key.to_dict() or 0}")
    new = table[table["new_or_lunaris"] == "new record"]

    # Step 1: groups on harvested text and on repaired text.
    summary, members, groups_plain, _order = build_groups(new, "key")
    summary_fixed, _m, groups_fixed, _o = build_groups(new, "key_repaired")
    effect, only_fixed, only_plain = repair_effect(new, groups_plain, groups_fixed)
    print("\nStep 1: effect of repairing the broken accents first\n" + effect.to_string(index=False))
    for ids in only_fixed:
        print("  only on repaired text:", sorted(ids))
    for ids in only_plain:
        print("  only on harvested text:", sorted(ids))

    # Step 2: counts (on harvested text; on repaired text if different).
    by_kind = counts_by(summary, "kind")
    by_ds_group = counts_by(summary, "datasources")
    by_ds_records = counts_by_datasource_records(members, summary)
    sizes = summary["records"].value_counts().sort_index()
    print(f"\nStep 2: {len(summary)} groups, {int(summary['records'].sum())} records, "
          f"{int(summary['records'].sum() - len(summary))} removed if one is kept per group; "
          f"group sizes {sizes.to_dict()}")
    print("\nBy kind\n" + by_kind.to_string(index=False))
    print("\nBy datasource of the group\n" + by_ds_group.to_string(index=False))
    print("\nBy datasource of the records\n" + by_ds_records.to_string(index=False))

    # Step 3: across the line.
    pairs = across_the_line(table, "key")
    pairs_fixed = across_the_line(table, "key_repaired")
    in_groups = set(members["record_id"])
    across = across_counts(pairs, in_groups)
    print(f"\nStep 3: pairs of a new record and a Lunaris copy or DOI second copy with the same title and abstract: "
          f"{len(pairs)} (on repaired text: {len(pairs_fixed)})\n" + across.to_string(index=False))
    if not pairs.empty:
        print("\nAcross the line, by kind and flags (pairs)")
        print(pairs.groupby(["other_is", "same_doi_group", "kind"]).size().to_string())

    # Step 4: flags.
    flags = flag_counts(summary)
    print("\nStep 4: groups with each flag (records differ in ...)\n" + flags.to_string(index=False))
    short = summary[summary["short_or_generic"] != ""]
    if not short.empty:
        print("\nShort or generic texts\n" + short[["group", "records", "datasources", "short_or_generic", "title"]].to_string(index=False))

    # Side check: records the rule cannot see (empty abstract).
    left_out, title_only = no_abstract_side_check(table)
    print("\nLeft out of the rule (empty title or abstract), by group and datasource\n" + left_out.to_string(index=False))
    print(f"New records with no abstract that share a title: {title_only['group'].nunique() if not title_only.empty else 0}"
          f" title(s), {len(title_only)} records")
    if not title_only.empty:
        print(title_only[["group", "record_id", "datasource", "doi", "title"]].to_string(index=False))

    # Step 5: sample.
    picked = draw_sample(summary)
    sample = members[members["group"].isin(picked)]
    print(f"\nStep 5: {len(picked)} groups drawn with seed {SEED}: {picked}")
    print(summary[summary["group"].isin(picked)].groupby("kind").size().to_string())

    write_csv(summary, "groups_summary.csv")
    write_csv(members, "groups_records.csv")
    write_csv(by_kind, "counts_by_kind.csv")
    write_csv(by_ds_group, "counts_by_group_datasource.csv")
    write_csv(by_ds_records, "counts_by_record_datasource.csv")
    write_csv(effect, "repair_effect.csv")
    write_csv(summary_fixed, "groups_summary_repaired_text.csv")
    write_csv(pairs, "across_the_line_pairs.csv")
    write_csv(across, "across_the_line_counts.csv")
    write_csv(flags, "flag_counts.csv")
    write_csv(left_out, "left_out_no_abstract_counts.csv")
    write_csv(title_only, "no_abstract_same_title_records.csv")
    write_csv(sample.merge(summary[["group", "kind", "box_differs", "place_differs", "pubdate_differs",
                                    "datasource_differs", "authors_differ", "short_or_generic", "same_source_id"]],
                           on="group"), "sample_20_groups.csv")
    print(f"\nSaved to {OUT}")


if __name__ == "__main__":
    main()
