"""
Status: one-off check from 2026-11-27; not part of any update; kept for the record.

make_dryad_hand_check_report.py (read only, 2026-11-27)

Makes one HTML page for Lucia's hand check of the 14 examples picked
earlier on 2026-11-27:
  - the 8 new records in dryad_examples_for_hand_check.csv, and
  - the 6 Dryad Lunaris-DataONE pairs in dryad_lunaris_examples_for_hand_check.csv
(both in Results/dataone_dryad_check_2026-11-27/).

For each record the page shows the main fields in full (title, authors,
keywords, abstract, and place names if any) side by side:
  - new records: "Stored (DataONE, as harvested)" and "Repaired";
  - Lunaris pairs: the same two, plus "Stored (Lunaris, as harvested)".
Invisible characters are written as visible codes such as [\\x80]. Every
broken passage (one broken run, as found by the Dryad check's rule) is
highlighted in the stored column, and the character it becomes is
highlighted in the repaired column. In the Lunaris column the same
passage is highlighted when it can be found there.

It only reads files already on this machine and sends no request:
  - the two example CSVs above, for the record ids and the DOI links;
  - the DataONE versions file (latest version of each record);
  - the site's Lunaris table, backend/data/api/lunaris_datasets.parquet;
  - the raw Lunaris harvest of 2026-10-20 (the XML of each record as Lunaris
    sent it), backend/data/lunaris/harvest_2026_10_20/lunaris_raw_xml.parquet,
    for the record's identifiers.

Lunaris links: neither the site's table nor the raw harvest has a link to
the record's own page on the Lunaris website (checked 2026-11-27: none of
the 168,278 raw records holds a lunaris.ca address; the only lunaris.ca
address in our code is the harvest feed, https://www.lunaris.ca/oai/). So
no Lunaris page link is built here. Instead each pair shows the link
fields we do have, as stored, each labelled with what it points to:
  - the site table's `link` (with its `link_type`) and any `other_copies` links;
  - the record's OAI identifier (the header identifier in the raw XML, also
    the site table's `id`), which names the record in Lunaris's harvest feed;
  - the DOI identifier and any alternate identifiers in the raw XML.
The rule for broken runs and the repair are the Dryad check's own
functions (check_dryad_accents_dates.py), so the counts agree with it.

How a passage is looked for in Lunaris: the repaired character with 12
characters of repaired text on each side (then 5, the Dryad check's
widths) is searched in the same Lunaris field, with spaces, commas,
capital letters and curly quotes set aside (Lunaris makes curly quotes
straight and spaces text differently). For an author name, the Lunaris
name is the one with the same words (Lunaris writes "Last, First"), and
the passage is searched in that name only, with the rest of its word as
context. A passage "matches Lunaris after repair" when it is found this
way. A passage that is not found is "not matching" when the 12 repaired
characters before it and the 12 after are each in the Lunaris field, and
"not in the Lunaris text" otherwise (Lunaris has a shorter or differently
worded text there).

Output: Results/dataone_dryad_check_2026-11-27/dryad_hand_check_report.html
(one self-contained file: no outside styles, scripts or fonts).

Run, from backend/:
    ../.venv/bin/python exploration/dataone/make_dryad_hand_check_report.py
"""

import html
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlencode

import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_dryad_accents_dates as check  # noqa: E402  (the Dryad check's rule and repair)

OUT = check.OUT
NEW_EXAMPLES = os.path.join(OUT, "dryad_examples_for_hand_check.csv")
PAIR_EXAMPLES = os.path.join(OUT, "dryad_lunaris_examples_for_hand_check.csv")
SAVE = os.path.join(OUT, "dryad_hand_check_report.html")
DATAONE_VIEW = "https://search.dataone.org/view/"
# The site's address for one Lunaris record (frontend/src/route.js datasetsSearch);
# the site runs locally on Vite's port until it is deployed.
SITE = "http://localhost:5173/"
NOT_IN_RECORD = "(not in the record)"
# The raw Lunaris harvest that the site's Lunaris table was built from.
LUNARIS_RAW = os.path.join(check.BACKEND, "data", "lunaris", "harvest_2026_10_20", "lunaris_raw_xml.parquet")
# Lunaris sends records in the DataCite format; these are its XML names.
OAI_NS = {"oai": "http://www.openarchives.org/OAI/2.0/", "datacite": "http://datacite.org/schema/kernel-4"}

# The fields shown, in order: (label, DataONE field, Lunaris field).
FIELDS = [("Title", "title", "title"),
          ("Authors", "origin", "creators"),
          ("Keywords", "keywords", "subjects"),
          ("Abstract", "abstract", "abstract"),
          ("Place names", "namedLocation", "places")]
# Fields that hold a list of values (shown one value per line).
LIST_FIELDS = {"origin", "keywords", "namedLocation", "creators", "subjects", "places"}

# Characters shown as a visible code: control characters (but not new line,
# tab or carriage return), the no-break space, the soft hyphen and the
# zero-width characters.
INVISIBLE = re.compile("[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u00a0\u00ad\u200b-\u200d\u2060\ufeff]")
CONTEXT_WIDTHS = (12, 5)  # the same widths as the Dryad check


# --- Reading -----------------------------------------------------------------------

def read_examples():
    """Return the 14 examples as a list of dicts: number, kind ('new' or 'pair'), record id, Lunaris id (pairs only), DOI link."""
    new = pd.read_csv(NEW_EXAMPLES, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    pairs = pd.read_csv(PAIR_EXAMPLES, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if len(new) != 8 or len(pairs) != 6:
        sys.exit(f"expected 8 new examples and 6 pair examples, found {len(new)} and {len(pairs)}")
    examples = []
    for r in new.itertuples(index=False):
        examples.append({"number": int(r.example), "kind": "new", "record_id": r.record_id,
                         "datasource": r.datasource, "lunaris_id": "", "doi_link": r.doi_link,
                         "picked_for": r.field})
    for r in pairs.itertuples(index=False):
        examples.append({"number": int(r.example), "kind": "pair", "record_id": r.record_id,
                         "datasource": "DRYAD", "lunaris_id": r.lunaris_id, "doi_link": r.doi_link,
                         "picked_for": r.kind})
    return examples


def read_records(examples):
    """Return (DataONE rows by id, Lunaris rows by id) for the 14 examples, read from the local files."""
    ids = [e["record_id"] for e in examples]
    columns = ["id", "title", "abstract", "keywords", "origin", "namedLocation", "version_status"]
    dataone = pq.read_table(check.VERSIONS, columns=columns, filters=[("id", "in", ids)]).to_pandas()
    dataone = dataone[dataone["version_status"] == "latest"].drop_duplicates("id").set_index("id")
    missing = set(ids) - set(dataone.index)
    if missing:
        sys.exit(f"not in the versions file as latest: {sorted(missing)}")
    lids = [e["lunaris_id"] for e in examples if e["lunaris_id"]]
    lunaris = pq.read_table(check.LUNARIS, columns=["id", "title", "abstract", "creators", "subjects", "places",
                                                    "link", "link_type", "other_copies"],
                            filters=[("id", "in", lids)]).to_pandas().drop_duplicates("id").set_index("id")
    missing = set(lids) - set(lunaris.index)
    if missing:
        sys.exit(f"not in the Lunaris table: {sorted(missing)}")
    return dataone, lunaris


def read_raw_identifiers(lunaris_ids):
    """
    Return, per Lunaris id, the identifiers in its raw XML (as Lunaris sent
    it): the header (OAI) identifier, the DataCite identifiers with their
    types, the alternate and related identifiers with their types, and any
    web address in the record that mentions lunaris.ca.
    """
    raw = pq.read_table(LUNARIS_RAW, columns=["id", "raw_xml"], filters=[("id", "in", list(lunaris_ids))]).to_pandas()
    missing = set(lunaris_ids) - set(raw["id"])
    if missing:
        sys.exit(f"not in the raw Lunaris harvest: {sorted(missing)}")
    found = {}
    for lid, xml_text in zip(raw["id"], raw["raw_xml"]):
        tree = ET.fromstring(xml_text)
        ids = []
        header = tree.findtext("oai:header/oai:identifier", namespaces=OAI_NS)
        for element in tree.iterfind(".//datacite:identifier", OAI_NS):
            ids.append(("identifier", element.get("identifierType", ""), (element.text or "").strip()))
        for element in tree.iterfind(".//datacite:alternateIdentifier", OAI_NS):
            ids.append(("alternateIdentifier", element.get("alternateIdentifierType", ""), (element.text or "").strip()))
        for element in tree.iterfind(".//datacite:relatedIdentifier", OAI_NS):
            ids.append(("relatedIdentifier", element.get("relatedIdentifierType", "") + ", "
                        + element.get("relationType", ""), (element.text or "").strip()))
        found[lid] = {"header": (header or "").strip(), "ids": ids,
                      "lunaris_addresses": sorted(set(re.findall(r"https?://[^\s<\"']*lunaris\.ca[^\s<\"']*", xml_text)))}
    return found


def lunaris_links_html(example, lunaris_row, raw_ids):
    """
    Return the HTML lines that list a pair's Lunaris link fields as stored,
    each with a label saying what it points to. No Lunaris page address is
    built: our data has none (see the module docstring).
    """
    lid = example["lunaris_id"]
    items = []
    link, link_type = lunaris_row["link"], lunaris_row["link_type"]
    if link:
        where = "the DOI, which opens the Dryad page, the same as the DOI link above" if link_type == "doi" else f"type {link_type}"
        items.append(f'Site table <code>link</code> (<code>link_type</code> = {html.escape(str(link_type))}): '
                     f'<a href="{html.escape(link)}">{html.escape(link)}</a>: {where}.')
    copies = list(lunaris_row["other_copies"]) if lunaris_row["other_copies"] is not None else []
    for c in copies:
        items.append(f'Site table <code>other_copies</code>: <a href="{html.escape(c["link"])}">{html.escape(c["link"])}</a> '
                     f'({html.escape(str(c.get("source_name") or c.get("source") or ""))}).')
    if not copies:
        items.append("Site table <code>other_copies</code>: none.")
    header = raw_ids["header"]
    items.append(f'OAI identifier (raw XML header, also the site table <code>id</code>): <code>{html.escape(header)}</code>: '
                 "the record's name in Lunaris's harvest feed (https://www.lunaris.ca/oai/), not a web page address."
                 + ("" if header == lid else " <b>Differs from the site table id.</b>"))
    for kind, kind_type, value in raw_ids["ids"]:
        if kind == "identifier" and kind_type == "DOI":
            what = "the dataset's DOI (the same DOI as above)"
        elif kind == "alternateIdentifier" and kind_type == "local":
            what = ("the same DOI written as “doi:…”, not a web address" if value.lower().startswith("doi:")
                    else "an id with no stated meaning, not a web address")
        else:
            what = "as stored"
        items.append(f"Raw XML <code>{kind}</code> (type {html.escape(kind_type)}): <code>{html.escape(value)}</code>: {what}.")
    addresses = raw_ids["lunaris_addresses"]
    items.append("Link to this record's page on the Lunaris website: "
                 + (", ".join(f'<a href="{html.escape(a)}">{html.escape(a)}</a>' for a in addresses) if addresses
                    else "<b>none in our data</b> (neither the site table nor the raw harvest has one)."))
    return '<details class="lunlinks" open><summary>Lunaris link fields in our data</summary><ul>' + \
        "".join(f"<li>{i}</li>" for i in items) + "</ul></details>"


# --- Finding, repairing and marking -----------------------------------------------

def stored_marks(text):
    """Return the broken runs of a stored value as (start, end, repaired character), using the Dryad check's rule."""
    return [(s, e, good) for s, e, _run, good, _kind in check.broken_runs(text)]


def repaired_marks(text):
    """
    Return (repaired text, a list giving per character the number of the
    repair that put it in, or None). This is the Dryad check's fix_runs (run by run, repeated
    until nothing changes, at most 3 rounds), keeping track of positions.
    """
    original = text
    mask = [None] * len(text)
    number = 0
    for _ in range(3):
        runs = check.broken_runs(text)
        if not runs:
            break
        new_text, new_mask, last = [], [], 0
        for s, e, _run, good, _kind in runs:
            new_text.append(text[last:s])
            new_mask += mask[last:s]
            new_text.append(good)
            new_mask += [number] * len(good)
            number += 1
            last = e
        new_text.append(text[last:])
        new_mask += mask[last:]
        text, mask = "".join(new_text), new_mask
    if text != check.fix_runs(original)[0]:
        sys.exit("repair with positions does not agree with check.fix_runs")
    return text, mask


def loose_with_map(text):
    """
    Return (loose text, position map): the text with spaces and commas left
    out, curly quotes made straight, Unicode composed and lower case, and for
    each loose character the position of the character it came from.
    """
    straight = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
    loose, where = [], []
    for i, ch in enumerate(text):
        ch = unicodedata.normalize("NFC", ch).translate(straight)
        if ch.isspace() or ch == ",":
            continue
        for c in ch.casefold():
            loose.append(c)
            where.append(i)
    return "".join(loose), where


def find_passage(target, left, core, right):
    """
    Return (start, end) of core inside target, found by looking for
    left + core + right loosely (see loose_with_map), or None. Only the core
    is returned, so only the repaired character itself gets highlighted.
    When the core is a space (a no-break or thin space, which the loose text
    leaves out), left and right must meet, and what lies between them in
    target is returned (it may be empty: Lunaris then has no space there).
    """
    hay, where = loose_with_map(target)
    loose_left, _ = loose_with_map(left)
    loose_core, _ = loose_with_map(core)
    loose_right, _ = loose_with_map(right)
    if not loose_core and not (loose_left and loose_right):
        return None
    at = hay.find(loose_left + loose_core + loose_right)
    if at < 0:
        return None
    first = at + len(loose_left)
    if not loose_core:
        return where[first - 1] + 1, where[first]
    last = first + len(loose_core) - 1
    return where[first], where[last] + 1


def stretch_in(targets, piece):
    """Return True when piece (12 characters or so of repaired text) is found loosely in one of the targets."""
    key, _ = loose_with_map(piece)
    return bool(key) and any(key in loose_with_map(t)[0] for t in targets)


def search_lunaris(stored_value, run, targets, in_word=False):
    """
    Look for one broken run's repaired passage in a list of Lunaris values.
    Return (index of the Lunaris value, start, end) or None. The context is
    12 repaired characters on each side, then 5 (as in the Dryad check).
    With in_word (author names, which Lunaris writes "Last, First"), the
    context stops at the edges of the word the run is in.
    """
    s, e, good = run
    for width in CONTEXT_WIDTHS:
        left = check.fix_runs(stored_value[max(0, s - width):s])[0]
        right = check.fix_runs(stored_value[e:e + width])[0]
        if in_word:
            left, right = re.split(r"\s", left)[-1], re.split(r"\s", right)[0]
        for i, target in enumerate(targets):
            found = find_passage(target, left, good, right)
            if found:
                return i, found[0], found[1]
    return None


# --- Writing HTML -------------------------------------------------------------------

def visible(ch):
    """Return one character as HTML: escaped, or as a visible code like [\\x80] when it is invisible."""
    if INVISIBLE.match(ch):
        code = ord(ch)
        label = f"\\x{code:02x}" if code < 0x100 else f"U+{code:04X}"
        return f'<span class="code">[{label}]</span>'
    return html.escape(ch)


def marked_html(text, mask):
    """
    Return text as HTML with marked characters inside <mark>. mask gives per
    character a number (or True) for marked and None/False for not marked;
    a new mark starts where the number changes, so touching runs show apart.
    """
    out, current = [], None
    for ch, on in zip(text, mask):
        on = on if on is not False else None
        if on != current:
            if current is not None:
                out.append("</mark>")
            if on is not None:
                out.append("<mark>")
            current = on
        out.append(visible(ch))
    if current is not None:
        out.append("</mark>")
    return "".join(out)


def stored_mask_by_run(text, runs):
    """Return per character the number of the broken run it is in, or None."""
    mask = [None] * len(text)
    for number, (s, e, _good) in enumerate(runs):
        for i in range(s, e):
            mask[i] = number
    return mask


def visible_text(text):
    """Return text as HTML with invisible characters shown as codes."""
    return "".join(visible(ch) for ch in text)


def cell_html(values, masks, is_list):
    """Return a table cell's inner HTML: '(not in the record)', one value, or one value per line."""
    if not values:
        return f'<span class="missing">{NOT_IN_RECORD}</span>'
    parts = [marked_html(v, m) for v, m in zip(values, masks)]
    if is_list:
        return "<ol>" + "".join(f"<li>{p}</li>" for p in parts) + "</ol>"
    return f'<div class="text">{parts[0]}</div>'


def nonempty(values):
    """Return the values that are not empty or only spaces."""
    return [v for v in values if v and v.strip()]


# --- One record ------------------------------------------------------------------------

def record_block(example, dataone, lunaris, raw_ids):
    """
    Return (HTML block for one record, counts): the links at the top (and,
    for a pair, its Lunaris link fields), one table row per field, and the
    line under the block. Counts are the number of broken passages and, for
    a pair, how many were found in Lunaris.
    """
    rid, pair = example["record_id"], example["kind"] == "pair"
    d = dataone.loc[rid]
    l = lunaris.loc[example["lunaris_id"]] if pair else None
    rows, total, matched, by_field = [], 0, 0, []
    absent, different = [], []  # misses: stretch not in Lunaris at all; stretch there, character different
    for label, dfield, lfield in FIELDS:
        stored = nonempty(check.as_list(d[dfield]))
        lun = nonempty(check.as_list(l[lfield])) if pair else []
        if not stored and not lun:
            continue
        s_masks, r_values, r_masks = [], [], []
        l_masks = [[None] * len(v) for v in lun]
        field_runs = 0
        for value in stored:
            runs = stored_marks(value)
            s_masks.append(stored_mask_by_run(value, runs))
            fixed, fmask = repaired_marks(value)
            r_values.append(fixed)
            r_masks.append(fmask)
            field_runs += len(runs)
            if not pair:
                continue
            # Where to look in Lunaris: the same field; for an author, only the
            # Lunaris name with the same words after repair.
            if dfield == "origin":
                targets = [i for i, n in enumerate(lun) if check.name_key([n]) == check.name_key([fixed])]
            else:
                targets = list(range(len(lun)))
            for run in runs:
                hit = search_lunaris(value, run, [lun[i] for i in targets], in_word=(dfield == "origin"))
                if hit:
                    i, start, end = hit
                    for k in range(start, end):
                        l_masks[targets[i]][k] = (value, run[0])
                    matched += 1
                else:
                    # Not found: is the stretch around it in Lunaris at all (as in the
                    # Dryad check: the 12 repaired characters before and the 12 after
                    # are each found)?
                    s, e, good = run
                    before = check.fix_runs(value[max(0, s - 12):s])[0]
                    after = check.fix_runs(value[e:e + 12])[0]
                    shown = (f"{label.lower()}: “{html.escape(check.fix_runs(value[max(0, s - 25):s])[0])}"
                             f"<mark>{visible_text(good)}</mark>{html.escape(check.fix_runs(value[e:e + 25])[0])}”")
                    there = stretch_in([lun[i] for i in targets], before) and stretch_in([lun[i] for i in targets], after)
                    (different if there else absent).append(shown)
        total += field_runs
        if field_runs:
            by_field.append(f"{label.lower()} {field_runs}")
        is_list = dfield in LIST_FIELDS
        cells = [cell_html(stored, s_masks, is_list), cell_html(r_values, r_masks, is_list)]
        if pair:
            cells.append(cell_html(lun, l_masks, is_list))
        count = f'<div class="count">{field_runs} broken</div>' if field_runs else ""
        rows.append(f'<tr><th scope="row">{label}{count}</th>' + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")

    # The links at the top of the block.
    links = [f'<a href="{DATAONE_VIEW + quote(rid, safe="")}">DataONE page</a>',
             f'<a href="{html.escape(example["doi_link"])}">DOI: {html.escape(example["doi_link"].replace("https://doi.org/", ""))}</a>']
    if pair:
        site = SITE + "?" + urlencode({"view": "datasets", "dataset": example["lunaris_id"]})
        links.append(f'<a href="{html.escape(site)}">Lunaris record on our site</a>')
        links.append('Lunaris website page: <span class="missing">no link in our data (see below)</span>')
    heads = ["Stored (DataONE, as harvested)", "Repaired"] + (["Stored (Lunaris, as harvested)"] if pair else [])
    heading = (f"Lunaris pair {example['number']}" if pair else f"New record {example['number']}")
    anchor = f"{example['kind']}-{example['number']}"

    # The line under the block.
    detail = f" ({', '.join(by_field)})" if by_field else ""
    line = f"Broken passages: <b>{total}</b>{detail}."
    if pair:
        line += f" After repair, <b>{matched} of {total}</b> match Lunaris."
        if different:
            line += (f"<br>{len(different)} not matching: the stretch is in Lunaris, but Lunaris has different text"
                     " at this point: " + "; ".join(different) + ".")
        if absent:
            line += (f"<br>{len(absent)} not checkable: the Lunaris text does not have this stretch at all"
                     " (shorter or differently worded): " + "; ".join(absent) + ".")

    lunaris_id = (f'<div class="id">Lunaris id: <code>{html.escape(example["lunaris_id"])}</code></div>' if pair else "")
    block = f"""
<section id="{anchor}" class="record">
  <h2>{heading} <span class="tag">{html.escape(example['datasource'])} · picked for: {html.escape(example['picked_for'])}</span></h2>
  <div class="id">Dataset id: <code>{html.escape(rid)}</code></div>
  {lunaris_id}
  <div class="links">{" · ".join(links)}</div>
  {lunaris_links_html(example, l, raw_ids[example["lunaris_id"]]) if pair else ""}
  <div class="scroll"><table class="{'three' if pair else 'two'}">
    <thead><tr><th class="fieldcol">Field</th>{"".join(f"<th>{h}</th>" for h in heads)}</tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table></div>
  <p class="summary">{line}</p>
</section>"""
    return block, {"anchor": anchor, "heading": heading, "total": total, "matched": matched if pair else None,
                   "different": len(different), "absent": len(absent)}


# --- The page --------------------------------------------------------------------------

STYLE = """
:root { --bg:#fbfaf7; --panel:#ffffff; --ink:#1f2328; --muted:#5b636e; --line:#d9dce1;
        --mark:#ffe46b; --mark-line:#d3a500; --code-bg:#e6e0f5; --code-ink:#4b2a8c; --link:#0b5cad; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
       font:15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }
main { max-width:1500px; margin:0 auto; padding:24px 16px 64px; }
h1 { font-size:24px; margin:0 0 6px; }
h2 { font-size:19px; margin:0 0 6px; }
a { color:var(--link); }
.intro { color:var(--muted); max-width:900px; }
.legend span { margin-right:16px; }
.toc { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px 14px; margin:16px 0 24px; }
.toc table { border-collapse:collapse; }
.toc td { padding:2px 14px 2px 0; }
.record { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:16px; margin:0 0 28px; }
.tag { font-size:13px; font-weight:normal; color:var(--muted); margin-left:8px; }
.id { font-size:13px; color:var(--muted); word-break:break-all; }
.links { margin:6px 0 12px; }
.lunlinks { margin:0 0 12px; font-size:14px; background:#f7f7f8; border:1px solid var(--line); border-radius:6px; padding:6px 10px; }
.lunlinks summary { cursor:pointer; font-weight:600; }
.lunlinks ul { margin:6px 0 0; padding-left:20px; } .lunlinks li { margin:2px 0; overflow-wrap:anywhere; }
.scroll { overflow-x:auto; }
table.two, table.three { width:100%; border-collapse:collapse; table-layout:fixed; }
table.two { min-width:760px; } table.three { min-width:1040px; }
.fieldcol { width:110px; }
th, td { border:1px solid var(--line); padding:8px 10px; text-align:left; vertical-align:top; }
thead th { background:#f0f1f3; font-size:14px; }
tbody th { background:#f7f7f8; font-size:14px; }
td { overflow-wrap:anywhere; }
.text { white-space:pre-wrap; }
ol { margin:0; padding-left:22px; } li { margin:0 0 2px; }
mark { background:var(--mark); color:inherit; outline:1px solid var(--mark-line); border-radius:2px; padding:0 1px; margin:0 1px; }
.code { font:12px/1 ui-monospace, Menlo, Consolas, monospace; background:var(--code-bg); color:var(--code-ink);
        border-radius:3px; padding:1px 2px; }
mark .code { background:#f5c84c; }
.missing { color:var(--muted); font-style:italic; }
.count { font-weight:normal; font-size:12px; color:#8a5a00; margin-top:4px; }
.summary { margin:10px 0 0; padding:8px 10px; background:#f4f6f8; border-left:4px solid var(--mark-line); }
code { font:13px ui-monospace, Menlo, Consolas, monospace; }
"""


def page(blocks, infos):
    """Return the whole HTML page: a short explanation, a list of the 14 records, then one block per record."""
    toc_rows = []
    for info in infos:
        match = "" if info["matched"] is None else (
            f"{info['matched']} of {info['total']} match Lunaris"
            + (f", {info['different']} not matching" if info["different"] else "")
            + (f", {info['absent']} not in the Lunaris text" if info["absent"] else ""))
        toc_rows.append(f'<tr><td><a href="#{info["anchor"]}">{info["heading"]}</a></td>'
                        f'<td>{info["total"]} broken passages</td><td>{match}</td></tr>')
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dryad hand check</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<h1>Dryad hand check: 14 examples</h1>
<p class="intro">8 new records (from dryad_examples_for_hand_check.csv) and 6 Dryad Lunaris-DataONE pairs
(from dryad_lunaris_examples_for_hand_check.csv). DataONE text is the latest version in our harvest of
2026-11-18; Lunaris text is from the site's Lunaris table. Fields are shown in full.
“Repaired” is the run-by-run repair of the Dryad check (Latin-1 back to UTF-8).
In Lunaris, a passage is highlighted when the repaired character with a few characters on each side is found
in the same field, setting aside spaces, commas, capital letters and curly versus straight quotes.
For the 6 Lunaris pairs, our data has no link to the record's page on the Lunaris website, so none is shown;
the link fields we do have are listed under each pair's links, as stored, with what each points to.
Made 2026-11-27 by backend/exploration/dataone/make_dryad_hand_check_report.py, from local files only.</p>
<p class="legend"><span><mark>highlight</mark> = a broken passage and its repair</span>
<span><span class="code">[\\x80]</span> = an invisible character, shown as its code</span></p>
<nav class="toc"><table>{"".join(toc_rows)}</table></nav>
{"".join(blocks)}
</main>
</body>
</html>
"""


def main():
    """Read the 14 examples and their records, build the page, save it, and print the counts."""
    examples = read_examples()
    dataone, lunaris = read_records(examples)
    raw_ids = read_raw_identifiers([e["lunaris_id"] for e in examples if e["lunaris_id"]])
    blocks, infos = [], []
    for example in examples:
        block, info = record_block(example, dataone, lunaris, raw_ids)
        blocks.append(block)
        infos.append(info)
        match = "" if info["matched"] is None else (f", {info['matched']} match Lunaris, {info['different']} not"
                                                    f" matching, {info['absent']} not in the Lunaris text")
        print(f"{info['heading']:<16} {example['record_id'][:24]:<24} {info['total']} broken passages{match}")
    text = page(blocks, infos)
    if re.search(r'(href|src)="(?!https?://|#)|<link |<script', text):
        sys.exit("the page should have no local or outside style or script links")
    with open(SAVE, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"Saved {SAVE} ({len(text.encode('utf-8')) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
