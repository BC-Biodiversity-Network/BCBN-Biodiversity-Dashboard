"""What it checks: Every CSV download has the right columns, rows, GBIF links
  and notes, and reads correctly in other tools such as R.
Tests: backend/api/export.py and gbif_links.py via GET /api/export/datasets,
  /api/export/ranks/{rank} and /api/export/hexes/{cell};
  frontend/src/gbifLinks.js, run with node
Test data: conftest.py (a tiny copy of the API's data files in a temporary
  folder).
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_export.py

Tests for the CSV downloads (api/export.py and api/gbif_links.py):
GET /api/export/datasets, /api/export/ranks/{rank} and
/api/export/hexes/{cell}. The client and the test data are in conftest.py:
the Datasets list shows salmon (2022), eagle-nests (2020) and forest-plots
(no date) by default; kingdom Animalia holds AAAA (the robin, 5 records)
and CCCC (1 record), Plantae BBBB (3, old key OLD1 merged into it) and DDDD
(1); hexagon A (872800b30ffffff) holds AAAA and CCCC, hexagon B
(8728c9b40ffffff) BBBB and DDDD."""

import csv
import io
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import h3
import pandas
import pytest
from fastapi.testclient import TestClient

import api.cells
import api.ranks
from api.export import (BOM, DATASET_COLUMNS, FEDERAL_COLUMNS, LIST_SEPARATOR, copy_text, datasets_source_line,
                        download_date, export_date, federal_cells, file_name, joined_values, km2_text, one_line,
                        published_value)
from api.gbif_links import gbif_cell_search_url, to_fixed
from api.main import create_app
from api.settings import Settings
from conftest import BCSEE_WITH_NO_STATUS_SQL, DATASETS_INFO, DATASETS_SQL, write_test_data
from frontend_node import NODE_READY, front_end_module, run_node

CELL_A = "872800b30ffffff"
CELL_B = "8728c9b40ffffff"
ANIMALIA = {"kingdom": "Animalia"}

# The front end's own example (frontend/tests/gbifLinks.test.js): the robin,
# key 59PMB, in hexagon 8728d1aacffffff, for 2000 to 2020. This is the link
# gbifCellSearchUrl in frontend/src/gbifLinks.js gives for it, made by
# running that file with node on 2026-11-09.
ROBIN_CELL = "8728d1aacffffff"
ROBIN_LINK = (
    "https://www.gbif.org/occurrence/search?checklistKey=7ddf754f-d193-4cc9-b351-99906754a03b"
    "&taxonKey=59PMB&geometry=POLYGON%28%28-123.346457+48.419051%2C-123.338215+48.429769%2C"
    "-123.348150+48.438713%2C-123.366327+48.436938%2C-123.374565+48.426220%2C-123.364631+48.417276%2C"
    "-123.346457+48.419051%29%29&occurrenceStatus=PRESENT&year=2000%2C2020")

# The byte order mark as it starts every file: three bytes in UTF-8.
BOM_BYTES = b"\xef\xbb\xbf"

# A dataset title with every awkward thing a value can hold: commas, quote
# marks, a line break and accented letters (what the BOM is for). The test
# data's eagle-nests title is replaced by it, as SQL.
TRICKY_TITLE = 'Bald Eagle, "nest" survey à l\'île\nsecond line, with a comma (été)'
TRICKY_SQL = ("'Bald Eagle, \"nest\" survey à l''île' || chr(10) || "
              "'second line, with a comma (été)'")

# A made-up record's own metadata with every awkward thing (commas, quote
# marks, CR LF and LF line breaks, accents, ";" inside a value, HTML), and an
# abstract longer than Excel's 32,767-character cell, which must come back
# whole: nothing is ever shortened.
TRICKY_ABSTRACT = ('Nests, "active" and old,\r\non the coast; Haida Gwaii (été)\nsecond paragraph. '
                   + "x" * 40000 + " end.")
TRICKY_SUBJECTS = ['Birds, "raptors"', "Ospreys; eagles", "Pygargue à tête blanche", "<b>Raptors</b>"]


def sql_text(text):
    """Return text as a DuckDB string expression: quote marks doubled and
    each line break written with chr(), so the test data holds it exactly."""
    parts = []
    for piece in text.replace("\r\n", "\0crlf\0").replace("\n", "\0lf\0").split("\0"):
        if piece == "crlf":
            parts.append("chr(13) || chr(10)")
        elif piece == "lf":
            parts.append("chr(10)")
        else:
            parts.append("'" + piece.replace("'", "''") + "'")
    return " || ".join(parts)


def sql_list(values):
    """Return a list of texts as a DuckDB list expression."""
    return "[" + ", ".join(sql_text(value) for value in values) + "]"


def tricky_datasets_sql():
    """Return the test datasets with the eagle-nests record's title,
    abstract and subjects made awkward (see TRICKY_TITLE, TRICKY_ABSTRACT
    and TRICKY_SUBJECTS)."""
    sql = DATASETS_SQL.replace("'Bald Eagle nest survey'", TRICKY_SQL)
    replacements = [
        ("'Nest locations of Haliaeetus leucocephalus on the coast.', ['Birds', 'Raptors']",
         f"{sql_text(TRICKY_ABSTRACT)}, {sql_list(TRICKY_SUBJECTS)}"),
    ]
    for old, new in replacements:
        assert sql.count(old) == 1, old
        sql = sql.replace(old, new)
    return sql


def download(client, path, **params):
    """Ask for a download and return (response, header lines, column names,
    rows as dicts), checking it worked, is a CSV attachment and starts with
    one byte order mark, then the first header line in quotes. The header
    lines are returned as their text, quotes taken off (see read_back)."""
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"].startswith('attachment; filename="bcbn_')
    assert response.content.startswith(BOM_BYTES + b'"# BCBN ')
    header, columns, rows = read_back(response.content.decode("utf-8-sig"))
    return response, header, columns, rows


def read_back(text):
    """Read a downloaded file (its text, BOM taken off) with the csv module,
    as a spreadsheet does: the first 4 rows must each be one field starting
    with "# " (the header lines), the fifth the column names. Returns (the
    4 header lines' text, the column names, the rows as dicts)."""
    rows = list(csv.reader(io.StringIO(text, newline="")))
    header = rows[:4]
    assert [len(row) for row in header] == [1, 1, 1, 1], header
    assert all(row[0].startswith("# ") for row in header)
    columns = rows[4]
    assert not columns[0].startswith("#")
    return [row[0] for row in header], columns, [dict(zip(columns, row)) for row in rows[5:]]


def keys(rows):
    """The specieskey of each species row, in order."""
    return [row["specieskey"] for row in rows]


# --- The file ---------------------------------------------------------------------


def test_exactly_four_header_lines_then_the_columns(client):
    for path, params in (("/api/export/datasets", {}), ("/api/export/ranks/kingdom", ANIMALIA),
                         (f"/api/export/hexes/{CELL_A}", {})):
        response, header, columns, _ = download(client, path, **params)
        assert all(line.startswith("# ") for line in header)
        assert header[3] == "# To read in R: read.csv(file, skip = 4)"
        # Each header line is one line of the file, in double quotes, and
        # the fifth line is the column names, not a fifth "#" line.
        lines = response.content.decode("utf-8-sig").split("\r\n")
        assert all(line.startswith('"# ') and line.endswith('"') for line in lines[:4])
        assert not lines[4].startswith(('#', '"#'))
        assert columns[0] in ("title", "specieskey")


def test_the_datasets_file(client):
    response, header, columns, rows = download(client, "/api/export/datasets", q="eagle")
    assert header[0] == f"# BCBN Datasets search results, exported {export_date()}"
    assert header[1] == '# Search: words "eagle"; BC data only; sorted by relevance'
    assert header[2] == ("# Source: Lunaris dataset records from our harvest of 2026-10-20 (HTML tags "
                         "removed from titles and abstracts, extra spaces from titles, abstracts and subjects; "
                         "one description per record) and DataONE dataset records from our harvest of 2026-11-18 "
                         "(BCBN removed formatting marks and repaired garbled characters; the original text is "
                         "kept in our data); harvested_via says which; catalogue is the repository; licence: "
                         "from the record, or for Lunaris "
                         "records from the original catalogue where the record has none or was wrong, checked "
                         "against each original catalogue by BCBN in November 2026 (HTML tags removed); each row "
                         "links to the original catalogue, or for a DataONE record with no other page to its "
                         "DataONE page; published: the record's publication date, or for a DataONE record without "
                         'one "added to DataONE" and the day it was added to DataONE, which is not a publication '
                         "date; also_listed_in: the dataset's other copies, each as repository (via catalogue): "
                         'link, joined with " | "')
    assert "rights" not in header[2]
    assert len(header) == 4
    assert columns == ["title", "abstract", "subjects", "creators", "published", "catalogue", "doi", "link",
                       "licence", "harvested_via", "also_listed_in"]
    assert rows[0] == {"title": "Bald Eagle nest survey",
                       "abstract": "Nest locations of Haliaeetus leucocephalus on the coast.",
                       "subjects": "Birds | Raptors",
                       "creators": "SBOT Requests;  Blackburn, Ian ; SBOT Requests",
                       "published": "2020-05-01", "catalogue": "BC Data Catalogue",
                       "doi": "",
                       "link": "https://catalogue.data.gov.bc.ca/dataset/eagle-nests",
                       "licence": "Open Government Licence - British Columbia "
                                  "(https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc)",
                       "harvested_via": "Lunaris",
                       "also_listed_in": "Open Government Portal (Government of Canada) (via Lunaris): "
                                         "https://open.canada.ca/data/en/dataset/eagle-copy"}
    salmon = next(row for row in rows if row["title"].startswith("Salmon"))
    assert (salmon["doi"], salmon["link"], salmon["subjects"]) == ("10.1/salmon", "https://doi.org/10.1/salmon", "")
    plots = next(row for row in rows if row["title"] == "Forest plots")
    assert (plots["published"], plots["creators"], plots["doi"], plots["licence"]) == ("", "", "", "")
    assert response.headers["content-disposition"] == (
        f'attachment; filename="bcbn_datasets_eagle_{export_date()}.csv"')


def test_the_harvest_dates_come_from_datasets_info():
    """Header line 3 names each catalogue's harvest date as datasets_info.json
    gives it (written by build_api_datasets.py from the harvest folders), so
    no date is written into the API's code."""
    info = {"Lunaris": {"harvest_date": "2027-01-02"}, "DataONE": {"harvest_date": "2027-03-04"}}
    line = datasets_source_line(info)
    assert "Lunaris dataset records from our harvest of 2027-01-02 " in line
    assert "DataONE dataset records from our harvest of 2027-03-04 " in line
    assert "BCBN removed formatting marks and repaired garbled characters" in line
    assert datasets_source_line(DATASETS_INFO["catalogues"]).count("2026-") == 2


def test_dataone_rows_have_their_catalogue_repository_and_links(client):
    """A DataONE row says DataONE in harvested_via and its repository in catalogue; its link is its DOI, its source page, or its
    DataONE page (the link column holds any web link, the doi column only a DOI); no date when it has none,
    even with added_to_dataone; its own licence (the source check never covers it)."""
    _, _, _, rows = download(client, "/api/export/datasets", frontend_group="pending", sort="title")
    by_title = {row["title"]: row for row in rows}
    willow = by_title["Willow leaf traits"]
    assert (willow["harvested_via"], willow["catalogue"], willow["doi"], willow["published"]) == (
        "DataONE", "Dryad Digital Repository", "10.5061/dryad.willow", "added to DataONE 2021-03-02")
    assert "source_name" not in willow
    assert willow["licence"] == "CC0 1.0 Universal (CC0 1.0) Public Domain Dedication"
    stream = by_title["Stream invertebrates of the Fraser basin"]
    assert stream["link"].startswith("https://search.dataone.org/view/https%3A%2F%2Fpasta") and stream["doi"] == ""
    assert by_title["Kelp canopy surveys in Barkley Sound"]["link"] == "http://lod.bco-dmo.org/id/dataset/1"
    golden = by_title["Golden eagle tracking worldwide"]
    assert (golden["harvested_via"], golden["catalogue"]) == ("Lunaris", "Dryad")



def test_published_says_added_to_dataone_only_for_a_record_without_a_publication_date():
    """The words come first, so the cell is never read as a date; a published date is never replaced."""
    assert published_value("", "2021-03-02") == "added to DataONE 2021-03-02"
    assert published_value("2019-05-01", "2021-03-02") == "2019-05-01"
    assert published_value("2019", "") == "2019" and published_value("", "") == ""
    assert published_value(None, None) is None


def test_also_listed_in_gives_the_other_copies_as_the_page_does(client):
    """Each copy as repository (via catalogue): link, Lunaris and DataONE copies alike, several joined
    with " | "; empty for a dataset with none."""
    _, _, _, rows = download(client, "/api/export/datasets", frontend_group=["bc_data", "pending"], sort="title")
    by_title = {row["title"]: row for row in rows}
    assert by_title["Salmon counts in Hakai Pass"]["also_listed_in"] == (
        "Borealis (via DataONE): https://search.dataone.org/view/sha256%3Asalmon-copy")
    assert by_title["Kelp canopy surveys in Barkley Sound"]["also_listed_in"] == (
        "Biological and Chemical Oceanography Data Management Office (BCO-DMO) (via DataONE): "
        "https://search.dataone.org/view/lod%3Akelp-old")
    assert by_title["Forest plots"]["also_listed_in"] == ""
    two = [{"source_name": "Dryad", "catalogue": "Lunaris", "link": "https://doi.org/10.5061/x"},
           {"source_name": "Dryad", "catalogue": "DataONE", "link": "", "link_type": "dataone_page"}]
    assert " | ".join(copy_text(copy) for copy in two) == "Dryad (via Lunaris): https://doi.org/10.5061/x | Dryad (via DataONE)"


def test_the_rank_file(client):
    response, header, columns, rows = download(client, "/api/export/ranks/phylum", kingdom="Animalia",
                                               phylum="Chordata", year_from=2019, year_to=2020)
    assert header[0] == f"# BCBN species list for phylum Chordata, exported {export_date()}"
    assert header[1] == ("# List: species of phylum Chordata (kingdom Animalia > phylum Chordata); "
                         "records from 2019 to 2020; sorted by most records first; records: GBIF records "
                         "counted by BCBN from the GBIF download of 2026-10-04, in BC, for this list's years")
    assert header[2] == ("# Source: GBIF occurrence download https://doi.org/10.15468/dl.test; names: "
                         "Catalogue of Life COL26.6 XR (ChecklistBank 315557); English names and BC "
                         "status: BC Species and Ecosystems Explorer (BCSEE), provincial export of "
                         "2026-05-05, accessed 2026-09-26; cosewic and sara: federal statuses (COSEWIC and "
                         "SARA) as recorded in BCSEE, export of 2026-05-05")
    assert columns == ["specieskey", "scientific_name", "english_name", "bcsee_status", "cosewic", "sara",
                       "records"]
    # The robin's records in 2019 and 2020, as the rank card counts them:
    # 3 of its 5 (the other 2 have no year).
    assert rows == [{"specieskey": "AAAA", "scientific_name": "Turdus migratorius",
                     "english_name": "American Robin", "bcsee_status": "Yellow", "cosewic": "", "sara": "",
                     "records": "3"}]
    assert response.headers["content-disposition"] == (
        f'attachment; filename="bcbn_species_Chordata_2019-2020_{export_date()}.csv"')


def test_the_hexagon_file(client):
    response, header, columns, rows = download(client, f"/api/export/hexes/{CELL_A}")
    assert header[0] == f"# BCBN species list for hexagon {CELL_A}, exported {export_date()}"
    # The hexagon's own size, never its resolution number.
    size = km2_text(h3.cell_area(CELL_A, "km^2"))
    assert header[1] == (f"# List: species in H3 hexagon {CELL_A}, a hexagon of about {size}; "
                         "sorted by most records first; records: GBIF records counted by BCBN from the GBIF "
                         "download of 2026-10-04, for this list's area and years")
    assert size == "5.1 km²"
    assert "resolution" not in "".join(header)
    assert header[2].startswith("# Source: GBIF occurrence download https://doi.org/10.15468/dl.test;")
    assert columns == ["specieskey", "scientific_name", "english_name", "bcsee_status", "cosewic", "sara",
                       "records", "gbif_link"]
    assert keys(rows) == ["AAAA", "CCCC"]
    assert [row["records"] for row in rows] == ["5", "1"]
    # The card's name without its authorship, and empty values where the
    # species has no English name or shown status.
    assert rows[1]["scientific_name"] == "Bombus (Pyrobombus) vosnesenskii"
    assert (rows[1]["english_name"], rows[1]["bcsee_status"]) == ("", "")
    assert response.headers["content-disposition"] == (
        f'attachment; filename="bcbn_species_hexagon_{CELL_A}_{export_date()}.csv"')


def test_a_hexagon_file_for_a_rank_names_it(client):
    response, header, _, rows = download(client, f"/api/export/hexes/{CELL_A}", rank="genus", kingdom="Animalia",
                                         phylum="Arthropoda", **{"class": "Insecta", "order": "Hymenoptera"},
                                         family="Apidae", genus="Bombus", year_from=2021)
    assert keys(rows) == ["CCCC"]
    assert "; only genus Bombus (kingdom Animalia > phylum Arthropoda > class Insecta > order Hymenoptera " \
           "> family Apidae > genus Bombus); records from 2021 to 2021;" in header[1]
    assert response.headers["content-disposition"] == (
        f'attachment; filename="bcbn_species_hexagon_{CELL_A}_Bombus_2021-2021_{export_date()}.csv"')


# --- The federal status columns (cosewic, sara) -----------------------------------


def entry(level, common, scientific, cosewic=None, cosewic_date=None, schedule=None, sara_status=None,
          sara_date=None):
    """One BCSEE entry as the API reads it, with only the fields the
    federal columns use."""
    return {"classification_level": level, "is_species_level": level == "Species", "common_label": common,
            "scientific_label": scientific, "cosewic": cosewic, "cosewic_date": cosewic_date,
            "sara_schedule": schedule, "sara_status": sara_status, "sara_date": sara_date}


def test_the_federal_columns_come_right_after_bcsee_status():
    """cosewic and sara sit right after bcsee_status in every species file."""
    from api.export import AREA_COLUMNS, HEXAGON_COLUMNS, SPECIES_COLUMNS
    assert FEDERAL_COLUMNS == ["cosewic", "sara"]
    for columns in (SPECIES_COLUMNS, HEXAGON_COLUMNS, AREA_COLUMNS):
        at = columns.index("bcsee_status")
        assert columns[at + 1:at + 3] == FEDERAL_COLUMNS
    assert "cosewic" not in DATASET_COLUMNS and "sara" not in DATASET_COLUMNS


def test_the_species_own_entry_with_both_has_no_label():
    """The species itself, with COSEWIC and SARA: no label, just the
    values and years."""
    own = entry("Species", "Hotwater Physa", "Physella wrighti", "Endangered", "2008-04-01", "1", "Endangered",
                "2003-06-01")
    assert federal_cells([own], False) == ["Endangered (2008)", "Schedule 1: Endangered (2003)"]


def test_cosewic_only_leaves_sara_empty():
    """An entry with a COSEWIC value and no SARA schedule: an empty sara
    cell."""
    own = entry("Species", "Lake Chub", "Couesius plumbeus", "Data Deficient", "2018-11-01")
    assert federal_cells([own], False) == ["Data Deficient (2018)", None]


def test_schedule_3_with_no_status_is_written_without_one():
    """SARA Schedule 3 has no status in BCSEE: "Schedule 3 (year)"."""
    own = entry("Species", "Some Moth", "Mothus test", "Not at Risk", "2005-05-01", "3", None, "2005-01-01")
    assert federal_cells([own], False) == ["Not at Risk (2005)", "Schedule 3 (2005)"]


def test_a_combined_value_stays_whole_word_for_word():
    """A combined COSEWIC value is written as BCSEE has it, not split."""
    own = entry("Species", "Chinook Salmon", "Oncorhynchus tshawytscha",
                "Endangered / Threatened / Special Concern / Data Deficient / Not at Risk", "2020-11-01")
    assert federal_cells([own], False)[0] == \
        "Endangered / Threatened / Special Concern / Data Deficient / Not at Risk (2020)"


# Caribou as BCSEE has it (2026-05-05 export), in the card's order: the
# species with no federal value, then four populations.
CARIBOU = [
    entry("Species", "Caribou", "Rangifer tarandus"),
    entry("Population", "Caribou (Southern Mountain Population)", "Rangifer tarandus pop. 1", "Endangered",
          "2014-05-01", "1", "Threatened", "2003-06-01"),
    entry("Population", "Caribou (Boreal Population)", "Rangifer tarandus pop. 14", "Threatened", "2014-11-01",
          "1", "Threatened", "2003-06-01"),
    entry("Population", "Caribou (Central Mountain Population)", "Rangifer tarandus pop. 18", "Endangered",
          "2014-12-01"),
    entry("Population", "Caribou (Northern Mountain Population)", "Rangifer tarandus pop. 15", "Special Concern",
          "2014-05-01", "1", "Special Concern", "2005-01-01"),
]


def test_several_entries_are_labelled_and_kept_in_the_cards_order():
    """Several entries: each part named by its English name without the
    species' own name, in the card's order, joined with "; "; entries with
    no value left out of that cell."""
    assert federal_cells(CARIBOU, False) == [
        "Southern Mountain Population: Endangered (2014); Boreal Population: Threatened (2014); "
        "Central Mountain Population: Endangered (2014); Northern Mountain Population: Special Concern (2014)",
        "Southern Mountain Population: Schedule 1: Threatened (2003); Boreal Population: Schedule 1: "
        "Threatened (2003); Northern Mountain Population: Schedule 1: Special Concern (2005)",
    ]


def test_the_own_entry_comes_first_unlabelled_among_labelled_parts():
    """The species' own value has no label, its parts do; a name after
    ", " or " - " is cut the same way as one in brackets."""
    entries = [
        entry("Species", "Painted Turtle", "Chrysemys picta", "Threatened / Special Concern", "2016-05-01"),
        entry("Population", "Painted Turtle - Pacific Coast Population", "Chrysemys picta pop. 1", "Threatened",
              "2016-05-01", "1", "Threatened", "2021-01-01"),
        entry("Subspecies", "Painted Turtle, test subspecies", "Chrysemys picta test", "Special Concern",
              "2016-05-01"),
    ]
    assert federal_cells(entries, False) == [
        "Threatened / Special Concern (2016); Pacific Coast Population: Threatened (2016); "
        "test subspecies: Special Concern (2016)",
        "Pacific Coast Population: Schedule 1: Threatened (2021)",
    ]


def test_no_federal_value_gives_two_empty_cells():
    """A species whose entries have no federal value, or no entries at all,
    gets two empty cells."""
    assert federal_cells([entry("Species", "Caribou", "Rangifer tarandus")], False) == [None, None]
    assert federal_cells([], False) == [None, None]
    assert federal_cells(None, False) == [None, None]


def test_labels_fall_back_to_the_whole_name_then_the_scientific_name():
    """A part whose English name does not start with the species' own (a
    BCSEE typo, or another name) keeps its whole English name; a part with
    no English name gets its scientific name; two parts left with the same
    label each get their scientific name added."""
    entries = [
        entry("Species", "Sockeye Salmon", "Oncorhynchus nerka"),
        entry("Population", "Sockeye Samon - Coquitlam-ES Population", "Oncorhynchus nerka pop. 33",
              "Special Concern", "2021-12-01"),
        entry("Population", "", "Oncorhynchus nerka pop. 99", "Endangered", "2021-12-01"),
        entry("Population", "Sockeye Salmon - North Barriere-ES Population", "Oncorhynchus nerka pop. 19",
              "Threatened", "2017-11-01"),
        entry("Population", "Sockeye Salmon - North Barriere-ES Population", "Oncorhynchus nerka pop. 37",
              "Extinct", "2021-12-01"),
    ]
    assert federal_cells(entries, False)[0] == (
        "Sockeye Samon - Coquitlam-ES Population: Special Concern (2021); "
        "Oncorhynchus nerka pop. 99: Endangered (2021); "
        "North Barriere-ES Population (Oncorhynchus nerka pop. 19): Threatened (2017); "
        "North Barriere-ES Population (Oncorhynchus nerka pop. 37): Extinct (2021)")


def test_separate_bcsee_species_are_all_labelled_with_their_whole_names():
    """When BCSEE lists the card's species separately, no entry is the
    species itself, as on the card, so each has its whole English name;
    so does a species with only parts in BCSEE."""
    separate = [entry("Species", "Tadpole Physa", "Physa gyrina"),
                entry("Species", "Hotwater Physa", "Physella wrighti", "Endangered", "2008-04-01", "1",
                      "Endangered", "2003-06-01")]
    assert federal_cells(separate, True) == ["Hotwater Physa: Endangered (2008)",
                                             "Hotwater Physa: Schedule 1: Endangered (2003)"]
    parts_only = [entry("Variety", "Howell's triteleia", "Triteleia grandiflora var. howellii", "Endangered",
                        "2003-05-01")]
    assert federal_cells(parts_only, False) == ["Howell's triteleia: Endangered (2003)", None]


def test_a_part_with_no_date_has_no_year():
    """No date, no "(year)"; a date in another shape is written as it is,
    as the card does."""
    own = entry("Species", "Some Moth", "Mothus test", "Endangered", None, "1", "Endangered", "June 2003")
    assert federal_cells([own], False) == ["Endangered", "Schedule 1: Endangered (June 2003)"]


# The test BCSEE file with federal values: the robin (AAAA) with both, a
# subspecies of it with a combined COSEWIC value only, and CCCC on SARA
# Schedule 3 with no status. BBBB has no BCSEE row at all.
FEDERAL_BCSEE_SQL = f"""
    SELECT * REPLACE (list_transform(entries, e -> struct_insert(e,
        classification_level := CASE WHEN e.is_species_level THEN 'Species' ELSE 'Subspecies' END,
        cosewic := CASE e.element_codes[1] WHEN 'ABPBJ20170' THEN 'Endangered'
                                           WHEN 'ABPBJ2017X' THEN 'Endangered / Threatened'
                                           WHEN 'IIHYM24000' THEN 'Not at Risk' END,
        cosewic_date := CASE WHEN e.element_codes[1] <> 'XXXXX00000' THEN '2014-05-01' END,
        sara_schedule := CASE e.element_codes[1] WHEN 'ABPBJ20170' THEN '1'
                                                 WHEN 'IIHYM24000' THEN '3' END,
        sara_status := CASE e.element_codes[1] WHEN 'ABPBJ20170' THEN 'Threatened' END::VARCHAR,
        sara_date := CASE e.element_codes[1] WHEN 'ABPBJ20170' THEN '2003-06-01'
                                             WHEN 'IIHYM24000' THEN '2005-01-01' END
    )) AS entries)
    FROM (SELECT * REPLACE (CASE WHEN gbif_species_key = 'AAAA' THEN list_append(entries,
            {{'status': 'Blue', 'scientific_label': 'Turdus migratorius caurinus',
              'name_source': 'BCSEE', 'common_label': 'American Robin, caurinus subspecies',
              'is_species_level': false, 'is_gbif_synonym': false, 'matched_species_keys': ['AAAA'],
              'element_codes': ['ABPBJ2017X']}}) ELSE entries END AS entries)
          FROM ({BCSEE_WITH_NO_STATUS_SQL}))
"""


def test_the_species_files_carry_the_federal_columns(tmp_path):
    """The rank, hexagon and area files fill cosewic and sara from the BCSEE
    file; a species with no BCSEE row has empty cells; header line 3 says
    they are federal statuses as recorded in BCSEE, with the export date."""
    write_test_data(tmp_path, bcsee_sql=FEDERAL_BCSEE_SQL)
    robin = {"cosewic": "Endangered (2014); caurinus subspecies: Endangered / Threatened (2014)",
             "sara": "Schedule 1: Threatened (2003)"}
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        _, header, _, rows = download(client, "/api/export/ranks/phylum", kingdom="Animalia", phylum="Chordata")
        assert header[2].endswith("; cosewic and sara: federal statuses (COSEWIC and SARA) as recorded in "
                                  "BCSEE, export of 2026-05-05")
        assert {column: rows[0][column] for column in FEDERAL_COLUMNS} == robin
        _, header, _, rows = download(client, f"/api/export/hexes/{CELL_A}")
        assert header[2].endswith("as recorded in BCSEE, export of 2026-05-05")
        by_key = {row["specieskey"]: row for row in rows}
        assert {column: by_key["AAAA"][column] for column in FEDERAL_COLUMNS} == robin
        assert (by_key["CCCC"]["cosewic"], by_key["CCCC"]["sara"]) == ("Not at Risk (2014)", "Schedule 3 (2005)")
        _, header, _, rows = download(client, f"/api/export/hexes/{CELL_B}")
        assert [(row["specieskey"], row["cosewic"], row["sara"]) for row in rows if row["specieskey"] == "BBBB"] \
            == [("BBBB", "", "")]
        _, header, _, rows = download(client, "/api/export/area", west=-131.0, south=39.5, east=-124.5,
                                     north=49.5, res=4)
        assert header[2].endswith("as recorded in BCSEE, export of 2026-05-05")
        assert {column: rows[0][column] for column in FEDERAL_COLUMNS} == robin


def test_the_doi_column_only_ever_holds_a_doi(client):
    _, _, _, rows = download(client, "/api/export/datasets", frontend_group=["bc_data", "pending"])
    by_title = {row["title"]: row for row in rows}
    assert by_title["Golden eagle tracking worldwide"]["doi"] == "10.5061/dryad.golden"
    # A record whose identifier is a web address has no DOI, even if it had
    # some other identifier.
    for title in ("Bald Eagle nest survey", "Forest plots", "Beagle Channel water chemistry"):
        assert by_title[title]["doi"] == ""


def tricky_download(tmp_path):
    """Return the bytes of the Datasets download (sorted by title, so the
    tricky title comes first) from test data whose eagle-nests title is
    TRICKY_TITLE."""
    settings = Settings(data_dir=write_test_data(tmp_path, datasets_sql=tricky_datasets_sql()),
                        sensitive_max_res=None)
    with TestClient(create_app(settings)) as client:
        return download(client, "/api/export/datasets", sort="title")[0].content


def test_a_value_with_commas_quotes_a_line_break_and_accents_round_trips(tmp_path):
    content = tricky_download(tmp_path)
    _, columns, rows = read_back(content.decode("utf-8-sig"))
    assert columns == DATASET_COLUMNS
    assert rows[0]["title"] == TRICKY_TITLE
    assert rows[0]["creators"] == "SBOT Requests;  Blackburn, Ian ; SBOT Requests"
    # Quoted, the quote marks inside written twice.
    assert ('"Bald Eagle, ""nest"" survey à l\'île\nsecond line, with a comma (été)"'
            in content.decode("utf-8"))


def test_every_file_starts_with_one_bom_before_the_four_header_lines(client):
    for path, params in (("/api/export/datasets", {}), ("/api/export/ranks/kingdom", ANIMALIA),
                         (f"/api/export/hexes/{CELL_A}", {})):
        content = client.get(path, params=params).content
        assert content.startswith(BOM_BYTES) and not content.startswith(BOM_BYTES * 2)
        # Read as UTF-8 with a BOM (as Excel does), the text starts with the
        # first quoted "# " line, and the BOM is nowhere else.
        text = content.decode("utf-8-sig")
        assert BOM not in text
        lines = text.split("\r\n")
        assert [line[:3] for line in lines[:4]] == ['"# '] * 4
        assert not lines[4].startswith(('#', '"#'))


# One download of every kind, each with rows, and header lines with commas
# (the export date, a hexagon's size, a box's edges) and, for the datasets,
# quote marks (the search words).
EVERY_EXPORT = [
    ("/api/export/datasets", {"q": "eagle"}),
    ("/api/export/ranks/kingdom", ANIMALIA),
    (f"/api/export/hexes/{CELL_A}", {}),
    ("/api/export/area", {"west": -131.0, "south": 39.5, "east": -124.5, "north": 49.5, "res": 4}),
]


@pytest.mark.parametrize("path, params", EVERY_EXPORT)
def test_each_header_line_is_one_quoted_field(client, path, params):
    """Read back with the csv module, as a spreadsheet does, each of the
    first 4 rows is one field starting with "# " (so Excel shows the line
    whole in column A, commas and all), and row 5 is the column names. On
    the line itself the field is in double quotes, any quote mark inside
    written twice."""
    content = client.get(path, params=params).content
    assert content.startswith(BOM_BYTES + b'"# BCBN ')
    text = content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text, newline="")))
    assert [len(row) for row in rows[:4]] == [1, 1, 1, 1]
    assert all(row[0].startswith("# ") for row in rows[:4])
    assert rows[3] == ["# To read in R: read.csv(file, skip = 4)"]
    assert rows[4][0] in ("title", "specieskey")
    # The text holds commas, and each line is the csv module's quoting of it.
    assert any("," in row[0] for row in rows[:4])
    lines = text.split("\r\n")
    for row, line in zip(rows[:4], lines[:4]):
        assert line == '"' + row[0].replace('"', '""') + '"'


@pytest.mark.parametrize("path, params", EVERY_EXPORT)
def test_pandas_skipping_four_lines_reads_the_same_table(client, path, params):
    """pandas.read_csv(file, skiprows=4) gives the column names and the rows
    the csv module reads after the 4 header lines, unchanged by the quoting
    of the header lines."""
    content = client.get(path, params=params).content
    _, columns, rows = read_back(content.decode("utf-8-sig"))
    frame = pandas.read_csv(io.BytesIO(content), skiprows=4, encoding="utf-8-sig", dtype=str,
                            keep_default_na=False)
    assert list(frame.columns) == columns
    assert frame.to_dict("records") == rows
    assert len(rows) > 0


def test_pandas_reads_the_file_skipping_four_lines(tmp_path):
    content = tricky_download(tmp_path)
    frame = pandas.read_csv(io.BytesIO(content), skiprows=4, keep_default_na=False)
    assert list(frame.columns) == DATASET_COLUMNS
    assert len(frame) == 3
    assert frame["title"][0] == TRICKY_TITLE


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="needs R (Rscript)")
def test_r_reads_the_file_with_skip_4(tmp_path):
    """Runs read.csv(file, skip = 4), as the file's last header line says,
    and checks the column names, the row count, and the tricky title letter
    by letter (R writes the code of each character, so nothing is lost on
    the way back)."""
    path = tmp_path / "datasets.csv"
    path.write_bytes(tricky_download(tmp_path))
    script = (f"d <- read.csv({json.dumps(str(path))}, skip = 4)\n"
              "cat(names(d), sep = ','); cat('\\n'); cat(nrow(d)); cat('\\n')\n"
              "cat(utf8ToInt(enc2utf8(d$title[1])), sep = ',')\n")
    output = subprocess.run(["Rscript", "-e", script], capture_output=True, text=True, check=True).stdout
    names, count, codes = output.splitlines()
    assert names == ",".join(DATASET_COLUMNS)
    assert count == "3"
    assert [int(code) for code in codes.split(",")] == [ord(letter) for letter in TRICKY_TITLE]


# "\u2028" is the line separator.
@pytest.mark.parametrize("words", ["eagle\nnests", "eagle\r\nnests", "eagle\rnests", "eagle\u2028nests"])
def test_a_query_with_a_line_break_stays_on_one_header_line(client, words):
    response, header, columns, _ = download(client, "/api/export/datasets", q=words)
    assert header[1].startswith('# Search: words "eagle nests";')
    assert columns[0] == "title"
    _, header, columns, _ = download(client, f"/api/export/hexes/{CELL_A}", q=words.replace("eagle", "robin"))
    assert 'names matching "robin nests"' in header[1]
    assert columns[0] == "specieskey"


def test_header_text_and_file_names_are_cleaned():
    # "\u2029" is the paragraph separator.
    assert one_line("a\n\nb\r\nc\u2029d  e ") == "a b c d e"
    assert file_name("datasets", ["Truite/saumon: été 2020!", None], "2026-11-09") == \
        "bcbn_datasets_Truite-saumon-ete-2020_2026-11-09.csv"
    assert file_name("datasets", ["海"], "2026-11-09") == "bcbn_datasets_2026-11-09.csv"


def test_the_export_date_is_the_date_in_vancouver():
    # 3 a.m. UTC on November 10 is still November 9 in Vancouver.
    assert export_date(datetime(2026, 11, 10, 3, 0, tzinfo=timezone.utc)) == "2026-11-09"
    assert export_date(datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc)) == "2026-11-10"


# --- The same rows as the lists -----------------------------------------------------


@pytest.mark.parametrize("params", [{}, {"q": "eagle"}, {"frontend_group": ["bc_data", "pending"]},
                                    {"frontend_group": "pending", "sort": "title"}, {"sort": "oldest"},
                                    {"year_from": 2020}, {"access": "restricted"}, {"mappable": True},
                                    {"species": "AAAA", "frontend_group": ["bc_data", "pending"]},
                                    {"organism": "salmon"}, {"catalogue": "catalogue.data.gov.bc.ca"}])
def test_the_datasets_file_holds_the_list_in_its_order(client, params):
    listed = client.get("/api/datasets", params={**params, "page_size": 100}).json()
    _, _, _, rows = download(client, "/api/export/datasets", **params)
    assert len(rows) == listed["total"]
    assert [row["title"] for row in rows] == [result["title"] for result in listed["results"]]


@pytest.mark.parametrize("params", [{}, {"q": "robin"}, {"status": "yellow"}, {"status": "none"},
                                    {"sort": "fewest_records"}, {"sort": "scientific"}, {"sort": "english"},
                                    {"year_from": 2021}])
def test_the_species_files_hold_the_lists_in_their_order(client, params):
    card = client.get("/api/ranks/kingdom", params={**ANIMALIA, **params}).json()
    _, _, _, rows = download(client, "/api/export/ranks/kingdom", **ANIMALIA, **params)
    assert len(rows) == card["matching"]
    assert keys(rows) == [member["specieskey"] for member in card["members"]]
    panel = client.get(f"/api/hexes/{CELL_A}", params=params).json()
    _, _, _, rows = download(client, f"/api/export/hexes/{CELL_A}", **params)
    assert len(rows) == panel["matching"]
    assert keys(rows) == [result["specieskey"] for result in panel["results"]]


@pytest.mark.parametrize("params", [{}, {"year_from": 2021}, {"year_from": 2019, "year_to": 2020},
                                    {"year_to": 2019}, {"q": "robin"}, {"sort": "fewest_records"}])
def test_the_records_column_is_the_lists_own_count(client, params):
    """Each species' records in a rank file and a hexagon file are the
    number its list gives it, for the same years, name filter and order."""
    card = client.get("/api/ranks/kingdom", params={**ANIMALIA, **params}).json()
    _, _, _, rows = download(client, "/api/export/ranks/kingdom", **ANIMALIA, **params)
    assert [(row["specieskey"], int(row["records"])) for row in rows] == \
        [(member["specieskey"], member["record_count"]) for member in card["members"]]
    for cell in (CELL_A, CELL_B):
        panel = client.get(f"/api/hexes/{cell}", params={**params, "limit": 200}).json()
        _, _, _, rows = download(client, f"/api/export/hexes/{cell}", **params)
        assert [(row["specieskey"], int(row["records"])) for row in rows] == \
            [(result["specieskey"], result["records"]) for result in panel["results"]]


def test_the_records_column_sits_after_bcsee_status_and_counts_merged_keys(client):
    """records comes after bcsee_status and the federal status columns
    (cosewic, sara) and before gbif_link; a species with an old key merged
    into it counts both, as the maps do (BBBB, with OLD1 merged into it, in
    hexagon B)."""
    _, _, columns, rows = download(client, f"/api/export/hexes/{CELL_B}")
    assert columns.index("records") == columns.index("bcsee_status") + 3 == columns.index("gbif_link") - 1
    panel = client.get(f"/api/hexes/{CELL_B}").json()
    willow = next(row for row in rows if row["specieskey"] == "BBBB")
    assert int(willow["records"]) == next(result["records"] for result in panel["results"]
                                          if result["specieskey"] == "BBBB")


def test_the_download_date_is_gbifs_utc_date():
    """The header names the GBIF download by the date of its UTC timestamp,
    as GBIF cites it and the species card shows it, even when it is still
    the day before in Vancouver."""
    assert download_date({"gbif_download": {"date": "2026-10-04T03:10:39Z"}}) == "2026-10-04"


def test_the_datasets_file_has_no_records_column(client):
    _, header, columns, _ = download(client, "/api/export/datasets")
    assert "records" not in columns
    assert "records:" not in "".join(header)


# What the tricky record's own metadata cells must read back as, exactly.
TRICKY_CELLS = {
    "title": TRICKY_TITLE,
    "abstract": TRICKY_ABSTRACT,
    "subjects": " | ".join(TRICKY_SUBJECTS),
    "creators": "SBOT Requests;  Blackburn, Ian ; SBOT Requests",
}


def test_the_datasets_file_has_exactly_the_11_columns_chosen(client):
    """Exactly title, abstract, subjects, creators, published, catalogue
    (the repository), doi and link (Lucia, 2026-11-10), licence (asked for
    at the steering committee on 2026-11-13), then harvested_via (Lunaris
    or DataONE) and also_listed_in (Lucia, 2026-11-30, at the end so the
    first 9 keep their names and places from before DataONE, and the first
    10 from before also_listed_in), and
    nothing else, so none of the record's other fields (publisher, places,
    boxes, points, the raw rights list, its id, the harvested text) and
    none of our own (class, organisms, looked-up places, checked access,
    added to DataONE) is a column."""
    _, header, columns, _ = download(client, "/api/export/datasets")
    assert columns == DATASET_COLUMNS == ["title", "abstract", "subjects", "creators", "published", "catalogue",
                                          "doi", "link", "licence", "harvested_via", "also_listed_in"]
    for left_out in ("source_name", "publisher", "places", "boxes", "points", "rights", "lunaris_id", "final_class",
                     "frontend_group", "organisms", "looked_up_places", "location_type", "mappable", "access",
                     "licences", "checked_licences", "copy_count", "title_harvested", "added_to_dataone",
                     "access_restricted", "text_repaired"):
        assert left_out not in columns
    assert len(header) == 4


def test_the_licence_column_follows_the_detail_pages_rule(client):
    """The record's own licence when it has one, even where the source
    check found one too (eagle-nests); the checked one only when the record
    has none (salmon, whose record has just an access right); empty when
    neither has one (forest-plots). Access rights are never written."""
    rows = {row["title"]: row["licence"] for row in download(client, "/api/export/datasets")[3]}
    assert rows["Bald Eagle nest survey"] == (
        "Open Government Licence - British Columbia "
        "(https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc)")
    salmon = next(licence for title, licence in rows.items() if title.startswith("Salmon"))
    assert salmon == "CC-BY 4.0 (https://creativecommons.org/licenses/by/4.0/)"
    assert rows["Forest plots"] == ""
    assert not any("info:eu-repo" in licence or "access" in licence.lower() for licence in rows.values())


def test_the_tricky_record_reads_back_unchanged_with_the_csv_module(tmp_path):
    """Every awkward cell of the made-up record (commas, quote marks, CR LF
    and LF line breaks, accents, ";" and HTML inside a value, a 40,000
    character abstract) comes back exactly, each in one cell, with the 4
    header lines before the column names."""
    content = tricky_download(tmp_path)
    header, columns, rows = read_back(content.decode("utf-8-sig"))
    assert len(header) == 4
    eagle = next(row for row in rows if row["title"] == TRICKY_TITLE)
    for column, expected in TRICKY_CELLS.items():
        assert eagle[column] == expected, column
    assert len(eagle["abstract"]) > 32767
    assert len(rows) == 3 and all(len(row) == len(columns) for row in rows)


def test_the_tricky_record_reads_back_unchanged_with_pandas(tmp_path):
    """pandas.read_csv(file, skiprows=4) gives the same cells, the line
    breaks inside the abstract included, and 3 rows."""
    content = tricky_download(tmp_path)
    frame = pandas.read_csv(io.BytesIO(content), skiprows=4, encoding="utf-8-sig", dtype=str,
                            keep_default_na=False)
    assert list(frame.columns) == DATASET_COLUMNS
    assert len(frame) == 3
    eagle = frame[frame["title"] == TRICKY_TITLE].iloc[0]
    for column, expected in TRICKY_CELLS.items():
        assert eagle[column] == expected, column
    assert "\r\n" in eagle["abstract"] and eagle["abstract"].count("\n") == 2


def test_lists_are_joined_so_they_can_be_split_again():
    """The subjects cell is joined with " | ". A value holding the whole
    separator has it written " / " (one DataONE subject does), so the cell
    can still be split back; a "|" with no spaces (ORNL DAAC's "A|B|C")
    stays as it is, since splitting on " | " leaves it alone."""
    assert LIST_SEPARATOR == " | "
    assert joined_values(["a, b", "c; d"]) == "a, b | c; d"
    assert joined_values([]) is None and joined_values(None) is None
    assert joined_values(["intertidal zone | flore côtière", "x"]) == "intertidal zone / flore côtière | x"
    assert joined_values(["ALBEDO|AVHRR", "y"]).split(LIST_SEPARATOR) == ["ALBEDO|AVHRR", "y"]



def test_filters_and_sort_change_the_rows(client):
    assert keys(download(client, "/api/export/ranks/kingdom", **ANIMALIA, sort="fewest_records")[3]) == \
        ["CCCC", "AAAA"]
    assert keys(download(client, "/api/export/ranks/kingdom", **ANIMALIA, status="none")[3]) == ["CCCC"]
    assert keys(download(client, f"/api/export/hexes/{CELL_A}", q="robin")[3]) == ["AAAA"]
    assert keys(download(client, f"/api/export/hexes/{CELL_A}", year_from=2021)[3]) == ["CCCC"]
    titles = [row["title"] for row in download(client, "/api/export/datasets", sort="title")[3]]
    assert titles == ["Bald Eagle nest survey", "Forest plots", "Salmon counts in Hakai Pass"]


def test_paging_parameters_do_not_cut_the_download(client):
    assert len(download(client, "/api/export/datasets", page=2, page_size=1)[3]) == 3
    assert len(download(client, "/api/export/ranks/kingdom", **ANIMALIA, offset=1, limit=1)[3]) == 2
    assert len(download(client, f"/api/export/hexes/{CELL_A}", offset=1, limit=1)[3]) == 2


def test_hidden_species_never_appear(client, monkeypatch):
    """A stand-in rule hides the robin everywhere (sensitive.py hides
    nothing for now): it is left out of both species files, as of the
    lists."""
    def stand_in_rule(settings, res):
        """Hide AAAA in every list."""
        return frozenset({"AAAA"})

    monkeypatch.setattr(api.cells, "hidden_species", stand_in_rule)
    monkeypatch.setattr(api.ranks, "hidden_species", stand_in_rule)
    for path, params in (("/api/export/ranks/kingdom", ANIMALIA), (f"/api/export/hexes/{CELL_A}", {})):
        response, _, _, rows = download(client, path, **params)
        assert keys(rows) == ["CCCC"]
        assert "AAAA" not in response.content.decode("utf-8")
        assert "Turdus" not in response.content.decode("utf-8")
    # A rank whose only species is hidden is not found, as for its card.
    assert client.get("/api/export/ranks/phylum", params={**ANIMALIA, "phylum": "Chordata"}).status_code == 404


# --- Bad requests ---------------------------------------------------------------------


@pytest.mark.parametrize("list_path, export_path, params", [
    ("/api/datasets", "/api/export/datasets", {"q": "a"}),
    ("/api/datasets", "/api/export/datasets", {"sort": "relevance"}),
    ("/api/datasets", "/api/export/datasets", {"catalogue": "nowhere.example.org"}),
    ("/api/datasets", "/api/export/datasets", {"frontend_group": "elsewhere"}),
    ("/api/datasets", "/api/export/datasets", {"species": "NOPE"}),
    ("/api/datasets", "/api/export/datasets", {"year_from": 2021, "year_to": 2019}),
    ("/api/ranks/phylum", "/api/export/ranks/phylum", {"kingdom": "Animalia"}),
    ("/api/ranks/tribe", "/api/export/ranks/tribe", {"tribe": "Bombini"}),
    ("/api/ranks/kingdom", "/api/export/ranks/kingdom", {**ANIMALIA, "status": "purple"}),
    ("/api/ranks/kingdom", "/api/export/ranks/kingdom", {**ANIMALIA, "sort": "size"}),
    ("/api/ranks/kingdom", "/api/export/ranks/kingdom", {**ANIMALIA, "q": "a"}),
    ("/api/ranks/kingdom", "/api/export/ranks/kingdom", {**ANIMALIA, "year_from": 1700}),
    ("/api/ranks/phylum", "/api/export/ranks/phylum", {**ANIMALIA, "phylum": "Nope"}),
    ("/api/hexes/abc", "/api/export/hexes/abc", {}),
    ("/api/hexes/832800fffffffff", "/api/export/hexes/832800fffffffff", {}),
    (f"/api/hexes/{CELL_A}", f"/api/export/hexes/{CELL_A}", {"status": "purple"}),
    (f"/api/hexes/{CELL_A}", f"/api/export/hexes/{CELL_A}", {"sort": "size"}),
    (f"/api/hexes/{CELL_A}", f"/api/export/hexes/{CELL_A}", {"year_from": 2021, "year_to": 2019}),
    (f"/api/hexes/{CELL_A}", f"/api/export/hexes/{CELL_A}", {"rank": "kingdom"}),
    (f"/api/hexes/{CELL_A}", f"/api/export/hexes/{CELL_A}", {"rank": "kingdom", "kingdom": "Fungi"}),
])
def test_bad_requests_get_the_lists_answer(client, list_path, export_path, params):
    listed = client.get(list_path, params=params)
    exported = client.get(export_path, params=params)
    assert listed.status_code in (400, 404)
    assert (exported.status_code, exported.json()) == (listed.status_code, listed.json())


def test_the_hexagon_download_refuses_a_species(client):
    for value in ("AAAA", ""):
        response = client.get(f"/api/export/hexes/{CELL_A}", params={"species": value})
        assert response.status_code == 400
        assert "species=" in response.json()["detail"]


def test_the_export_paths_are_not_taken_for_a_dataset_id(client):
    assert client.get("/api/export/datasets").status_code == 200
    # /api/datasets/export is still read as a dataset id, which does not exist.
    assert client.get("/api/datasets/export").status_code == 404


# --- The GBIF link -------------------------------------------------------------------


def test_the_robin_link_is_the_front_ends():
    assert gbif_cell_search_url(["59PMB"], ROBIN_CELL, (2000, 2020)) == ROBIN_LINK


def test_numbers_are_rounded_as_javascript_rounds_them():
    # 0.0078125 is exact in binary: a true half, which toFixed rounds up and
    # Python's own format would round to the even digit.
    assert to_fixed(-123.0078125) == "-123.007813"
    assert to_fixed(48.0) == "48.000000"


@pytest.mark.skipif(not NODE_READY, reason="needs node and the front end's packages (npm install in frontend/)")
def test_the_links_match_gbif_links_js_run_by_node(tmp_path):
    """Runs frontend/src/gbifLinks.js itself on a few cases (every
    resolution, several keys, with and without years) and compares the
    text of every link."""
    cases = [(["59PMB"], ROBIN_CELL, [2000, 2020]), (["CVW5J", "VP2T6"], ROBIN_CELL, None),
             (["AAAA"], CELL_A, None), (["BBBB", "OLD1"], CELL_B, [2019, 2019]),
             (["X"], "842800bffffffff", [1900, 2026]), (["X"], "8528c9b7fffffff", None),
             (["X"], "862800b37ffffff", None)]
    script = (f"import {{ gbifCellSearchUrl }} from {front_end_module('gbifLinks.js')!r}\n"
              + "".join(f"console.log(gbifCellSearchUrl({json.dumps({'keys': keys, 'cell': cell, 'years': years})}))\n"
                        for keys, cell, years in cases))
    # gbifLinks.js reads BC's boundary with a Vite "?raw" import, which
    # run_node makes work in plain node.
    output = run_node(tmp_path, script)
    assert output.splitlines() == [gbif_cell_search_url(keys, cell, years) for keys, cell, years in cases]


def test_the_hexagon_file_gives_the_panels_link(client):
    """Each row's link is the one the hexagon panel gives for that species:
    its card key and every key merged into it, the hexagon, and the years
    counted (a missing end filled in, as the panel does)."""
    for params, years in (({}, None), ({"year_from": 2019}, (2019, 2021))):
        _, _, _, rows = download(client, f"/api/export/hexes/{CELL_B}", **params)
        for row in rows:
            panel = client.get(f"/api/hexes/{CELL_B}", params={**params, "species": row["specieskey"]}).json()
            assert panel["years_counted"] == (list(years) if years else None)
            assert row["gbif_link"] == gbif_cell_search_url(panel["species_asked_for"]["gbif_keys"], CELL_B, years)
    willow = next(row for row in rows if row["specieskey"] == "BBBB")
    assert "taxonKey=BBBB&taxonKey=OLD1&" in willow["gbif_link"]
    assert willow["gbif_link"].endswith("&year=2019%2C2021")
