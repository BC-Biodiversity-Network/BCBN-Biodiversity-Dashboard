"""
What it does: Cleans the markup out of the DataONE text the Datasets page
  shows (title, abstract, keywords, authors, places); the harvested
  columns are never cleaned.
When to run: Never run on its own; used by export_dataone_datasets.py
  (D9).
Where it runs: either.
Input: none (the text comes from the caller).
Output: none; it returns the cleaned text.
Rules:
  1. In this order: HTML entities decoded (up to 4 times, only those
     ending in ";"); broken accents repaired (text_repair.py), then
     non-breaking spaces made plain; listed HTML tags removed (block
     tags become a line break, links become "text (url)"); a trailing
     "@en"-style language tag dropped; escaped quotes unescaped;
     Markdown headings, bold, links and escapes cleaned; 3 or more line
     breaks made 2.
  2. LaTeX is left as it is; text without markup comes back unchanged.
Details: below.

Cleans the markup out of the DataONE display text (title, abstract,
subjects, creators, places) for the export (export_dataone_datasets.py).
The harvested columns are never cleaned. The read-only check of 2026-11-30
(exploration/dataone/check_export_markup.py) found the markup is already in
what DataONE sends: HTML tags and entities (BCO-DMO abstracts are whole
HTML), "@en" language tags (PANGAEA titles and authors), Markdown in Dryad
abstracts, and backslash-escaped quotes.

The order for each value (Lucia's rules, 2026-11-30):
  1. decode_entities   HTML character references (&amp; &lt; &gt; &quot;
                       &#39; &nbsp; and numeric ones), also when encoded
                       twice ("&amp;lt;"). Only references that end with ";"
                       are decoded, so a web address such as "...?a=1&para=2"
                       is left alone.
  2. the garbled-character repair (text_repair.py), so mojibake written as
     entities ("&#xE2;" then two control characters) is fixed too. Then
     non-breaking spaces become normal spaces (no_break_spaces). This comes
     after the repair, not in step 1, because a broken character can hold a
     non-breaking space ("à" broken is "Ã" and U+00A0); changed first, it
     could no longer be repaired.
  3. remove_tags       HTML tags out. Block tags (<p>, <br>, <div>,
                       <section>, <li>, ...: BLOCK_TAGS) become a line
                       break; inline tags (<em>, <i>, <b>, <sup>, <span>,
                       ...) are removed and their text kept. A link
                       <a href="url">text</a> becomes "text (url)", or just
                       the text when it is the address itself.
  4. drop_language_tag "@" and 2 or 3 lower-case letters at the very end of
                       a value, right after a non-space character ("@en",
                       "@fr"). An e-mail address (with a "." after the "@")
                       or an "@" anywhere else is not touched.
  5. unescape_quotes   \\" and \\' become " and '.
  6. clean_markdown    a heading line ("## Description ...") keeps its text
                       on its own line without the #; **bold** and __bold__
                       keep their text without the marks; a link [text](url)
                       becomes "text (url)", or the url when the text is the
                       url. unescape_markdown then turns the Markdown
                       escapes \\_ \\* \\[ \\] \\# \\| into the plain character
                       (no other backslash is touched; added 2026-11-30).
                       collapse_line_breaks then makes 3 or more line
                       breaks in a row 2 (lines holding only spaces count as
                       empty).
  7. LaTeX such as $N=8$ is left as it is.

What each step may get wrong:
  - remove_tags only knows the tag names in HTML_TAGS; text that really
    writes a tag ("the <p> tag") would lose it. "p < 0.05" and an address in
    angle brackets ("<name@example.org>") are not tags.
  - drop_language_tag would also cut a value that really ends in a short
    handle ("...@fr").
  - clean_markdown would also change a line that starts with "# " for
    another reason ("# of samples"), and __name__ written in code.

Every step returns the text unchanged when it finds nothing, so a value
without markup comes back exactly as it was.
"""

import html
import re

import text_repair

# Known HTML element names; the others are not treated as tags.
BLOCK_TAGS = {"p", "br", "div", "section", "article", "header", "footer", "li", "ul", "ol", "dl", "dt", "dd",
              "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote", "hr", "table", "thead", "tbody", "tfoot",
              "tr", "td", "th", "caption", "figure", "figcaption", "address", "center"}
INLINE_TAGS = {"a", "abbr", "acronym", "b", "big", "cite", "code", "del", "dfn", "em", "font", "i", "img", "ins",
               "kbd", "label", "mark", "q", "s", "samp", "small", "span", "strike", "strong", "sub", "sup", "tt",
               "u", "var", "wbr"}
HTML_TAGS = BLOCK_TAGS | INLINE_TAGS

ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]{1,31});")
TAG = re.compile(r"</?([A-Za-z][A-Za-z0-9]*)(?=[\s/>])[^<>]*>")
HTML_LINK = re.compile(r"<a\b[^<>]*?\bhref\s*=\s*\\?[\"']([^\"'\\<>]+)\\?[\"'][^<>]*>(.*?)</a\s*>", re.I | re.S)
LANGUAGE = re.compile(r"(?<=\S)@[a-z]{2,3}$")
ESCAPED_QUOTE = re.compile(r"\\([\"'])")
# A heading line; repeated markers ("## ## DATA FILES", seen in Dryad) all go.
MD_HEADING = re.compile(r"(?m)^[ \t]*(?:#{1,6}[ \t]+)+(\S[^\n]*?)[ \t]*#*[ \t]*$")
MD_BOLD_STARS = re.compile(r"(?<![\w*])\*\*(?=\S)([^*\n]{1,200}?)(?<=\S)\*\*(?![\w*])")
MD_BOLD_UNDERSCORES = re.compile(r"(?<![\w_])__(?=\S)([^_\n]{1,200}?)(?<=\S)__(?![\w_])")
MD_LINK = re.compile(r"\[([^\[\]\n]{1,300})\]\((https?://[^)\s]+)\)")
# A Markdown backslash escape of one of these six characters: \_ \* \[ \] \# \|
MD_ESCAPE = re.compile(r"\\([_*\[\]#|])")
MANY_LINE_BREAKS = re.compile(r"\n[ \t]*\n(?:[ \t]*\n)+")
# How many times an entity can have been encoded over again ("&amp;amp;lt;").
DECODE_ROUNDS = 4

# The kinds of change the cleaning records (markup_cleaned is any of them):
# the six steps, and list_values for a list that cleaning left with an empty
# or repeated value, which is then dropped.
KINDS = ["entity", "no_break_space", "tag", "language_tag", "escaped_quote", "markdown", "markdown_escape",
         "line_breaks", "list_values"]


# --- The steps -----------------------------------------------------------------

def decode_entities(text):
    """Return text with every HTML character reference that ends with ";" decoded, repeated for ones encoded twice or more."""
    for _ in range(DECODE_ROUNDS):
        decoded = ENTITY.sub(lambda m: html.unescape(m.group(0)), text)
        if decoded == text:
            break
        text = decoded
    return text


def no_break_spaces(text):
    """Return text with non-breaking spaces (U+00A0) made normal spaces."""
    return text.replace("\u00a0", " ")


def link_text(text, url):
    """Return a link as text: "text (url)", or just the text when it is the address itself (a mailto address too)."""
    text = " ".join(TAG.sub("", text).split())
    bare = url[len("mailto:"):] if url.lower().startswith("mailto:") else url
    if not text or text in (url, bare):
        return text or bare
    return f"{text} ({bare})"


def remove_tags(text):
    """
    Return text without HTML tags: an <a href> link written as text, block
    tags made line breaks, inline tags removed with their text kept. Only
    when a tag was removed are spaces at the ends of lines trimmed and the
    whole value trimmed, so text without tags comes back unchanged.
    """
    if not any(m.group(1).lower() in HTML_TAGS for m in TAG.finditer(text)):
        return text
    text = HTML_LINK.sub(lambda m: link_text(m.group(2), m.group(1)), text)

    def replace(match):
        """Return what one tag becomes: a line break for a block tag, nothing for an inline tag, itself otherwise."""
        name = match.group(1).lower()
        if name in BLOCK_TAGS:
            return "\n"
        return "" if name in INLINE_TAGS else match.group(0)

    text = TAG.sub(replace, text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    return text.strip()


def drop_language_tag(text):
    """Return text without a language tag ("@en") at its very end (see the rule at the top)."""
    return LANGUAGE.sub("", text)


def unescape_quotes(text):
    """Return text with backslash-escaped quotes made plain quotes."""
    return ESCAPED_QUOTE.sub(r"\1", text)


def clean_markdown(text):
    """
    Return text with Markdown links, headings and bold marks written as
    plain text (see the rule at the top). Links go first, so a bold passage
    holding a long link is short enough to be found as bold.
    """
    text = MD_LINK.sub(lambda m: m.group(2) if m.group(1).strip() == m.group(2) else f"{m.group(1)} ({m.group(2)})",
                       text)
    text = MD_HEADING.sub(r"\1", text)
    text = MD_BOLD_STARS.sub(r"\1", text)
    return MD_BOLD_UNDERSCORES.sub(r"\1", text)


def unescape_markdown(text):
    """
    Return text with the Markdown backslash escapes of six characters made
    the plain character: \\_ \\* \\[ \\] \\# \\| ("ebird\\_breeding.csv" gives
    "ebird_breeding.csv"). Any other backslash is left alone (a Windows
    folder name such as "\\anthromes_v1"). It runs after the other Markdown
    rules, so an escaped "\\*\\*" is never read as bold. A line that starts
    with an escaped "#" ("\\## Description of the data", seen in Dryad's
    README template) is a heading all the same, so the heading rule is
    applied once more after the escapes are undone.
    """
    unescaped = MD_ESCAPE.sub(r"\1", text)
    return MD_HEADING.sub(r"\1", unescaped) if unescaped != text else text


def collapse_line_breaks(text):
    """Return text with 3 or more line breaks in a row (lines of only spaces counting as empty) made 2."""
    return MANY_LINE_BREAKS.sub("\n\n", text)


# --- Whole values and records ---------------------------------------------------------

def clean_after_repair(text):
    """
    Return (text, kinds) after steps 2 (the non-breaking spaces) to 6, for
    a value already decoded and repaired: kinds is the set of KINDS that
    changed it.
    """
    kinds = set()
    for kind, step in (("no_break_space", no_break_spaces), ("tag", remove_tags),
                       ("language_tag", drop_language_tag), ("escaped_quote", unescape_quotes),
                       ("markdown", clean_markdown), ("markdown_escape", unescape_markdown),
                       ("line_breaks", collapse_line_breaks)):
        changed = step(text)
        if changed != text:
            kinds.add(kind)
            text = changed
    return text, kinds


def clean_value(text, repair=True):
    """
    Return (text, kinds, repaired, failed) for one value, in the order at
    the top: entities decoded, then (with repair) the garbled characters
    repaired, then the rest. repaired and failed are text_repair's answer
    for the decoded value; a failed repair leaves the decoded value
    unrepaired. None stays None.
    """
    if text is None:
        return None, set(), False, False
    decoded = decode_entities(text)
    kinds = {"entity"} if decoded != text else set()
    fixed, repaired, failed = text_repair.repair_value(decoded) if repair else (decoded, False, False)
    if failed:
        fixed, repaired = decoded, False
    cleaned, more = clean_after_repair(fixed)
    return cleaned, kinds | more, repaired, failed


def drop_made_empty_or_repeated(before, after):
    """
    Return the cleaned list values (after) without the ones cleaning made
    empty, or made the same as an earlier value ("<i>Aedes aegypti</i>"
    next to "Aedes aegypti"). Values that were already empty or already
    repeated in the harvest (before) are kept as they were.
    """
    kept, seen_after, seen_before = [], set(), set()
    for old, new in zip(before, after):
        made_empty = old and not new
        made_repeat = new in seen_after and old not in seen_before
        if not (made_empty or made_repeat):
            kept.append(new)
        seen_after.add(new)
        seen_before.add(old)
    return kept


def clean_record(fields):
    """
    Return (cleaned fields, kinds, repaired, failed) for one record's
    display text, a dict of field: text or list of texts. As before the
    clean-up, the garbled-character repair is all or nothing for a record:
    when any value cannot be fully repaired, no value of the record is
    repaired (repaired False, failed True), but the markup is still
    cleaned. In a list, values left empty are dropped, and a value that
    cleaning makes equal to an earlier one is kept once.
    """
    failed = any(clean_value(v)[3] for value in fields.values()
                 for v in (value if isinstance(value, list) else [value]) if v is not None)
    cleaned, kinds, repaired = {}, set(), False
    for field, value in fields.items():
        values = value if isinstance(value, list) else [value]
        out = []
        for v in values:
            text, one_kinds, one_repaired, _failed = clean_value(v, repair=not failed)
            kinds |= one_kinds
            repaired = repaired or one_repaired
            out.append(text)
        if isinstance(value, list):
            kept = drop_made_empty_or_repeated(values, out)
            if len(kept) != len(out):
                kinds.add("list_values")
            cleaned[field] = kept
        else:
            cleaned[field] = out[0]
    return cleaned, kinds, repaired, failed
