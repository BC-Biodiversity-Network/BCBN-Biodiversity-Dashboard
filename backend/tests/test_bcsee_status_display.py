"""What it checks: Which BC status (BCSEE) entries are kept, how they are
  ordered and grouped, and the Catalogue of Life release check.
Tests: backend/pipeline/bcsee/build_bcsee_status_display.py
Test data: made-up tables written in the test's own folder (no GBIF requests).
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_bcsee_status_display.py

Tests for pipeline/bcsee/build_bcsee_status_display.py: which BCSEE
entries are kept, how they are ordered and grouped, and the Catalogue of
Life release check before any GBIF name is looked up. Nothing here talks
to GBIF or writes outside the test's own folder."""

import json
import re
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

# The pipeline scripts are not a package; add their folder to the path the
# way the scripts themselves do.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline" / "bcsee"))
import build_bcsee_status_display as bcsee  # noqa: E402


def entry(status, label, species_level=False):
    """A minimal status entry, enough for order_key()."""
    return {"status": status, "scientific_label": label, "common_label": "",
            "is_species_level": species_level}


def test_order_key_handles_every_status():
    """Species-level first, then shown statuses, then those without a
    status, and a value it does not know sorts last instead of failing."""
    entries = [
        entry("Strange new value", "A a"),
        entry("Not Reviewed", "A a ssp. b"),
        entry("Yellow", "A a ssp. c"),
        entry("Unknown", "A a", species_level=True),
    ]
    entries.sort(key=bcsee.order_key)
    assert [e["status"] for e in entries] == [
        "Unknown", "Yellow", "Not Reviewed", "Strange new value"]


# Two GBIF names the grouping needs, in the shape saved_names() returns.
NAMES = {
    "K1": {"canonicalName": "Abies grandis", "name": "Abies grandis", "rank": "SPECIES",
           "status": "ACCEPTED", "kingdom": "Plantae"},
    "K2": {"canonicalName": "Bombus vosnesenskii", "name": "Bombus vosnesenskii",
           "rank": "SPECIES", "status": "ACCEPTED", "kingdom": "Animalia"},
}


def kept_row(code, key, name, bc_list, level="Species", english="", **federal):
    """One row of the table read_entries() returns, for an entry GBIF
    matched at species level to key. Federal fields not given (cosewic,
    sara_status and so on) are empty, as for most BCSEE entries."""
    return {"element_code": code, "scientific_name": name, "gbif_species_key": key,
            "gbif_usage_key": key, "gbif_match_type": "EXACT",
            "gbif_rank": "SPECIES" if level == "Species" else "SUBSPECIES",
            "gbif_status": "ACCEPTED", "join_ok": True, "key_changed": False,
            "matched_species_key": key, "bc_list": bc_list, "english_name": english,
            "classification_level": level,
            **{field: federal.get(field) for field in bcsee.FEDERAL_FIELDS}}


def test_grouping_keeps_no_status_entries_apart():
    """A species with only Not Reviewed gets a row with no statuses; a
    Yellow species keeps its Not Reviewed subspecies as its own entry, and
    its statuses list holds only Yellow."""
    kept = pd.DataFrame([
        kept_row("E1", "K1", "Abies grandis", "Yellow", english="grand fir"),
        kept_row("E2", "K1", "Abies grandis ssp. test", "Not Reviewed", level="Subspecies"),
        kept_row("E3", "K2", "Bombus vosnesenskii", "Not Reviewed",
                 english="Yellow-faced Bumble Bee"),
    ])
    table, _ = bcsee.group_by_species(kept, NAMES)
    rows = table.set_index("gbif_species_key")

    assert rows.loc["K1", "statuses"] == ["Yellow"]
    assert [e["status"] for e in rows.loc["K1", "entries"]] == ["Yellow", "Not Reviewed"]

    assert rows.loc["K2", "statuses"] == []
    assert [e["status"] for e in rows.loc["K2", "entries"]] == ["Not Reviewed"]
    assert rows.loc["K2", "entries"][0]["common_label"] == "Yellow-faced Bumble Bee"


def write_inputs(folder):
    """Write a tiny bcsee_gbif_match.parquet and bcsee_status.parquet: one
    entry for each BCSEE value, all matched to key K1. The first entry (Red)
    has a COSEWIC and SARA status; the federal columns of the others are
    empty."""
    values = ["Red", "Yellow", "Not Reviewed", "Unknown", "Accidental", "No Status",
              "Extinct", "Other"]
    match = pd.DataFrame({
        "element_code": [f"E{i}" for i in range(len(values))],
        "scientific_name": [f"Name {i}" for i in range(len(values))],
        "gbif_species_key": "K1", "gbif_usage_key": "K1", "gbif_match_type": "EXACT",
        "gbif_rank": "SPECIES", "gbif_status": "ACCEPTED", "join_ok": True,
    })
    empty = [None] * (len(values) - 1)
    status = pd.DataFrame({
        "element_code": match["element_code"], "bc_list": values,
        "english_name": "", "classification_level": "Species",
        "cosewic": ["Endangered"] + empty, "cosewic_date": ["2014-11-01"] + empty,
        "sara_schedule": ["1"] + empty, "sara_status": ["Threatened"] + empty,
        "sara_date": ["2005-01-01"] + empty,
    })
    con = duckdb.connect()
    for name, frame in (("bcsee_gbif_match", match), ("bcsee_status", status)):
        # Plain Python text, which DuckDB 0.10.3 (the server's) can read.
        con.register("frame", bcsee.plain_text_columns(frame))
        con.execute(f"COPY frame TO '{folder / name}.parquet' (FORMAT PARQUET)")
        con.unregister("frame")
    con.close()


def test_read_entries_keeps_no_status_and_leaves_out_extinct_and_other(tmp_path):
    """Shown statuses and the four values without a status are kept;
    Extinct and Other are left out."""
    write_inputs(tmp_path)
    kept = bcsee.read_entries(tmp_path)
    assert sorted(kept["bc_list"]) == sorted(
        ["Red", "Yellow", "Not Reviewed", "Unknown", "Accidental", "No Status"])


def test_read_entries_brings_the_federal_columns(tmp_path):
    """read_entries() reads the five federal columns from
    bcsee_status.parquet, so the Red entry has its COSEWIC and SARA values
    and the Yellow one has none."""
    write_inputs(tmp_path)
    kept = bcsee.read_entries(tmp_path).set_index("bc_list")
    assert [kept.loc["Red", f] for f in bcsee.FEDERAL_FIELDS] == [
        "Endangered", "2014-11-01", "1", "Threatened", "2005-01-01"]
    assert all(bcsee.federal_value(kept.loc["Yellow", f]) is None for f in bcsee.FEDERAL_FIELDS)


RELEASE_315557 = {"checklistbank_key": 315557, "alias": "COL26.6 XR"}


def test_release_check_passes_on_the_same_release():
    """No problem when GBIF still uses the release asked for."""
    assert bcsee.release_problem(315557, RELEASE_315557) is None


@pytest.mark.parametrize("expected, current, words", [
    (None, RELEASE_315557, "--col-release was not given"),
    (315557, None, "could not find out"),
    (315557, {"checklistbank_key": 320000, "alias": "COL26.9 XR"}, "not 315557"),
])
def test_release_check_refuses(expected, current, words):
    """No release given, an unknown release, or a different one all stop
    the lookups."""
    assert words in bcsee.release_problem(expected, current)


def test_no_lookup_and_no_check_when_every_name_is_saved(tmp_path):
    """With every name already saved, nothing is checked or asked, so no
    --col-release is needed."""
    names = dict(NAMES)
    bcsee.add_missing_names({"K1", "K2"}, names, tmp_path / "answers.jsonl", None)
    assert not (tmp_path / "answers.jsonl").exists()


def test_missing_names_without_release_stop_before_asking(tmp_path, monkeypatch):
    """A name to look up with no --col-release stops before GBIF is asked
    for any name, and nothing is written."""
    import request_gbif_download
    monkeypatch.setattr(request_gbif_download, "lookup_col_release",
                        lambda when: RELEASE_315557)
    monkeypatch.setattr(bcsee, "ask_key", lambda key: pytest.fail("GBIF was asked"))
    with pytest.raises(ValueError, match="--col-release was not given"):
        bcsee.add_missing_names({"K1", "K9"}, dict(NAMES), tmp_path / "answers.jsonl", None)
    assert not (tmp_path / "answers.jsonl").exists()


def test_written_files_keep_only_shown_statuses(tmp_path):
    """The parquet and CSV written to disk hold only shown statuses in
    statuses (empty for a species without one), while the entries keep
    their own BCSEE values. Checked on the files themselves, since the
    parquet is assembled separately from the table in memory."""
    kept = pd.DataFrame([
        kept_row("E1", "K1", "Abies grandis", "Yellow", english="grand fir"),
        kept_row("E2", "K1", "Abies grandis ssp. test", "Not Reviewed", level="Subspecies"),
        kept_row("E3", "K2", "Bombus vosnesenskii", "Unknown"),
    ])
    table, _ = bcsee.group_by_species(kept, NAMES)
    for column, value in (("status_source", "BCSEE"), ("status_source_date", "2026-05-05"),
                          ("status_pulled_on", "2026-09-26")):
        table[column] = value
    bcsee.write_outputs(table, tmp_path)

    written = duckdb.execute(
        f"SELECT gbif_species_key, statuses, [e.status FOR e IN entries], "
        f"[e.classification_level FOR e IN entries] "
        f"FROM '{tmp_path / bcsee.OUTPUT_NAME}.parquet' ORDER BY 1").fetchall()
    assert written == [("K1", ["Yellow"], ["Yellow", "Not Reviewed"], ["Species", "Subspecies"]),
                       ("K2", [], ["Unknown"], ["Species"])]

    csv = pd.read_csv(tmp_path / f"{bcsee.OUTPUT_NAME}.csv", dtype=str, keep_default_na=False)
    assert dict(zip(csv["gbif_species_key"], csv["statuses"])) == {"K1": "Yellow", "K2": ""}


# bcsee_extra_keys.csv: one BCSEE entry also shown on another key.

NAMES_WITH_EXTRA = {**NAMES, "K3": {"canonicalName": "Abies altera", "name": "Abies altera",
                                     "rank": "SPECIES", "status": "ACCEPTED",
                                     "kingdom": "Plantae"}}
BCSEE_NAMES = {"E1": "Abies grandis", "E3": "Bombus vosnesenskii"}


def extra_rows(*rows):
    """A bcsee_extra_keys.csv table with the given (element_code, extra key,
    BCSEE name, GBIF name of the extra key) rows."""
    return pd.DataFrame([{"element_code": code, "extra_gbif_species_key": key,
                          "bcsee_scientific_name": bcsee_name,
                          "extra_gbif_scientific_name": gbif_name, "reason": "test",
                          "checked_by": "test", "checked_date": "2026-10-16"}
                         for code, key, bcsee_name, gbif_name in rows])


def two_species():
    """The read_entries() table for a Yellow species on K1 and a Not
    Reviewed species on K2."""
    return pd.DataFrame([
        kept_row("E1", "K1", "Abies grandis", "Yellow", english="grand fir"),
        kept_row("E3", "K2", "Bombus vosnesenskii", "Not Reviewed"),
    ])


def test_extra_key_is_applied_and_the_entry_stays_on_its_own_key(tmp_path):
    """The listed entry is copied to the extra key, marked with
    also_applied_from_key, and still sits on its own key with its status,
    also in the parquet written to disk."""
    kept = two_species()
    extra = extra_rows(("E1", "K3", "Abies grandis", "Abies altera"))
    bcsee.check_extra_keys(extra, kept, BCSEE_NAMES, set())
    bcsee.check_extra_key_names(extra, NAMES_WITH_EXTRA)
    kept = bcsee.apply_extra_keys(kept, extra, NAMES_WITH_EXTRA)
    table, _ = bcsee.group_by_species(kept, NAMES_WITH_EXTRA)
    rows = table.set_index("gbif_species_key")

    assert rows.loc["K1", "statuses"] == ["Yellow"]
    assert rows.loc["K1", "entries"][0]["also_applied_from_key"] == ""
    assert rows.loc["K3", "statuses"] == ["Yellow"]
    copy = rows.loc["K3", "entries"][0]
    assert copy["scientific_label"] == "Abies grandis"
    assert copy["common_label"] == "grand fir"
    assert copy["element_codes"] == ["E1"]
    assert copy["matched_species_keys"] == ["K1"]
    assert copy["also_applied_from_key"] == "K1"
    assert rows.loc["K2", "entries"][0]["also_applied_from_key"] == ""

    for column, value in (("status_source", "BCSEE"), ("status_source_date", "2026-05-05"),
                          ("status_pulled_on", "2026-09-26")):
        table[column] = value
    bcsee.write_outputs(table, tmp_path)
    written = duckdb.execute(
        f"SELECT gbif_species_key, statuses, [e.also_applied_from_key FOR e IN entries] "
        f"FROM '{tmp_path / bcsee.OUTPUT_NAME}.parquet' ORDER BY 1").fetchall()
    assert written == [("K1", ["Yellow"], [""]), ("K2", [], [""]), ("K3", ["Yellow"], ["K1"])]


@pytest.mark.parametrize("row, words", [
    (("E9", "K3", "Abies grandis", "Abies altera"), "E9 is not in bcsee_status.parquet"),
    (("E1", "K3", "Abies wrong", "Abies altera"), "E1 is Abies grandis in BCSEE"),
    (("E1", "K1", "Abies grandis", "Abies grandis"), "E1 is already on K1"),
    (("E1", "OLD", "Abies grandis", "Abies altera"), "OLD is an old key"),
])
def test_extra_key_rows_that_do_not_fit_the_entries_stop(row, words):
    """An unknown element_code, a wrong BCSEE name, the entry's own key or
    an old key of the merge stops the run before anything is applied."""
    with pytest.raises(ValueError, match=words):
        bcsee.check_extra_keys(extra_rows(row), two_species(), BCSEE_NAMES, {"OLD"})


@pytest.mark.parametrize("row, words", [
    (("E1", "K9", "Abies grandis", "Abies nowhere"), "GBIF has no name for K9"),
    (("E1", "K3", "Abies grandis", "Abies typo"), "K3 is Abies altera in GBIF"),
])
def test_extra_key_that_is_missing_or_misnamed_stops(row, words):
    """A key GBIF has no name for, or whose name is not the one written in
    the row, stops the run."""
    with pytest.raises(ValueError, match=words):
        bcsee.check_extra_key_names(extra_rows(row), NAMES_WITH_EXTRA)


def test_extra_key_that_already_has_an_entry_stops():
    """A key with a BCSEE entry of its own (here Not Reviewed) is not given
    a second one; the run stops instead of guessing which applies."""
    extra = extra_rows(("E1", "K2", "Abies grandis", "Bombus vosnesenskii"))
    with pytest.raises(ValueError, match="K2 already has a BCSEE entry"):
        bcsee.check_extra_keys(extra, two_species(), BCSEE_NAMES, set())


def test_two_rows_onto_one_key_stop():
    """Two entries listed for the same extra key stop the run, since the
    card would then show two species-level entries."""
    extra = extra_rows(("E1", "K3", "Abies grandis", "Abies altera"),
                       ("E3", "K3", "Bombus vosnesenskii", "Abies altera"))
    with pytest.raises(ValueError, match="K3 is the extra key of more than one row"):
        bcsee.check_extra_keys(extra, two_species(), BCSEE_NAMES, set())


def test_extra_keys_file_must_exist_and_be_complete(tmp_path):
    """A missing file, or a row with a blank value, stops the run; a file
    with only the header gives no rows."""
    path = tmp_path / "bcsee_extra_keys.csv"
    with pytest.raises(FileNotFoundError):
        bcsee.read_extra_keys(path)
    path.write_text(",".join(bcsee.EXTRA_KEY_COLUMNS) + "\n")
    assert bcsee.read_extra_keys(path).empty
    path.write_text(",".join(bcsee.EXTRA_KEY_COLUMNS) + "\nE1,K3,Abies grandis,,r,c,d\n")
    with pytest.raises(ValueError, match="has no extra_gbif_scientific_name"):
        bcsee.read_extra_keys(path)


def test_the_tracked_extra_keys_file_reads():
    """The real bcsee_extra_keys.csv next to the script is well formed (it
    may hold only its header)."""
    extra = bcsee.read_extra_keys(bcsee.EXTRA_KEYS_FILE)
    assert list(extra.columns) == bcsee.EXTRA_KEY_COLUMNS


# Federal status (COSEWIC and SARA) on each entry, word for word from BCSEE.

# A caribou-like species: the species entry with no federal status, one
# population with COSEWIC and SARA, one with COSEWIC only, and the species
# entry of K2 with a combined COSEWIC value.
NAMES_FEDERAL = {
    "K1": {"canonicalName": "Rangifer tarandus", "name": "Rangifer tarandus", "rank": "SPECIES",
           "status": "ACCEPTED", "kingdom": "Animalia"},
    "K2": {"canonicalName": "Acipenser transmontanus", "name": "Acipenser transmontanus",
           "rank": "SPECIES", "status": "ACCEPTED", "kingdom": "Animalia"},
}


def federal_species():
    """The read_entries() table for the species of NAMES_FEDERAL."""
    return pd.DataFrame([
        kept_row("E1", "K1", "Rangifer tarandus", "No Status", english="Caribou"),
        kept_row("E2", "K1", "Rangifer tarandus pop. 1", "Red", level="Population",
                 english="Caribou (Southern Mountain Population)",
                 cosewic="Endangered", cosewic_date="2014-05-01", sara_schedule="1",
                 sara_status="Threatened", sara_date="2005-01-01"),
        kept_row("E3", "K1", "Rangifer tarandus pop. 18", "Red", level="Population",
                 english="Caribou (Central Mountain Population)",
                 cosewic="Endangered", cosewic_date="2014-05-01"),
        kept_row("E4", "K2", "Acipenser transmontanus", "No Status", english="White Sturgeon",
                 cosewic="Endangered / Threatened", cosewic_date="2012-11-01"),
    ])


def federal_of(entry):
    """The five federal fields of one entry, in FEDERAL_FIELDS order."""
    return [entry[field] for field in bcsee.FEDERAL_FIELDS]


def entries_by_code(table):
    """Every entry of the table, by its first element_code."""
    return {e["element_codes"][0]: e for es in table["entries"] for e in es}


def test_entry_with_cosewic_and_sara_keeps_all_five_values():
    """A population assessed by COSEWIC and listed under SARA keeps every
    federal value on its own entry, next to its own BC status."""
    table, _ = bcsee.group_by_species(federal_species(), NAMES_FEDERAL)
    entry = entries_by_code(table)["E2"]
    assert entry["status"] == "Red"
    assert federal_of(entry) == ["Endangered", "2014-05-01", "1", "Threatened", "2005-01-01"]


def test_entry_with_cosewic_only_has_null_sara():
    """An entry with a COSEWIC assessment but no SARA listing keeps the
    COSEWIC values and has null in the three SARA fields."""
    table, _ = bcsee.group_by_species(federal_species(), NAMES_FEDERAL)
    assert federal_of(entries_by_code(table)["E3"]) == [
        "Endangered", "2014-05-01", None, None, None]


def test_entry_without_federal_status_is_all_null():
    """An entry with no federal status has null in all five fields, also
    when a cell is an empty or blank text rather than missing."""
    table, _ = bcsee.group_by_species(federal_species(), NAMES_FEDERAL)
    assert federal_of(entries_by_code(table)["E1"]) == [None] * 5
    assert bcsee.federal_value("") is None
    assert bcsee.federal_value("  ") is None
    assert bcsee.federal_value(float("nan")) is None


def test_combined_cosewic_value_is_kept_word_for_word():
    """A combined COSEWIC value is one value, exactly as BCSEE writes it:
    not split, not reworded."""
    table, _ = bcsee.group_by_species(federal_species(), NAMES_FEDERAL)
    assert entries_by_code(table)["E4"]["cosewic"] == "Endangered / Threatened"
    assert bcsee.federal_value("Endangered / Threatened") == "Endangered / Threatened"


def test_federal_values_do_not_change_anything_else():
    """The species, entries, BC statuses and order are the same with or
    without federal values: adding them only adds the five fields."""
    with_federal, _ = bcsee.group_by_species(federal_species(), NAMES_FEDERAL)
    plain = federal_species()
    for field in bcsee.FEDERAL_FIELDS:
        plain[field] = None
    without, _ = bcsee.group_by_species(plain, NAMES_FEDERAL)

    def strip(table):
        """The table with the federal fields taken out of every entry."""
        out = table.copy()
        out["entries"] = out["entries"].map(
            lambda es: [{k: v for k, v in e.items() if k not in bcsee.FEDERAL_FIELDS} for e in es])
        return out

    pd.testing.assert_frame_equal(strip(with_federal), strip(without))
    # The usual order: the species entry first, then the two Red
    # populations by common name (Central before Southern).
    assert [e["element_codes"] for e in with_federal.set_index("gbif_species_key").loc["K1", "entries"]] \
        == [["E1"], ["E3"], ["E2"]]


def test_merged_entry_with_the_same_federal_values_keeps_them():
    """Two BCSEE entries merged into one (same status and names) with the
    same federal values give one entry with those values."""
    same = dict(cosewic="Special Concern", cosewic_date="2010-04-01", sara_schedule="1",
                sara_status="Special Concern", sara_date="2011-02-01")
    kept = pd.DataFrame([
        kept_row("E1", "K2", "Acipenser transmontanus", "Blue", english="White Sturgeon", **same),
        kept_row("E2", "K2", "Acipenser transmontanus", "Blue", english="White Sturgeon", **same),
    ])
    table, _ = bcsee.group_by_species(kept, NAMES_FEDERAL)
    [entry] = table.loc[0, "entries"]
    assert entry["element_codes"] == ["E1", "E2"]
    assert federal_of(entry) == list(same.values())


def test_merged_entry_with_different_federal_values_stops_and_lists_them():
    """Two BCSEE entries that would merge but have different federal
    values stop the run, naming both codes, the field and both values;
    nothing is picked."""
    kept = pd.DataFrame([
        kept_row("E1", "K2", "Acipenser transmontanus", "Blue", english="White Sturgeon",
                 cosewic="Endangered"),
        kept_row("E2", "K2", "Acipenser transmontanus", "Blue", english="White Sturgeon",
                 cosewic="Threatened"),
    ])
    with pytest.raises(ValueError, match="1 merged entries have different federal") as stopped:
        bcsee.group_by_species(kept, NAMES_FEDERAL)
    assert "K2: E1 has cosewic 'Endangered', E2 has 'Threatened'" in str(stopped.value)


def test_written_parquet_has_federal_fields_as_text(tmp_path):
    """The parquet and CSV written to disk carry the five federal fields
    on each entry, after the other fields, as text (null where empty), and
    the rest of each entry is as before."""
    table, _ = bcsee.group_by_species(federal_species(), NAMES_FEDERAL)
    for column, value in (("status_source", "BCSEE"), ("status_source_date", "2026-05-05"),
                          ("status_pulled_on", "2026-09-26")):
        table[column] = value
    bcsee.write_outputs(table, tmp_path)
    path = tmp_path / f"{bcsee.OUTPUT_NAME}.parquet"

    entry_type = duckdb.execute(
        f"SELECT typeof(entries[1]) FROM '{path}' LIMIT 1").fetchone()[0]
    assert entry_type.endswith(", " + ", ".join(f"{f} VARCHAR" for f in bcsee.FEDERAL_FIELDS) + ")")

    written = duckdb.execute(
        f"SELECT gbif_species_key, [e.status FOR e IN entries], [e.cosewic FOR e IN entries], "
        f"[e.sara_status FOR e IN entries] FROM '{path}' ORDER BY 1").fetchall()
    assert written == [
        ("K1", ["No Status", "Red", "Red"], [None, "Endangered", "Endangered"],
         [None, None, "Threatened"]),
        ("K2", ["No Status"], ["Endangered / Threatened"], [None]),
    ]
    csv = pd.read_csv(tmp_path / f"{bcsee.OUTPUT_NAME}.csv", dtype=str, keep_default_na=False)
    assert '"cosewic": "Endangered / Threatened"' in csv.set_index("gbif_species_key").loc["K2", "entries"]


def test_written_parquet_with_no_federal_value_at_all(tmp_path):
    """When no entry has a federal value, the fields are still written as
    text (all null), not as an untyped column."""
    kept = pd.DataFrame([kept_row("E1", "K1", "Rangifer tarandus", "No Status")])
    table, _ = bcsee.group_by_species(kept, NAMES_FEDERAL)
    for column, value in (("status_source", "BCSEE"), ("status_source_date", "2026-05-05"),
                          ("status_pulled_on", "2026-09-26")):
        table[column] = value
    bcsee.write_outputs(table, tmp_path)
    path = tmp_path / f"{bcsee.OUTPUT_NAME}.parquet"
    entry_type, cosewic = duckdb.execute(
        f"SELECT typeof(entries[1]), entries[1].cosewic FROM '{path}'").fetchone()
    assert "cosewic VARCHAR" in entry_type
    assert cosewic is None


# bcsee_gbif_overrides.csv: read from next to the script, required unless
# --no-overrides, its keys checked against the species cards.

OVERRIDE_HEADER = "element_code,gbif_species_key,source,note\n"


def write_overrides(path, *rows):
    """Write an overrides file with the given (element_code, key) rows."""
    path.write_text(OVERRIDE_HEADER + "".join(f"{c},{k},test,checked\n" for c, k in rows))
    return path


def write_run_folder(folder, card_keys=("K1", "K2")):
    """write_inputs() plus what main() also needs: GBIF's saved names for
    K1 and K2, and a species_card_gbif.parquet with card_keys. Returns the
    species card's path."""
    write_inputs(folder)
    # main() also reads BCSEE's names and the two dates of the pull.
    status_path = folder / "bcsee_status.parquet"
    con = duckdb.connect()
    status = con.execute(f"SELECT * FROM '{status_path}'").df()
    status["scientific_name"] = [f"Name {i}" for i in range(len(status))]
    status["source_generated"] = "2026-05-05"
    status["pulled_on"] = "2026-09-26"
    con.register("frame", bcsee.plain_text_columns(status))
    con.execute(f"COPY frame TO '{status_path}' (FORMAT PARQUET)")
    con.close()
    raw = folder / "bcsee_raw"
    raw.mkdir()
    lines = []
    for key, name in (("K1", "Abies grandis"), ("K2", "Abies amabilis")):
        answer = {"usage": {"key": key, "canonicalName": name, "name": name,
                            "rank": "SPECIES", "status": "ACCEPTED"},
                  "classification": [{"rank": "KINGDOM", "name": "Plantae"}]}
        lines.append(json.dumps({"key": key, "answer": answer}))
    (raw / "gbif_match_answers_v2.jsonl").write_text("\n".join(lines) + "\n")
    card = folder / "species_card_gbif.parquet"
    con = duckdb.connect()
    con.register("frame", pd.DataFrame({"specieskey": list(card_keys)}).astype(object))
    con.execute(f"COPY frame TO '{card}' (FORMAT PARQUET)")
    con.close()
    return card


def run_main(monkeypatch, *args):
    """Run main() with these command-line options."""
    monkeypatch.setattr(sys, "argv", ["build_bcsee_status_display.py", *args])
    return bcsee.main()


def test_overrides_file_is_the_one_next_to_the_script():
    """The default overrides file is bcsee_gbif_overrides.csv next to the
    script, and the real one reads with every row."""
    script_dir = Path(bcsee.__file__).resolve().parent
    assert bcsee.OVERRIDES_FILE == script_dir / "bcsee_gbif_overrides.csv"
    real = pd.read_csv(bcsee.OVERRIDES_FILE, dtype=str, keep_default_na=False)
    overrides = bcsee.read_overrides(bcsee.OVERRIDES_FILE, set(real["element_code"]))
    assert len(overrides) == len(real) > 0


def test_main_reads_the_overrides_from_next_to_the_script_not_data_dir(
        tmp_path, monkeypatch, capsys):
    """With no --overrides, main() applies the file at OVERRIDES_FILE (here a
    stand-in), not the copy in --data-dir: E1 (Yellow) moves to K2."""
    data = tmp_path / "data"
    data.mkdir()
    card = write_run_folder(data)
    script_copy = write_overrides(tmp_path / "bcsee_gbif_overrides.csv", ("E1", "K2"))
    monkeypatch.setattr(bcsee, "OVERRIDES_FILE", script_copy)
    write_overrides(data / "bcsee_gbif_overrides.csv", ("E2", "K2"))
    assert run_main(monkeypatch, "--data-dir", str(data), "--species-card", str(card)) == 0
    out = capsys.readouterr().out
    assert f"1 overrides read from {script_copy}" in out
    table = duckdb.execute(
        f"SELECT gbif_species_key, element_codes FROM '{data / bcsee.OUTPUT_NAME}.parquet' "
        f"ORDER BY 1").fetchall()
    assert table[1] == ("K2", ["E1"])
    assert "E2" in table[0][1]


def test_missing_overrides_file_stops(tmp_path, monkeypatch):
    """A missing file stops the run, saying what it is, where it was looked
    for and how to give another path or go without it."""
    missing = tmp_path / "bcsee_gbif_overrides.csv"
    with pytest.raises(FileNotFoundError) as stop:
        bcsee.read_overrides(missing, {"E1"})
    message = str(stop.value)
    assert str(missing) in message
    assert "hand" in message and "--overrides" in message and "--no-overrides" in message

    data = tmp_path / "data"
    data.mkdir()
    card = write_run_folder(data)
    monkeypatch.setattr(bcsee, "OVERRIDES_FILE", missing)
    with pytest.raises(FileNotFoundError):
        run_main(monkeypatch, "--data-dir", str(data), "--species-card", str(card))
    assert not (data / f"{bcsee.OUTPUT_NAME}.parquet").exists()


def test_no_overrides_runs_with_a_warning(tmp_path, monkeypatch, capsys):
    """--no-overrides runs without the file (and without --species-card),
    printing a warning; every entry keeps its matched key."""
    write_run_folder(tmp_path)
    monkeypatch.setattr(bcsee, "OVERRIDES_FILE", tmp_path / "nowhere.csv")
    assert run_main(monkeypatch, "--data-dir", str(tmp_path), "--no-overrides") == 0
    assert "WARNING: --no-overrides" in capsys.readouterr().out
    keys = duckdb.execute(
        f"SELECT gbif_species_key FROM '{tmp_path / bcsee.OUTPUT_NAME}.parquet'").fetchall()
    assert keys == [("K1",)]


def test_species_card_is_needed_unless_no_overrides(tmp_path, monkeypatch):
    """Without --species-card the override keys cannot be checked, so the
    run refuses to start unless --no-overrides is given."""
    write_run_folder(tmp_path)
    with pytest.raises(SystemExit):
        run_main(monkeypatch, "--data-dir", str(tmp_path))


def test_data_dir_is_required(monkeypatch):
    with pytest.raises(SystemExit):
        run_main(monkeypatch, "--no-overrides")


def test_override_key_not_a_species_key_stops_with_a_list():
    """Every override whose key is not a species card key stops the run,
    all listed; a key that the merge moves onto a card key passes."""
    card = {"K1", "K2"}
    bcsee.check_override_keys({"E1": "K1", "E2": "OLD"}, card, [("OLD", "K2", "manual")])
    with pytest.raises(ValueError) as stop:
        bcsee.check_override_keys({"E1": "K9", "E2": "OLD", "E3": "K1"}, card,
                                  [("OLD", "K7", "manual")])
    message = str(stop.value)
    assert "2 key(s)" in message
    assert "E1: K9" in message and "E2: OLD (kept key K7 after the merge)" in message
    assert "E3" not in message
    # Without the merge, an old key has no card of its own.
    with pytest.raises(ValueError, match="E2: OLD"):
        bcsee.check_override_keys({"E2": "OLD"}, card, [])


def test_main_stops_on_an_override_key_without_a_card(tmp_path, monkeypatch):
    """The check runs in main(), before anything is written."""
    card = write_run_folder(tmp_path, card_keys=("K1",))
    overrides = write_overrides(tmp_path / "overrides.csv", ("E1", "K2"))
    with pytest.raises(ValueError, match="E1: K2"):
        run_main(monkeypatch, "--data-dir", str(tmp_path), "--species-card", str(card),
                 "--overrides", str(overrides))
    assert not (tmp_path / f"{bcsee.OUTPUT_NAME}.parquet").exists()


@pytest.mark.parametrize("rows, words", [
    ((("E1", "K2"), ("E1", "K1")), "element_codes listed twice: ['E1']"),
    ((("E99", "K2"),), "element_codes not in the match table: ['E99']"),
    ((("E1", ""),), "element_codes with a blank key: ['E1']"),
])
def test_existing_override_checks_still_stop(tmp_path, rows, words):
    path = write_overrides(tmp_path / "bcsee_gbif_overrides.csv", *rows)
    with pytest.raises(ValueError, match=re.escape(words)):
        bcsee.read_overrides(path, {"E1", "E2"})


def test_data_dir_copy_that_differs_gives_a_note(tmp_path, capsys):
    """A copy left in --data-dir is not read; a note says so, and says
    clearly when its content differs, listing the differences. It never
    stops the run."""
    data = tmp_path / "data"
    data.mkdir()
    used = write_overrides(tmp_path / "bcsee_gbif_overrides.csv", ("E1", "K2"), ("E2", "K2"))
    write_overrides(data / "bcsee_gbif_overrides.csv", ("E1", "K3"), ("E3", "K2"))
    bcsee.note_data_dir_copy(data, used)
    out = capsys.readouterr().out
    assert "is no longer read" in out
    assert "DIFFERS" in out
    assert "E1: K3 in the --data-dir copy, K2 in the file used" in out
    assert "only in the --data-dir copy (not applied): ['E3']" in out
    assert "only in the file used: ['E2']" in out


def test_data_dir_copy_that_is_the_same_gives_only_the_note(tmp_path, capsys):
    data = tmp_path / "data"
    data.mkdir()
    used = write_overrides(tmp_path / "bcsee_gbif_overrides.csv", ("E1", "K2"))
    write_overrides(data / "bcsee_gbif_overrides.csv", ("E1", "K2"))
    bcsee.note_data_dir_copy(data, used)
    out = capsys.readouterr().out
    assert "is no longer read" in out and "the same as" in out and "DIFFERS" not in out
    # No note when the file used is the data-dir copy itself, or there is none.
    bcsee.note_data_dir_copy(data, data / "bcsee_gbif_overrides.csv")
    bcsee.note_data_dir_copy(tmp_path / "empty", used)
    assert capsys.readouterr().out == ""
