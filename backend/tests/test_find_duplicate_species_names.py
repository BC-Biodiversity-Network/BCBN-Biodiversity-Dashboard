"""What it checks: Step 4a lists the species names that have more than one key,
  and replaces the real file only when every check passes.
Tests: backend/pipeline/gbif/find_duplicate_species_names.py
Test data: a tiny bc_occurrence.parquet made in the test's own folder.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_find_duplicate_species_names.py

Tests for find_duplicate_species_names.py (step 4a of the monthly update):
which names are listed, one classification per key when its records
disagree, records with no specieskey, the row order, and that the real file
is only replaced when every check passes. Everything runs on a tiny
bc_occurrence.parquet made in the test's own folder."""

import csv
import importlib.util
import sys
from pathlib import Path

import duckdb
import pytest

BACKEND = Path(__file__).resolve().parents[1]
# The pipeline scripts are not a package; add their folder to the path the
# way the scripts themselves do.
sys.path.insert(0, str(BACKEND / "pipeline" / "gbif"))
import find_duplicate_species_names as fdn  # noqa: E402

TAXONOMY_ICH = ("Animalia", "Arthropoda", "Insecta", "Hymenoptera", "Ichneumonidae", "Aclastus")
TAXONOMY_BEE = ("Animalia", "Arthropoda", "Insecta", "Hymenoptera", "Apidae", "Bombus")


def bee(family):
    """Return the bee classification with another family."""
    return TAXONOMY_BEE[:4] + (family,) + TAXONOMY_BEE[5:]


def records():
    """Return the tiny set of records as (species, specieskey, kingdom,
    phylum, class, order, family, genus) tuples:
      - Aclastus solutus: two keys (7 and 1 records), plus records with no
        specieskey (NULL and an empty string), which must not count;
      - Lonely species: one key only, left out;
      - Bombus mixtus: key B1 has 5 records saying Apidae and 2 saying
        Megachilidae; key B2 has 1 record;
      - Tie species: key T1 has 1 record saying Apidae and 1 saying
        Andrenidae (alphabetical wins), key T2 has 1 record with family
        missing on one record and filled on the other (filled wins);
      - Nokey species: one key plus records with no key, left out;
      - Empty class species: two keys, one with no class.
    """
    rows = []
    rows += [("Aclastus solutus", "VL2TR") + TAXONOMY_ICH] * 7
    rows += [("Aclastus solutus", "9CM3") + TAXONOMY_ICH]
    rows += [("Aclastus solutus", None) + TAXONOMY_ICH] * 4
    rows += [("Aclastus solutus", "") + TAXONOMY_ICH]
    rows += [("Lonely species", "L1") + TAXONOMY_ICH] * 3
    rows += [("Bombus mixtus", "B1") + bee("Apidae")] * 5
    rows += [("Bombus mixtus", "B1") + bee("Megachilidae")] * 2
    rows += [("Bombus mixtus", "B2") + bee("Apidae")]
    rows += [("Tie species", "T1") + bee("Apidae"), ("Tie species", "T1") + bee("Andrenidae")]
    rows += [("Tie species", "T2") + bee(None), ("Tie species", "T2") + bee("Halictidae")]
    rows += [("Nokey species", "N1") + TAXONOMY_ICH] * 2
    rows += [("Nokey species", None) + TAXONOMY_ICH] * 2
    rows += [("Nokey species", "  ") + TAXONOMY_ICH]
    rows += [("Empty class species", "E1") + TAXONOMY_ICH[:2] + ("",) + TAXONOMY_ICH[3:]]
    rows += [("Empty class species", "E2") + TAXONOMY_ICH]
    return rows


def make_parquet(path, rows):
    """Write rows (from records()) to a parquet with bc_occurrence's column
    names and an extra column the script does not read."""
    con = duckdb.connect()
    con.execute("""CREATE TABLE occ (gbifid VARCHAR, species VARCHAR, specieskey VARCHAR,
                   kingdom VARCHAR, phylum VARCHAR, class VARCHAR, "order" VARCHAR,
                   family VARCHAR, genus VARCHAR)""")
    con.executemany("INSERT INTO occ VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [[str(i)] + list(row) for i, row in enumerate(rows)])
    con.execute(f"COPY occ TO '{path}' (FORMAT PARQUET)")
    con.close()


def run(monkeypatch, occurrence, out):
    """Run the script's main with these paths and return its exit status."""
    monkeypatch.setattr(sys, "argv", [
        "find_duplicate_species_names.py", "--occurrence", str(occurrence),
        "--out", str(out), "--memory-limit", "1GB", "--threads", "1"])
    return fdn.main()


def read_csv(path):
    """Return the header and rows (as lists) of a CSV file."""
    with open(path, newline="", encoding="utf-8") as handle:
        table = list(csv.reader(handle))
    return table[0], table[1:]


@pytest.fixture
def output(tmp_path, monkeypatch):
    """Run the script on the tiny records and return the written rows, by
    (species, specieskey)."""
    occurrence = tmp_path / "bc_occurrence.parquet"
    make_parquet(occurrence, records())
    out = tmp_path / "duplicate_species_names.csv"
    assert run(monkeypatch, occurrence, out) == 0
    header, rows = read_csv(out)
    assert header == fdn.COLUMNS
    return rows


def by_key(rows):
    """Return the rows as dicts, by (species, specieskey)."""
    return {(r[0], r[1]): dict(zip(fdn.COLUMNS, r)) for r in rows}


def test_name_with_two_keys_is_listed(output):
    rows = by_key(output)
    assert rows[("Aclastus solutus", "VL2TR")] == {
        "species": "Aclastus solutus", "specieskey": "VL2TR", "kingdom": "Animalia",
        "phylum": "Arthropoda", "class": "Insecta", "order": "Hymenoptera",
        "family": "Ichneumonidae", "genus": "Aclastus", "record_count": "7"}
    assert rows[("Aclastus solutus", "9CM3")]["record_count"] == "1"


def test_name_with_one_key_is_left_out(output):
    assert not any(r[0] == "Lonely species" for r in output)


def test_records_with_no_specieskey_are_left_out(output):
    rows = by_key(output)
    # Aclastus solutus keeps exactly its two real keys and their counts.
    assert {k for s, k in rows if s == "Aclastus solutus"} == {"VL2TR", "9CM3"}
    assert all(r[1].strip() for r in output)
    # A missing key never counts as a second key.
    assert not any(r[0] == "Nokey species" for r in output)


def test_key_whose_records_disagree_on_family(output):
    rows = by_key(output)
    b1 = rows[("Bombus mixtus", "B1")]
    assert b1["family"] == "Apidae"          # 5 records against 2
    assert b1["record_count"] == "7"         # every record of the key counts
    assert rows[("Tie species", "T1")]["family"] == "Andrenidae"  # tie: alphabetical
    assert rows[("Tie species", "T2")]["family"] == "Halictidae"  # tie: filled before empty


def test_one_row_per_key(output):
    pairs = [(r[0], r[1]) for r in output]
    assert len(pairs) == len(set(pairs))


def test_empty_value_is_an_empty_cell(output):
    rows = by_key(output)
    assert rows[("Empty class species", "E1")]["class"] == ""
    assert rows[("Empty class species", "E2")]["class"] == "Insecta"


def test_row_order(output):
    assert [(r[0], r[1]) for r in output] == [
        ("Aclastus solutus", "VL2TR"), ("Aclastus solutus", "9CM3"),
        ("Bombus mixtus", "B1"), ("Bombus mixtus", "B2"),
        ("Empty class species", "E1"), ("Empty class species", "E2"),
        ("Tie species", "T1"), ("Tie species", "T2"),
    ]


def test_step_4b_can_read_the_output(tmp_path, monkeypatch):
    """lookup_duplicate_species_keys.read_input (step 4b) reads the file
    without stopping, with record_count as a number."""
    occurrence = tmp_path / "bc_occurrence.parquet"
    make_parquet(occurrence, records())
    out = tmp_path / "duplicate_species_names.csv"
    assert run(monkeypatch, occurrence, out) == 0
    path = BACKEND / "exploration" / "gbif" / "lookup_duplicate_species_keys.py"
    spec = importlib.util.spec_from_file_location("lookup_duplicate_species_keys", path)
    lookup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lookup)
    rows = lookup.read_input(str(out))
    assert len(rows) == 8
    assert rows[0]["record_count"] == 7


def test_checks_catch_bad_files():
    good = [dict(zip(fdn.COLUMNS, ["A a", "K1", "", "", "", "", "", "", "2"])),
            dict(zip(fdn.COLUMNS, ["A a", "K2", "", "", "", "", "", "", "1"]))]
    assert all(v == "PASS" for _, v, _ in fdn.check_output(fdn.COLUMNS, good, 3))

    def failed(header, rows, total):
        return [name for name, v, _ in fdn.check_output(header, rows, total) if v == "FAIL"]

    assert failed(fdn.COLUMNS, good[:1], 2) == ["every name has at least two keys"]
    no_key = [good[0], dict(good[1], specieskey="")]
    assert "no empty specieskey" in failed(fdn.COLUMNS, no_key, 3)
    assert failed(fdn.COLUMNS, good + good[:1], 5) == ["one row per (species, specieskey)"]
    assert failed(fdn.COLUMNS, good, 4) == ["record counts add up to these names' records"]
    without_phylum = [c for c in fdn.COLUMNS if c != "phylum"]
    assert failed(without_phylum, good, 3) == ["all columns there, step 4b's included"]


def test_real_file_kept_when_a_check_fails(tmp_path, monkeypatch):
    occurrence = tmp_path / "bc_occurrence.parquet"
    make_parquet(occurrence, records())
    out = tmp_path / "duplicate_species_names.csv"
    out.write_text("the old file\n", encoding="utf-8")
    monkeypatch.setattr(fdn, "check_output", lambda *a: [("forced", "FAIL", "test")])
    assert run(monkeypatch, occurrence, out) == 1
    assert out.read_text(encoding="utf-8") == "the old file\n"
    assert (tmp_path / "duplicate_species_names.tmp.csv").exists()


def test_old_temporary_file_is_cleared_and_real_file_replaced(tmp_path, monkeypatch):
    occurrence = tmp_path / "bc_occurrence.parquet"
    make_parquet(occurrence, records())
    out = tmp_path / "duplicate_species_names.csv"
    out.write_text("the old file\n", encoding="utf-8")
    (tmp_path / "duplicate_species_names.tmp.csv").write_text("left over\n", encoding="utf-8")
    assert run(monkeypatch, occurrence, out) == 0
    assert read_csv(out)[0] == fdn.COLUMNS
    assert not (tmp_path / "duplicate_species_names.tmp.csv").exists()
