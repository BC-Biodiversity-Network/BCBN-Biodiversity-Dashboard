"""
What it does: Checks the rows of the hand-checked name list by fixed
  rules, partly by asking GBIF's species API, and writes each row's
  status (confirmed, deferred or rejected) back into the list. Rows a
  person decided (decided_by "hand") are never changed.
When to run: Every month, step L11b, when rows were added to
  dataset_species_names_manual.csv: it must follow every GBIF update,
  because it checks names against the species in
  species_card_gbif.parquet. Run match_dataset_species.py (L11a) again
  afterwards, so the new confirmed rows are used. Needs --checked-by,
  the name of the person running it.
Where it runs: the Mac (it asks GBIF's API unless --offline).
Input:
  - --manual: dataset_species_names_manual.csv next to this script.
    Hand-kept, in git.
  - --matches: data/lunaris_species_match/
    dataset_species_matches.parquet, for the names as written. Written
    by match_dataset_species.py (L11a).
  - --species and --bcsee: data/api/species_card_gbif.parquet and
    data/api/bcsee_status_by_gbif_species.parquet. Written by
    pipeline/gbif/build_species_tables.py (step 6) and
    pipeline/bcsee/build_bcsee_status_display.py (step 10). Give this
    month's files (pipeline/monthly_dataset_links.py gives those of the
    site files).
  - --cache: data/lunaris_species_match/gbif_name_checks.json, earlier
    GBIF answers, if there.
  - GBIF's species API (species/match and species), for names not in
    the cache.
Output:
  - dataset_species_names_manual.csv, written over with status,
    evidence, decided_by, checked_by and checked_date filled (rows with
    decided_by "hand" exactly as they were). Read by
    match_dataset_species.py (L11a) and export_dataset_species_links.py
    (L11c).
  - gbif_name_checks.json: the cache, with any new answers. Read by this
    script on its next run.
Rules:
  0. A row with decided_by "hand" was decided by a person and is
     written back exactly as it was, whatever the rules say; if the
     rules would give another status or evidence, that is printed as a
     note. Every other row (decided_by "rules", or empty on a new row)
     is checked by rules 1 to 5 and gets decided_by "rules". Stops if
     decided_by is anything else, or a hand row has no status,
     checked_by or checked_date.
  1. Rows listed in FOR_REVIEW (subspecies, varieties, populations,
     common names BCSEE lacks, other Latin endings) are always deferred.
  2. Rows whose reason starts "Plural:" are confirmed only if the name
     without its final "s" or "es" is a species-level BCSEE English name
     of that species.
  3. Common names are confirmed only if they differ from a species-level
     BCSEE English name only by spaces, hyphens, apostrophes, case, a
     final "s" or "es", or a US spelling (gray, harbor, color, colored).
  4. Scientific names: rejected if GBIF has that exact name for another
     species; confirmed if GBIF has no other taxon with that name and
     its match goes to our species; otherwise deferred.
  5. Names are compared without subgenus and without case.
  6. New GBIF calls wait 1 second apart; --offline uses only the cache.
  7. A row it confirms or rejects for the first time, or with a result
     different from the one the list holds, gets checked_by from
     --checked-by (required) and checked_date the day of the run; a row
     whose status and evidence come out the same keeps its own checked_by
     and checked_date. A row the rules defer has neither.
  8. Requests carry the User-Agent of lunaris_settings.py (USER_AGENT:
     the project and a contact).
Details: below.

Checks the rows of the hand-checked name list for species matching
(dataset_species_names_manual.csv, read by match_dataset_species.py) by
fixed rules, and fills in each row's status (confirmed, deferred or
rejected), evidence, decided_by, checked_by and checked_date. Only
confirmed rows are ever used by the matcher.

Hand decisions: a person who settles a row the rules cannot (or overrules
them) writes its status and evidence, decided_by "hand", their name in
checked_by and the day in checked_date. This script then leaves the row as
it is on every run; it only prints what the rules would say if that
differs. To hand a row back to the rules, set decided_by to "rules".

Each row is one of four kinds, checked in this order:
  review      the names listed in FOR_REVIEW: a subspecies, variety,
              population or form linked to the species card, a common
              name BCSEE does not have, or a Latin gender ending that
              differs from the card's name. Always deferred.
  plural      rows whose reason starts "Plural:". Confirmed only if the
              name without its final "s" or "es" is exactly (as the matcher
              writes names) a species-level BCSEE English name of that
              species; otherwise deferred.
  common      the other rows whose name is closer to one of the species'
              English names than to its scientific names. Confirmed only if
              the name differs from a species-level BCSEE English name of
              the species only by spaces, hyphens, apostrophes, letter case,
              a final "s" or "es", or a US instead of a Canadian spelling
              (gray for grey, harbor for harbour). A name that only matches
              a BCSEE entry below the species (a variety or population), or
              differs in any other way, is deferred.
  scientific  the rest. The name as written in the datasets is looked up
              in the GBIF species API: the name match (with the species'
              kingdom as a hint) and the exact name in the GBIF Backbone.
              - GBIF has that exact name as its own accepted taxon, or as a
                synonym, of a species other than ours: rejected.
              - GBIF has no taxon with exactly that name (or it is our
                species' own name with an authority, or a synonym of our
                species), and its match goes to our species: confirmed.
              - GBIF matches the name only above species level (match type
                HIGHERRANK) or not at all (NONE): the species was chosen
                from the spelling alone, so deferred for a person to check.
              - Anything else (the match goes to another species, or the
                answers disagree): deferred.
Species names are compared without subgenus and without letter case.

GBIF answers are kept in a cache file (DEFAULT_CACHE), so the check can be
run again without calling GBIF; new calls wait CALL_DELAY seconds apart.

Run, from backend/:
    python pipeline/lunaris/check_dataset_species_names.py --checked-by "<your name>"
"""

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
from datetime import date
import urllib.request

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import match_dataset_species as ms  # noqa: E402
import lunaris_settings as settings  # noqa: E402

DEFAULT_MATCHES = ms.DEFAULT_OUT
DEFAULT_CACHE = "data/lunaris_species_match/gbif_name_checks.json"

# Who decided a row's status (the decided_by column): a person, or this
# script's rules. Empty on a new row means "rules".
HAND, RULES = "hand", "rules"
DECIDED_BY = {"", HAND, RULES}

GBIF_MATCH = "https://api.gbif.org/v1/species/match"
GBIF_NAMES = "https://api.gbif.org/v1/species"
GBIF_BACKBONE = "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"
# Seconds between two calls to GBIF, to be polite to the API.
CALL_DELAY = 1.0

# Rows always deferred, with why (step 5 of the request of 2026-10-29).
NEEDS_REVIEW = "needs human review: subspecies, variety, population or form linked to the species card"
NOT_IN_BCSEE = "common name not in BCSEE"
GENDER = "needs human review: the Latin gender ending differs from the card's name"
FOR_REVIEW = {
    "kokanee": f"{NEEDS_REVIEW} (kokanee is the lake-resident form of sockeye salmon)",
    "roosevelt elk": f"{NEEDS_REVIEW} (Roosevelt elk is a subspecies of elk)",
    "coastal douglas fir": f"{NEEDS_REVIEW} (coast Douglas-fir is a variety)",
    "nooksackdace": f"{NEEDS_REVIEW} (Nooksack Dace is a population of longnose dace)",
    "bull kelp": NOT_IN_BCSEE,
    "giant kelp": NOT_IN_BCSEE,
    "nereocystis luetkeana": f"{GENDER} (luetkeana, card luetkeanus)",
    "dictyna brevitarsa": f"{GENDER} (brevitarsa, card brevitarsus)",
    "scironis sima": f"{GENDER} (sima, card simus)",
}

# US spellings and their Canadian forms, word by word.
US_TO_CANADIAN = {"gray": "grey", "harbor": "harbour", "color": "colour", "colored": "coloured"}


# --- Reading ---------------------------------------------------------------

def species_facts(con):
    """
    Return {specieskey: facts} for every card: its name (col_name), kingdom,
    species-level BCSEE English names (english), English names of BCSEE
    entries below the species (entry_english) and scientific names as the
    matcher writes them (scientific).
    """
    facts = {key: {"col_name": name, "kingdom": kingdom or "", "english": [], "entry_english": [],
                   "scientific": []}
             for key, name, kingdom in con.execute("SELECT specieskey, col_name, kingdom FROM species_card").fetchall()}
    for key, field, name, norm in con.execute("SELECT specieskey, field, name, norm FROM search_names").fetchall():
        if field == "english_name":
            facts[key]["english"].append(name)
        elif field == "bcsee_entry_english_name":
            facts[key]["entry_english"].append(name)
        else:
            facts[key]["scientific"].append(norm)
    return facts


def written_forms(matches_path):
    """Return {name as the matcher writes it: the most frequent form written in the datasets}."""
    table = pd.read_parquet(matches_path, columns=["name", "name_norm"])
    return table.groupby("name_norm")["name"].agg(lambda names: names.value_counts().index[0]).to_dict()


# --- Words -----------------------------------------------------------------

def plain(text):
    """Return text in lower case with accents removed (as the matcher's search_norm does)."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def search_way(text):
    """Return text written the way the matcher writes names (search_norm), in Python."""
    words = re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’‘`]", "", plain(text))).split()
    return " ".join(word for word in words if word != "x")


def squashed(text):
    """Return text with only its letters and digits, in lower case: spaces, hyphens and apostrophes gone."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"['’‘`]", "", plain(text)))


def to_canadian(name):
    """Return a name with US spellings written the Canadian way, and the words changed."""
    words = name.split()
    changed = [f"{word} for {US_TO_CANADIAN[word]}" for word in words if word in US_TO_CANADIAN]
    return " ".join(US_TO_CANADIAN.get(word, word) for word in words), changed


def species_name_key(name):
    """Return a species name for comparing: without a subgenus in brackets, an authority or letter case."""
    words = re.sub(r"\([^)]*\)", " ", name or "").split()
    return " ".join(words[:2]).lower()


def levenshtein(a, b):
    """Return how many single-letter changes turn a into b."""
    previous = list(range(len(b) + 1))
    for i, letter_a in enumerate(a, 1):
        current = [i]
        for j, letter_b in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (letter_a != letter_b)))
        previous = current
    return previous[-1]


# --- The four kinds of row -------------------------------------------------

def row_kind(row, facts):
    """Return the kind of a row: review, plural, common or scientific (see the top of this file)."""
    name = row["name_as_written"]
    if name in FOR_REVIEW:
        return "review"
    if row["reason"].startswith("Plural:"):
        return "plural"
    species = facts[row["specieskey"]]
    english = [search_way(n) for n in species["english"] + species["entry_english"]]
    to_english = min((levenshtein(name, n) for n in english), default=10 ** 6)
    to_scientific = min((levenshtein(name, n) for n in species["scientific"]), default=10 ** 6)
    return "common" if to_english < to_scientific else "scientific"


def check_plural(name, species):
    """Return (status, evidence) for a plural row: confirmed if the singular is a species-level BCSEE English name."""
    for cut in ("s", "es"):
        if name.endswith(cut):
            for english in species["english"]:
                if search_way(english) == name[: -len(cut)]:
                    return "confirmed", f"singular '{name[: -len(cut)]}' is BCSEE's English name '{english}'"
    return "deferred", "the singular is not a species-level BCSEE English name of this species"


def common_difference(name, english):
    """
    Return the differences between a name (as the matcher writes it) and a
    BCSEE English name, as a list of words, if they are only spaces,
    hyphens, apostrophes, letter case, a final s or es, and US spellings;
    else None.
    """
    canadian, us_words = to_canadian(name)
    target = squashed(english)
    for cut in ("", "s", "es"):
        if cut and not canadian.endswith(cut):
            continue
        base = canadian[: -len(cut)] if cut else canadian
        if squashed(base) != target:
            continue
        differences = [f"US spelling ({', '.join(us_words)})"] if us_words else []
        if cut:
            differences.append(f"a final {cut}")
        if base != search_way(english):
            differences.append("spaces")
        written = english.lower()
        if "-" in written or "'" in written or "’" in written:
            differences.append("hyphens or apostrophes")
        if english != english.lower():
            differences.append("letter case")
        return differences
    return None


def check_common(name, species):
    """Return (status, evidence) for a common-name row (see the top of this file)."""
    for english in species["english"]:
        differences = common_difference(name, english)
        if differences is not None:
            return "confirmed", f"BCSEE English name '{english}'; differs only by {', '.join(differences)}"
    for english in species["entry_english"]:
        if common_difference(name, english) is not None:
            return "deferred", (f"BCSEE name '{english}' is on an entry below the species (subspecies, variety "
                                f"or population), not the species itself")
    if not species["english"]:
        entries = ", ".join(f"'{n}'" for n in species["entry_english"]) or "none"
        return "deferred", f"the species has no species-level BCSEE English name (entries below it: {entries})"
    names = ", ".join(f"'{n}'" for n in species["english"])
    return "deferred", (f"differs from the species' BCSEE English name(s) ({names}) by more than spaces, hyphens, "
                        f"apostrophes, case, a final s/es or US spelling")


def gbif_target(record):
    """Return the species name a GBIF name record stands for: its own for an accepted name, the accepted one for a synonym."""
    return species_name_key(record.get("species") or record.get("accepted") or record.get("canonicalName"))


def check_scientific(name_norm, written, our_name, match, exact):
    """
    Return (status, evidence) for a scientific row from the GBIF answers:
    match (the name match) and exact (the Backbone records found for the
    name). See the top of this file for the rules.
    """
    ours = species_name_key(our_name)
    query = species_name_key(match.get("canonicalName")) if match.get("matchType") == "EXACT" else None
    same_name = [r for r in exact if search_way(r.get("canonicalName", "")) in {name_norm, query}
                 and r.get("rank") in {"SPECIES", "SUBSPECIES", "VARIETY", "FORM"}]
    other = [r for r in same_name if gbif_target(r) != ours]
    if other:
        r = other[0]
        kind = "its own accepted taxon" if r.get("taxonomicStatus") in {"ACCEPTED", "DOUBTFUL"} else \
            f"a {r.get('taxonomicStatus', '').lower()} of {gbif_target(r).capitalize()}"
        return "rejected", f"GBIF: '{written}' is {kind} (key {r.get('key')}, {r.get('scientificName')})"
    match_target = species_name_key(match.get("species") or match.get("canonicalName"))
    match_type = match.get("matchType", "NONE")
    usage = f"usageKey {match.get('usageKey')}"
    if same_name:
        return "confirmed", (f"GBIF: '{written}' is {our_name} itself or its synonym "
                             f"(key {same_name[0].get('key')}, {same_name[0].get('scientificName')})")
    if match_type == "EXACT" and match_target == ours:
        return "confirmed", (f"GBIF: '{written}' matches {match.get('scientificName')} exactly ({usage}): "
                             f"the card's species, with its authority")
    if match_type == "FUZZY" and match_target == ours:
        return "confirmed", (f"GBIF: no taxon with exactly that name; fuzzy match to {match.get('scientificName')} "
                             f"({usage}; species {match.get('species')})")
    if match_type == "HIGHERRANK":
        return "deferred", (f"GBIF matched only at {match.get('rank', 'a higher').lower()} level "
                            f"({match.get('canonicalName')}), so the species was chosen from spelling alone; "
                            f"needs human review")
    if match_type == "NONE":
        return "deferred", "GBIF found no match, so the species was chosen from spelling alone; needs human review"
    return "deferred", (f"GBIF: no exact name, but its {match_type.lower()} match goes to another species: "
                        f"{match.get('scientificName')} ({usage})")


# --- GBIF ------------------------------------------------------------------

class MissingAnswer(SystemExit):
    """Raised offline when a GBIF answer is not in the cache."""


class GbifCache:
    """GBIF answers by request address, read from and written to a JSON file; new calls wait CALL_DELAY apart."""

    def __init__(self, path, offline=False, opener=None):
        """Read the cache file at path (if it exists). With offline, a missing answer stops the run."""
        self.path, self.offline = path, offline
        self.opener = opener or self.fetch
        self.answers = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        self.calls = 0

    @staticmethod
    def fetch(url):
        """Return the JSON answer of one GBIF request."""
        request = urllib.request.Request(url, headers=settings.HEADERS)
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    def get(self, url):
        """Return the answer for url, from the cache or from GBIF (then saved to the cache)."""
        if url not in self.answers:
            if self.offline:
                raise MissingAnswer(f"ERROR: no cached GBIF answer for {url}")
            if self.calls:
                time.sleep(CALL_DELAY)
            self.answers[url] = self.opener(url)
            self.calls += 1
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as handle:
                json.dump(self.answers, handle, indent=1, sort_keys=True)
        return self.answers[url]


def gbif_answers(cache, written, kingdom):
    """Return (match, exact records) from GBIF for a name as written, with the kingdom as a hint."""
    match_url = f"{GBIF_MATCH}?" + urllib.parse.urlencode(
        {"name": written, "kingdom": kingdom, "strict": "false", "verbose": "true"})
    names_url = f"{GBIF_NAMES}?" + urllib.parse.urlencode({"name": written, "datasetKey": GBIF_BACKBONE, "limit": 50})
    return cache.get(match_url), cache.get(names_url).get("results", [])


# --- The whole list --------------------------------------------------------

def check_hand_rows(rows):
    """
    Stop, listing every problem, if a row's decided_by is not hand, rules or
    empty, or a hand row has no status (confirmed, deferred or rejected),
    checked_by or checked_date.
    """
    problems = []
    for row in rows:
        decided_by = row.get("decided_by", "")
        if decided_by not in DECIDED_BY:
            problems.append(f"{row['name_as_written']!r}: decided_by {decided_by!r} is not hand or rules (or empty)")
        elif decided_by == HAND:
            if row["status"] not in {"confirmed", "deferred", "rejected"}:
                problems.append(f"{row['name_as_written']!r}: a hand row needs status confirmed, deferred or "
                                f"rejected, not {row['status']!r}")
            if not (row["checked_by"] and row["checked_date"]):
                problems.append(f"{row['name_as_written']!r}: a hand row needs checked_by and checked_date")
    if problems:
        raise SystemExit("ERROR: rows refused:\n  " + "\n  ".join(problems))


def rule_result(row, facts, written, cache):
    """Return (kind, status, evidence): what the fixed rules say for a row (see the top of this file)."""
    name, species = row["name_as_written"], facts[row["specieskey"]]
    kind = row_kind(row, facts)
    if kind == "review":
        status, evidence = "deferred", FOR_REVIEW[name]
    elif kind == "plural":
        status, evidence = check_plural(name, species)
    elif kind == "common":
        status, evidence = check_common(name, species)
    else:
        form = written.get(name, name.capitalize())
        match, exact = gbif_answers(cache, form, species["kingdom"])
        status, evidence = check_scientific(name, form, species["col_name"], match, exact)
    return kind, status, evidence


def check_rows(rows, facts, written, cache, checked_by, today=None):
    """
    Return the rows with status, evidence, decided_by, checked_by and
    checked_date filled, the kind of each row ("hand" for a hand row), and
    notes on the hand rows whose rules result differs.

    A hand row (decided_by "hand") comes back exactly as it was. Every
    other row gets the rules' status and evidence and decided_by "rules".
    A rules row whose status and evidence come out as the list already
    holds them keeps its checked_by and checked_date (a confirmed or
    rejected one only if it has a date); a new or changed confirmed or
    rejected result gets checked_by and today (the day of the run, unless
    given); a new or changed deferred one has neither.
    """
    if not (checked_by or "").strip():
        raise SystemExit("ERROR: checked_by is empty: give the name of the person running the check")
    check_hand_rows(rows)
    today = today or date.today().isoformat()
    checked, kinds, notes = [], [], []
    for row in rows:
        if row.get("decided_by", "") == HAND:
            checked.append(dict(row))
            kinds.append(HAND)
            try:
                _, status, evidence = rule_result(row, facts, written, cache)
            except MissingAnswer:
                notes.append(f"{row['name_as_written']!r} (hand, {row['status']}): rules not checked, "
                             f"no cached GBIF answer offline")
                continue
            if (status, evidence) != (row["status"], row["evidence"]):
                notes.append(f"{row['name_as_written']!r} (hand, {row['status']}): the rules would say "
                             f"{status}: {evidence}")
            continue
        kind, status, evidence = rule_result(row, facts, written, cache)
        same = (row["status"], row["evidence"]) == (status, evidence)
        if same and (status == "deferred" or row["checked_date"]):
            by, on = row["checked_by"], row["checked_date"]
        elif status == "deferred":
            by, on = "", ""
        else:
            by, on = checked_by.strip(), today
        checked.append({**row, "status": status, "evidence": evidence, "decided_by": RULES,
                        "checked_by": by, "checked_date": on})
        kinds.append(kind)
    return checked, kinds, notes


def main():
    """Check every row of the list, write the list back with the results, and print a summary."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--manual", default=ms.DEFAULT_MANUAL)
    parser.add_argument("--matches", default=DEFAULT_MATCHES, help="the match table, for the names as written")
    parser.add_argument("--cache", default=DEFAULT_CACHE)
    parser.add_argument("--species", default=ms.DEFAULT_SPECIES, help="the species cards to check against")
    parser.add_argument("--bcsee", default=ms.DEFAULT_BCSEE, help="the BC statuses by species")
    parser.add_argument("--offline", action="store_true", help="use only cached GBIF answers")
    parser.add_argument("--checked-by", required=True,
                        help="the name of the person running the check, written as checked_by on new or changed "
                             "results")
    settings.add_set_option(parser)
    args = parser.parse_args()

    con = ms.open_species(args.species, args.bcsee)
    facts = species_facts(con)
    rows = ms.read_manual_names(args.manual)
    cache = GbifCache(args.cache, offline=args.offline)
    checked, kinds, notes = check_rows(rows, facts, written_forms(args.matches), cache, args.checked_by)
    table = pd.DataFrame(checked, columns=ms.MANUAL_COLUMNS)
    table.to_csv(args.manual, index=False)
    print(f"checked {len(table)} rows; {cache.calls} new GBIF calls (cache {args.cache})")
    print(pd.crosstab(pd.Series(kinds, name="kind"), table["status"], margins=True, margins_name="total").to_string())
    if notes:
        print(f"{len(notes)} hand row(s) left as they are, where the rules would say otherwise (note only):")
        for note in notes:
            print(f"  {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
