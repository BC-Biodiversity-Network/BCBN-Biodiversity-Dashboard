"""
Status: one-off check from 2026-11-30; not part of any update; kept for the record.

check_export_markup.py (read only, 2026-11-30)

Counts the markup left in the text of the DataONE export
(data/dataone/export/dataone_datasets.parquet, 3,450 rows), before we
decide how to clean it, and does the same count on the Lunaris table the
site uses now (data/api/lunaris_datasets.parquet). It reads only files
already on this machine, sends no request and changes no data file.
Outputs go to ~/Desktop/BCBN/Results/dataone_markup_check_2026-11-30/.

The display columns checked: title, abstract, subjects, creators, places
(subjects, creators and places are lists; each value is checked).

The kinds of markup, each with its rule (KINDS below):
  html_tag       an opening, closing or empty HTML tag whose name is a
                 known HTML element (HTML_TAGS: <em>, </em>, <p>, <br/>,
                 <a href="...">, <span style=...>, ...).
                 May miss: tags with a name not in the list. Does not catch
                 "p < 0.05", "<10%" or an address in angle brackets
                 ("<name@example.org>"), because the name after "<" must be an
                 HTML element followed by ">", a space or "/". Could wrongly
                 catch text that really writes such a tag ("the <p> tag").
  html_entity    a character reference that HTML would turn into a
                 character: &name; &#123; or &#x7B; (the text changes when
                 html.unescape is applied to it), such as &amp; &lt; &nbsp;.
                 May miss: entities written without the final ";" ("&amp
                 "). An entity written twice over ("&amp;lt;") counts once.
  language_tag   a language tag at the very end of a value: "@" and 2 or 3
                 lower-case letters, optionally a region ("@en", "@fr",
                 "@en-US"), right after a non-space character.
                 May miss: a tag in the middle of a value. Does not catch
                 an e-mail address (it has a "." after the "@"). Could
                 wrongly catch a value that really ends in a short handle
                 such as "...@fr".
  markdown       Markdown formatting: a heading line ("## Description"), a
                 link "[text](http...)", or bold "**text**" (a pair of "**"
                 with no letter or digit right outside them).
                 May miss: italics with one "*" or "_", lists ("- item"),
                 tables. Does not catch an exponent written "r**2" or
                 "10**9" on its own; could wrongly catch two exponents in a
                 row if text sits between them like bold.
  escaped_quote  a backslash before a quote (\\" or \\'), left over from a
                 JSON or program string.
                 May miss: other escapes (a literal "\\n"). Does not catch
                 Windows folder names ("\\anthromes_v1"), which are real text.
  latex          inline TeX math: "$" then up to 40 characters with no space
                 and no "$", then "$" ("$N=8$").
                 May miss: math with spaces inside. Could wrongly catch two
                 prices with nothing but a number between them ("$5$").
Not counted as markup, but listed in the report: line breaks, tabs and
non-breaking spaces (real characters a page can show), and web addresses in
the text (PISCO's places say "For more information see http://...").

Counts are of records (a record counts once per kind and field, however
many matches it has), by kind, by field, by datasource and by front end
group (bc_data, pending), and how many records have more than one kind.

Examples (step 3): 10 records chosen with SEED, covering every kind found,
with the text as stored and as clean_text would leave it.

Where the markup comes from (step 4): for 5 affected records (different
kinds), the field as the harvest saved it the moment DataONE's search
index sent it (harvest_2026_11_18/pages/page_NNNNN.parquet, every field
exactly as returned), the export's harvested column and its display column;
and, for any record among the 5 Dryad answers saved byte for byte by
check_dryad_accents_dates.py, the raw bytes too.

Run, from backend/:
    ../.venv/bin/python exploration/dataone/check_export_markup.py
After the export's markup clean-up (markup_clean.py), it was run again with
    --out ~/Desktop/BCBN/Results/dataone_markup_check_2026-11-30/after_cleaning
"""

import argparse
import glob
import html
import json
import os
import random
import re
import sys

import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
EXPORT = os.path.join(BACKEND, "data", "dataone", "export", "dataone_datasets.parquet")
LUNARIS = os.path.join(BACKEND, "data", "api", "lunaris_datasets.parquet")
PAGES = os.path.join(BACKEND, "data", "dataone", "harvest_2026_11_18", "pages")
RESULTS = os.path.expanduser("~/Desktop/BCBN/Results")
SOLR_ANSWERS = os.path.join(RESULTS, "dataone_dryad_check_2026-11-27", "solr_answers")
OUT = os.path.join(RESULTS, "dataone_markup_check_2026-11-30")

FIELDS = ["title", "abstract", "subjects", "creators", "places"]
GROUPS = ["bc_data", "pending"]
SEED = 20261130
EXAMPLES = 10
RAW_CHECKS = 5
SNIPPET = 60

# The DataONE fields each display column was made from (export_dataone_datasets.py).
HARVEST_FIELDS = {"title": ["title"], "abstract": ["abstract"], "subjects": ["keywords"], "creators": ["origin"],
                  "places": ["namedLocation", "placeKey", "site"]}

# Known HTML element names (html_tag).
HTML_TAGS = {"a", "abbr", "acronym", "address", "b", "big", "blockquote", "br", "caption", "center", "cite",
             "code", "dd", "del", "dfn", "div", "dl", "dt", "em", "font", "h1", "h2", "h3", "h4", "h5", "h6",
             "hr", "i", "img", "ins", "kbd", "li", "mark", "ol", "p", "pre", "q", "s", "samp", "small", "span",
             "strike", "strong", "sub", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "tt", "u",
             "ul", "var", "wbr", "section", "article", "header", "footer", "figure", "figcaption", "label"}
TAG = re.compile(r"</?([A-Za-z][A-Za-z0-9]*)(?=[\s/>])[^<>]*>")
ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]{1,31});")
LANGUAGE = re.compile(r"(?<=\S)@[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$")
MD_HEADING = re.compile(r"(?m)^#{1,6}[ \t]+\S[^\n]*")
MD_LINK = re.compile(r"\[([^\[\]\n]{1,300})\]\((https?://[^)\s]+)\)")
MD_BOLD = re.compile(r"(?<![\w*])\*\*(?=\S)([^*\n]{1,200}?)(?<=\S)\*\*(?![\w*])")
ESCAPED_QUOTE = re.compile(r"\\[\"']")
LATEX = re.compile(r"\$[^$\s]{1,40}\$")

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 80)
pd.set_option("display.max_rows", 200)


# --- The rules ------------------------------------------------------------------

def html_tags(text):
    """Return the HTML tags in a text whose name is a known HTML element (see the rule above)."""
    return [m.group(0) for m in TAG.finditer(text) if m.group(1).lower() in HTML_TAGS]


def html_entities(text):
    """Return the character references in a text that HTML would turn into a character."""
    return [m.group(0) for m in ENTITY.finditer(text) if html.unescape(m.group(0)) != m.group(0)]


def language_tags(text):
    """Return the language tag at the end of a text ("@en"), as a one-item list, or []."""
    match = LANGUAGE.search(text)
    return [match.group(0)] if match else []


def markdown(text):
    """Return the Markdown headings, links and bold pairs in a text."""
    return ([m.group(0).strip() for m in MD_HEADING.finditer(text)] + [m.group(0) for m in MD_LINK.finditer(text)]
            + [m.group(0) for m in MD_BOLD.finditer(text)])


def escaped_quotes(text):
    """Return the backslash-escaped quotes in a text."""
    return ESCAPED_QUOTE.findall(text)


def latex(text):
    """Return the inline TeX math pieces in a text ("$N=8$")."""
    return LATEX.findall(text)


KINDS = {"html_tag": html_tags, "html_entity": html_entities, "language_tag": language_tags,
         "markdown": markdown, "escaped_quote": escaped_quotes, "latex": latex}


def clean_text(text):
    """
    Return a text as it would look cleaned, for the examples only (nothing
    is changed in any file): HTML tags taken out (a <br> or a block tag
    becomes a space), entities turned into characters (repeated for
    "&amp;lt;"), a language tag at the end dropped, Markdown links written
    as their text, headings and bold marks dropped, escaped quotes made
    plain quotes, the "$" around inline math dropped, and runs of spaces
    made one.
    """
    text = ESCAPED_QUOTE.sub(lambda m: m.group(0)[1], text)
    text = TAG.sub(lambda m: " " if m.group(1).lower() in {"br", "p", "div", "li", "ul", "ol", "h1", "h2", "h3",
                                                              "h4", "h5", "h6", "pre", "hr", "tr", "td"}
                   else ("" if m.group(1).lower() in HTML_TAGS else m.group(0)), text)
    for _ in range(3):
        undone = html.unescape(text)
        if undone == text:
            break
        text = undone
    text = LANGUAGE.sub("", text)
    text = MD_LINK.sub(lambda m: m.group(1), text)
    text = re.sub(r"(?m)^#{1,6}[ \t]+", "", text)
    text = MD_BOLD.sub(lambda m: m.group(1), text)
    text = LATEX.sub(lambda m: m.group(0)[1:-1], text)
    return re.sub(r"[ \t\u00a0]{2,}", " ", text).strip()


# --- Finding ----------------------------------------------------------------------

def as_values(value):
    """Return a column value as a list of texts: [] when missing, [text] for a text, the list for a list."""
    if value is None or (isinstance(value, float) and value != value):
        return []
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value if v is not None]


def find_markup(table, id_col, source_col, group_col):
    """
    Return one row per record, field and kind with at least one match:
    record id, datasource, front end group, field, kind, number of values
    and of matches, the first match, and the first value with a match.
    """
    rows = []
    for record in table.to_dict("records"):
        for field in FIELDS:
            values = as_values(record.get(field))
            for kind, rule in KINDS.items():
                hits = [(value, rule(value)) for value in values]
                hits = [(value, found) for value, found in hits if found]
                if not hits:
                    continue
                rows.append({"record_id": record[id_col], "datasource": record[source_col],
                             "frontend_group": record[group_col], "field": field, "kind": kind,
                             "values_with_match": len(hits), "matches": sum(len(found) for _v, found in hits),
                             "first_match": hits[0][1][0][:SNIPPET], "value": hits[0][0]})
    return pd.DataFrame(rows, columns=["record_id", "datasource", "frontend_group", "field", "kind",
                                       "values_with_match", "matches", "first_match", "value"])


def other_signs(table):
    """Return, per field, how many records hold line breaks, tabs, non-breaking spaces or web addresses (not counted as markup)."""
    signs = {"line break": r"\n", "tab": r"\t", "non-breaking space": "[\u00a0\u202f]", "web address": r"https?://"}
    rows = []
    for field in FIELDS:
        texts = table[field].map(as_values)
        rows.append({"field": field, **{name: int(texts.map(lambda vs, p=p: any(re.search(p, v) for v in vs)).sum())
                                        for name, p in signs.items()}})
    return pd.DataFrame(rows)


# --- Counting -------------------------------------------------------------------------

def record_counts(found, total, by=None):
    """
    Return records with each kind (and with any kind), as a table: one
    column per kind plus "any kind", one row per value of by (or one row
    "all"), and the number of records in that row's set.
    """
    rows = []
    keys = [("all", found, total)] if by is None else [
        (value, found[found[by] == value], n) for value, n in total.items()]
    for value, part, n in keys:
        row = {"set": value, "records": n}
        for kind in KINDS:
            row[kind] = part.loc[part["kind"] == kind, "record_id"].nunique()
        row["any kind"] = part["record_id"].nunique()
        rows.append(row)
    return pd.DataFrame(rows)


def field_counts(found):
    """Return records with each kind in each field (rows kinds, columns fields), and any field."""
    table = found.groupby(["kind", "field"])["record_id"].nunique().unstack(fill_value=0)
    table = table.reindex(index=[k for k in KINDS if k in table.index], columns=FIELDS, fill_value=0)
    table["any field"] = found.groupby("kind")["record_id"].nunique()
    return table


def kinds_per_record(found, total):
    """Return how many records have 0, 1, 2, ... kinds of markup (in any field)."""
    per = found.groupby("record_id")["kind"].nunique().value_counts().sort_index()
    out = {0: total - int(per.sum()), **{int(k): int(v) for k, v in per.items()}}
    return pd.DataFrame({"kinds_of_markup": list(out), "records": list(out.values())})


def by_datasource(found, table, source_col):
    """Return records with each kind by datasource, with each datasource's records (only datasources with markup)."""
    totals = table[source_col].value_counts()
    rows = []
    for source, part in found.groupby("datasource"):
        row = {"datasource": source, "records": int(totals[source])}
        for kind in KINDS:
            row[kind] = part.loc[part["kind"] == kind, "record_id"].nunique()
        row["any kind"] = part["record_id"].nunique()
        rows.append(row)
    return pd.DataFrame(rows, columns=["datasource", "records", *KINDS, "any kind"]).sort_values(
        "any kind", ascending=False)


# --- Examples and the raw harvest -------------------------------------------------------

def pick_examples(found, n=EXAMPLES, seed=SEED):
    """
    Return n example rows covering every kind found: first one record per
    kind (in its first field, in FIELDS order, so titles come first), then
    one per further field of each kind while there is room, drawn with
    seed, each record once; then filled at random.
    """
    rng = random.Random(seed)
    chosen, used = [], set()
    pairs = sorted(found.groupby(["kind", "field"]).groups, key=lambda pair: (pair[0], FIELDS.index(pair[1])))
    by_kind = {}
    for kind, field in pairs:
        by_kind.setdefault(kind, []).append(field)
    order = [(k, f) for k in KINDS if k in by_kind for f in by_kind[k][:1]]
    order += [(k, f) for k in KINDS if k in by_kind for f in by_kind[k][1:]]
    for kind, field in order:
        if len(chosen) >= n:
            break
        part = found[(found["kind"] == kind) & (found["field"] == field) & ~found["record_id"].isin(used)]
        if len(part):
            row = part.iloc[rng.randrange(len(part))]
            chosen.append(row)
            used.add(row["record_id"])
    rest = found[~found["record_id"].isin(used)]
    while len(chosen) < n and len(rest):
        row = rest.iloc[rng.randrange(len(rest))]
        chosen.append(row)
        rest = rest[rest["record_id"] != row["record_id"]]
    out = pd.DataFrame(chosen)
    out["stored"] = out.apply(lambda r: around(r["value"], r["first_match"]), axis=1)
    out["cleaned"] = out.apply(lambda r: around(clean_text(r["value"]), clean_text(r["first_match"]) or ""), axis=1)
    return out[["record_id", "datasource", "frontend_group", "field", "kind", "first_match", "stored", "cleaned"]]


def around(text, piece, width=80):
    """Return the part of text around the first place piece appears (width characters on each side), or its start."""
    at = text.find(piece) if piece else -1
    if at < 0:
        return text[:2 * width]
    start = max(0, at - width)
    return ("…" if start else "") + text[start:at + len(piece) + width] + ("…" if at + len(piece) + width < len(text) else "")


def read_pages(ids):
    """Return the given records as the harvest saved them from DataONE's answers (pages/*.parquet), by id."""
    columns = ["id"] + sorted({f for fields in HARVEST_FIELDS.values() for f in fields})
    parts = [pq.read_table(path, columns=columns, filters=[("id", "in", list(ids))]).to_pandas()
             for path in sorted(glob.glob(os.path.join(PAGES, "page_*.parquet")))]
    pages = pd.concat([p for p in parts if len(p)], ignore_index=True)
    return pages.drop_duplicates("id").set_index("id")


def solr_answer_docs():
    """Return {id: the record as it is in the raw bytes of a saved Solr answer (check_dryad_accents_dates.py)}."""
    docs = {}
    for path in sorted(glob.glob(os.path.join(SOLR_ANSWERS, "answer_*.json"))):
        if path.endswith(".headers.json"):
            continue
        with open(path, "rb") as handle:
            raw = handle.read()
        for doc in json.loads(raw.decode("utf-8")).get("response", {}).get("docs", []):
            docs[doc["id"]] = doc
    return docs


def raw_check(found, export, n=RAW_CHECKS, seed=SEED):
    """
    Return, for n affected records of different kinds (and any affected
    record among the saved Solr answers), the markup found, whether it is in
    the field as the harvest saved DataONE's answer, in the export's
    harvested column, and in its display column.
    """
    rng = random.Random(seed + 1)
    picks = []
    answers = solr_answer_docs()
    in_answers = found[found["record_id"].isin(answers)]
    for kind in KINDS:
        part = found[(found["kind"] == kind) & ~found["record_id"].isin([p["record_id"] for p in picks])]
        if len(part) and len(picks) < n:
            picks.append(part.iloc[rng.randrange(len(part))])
    picks += [row for _i, row in in_answers.iterrows()]
    picks = pd.DataFrame(picks).drop_duplicates(["record_id", "field", "kind"])
    pages = read_pages(set(picks["record_id"]))
    by_id = export.set_index("id")
    rows = []
    for r in picks.to_dict("records"):
        mark = r["first_match"]
        page_values = [v for f in HARVEST_FIELDS[r["field"]] for v in as_values(pages.at[r["record_id"], f])] \
            if r["record_id"] in pages.index else []
        harvested = as_values(by_id.at[r["record_id"], r["field"] + "_harvested"])
        shown = as_values(by_id.at[r["record_id"], r["field"]])
        answer = answers.get(r["record_id"])
        raw_values = [v for f in HARVEST_FIELDS[r["field"]] for v in as_values(answer.get(f))] if answer else None
        rows.append({"record_id": r["record_id"], "datasource": r["datasource"], "field": r["field"],
                     "kind": r["kind"], "markup": mark,
                     "in_harvest_page": any(mark in v for v in page_values),
                     "in_export_harvested_column": any(mark in v for v in harvested),
                     "in_export_display_column": any(mark in v for v in shown),
                     "in_saved_raw_solr_answer": "" if raw_values is None else any(mark in v for v in raw_values),
                     "page_value_start": around(page_values[0], mark, 60) if page_values else "(not in the pages)"})
    return pd.DataFrame(rows)


# --- Main ----------------------------------------------------------------------------------

def write_csv(frame, name, index=False):
    """Write a table to the output folder as UTF-8 with a BOM (Excel shows accents); stop rather than write over a file."""
    path = os.path.join(OUT, name)
    if os.path.exists(path):
        sys.exit(f"STOPPED: {path} is already there")
    frame.to_csv(path, index=index, encoding="utf-8-sig")


def report(name, table, found, source_col, group_col):
    """Print and save the counts for one table (DataONE or Lunaris); return the record counts by group."""
    groups = table[group_col].value_counts().reindex(GROUPS, fill_value=0)
    overall = pd.concat([record_counts(found, len(table)), record_counts(found, groups, by="frontend_group")])
    fields = field_counts(found)
    sources = by_datasource(found, table, source_col)
    multi = kinds_per_record(found, len(table))
    print(f"\n===== {name}: {len(table):,} records")
    print("\nrecords with each kind (all, and by front end group):")
    print(overall.to_string(index=False))
    print("\nrecords with each kind, by field:")
    print(fields.to_string())
    print("\nhow many kinds a record has:")
    print(multi.to_string(index=False))
    print("\nby datasource (only those with markup):")
    print(sources.to_string(index=False))
    prefix = name.lower()
    write_csv(found.drop(columns="value"), f"{prefix}_markup_found.csv")
    write_csv(overall, f"{prefix}_counts_by_kind_and_group.csv")
    write_csv(fields, f"{prefix}_counts_by_field.csv", index=True)
    write_csv(sources, f"{prefix}_counts_by_datasource.csv")
    write_csv(multi, f"{prefix}_kinds_per_record.csv")
    return overall


def main():
    """
    Count the markup in the DataONE export and the Lunaris table, write the
    tables, examples and raw check. --out names another output folder (for
    a run after the export was cleaned, so the first run's files are kept).
    """
    global OUT
    parser = argparse.ArgumentParser(description="Count the markup left in the DataONE export and Lunaris text.")
    parser.add_argument("--out", default=OUT, help="output folder (a file already there stops the run)")
    OUT = parser.parse_args().out
    os.makedirs(OUT, exist_ok=True)
    export = pd.read_parquet(EXPORT)
    found = find_markup(export, "id", "source", "frontend_group")
    report("DataONE", export, found, "source", "frontend_group")
    print("\nnot counted as markup (records):")
    other = other_signs(export)
    print(other.to_string(index=False))
    write_csv(other, "dataone_other_signs_not_counted.csv")
    print("\nthe markup found, most common first (matches):")
    for kind in KINDS:
        part = found[found["kind"] == kind]
        if len(part):
            pieces = part["first_match"].str.replace(r"\s+", " ", regex=True).str[:25].value_counts().head(8)
            print(f"  {kind}: " + "; ".join(f"{p!r} {n}" for p, n in pieces.items()))

    examples = pick_examples(found)
    write_csv(examples, "dataone_examples10.csv")
    print(f"\nEXAMPLES (seed {SEED})")
    for r in examples.to_dict("records"):
        print(f"- {r['kind']} | {r['field']} | {r['datasource']} | {r['record_id'][:60]}")
        print(f"    stored:  {r['stored']!r}")
        print(f"    cleaned: {r['cleaned']!r}")

    raw = raw_check(found, export)
    write_csv(raw, "dataone_raw_harvest_check.csv")
    print("\nRAW HARVEST CHECK")
    print(raw.drop(columns="page_value_start").to_string(index=False))

    lunaris = pd.read_parquet(LUNARIS)
    lunaris_found = find_markup(lunaris, "id", "source_name", "frontend_group")
    report("Lunaris", lunaris, lunaris_found, "source_name", "frontend_group")
    if len(lunaris_found):
        print("\nLunaris markup found, most common first:")
        print(lunaris_found["first_match"].value_counts().head(15).to_string())
    print(f"\nwritten to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
