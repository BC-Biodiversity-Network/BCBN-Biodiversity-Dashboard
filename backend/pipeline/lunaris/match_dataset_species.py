"""
What it does: Matches the organism names of the shown Lunaris datasets to
  the species on the site, and writes the match table.
When to run: Every month, step L11a: it must follow every GBIF update,
  because the species it matches to, their keys and their names come
  from species_card_gbif.parquet and bcsee_status_by_gbif_species.parquet,
  which steps 6 and 10 of the monthly update write again. Also after L9,
  when the datasets change.
Where it runs: the Mac.
Input:
  (The default paths come from lunaris_settings.py: EXPORT_DIR; --set
  NAME=value changes one for a run.)
  - --datasets: data/lunaris_export/lunaris_datasets.parquet. Written by
    export_lunaris_datasets.py (L9).
  - --species: data/api/species_card_gbif.parquet. Written by
    pipeline/gbif/build_species_tables.py (step 6 of the monthly
    update).
  - --bcsee: data/api/bcsee_status_by_gbif_species.parquet. Written by
    pipeline/bcsee/build_bcsee_status_display.py (step 10).
  - --manual: dataset_species_names_manual.csv next to this script: the
    hand-checked names. Hand-kept, in git; the status columns of its
    rows with decided_by "rules" are filled by
    check_dataset_species_names.py (L11b), those of rows with decided_by
    "hand" by a person.
Output:
  - --out (default data/lunaris_species_match/
    dataset_species_matches.parquet): one row per dataset and name. Read
    by check_dataset_species_names.py (L11b),
    export_dataset_species_links.py (L11c) and
    exploration/dataone/report_dataone_species_links.py.
  - sample30.csv in --report-dir (required): 30 linked rows drawn with
    seed 20261029, for a person to read; read by no script.
Rules:
  1. Stops if --out exists already, or sample30.csv exists in
     --report-dir.
  2. Names are compared written the way the site's species search
     writes them (search_norm: lower case, no accents, and so on).
  3. A name in brackets, and each part between slashes, is a name of
     its own; commas, "and" and "or" are not split on.
  4. An abbreviated genus ("O. keta") is written out only when exactly
     one genus of the site with that letter starts another name of the
     same dataset.
  5. One species matches: linked (scientific, common or
     expanded_abbreviation). More than one: ambiguous, not linked. None:
     group_word when it is one word once "sp." or "spp." is dropped,
     else unmatched. A genus or family is also noted (higher_taxon).
  6. A name not linked that way is linked by the hand list only if its
     row has status confirmed and checked_by and checked_date filled
     (status "manual").
  7. Stops, listing every problem, if a row of the hand list has an
     unknown status, or a confirmed row lacks checked_by or
     checked_date, is not written as search_norm writes it, is there
     twice, names a key with no card, names a species_name that is not
     the card's, or has a date not written YYYY-MM-DD.
Details: below.

Matches the organism names of the exported Lunaris datasets
(lunaris_datasets.parquet, both filter 2 runs) to the species on the site
(species_card_gbif.parquet), for "N datasets mention this species" on a
species card and links from a dataset back to its species. It only builds
and checks the matching: it writes the match table, prints a report and
writes a sample of 30 linked names (sample30.csv in --report-dir), and
changes nothing the site reads.

The names a dataset name can match are exactly the names the site's
species search finds a species by (SEARCH_INDEX_SQL in api/search.py),
written the same way (the search_norm macro: lower case, no accents,
apostrophes dropped, other punctuation turned into spaces, a lone "x"
dropped):
  scientific  the card's Catalogue of Life name, also without a subgenus
              (col_name), the names of keys merged into it (merged_name),
              and the scientific labels of its BCSEE entries
              (bcsee_scientific_label)
  common      the English name of its species-level BCSEE entry
              (english_name) and of its other BCSEE entries, such as a
              population (bcsee_entry_english_name). Our table has no other
              common names, so species BCSEE does not list can only be
              matched by their scientific name.

The steps for each dataset:
  1. Each name as written is split into separate names (split_entry): a
     name in brackets is a name of its own ("picea glauca (white spruce)"),
     and so is each part between slashes ("red fox / arctic fox"). Commas
     outside brackets, "and" and "or" are not split on: they are mostly
     reversed names ("Cherries, sweet") or shared words ("Red-necked and
     Red Phalaropes").
  2. An abbreviated genus ("O. keta") is written out only when exactly one
     genus of our table with that first letter starts another name of the
     same dataset ("Oncorhynchus nerka"); otherwise it stays unmatched.
  3. Each name is matched exactly. One species: linked, by scientific or
     common name, or via an expanded abbreviation. More than one species:
     ambiguous, not linked. None: a group word when it is one word once
     "sp." or "spp." is dropped ("fish", "kelp", "salmon", "Mytilus spp."),
     else unmatched. Names that are a genus or family of our table are
     also marked (higher_taxon), for later.
  4. A name the exact match does not link (ambiguous, a group word or
     unmatched) is looked up in the hand-checked list,
     dataset_species_names_manual.csv (next to this script), like
     species_key_merge_manual.csv: a name as written (search_norm), the
     species it is, why, and how the row was checked (status, evidence).
     Only rows with status confirmed and checked_by and checked_date filled
     are used; each must name a species key on the site, with that card's
     name in species_name, or the run stops. A name linked this way has
     status "manual". Deferred, rejected and unchecked rows change nothing.

The match table has one row per dataset and name (see COLUMNS in
match_rows), every name kept as written.

Run, from backend/ (--report-dir is required):
    python pipeline/lunaris/match_dataset_species.py --report-dir <folder>
"""

import argparse
import os
import re
import sys

import duckdb
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, BACKEND)
sys.path.insert(0, HERE)
from api.search import SEARCH_INDEX_SQL, SEARCH_NORM_MACRO  # noqa: E402
import lunaris_settings as settings  # noqa: E402

DEFAULT_DATASETS = settings.EXPORT_DATASETS  # from lunaris_settings.py (EXPORT_DIR)
DEFAULT_SPECIES = "data/api/species_card_gbif.parquet"
DEFAULT_BCSEE = "data/api/bcsee_status_by_gbif_species.parquet"
DEFAULT_OUT = "data/lunaris_species_match/dataset_species_matches.parquet"
DEFAULT_MANUAL = os.path.join(HERE, "dataset_species_names_manual.csv")

# The columns of the hand-checked list. datasets_affected is for the reader
# only (how many datasets had the name when the row was written).
# decided_by says who decided the row's status: "hand" (a person; L11b
# never changes the row) or "rules" (L11b's fixed rules; empty on a new row
# means the same).
MANUAL_COLUMNS = ["name_as_written", "specieskey", "species_name", "reason", "datasets_affected",
                  "status", "evidence", "decided_by", "checked_by", "checked_date"]
# The statuses a row of the hand-checked list can have (empty: not checked
# yet). Only confirmed rows are used.
MANUAL_STATUSES = {"", "confirmed", "deferred", "rejected"}

# The statuses of a name that is linked to a species.
LINKED = {"scientific", "common", "expanded_abbreviation", "manual"}

# The fields of the site's name index, by the kind of name they are, each
# in order of preference for saying how a name matched.
SCIENTIFIC_FIELDS = ["col_name", "merged_name", "bcsee_scientific_label"]
COMMON_FIELDS = ["english_name", "bcsee_entry_english_name"]
FIELD_ORDER = {field: n for n, field in enumerate(SCIENTIFIC_FIELDS + COMMON_FIELDS)}

# Words that only say "some species of" a genus; dropped when deciding
# whether a name is a group word or a genus.
RANK_WORDS = {"sp", "spp"}

# An abbreviated genus at the start of a name: one letter, a full stop, and
# then a lower-case word ("O. keta", "R. t. granti").
ABBREVIATION = re.compile(r"^\s*([A-Za-z])\.\s*[a-z]")

# The match table's columns, in order.
COLUMNS = ["dataset_id", "frontend_group", "entry", "name", "runs", "name_norm", "status", "specieskey",
           "matched_name", "matched_field", "expanded_name", "candidates", "candidate_names",
           "higher_taxon", "higher_taxon_rank"]


# --- Reading ---------------------------------------------------------------

def open_species(species_path, bcsee_path):
    """
    Return a DuckDB connection with the site's species name index
    (search_names), built exactly as the API builds it, and the
    search_norm macro.
    """
    con = duckdb.connect()
    con.execute(f"CREATE VIEW species_card AS SELECT * FROM read_parquet('{species_path}')")
    con.execute(f"CREATE VIEW bcsee_status AS SELECT * FROM read_parquet('{bcsee_path}')")
    con.execute(SEARCH_NORM_MACRO)
    con.execute(SEARCH_INDEX_SQL)
    return con


def name_lookup(con):
    """Return {written name: [(specieskey, field, name), ...]} from the name index (search_names)."""
    lookup = {}
    for key, field, name, norm in con.execute(
            "SELECT specieskey, field, name, norm FROM search_names ORDER BY specieskey, field, name").fetchall():
        lookup.setdefault(norm, []).append((key, field, name))
    return lookup


def higher_taxa(con):
    """Return ({written genus: genus}, {written family: family}) from the species table."""
    genera = dict(con.execute(
        "SELECT DISTINCT search_norm(genus), genus FROM species_card WHERE coalesce(genus, '') <> ''").fetchall())
    families = dict(con.execute(
        "SELECT DISTINCT search_norm(family), family FROM species_card WHERE coalesce(family, '') <> ''").fetchall())
    return genera, families


def species_names(con):
    """Return {specieskey: (Catalogue of Life name, English name or None)} for the report."""
    rows = con.execute("""
        SELECT c.specieskey, c.col_name,
               (SELECT max(n.name) FROM search_names AS n
                WHERE n.specieskey = c.specieskey AND n.field = 'english_name') AS english
        FROM species_card AS c""").fetchall()
    return {key: (name, english) for key, name, english in rows}


def normalise_all(con, names):
    """Return {name: name written the search way} for every name, using the site's search_norm macro."""
    frame = pd.DataFrame({"name": sorted(set(names))})
    con.register("names_to_normalise", frame)
    written = dict(con.execute("SELECT name, search_norm(name) FROM names_to_normalise").fetchall())
    con.unregister("names_to_normalise")
    return written


def read_manual_names(path):
    """
    Read the hand-checked list, if the file exists, as a list of dicts with
    every value stripped of spaces (empty rows dropped). Stops if a column
    is missing.
    """
    if not os.path.exists(path):
        return []
    rows = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    missing = [column for column in MANUAL_COLUMNS if column not in rows.columns]
    if missing:
        raise SystemExit(f"ERROR: {path} has no column(s) {missing}")
    rows = [{key: value.strip() for key, value in row.items()} for row in rows.to_dict("records")]
    return [row for row in rows if any(row.values())]


def is_confirmed(row):
    """Return True if a hand-checked row is to be used: status confirmed, checked_by and checked_date filled."""
    return row["status"] == "confirmed" and bool(row["checked_by"]) and bool(row["checked_date"])


def check_manual_names(con, rows, path):
    """
    Check the confirmed rows of the hand-checked list and return them as
    {name_as_written: row}. Stops, listing every problem, if any row has a
    status other than MANUAL_STATUSES, a row has status confirmed but no
    checked_by or checked_date, or a confirmed row's name is not written
    the way the matcher writes names (search_norm), its name is given
    twice, its specieskey has no card on the site, its species_name is not
    that card's name, or its checked_date is not YYYY-MM-DD. Other rows are
    not checked further or used.
    """
    problems = []
    for row in rows:
        if row["status"] not in MANUAL_STATUSES:
            problems.append(f"{row['name_as_written']!r}: status {row['status']!r} is not one of "
                            f"confirmed, deferred, rejected (or empty)")
        elif row["status"] == "confirmed" and not is_confirmed(row):
            problems.append(f"{row['name_as_written']!r}: status confirmed needs checked_by and checked_date")
    if problems:
        raise SystemExit(f"ERROR: {path}: rows refused:\n  " + "\n  ".join(problems))
    confirmed = [row for row in rows if is_confirmed(row)]
    if not confirmed:
        return {}
    cards = dict(con.execute("SELECT specieskey, col_name FROM species_card").fetchall())
    written = normalise_all(con, [row["name_as_written"] for row in confirmed])
    problems, seen = [], set()
    for row in confirmed:
        name, key = row["name_as_written"], row["specieskey"]
        if written[name] != name:
            problems.append(f"{name!r} is not written the way the matcher writes names ({written[name]!r})")
        if name in seen:
            problems.append(f"{name!r} is given more than once")
        seen.add(name)
        if key not in cards:
            problems.append(f"{name!r}: specieskey {key!r} has no card on the site")
        elif row["species_name"] != cards[key]:
            problems.append(f"{name!r}: species_name {row['species_name']!r} is not the card's name "
                            f"{cards[key]!r} for {key}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["checked_date"]):
            problems.append(f"{name!r}: checked_date {row['checked_date']!r} is not YYYY-MM-DD")
    if problems:
        raise SystemExit(f"ERROR: {path}: confirmed rows refused:\n  " + "\n  ".join(problems))
    return {row["name_as_written"]: row for row in confirmed}


# --- One dataset -----------------------------------------------------------

def split_entry(entry):
    """
    Return the separate names in one organism entry as written: each part in
    brackets is a name, and so is what is left outside them ("sockeye (O.
    nerka) salmon" gives "sockeye salmon" and "O. nerka"); a list inside
    brackets is split on commas; every part is split on slashes. Empty
    parts are dropped.
    """
    inside = re.findall(r"\(([^()]*)\)", entry)
    outside = re.sub(r"\s*\([^()]*\)\s*", " ", entry)
    parts = [outside] + [piece for text in inside for piece in text.split(",")]
    names = []
    for part in parts:
        for piece in part.split("/"):
            piece = " ".join(piece.split())
            if piece and piece not in names:
                names.append(piece)
    return names


def runs_of(name, organisms_4b, organisms_35b):
    """Return which filter 2 runs gave an entry ("4b", "35b" or "both"), ignoring letter case."""
    in_4b = name.lower() in {n.lower() for n in organisms_4b}
    in_35b = name.lower() in {n.lower() for n in organisms_35b}
    return "both" if in_4b and in_35b else "4b" if in_4b else "35b" if in_35b else ""


def without_rank_words(norm):
    """Return a written name without the words that only say "some species of" ("mytilus spp" gives "mytilus")."""
    return " ".join(word for word in norm.split() if word not in RANK_WORDS)


def dataset_genera(norms, genera):
    """Return the genera of our table that start a name of the dataset (a written name of two words or more)."""
    found = set()
    for norm in norms:
        words = norm.split()
        if len(words) >= 2 and len(words[0]) > 1 and words[0] in genera:
            found.add(words[0])
    return found


def expand_abbreviation(name, norm, genera_here):
    """
    Return the written name with its abbreviated genus written out, or None:
    when the name starts with an abbreviated genus and exactly one genus of
    the dataset (genera_here) starts with that letter.
    """
    match = ABBREVIATION.match(name)
    words = norm.split()
    if not match or len(words) < 2 or words[0] != match.group(1).lower():
        return None
    candidates = sorted(genus for genus in genera_here if genus.startswith(words[0]))
    if len(candidates) != 1:
        return None
    return " ".join([candidates[0]] + words[1:])


def classify(norm, lookup, genera, families, expanded=None, manual=None):
    """
    Return the match of one written name (norm, or expanded when its genus
    was written out) as a dict: status, specieskey, matched_name,
    matched_field, candidates, candidate_names, higher_taxon and
    higher_taxon_rank (see the top of this file). manual holds the
    confirmed hand-checked rows by name (check_manual_names); one is used
    only when the exact match links nothing.
    """
    result = exact_match(norm, lookup, genera, families, expanded)
    row = (manual or {}).get(expanded or norm) or (manual or {}).get(norm)
    if row and result["status"] not in LINKED:
        result.update(status="manual", specieskey=row["specieskey"], matched_name=row["species_name"],
                      matched_field="manual")
    return result


def exact_match(norm, lookup, genera, families, expanded=None):
    """Return the exact match of one written name, as classify describes, without the hand-checked list."""
    target = expanded or norm
    hits = lookup.get(target, [])
    keys = sorted({key for key, _, _ in hits})
    result = {"status": "unmatched", "specieskey": None, "matched_name": None, "matched_field": None,
              "candidates": [], "candidate_names": [], "higher_taxon": None, "higher_taxon_rank": None}
    if len(keys) == 1:
        # The best field it matched in: a scientific name before a common one.
        best = min(hits, key=lambda hit: (FIELD_ORDER.get(hit[1], len(FIELD_ORDER)), hit[2]))
        scientific = best[1] in SCIENTIFIC_FIELDS
        result.update(specieskey=keys[0], matched_name=best[2], matched_field=best[1],
                      status="expanded_abbreviation" if expanded else "scientific" if scientific else "common")
        return result
    if len(keys) > 1:
        names = {key: name for key, _, name in reversed(hits)}
        result.update(status="ambiguous", candidates=keys, candidate_names=[names[key] for key in keys])
        return result
    bare = without_rank_words(target)
    if bare in genera:
        result.update(higher_taxon=genera[bare], higher_taxon_rank="genus")
    elif bare in families:
        result.update(higher_taxon=families[bare], higher_taxon_rank="family")
    if len(bare.split()) == 1:
        result["status"] = "group_word"
    return result


def match_rows(record, norms, lookup, genera, families, manual=None):
    """
    Return the match table rows of one dataset (a dict with id,
    frontend_group, organisms, organisms_4b and organisms_35b): one per
    name after splitting, in the order of COLUMNS. norms gives every name
    written the search way; manual the confirmed hand-checked rows.
    """
    pairs = [(entry, name) for entry in record["organisms"] for name in split_entry(entry)]
    genera_here = dataset_genera([norms[name] for _, name in pairs], genera)
    rows, seen = [], set()
    for entry, name in pairs:
        norm = norms[name]
        if not norm or norm in seen:
            continue
        seen.add(norm)
        expanded = expand_abbreviation(name, norm, genera_here)
        rows.append({
            "dataset_id": record["id"], "frontend_group": record["frontend_group"], "entry": entry,
            "name": name, "runs": runs_of(entry, record["organisms_4b"], record["organisms_35b"]),
            "name_norm": norm, "expanded_name": expanded,
            **classify(norm, lookup, genera, families, expanded, manual),
        })
    return rows


# --- The report ------------------------------------------------------------

def possible_typos(con, names, max_distance=2, min_length=5):
    """
    Return the names (written the search way) that are one or two letters
    away from a name in the site's name index, with the nearest names, as a
    DataFrame (name_norm, distance, near_name, near_field, specieskey). Only
    names of at least min_length letters are checked, and only against
    names with the same first letter (so a slip in the very first letter is
    not found; checking every pair took minutes). For listing only: nothing
    is linked.
    """
    names = sorted({name for name in names if len(name) >= min_length})
    con.register("typo_names", pd.DataFrame({"name_norm": names}))
    found = con.execute(f"""
        SELECT t.name_norm, levenshtein(t.name_norm, s.norm) AS distance, s.name AS near_name,
               s.field AS near_field, s.specieskey
        FROM typo_names AS t JOIN search_names AS s
          ON left(t.name_norm, 1) = left(s.norm, 1)
         AND length(s.norm) BETWEEN length(t.name_norm) - {max_distance} AND length(t.name_norm) + {max_distance}
        WHERE levenshtein(t.name_norm, s.norm) BETWEEN 1 AND {max_distance}
        ORDER BY t.name_norm, distance, near_name""").df()
    con.unregister("typo_names")
    return found


def print_report(table, typos, names_by_key, out_dir, seed):
    """Print the report (the numbered points of the request) and write the sample of linked rows."""
    linked = table[table["specieskey"].notna()]
    print("1. Datasets with at least one linked species")
    for group, frame in table.groupby("frontend_group"):
        total = frame["total_in_group"].iloc[0]
        with_link = frame.loc[frame["specieskey"].notna(), "dataset_id"].nunique()
        print(f"   {group}: {with_link:,} of {total:,} ({with_link / total:.1%})")

    print("\n2. Names (one per dataset and name after splitting)")
    counts = table["status"].value_counts()
    for status in ["scientific", "common", "expanded_abbreviation", "manual", "ambiguous", "group_word",
                   "unmatched"]:
        rows = table[table["status"] == status]
        print(f"   {status:22s} {counts.get(status, 0):6,} rows, {rows['name_norm'].nunique():5,} distinct names")
    print(f"   {'total':22s} {len(table):6,} rows, {table['name_norm'].nunique():5,} distinct names")
    taxa = table[table["higher_taxon"].notna()]
    print(f"   names that are a genus or family of our table (not linked): {len(taxa):,} rows, "
          f"{taxa['name_norm'].nunique():,} distinct; by rank {taxa['higher_taxon_rank'].value_counts().to_dict()}")
    print(f"   matched fields: {linked['matched_field'].value_counts().to_dict()}")
    abbreviated = table[table["name"].str.match(ABBREVIATION) & table["expanded_name"].isna()]
    print(f"   abbreviated genera left as they are (no single genus in the dataset): {len(abbreviated):,} rows")

    print("\n3a. The 30 most frequent unmatched names (datasets)")
    unmatched = table[table["status"] == "unmatched"].groupby("name_norm")["dataset_id"].nunique()
    for norm, n in unmatched.sort_values(ascending=False).head(30).items():
        print(f"   {n:4d}  {norm}")
    print("\n3b. Ambiguous names and their candidate species")
    ambiguous = table[table["status"] == "ambiguous"].drop_duplicates("name_norm")
    for _, row in ambiguous.sort_values("name_norm").iterrows():
        n = table.loc[table["name_norm"] == row["name_norm"], "dataset_id"].nunique()
        options = "; ".join(f"{key} {names_by_key[key][0]}" for key in row["candidates"])
        print(f"   {row['name_norm']} ({n} datasets): {options}")

    print(f"\n4. Possible typos: names not linked that are one or two letters from a site name "
          f"({typos['name_norm'].nunique()} names; nearest only)")
    for norm, rows in typos.groupby("name_norm"):
        nearest = rows[rows["distance"] == rows["distance"].min()]
        near = "; ".join(f"{r.near_name} [{r.near_field}, {r.specieskey}]" for r in nearest.head(3).itertuples())
        print(f"   {norm} -> {near} (distance {nearest['distance'].iloc[0]})")

    print("\n5. The 20 species with the most datasets")
    top = linked.groupby("specieskey")["dataset_id"].nunique().sort_values(ascending=False).head(20)
    for key, n in top.items():
        name, english = names_by_key[key]
        print(f"   {n:4d}  {key}  {name}{f' ({english})' if english else ''}")

    sample = linked.sample(n=min(30, len(linked)), random_state=seed)
    sample = sample.assign(species_name=sample["specieskey"].map(lambda key: names_by_key[key][0]),
                           english_name=sample["specieskey"].map(lambda key: names_by_key[key][1]))
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "sample30.csv")
    sample[["dataset_id", "frontend_group", "entry", "name", "status", "expanded_name", "matched_name",
            "matched_field", "specieskey", "species_name", "english_name"]].to_csv(path, index=False, mode="x")
    print(f"\n6. Wrote a sample of {len(sample)} linked rows (seed {seed}) to {path}")


def main():
    """Build the match table, write it, and print the report."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--datasets", default=DEFAULT_DATASETS)
    parser.add_argument("--species", default=DEFAULT_SPECIES)
    parser.add_argument("--bcsee", default=DEFAULT_BCSEE)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--manual", default=DEFAULT_MANUAL, help="the hand-checked name list")
    parser.add_argument("--report-dir", required=True, help="folder for sample30.csv (must not hold one yet)")
    parser.add_argument("--seed", type=int, default=20261029)
    settings.add_set_option(parser)
    args = parser.parse_args()
    if os.path.exists(args.out):
        raise SystemExit(f"ERROR: {args.out} already exists; move it away first")

    con = open_species(args.species, args.bcsee)
    manual_rows = read_manual_names(args.manual)
    manual = check_manual_names(con, manual_rows, args.manual)
    statuses = pd.Series([row["status"] or "not checked" for row in manual_rows]).value_counts().to_dict()
    print(f"{args.manual}: {len(manual_rows)} rows {statuses}; {len(manual)} confirmed and used")
    lookup = name_lookup(con)
    genera, families = higher_taxa(con)
    datasets = pd.read_parquet(args.datasets, columns=["id", "frontend_group", "organisms", "organisms_4b",
                                                       "organisms_35b"])
    records = datasets.to_dict("records")
    names = [name for record in records for entry in record["organisms"] for name in split_entry(entry)]
    norms = normalise_all(con, names)
    rows = [row for record in records for row in match_rows(record, norms, lookup, genera, families, manual)]
    table = pd.DataFrame(rows, columns=COLUMNS)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    table.to_parquet(args.out, index=False)
    print(f"wrote {args.out}: {len(table):,} rows for {table['dataset_id'].nunique():,} datasets\n")

    report = table.assign(total_in_group=table["frontend_group"].map(datasets["frontend_group"].value_counts()))
    not_linked = table.loc[table["status"].isin(["unmatched", "group_word"]), "name_norm"]
    print_report(report, possible_typos(con, not_linked), species_names(con), args.report_dir, args.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
