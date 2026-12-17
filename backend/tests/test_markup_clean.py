"""What it checks: HTML, Markdown and other markup is cleaned out of DataONE
  text by the agreed rules, in the right order.
Tests: backend/pipeline/dataone/markup_clean.py
Test data: made-up text in this file.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_markup_clean.py

Tests for pipeline/dataone/markup_clean.py, the clean-up of markup in the
DataONE display text.

What they check, on made-up text: each rule (entities, tags, language tags,
escaped quotes, Markdown, line breaks, LaTeX left alone), the order of the
steps (entities decoded before the garbled-character repair, non-breaking
spaces changed after it), that text without markup comes back unchanged,
and what a record's lists keep."""

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "pipeline" / "dataone"))
import markup_clean as mc  # noqa: E402


def cleaned(text):
    """Return only the cleaned text of clean_value."""
    return mc.clean_value(text)[0]


def broken(text):
    """Return text broken the way DataONE's Dryad text is: its UTF-8 bytes read as Latin-1."""
    return text.encode("utf-8").decode("latin-1")


# --- 1. Entities ----------------------------------------------------------------

def test_entities_are_decoded_including_numeric_and_twice_encoded_ones():
    assert cleaned("Krofel &amp; McManus; size &gt;300; &lt;10 m; it&#39;s; &quot;a&quot;; &#x41;") == \
        "Krofel & McManus; size >300; <10 m; it's; \"a\"; A"
    assert cleaned("&amp;lt;10 and &amp;amp;gt;5") == "<10 and >5"


def test_a_reference_without_a_semicolon_is_left_alone():
    assert cleaned("https://example.org/?a=1&para=2&copy=3") == "https://example.org/?a=1&para=2&copy=3"


def test_non_breaking_spaces_become_normal_spaces():
    assert cleaned("mostly&nbsp;Glaucus") == "mostly Glaucus"
    assert cleaned("Pacific\u00a0Ocean") == "Pacific Ocean"


# --- 2. The order: entities first, then the garbled-character repair -----------------

def test_garbled_text_written_as_entities_is_repaired_after_decoding():
    text, kinds, repaired, failed = mc.clean_value("Environmental Reviews 17: 101&#xE2;\x80\x93161.")
    assert text == "Environmental Reviews 17: 101–161." and repaired and not failed and "entity" in kinds
    # Repaired first, the entity would still be there and the dash could not be fixed.
    assert mc.decode_entities("101&#xE2;\x80\x93161") == "101\u00e2\x80\x93161"


def test_a_broken_character_holding_a_non_breaking_space_is_still_repaired():
    # "à" broken is "Ã" followed by U+00A0; the space is changed only after the repair.
    assert broken("à la carte") == "\u00c3\u00a0 la carte"
    assert cleaned(broken("à la carte")) == "à la carte"


def test_repair_can_be_switched_off_and_markup_is_still_cleaned():
    text, kinds, repaired, failed = mc.clean_value("<em>" + broken("Café") + "</em>", repair=False)
    assert text == broken("Café") and kinds == {"tag"} and not repaired and not failed


# --- 3. Tags -------------------------------------------------------------------------

def test_block_tags_become_line_breaks_and_paragraphs_are_kept():
    assert cleaned("<p>First paragraph.</p>\n\n<p>Second<br/>line.</p>") == \
        "First paragraph.\n\nSecond\nline."
    assert cleaned("<div><section id=\"s1\">One</section><ul><li>a</li><li>b</li></ul></div>") == "One\n\na\n\nb"


def test_inline_tags_are_removed_and_their_text_kept():
    assert cleaned("phylogeny of <em>Delphinium</em> and <i>Aedes</i> <b>x</b>10<sup>3</sup> <span style=\"a\">s</span>") == \
        "phylogeny of Delphinium and Aedes x103 s"


def test_a_link_tag_keeps_its_address():
    assert cleaned('<a href="https://x.org/a">Tracking tool</a>') == "Tracking tool (https://x.org/a)"
    assert cleaned('<a href=\\"https://x.org\\" target=\\"_blank\\">https://x.org</a>') == "https://x.org"
    assert cleaned('E-mail: <a href="mailto:a@b.org">a@b.org</a>') == "E-mail: a@b.org"


def test_angle_brackets_that_are_not_tags_stay():
    assert cleaned("p < 0.05 and <10% and (Val Hendrix <vchendrix@example.org>)") == \
        "p < 0.05 and <10% and (Val Hendrix <vchendrix@example.org>)"


def test_a_tag_written_as_entities_is_removed_after_decoding():
    assert cleaned("History&lt;br&gt;&lt;br&gt;The aquarium") == "History\n\nThe aquarium"


# --- 4. Language tags ---------------------------------------------------------------

def test_a_language_tag_at_the_end_is_removed():
    assert cleaned("Tree-ring measurements from sample ARROW-121@en") == "Tree-ring measurements from sample ARROW-121"
    assert cleaned("Fritz Hans Schweingruber@en") == "Fritz Hans Schweingruber"
    assert cleaned("Données sur le saumon@fr") == "Données sur le saumon"


def test_email_addresses_and_other_at_signs_are_left_alone():
    for text in ("contact a.b@example.org", "sample @en route", "written to user@en.example.org", "trailing @en",
                 "code @abcd"):
        assert cleaned(text) == text


# --- 5. Escaped quotes --------------------------------------------------------------

def test_backslash_escaped_quotes_become_plain_quotes():
    assert cleaned('Unpacking the \\"black box\\" and it\\\'s') == 'Unpacking the "black box" and it\'s'
    assert cleaned("folders \\anthromes_v1 \\info") == "folders \\anthromes_v1 \\info"


# --- 6. Markdown and line breaks -----------------------------------------------------------

def test_markdown_headings_keep_their_text_on_their_own_line():
    assert cleaned("Intro.\n\n## Description of the data and file structure\n\nText") == \
        "Intro.\n\nDescription of the data and file structure\n\nText"
    assert cleaned("## ## DATA FILES\n\n###  data.csv \n") == "DATA FILES\n\ndata.csv\n"


def test_markdown_bold_keeps_its_text_but_exponents_stay():
    assert cleaned("**Bold** and __also bold__ here") == "Bold and also bold here"
    assert cleaned("r**2=0.780 and 10**9 sq m") == "r**2=0.780 and 10**9 sq m"


def test_markdown_links_become_text_and_address():
    assert cleaned("[https://doi.org/10.5061/x](https://doi.org/10.5061/x)") == "https://doi.org/10.5061/x"
    assert cleaned("see [the paper](https://doi.org/10.1/y).") == "see the paper (https://doi.org/10.1/y)."


def test_a_bold_passage_holding_a_long_link_is_cleaned():
    url = "https://doi.org/10.1111/faf.12870"
    text = "**This metadata file belongs to the paper " + "x" * 120 + f" ([{url}]({url})).**"
    assert cleaned(text) == "This metadata file belongs to the paper " + "x" * 120 + f" ({url})."


def test_the_six_markdown_escapes_become_the_plain_character():
    assert cleaned("ebird\\_breeding\\_CEA.csv") == "ebird_breeding_CEA.csv"
    assert cleaned("a \\* b \\[c\\] \\# d \\| e") == "a * b [c] # d | e"
    text, kinds, _repaired, _failed = mc.clean_value("Data\\_S1.csv")
    assert text == "Data_S1.csv" and kinds == {"markdown_escape"}


def test_other_backslashes_are_left_alone():
    for text in ("folders \\anthromes_v1 \\info", "NHPS\\Countries", "C:\\data\\file.txt", "a \\n b", "x \\- y",
                 "back\\\\slash"):
        assert cleaned(text) == text


def test_escaped_stars_are_never_read_as_bold():
    assert cleaned("\\*\\*not bold\\*\\*") == "**not bold**"


def test_a_heading_written_with_an_escaped_hash_is_still_a_heading():
    assert cleaned("Intro.\n\n\\## Description of the data and file structure\n\nData") == \
        "Intro.\n\nDescription of the data and file structure\n\nData"
    assert cleaned("sample \\#3 of 5") == "sample #3 of 5"     # a # inside a line is just the character


def test_three_or_more_line_breaks_become_two():
    assert cleaned("a\n\n\n\nb\n \n\t\nc\n\nd\ne") == "a\n\nb\n\nc\n\nd\ne"


# --- 7. LaTeX, and text without markup ------------------------------------------------------

def test_latex_is_left_as_it_is():
    assert cleaned("averaging at around $N=8$ for the size") == "averaging at around $N=8$ for the size"


def test_text_without_markup_comes_back_unchanged():
    for text in ("Plain title", "  leading and trailing spaces  ", "Québec – São Paulo", "", "line\nbreak"):
        assert mc.clean_value(text) == (text, set(), False, False)
    assert mc.clean_value(None) == (None, set(), False, False)


# --- Records ---------------------------------------------------------------------------------

def test_a_record_drops_only_list_values_cleaning_made_empty_or_repeated():
    fields = {"title": "Mosquitoes", "subjects": ["Aedes aegypti", "<i>Aedes aegypti</i>", "<br>", "Zika"],
              "creators": ["A. Author", "A. Author"], "places": []}
    out, kinds, repaired, failed = mc.clean_record(fields)
    assert out["subjects"] == ["Aedes aegypti", "Zika"] and "list_values" in kinds and "tag" in kinds
    assert out["creators"] == ["A. Author", "A. Author"]     # a repeat already in the harvest stays


def test_a_record_the_repair_cannot_fix_is_not_repaired_but_still_cleaned():
    fields = {"title": "<em>" + broken("Café") + "</em> data", "abstract": "ends etc" + broken("\ufffd")}
    out, kinds, repaired, failed = mc.clean_record(fields)
    assert failed and not repaired and out["title"] == broken("Café") + " data" and "tag" in kinds
