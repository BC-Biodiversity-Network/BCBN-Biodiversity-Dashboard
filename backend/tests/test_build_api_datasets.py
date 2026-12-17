"""What it checks: Lunaris and DataONE datasets merge correctly into the API's
  dataset files, and the merge's checks catch each problem.
Tests: backend/pipeline/build_api_datasets.py
Test data: made-up rows and small files in a temporary folder; the real output
  when it is on this machine.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_build_api_datasets.py

Tests for pipeline/build_api_datasets.py, the merge of the Lunaris and
DataONE datasets into the files the API will read.

What they check, on made-up rows: the merged schema (Lunaris columns
first, a catalogue field in every copy entry), the merge itself (catalogue
on every row, Lunaris copies first then the DataONE copies sorted by id,
copy_count raised, links by the DataONE rules), each check catching what it
is for, and a whole build from small files written with the real schemas.
The last test checks the real output when it is on this machine."""

import json
import math
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "pipeline"))
import build_api_datasets as b  # noqa: E402

LUNARIS_SCHEMA = b.lunaris_export.SCHEMA
DATAONE_SCHEMA = b.dataone_export.SCHEMA
LINK_SCHEMA = pa.schema([("dataset_id", pa.string()), ("position", pa.int64()), ("name_as_written", pa.string()),
                         ("match_status", pa.string()), ("specieskey", pa.string()), ("matched_name", pa.string()),
                         ("matched_field", pa.string())])


def lunaris_row(record_id, copies=(), **fields):
    """Return a made-up Lunaris row (other_copies from (id, source) pairs)."""
    other = [{"id": i, "source": s, "source_name": s.title(), "link": f"https://example.org/{i}"} for i, s in copies]
    return {"id": record_id, "title": f"Title {record_id}", "frontend_group": "bc_data", "final_class": "bc_only",
            "link": f"https://doi.org/10.1/{record_id}", "link_type": "doi", "copy_count": 1 + len(other),
            "other_copies": other, "boxes": [{"w": -123.0, "e": -122.0, "s": 49.0, "n": float("nan")}], **fields}


def dataone_row(record_id, copies=(), **fields):
    """Return a made-up DataONE row (other_copies from ids)."""
    other = [{"id": i, "source": "KNB", "source_name": "KNB Data Repository", "link": "https://doi.org/10.5063/" + i}
             for i in copies]
    return {"id": record_id, "title": f"Title {record_id}", "frontend_group": "pending", "final_class": "global",
            "link": "https://search.dataone.org/view/" + record_id, "link_type": "dataone_page", "catalogue": "DataONE",
            "copy_count": 1 + len(other), "other_copies": other, "title_harvested": f"Title {record_id}@en", **fields}


def copy(lunaris_id, dataone_id, source="DRYAD"):
    """Return a made-up row of the DataONE Lunaris-copies table."""
    return {"lunaris_id": lunaris_id, "dataone_id": dataone_id, "source": source, "source_name": source.title()}


NAMES = b.merged_schema(LUNARIS_SCHEMA, DATAONE_SCHEMA).names


def merge(lunaris, dataone, copies, types=None):
    """Return the merged rows of made-up inputs; every copy inside DataONE is a "doi" link unless types says otherwise."""
    types = types or {c["id"]: "doi" for row in dataone for c in row["other_copies"]}
    return b.merge_rows(lunaris, dataone, copies, types, NAMES)


# --- Small helpers and the schema ----------------------------------------------------

def test_same_treats_nan_as_equal_at_any_depth():
    assert b.same([{"a": float("nan")}], [{"a": float("nan")}])
    assert not b.same([{"a": 1.0}], [{"a": 2.0}]) and not b.same([1], [1, 2])


def test_the_harvest_date_comes_from_the_folder_name():
    assert b.harvest_date("exploration/lunaris/harvest_2026_10_20/lunaris_full_harvest.parquet") == "2026-10-20"
    assert b.harvest_date(b.dataone_export.HARVEST) == "2026-11-18"
    with pytest.raises(b.MergeError):
        b.harvest_date("data/no_date_here")


def test_the_merged_schema_keeps_the_lunaris_columns_first_and_adds_a_catalogue_to_copies():
    schema = b.merged_schema(LUNARIS_SCHEMA, DATAONE_SCHEMA)
    assert schema.names[:len(LUNARIS_SCHEMA)] == LUNARIS_SCHEMA.names
    assert schema.names[len(LUNARIS_SCHEMA):] == [n for n in DATAONE_SCHEMA.names if n not in LUNARIS_SCHEMA.names]
    assert schema.field("other_copies").type.value_type.names == ["id", "source", "source_name", "link", "link_type",
                                                                    "catalogue"]
    clash = pa.schema([pa.field("id", pa.int64())])
    with pytest.raises(b.MergeError):
        b.merged_schema(pa.schema([pa.field("id", pa.string())]), clash)


# --- The merge -------------------------------------------------------------------------

def test_lunaris_rows_get_their_dataone_copies_after_their_own_each_linked_to_its_dataone_page():
    lunaris = [lunaris_row("oai:l1", copies=[("oai:l1b", "zenodo")]), lunaris_row("oai:l2")]
    merged = merge(lunaris, [dataone_row("sha256:d9", copies=["doi:10.5063/K1"])],
                   [copy("oai:l1", "sha256:zz"), copy("oai:l1", "sha256:aa")])
    first, second, dataone = merged
    assert [c["id"] for c in first["other_copies"]] == ["oai:l1b", "sha256:aa", "sha256:zz"]
    assert [c["catalogue"] for c in first["other_copies"]] == ["Lunaris", "DataONE", "DataONE"]
    assert first["other_copies"][1] == {"id": "sha256:aa", "source": "DRYAD", "source_name": "Dryad",
                                        "link": "https://search.dataone.org/view/sha256%3Aaa",
                                        "link_type": "dataone_page", "catalogue": "DataONE"}
    assert first["other_copies"][0]["link"] == "https://example.org/oai:l1b"      # a Lunaris copy keeps its link
    assert first["other_copies"][0]["link_type"] == "url"
    assert first["copy_count"] == 4 and second["copy_count"] == 1 and second["other_copies"] == []
    assert first["catalogue"] == second["catalogue"] == "Lunaris" and first["title_harvested"] is None
    assert dataone["catalogue"] == "DataONE" and dataone["other_copies"][0]["catalogue"] == "DataONE"
    assert dataone["other_copies"][0]["link"] == "https://doi.org/10.5063/doi:10.5063/K1"     # as the export wrote it
    assert dataone["other_copies"][0]["link_type"] == "doi"
    assert dataone["link_type"] == "dataone_page" and first["link"] == "https://doi.org/10.1/oai:l1"


def test_lunaris_copies_get_the_link_type_of_the_lunaris_export_rule():
    assert b.lunaris_copy_link_type("https://doi.org/10.5683/SP3/ABC") == "doi"
    assert b.lunaris_copy_link_type("https://open.canada.ca/data/x") == "url"
    assert b.lunaris_copy_link_type("") == "" and b.lunaris_copy_link_type(None) == ""


def test_copies_inside_dataone_keep_their_links_and_get_the_dataone_link_types():
    def copy_entry(copy_id, source, link):
        """Return a made-up copy entry of a DataONE row."""
        return {"id": copy_id, "source": source, "source_name": source, "link": link}

    rows = [{"other_copies": [copy_entry("doi:10.5061/dryad.x1", "DRYAD", "https://doi.org/10.5061/dryad.x1"),
                              copy_entry("sha256:b", "OBIS", "https://obis.org/dataset/1"),
                              copy_entry("sha256:c", "KNB", "https://search.dataone.org/view/sha256%3Ac")]}]
    harvest = {"sha256:b": {"seriesId": "https://obis.org/dataset/1", "webUrl": None}}
    assert b.dataone_copy_types(rows, harvest) == {"doi:10.5061/dryad.x1": "doi", "sha256:b": "url",
                                                   "sha256:c": "dataone_page"}
    rows[0]["other_copies"][1]["link"] = "https://obis.org/dataset/2"       # not what the rules give
    with pytest.raises(b.MergeError, match="sha256:b"):
        b.dataone_copy_types(rows, harvest)


# --- The checks ------------------------------------------------------------------------

def test_a_lunaris_row_that_changed_is_caught():
    lunaris = [lunaris_row("oai:l1", copies=[("oai:l1b", "zenodo")])]
    copies = [copy("oai:l1", "sha256:a")]
    merged = merge(lunaris, [], copies)
    assert b.check_lunaris_rows(merged, lunaris, copies) == []
    for column, value in (("title", "Changed"), ("copy_count", 9),
                          ("other_copies", [{**merged[0]["other_copies"][1], "catalogue": "DataONE"}])):
        broken = [{**merged[0], column: value}]
        assert b.check_lunaris_rows(broken, lunaris, copies), column
    assert b.check_lunaris_rows(merged[:0], lunaris, copies)    # a Lunaris row missing


def test_every_copy_must_be_attached_exactly_once():
    lunaris = [lunaris_row("oai:l1"), lunaris_row("oai:l2")]
    copies = [copy("oai:l1", "sha256:a")]
    merged = merge(lunaris, [], copies)
    assert b.check_copies_attached(merged, copies) == []
    twice = [merged[0], {**merged[1], "other_copies": merged[0]["other_copies"]}]
    assert b.check_copies_attached(twice, copies)
    assert b.check_copies_attached(merge(lunaris, [], []), copies)                 # not attached
    assert b.check_copies_attached(merged, copies + [copy("oai:gone", "sha256:x")])  # Lunaris record not shown
    doi_linked = [{**merged[0], "other_copies": [{**merged[0]["other_copies"][0], "link": "https://doi.org/10.1/x",
                                                  "link_type": "doi"}]}, merged[1]]
    assert any("not its DataONE page" in p for p in b.check_copies_attached(doi_linked, copies))


def test_ids_must_be_unique_and_never_both_shown_and_a_copy():
    assert b.check_ids(merge([lunaris_row("oai:l1")], [dataone_row("sha256:d")], [])) == []
    assert b.check_ids(merge([lunaris_row("oai:l1"), lunaris_row("oai:l1")], [], []))
    assert b.check_ids(merge([lunaris_row("oai:l1")], [dataone_row("sha256:d")], [copy("oai:l1", "sha256:d")]))
    assert b.check_ids(merge([lunaris_row("oai:l1", copies=[("x", "z")]), lunaris_row("oai:l2", copies=[("x", "z")])],
                             [], []))


def test_every_column_the_api_reads_must_be_there():
    schema = b.merged_schema(LUNARIS_SCHEMA, DATAONE_SCHEMA)
    assert b.check_columns(schema) == []
    assert b.check_columns(pa.schema([f for f in schema if f.name != "mappable"])) == ["column mappable is missing"]


def test_species_links_must_point_to_datasets_of_the_merged_file():
    merged = merge([lunaris_row("oai:l1")], [dataone_row("sha256:d")], [])
    good = [{"dataset_id": "oai:l1", "position": 0}, {"dataset_id": "sha256:d", "position": 0}]
    assert b.check_links(good, merged) == []
    assert b.check_links(good + [{"dataset_id": "sha256:gone", "position": 0}], merged)
    assert b.check_links(good + [{"dataset_id": "oai:l1", "position": 0}], merged)


# --- A whole build from small files ---------------------------------------------------------

@pytest.fixture
def inputs(tmp_path):
    """Write small input files with the real schemas and return their paths."""
    paths = {name: tmp_path / f"{name}.parquet" for name in ("lunaris", "dataone", "copies", "llinks", "dlinks")}
    pq.write_table(pa.Table.from_pylist([lunaris_row("oai:l1"), lunaris_row("oai:l2")], schema=LUNARIS_SCHEMA),
                   paths["lunaris"])
    pq.write_table(pa.Table.from_pylist([dataone_row("sha256:d")], schema=DATAONE_SCHEMA), paths["dataone"])
    pq.write_table(pa.Table.from_pylist([{**copy("oai:l2", "doi:10.5061/dryad.q"), "dataone_link": "x"}],
                                        schema=b.dataone_export.COPIES_SCHEMA), paths["copies"])
    pq.write_table(pa.Table.from_pylist([{"dataset_id": "oai:l1", "position": 0, "name_as_written": "fish",
                                          "match_status": "group_word"}], schema=LINK_SCHEMA), paths["llinks"])
    pq.write_table(pa.Table.from_pylist([{"dataset_id": "sha256:d", "position": 0, "name_as_written": "Picea glauca",
                                          "match_status": "scientific", "specieskey": "4HQ2V"}], schema=LINK_SCHEMA),
                   paths["dlinks"])
    return paths


def test_a_whole_build_merges_checks_and_writes(inputs, tmp_path):
    datasets, links, info = b.build(inputs["lunaris"], inputs["dataone"], inputs["copies"], inputs["llinks"],
                                    inputs["dlinks"], harvest={})
    rows = datasets.to_pylist()
    assert [r["id"] for r in rows] == ["oai:l1", "oai:l2", "sha256:d"]
    assert rows[1]["other_copies"][0]["link"] == "https://search.dataone.org/view/doi%3A10.5061%2Fdryad.q"
    assert rows[1]["other_copies"][0]["link_type"] == "dataone_page" and rows[1]["copy_count"] == 2
    assert math.isnan(rows[0]["boxes"][0]["n"]) and links.num_rows == 2
    assert info["catalogues"]["DataONE"] == {"harvest_date": "2026-11-18", "datasets": 1, "copies_of_lunaris_datasets": 1}
    out = tmp_path / "out"
    paths = b.write(datasets, links, info, out)
    assert json.loads(Path(paths[2]).read_text())["catalogues"]["Lunaris"]["datasets"] == 2
    with pytest.raises(b.MergeError):
        b.write(datasets, links, info, out)
    b.write(datasets, links, info, out, replace=True)


def test_a_build_with_a_link_to_an_unknown_dataset_stops(inputs):
    pq.write_table(pa.Table.from_pylist([{"dataset_id": "sha256:gone", "position": 0, "name_as_written": "x",
                                          "match_status": "unmatched"}], schema=LINK_SCHEMA), inputs["dlinks"])
    with pytest.raises(b.MergeError, match="sha256:gone"):
        b.build(inputs["lunaris"], inputs["dataone"], inputs["copies"], inputs["llinks"], inputs["dlinks"], harvest={})


# --- The real output, when it is on this machine ------------------------------------------------

OUT = Path(b.OUT_DIR)


@pytest.mark.skipif(not (OUT / b.OUT_DATASETS).exists() or not Path(b.LUNARIS).exists(),
                    reason="the merged files are not on this machine")
def test_the_real_merged_file_holds_both_exports():
    merged = pq.read_table(OUT / b.OUT_DATASETS, columns=["id", "catalogue", "copy_count", "other_copies"]).to_pylist()
    lunaris, dataone = pq.read_metadata(b.LUNARIS).num_rows, pq.read_metadata(b.DATAONE).num_rows
    assert sum(r["catalogue"] == "Lunaris" for r in merged) == lunaris
    assert sum(r["catalogue"] == "DataONE" for r in merged) == dataone
    assert all(r["copy_count"] == 1 + len(r["other_copies"]) for r in merged)
    attached = [c for r in merged if r["catalogue"] == "Lunaris" for c in r["other_copies"] if c["catalogue"] == "DataONE"]
    assert len(attached) == pq.read_metadata(b.DATAONE_COPIES).num_rows
    assert all(c["link_type"] == "dataone_page" and c["link"].startswith("https://search.dataone.org/view/")
               for c in attached)
