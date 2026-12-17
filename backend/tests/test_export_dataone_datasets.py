"""What it checks: DataONE datasets are exported with accents repaired, copies
  grouped, the right copy shown, and correct dates, links and licences.
Tests: backend/pipeline/dataone/export_dataone_datasets.py, text_repair.py,
  copy_groups.py, dataone_licences.py
Test data: made-up records in this file; the real export when it is on this
  machine.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_export_dataone_datasets.py

Tests for the DataONE datasets export (pipeline/dataone/export_dataone_datasets.py)
and the modules it uses: text_repair.py, copy_groups.py and dataone_licences.py.

What they check, on made-up records:
  - the accent repair: broken runs back to UTF-8 piece by piece, text
    broken twice, plain and real accented text left alone, and damage it
    cannot fix reported (the record then keeps its text as harvested);
  - the copy groups: the DOI rule (id or seriesId), the title-abstract rule
    (squash, both non-empty), the safeguard for weak texts (same authors or
    a shared source id needed), DOI and title-abstract groups merged;
  - the shown record: a DOI first, then the newest (the highest LTER
    revision, or the latest dateUploaded), then the lowest id;
  - the step counts: the hand decision "no", the Lunaris copies (DOI or
    UUID, and title-abstract only without a DOI), then the DOI groups and
    the merged groups;
  - the dates, links, licence columns and multi-box location columns.
The last tests check the real output when it is on this machine."""

import sys
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import pytest

BACKEND = Path(__file__).resolve().parents[1]
for folder in ("pipeline/lunaris/llm", "pipeline/lunaris", "pipeline/dataone"):
    sys.path.insert(0, str(BACKEND / folder))
import copy_groups as cg  # noqa: E402
import source_links as sl  # noqa: E402
import dataone_licences as lic  # noqa: E402
import export_dataone_datasets as ex  # noqa: E402
import text_repair  # noqa: E402

BC_BOUNDARY = BACKEND.parent / "frontend" / "src" / "geo" / "bc_boundary_gbif.wkt"
LONG_ABSTRACT = "Counts of seabirds at colonies along the coast, by species, year and colony, with methods."


def broken(text):
    """Return text broken the way DataONE's Dryad text is: its UTF-8 bytes read as Latin-1."""
    return text.encode("utf-8").decode("latin-1")


# --- The accent repair --------------------------------------------------------------

def test_a_broken_run_is_turned_back_into_its_character():
    assert broken("Earth’s") == "Earthâ\u0080\u0099s"
    assert text_repair.repair_value(broken("Earth’s café")) == ("Earth’s café", True, False)


def test_text_broken_twice_is_repaired_in_two_rounds():
    twice = broken(broken("Montréal"))
    assert text_repair.fix_runs(twice) == ("Montréal", 2)
    assert text_repair.repair_value(twice) == ("Montréal", True, False)


def test_plain_and_real_accented_text_is_left_alone():
    for text in ("Sitka spruce, 56.5° N", "Québec, Montréal – São Paulo", ""):
        assert text_repair.repair_value(text) == (text, False, False)


def test_damage_the_repair_cannot_fix_is_reported():
    # The replacement character broken again ("ï¿½") turns back into U+FFFD, which is still damage.
    fixed, changed, failed = text_repair.repair_value("etc" + broken("�"))
    assert fixed == "etc�" and changed and failed


def test_a_lone_control_character_with_no_broken_run_is_not_touched():
    assert text_repair.repair_value("Swainson\u0092s") == ("Swainson\u0092s", False, False)


def test_repair_values_keeps_none_and_reports_any_change_or_failure():
    values, changed, failed = text_repair.repair_values([None, "plain", broken("é")])
    assert values == [None, "plain", "é"] and changed and not failed


def record(record_id, **fields):
    """Return one made-up harvested record with the fields the export reads."""
    row = {"record_id": record_id, "datasource": "KNB", "route": "llm", "final_class": "bc_only",
           "frontend_group": "bc_data", "seriesId": None, "title": f"Title of {record_id} about seabirds",
           "abstract": LONG_ABSTRACT + " " + record_id, "keywords": None, "origin": ["A. Author"],
           "pubDate": None, "dateUploaded": "2020-01-01T00:00:00Z", "obsoletes": None,
           "namedLocation": None, "placeKey": None, "site": None,
           "licenseName": None, "licenseDescription": None, "licenseUrl": None, "webUrl": None}
    row.update(fields)
    return row


def test_a_record_that_cannot_be_fully_fixed_is_not_repaired_but_its_markup_is_cleaned():
    good = record("r1", title=broken("Café data"), abstract="<p>Ends with etc" + broken("�") + "</p>")
    page, harvested, repaired, failed, kinds = ex.repaired_text(good)
    assert failed and not repaired and page["title"] == broken("Café data") == harvested["title"]
    assert page["abstract"] == "Ends with etc" + broken("�") and kinds == {"tag"}
    fine = record("r2", title=broken("Café data"), origin=[broken("Sébastien Lavergne")])
    page, harvested, repaired, failed, kinds = ex.repaired_text(fine)
    assert repaired and not failed and page["title"] == "Café data" and kinds == set()
    assert page["creators"] == ["Sébastien Lavergne"] and harvested["creators"] == [broken("Sébastien Lavergne")]


def test_markup_is_cleaned_on_the_page_only():
    row = record("r3", title="Tree-ring measurements from sample ARROW-121@en", origin=["Fritz Hans Schweingruber@en"],
                 abstract="<p>Nudibranch (mostly&nbsp;<em>Glaucus</em>&nbsp;spp.)</p>")
    page, harvested, repaired, failed, kinds = ex.repaired_text(row)
    assert page["title"] == "Tree-ring measurements from sample ARROW-121"
    assert page["creators"] == ["Fritz Hans Schweingruber"] and page["abstract"] == "Nudibranch (mostly Glaucus spp.)"
    assert harvested["title"].endswith("@en") and harvested["abstract"].startswith("<p>")
    assert kinds == {"language_tag", "tag", "entity", "no_break_space"} and not repaired


def test_place_names_come_from_three_fields_and_drop_site_boilerplate_only_on_the_page():
    row = record("r1", namedLocation=["Fraser River"], placeKey=["British Columbia", "Fraser River"],
                 site=["Site information unavailable", "Hope"])
    page, harvested, _repaired, _failed, _kinds = ex.repaired_text(row)
    assert harvested["places"] == ["Fraser River", "British Columbia", "Site information unavailable", "Hope"]
    assert page["places"] == ["Fraser River", "British Columbia", "Hope"]




def test_line_breaks_and_repeated_spaces_in_titles_and_keywords_become_one_space_on_the_page_only():
    """As in the Lunaris export: the title and each keyword are single-spaced and trimmed; the harvested
    title and keywords keep their line breaks and spaces."""
    title = "Hematodinium in the NE Pacific Snow, \n            Chionoecetes opilio  "
    keywords = ["LC1a - First  type of land cover", " kelp\n", "Boreal forest"]
    row = record("r6", title=title, keywords=keywords)
    page, harvested, _repaired, _failed, _kinds = ex.repaired_text(row)
    assert page["title"] == "Hematodinium in the NE Pacific Snow, Chionoecetes opilio"
    assert page["subjects"] == ["LC1a - First type of land cover", "kelp", "Boreal forest"]
    assert harvested["title"] == title and harvested["subjects"] == keywords
    assert ex.single_spaced("MODIS/COMBINED MCD15A3  Leaf Area Index") == "MODIS/COMBINED MCD15A3 Leaf Area Index"
    assert ex.single_spaced(None) is None and ex.single_spaced("") == ""


def test_keywords_joined_by_a_bare_pipe_are_split_on_the_page_only():
    """ORNL DAAC's "A|B|C" keywords become separate keywords, trimmed, without empty parts or repeats;
    a "|" with spaces stays inside its keyword; subjects_harvested is unchanged."""
    keywords = ["BIOMASS|QUADRAT SAMPLING FRAME|FIELD INVESTIGATION", "BIOMASS|SOIL CORING DEVICE|FIELD INVESTIGATION",
                "DECIDUOUS VEGETATION||FIELD INVESTIGATION", "LEAF AREA|METER ", "Boreal forest"]
    row = record("r5", keywords=keywords)
    page, harvested, _repaired, _failed, _kinds = ex.repaired_text(row)
    assert page["subjects"] == ["BIOMASS", "QUADRAT SAMPLING FRAME", "FIELD INVESTIGATION", "SOIL CORING DEVICE",
                                "DECIDUOUS VEGETATION", "LEAF AREA", "METER", "Boreal forest"]
    assert harvested["subjects"] == keywords


def test_a_record_with_no_joined_keyword_keeps_its_keywords_exactly():
    """A spaced "|" is not a join, and a record without a joined keyword keeps its repeats and spaces."""
    keywords = ["intertidal zone | flore côtière", "kelp", "kelp", " Kelp "]
    assert ex.split_joined_keywords(keywords) == keywords
    assert not ex.is_joined_keyword("a | b") and not ex.is_joined_keyword("a |b") and ex.is_joined_keyword("a|b")
    assert ex.split_joined_keywords(None) is None and ex.split_joined_keywords([]) == []


def test_keywords_that_are_only_punctuation_are_left_out_of_the_page_only():
    """A lone "|" (or any keyword with no letter or digit) is dropped from subjects, never from
    subjects_harvested; keywords with words in them stay, punctuation and all."""
    row = record("r4", keywords=["|", "Soils & roots", " -- ", "intertidal zone | flore côtière", "ø"])
    page, harvested, _repaired, _failed, _kinds = ex.repaired_text(row)
    assert page["subjects"] == ["Soils & roots", "intertidal zone | flore côtière", "ø"]
    assert harvested["subjects"] == ["|", "Soils & roots", " -- ", "intertidal zone | flore côtière", "ø"]
    assert ex.keywords_with_words(None) is None and ex.keywords_with_words([]) == []


# --- Copy groups ------------------------------------------------------------------------

def prepared(*rows):
    """Return made-up records as copy_groups.prepare() leaves them."""
    return cg.prepare(pd.DataFrame([record(r["record_id"], **{k: v for k, v in r.items() if k != "record_id"})
                                    for r in rows]))


def group_sets(groups):
    """Return {record id: group id} as a set of frozensets of record ids, for comparing groupings."""
    found = {}
    for record_id, group in groups.items():
        found.setdefault(group, set()).add(record_id)
    return {frozenset(ids) for ids in found.values()}


def test_the_doi_rule_reads_the_id_and_the_series_id():
    records = prepared({"record_id": "doi:10.5063/F1ABC"},
                       {"record_id": "sha256:aa", "seriesId": "https://doi.org/10.5063/f1abc"},
                       {"record_id": "sha256:bb"})
    groups = cg.assign_groups(records, use_text=False)
    assert group_sets(groups) == {frozenset({"doi:10.5063/F1ABC", "sha256:aa"}), frozenset({"sha256:bb"})}


def test_the_title_abstract_rule_uses_squash_and_needs_both_texts():
    same = {"title": "Seabird  Counts on Triangle Island", "abstract": LONG_ABSTRACT}
    records = prepared({"record_id": "a", **same},
                       {"record_id": "b", "title": "seabird counts on triangle island\n", "abstract": LONG_ABSTRACT.upper()},
                       {"record_id": "c", "title": same["title"], "abstract": LONG_ABSTRACT + " More."},
                       {"record_id": "d", "title": "Jellyfish data for JEDI from OBIS", "abstract": None},
                       {"record_id": "e", "title": "Jellyfish data for JEDI from OBIS", "abstract": None})
    groups = cg.assign_groups(records, use_doi=False)
    assert group_sets(groups) == {frozenset({"a", "b"}), frozenset({"c"}), frozenset({"d"}), frozenset({"e"})}


def test_a_weak_text_needs_the_same_authors_or_a_shared_source_id():
    short = {"title": "Thermal capacities of phytoplankton strains", "abstract": "Thermal capacities."}
    assert cg.weak_text(short["title"], short["abstract"]) == "short abstract"
    assert cg.weak_text("Genetics rayed creekshell", LONG_ABSTRACT) == "short title"
    assert cg.weak_text("PANGAEA.859953", LONG_ABSTRACT) == "short title; title is one word or a code"
    records = prepared({"record_id": "lod:1", **short, "origin": ["Dr Ann Smith"]},
                       {"record_id": "lod:2", **short, "origin": ["Bo Lee"]},
                       {"record_id": "x:1", **short, "origin": ["Smith, Ann"]},
                       {"record_id": "https://lod.bco-dmo.org/id/dataset/839713", **short, "origin": ["C. D."]},
                       {"record_id": "doi:10.26008/1912/bco-dmo.839713.1", **short, "origin": ["E. F."]})
    groups = cg.assign_groups(records, use_doi=False)
    # "Smith, Ann" and "Dr Ann Smith" are not the same names; the two BCO-DMO records share dataset 839713.
    assert group_sets(groups) == {frozenset({"lod:1"}), frozenset({"lod:2"}), frozenset({"x:1"}),
                                  frozenset({"https://lod.bco-dmo.org/id/dataset/839713",
                                             "doi:10.26008/1912/bco-dmo.839713.1"})}
    same_names = prepared({"record_id": "p", **short, "origin": ["Ann Smith", "Bo Lee"]},
                          {"record_id": "q", **short, "origin": ["Lee, Bo", "Smith, Ann"]})
    assert group_sets(cg.assign_groups(same_names, use_doi=False)) == {frozenset({"p", "q"})}
    assert ("lod:1", "lod:2") in [pair[1:] for pair in cg.weak_pairs_left_apart(records)]


def test_doi_and_title_abstract_groups_are_merged():
    records = prepared({"record_id": "doi:10.5063/AAA1", "title": "Kelp forest survey at Barkley Sound", "abstract": LONG_ABSTRACT},
                       {"record_id": "sha256:b", "seriesId": "doi:10.5063/aaa1", "title": "Other title of the same data"},
                       {"record_id": "lod:c", "title": "Kelp forest survey at Barkley Sound", "abstract": LONG_ABSTRACT},
                       {"record_id": "lod:d"})
    groups = cg.assign_groups(records)
    assert group_sets(groups) == {frozenset({"doi:10.5063/AAA1", "sha256:b", "lod:c"}), frozenset({"lod:d"})}
    assert groups["lod:c"] == "doi:10.5063/AAA1"    # the group id is the lowest id
    how = cg.how_grouped(records, groups)
    assert how[groups["lod:c"]] == "doi+title_abstract" and how["lod:d"] == ""


# --- The shown record ------------------------------------------------------------------

def shown(*rows):
    """Return the id of the record shown_order puts first, from made-up group members."""
    return cg.shown_order(prepared(*rows)).iloc[0]["record_id"]


def test_a_record_with_a_doi_is_shown_before_a_newer_one_without():
    assert shown({"record_id": "doi:10.5063/OLD", "dateUploaded": "2016-10-01T00:00:00Z"},
                 {"record_id": "lod:new", "dateUploaded": "2024-01-01T00:00:00Z"}) == "doi:10.5063/OLD"


def test_among_records_with_a_doi_the_latest_upload_is_shown():
    assert shown({"record_id": "doi:10.5063/AAA1", "dateUploaded": "2018-08-24T21:58:20.173Z"},
                 {"record_id": "doi:10.5063/BBB2", "dateUploaded": "2021-08-15T23:05:30.673Z"},
                 {"record_id": "lod:c", "dateUploaded": "2025-01-01T00:00:00Z"}) == "doi:10.5063/BBB2"


def test_an_lter_group_shows_the_highest_revision_not_the_latest_upload():
    prefix = "https://pasta.lternet.edu/package/metadata/eml/knb-lter-hfr/168/"
    assert cg.lter_revision(prefix + "10") == 10 and cg.lter_revision("knb-lter-hfr.168.6") == 6
    assert shown({"record_id": prefix + "10", "datasource": "LTER", "dateUploaded": "2019-01-01T00:00:00Z"},
                 {"record_id": prefix + "8", "datasource": "LTER", "dateUploaded": "2023-01-01T00:00:00Z"},
                 {"record_id": "knb-lter-hfr.168.6", "datasource": "LTER", "dateUploaded": "2024-01-01T00:00:00Z"}
                 ) == prefix + "10"


def test_a_tie_shows_the_lowest_id_and_a_missing_date_comes_last():
    day = "2026-08-14T00:00:00Z"
    assert shown({"record_id": "lod:b", "dateUploaded": day}, {"record_id": "lod:a", "dateUploaded": day}) == "lod:a"
    assert shown({"record_id": "lod:a", "dateUploaded": None}, {"record_id": "lod:b", "dateUploaded": day}) == "lod:b"


# --- The step counts ----------------------------------------------------------------------

def test_the_steps_count_the_records_left_after_each():
    same = {"title": "Miscanthus grass distributions worldwide", "abstract": LONG_ABSTRACT}
    final = pd.DataFrame([
        record("sha256:omicron"),                                                      # hand decision no
        record("doi:10.5683/SP3/ZUMYIQ", route="lunaris", **same),                     # Lunaris copy by DOI
        record("sha256:borealis", datasource="BOREALIS", **same),                      # Lunaris copy by text
        record("doi:10.5061/OTHER", **same),                                              # same text, own DOI: stays
        record("doi:10.5063/AAA1"), record("sha256:a2", seriesId="doi:10.5063/aaa1"),              # one DOI group
        record("lod:x", title="Kelp forest survey at Barkley Sound", abstract=LONG_ABSTRACT),
        record("lod:y", title="Kelp forest survey at Barkley Sound", abstract=LONG_ABSTRACT),                  # one text group
        record("doi:10.5063/BBB2", title="Eelgrass beds of the Salish Sea", abstract=LONG_ABSTRACT),
        record("lod:z", title="Eelgrass beds of the Salish Sea", abstract=LONG_ABSTRACT),                # text group with a DOI record
        record("sha256:b2", seriesId="doi:10.5063/bbb2"),                                    # ... merged with this DOI copy
        record("lod:alone"),
    ])
    hand = pd.DataFrame({"record_id": ["sha256:omicron", "sha256:yes"], "kept": ["no", "yes"]})
    match = {"doi:10.5683/SP3/ZUMYIQ": (["oai:borealisdata.ca:1"], "doi")}
    counts, kept, copies, groups, how = ex.run_steps(final, hand, match, {"oai:borealisdata.ca:1": "oai:borealisdata.ca:1"})
    assert [n for _label, n in counts] == [12, 11, 9, 7, 5]
    assert {(c["dataone_id"], c["matched_by"], c["matched_through"]) for c in copies} == {
        ("doi:10.5683/SP3/ZUMYIQ", "doi", ""), ("sha256:borealis", "title_abstract", "doi:10.5683/SP3/ZUMYIQ")}
    assert all(c["lunaris_id"] == "oai:borealisdata.ca:1" and c["lunaris_on_site"] == "shown_copy" for c in copies)
    assert groups["lod:z"] == groups["sha256:b2"] == "doi:10.5063/BBB2" and how["doi:10.5063/BBB2"] == "doi+title_abstract"
    assert how[groups["lod:x"]] == "title_abstract" and how[groups["doi:10.5063/AAA1"]] == "doi"


def test_grouping_on_cleaned_text_is_compared_and_only_reported():
    # Two records whose titles differ only by "@en" would be joined if cleaned text were compared.
    records = cg.prepare(pd.DataFrame([
        record("lod:a", title="Seabird counts on Triangle Island@en", abstract=LONG_ABSTRACT),
        record("lod:b", title="Seabird counts on Triangle Island", abstract=LONG_ABSTRACT),
        record("lod:c", title="Kelp <em>Macrocystis</em> survey at Barkley Sound", abstract=LONG_ABSTRACT),
        record("lod:d", title="Kelp <em>Macrocystis</em> survey at Barkley Sound", abstract=LONG_ABSTRACT)]))
    only_now, only_if_cleaned = ex.cleaned_grouping_changes(records)
    assert only_now == [] and only_if_cleaned == [["lod:a", "lod:b"]]


def test_a_lunaris_route_record_without_a_doi_or_uuid_match_stops():
    final = pd.DataFrame([record("sha256:r", route="lunaris")])
    with pytest.raises(SystemExit):
        ex.run_steps(final, pd.DataFrame({"record_id": [], "kept": []}), {}, {})


# --- Dates, links and licences ----------------------------------------------------------

def test_added_to_dataone_only_for_first_dryad_versions_uploaded_after_the_bulk_loads():
    dryad = {"datasource": "DRYAD", "dateUploaded": "2021-03-02T10:00:00Z"}
    assert ex.added_to_dataone(record("a", **dryad)) == "2021-03-02"
    assert ex.added_to_dataone(record("b", **dict(dryad, dateUploaded="2020-06-24T19:25:50Z"))) == ""
    assert ex.added_to_dataone(record("c", **dryad, obsoletes="sha256:older")) == ""
    assert ex.added_to_dataone(record("d", **dryad, pubDate="2021-01-01T00:00:00Z")) == ""
    assert ex.added_to_dataone(record("e", datasource="KNB", dateUploaded="2021-03-02T10:00:00Z")) == ""
    assert ex.day_of("2007-01-25T20:00:47Z") == "2007-01-25" and ex.day_of(None) == ""


def link(record_id, datasource="KNB", seriesId=None, webUrl=None):
    """Return (link, link_type) of a made-up record, as the export gives it (prepare, then link_of)."""
    row = prepared({"record_id": record_id, "datasource": datasource, "seriesId": seriesId, "webUrl": webUrl}).iloc[0]
    return ex.link_of(row.to_dict())


def test_rule_1_a_doi_in_the_id_or_series_id_links_to_doi_org():
    assert link("doi:10.5063/F1ABC") == ("https://doi.org/10.5063/F1ABC", "doi")
    assert link("sha256:x", seriesId="doi:10.5063/F1ABC", webUrl=["https://obis.org/dataset/1"]) == \
        ("https://doi.org/10.5063/F1ABC", "doi")
    assert cg.main_doi("10.24431_rw1k59m_20210915T201228Z", None) == "10.24431/rw1k59m"


def test_rule_2_a_tdar_doi_written_with_a_colon_is_fixed_for_the_link_only():
    tdar_id = "doi:10.6067:XCV80V8FSZ_meta$v=1475610000352"
    assert sl.tdar_doi(tdar_id, "TDAR") == "10.6067/XCV80V8FSZ"
    assert link(tdar_id, datasource="TDAR") == ("https://doi.org/10.6067/XCV80V8FSZ", "doi")
    assert sl.tdar_doi(tdar_id, "KNB") == ""                     # only tDAR records
    assert sl.tdar_doi("doi:10.6067/XCV80V8FSZ", "TDAR") == ""   # nothing to fix
    # The copy groups never see it: the id has no DOI for the DOI rule.
    assert prepared({"record_id": tdar_id, "datasource": "TDAR"}).iloc[0]["dois"] == []


def test_rule_3_a_page_at_the_source_is_used_exactly_as_stored():
    assert link("sha256:o", "OBIS", seriesId="https://obis.org/dataset/9d629feb") == \
        ("https://obis.org/dataset/9d629feb", "url")
    # The repository's own page beats a file and a page elsewhere; http stays http.
    assert link("scimeta_575.xml", "ORNLDAAC", webUrl=["http://daac.ornl.gov/mercury_harvest/575.xml",
                                                       "http://example.org/about",
                                                       "http://daac.ornl.gov/cgi-bin/dsviewer.pl?ds_id=575"]) == \
        ("http://daac.ornl.gov/cgi-bin/dsviewer.pl?ds_id=575", "url")
    # Another site's page when there is no own one; a site home page is never picked.
    assert link("x1", "USGS_SDC", webUrl=["http://sagemap.wr.usgs.gov", "http://dx.doi.org/10.5067/MODIS/MOD13A1.006"]) == \
        ("http://dx.doi.org/10.5067/MODIS/MOD13A1.006", "url")


def test_rule_4_a_metadata_file_a_service_or_nothing_gives_the_dataone_page():
    pasta = "https://pasta.lternet.edu/package/metadata/eml/edi/1014/1"
    assert link(pasta, "EDI") == ("https://search.dataone.org/view/" + quote(pasta, safe=""), "dataone_page")
    assert link("sha256:i", "ISRIC", seriesId="https://data.isric.org/geonetwork/srv/api/records/324bd0cd")[1] == \
        "dataone_page"
    assert link("farshid25.17.2") == ("https://search.dataone.org/view/farshid25.17.2", "dataone_page")
    assert link("a/b:c")[0] == "https://search.dataone.org/view/a%2Fb%3Ac"
    assert link("x2", "USGS_SDC", webUrl=["http://www.itis.gov"])[1] == "dataone_page"   # a home page only


def test_a_doi_only_in_web_url_never_joins_copy_groups():
    records = prepared({"record_id": "x:1", "webUrl": ["https://doi.org/10.5066/F7RR1WDJ"]},
                       {"record_id": "x:2", "webUrl": ["https://doi.org/10.5066/F7RR1WDJ"]})
    assert list(records["dois"]) == [[], []] and list(records["doi"]) == ["", ""]
    assert group_sets(cg.assign_groups(records)) == {frozenset({"x:1"}), frozenset({"x:2"})}


def test_placeholder_only_licences_count_as_no_licence():
    columns = ex.licence_columns([("licenseName", "copyright"), ("licenseDescription", "Unrestricted")])
    assert columns["licences"] == [] and columns["licence_class"] == "none"
    assert columns["licences_harvested"] == [{"field": "licenseName", "value": "copyright"},
                                             {"field": "licenseDescription", "value": "Unrestricted"}]


def test_a_real_licence_drops_the_placeholders_from_the_shown_licences():
    columns = ex.licence_columns([("licenseName", "copyright"),
                                  ("licenseUrl", "https://creativecommons.org/licenses/by/4.0/")])
    assert columns["licence_class"] == "CC BY 4.0"
    assert columns["licences"] == [{"name": None, "uri": "https://creativecommons.org/licenses/by/4.0/"}]



def test_a_licence_given_as_name_and_as_url_is_kept_once():
    """The same value in licenseName and licenseUrl is one licence: as uri when it is a web link,
    else as name; licences_harvested keeps both."""
    link = "https://creativecommons.org/licenses/by/4.0/legalcode"
    columns = ex.licence_columns([("licenseName", link), ("licenseUrl", link)])
    assert columns["licences"] == [{"name": None, "uri": link}]
    assert columns["licences_harvested"] == [{"field": "licenseName", "value": link},
                                             {"field": "licenseUrl", "value": link}]
    text = "This work is licensed under a  Creative Commons Attribution (CC-BY) 4.0 License"
    assert ex.licence_columns([("licenseName", text), ("licenseUrl", text)])["licences"] == [
        {"name": text, "uri": None}]


def test_only_values_given_both_ways_are_kept_once():
    """Different values, a value repeated only as a name, and values that differ by a space are
    all kept as they are, in their order."""
    shown = [("licenseName", "CC BY 4.0"), ("licenseUrl", "https://creativecommons.org/licenses/by/4.0/"),
             ("licenseDescription", "CC BY 4.0"), ("licenseName", "CC0 "), ("licenseUrl", "CC0")]
    assert ex.licence_entries(shown) == [
        {"name": "CC BY 4.0", "uri": None}, {"name": None, "uri": "https://creativecommons.org/licenses/by/4.0/"},
        {"name": "CC BY 4.0", "uri": None}, {"name": "CC0 ", "uri": None}, {"name": None, "uri": "CC0"}]
    # A value given both ways is written once, at its first place, even when it also repeats.
    both = [("licenseUrl", "https://x.org/l"), ("licenseName", "Other"), ("licenseName", "https://x.org/l"),
            ("eml/dataset/licensed/url", "https://x.org/l")]
    assert ex.licence_entries(both) == [{"name": None, "uri": "https://x.org/l"}, {"name": "Other", "uri": None}]
    assert ex.licence_entries([]) == []


def test_restricted_access_is_our_reading_and_never_set_on_an_unsure_record():
    restricted = ex.licence_columns([("licenseDescription", "Data are available on request from the authors.")])
    assert restricted["access_restricted"] and restricted["access_restricted_source"] == "our_reading"
    unsure = ex.licence_columns([("licenseDescription", "Similar to CC BY 4.0; available on request.")])
    assert unsure["licence_class"] == "unsure" and not unsure["access_restricted"]
    assert unsure["access_restricted_source"] == ""


def test_licence_values_map_as_the_licence_check_mapped_them():
    assert lic.map_value("CC-BY: Creative Commons Attribution 3.0 Unported") == ("CC BY 3.0", "V5 names one licence")
    assert lic.map_value("https://spdx.org/licenses/CC-BY-4.0")[0] == "CC BY 4.0"
    assert lic.map_value("otherRestrictions")[0] == "placeholder"
    assert lic.map_value("Creative Commons Attribution")[0] == "unsure"


# --- Location -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def shape():
    """BC's outline, as the export reads it (bc_boundary_gbif.wkt in the front end's geo folder)."""
    from bc_filter_rules import load_bc_shape
    return load_bc_shape(str(BC_BOUNDARY))


def test_several_boxes_list_only_those_touching_bc_and_summarise_the_rest(shape):
    in_bc = {"w": -123.5, "e": -123.0, "s": 49.0, "n": 49.5}
    point_in_bc = {"w": -122.75, "e": -122.75, "s": 53.92, "n": 53.92}
    away = [{"w": -150.0, "e": -149.0, "s": 60.0, "n": 61.0}, {"w": -120.0, "e": -119.0, "s": 34.0, "n": 35.0}]
    geo = {"boxes": [in_bc, point_in_bc, *away, dict(in_bc)], "unreadable_boxes": 1}
    columns = ex.location_columns(geo, "KNB", [], shape, {("KNB", -123.5, -123.0, 49.0, 49.5): 7})
    assert columns["boxes"] == [in_bc] and columns["points"] == [{"lat": 53.92, "lon": -122.75}]
    assert columns["boxes_total"] == 4 and columns["boxes_not_listed"] == 2 and columns["boxes_unreadable"] == 1
    assert columns["boxes_not_listed_extent"] == {"w": -150.0, "e": -119.0, "s": 34.0, "n": 61.0}
    assert columns["box_shared_by"] == [7] and columns["location_type"] == "box" and columns["mappable"]


def test_one_box_is_listed_wherever_it_is_and_none_touching_bc_lists_nothing(shape):
    away = {"w": -150.0, "e": -149.0, "s": 60.0, "n": 61.0}
    one = ex.location_columns({"boxes": [away]}, "KNB", [], shape, {})
    assert one["boxes"] == [away] and one["boxes_not_listed"] == 0 and one["boxes_not_listed_extent"] is None
    several = ex.location_columns({"boxes": [away, {"w": 10.0, "e": 11.0, "s": 0.0, "n": 1.0}]}, "KNB", [], shape, {})
    assert several["boxes"] == [] and several["points"] == [] and several["boxes_not_listed"] == 2
    assert several["location_type"] == "none" and not several["mappable"]


# --- The real output, when it is on this machine ----------------------------------------------

OUT = Path(ex.OUT)
OUT_COPIES = Path(ex.OUT_COPIES)


@pytest.mark.skipif(not (OUT.exists() and OUT_COPIES.exists()), reason="the DataONE export is not on this machine")
def test_the_real_export_has_the_lunaris_columns_and_no_record_twice():
    table = pd.read_parquet(OUT)
    copies = pd.read_parquet(OUT_COPIES)
    lunaris_columns = [field.name for field in ex.lunaris_export.SCHEMA]
    assert list(table.columns[:len(lunaris_columns)]) == lunaris_columns
    assert table["id"].is_unique and copies["dataone_id"].is_unique
    other = {copy["id"] for copies_of in table["other_copies"] for copy in copies_of}
    assert not other & set(table["id"]) and not set(copies["dataone_id"]) & (set(table["id"]) | other)
    assert (table["copy_count"] == table["other_copies"].map(len) + 1).all()
    assert set(table["frontend_group"]) <= {"bc_data", "pending"} and (table["catalogue"] == "DataONE").all()
    assert set(copies["matched_by"]) <= {"doi", "uuid", "title_abstract"}
    assert not ((table["licence_class"] == "unsure") & table["access_restricted"]).any()
