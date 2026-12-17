"""What it checks: The one-command monthly update runs the steps in order
  with the right options, writes the report and the to-review lists,
  resumes, stops on a failed step or a new Catalogue of Life release, never
  shows the GBIF password, and writes nothing outside its run folder.
Tests: backend/pipeline/monthly_gbif_bcsee.py
Test data: fake step scripts (tiny Python files that write small outputs)
  and tiny made-up tables, all in the test's own folder. No network, no
  real data.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_monthly_gbif_bcsee.py
"""

import ast
import csv
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import duckdb
import pytest

BACKEND = Path(__file__).resolve().parents[1]
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "monthly_gbif_bcsee", BACKEND / "pipeline" / "monthly_gbif_bcsee.py")
mg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mg)

OLD_KEY = "0009771-260928105237408"
NEW_KEY = "0006179-261214114630708"
SUBMITTED_KEY = "0001234-261216000000000"
PASSWORD = "s3cret-Pa55word"
EMAIL = "someone@example.org"

# Every fake step script runs this module with its own name.
FAKE_STEPS = r'''
import gzip, json, os, shutil, sys

FIX = os.environ["FAKE_FIXTURES"]


def arg(flag, default=None):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def record(name):
    with open(os.environ["FAKE_CALLS"], "a") as handle:
        handle.write(json.dumps({"step": name, "argv": sys.argv[1:],
                                 "has_password": bool(os.environ.get("GBIF_PWD")),
                                 "cwd": os.getcwd()}) + "\n")


def put(source, target):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copy(os.path.join(FIX, source), target)


def write(target, text):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w") as handle:
        handle.write(text)


def request_gbif_download():
    outdir = arg("--outdir")
    key = arg("--key") or os.environ["FAKE_NEW_KEY"]
    if os.environ.get("GBIF_PWD"):
        print("the password is " + os.environ["GBIF_PWD"] + " for " + os.environ["GBIF_EMAIL"])
    print("GBIF accepted the request. Download key: " + key)
    put("new.zip", os.path.join(outdir, key + ".zip"))
    put("new.download.json", os.path.join(outdir, key + ".download.json"))
    print("Ready: 1,000 records from 3 datasets, DOI 10.15468/dl.fake")


def fetch_col_names():
    release = arg("--release")
    folder = os.path.join(os.path.expanduser(arg("--outdir")), release)
    write(os.path.join(folder, "col_names_" + release + ".parquet"), "fake")
    write(os.path.join(folder, "col_release.json"), json.dumps({"key": int(release)}))
    print("Read 10 names in 1s")


def build_dwca_tables():
    outdir = arg("--outdir")
    zip_path = arg("--zip")
    key = os.path.basename(zip_path)[:-4]
    with open(os.path.join(os.path.dirname(zip_path), key + ".download.json")) as handle:
        recorded = json.load(handle)
    rows = int(os.environ.get("FAKE_OCC_ROWS", "1000"))
    os.makedirs(outdir, exist_ok=True)
    import duckdb
    duckdb.connect().execute(
        "COPY (SELECT 'K' || (i %% 7) AS specieskey FROM range(%d) t(i)) TO '%s' (FORMAT PARQUET)"
        % (rows, os.path.join(outdir, "bc_occurrence.parquet")))
    put("datasets_now.parquet", os.path.join(outdir, "bc_datasets.parquet"))
    write(os.path.join(outdir, "download_info.json"),
          json.dumps({"download_key": key, "col_release": recorded.get("col_release")}))
    print("Fetching BC's legal boundary from BC Geographic Warehouse (https://x)...")
    print("BC legal boundary: type=MultiPolygon, parts=2, valid=True, area(deg^2)=1")
    print("bc_occurrence:          1,000 records")
    print("bc_datasets:                3 datasets")
    print("WARNING: dataset d9 has several publishers: ['a', 'b']")


def find_duplicate_species_names():
    write(arg("--out"), "species,specieskey\nAstur cooperii,VP2T6\n")
    print("Names with more than one key: 2; rows (keys): 4")


def lookup_duplicate_species_keys():
    folder = os.path.dirname(arg("--input"))
    with open(os.path.join(folder, "duplicate_species_lookup.csv"), "w") as handle:
        handle.write("species,specieskey,record_count,error\n"
                     "Aa bb,K1,10,\nAa bb,K2,5,not in this Catalogue of Life release\n")
    cache = os.path.join(folder, "duplicate_species_lookup_cache.jsonl")
    had = os.path.exists(cache)
    with open(cache, "a") as handle:
        handle.write("{}\n")
    print("Checklist: GBIF 7ddf754f = ChecklistBank dataset "
          + os.environ.get("FAKE_LOOKUP_RELEASE", "315557"))
    print(("4" if had else "0") + " keys already in the cache, 2 to look up")


def make_species_key_merge():
    folder = os.path.dirname(arg("--lookup"))
    if os.environ.get("FAKE_MANUAL_REFUSED"):
        sys.exit(folder + "/species_key_merge_manual.csv: manual rows refused:\n"
                 "  VP2T6 -> CVW5J: the Catalogue of Life lists no synonym 64FV9")
    previous = os.path.exists(os.path.join(folder, "species_key_merge.csv"))
    with open(os.path.join(folder, "species_key_merge_manual_skipped.csv"), "w") as handle:
        handle.write("old_key,kept_key,old_name,kept_name,reason\n")
        if os.environ.get("FAKE_MANUAL_SKIPPED"):
            handle.write("VP2T6,CVW5J,Accipiter cooperii,Astur cooperii,old key gone from "
                         "Catalogue of Life release 316691 and from the records\n")
    with open(os.path.join(folder, "species_key_merge.csv"), "w") as handle:
        handle.write("old_key,kept_key,species\nVP2T6,CVW5J,Astur cooperii\n")
    with open(os.path.join(folder, "species_key_not_merged.csv"), "w") as handle:
        handle.write("species,key_1,status_1,record_count_1,authorship_1,key_2,status_2,"
                     "record_count_2,authorship_2,rule,conflict_levels,conflict_values_1,"
                     "conflict_values_2,empty_levels,author_match,year_match,reason\n"
                     "Aa bb,K1,accepted,10,,K2,,5,,both keys found,,,,,,,K2 not found\n"
                     "Cc dd,K3,accepted,7,,K4,accepted,3,,iron rule,family,F1,F2,,,,family differs\n")
    print("Merged: 1 pairs (0 automatic, 1 manual), 9 records move")
    print("Kept apart: 2 pairs")
    print("Compared with the previous" if previous else "No earlier species_key_merge.csv")


def build_species_tables():
    outdir = arg("--outdir")
    put("card_now.parquet", os.path.join(outdir, "species_card_gbif.parquet"))
    put("hex_now.parquet", os.path.join(outdir, "species_hex.parquet"))
    print("species_hex.parquet:                5 rows  1 KB")
    print("species_card_gbif.parquet:          4 rows  1 KB")


def build_hex_aggregates():
    for r in (4, 5, 6, 7):
        write(os.path.join(arg("--outdir"), "bc_hex_r%d.parquet" % r), "fake")
        os.makedirs(arg("--frontend-dir"), exist_ok=True)
        with gzip.open(os.path.join(arg("--frontend-dir"), "bc_hex_r%d.csv.gz" % r), "wt") as h:
            h.write("h3_cell,occurrences,distinct_species\n")
    print("front end total: 120 bytes (0 KB)")


def pull_bcsee():
    data = arg("--data-dir")
    write(os.path.join(data, "bcsee_raw", "SummaryExportAll.xlsx"), "fake")
    write(os.path.join(data, "bcsee_status.parquet"), "fake")
    if os.environ.get("FAKE_BCSEE_LAST_MODIFIED"):
        print("  WARNING: SummaryExportAll.xlsx: it has no Metadata sheet, so the date the "
              "province made it (source_generated) is taken from the website's Last-Modified "
              "header: 2026-10-29 (Thu, 29 Oct 2026 17:02:02 GMT).")
    print("  wrote " + data + "/bcsee_status.parquet (4 rows, 0.1 MB)")
    if os.environ.get("FAKE_BCSEE_LAST_MODIFIED"):
        print("  BCSEE export date (source_generated): 2026-10-29, from: website Last-Modified")
    else:
        print("  BCSEE export date (source_generated): 2026-05-05, from: Metadata sheet")


def match_bcsee_gbif():
    data = arg("--data-dir")
    put("match.parquet", os.path.join(data, "bcsee_gbif_match.parquet"))
    print("  4 BCSEE entries sent to GBIF (2 left out)")
    print("  1 BCSEE entries can be joined to GBIF observations (join_ok, 25.0% of those sent)")


def build_bcsee_status_display():
    data = arg("--data-dir")
    if os.environ.get("FAKE_OVERRIDE_GONE"):
        raise ValueError("bcsee_gbif_overrides.csv: 1 key(s) are not species keys of this run "
                         "(not a specieskey in species_card_gbif.parquet). After a Catalogue of "
                         "Life release change, check these rows again by hand:\n    E4: QQQQ")
    write(os.path.join(data, "bcsee_status_by_gbif_species.parquet"), "fake")
    write(os.path.join(data, "bcsee_status_by_gbif_species.csv"), "fake")
    print("  2 GBIF species in BCSEE: 1 with a shown status")


def run(name):
    record(name)
    if os.environ.get("FAKE_FAIL") == name:
        for number in range(40):
            print("line %d of %s" % (number, name))
        raise RuntimeError("fake failure")
    globals()[name]()
'''

SCRIPTS = {
    "gbif": ["request_gbif_download", "fetch_col_names", "build_dwca_tables",
             "find_duplicate_species_names", "lookup_duplicate_species_keys",
             "make_species_key_merge", "build_species_tables", "build_hex_aggregates"],
    "bcsee": ["pull_bcsee", "match_bcsee_gbif", "build_bcsee_status_display"],
}

ORDER_WITH_ZIP = ["build_dwca_tables", "find_duplicate_species_names",
                  "lookup_duplicate_species_keys", "make_species_key_merge",
                  "build_species_tables", "build_hex_aggregates", "pull_bcsee",
                  "match_bcsee_gbif", "build_bcsee_status_display"]


def parquet(path, sql):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"COPY ({sql}) TO '{path}' (FORMAT PARQUET)")
    con.close()


def make_zip(path, occurrence_text, n_datasets=2):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("occurrence.txt", occurrence_text)
        archive.writestr("verbatim.txt", "v" * 500)
        archive.writestr("multimedia.txt", "m" * 300)
        archive.writestr("metadata.xml", "<x/>")
        for number in range(n_datasets):
            archive.writestr(f"dataset/d{number}.xml", "<eml/>")


def card_sql(rows):
    values = ", ".join(
        f"('{k}', '{n}', {c}, {('NULL' if i is None else repr(i))}, "
        f"'COL26.6 XR (ChecklistBank 315557)')" for k, n, c, i in rows)
    return ("SELECT * FROM (VALUES " + values + ") AS t(specieskey, scientificname, "
            "record_count, image_identifier, col_release)")


class Setup(object):
    """The test's folders: a data root with the flat October files, the
    fake step scripts, and the fixtures they copy."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.root = tmp_path / "data"
        self.fakes = tmp_path / "fakes"
        self.fix = tmp_path / "fixtures"
        self.calls_path = tmp_path / "calls.jsonl"
        self.monkeypatch = monkeypatch
        for folder in ("gbif", "bcsee"):
            (self.fakes / folder).mkdir(parents=True)
            for name in SCRIPTS[folder]:
                (self.fakes / folder / f"{name}.py").write_text(
                    "import sys\nsys.path.insert(0, %r)\nimport fake_steps\n"
                    "fake_steps.run(%r)\n" % (str(self.fakes), name))
        (self.fakes / "fake_steps.py").write_text(FAKE_STEPS)
        (self.fakes / "bcsee" / "bcsee_gbif_overrides.csv").write_text(
            "element_code,gbif_species_key,source,note\nE4,QQQQ,test,checked\n")
        monkeypatch.setattr(mg, "PIPELINE_DIR", self.fakes)
        monkeypatch.setenv("FAKE_FIXTURES", str(self.fix))
        monkeypatch.setenv("FAKE_CALLS", str(self.calls_path))
        monkeypatch.setenv("FAKE_NEW_KEY", SUBMITTED_KEY)
        for name in ("GBIF_USER", "GBIF_PWD", "GBIF_EMAIL", "FAKE_FAIL",
                     "FAKE_MANUAL_REFUSED", "FAKE_OVERRIDE_GONE", "FAKE_LOOKUP_RELEASE",
                     "FAKE_OCC_ROWS", "FAKE_MANUAL_SKIPPED", "FAKE_BCSEE_LAST_MODIFIED"):
            monkeypatch.delenv(name, raising=False)
        self.make_previous_flat()
        self.make_fixtures()
        self.new_zip = self.root / "gbif_dwca" / f"{NEW_KEY}.zip"
        self.make_new_download(self.new_zip)

    def make_previous_flat(self):
        root = self.root
        make_zip(root / "gbif_dwca" / f"{OLD_KEY}.zip", "o" * 2000, n_datasets=3)
        (root / "gbif_dwca" / f"{OLD_KEY}.download.json").write_text(json.dumps({
            "download_key": OLD_KEY, "total_records": 42793548, "number_datasets": 3,
            "size_bytes": os.path.getsize(root / "gbif_dwca" / f"{OLD_KEY}.zip")}))
        tables = root / "gbif_tables"
        tables.mkdir(parents=True)
        (tables / "download_info.json").write_text(json.dumps({"download_key": OLD_KEY}))
        parquet(tables / "bc_occurrence.parquet",
                "SELECT 'K' || (i % 7) AS specieskey FROM range(1000) t(i)")
        parquet(tables / "species_merged" / "species_card_gbif.parquet", card_sql([
            ("A", "Alpha a", 100, "imgA"), ("B", "Beta b", 50, "imgB"),
            ("C", "Gamma c", 30, None), ("X", "Astur cooperii", 14000, "imgX")]))
        parquet(tables / "bc_datasets.parquet",
                "SELECT * FROM (VALUES ('d1', 'One', 5000), ('d2', 'Two', 20000), "
                "('d3', 'Three', 300), ('d4', 'Four', 0)) AS t(datasetkey, title, "
                "bc_record_count)")
        (tables / "duplicate_species_lookup_cache.jsonl").write_text("{}\n{}\n")
        (tables / "species_key_merge.csv").write_text("old_key,kept_key,species\n")
        col = root / "col" / "315557"
        col.mkdir(parents=True)
        (col / "col_names_315557.parquet").write_text("fake")
        (col / "col_release.json").write_text("{}")
        parquet(root / "bcsee_gbif_match.parquet",
                "SELECT * FROM (VALUES ('E1', true), ('E2', true)) AS t(element_code, join_ok)")

    def make_fixtures(self):
        fix = self.fix
        parquet(fix / "card_now.parquet", card_sql([
            ("A", "Alpha a", 100, None), ("B", "Beta b", 50, "imgB"),
            ("D", "Delta d", 2000, None), ("X", "Astur cooperii", 14000, "imgX")]))
        parquet(fix / "hex_now.parquet",
                "SELECT * FROM (VALUES ('X', 2024, 13000), ('X', 2024, 2), ('X', 2025, 642), "
                "('A', 2024, 10), ('A', 2025, 5)) AS t(specieskey, year, occurrences)")
        parquet(fix / "datasets_now.parquet",
                "SELECT * FROM (VALUES ('d1', 'One', 5000), ('d2', 'Two', 15000)) "
                "AS t(datasetkey, title, bc_record_count)")
        parquet(fix / "match.parquet",
                "SELECT * FROM (VALUES "
                "('E1', 'Alpha a', 'Vertebrate Animal', 'EXACT', 'ACCEPTED', 'A', 'Alpha a', true, false), "
                "('E2', 'Betta b', 'Vascular Plant', 'VARIANT', 'ACCEPTED', 'B', 'Beta b', false, true), "
                "('E3', 'Cottus sp. 9', 'Vertebrate Animal', 'HIGHERRANK', NULL, NULL, NULL, false, false), "
                "('E4', 'Delta x', 'Vascular Plant', 'NONE', NULL, NULL, NULL, false, false)"
                ") AS t(element_code, scientific_name, name_category, gbif_match_type, "
                "gbif_status, gbif_species_key, gbif_scientific_name, join_ok, needs_review)")

    def make_new_download(self, zip_path, release=315557, records=42092995, size=None):
        make_zip(zip_path, "o" * 2200, n_datasets=2)
        info = {"download_key": zip_path.name[:-4], "doi": "10.15468/dl.fake",
                "created": "2026-12-14T10:00:00+00:00", "total_records": records,
                "number_datasets": 2,
                "size_bytes": size if size is not None else os.path.getsize(zip_path),
                "col_release": {"checklistbank_key": release} if release else None}
        zip_path.with_name(zip_path.name[:-4] + ".download.json").write_text(json.dumps(info))
        # The same files are what the fake step 1 "downloads".
        self.fix.mkdir(parents=True, exist_ok=True)
        (self.fix / "new.zip").write_bytes(zip_path.read_bytes())
        (self.fix / "new.download.json").write_text(json.dumps(info))

    def calls(self):
        if not self.calls_path.exists():
            return []
        return [json.loads(line) for line in self.calls_path.read_text().splitlines()]

    def run_dir(self):
        return self.root / "monthly" / dt.date.today().isoformat()

    def snapshot(self):
        out = {}
        for path in self.root.rglob("*"):
            if path.is_file():
                out[path] = hashlib.sha256(path.read_bytes()).hexdigest()
        return out

    def zip_args(self):
        return ["--zip", str(self.new_zip), "--previous-flat", str(self.root),
                "--data-root", str(self.root), "--min-free-gb", "0"]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    return Setup(tmp_path, monkeypatch)


def report_text(run_dir):
    return (run_dir / "report.md").read_text()


def read_rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


# ---------------------------------------------------------------------------


def test_script_parses_as_python_3_9():
    source = (BACKEND / "pipeline" / "monthly_gbif_bcsee.py").read_text()
    ast.parse(source, feature_version=(3, 9))
    assert "—" not in source and "–" not in source


def test_dry_run_prints_every_command_and_writes_nothing(setup, capsys):
    before = setup.snapshot()
    assert mg.main(setup.zip_args() + ["--dry-run"]) == 0
    out = capsys.readouterr().out
    run_dir = setup.run_dir()
    assert f"Run folder:   {run_dir} (would be made)" in out
    assert "skipped: the zip was given with --zip" in out
    assert "315557" in out and "the Catalogue of Life folder in use" in out
    assert f"skipped: {setup.root / 'col' / '315557' / 'col_names_315557.parquet'}" in out
    for name in ORDER_WITH_ZIP:
        assert f"{name}.py" in out
    positions = [out.index(f"{name}.py") for name in ORDER_WITH_ZIP]
    assert positions == sorted(positions)
    assert f"--data-dir {run_dir / 'bcsee'} --refresh" in out
    assert "--memory-limit 8GB --threads 4" in out
    assert setup.snapshot() == before
    assert not run_dir.exists()
    assert setup.calls() == []


def test_full_run_order_options_and_report(setup, capsys):
    before = setup.snapshot()
    assert mg.main(setup.zip_args()) == 0
    run_dir = setup.run_dir()
    calls = setup.calls()
    assert [c["step"] for c in calls] == ORDER_WITH_ZIP
    by_step = {c["step"]: c["argv"] for c in calls}
    assert all(c["cwd"] == str(BACKEND) for c in calls)
    assert not any(c["has_password"] for c in calls)

    tables = str(run_dir / "gbif_tables")
    assert by_step["build_dwca_tables"] == [
        "--zip", str(setup.new_zip), "--outdir", tables, "--workdir", str(run_dir / "tmp"),
        "--memory-limit", "8GB", "--threads", "4"]
    for step in ("find_duplicate_species_names", "build_species_tables", "build_hex_aggregates"):
        argv = by_step[step]
        assert argv[argv.index("--temp-dir") + 1] == str(run_dir / "tmp")
        assert argv[argv.index("--memory-limit") + 1] == "8GB"
    assert by_step["lookup_duplicate_species_keys"] == [
        "--input", tables + "/duplicate_species_names.csv"]
    col = str(setup.root / "col" / "315557" / "col_names_315557.parquet")
    assert by_step["make_species_key_merge"] == [
        "--lookup", tables + "/duplicate_species_lookup.csv", "--col-names", col,
        "--occurrence", tables + "/bc_occurrence.parquet"]
    assert "--col-release" in by_step["build_species_tables"]
    for step in ("pull_bcsee", "match_bcsee_gbif", "build_bcsee_status_display"):
        argv = by_step[step]
        assert argv[argv.index("--data-dir") + 1] == str(run_dir / "bcsee")
    assert "--refresh" in by_step["pull_bcsee"] and "--refresh" in by_step["match_bcsee_gbif"]

    # Every step has a .done file and a log; tmp is gone; the site files are there.
    for step in mg.STEPS:
        assert (run_dir / "logs" / f"{step.label}.log").exists()
        assert (run_dir / "steps" / f"{step.label}.done").exists()
    assert "skipped:" in (run_dir / "steps" / "01_download.done").read_text()
    assert "skipped:" in (run_dir / "steps" / "03_col_names.done").read_text()
    assert not (run_dir / "tmp").exists()
    manifest = (run_dir / "site_files" / "MANIFEST.txt").read_text().splitlines()
    assert len(manifest) == 1 + 8
    for r in (4, 5, 6, 7):
        assert (run_dir / "site_files" / "frontend_public_data" / f"bc_hex_r{r}.csv.gz").exists()
    assert any(line.startswith("species_card_gbif.parquet\t") and "8 species_tables" in line
               for line in manifest)

    report = report_text(run_dir)
    assert report.splitlines()[2] == mg.ENDED_WELL_LINE
    assert NEW_KEY in report and "https://doi.org/10.15468/dl.fake" in report
    assert "records kept 1,000" in report
    assert "merged 1 (1 by hand); kept apart 2" in report
    assert "WARNING: dataset d9 has several publishers" in report
    assert "A smaller zip alone is not a problem" in report
    assert "duplicate_species_lookup_cache.jsonl" in report  # copied from the previous run
    assert "section 3.8 of Part 1 of the monthly update guide" in report
    assert "monthly-update/1-lab-server-gbif-bcsee.md" in report
    assert "no copy route" not in report
    assert "—" not in report
    # The previous run's cache and merge list were copied in before 4b and 5.
    assert "4 keys already in the cache" in (run_dir / "logs" / "06_duplicate_lookup.log").read_text()
    assert "Compared with the previous" in (run_dir / "logs" / "07_key_merge.log").read_text()

    # Nothing outside RUN was written or changed.
    after = setup.snapshot()
    for path, digest in before.items():
        assert after[path] == digest, path
    for path in set(after) - set(before):
        assert run_dir in path.parents, path


def test_comparisons_and_review_lists(setup):
    assert mg.main(setup.zip_args()) == 0
    review = setup.run_dir() / "to_review"
    rows = lambda name: read_rows(review / f"{name}.csv")  # noqa: E731
    assert [r["specieskey"] for r in rows("species_gone")] == ["C"]
    assert [r["specieskey"] for r in rows("species_new")] == ["D"]
    assert [r["specieskey"] for r in rows("species_lost_image")] == ["A"]
    assert [r["datasetkey"] for r in rows("datasets_left")] == ["d3"]
    fell = rows("datasets_fell")
    assert [(r["datasetkey"], r["records_before"], r["records_now"]) for r in fell] == [
        ("d2", "20000", "15000")]
    year = rows("species_year_fell")
    assert [(r["specieskey"], r["records_year_before"], r["records_latest_year"])
            for r in year] == [("X", "13002", "642")]
    assert [r["rule"] for r in rows("species_keys_not_merged")] == ["both keys found", "iron rule"]
    assert [r["specieskey"] for r in rows("lookup_errors")] == ["K2"]
    not_joined = rows("bcsee_not_joined")
    assert [r["element_code"] for r in not_joined] == ["E2", "E3"]  # E4 is overridden
    assert not_joined[0]["why"].startswith("close spelling")
    assert not_joined[1]["why"] == "GBIF gave no species key"
    # Empty lists get "none" and no CSV.
    assert not (review / "hand_rows_no_longer_match.csv").exists()
    report = report_text(setup.run_dir())
    assert "- Hand-kept rows that no longer match: none." in report
    assert "Species with a card: 4 before, 4 now; 1 gone, 1 new." in report
    compared = report.split("## Compared with the previous run")[1].split("## Within this run")[0]
    within = report.split("## Within this run")[1].split("## To review")[0]
    assert "2025" not in compared
    assert "the two latest complete years, 2024 and 2025, not this run with the previous" in within
    assert "fell by more than 50% and 1,000 records from 2024 to 2025: 1." in within
    assert ("- Species whose records fell by more than 50% and 1,000 records between the two "
            "latest complete years of this run: **1**, in to_review/species_year_fell.csv.") in report
    assert "BCSEE entries joined to a GBIF species: 1 now, 2 before." in report


def test_records_fall_goes_to_review(setup):
    # The fixture is the December 2026 case: 42,793,548 -> 42,092,995 records
    # while occurrence.txt grew and the zip shrank.
    assert mg.main(setup.zip_args()) == 0
    rows = read_rows(setup.run_dir() / "to_review" / "download_records_fell.csv")
    assert rows[0]["previous"] == "42793548" and rows[0]["now"] == "42092995"
    report = report_text(setup.run_dir())
    assert "**The record count fell by 1.64%**" in report
    assert "Here occurrence.txt grew, so the smaller zip is not a sign of missing records" in report
    assert "- Download: the record count fell by more than 1%: **1**" in report


def test_small_record_change_is_not_for_review(setup):
    setup.make_new_download(setup.new_zip, records=42500000)
    assert mg.main(setup.zip_args()) == 0
    assert not (setup.run_dir() / "to_review" / "download_records_fell.csv").exists()
    report = report_text(setup.run_dir())
    assert "- Download: the record count fell by more than 1%: none." in report
    assert "The record count changed by -0.69%" in report


def test_failing_step_writes_report_and_resume_works(setup, monkeypatch):
    monkeypatch.setenv("FAKE_FAIL", "build_species_tables")
    assert mg.main(setup.zip_args()) == mg.EXIT_STEP_FAILED
    run_dir = setup.run_dir()
    report = report_text(run_dir)
    assert "**Result:** failed at step 8 (species_tables)" in report
    assert "line 39 of build_species_tables" in report
    assert "line 9 of build_species_tables" not in report  # only the last 30 lines
    assert "RuntimeError: fake failure" in report
    resume = f"--run-dir {run_dir} --from-step 8"
    assert resume in report
    assert not (run_dir / "steps" / "08_species_tables.done").exists()
    assert (run_dir / "steps" / "07_key_merge.done").exists()
    assert (run_dir / "tmp").exists()  # kept: the run did not end well

    monkeypatch.delenv("FAKE_FAIL")
    setup.calls_path.unlink()
    assert mg.main(["--run-dir", str(run_dir), "--from-step", "8"]) == 0
    assert [c["step"] for c in setup.calls()] == ORDER_WITH_ZIP[4:]
    assert report_text(run_dir).splitlines()[2] == mg.ENDED_WELL_LINE


def test_resume_without_from_step_goes_on_from_first_missing_step(setup, monkeypatch):
    monkeypatch.setenv("FAKE_FAIL", "pull_bcsee")
    assert mg.main(setup.zip_args()) == 1
    monkeypatch.delenv("FAKE_FAIL")
    setup.calls_path.unlink()
    assert mg.main(["--run-dir", str(setup.run_dir())]) == 0
    assert [c["step"] for c in setup.calls()] == ORDER_WITH_ZIP[6:]


def test_bcsee_date_from_last_modified_after_resume_at_step_10(setup, monkeypatch):
    """Like the run of 2026-12-17: step 10 fails (the province's file lost
    its Metadata sheet), the code is fixed, and the run goes on from step
    10. The report gives the BCSEE date and where it came from, and lists
    the WARNING under "Problems met"; the failed attempt's traceback is
    not listed any more."""
    monkeypatch.setenv("FAKE_FAIL", "pull_bcsee")
    assert mg.main(setup.zip_args()) == mg.EXIT_STEP_FAILED
    run_dir = setup.run_dir()
    report = report_text(run_dir)
    assert "**Result:** failed at step 10 (bcsee_pull)" in report
    assert "BCSEE export date" not in report
    assert f"--run-dir {run_dir} --from-step 10" in report

    monkeypatch.delenv("FAKE_FAIL")
    monkeypatch.setenv("FAKE_BCSEE_LAST_MODIFIED", "1")
    setup.calls_path.unlink()
    assert mg.main(["--run-dir", str(run_dir), "--from-step", "10"]) == 0
    assert [c["step"] for c in setup.calls()] == ORDER_WITH_ZIP[6:]
    report = report_text(run_dir)
    assert report.splitlines()[2] == mg.ENDED_WELL_LINE
    assert ("- BCSEE export date (source_generated): 2026-10-29, from the website's "
            "Last-Modified header, because the province's file has no Metadata sheet") in report
    assert "BCSEE entries 4; export date 2026-10-29 (from website Last-Modified)" in report
    problems = report.split("## Problems met")[1].split("## Site files")[0]
    assert "- Step 10 bcsee_pull (1 line(s)):" in problems
    assert "WARNING: SummaryExportAll.xlsx: it has no Metadata sheet" in problems
    assert "fake failure" not in problems


def test_bcsee_date_from_metadata_sheet_in_report(setup):
    assert mg.main(setup.zip_args()) == 0
    report = report_text(setup.run_dir())
    assert "- BCSEE export date (source_generated): 2026-05-05, from the Metadata sheet" in report
    problems = report.split("## Problems met")[1].split("## Site files")[0]
    assert "bcsee_pull" not in problems


def test_from_step_needs_the_earlier_done_files(setup, monkeypatch):
    monkeypatch.setenv("FAKE_FAIL", "find_duplicate_species_names")
    assert mg.main(setup.zip_args()) == 1
    with pytest.raises(SystemExit) as stop:
        mg.main(["--run-dir", str(setup.run_dir()), "--from-step", "8"])
    message = str(stop.value)
    assert "05_duplicate_names, 06_duplicate_lookup, 07_key_merge" in message
    assert "Start at step 5 instead" in message


def test_failed_boundary_download_names_the_service(setup, monkeypatch):
    monkeypatch.setenv("FAKE_FAIL", "build_dwca_tables")
    assert mg.main(setup.zip_args()) == 1
    report = report_text(setup.run_dir())
    assert "BC Geographic Warehouse" in report


def test_size_check_stops_before_building(setup):
    setup.make_new_download(setup.new_zip, size=999)
    assert mg.main(setup.zip_args()) == 1
    report = report_text(setup.run_dir())
    assert "**Result:** failed at step 2 (download_checks)" in report
    assert "GBIF says 999" in report
    assert "build_dwca_tables" not in [c["step"] for c in setup.calls()]


def test_col_release_stop_and_accept(setup):
    setup.make_new_download(setup.new_zip, release=999999)
    assert mg.main(setup.zip_args()) == mg.EXIT_COL_RELEASE
    run_dir = setup.run_dir()
    report = report_text(run_dir)
    assert "**Result:** stopped at step 2 (download_checks)" in report
    assert "## The Catalogue of Life release changed" in report
    assert "- Previous run: 315557" in report and "- This download: 999999" in report
    assert "the Catalogue of Life folder in use" in report
    command = f"--run-dir {run_dir} --from-step 2 --accept-col-release 999999"
    assert command in report
    assert setup.calls() == []

    assert mg.main(["--run-dir", str(run_dir), "--from-step", "2",
                    "--accept-col-release", "999999"]) == 0
    steps = [c["step"] for c in setup.calls()]
    assert steps[0] == "fetch_col_names"  # 999999's names are not there yet
    assert (setup.root / "col" / "999999" / "col_names_999999.parquet").exists()
    report = report_text(run_dir)
    assert report.splitlines()[2] == mg.ENDED_WELL_LINE
    assert "**The Catalogue of Life release changed** (315557 to 999999)" in report


def test_wrong_accepted_release_still_stops(setup):
    setup.make_new_download(setup.new_zip, release=999999)
    args = setup.zip_args() + ["--accept-col-release", "888888"]
    assert mg.main(args) == mg.EXIT_COL_RELEASE
    assert "--accept-col-release 888888 was given" in report_text(setup.run_dir())


def test_lookup_release_differs_is_reported(setup, monkeypatch):
    monkeypatch.setenv("FAKE_LOOKUP_RELEASE", "320000")
    assert mg.main(setup.zip_args()) == 0
    assert "Step 4b looked keys up in Catalogue of Life release 320000" in report_text(
        setup.run_dir())


def test_free_space_check(setup):
    args = setup.zip_args()
    args[args.index("--min-free-gb") + 1] = "1000000000"
    assert mg.main(args) == 1
    report = report_text(setup.run_dir())
    assert "Not enough free disk space" in report
    assert "build_dwca_tables" not in [c["step"] for c in setup.calls()]


def test_hand_rows_refused_go_to_review(setup, monkeypatch):
    monkeypatch.setenv("FAKE_MANUAL_REFUSED", "1")
    assert mg.main(setup.zip_args()) == 1
    rows = read_rows(setup.run_dir() / "to_review" / "hand_rows_no_longer_match.csv")
    assert rows == [{"file": "species_key_merge_manual.csv", "row": "VP2T6 -> CVW5J",
                     "problem": "the Catalogue of Life lists no synonym 64FV9"}]


def test_override_keys_gone_go_to_review(setup, monkeypatch):
    monkeypatch.setenv("FAKE_OVERRIDE_GONE", "1")
    assert mg.main(setup.zip_args()) == 1
    rows = read_rows(setup.run_dir() / "to_review" / "hand_rows_no_longer_match.csv")
    assert rows[0]["file"] == "bcsee_gbif_overrides.csv" and rows[0]["row"] == "E4"


# ---------------------------------------------------------------------------
# The GBIF login


def write_credentials(path, mode):
    path.write_text(f"USER=lucia_test\nPASSWORD={PASSWORD}\nEMAIL={EMAIL}\n")
    os.chmod(path, mode)


def test_credentials_file_600_accepted(tmp_path, monkeypatch):
    for name in ("GBIF_USER", "GBIF_PWD", "GBIF_EMAIL"):
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "creds"
    write_credentials(path, 0o600)
    values, source = mg.load_credentials(path)
    assert values == {"user": "lucia_test", "password": PASSWORD, "email": EMAIL}
    assert str(path) in source


def test_credentials_file_644_refused(tmp_path, monkeypatch):
    for name in ("GBIF_USER", "GBIF_PWD", "GBIF_EMAIL"):
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "creds"
    write_credentials(path, 0o644)
    with pytest.raises(mg.CredentialsError) as error:
        mg.load_credentials(path)
    assert f"chmod 600 {path}" in str(error.value)
    assert "644" in str(error.value)
    assert PASSWORD not in str(error.value)


def test_credentials_from_environment_first(tmp_path, monkeypatch):
    monkeypatch.setenv("GBIF_USER", "env_user")
    monkeypatch.setenv("GBIF_PWD", "env_pwd")
    monkeypatch.setenv("GBIF_EMAIL", "env@example.org")
    values, source = mg.load_credentials(tmp_path / "missing")
    assert values["user"] == "env_user" and "environment" in source


def test_new_download_password_never_shown_or_saved(setup, capsys):
    creds = setup.tmp / "creds"
    write_credentials(creds, 0o600)
    args = ["--credentials", str(creds), "--previous-flat", str(setup.root),
            "--data-root", str(setup.root), "--min-free-gb", "0"]
    assert mg.main(args) == 0
    calls = setup.calls()
    assert calls[0]["step"] == "request_gbif_download" and calls[0]["has_password"]
    assert not any(c["has_password"] for c in calls[1:])
    assert calls[0]["argv"][:4] == ["--wkt", str(mg.WKT_PATH), "--outdir",
                                    str(setup.root / "gbif_dwca")]
    out = capsys.readouterr()
    assert PASSWORD not in out.out + out.err and EMAIL not in out.out + out.err
    run_dir = setup.run_dir()
    for path in list(setup.root.rglob("*")) + [setup.calls_path]:
        if path.is_file():
            data = path.read_bytes()
            assert PASSWORD.encode() not in data, path
            assert EMAIL.encode() not in data, path
    log = (run_dir / "logs" / "01_download.log").read_text()
    assert "the password is *** for ***" in log
    info = json.loads((run_dir / "run_info.json").read_text())
    assert info["key"] == SUBMITTED_KEY
    assert "user lucia_test" in report_text(run_dir)


def test_new_download_refuses_open_credentials_file(setup):
    creds = setup.tmp / "creds"
    write_credentials(creds, 0o644)
    args = ["--credentials", str(creds), "--previous-flat", str(setup.root),
            "--data-root", str(setup.root)]
    with pytest.raises(SystemExit) as stop:
        mg.main(args)
    assert "chmod 600" in str(stop.value)
    assert not setup.run_dir().exists()


def test_resume_after_submission_uses_the_key(setup, monkeypatch):
    creds = setup.tmp / "creds"
    write_credentials(creds, 0o600)
    monkeypatch.setenv("FAKE_FAIL", "build_dwca_tables")
    args = ["--credentials", str(creds), "--previous-flat", str(setup.root),
            "--data-root", str(setup.root), "--min-free-gb", "0"]
    assert mg.main(args) == 1
    monkeypatch.delenv("FAKE_FAIL")
    setup.calls_path.unlink()
    assert mg.main(["--run-dir", str(setup.run_dir()), "--from-step", "1"]) == 0
    first = setup.calls()[0]
    assert first["step"] == "request_gbif_download"
    assert first["argv"][-2:] == ["--key", SUBMITTED_KEY] and not first["has_password"]


# ---------------------------------------------------------------------------
# The previous run


def make_run(root, name, result):
    folder = root / "monthly" / name
    folder.mkdir(parents=True)
    (folder / "report.md").write_text(f"# Monthly GBIF and BCSEE update\n\n{result}\n")
    return folder


def test_previous_run_is_newest_that_ended_well(tmp_path):
    make_run(tmp_path, "2026-11-01", mg.ENDED_WELL_LINE)
    chosen = make_run(tmp_path, "2026-12-01", mg.ENDED_WELL_LINE)
    make_run(tmp_path, "2026-12-01_2", "**Result:** failed at step 4 (gbif_tables).")
    make_run(tmp_path, "2026-12-05", "**Result:** stopped at step 2 (download_checks).")
    (tmp_path / "monthly" / "notes").mkdir()
    assert mg.find_previous_run(tmp_path) == chosen
    newer = make_run(tmp_path, "2026-12-10_3", mg.ENDED_WELL_LINE)
    assert mg.find_previous_run(tmp_path) == newer
    assert mg.find_previous_run(tmp_path, exclude=newer) == chosen


def test_new_run_folder_gets_a_number_when_taken(tmp_path):
    assert mg.new_run_dir(tmp_path, "2026-12-17") == tmp_path / "monthly" / "2026-12-17"
    (tmp_path / "monthly" / "2026-12-17").mkdir(parents=True)
    (tmp_path / "monthly" / "2026-12-17_2").mkdir()
    assert mg.new_run_dir(tmp_path, "2026-12-17") == tmp_path / "monthly" / "2026-12-17_3"


def test_no_previous_run_stops_with_advice(setup):
    with pytest.raises(SystemExit) as stop:
        mg.main(["--zip", str(setup.new_zip), "--data-root", str(setup.root)])
    assert f"--previous-flat {setup.root}" in str(stop.value)


def test_second_run_compares_with_the_first(setup):
    assert mg.main(setup.zip_args()) == 0
    first = setup.run_dir()
    info = mg.previous_download({"kind": "monthly", "path": str(first)})
    assert info["col_release"] == 315557 and info["key"] == NEW_KEY
    assert info["sizes"]["occurrence.txt"] == 2200
    setup.calls_path.unlink()
    assert mg.main(["--zip", str(setup.new_zip), "--data-root", str(setup.root),
                    "--min-free-gb", "0"]) == 0
    second = first.with_name(first.name + "_2")
    report = report_text(second)
    assert f"Previous run: {first} (monthly)" in report
    assert "Catalogue of Life release: 315557, the same as the previous run." in report


def test_flat_previous_release_from_the_col_folder(setup):
    info = mg.previous_download({"kind": "flat", "path": str(setup.root)})
    assert info["key"] == OLD_KEY
    assert info["total_records"] == 42793548
    assert info["col_release"] == 315557
    assert "the Catalogue of Life folder in use" in info["col_release_source"]
    assert info["sizes"]["occurrence.txt"] == 2000 and info["n_dataset_xml"] == 3


# ---------------------------------------------------------------------------
# Going on with a run: the line to paste, and runs made by the first version

from monthly_old_run_files import OLD_RUN_FILES  # noqa: E402


def resume_lines(run_dir, step, log_dir, extra=""):
    """The two command lines the script should give to go on from `step`."""
    options = f"--run-dir {mg.shell_path(run_dir)} --from-step {step}{extra}"
    start = f"cd {mg.shell_path(BACKEND)} && "
    log = mg.shell_path(Path(log_dir) / f"monthly_{Path(run_dir).name}_from_step_{step}.log")
    return (f"{start}nohup python -u pipeline/monthly_gbif_bcsee.py {options} > {log} 2>&1 &",
            f"{start}python -u pipeline/monthly_gbif_bcsee.py {options}", log)


def test_failed_run_gives_a_line_ready_to_paste(setup, monkeypatch, capsys):
    logs = setup.tmp / "my logs"
    logs.mkdir()
    monkeypatch.setattr(mg, "current_log_dir", lambda: str(logs))
    monkeypatch.setenv("FAKE_FAIL", "build_species_tables")
    assert mg.main(setup.zip_args()) == mg.EXIT_STEP_FAILED
    run_dir = setup.run_dir()
    line, plain, log = resume_lines(run_dir, 8, logs)
    assert "'" in log  # the space in "my logs" is quoted
    report = report_text(run_dir)
    top = report.split("## Steps")[0]
    assert line in top and plain in top
    assert ('First turn on the environment: eval "$(conda shell.bash hook)" then conda '
            f"activate bcbn. Check progress with: tail -f {log}") in top
    out = capsys.readouterr().out
    end = out[out.index("FAILED at step 8"):]
    assert line in end and plain in end and "conda activate bcbn" in end
    info = json.loads((run_dir / "run_info.json").read_text())
    assert info["stop"]["resume"] == line
    # Under the line to paste: no need to start over.
    assert f"  {line}\n{mg.RESUME_NOTE}\n" in end
    assert f"{line}\n```\n\n{mg.RESUME_NOTE}\n" in top


def test_a_run_that_ended_well_says_copy_then_part_2_not_deploy(setup, capsys):
    assert mg.main(setup.zip_args()) == mg.EXIT_ENDED_WELL
    out = capsys.readouterr().out
    end = out[out.index("Ended well. Report:"):]
    assert mg.NEXT_AFTER_PART_1 in end
    assert "Don't deploy yet" in mg.NEXT_AFTER_PART_1
    site = report_text(setup.run_dir()).split("## Site files")[1]
    assert mg.NEXT_AFTER_PART_1 in site


def test_resume_line_uses_the_usual_log_folder_when_output_is_not_a_file(setup, monkeypatch):
    monkeypatch.setattr(mg, "current_log_dir", lambda: None)
    monkeypatch.setenv("FAKE_FAIL", "build_species_tables")
    assert mg.main(setup.zip_args()) == 1
    run_dir = setup.run_dir()
    line, _, _ = resume_lines(run_dir, 8, Path(os.path.expanduser("~")) / "bcbn" / "logs")
    assert f"> ~/bcbn/logs/monthly_{run_dir.name}_from_step_8.log 2>&1 &" in line
    assert line in report_text(run_dir)


def test_col_stop_gives_a_line_with_the_new_release(setup, monkeypatch, capsys):
    monkeypatch.setattr(mg, "current_log_dir", lambda: None)
    setup.make_new_download(setup.new_zip, release=999999)
    assert mg.main(setup.zip_args()) == mg.EXIT_COL_RELEASE
    run_dir = setup.run_dir()
    line, plain, _ = resume_lines(run_dir, 2, Path(os.path.expanduser("~")) / "bcbn" / "logs",
                                  " --accept-col-release 999999")
    report = report_text(run_dir)
    assert line in report.split("## The Catalogue of Life release changed")[0]
    assert plain in report
    assert "use the line at the top of this report: it gives --accept-col-release 999999" in report
    out = capsys.readouterr().out
    assert line in out[out.index("STOPPED:"):]
    assert f"  {line}\n{mg.RESUME_NOTE}\n" in out
    assert mg.RESUME_NOTE in report.split("## The Catalogue of Life release changed")[0]


def test_current_log_dir_finds_the_log_file(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    code = ("import importlib.util, sys\n"
            "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
            "m = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(m)\n"
            "print(m.current_log_dir())\n")
    script = str(BACKEND / "pipeline" / "monthly_gbif_bcsee.py")
    with open(logs / "run.log", "w") as out:
        subprocess.run([sys.executable, "-c", code, script], stdout=out, check=True)
    assert (logs / "run.log").read_text().strip() == os.path.realpath(logs)
    piped = subprocess.run([sys.executable, "-c", code, script], stdout=subprocess.PIPE,
                           universal_newlines=True, check=True)
    assert piped.stdout.strip() == "None"


def put_old_run_files(setup, case, run_dir):
    """Replace the run folder's bookkeeping files with the ones the first
    version wrote for the same run."""
    shutil.rmtree(str(run_dir / "steps"))
    for name in ("run_info.json", "download_check.json", "report.md"):
        if (run_dir / name).exists():
            (run_dir / name).unlink()
    for name, text in OLD_RUN_FILES[case].items():
        text = (text.replace("{RUN}", str(run_dir)).replace("{TMP}", str(setup.tmp))
                .replace("{PYTHON}", sys.executable).replace("{BACKEND}", str(BACKEND)))
        path = run_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def test_run_failed_with_the_first_version_resumes(setup, monkeypatch):
    # The step outputs come from the fake steps, the same with both versions;
    # the bookkeeping files are then the ones the first version wrote.
    monkeypatch.setenv("FAKE_FAIL", "build_species_tables")
    assert mg.main(setup.zip_args()) == 1
    monkeypatch.delenv("FAKE_FAIL")
    run_dir = setup.run_dir()
    put_old_run_files(setup, "failed", run_dir)
    assert "extra" not in json.loads((run_dir / "run_info.json").read_text())["stop"]

    # Its report, written again by the new version, gives the new line.
    monkeypatch.setattr(mg, "current_log_dir", lambda: None)
    run = mg.existing_run(mg.parse_args(["--run-dir", str(run_dir)]))
    mg.write_report(run)
    line, _, _ = resume_lines(run_dir, 8, Path(os.path.expanduser("~")) / "bcbn" / "logs")
    assert line in report_text(run_dir)

    setup.calls_path.unlink()
    assert mg.main(["--run-dir", str(run_dir), "--from-step", "8"]) == 0
    assert [c["step"] for c in setup.calls()] == ORDER_WITH_ZIP[4:]
    report = report_text(run_dir)
    assert report.splitlines()[2] == mg.ENDED_WELL_LINE
    assert "## Within this run" in report


def test_run_stopped_with_the_first_version_resumes(setup, monkeypatch):
    setup.make_new_download(setup.new_zip, release=999999)
    assert mg.main(setup.zip_args()) == mg.EXIT_COL_RELEASE
    run_dir = setup.run_dir()
    put_old_run_files(setup, "col", run_dir)
    assert not (run_dir / "steps" / "02_download_checks.done").exists()

    monkeypatch.setattr(mg, "current_log_dir", lambda: None)
    run = mg.existing_run(mg.parse_args(["--run-dir", str(run_dir)]))
    mg.write_report(run)
    line, _, _ = resume_lines(run_dir, 2, Path(os.path.expanduser("~")) / "bcbn" / "logs",
                              " --accept-col-release 999999")
    assert line in report_text(run_dir)

    assert mg.main(["--run-dir", str(run_dir), "--from-step", "2",
                    "--accept-col-release", "999999"]) == 0
    assert setup.calls()[0]["step"] == "fetch_col_names"
    assert report_text(run_dir).splitlines()[2] == mg.ENDED_WELL_LINE


# ---------------------------------------------------------------------------
# "No previous run found"


def test_no_previous_run_message_lists_the_choices_in_order(setup):
    with pytest.raises(SystemExit) as stop:
        mg.main(["--zip", str(setup.new_zip), "--data-root", str(setup.root)])
    message = str(stop.value)
    first = message.index("--previous-run <folder>")
    second = message.index(f"--previous-flat {setup.root}")
    third = message.index("--no-previous")
    assert first < second < third
    assert "may belong to another person; you must be able to read it" in message
    assert "Only for the very first run, on the old October 2026 layout" in message
    assert "without the Catalogue of Life check. Not recommended." in message
    # Under each choice, a ready-to-paste dry run that keeps the options given.
    start = f"cd {mg.shell_path(BACKEND)} && python pipeline/monthly_gbif_bcsee.py " \
            f"--zip {mg.shell_path(setup.new_zip)} --data-root {mg.shell_path(setup.root)} "
    lines = message.splitlines()
    assert lines[2].strip() == start + "--previous-run <previous run folder> --dry-run"
    assert lines[4].strip() == start + f"--previous-flat {mg.shell_path(setup.root)} --dry-run"
    assert lines[6].strip() == start + "--no-previous --dry-run"


def test_no_previous_run_message_gives_dry_run_once(setup):
    """Given with --dry-run, the lines still end with one --dry-run; a line
    pasted from the message finds the previous run."""
    with pytest.raises(SystemExit) as stop:
        mg.main(["--dry-run", "--zip", str(setup.new_zip), "--data-root", str(setup.root)])
    line = str(stop.value).splitlines()[4].strip()
    assert line.count("--dry-run") == 1 and line.endswith("--dry-run")
    argv = shlex.split(line.split(" && ", 1)[1])[2:]
    assert mg.main([os.path.expanduser(a) for a in argv]) == 0


def test_a_skipped_step_is_printed_once(setup, capsys):
    assert mg.main(setup.zip_args()) == 0
    out = capsys.readouterr().out
    assert out.count("skipped: the zip was given with --zip") == 1
    assert out.count("skipped: the names of release 315557 are already there") == 1


# ---------------------------------------------------------------------------
# Paths people read are written with ~


def fake_home(tmp_path, monkeypatch, data_real):
    """A home folder whose bcbn/data is a link to data_real, as on mank03."""
    home = tmp_path / "home" / "someone"
    (home / "bcbn").mkdir(parents=True)
    (home / "bcbn" / "data").symlink_to(data_real)
    monkeypatch.setenv("HOME", str(home))
    return home


def test_shown_writes_paths_with_tilde(tmp_path, monkeypatch):
    data_real = tmp_path / "SciBorg" / "array0" / "someone" / "bcbn" / "data"
    data_real.mkdir(parents=True)
    data_real = Path(os.path.realpath(data_real))
    home = Path(os.path.realpath(fake_home(tmp_path, monkeypatch, data_real)))
    assert mg.shown(f"{data_real}/monthly/2026-12-17") == "~/bcbn/data/monthly/2026-12-17"
    assert mg.shown(f"Report: {data_real}/monthly/x/report.md") == \
        "Report: ~/bcbn/data/monthly/x/report.md"
    assert mg.shown(f"see {home}/bcbn/logs/a.log.") == "see ~/bcbn/logs/a.log."
    assert mg.shown(f"({home})") == "(~)"
    assert mg.shown(f"{data_real}2/monthly") == f"{data_real}2/monthly"
    assert mg.shown("/somewhere/else") == "/somewhere/else"
    assert mg.shell_path(f"{data_real}/monthly/a b") == "~/'bcbn/data/monthly/a b'"
    assert mg.shell_path(f"{data_real}/monthly/x") == "~/bcbn/data/monthly/x"
    assert mg.shell_path("/somewhere/a b") == "'/somewhere/a b'"


def test_report_and_messages_use_tilde_but_files_keep_real_paths(setup, monkeypatch, capsys):
    real_root = os.path.realpath(setup.root)
    fake_home(setup.tmp, monkeypatch, real_root)
    monkeypatch.setattr(mg, "current_log_dir", lambda: None)
    monkeypatch.setenv("FAKE_FAIL", "build_species_tables")
    assert mg.main(setup.zip_args()) == 1
    run_dir = setup.run_dir()
    short = f"~/bcbn/data/monthly/{run_dir.name}"
    report = report_text(run_dir)
    assert f"- Run folder: {short}" in report
    assert real_root not in report
    assert f"--run-dir {short} --from-step 8" in report
    out = capsys.readouterr().out
    assert f"Run folder: {short}" in out and real_root not in out
    info = json.loads((run_dir / "run_info.json").read_text())
    assert info["data_root"] == real_root
    assert real_root in (run_dir / "steps" / "07_key_merge.done").read_text()
    # The commands the script runs keep the real paths.
    for call in setup.calls():
        assert real_root in " ".join(call["argv"]) and "~" not in " ".join(call["argv"])



# ---------------------------------------------------------------------------
# The records kept, after step 4, against the previous run


def test_records_kept_drop_stops_after_step_4_and_can_be_accepted(setup, monkeypatch, capsys):
    monkeypatch.setattr(mg, "current_log_dir", lambda: None)
    monkeypatch.setenv("FAKE_OCC_ROWS", "850")  # 1,000 in the previous run: -15%
    assert mg.main(setup.zip_args()) == mg.EXIT_STOPPED
    run_dir = setup.run_dir()
    assert [c["step"] for c in setup.calls()] == ["build_dwca_tables"]
    assert (run_dir / "steps" / "04_gbif_tables.done").exists()
    report = report_text(run_dir)
    assert ("**Result:** stopped at step 5 (duplicate_names). The records kept fell by more "
            "than 10%: 1,000 in the previous run, 850 now (-15.00%).") in report
    assert "## The records kept fell" in report
    assert "- Previous run: 1,000 records in bc_occurrence" in report
    assert "- This run: 850 records (-15.00%)." in report
    line, _, _ = resume_lines(run_dir, 5, Path(os.path.expanduser("~")) / "bcbn" / "logs",
                              " --accept-record-drop")
    assert line in report.split("## Steps")[0]
    assert line in capsys.readouterr().out
    info = json.loads((run_dir / "run_info.json").read_text())
    assert info["record_check"]["previous"] == 1000 and info["record_check"]["now"] == 850

    setup.calls_path.unlink()
    assert mg.main(["--run-dir", str(run_dir), "--from-step", "5",
                    "--accept-record-drop"]) == 0
    assert [c["step"] for c in setup.calls()] == ORDER_WITH_ZIP[1:]
    report = report_text(run_dir)
    assert report.splitlines()[2] == mg.ENDED_WELL_LINE
    assert ("- Records kept in bc_occurrence (after step 4): 1,000 in the previous run, 850 now "
            "(-15.00%); the fall was accepted with --accept-record-drop.") in report


def test_small_records_kept_change_goes_on(setup, monkeypatch):
    monkeypatch.setenv("FAKE_OCC_ROWS", "950")
    assert mg.main(setup.zip_args()) == 0
    assert ("- Records kept in bc_occurrence (after step 4): 1,000 in the previous run, 950 now "
            "(-5.00%).") in report_text(setup.run_dir())


def test_resume_after_step_4_without_accepting_still_stops(setup, monkeypatch):
    monkeypatch.setenv("FAKE_OCC_ROWS", "100")
    assert mg.main(setup.zip_args()) == mg.EXIT_STOPPED
    setup.calls_path.unlink()
    assert mg.main(["--run-dir", str(setup.run_dir())]) == mg.EXIT_STOPPED
    assert setup.calls() == []


def test_skipped_manual_row_is_listed_for_review(setup, monkeypatch):
    monkeypatch.setenv("FAKE_MANUAL_SKIPPED", "1")
    assert mg.main(setup.zip_args()) == 0
    rows = read_rows(setup.run_dir() / "to_review" / "hand_rows_no_longer_match.csv")
    assert [(r["file"], r["row"]) for r in rows] == [
        ("species_key_merge_manual.csv", "VP2T6 -> CVW5J")]
    assert rows[0]["problem"].startswith(
        "skipped: old key gone from Catalogue of Life release 316691 and from the records. "
        "The row is no longer needed")
    assert "Remove it from species_key_merge_manual.csv" in rows[0]["problem"]
