"""What it checks: Step 2 keeps records whose occurrenceStatus is DETECTED or
  PRESENT (GBIF's new and old name), drops NOT_DETECTED, ABSENT and empty,
  stops on a value it does not know, and stops instead of writing a
  bc_occurrence that kept no records, or too few.
Tests: backend/pipeline/gbif/build_dwca_tables.py,
  backend/pipeline/gbif/build_bc_clean.py (its record filter)
Test data: a tiny made-up download (occurrence.txt and metadata.xml in a zip)
  in the test's own folder, and a square around it as BC's boundary. GBIF's
  website and the BC Geographic Warehouse are replaced by fakes. Needs DuckDB's
  spatial extension already installed on this computer; skipped otherwise
  (the tests never download it).
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_build_dwca_tables.py
"""

import sys
import zipfile
from pathlib import Path

import duckdb
import pytest
import shapely

BACKEND = Path(__file__).resolve().parents[1]
# The pipeline scripts are not a package; add their folder to the path the
# way the scripts themselves do.
sys.path.insert(0, str(BACKEND / "pipeline" / "gbif"))
import build_bc_clean as clean  # noqa: E402
import build_dwca_tables as dwca  # noqa: E402


def spatial_installed():
    try:
        rows = duckdb.connect().execute(
            "SELECT installed FROM duckdb_extensions() WHERE extension_name = 'spatial'"
        ).fetchall()
    except duckdb.Error:
        return False
    return bool(rows and rows[0][0])


pytestmark = pytest.mark.skipif(not spatial_installed(),
                                reason="DuckDB's spatial extension is not installed here")

KEY = "0000001-261216000000000"
# A square around the records stands in for BC's boundary.
BOUNDARY = shapely.box(-124.0, 48.0, -122.0, 50.0)
# One record per occurrenceStatus value; "" is an empty field.
STATUSES = ["DETECTED", "NOT_DETECTED", "PRESENT", "ABSENT", "", "MAYBE_LATER"]


def occurrence_text(statuses):
    """occurrence.txt with one record per status, all inside the square,
    all with a species and a usable basis of record."""
    columns = ([name for name, _ in dwca.OCC_COLUMNS] + dwca.EXTRA_COLUMNS
               + dwca.STAGING_ONLY_COLUMNS)
    lines = ["\t".join(columns)]
    for number, status in enumerate(statuses):
        values = {name: "" for name in columns}
        values.update({
            "gbifid": str(1000 + number), "datasetkey": "ds1", "kingdom": "Animalia",
            "species": "Astur cooperii", "specieskey": "CVW5J", "taxonkey": "CVW5J",
            "occurrencestatus": status, "decimallatitude": "49.0",
            "decimallongitude": f"{-123.0 + number / 100:.2f}",
            "basisofrecord": "HUMAN_OBSERVATION", "year": "2025", "publisher": "Someone",
        })
        lines.append("\t".join(values[name] for name in columns))
    return "\n".join(lines) + "\n"


METADATA = """<?xml version="1.0" encoding="utf-8"?>
<eml:eml xmlns:eml="eml://ecoinformatics.org/eml-2.1.1">
  <dataset><title>Test download</title><abstract>A test download.</abstract></dataset>
  <additionalMetadata><metadata><gbif>
    <dateStamp>2026-12-16T00:00:00Z</dateStamp>
  </gbif></metadata></additionalMetadata>
</eml:eml>
"""


def make_zip(folder, statuses):
    path = folder / f"{KEY}.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("occurrence.txt", occurrence_text(statuses))
        archive.writestr("metadata.xml", METADATA)
    return path


@pytest.fixture
def staged(tmp_path):
    """The tiny download staged the way the script stages it, and its
    boundary file, with a connection like the script's."""
    occ = tmp_path / "occurrence.txt"
    occ.write_text(occurrence_text(STATUSES))
    con = dwca.connect(1, "1GB", str(tmp_path / "spill"))
    staged_path = tmp_path / "staged.parquet"
    boundary_path = tmp_path / "boundary.parquet"
    assert dwca.stage_occurrence(con, str(occ), str(staged_path)) == len(STATUSES)
    dwca.write_boundary_parquet(con, BOUNDARY, str(boundary_path))
    yield con, staged_path, boundary_path
    con.close()


def test_every_status_value_is_counted_and_the_unknown_one_named(staged):
    con, staged_path, _ = staged
    counts = dict(dwca.status_counts(con, str(staged_path)))
    assert counts == {"DETECTED": 1, "NOT_DETECTED": 1, "PRESENT": 1, "ABSENT": 1, None: 1,
                      "MAYBE_LATER": 1}
    assert dwca.unknown_statuses(list(counts.items())) == [("MAYBE_LATER", 1)]


def test_filter_keeps_detected_and_present_only(staged, tmp_path):
    con, staged_path, boundary_path = staged
    kept_path = tmp_path / "kept.parquet"
    assert clean.build_clean(str(staged_path), str(boundary_path), str(kept_path)) == 2
    kept = duckdb.connect().execute(
        f"SELECT occurrencestatus FROM read_parquet('{kept_path}') ORDER BY 1").fetchall()
    assert kept == [("DETECTED",), ("PRESENT",)]
    breakdown = dict(dwca.removal_breakdown(con, str(staged_path), str(boundary_path)))
    assert breakdown == {"kept": 2, "occurrencestatus not DETECTED or PRESENT": 4}


def test_kept_problem_limits():
    breakdown = [("occurrencestatus not DETECTED or PRESENT", 41809892),
                 ("outside the exact BC boundary", 283103), ("kept", 0)]
    message = dwca.kept_problem(42092995, 0, breakdown, 0.80)
    assert "Only 0 of the 42,092,995 records in the download were kept (0.0%)" in message
    assert "bc_occurrence.parquet was not written" in message
    assert ("occurrencestatus not DETECTED or PRESENT: 41,809,892; outside the exact BC "
            "boundary: 283,103") in message
    assert dwca.kept_problem(100, 79, [("kept", 79)], 0.80) is not None
    assert dwca.kept_problem(100, 80, [("kept", 80)], 0.80) is None
    assert dwca.kept_problem(100, 0, [("kept", 0)], 0.0) is not None  # none kept is never fine


def run_main(monkeypatch, tmp_path, statuses, *extra):
    """Run the script on a tiny download with the outside services faked."""
    zip_path = make_zip(tmp_path, statuses)
    outdir = tmp_path / "out"
    monkeypatch.setattr(dwca, "get_bc_geometry", lambda: BOUNDARY)
    monkeypatch.setattr(dwca, "fetch_download_api", lambda key: None)
    monkeypatch.setattr(sys, "argv", ["build_dwca_tables.py", "--zip", str(zip_path),
                                      "--outdir", str(outdir), "--workdir", str(tmp_path),
                                      "--memory-limit", "1GB", "--threads", "1"] + list(extra))
    dwca.main()
    return outdir


def test_unknown_status_stops_the_run(monkeypatch, tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        run_main(monkeypatch, tmp_path, STATUSES)
    assert "MAYBE_LATER (1 records)" in str(stop.value)
    out = capsys.readouterr().out
    assert "Records by occurrenceStatus:" in out and "(empty)" in out
    assert not (tmp_path / "out" / "bc_occurrence.parquet").exists()


def test_nothing_kept_stops_without_writing(monkeypatch, tmp_path):
    with pytest.raises(SystemExit) as stop:
        run_main(monkeypatch, tmp_path, ["NOT_DETECTED", "ABSENT", ""])
    assert "Only 0 of the 3 records" in str(stop.value)
    assert not (tmp_path / "out" / "bc_occurrence.parquet").exists()


def test_too_few_kept_stops_and_the_limit_can_be_changed(monkeypatch, tmp_path):
    statuses = ["DETECTED", "DETECTED", "DETECTED", "ABSENT"]  # 75% kept
    (tmp_path / "a").mkdir()
    with pytest.raises(SystemExit, match="Only 3 of the 4 records"):
        run_main(monkeypatch, tmp_path / "a", statuses)
    (tmp_path / "b").mkdir()
    outdir = run_main(monkeypatch, tmp_path / "b", statuses, "--min-kept-share", "0.7")
    rows = duckdb.connect().execute(
        f"SELECT count(*) FROM read_parquet('{outdir / 'bc_occurrence.parquet'}')").fetchone()[0]
    assert rows == 3


def test_new_and_old_names_both_kept_end_to_end(monkeypatch, tmp_path):
    outdir = run_main(monkeypatch, tmp_path, ["DETECTED", "PRESENT", "DETECTED"])
    rows = duckdb.connect().execute(
        f"SELECT occurrencestatus, count(*) FROM read_parquet('{outdir / 'bc_occurrence.parquet'}') "
        f"GROUP BY 1 ORDER BY 1").fetchall()
    assert rows == [("DETECTED", 2), ("PRESENT", 1)]
