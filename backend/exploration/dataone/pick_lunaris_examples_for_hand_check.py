"""
Status: one-off check from 2026-11-27; not part of any update; kept for the record.

pick_lunaris_examples_for_hand_check.py (read only, 2026-11-27)

Picks 6 examples from the 594 Dryad Lunaris-DataONE copy pairs, for a hand
check of our repaired DataONE text against the Lunaris text (Lunaris
harvested these records from Dryad itself):
  1 broken title, 2 broken author names, 2 broken abstract passages, and
  1 of the 4 abstract passages whose repaired text was NOT found in Lunaris.

It only reads files already on this machine and sends no request:
  - the Dryad check results, Results/dataone_dryad_check_2026-11-27/
    (fix_check_against_lunaris_runs.csv, one row per broken run in a pair)
  - the copy pairs, Results/dataone_lunaris_copies_2026-11-25/copy_pairs.csv
  - the DataONE versions file and the site's Lunaris table
The repair and the loose comparison are the Dryad check's own functions
(check_dryad_accents_dates.py), so the result is the same as in that check.

How the examples are picked (always the same ones, in record id order):
  - title: a pair with one broken run in its title, shortest title first;
  - authors: broken names whose broken run is an accented letter (it starts
    with "Ã"), one run in the name, two different letters;
  - abstracts: runs whose repaired text with 12 characters on each side was
    found in Lunaris, early in the abstract, two different characters, not
    a quote mark only (to have a varied pair); a quote mark is fine if
    nothing else is left;
  - not matching: the run in sha256:ba0737... ("May – July 2019"), the one of
    the 4 whose reason is easiest to see on a page.

For each example the Lunaris passage is the same stretch of the Lunaris
text: the repaired passage is looked for in the Lunaris text with spaces,
commas, capital letters and curly quotes set aside, and the matching stretch
of the Lunaris text is shown as Lunaris has it.

Output: Results/dataone_dryad_check_2026-11-27/dryad_lunaris_examples_for_hand_check.csv

Run, from backend/:
    ../.venv/bin/python exploration/dataone/pick_lunaris_examples_for_hand_check.py
"""

import html
import os
import re
import sys
import unicodedata
from urllib.parse import quote, urlencode

import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_dryad_accents_dates as check  # noqa: E402  (the Dryad check's repair and comparison rules)

OUT = check.OUT
RUNS = os.path.join(OUT, "fix_check_against_lunaris_runs.csv")
SAVE = os.path.join(OUT, "dryad_lunaris_examples_for_hand_check.csv")
DATAONE_VIEW = "https://search.dataone.org/view/"
# The site's address for one Lunaris record (frontend/src/route.js datasetsSearch:
# ?view=datasets&dataset=<id>); the site runs locally on Vite's port until it is deployed.
SITE = "http://localhost:5173/"
NOT_MATCHING = "sha256:ba0737402e789cf73d18da403a399f383b027749aaaf527f7f04350315f41888"
WORDS_EACH_SIDE = 5


def site_link(lunaris_id):
    """Return the site's link to one Lunaris record, encoded the way the site's URLSearchParams does."""
    return SITE + "?" + urlencode({"view": "datasets", "dataset": lunaris_id})


def loose_with_map(text):
    """
    Return (loose text, position map): the text with spaces and commas left
    out, curly quotes made straight, Unicode composed and lower case, and for
    each loose character the position of the character it came from.
    """
    loose, where = [], []
    for i, ch in enumerate(text):
        ch = unicodedata.normalize("NFC", ch)
        ch = ch.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'}))
        if ch.isspace() or ch == ",":
            continue
        for c in ch.casefold():
            loose.append(c)
            where.append(i)
    return "".join(loose), where


def find_in(text, passage):
    """Return the stretch of text that matches passage loosely (see loose_with_map), or '' when it is not there."""
    for candidate in (text, html.unescape(text)):
        candidate = unicodedata.normalize("NFC", candidate)
        loose, where = loose_with_map(candidate)
        key, _ = loose_with_map(passage)
        at = loose.find(key) if key else -1
        if at >= 0:
            return candidate[where[at]:where[at + len(key) - 1] + 1]
    return ""


def between(text, before, after):
    """Return the stretch of text from where `before` is found to the end of the first `after` within 80 characters of it, or ''."""
    candidate = unicodedata.normalize("NFC", html.unescape(text))
    start = find_in(candidate, before)
    if not start:
        return ""
    i = candidate.find(start)
    rest = candidate[i + len(start):i + len(start) + 80]
    end = find_in(rest, after)
    return candidate[i:i + len(start) + rest.find(end) + len(end)] if end else ""


def widen(text, core, words=4):
    """Return core with up to `words` words of text added on each side (core must be a stretch of text)."""
    i = text.find(core)
    if not core or i < 0:
        return core
    left = re.sub(r"\s+", " ", text[max(0, i - 200):i]).split(" ")[-(words + 1):]
    right = re.sub(r"\s+", " ", text[i + len(core):i + len(core) + 200]).split(" ")[:words + 1]
    return (" ".join(left) + core + " ".join(right)).strip()


def passage_around(value, start, end):
    """Return (stored passage, repaired passage, before, after): up to WORDS_EACH_SIDE words on each side of value[start:end]."""
    before = " ".join(re.sub(r"\s+", " ", value[max(0, start - 200):start]).split(" ")[-(WORDS_EACH_SIDE + 1):])
    after = " ".join(re.sub(r"\s+", " ", value[end:end + 200]).split(" ")[:WORDS_EACH_SIDE + 1])
    stored = before + value[start:end] + after
    return stored, check.fix_runs(stored)[0], check.fix_runs(before)[0], check.fix_runs(after)[0]


def read_inputs():
    """Return (the runs table, the Dryad pairs, the DataONE rows, the Lunaris rows) used for picking."""
    runs = pd.read_csv(RUNS, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    pairs = pd.read_csv(check.PAIRS, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    pairs = pairs[pairs["datasource"] == "DRYAD"].set_index("record_id")
    dataone = pq.read_table(check.VERSIONS, columns=["id", "seriesId", "title", "abstract", "origin", "version_status"],
                            filters=[("id", "in", list(pairs.index))]).to_pandas()
    dataone = dataone[dataone["version_status"] == "latest"].set_index("id")
    lunaris = pq.read_table(check.LUNARIS, columns=["id", "title", "abstract", "creators", "link"]).to_pandas().set_index("id")
    return runs, pairs, dataone, lunaris


def example_row(kind, rid, field, stored, repaired, lunaris_text, pairs, dataone, lunaris, reason=""):
    """Return one output row: the texts, whether they match, and the three links."""
    lid = pairs.loc[rid, "lunaris_id"]
    series = dataone.loc[rid, "seriesId"]
    doi = series if isinstance(series, str) and series.startswith("https://doi.org/") else lunaris.loc[lid, "link"]
    return {"kind": kind, "record_id": rid, "lunaris_id": lid, "field": field,
            "broken_text_stored": check.show(stored), "repaired_text": repaired, "lunaris_text": lunaris_text,
            "repaired_equals_lunaris_exactly": "yes" if repaired == lunaris_text else "no",
            "equal_with_spaces_quotes_case_name_order_set_aside":
                "yes" if (check.name_key([repaired]) == check.name_key([lunaris_text]) if field == "creators"
                          else check.loose_text(repaired) == check.loose_text(lunaris_text)) else "no",
            "why_not_matching": reason,
            "dataone_link": DATAONE_VIEW + quote(rid, safe=""), "lunaris_site_link": site_link(lid),
            "doi_link": doi, "lunaris_link_is_same_doi": "yes" if lunaris.loc[lid, "link"] == doi else "no"}


def pick_title(pairs, dataone, lunaris):
    """Return the title example: one broken run, shortest title first."""
    options = []
    for rid in sorted(pairs.index):
        title = dataone.loc[rid, "title"] or ""
        if len(check.broken_runs(title)) == 1:
            options.append((len(title), rid, title))
    _n, rid, title = sorted(options)[0]
    lun = re.sub(r"^\s*data from:\s*", "", lunaris.loc[pairs.loc[rid, "lunaris_id"], "title"] or "", flags=re.I)
    return example_row("title", rid, "title", title, check.fix_runs(title)[0], lun, pairs, dataone, lunaris)


def pick_authors(pairs, dataone, lunaris, n=2):
    """Return n author examples: one broken accented letter in the name, different letters, the Lunaris name it matches."""
    rows, letters = [], set()
    for rid in sorted(pairs.index):
        for name in check.as_list(dataone.loc[rid, "origin"]):
            runs = check.broken_runs(name)
            if len(runs) != 1 or not runs[0][2].startswith("Ã") or runs[0][3] in letters:
                continue
            fixed = check.fix_runs(name)[0]
            matches = [l for l in check.as_list(lunaris.loc[pairs.loc[rid, "lunaris_id"], "creators"])
                       if check.name_key([l]) == check.name_key([fixed])]
            if not matches:
                continue
            letters.add(runs[0][3])
            rows.append(example_row("author name", rid, "creators", name, fixed, matches[0], pairs, dataone, lunaris))
            break
        if len(rows) == n:
            break
    return rows


def pick_abstracts(runs, pairs, dataone, lunaris, n=2):
    """Return n abstract examples whose repaired text was found in Lunaris, early in the abstract, different characters, not only quote marks."""
    found = runs[(runs["field"] == "abstract") & (runs["fixed_found_in_lunaris"] == "yes (12 each side)")]
    options = []
    for rid in sorted(set(found["record_id"])):
        abstract = dataone.loc[rid, "abstract"] or ""
        for s, e, run, good, _kind in check.broken_runs(abstract)[:1]:
            if good.isspace():
                continue
            options.append((good in "‘’“”", s, rid, s, e, good))
    rows, chars = [], set()
    for _quote, _pos, rid, s, e, good in sorted(options):
        if good in chars:
            continue
        abstract = dataone.loc[rid, "abstract"]
        stored, repaired, _b, _a = passage_around(abstract, s, e)
        lun = find_in(lunaris.loc[pairs.loc[rid, "lunaris_id"], "abstract"] or "", repaired)
        if not lun:
            continue
        chars.add(good)
        rows.append(example_row("abstract passage", rid, "abstract", stored, repaired, lun, pairs, dataone, lunaris))
        if len(rows) == n:
            break
    return rows


def pick_not_matching(runs, pairs, dataone, lunaris):
    """Return the not-matching example: the first broken run of NOT_MATCHING that was not found in Lunaris."""
    bad = runs[(runs["record_id"] == NOT_MATCHING) & (runs["both_sides_found_in_lunaris"] == "yes")
               & (runs["fixed_found_in_lunaris"] == "no")]
    if bad.empty:
        sys.exit(f"{NOT_MATCHING} is no longer among the not-matching runs; pick another one")
    abstract = dataone.loc[NOT_MATCHING, "abstract"]
    for s, e, run, good, _kind in check.broken_runs(abstract):
        if check.show(run) == bad.iloc[0]["broken_run"] and around_matches(abstract, s, e, bad.iloc[0]["dataone_piece"]):
            stored, repaired, before, after = passage_around(abstract, s, e)
            lun_text = lunaris.loc[pairs.loc[NOT_MATCHING, "lunaris_id"], "abstract"] or ""
            # The Lunaris stretch from the two words before the run to the two words after it, widened by a
            # few words on each side so it can be found on the page.
            core = between(lun_text, " ".join(before.split()[-2:]), " ".join(after.split()[:2]))
            lun = widen(unicodedata.normalize("NFC", html.unescape(lun_text)), core)
            reason = ("Lunaris has a differently worded sentence here: 'May-July' with a hyphen and no spaces, "
                      "where DataONE has 'May – July' with an en dash and spaces (and the rest of the sentence differs)")
            return example_row("not matching Lunaris", NOT_MATCHING, "abstract", stored, repaired, lun,
                               pairs, dataone, lunaris, reason)
    sys.exit("the not-matching run was not found again in the abstract")


def around_matches(value, start, end, piece):
    """Return True if the run at value[start:end] is the one in the runs table (its shown piece of text)."""
    return check.around(value, start, end, 20) == piece


def main():
    """Pick the 6 examples, check them, save the CSV and print it."""
    runs, pairs, dataone, lunaris = read_inputs()
    rows = [pick_title(pairs, dataone, lunaris)]
    rows += pick_authors(pairs, dataone, lunaris)
    rows += pick_abstracts(runs, pairs, dataone, lunaris)
    rows.append(pick_not_matching(runs, pairs, dataone, lunaris))
    out = pd.DataFrame(rows)
    out.insert(0, "example", range(1, len(out) + 1))
    if len(out) != 6:
        sys.exit(f"expected 6 examples, picked {len(out)}")
    out.to_csv(SAVE, index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 300)
    pd.set_option("display.max_colwidth", 110)
    print(out[["example", "kind", "broken_text_stored", "repaired_text", "lunaris_text",
               "repaired_equals_lunaris_exactly", "equal_with_spaces_quotes_case_name_order_set_aside"]].to_string(index=False))
    print(out[["example", "record_id", "lunaris_id", "doi_link", "lunaris_link_is_same_doi"]].to_string(index=False))
    print(f"\nSaved {SAVE}")


if __name__ == "__main__":
    main()
