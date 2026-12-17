"""What it checks: Part 2 of the monthly update (the laptop) runs its steps in
  order with this month's site files, checks the site files against
  MANIFEST.txt, resumes with --from-step, reports links to species keys
  that are gone (and the API check says no), installs only with --install
  (with a backup and a way back), and writes nothing outside its run folder
  otherwise.
Tests: backend/pipeline/monthly_dataset_links.py (and the options it uses
  in build_api_datasets.py)
Test data: fake step scripts (tiny Python files that record their command
  and write small outputs) and the tiny API data files of conftest.py, all
  in the test's own folder. No network, no real data.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_monthly_dataset_links.py
"""

import csv
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from conftest import CARD_SQL, LINKS_SQL, write_parquet, write_test_data

BACKEND = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "monthly_dataset_links", BACKEND / "pipeline" / "monthly_dataset_links.py")
ml = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ml)

FAKE_STEPS = r'''
import json, os, shutil, sys
import duckdb


def arg(flag):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else None


def record(name):
    with open(os.environ["FAKE_CALLS"], "a") as handle:
        handle.write(json.dumps({"step": name, "argv": sys.argv[1:]}) + "\n")


def fail_if_asked(name):
    if os.environ.get("FAKE_FAIL") == name:
        print("ERROR: made to fail")
        sys.exit(1)


def write_parquet(sql, path):
    con = duckdb.connect()
    con.execute(f"COPY ({sql}) TO '{path}' (FORMAT PARQUET)")
    con.close()


name = os.path.basename(sys.argv[0])[:-3]
record(name)
fail_if_asked(name)
if name == "match_dataset_species":
    out = arg("--out")
    if os.path.exists(out):
        print(f"ERROR: {out} already exists")
        sys.exit(1)
    write_parquet("SELECT * FROM (VALUES ('d1', 'scientific'), ('d1', 'unmatched'), ('d2', 'manual')) "
                  "AS t(dataset_id, status)", out)
    os.makedirs(arg("--report-dir"), exist_ok=True)
    open(os.path.join(arg("--report-dir"), "sample30.csv"), "w").write("dataset_id\nd1\n")
    print(f"wrote {out}: 3 rows for 2 datasets")
elif name == "export_dataset_species_links":
    write_parquet("SELECT * FROM (VALUES ('AAAA'), (NULL), ('BBBB')) AS t(specieskey)", arg("--out"))
    print("wrote links")
elif name == "check_dataset_species_names":
    with open(arg("--manual"), "a") as handle:
        handle.write("")
    print("1 hand row(s) left as they are, where the rules would say otherwise (note only):")
    print("  'douglas fir': the rules would say deferred")
elif name == "build_api_datasets":
    out = arg("--out-dir")
    os.makedirs(out)
    for file in ("datasets.parquet", "dataset_species_links.parquet", "datasets_info.json"):
        shutil.copy(os.path.join(os.environ["FAKE_BUILD"], file), os.path.join(out, file))
    print("species links: 11 names")
'''

MANUAL_COLUMNS = ["name_as_written", "specieskey", "species_name", "reason", "datasets_affected", "status",
                  "evidence", "decided_by", "checked_by", "checked_date"]
# A card without DDDD (Carex test): the key "moved" this month.
CARD_WITHOUT_DDDD = f"SELECT * FROM ({CARD_SQL}) WHERE specieskey <> 'DDDD'"
# The links with one more, to DDDD.
LINKS_WITH_DDDD = (f"{LINKS_SQL} UNION ALL SELECT 'sha256:kelp', 1::BIGINT, 'Carex test', 'scientific', "
                   f"'DDDD', 'Carex test', 'col_name'")
LINKS_DDDD_UNMATCHED = (f"{LINKS_SQL} UNION ALL SELECT 'sha256:kelp', 1::BIGINT, 'Carex test', 'unmatched', "
                        f"NULL, NULL, NULL")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_manual(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANUAL_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({c: row.get(c, "") for c in MANUAL_COLUMNS})


ROBIN_ROW = {"name_as_written": "american robins", "specieskey": "AAAA", "species_name": "Turdus migratorius",
             "status": "confirmed", "evidence": "plural", "decided_by": "rules", "checked_by": "Tester",
             "checked_date": "2026-11-30"}


class World(object):
    """The folders of one test: the current backend/data/api and
    frontend/public/data, this month's site files, the dataset inputs, the
    hand list, the fake step scripts and the run folders."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.api = tmp_path / "repo" / "backend" / "data" / "api"
        self.api.mkdir(parents=True)
        write_test_data(self.api)
        (self.api / "datasets_before_old.parquet").write_bytes(b"old copy")
        self.front = tmp_path / "repo" / "frontend" / "public" / "data"
        self.front.mkdir(parents=True)
        for r in (4, 5, 6, 7):
            (self.front / f"bc_hex_r{r}.csv.gz").write_bytes(f"old r{r}".encode())
        self.inputs = tmp_path / "repo" / "backend" / "data" / "inputs"
        self.inputs.mkdir(parents=True)
        for name in ("lunaris_datasets.parquet", "dataone_datasets.parquet", "copies.parquet",
                     "versions.parquet"):
            (self.inputs / name).write_bytes(b"x")
        self.manual = tmp_path / "repo" / "backend" / "pipeline" / "dataset_species_names_manual.csv"
        self.manual.parent.mkdir(parents=True)
        write_manual(self.manual, [ROBIN_ROW])
        self.runs = tmp_path / "repo" / "backend" / "data" / "monthly_links"
        self.month = tmp_path / "month"
        self.month.mkdir()
        self.build = tmp_path / "build"
        self.build.mkdir()
        self.fakes = tmp_path / "fakes"
        (self.fakes / "lunaris").mkdir(parents=True)
        for name in ("lunaris/match_dataset_species.py", "lunaris/export_dataset_species_links.py",
                     "lunaris/check_dataset_species_names.py", "build_api_datasets.py"):
            (self.fakes / name).write_text(FAKE_STEPS, encoding="utf-8")
        self.calls = tmp_path / "calls.jsonl"
        monkeypatch.setenv("FAKE_CALLS", str(self.calls))
        monkeypatch.setenv("FAKE_BUILD", str(self.build))
        monkeypatch.delenv("FAKE_FAIL", raising=False)
        for name, value in (("API_DIR", self.api), ("FRONTEND_DATA_DIR", self.front), ("RUNS_ROOT", self.runs),
                            ("MANUAL_LIST", self.manual), ("PIPELINE_DIR", self.fakes),
                            ("LUNARIS_DATASETS", self.inputs / "lunaris_datasets.parquet"),
                            ("DATAONE_DATASETS", self.inputs / "dataone_datasets.parquet"),
                            ("DATAONE_COPIES", self.inputs / "copies.parquet"),
                            ("DATAONE_VERSIONS", self.inputs / "versions.parquet"),
                            ("NAME_CHECK_CACHE", tmp_path / "repo" / "backend" / "data" / "cache.json")):
            monkeypatch.setattr(ml, name, value)
        self.make_month()
        self.make_build()

    def make_month(self, card_sql=CARD_SQL):
        """This month's data (the tiny API files, with card_sql as the cards)
        and its site_files folder with MANIFEST.txt."""
        write_test_data(self.month, card_sql=card_sql)
        self.site = self.tmp / "site_files"
        if self.site.exists():
            import shutil
            shutil.rmtree(self.site)
        (self.site / "frontend_public_data").mkdir(parents=True)
        for name in ml.SITE_API_FILES:
            (self.site / name).write_bytes((self.month / name).read_bytes())
        for r in (4, 5, 6, 7):
            (self.site / "frontend_public_data" / f"bc_hex_r{r}.csv.gz").write_bytes(f"new r{r}".encode())
        self.write_manifest()

    def write_manifest(self):
        lines = ["file\tsize_bytes\tsha256\tmade_by_step"]
        for name in ml.SITE_FILE_NAMES:
            path = self.site / name
            lines.append(f"{name}\t{path.stat().st_size}\t{sha(path)}\t8 species_tables (fake)")
        (self.site / "MANIFEST.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def make_build(self, links_sql=LINKS_SQL):
        """What the fake build_api_datasets.py writes: this month's datasets
        and the links of links_sql."""
        for name in ("datasets.parquet", "datasets_info.json"):
            (self.build / name).write_bytes((self.month / name).read_bytes())
        write_parquet(links_sql, self.build / "dataset_species_links.parquet")

    def calls_made(self):
        if not self.calls.exists():
            return []
        return [json.loads(line) for line in self.calls.read_text().splitlines()]

    def run_dir(self):
        folders = sorted(p for p in self.runs.iterdir() if p.is_dir())
        assert len(folders) == 1
        return folders[0]

    def report(self, run_dir=None):
        return ((run_dir or self.run_dir()) / "report.md").read_text(encoding="utf-8")

    def snapshot(self, leave_out):
        """{path: sha256} of every file in the test's folder, except those in leave_out."""
        found = {}
        for path in self.tmp.rglob("*"):
            if path.is_file() and not any(str(path).startswith(str(f)) for f in leave_out) \
                    and path != self.calls and "__pycache__" not in path.parts:
                found[str(path)] = sha(path)
        return found


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def run(*argv):
    return ml.main([str(a) for a in argv])


# --- Run order and options ----------------------------------------------------


def test_run_order_and_this_months_files(world):
    status = run("--site-files", world.site)
    assert status == ml.EXIT_ENDED_WELL
    run_dir = world.run_dir()
    calls = world.calls_made()
    assert [c["step"] for c in calls] == ["match_dataset_species", "export_dataset_species_links",
                                          "match_dataset_species", "export_dataset_species_links",
                                          "build_api_datasets"]
    for call in calls[:4]:
        argv = call["argv"]
        # Always this month's cards and statuses, never backend/data/api's.
        assert argv[argv.index("--species") + 1] == str(world.site / "species_card_gbif.parquet")
        assert argv[argv.index("--manual") + 1] == str(run_dir / "inputs" / world.manual.name)
        assert argv[argv.index("--out") + 1].startswith(str(run_dir))
    for call in (calls[0], calls[2]):
        argv = call["argv"]
        assert argv[argv.index("--bcsee") + 1] == str(world.site / "bcsee_status_by_gbif_species.parquet")
    assert calls[0]["argv"][calls[0]["argv"].index("--datasets") + 1] == str(ml.LUNARIS_DATASETS)
    assert calls[2]["argv"][calls[2]["argv"].index("--datasets") + 1] == str(ml.DATAONE_DATASETS)
    build = calls[4]["argv"]
    assert build[build.index("--out-dir") + 1] == str(run_dir / "api_build")
    assert build[build.index("--lunaris-links") + 1] == str(run_dir / "lunaris" / "dataset_species_links.parquet")
    assert build[build.index("--dataone-links") + 1] == str(
        run_dir / "dataone" / "dataone_dataset_species_links.parquet")
    for step in ml.STEPS[:-1]:
        assert (run_dir / "steps" / f"{step.label}.done").exists()
    assert not (run_dir / "steps" / "08_install.done").exists()
    report = world.report()
    assert ml.ENDED_WELL_LINE in report
    assert "**Yes.**" in report
    assert "--install" in report
    assert "—" not in report
    # The new folder holds every file the API needs, and the four map files changed.
    required, optional = ml.api_file_names()
    assert sorted(p.name for p in (run_dir / "api_candidate").iterdir()) == sorted(required)
    compare = json.loads((run_dir / "compare.json").read_text())
    states = {name: state for name, state, _ in compare["files"]}
    assert states["backend/data/api/species_card_gbif.parquet"] == "same"
    assert states["frontend/public/data/bc_hex_r4.csv.gz"] == "changed"
    assert compare["extra_in_current"] == ["datasets_before_old.parquet"]


def test_dry_run_runs_and_writes_nothing(world, capsys):
    before = world.snapshot(leave_out=[])
    assert run("--site-files", world.site, "--dry-run") == ml.EXIT_ENDED_WELL
    assert world.calls_made() == []
    assert not world.runs.exists()
    assert world.snapshot(leave_out=[]) == before
    out = capsys.readouterr().out
    assert "Dry run" in out
    assert "build_api_datasets.py" in out and "--out-dir" in out


def test_dry_run_with_install_installs_nothing(world):
    before = world.snapshot(leave_out=[])
    assert run("--site-files", world.site, "--dry-run", "--install") == ml.EXIT_ENDED_WELL
    assert world.snapshot(leave_out=[]) == before


# --- The site files check -----------------------------------------------------


def test_a_missing_site_file_stops_step_1(world):
    (world.site / "species_hex.parquet").unlink()
    assert run("--site-files", world.site) == ml.EXIT_FAILED
    assert world.calls_made() == []
    report = world.report()
    assert "failed at step 1" in report
    assert "species_hex.parquet is listed in MANIFEST.txt but missing" in report


def test_a_wrong_sha256_stops_step_1(world):
    path = world.site / "download_info.json"
    data = path.read_bytes()
    path.write_bytes(data[:-2] + b"X" + data[-1:])
    assert run("--site-files", world.site) == ml.EXIT_FAILED
    assert world.calls_made() == []
    assert "download_info.json: its sha256 is not the one in MANIFEST.txt" in world.report()


def test_a_site_file_left_out_of_the_manifest_stops_step_1(world):
    lines = (world.site / "MANIFEST.txt").read_text().splitlines()
    (world.site / "MANIFEST.txt").write_text("\n".join(l for l in lines if "bc_hex_r7" not in l) + "\n")
    assert run("--site-files", world.site) == ml.EXIT_FAILED
    assert "frontend_public_data/bc_hex_r7.csv.gz is one of the 8 site files" in world.report()


def test_the_download_key_and_doi_are_in_the_report(world):
    run("--site-files", world.site)
    report = world.report()
    info = json.loads((world.site / "download_info.json").read_text())
    assert f"GBIF download: {info['download_key']}, DOI https://doi.org/{info['doi']}" in report
    assert "Catalogue of Life release: 315557" in report


# --- Resuming -----------------------------------------------------------------


def test_resume_after_a_failed_step(world, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_FAIL", "build_api_datasets")
    assert run("--site-files", world.site) == ml.EXIT_FAILED
    run_dir = world.run_dir()
    report = world.report()
    assert "failed at step 5" in report
    resume = f"--run-dir {ml.shell_path(run_dir)} --from-step 5"
    assert resume in report
    # Under the resume line, on the screen and in the report: no need to start over.
    assert f"{resume}\n```\n\n{ml.RESUME_NOTE}\n" in report
    out = capsys.readouterr().out
    assert f"{resume}\n{ml.RESUME_NOTE}\n" in out
    monkeypatch.delenv("FAKE_FAIL")
    world.calls.unlink()
    assert run("--run-dir", run_dir) == ml.EXIT_ENDED_WELL
    assert [c["step"] for c in world.calls_made()] == ["build_api_datasets"]
    assert ml.ENDED_WELL_LINE in world.report()
    # The resumed run ends as a run that ended well the first time.
    out = capsys.readouterr().out
    end = out[out.index("Ended well. Report:"):].splitlines()
    assert end[1:] == ["Read the report's \"To review\", then install the new files with:",
                       "  " + ml.Run(run_dir, {}).install_line()]


def test_a_run_resumed_after_its_install_says_review_then_install(world, capsys):
    """An installed run that goes on from step 7 again: install.json is
    from the earlier install, so the end says To review, then --install
    (not "Installed")."""
    assert run("--site-files", world.site) == ml.EXIT_ENDED_WELL
    run_dir = world.run_dir()
    assert run("--run-dir", run_dir, "--install") == ml.EXIT_ENDED_WELL
    capsys.readouterr()
    assert run("--run-dir", run_dir, "--from-step", 7) == ml.EXIT_ENDED_WELL
    out = capsys.readouterr().out
    end = out[out.index("Ended well. Report:"):]
    assert "Installed." not in end
    assert "Read the report's \"To review\", then install the new files with:" in end
    assert ml.Run(run_dir, {}).install_line() in end
    report = world.report()
    assert "Installed on" not in report
    assert "were installed once already" in report
    # Run again with nothing to do: the same last lines.
    assert run("--run-dir", run_dir) == ml.EXIT_ENDED_WELL
    out = capsys.readouterr().out
    assert "nothing to do" in out and ml.Run(run_dir, {}).install_line() in out


def test_from_step_runs_again_from_that_step(world):
    run("--site-files", world.site)
    run_dir = world.run_dir()
    world.calls.unlink()
    assert run("--run-dir", run_dir, "--from-step", 4) == ml.EXIT_ENDED_WELL
    # Step 4's scripts refuse an existing --out; the step clears its own outputs first.
    assert [c["step"] for c in world.calls_made()] == ["match_dataset_species", "export_dataset_species_links",
                                                       "build_api_datasets"]


def test_a_finished_run_without_install_has_nothing_left_to_do(world, capsys):
    run("--site-files", world.site)
    world.calls.unlink()
    assert run("--run-dir", world.run_dir()) == ml.EXIT_ENDED_WELL
    assert world.calls_made() == []
    assert "nothing to do" in capsys.readouterr().out


# --- Keys that are gone ----------------------------------------------------------


def test_a_link_to_a_key_that_is_gone(world):
    """The current site links Carex test to DDDD; this month DDDD has no card,
    but the new links still point to it: the link is reported as lost and
    the API check says no."""
    write_parquet(LINKS_WITH_DDDD, world.api / "dataset_species_links.parquet")
    world.make_month(card_sql=CARD_WITHOUT_DDDD)
    world.make_build(links_sql=LINKS_WITH_DDDD)
    assert run("--site-files", world.site, "--install") == ml.EXIT_FAILED
    run_dir = world.run_dir()
    check = json.loads((run_dir / "api_check.json").read_text())
    assert check["ok"] is False
    assert any("DDDD" in p and "no card" in p for p in check["problems"])
    report = world.report()
    assert "## Will the API start?\n\n**No.**" in report
    assert "failed at step 6" in report
    # Step 7 still ran, and the lost link is listed with its title, name and old key.
    with open(run_dir / "to_review" / "links_lost.csv", newline="") as handle:
        lost = list(csv.DictReader(handle))
    assert [(r["dataset_id"], r["name_as_written"], r["old_specieskey"], r["why"]) for r in lost] == [
        ("sha256:kelp", "Carex test", "DDDD", "the key has no card this month")]
    assert lost[0]["title"]
    assert lost[0]["old_species_name"] == "Carex test"
    # Nothing was installed.
    assert not (world.api.parent / f"api_backup_{ml.dt.date.today().isoformat()}").exists()
    assert not (run_dir / "install.json").exists()


def test_a_name_that_no_longer_links_is_listed(world):
    write_parquet(LINKS_WITH_DDDD, world.api / "dataset_species_links.parquet")
    world.make_month(card_sql=CARD_WITHOUT_DDDD)
    world.make_build(links_sql=LINKS_DDDD_UNMATCHED)
    assert run("--site-files", world.site) == ml.EXIT_ENDED_WELL
    run_dir = world.run_dir()
    with open(run_dir / "to_review" / "names_unmatched_now.csv", newline="") as handle:
        names = list(csv.DictReader(handle))
    assert [(r["name_as_written"], r["old_specieskey"], r["match_status_now"]) for r in names] == [
        ("Carex test", "DDDD", "unmatched")]
    with open(run_dir / "to_review" / "species_gone.csv", newline="") as handle:
        assert [r["specieskey"] for r in csv.DictReader(handle)] == ["DDDD"]
    assert "1 lost" in world.report()


def test_lost_links_whose_name_now_links_nothing_have_their_own_list(world):
    write_parquet(LINKS_WITH_DDDD, world.api / "dataset_species_links.parquet")
    world.make_month(card_sql=CARD_WITHOUT_DDDD)
    world.make_build(links_sql=LINKS_DDDD_UNMATCHED)
    assert run("--site-files", world.site) == ml.EXIT_ENDED_WELL
    run_dir = world.run_dir()
    with open(run_dir / "to_review" / "links_lost_no_key_now.csv", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert list(rows[0]) == ["catalogue", "title", "name_as_written", "old_specieskey", "old_species_name", "why",
                             "datasets_lost_for_this_name", "dataset_id"]
    assert [(r["name_as_written"], r["old_specieskey"], r["old_species_name"], r["why"],
             r["datasets_lost_for_this_name"]) for r in rows] == [
        ("Carex test", "DDDD", "Carex test", "the key has no card this month", "1")]
    assert rows[0]["title"]
    report = world.report()
    assert "Lost links whose name now links to no species: **1**, in to_review/links_lost_no_key_now.csv" in report
    assert "| Carex test | 1 | DDDD | Carex test | the key has no card this month |" in report


def test_an_older_run_folder_without_the_no_key_list_says_to_run_step_7_again(world):
    assert run("--site-files", world.site) == ml.EXIT_ENDED_WELL
    run_dir = world.run_dir()
    compare = json.loads((run_dir / "compare.json").read_text())
    del compare["counts"]["links_lost_no_key_now"]
    (run_dir / "compare.json").write_text(json.dumps(compare))
    ml.write_report(ml.Run(run_dir, json.loads((run_dir / "run_info.json").read_text())))
    assert ("Lost links whose name now links to no species: not made (this run's step 7 ran before this "
            "list existed)") in world.report()
    assert f"--run-dir {ml.shell_path(run_dir)} --from-step 7" in world.report()


def test_a_relinked_name_is_not_in_the_no_key_list():
    lost = [["d1", "T1", "lunaris", "Anas americana", "OLD1", "Anas americana", "the key has no card this month",
             "scientific", "NEW1", "Mareca americana"],
            ["d2", "T2", "lunaris", "Raja rhina", "OLD2", "Raja rhina", "the key has no card this month",
             "unmatched", "", ""],
            ["d3", "T3", "dataone", "cutthroat trout", "OLD3", "Oncorhynchus clarkii",
             "the name no longer matches it", "unmatched", "", ""],
            ["d4", "T4", "lunaris", "cutthroat trout", "OLD3", "Oncorhynchus clarkii",
             "the name no longer matches it", "unmatched", "", ""]]
    rows = ml.links_with_no_key_now(lost)
    # Only the names with no key now, the name that loses the most datasets first.
    assert [(r[2], r[6], r[7]) for r in rows] == [("cutthroat trout", 2, "d3"), ("cutthroat trout", 2, "d4"),
                                                  ("Raja rhina", 1, "d2")]


def test_the_no_key_table_shows_at_most_20_rows(tmp_path):
    run_dir = tmp_path / "run"
    (run_dir / "to_review").mkdir(parents=True)
    rows = [["lunaris", f"Title {i}", f"name {i:02d}", f"K{i}", f"Old {i}", "the key has no card this month", 1,
             f"d{i}"] for i in range(26)]
    ml.write_csv(run_dir / "to_review" / "links_lost_no_key_now.csv",
                 ml.COMPARE_COLUMNS["links_lost_no_key_now"], rows)
    table = ml.no_key_table(ml.Run(run_dir, {}))
    assert "The first 20 of 26:" in "\n".join(table)
    assert sum(1 for line in table if line.startswith("  | name ")) == 20


def test_epithet_stems():
    assert ml.epithet_stem("catesbeianus") == ml.epithet_stem("catesbeiana")
    assert ml.epithet_stem("niger") == ml.epithet_stem("nigra") == ml.epithet_stem("nigrum")
    assert ml.epithet_stem("canadensis") == ml.epithet_stem("canadense")
    assert ml.epithet_stem("smithii") == ml.epithet_stem("smithi")
    assert ml.epithet_stem("migratorius") != ml.epithet_stem("scouleriana")
    assert ml.genus_and_epithet("Bombus (Pyrobombus) vosnesenskii") == ("Bombus", "vosnesenskii")


def hand_gone_suggestions(world, row):
    write_manual(world.manual, [ROBIN_ROW, dict(ROBIN_ROW, **row)])
    world.make_month(card_sql=CARD_WITHOUT_DDDD)
    assert run("--site-files", world.site) == ml.EXIT_FAILED
    with open(world.run_dir() / "to_review" / "hand_rows_key_gone.csv", newline="") as handle:
        return {r["name_as_written"]: r["cards_that_may_replace_it"] for r in csv.DictReader(handle)}


def test_a_gone_hand_key_suggests_cards_with_the_same_epithet(world):
    """The bullfrog case: Lithobates catesbeianus (VJF78) is now Aquarana
    catesbeiana. Here: a key no card has, and Salix scouleriana."""
    rows = hand_gone_suggestions(world, {"name_as_written": "lithobates scoulerianus", "specieskey": "VJF78",
                                         "species_name": "Lithobates scoulerianus"})
    assert rows == {"lithobates scoulerianus": "BBBB Salix scouleriana (name differs, check by hand)"}
    assert "name differs, check by hand" in world.report()


def test_another_genus_is_suggested_only_in_the_old_keys_family(world):
    """DDDD was Carex test (Cyperaceae) last month: Salix scouleriana
    (Salicaceae) is not suggested for it, but another ending in Salix is."""
    rows = hand_gone_suggestions(world, {"name_as_written": "carex", "specieskey": "DDDD",
                                         "species_name": "Carex scoulerianus"})
    assert rows == {"carex": ""}


def test_the_same_genus_with_another_ending_is_suggested(world):
    rows = hand_gone_suggestions(world, {"name_as_written": "carex", "specieskey": "DDDD",
                                         "species_name": "Salix scoulerianus"})
    assert rows == {"carex": "BBBB Salix scouleriana (name differs, check by hand)"}


def test_a_confirmed_hand_row_whose_key_is_gone_stops_step_2(world):
    write_manual(world.manual, [ROBIN_ROW, dict(ROBIN_ROW, name_as_written="carex", specieskey="DDDD",
                                                species_name="Carex test")])
    world.make_month(card_sql=CARD_WITHOUT_DDDD)
    assert run("--site-files", world.site) == ml.EXIT_FAILED
    assert world.calls_made() == []
    run_dir = world.run_dir()
    with open(run_dir / "to_review" / "hand_rows_key_gone.csv", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [(r["name_as_written"], r["old_specieskey"]) for r in rows] == [("carex", "DDDD")]
    report = world.report()
    assert "failed at step 2" in report
    assert "'carex' (DDDD: the key has no card this month)" in report


def test_new_hand_rows_say_the_name_check_is_needed(world):
    write_manual(world.manual, [ROBIN_ROW, {"name_as_written": "robin", "specieskey": "AAAA",
                                            "species_name": "Turdus migratorius"}])
    assert run("--site-files", world.site) == ml.EXIT_ENDED_WELL
    report = world.report()
    assert "Hand-checked list rows not checked yet (L11b needed): **1**" in report
    assert "--with-name-check" in report


def test_the_name_check_runs_on_the_runs_copy(world):
    before = sha(world.manual)
    assert run("--site-files", world.site, "--with-name-check", "Tester") == ml.EXIT_ENDED_WELL
    run_dir = world.run_dir()
    calls = world.calls_made()
    assert [c["step"] for c in calls][:3] == ["match_dataset_species", "check_dataset_species_names",
                                              "match_dataset_species"]
    argv = calls[1]["argv"]
    assert argv[argv.index("--checked-by") + 1] == "Tester"
    assert argv[argv.index("--manual") + 1] == str(run_dir / "inputs" / world.manual.name)
    assert argv[argv.index("--species") + 1] == str(world.site / "species_card_gbif.parquet")
    assert argv[argv.index("--cache") + 1].startswith(str(run_dir))
    assert sha(world.manual) == before
    assert "Hand rows where the name check's rules would say otherwise: **1**" in world.report()


# --- Install --------------------------------------------------------------------


def test_install_makes_a_backup_copies_the_files_and_can_be_undone(world, capsys):
    old_api = {p.name: sha(p) for p in world.api.iterdir()}
    old_front = {p.name: sha(p) for p in world.front.iterdir()}
    assert run("--site-files", world.site) == ml.EXIT_ENDED_WELL
    run_dir = world.run_dir()
    capsys.readouterr()
    assert run("--run-dir", run_dir, "--install") == ml.EXIT_ENDED_WELL
    out = capsys.readouterr().out
    backup = world.api.parent / f"api_backup_{ml.dt.date.today().isoformat()}"
    assert {p.name: sha(p) for p in backup.iterdir() if p.is_file() and p.name != "UNDO.txt"} == old_api
    assert {p.name: sha(p) for p in (backup / "frontend_public_data").iterdir()} == old_front
    assert {p.name: sha(p) for p in world.api.iterdir()} == {
        p.name: sha(p) for p in (run_dir / "api_candidate").iterdir()}
    for r in (4, 5, 6, 7):
        assert (world.front / f"bc_hex_r{r}.csv.gz").read_bytes() == f"new r{r}".encode()
    # What to do next follows the guide's 2.8: the API, /api/meta, then npm run dev (no build).
    assert "monthly-update/2-laptop-dataset-links.md, 2.8" in out
    assert "api/meta" in out and "npm run dev" in out and "npm run build" not in out
    assert "deploy.sh --dry-run --with-data" in out
    assert "git add frontend/public/data/bc_hex_r4.csv.gz" in out
    assert "To undo the install" in out
    report = world.report()
    assert "Installed on" in report and "To undo the install" in report
    # The undo lines put everything back.
    undo = json.loads((run_dir / "install.json").read_text())["undo"]
    assert (backup / "UNDO.txt").read_text().count("mv ") == 2
    for line in undo:
        subprocess.run(line, shell=True, check=True, executable="/bin/bash")
    assert {p.name: sha(p) for p in world.api.iterdir()} == old_api
    assert {p.name: sha(p) for p in world.front.iterdir()} == old_front
    assert not backup.exists()


def test_install_refuses_when_the_backup_folder_exists(world):
    backup = world.api.parent / f"api_backup_{ml.dt.date.today().isoformat()}"
    backup.mkdir()
    old_api = {p.name: sha(p) for p in world.api.iterdir()}
    assert run("--site-files", world.site, "--install") == ml.EXIT_FAILED
    assert {p.name: sha(p) for p in world.api.iterdir()} == old_api
    assert list(backup.iterdir()) == []
    report = world.report()
    assert "failed at step 8" in report
    assert "exists already" in report


def test_install_refuses_when_data_api_changed_after_the_comparison(world):
    run("--site-files", world.site)
    (world.api / "download_info.json").write_text("{}")
    assert run("--run-dir", world.run_dir(), "--install") == ml.EXIT_FAILED
    assert "changed after step 7" in world.report()


def test_nothing_is_written_outside_the_run_folder_without_install(world):
    before = world.snapshot(leave_out=[world.runs])
    assert run("--site-files", world.site) == ml.EXIT_ENDED_WELL
    assert world.snapshot(leave_out=[world.runs]) == before


def test_a_second_run_on_the_same_day_gets_its_own_folder(world):
    run("--site-files", world.site)
    run("--site-files", world.site)
    names = sorted(p.name for p in world.runs.iterdir())
    today = ml.dt.date.today().isoformat()
    assert names == [today, f"{today}_2"]


# --- Agreement with the step scripts -------------------------------------------


def test_the_dataset_paths_are_the_step_scripts_defaults():
    sys.path.insert(0, str(BACKEND / "pipeline" / "lunaris"))
    sys.path.insert(0, str(BACKEND / "pipeline" / "dataone"))
    import dataone_settings
    import lunaris_settings
    assert Path(lunaris_settings.in_backend(lunaris_settings.EXPORT_DATASETS)) == ml.LUNARIS_DATASETS
    assert Path(dataone_settings.EXPORT) / "dataone_datasets.parquet" == ml.DATAONE_DATASETS
    assert Path(dataone_settings.EXPORT) / "dataone_lunaris_copies.parquet" == ml.DATAONE_COPIES
    assert Path(dataone_settings.VERSIONS) == ml.DATAONE_VERSIONS


def test_the_versions_file_follows_the_dataone_harvest_name():
    # The harvest folder is named only in dataone_settings.py: the script
    # writes no harvest_YYYY_MM_DD of its own, and another HARVEST_NAME
    # moves the versions file with it.
    import re
    text = (BACKEND / "pipeline" / "monthly_dataset_links.py").read_text(encoding="utf-8")
    assert re.findall(r"harvest_\d{4}_\d{2}_\d{2}", text) == []
    code = ("import importlib.util, sys\n"
            "sys.argv = ['monthly_dataset_links.py', '--set', 'HARVEST_NAME=harvest_2099_01_02']\n"
            f"spec = importlib.util.spec_from_file_location('m', {str(BACKEND / 'pipeline' / 'monthly_dataset_links.py')!r})\n"
            "m = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(m)\n"
            "print(m.DATAONE_VERSIONS)\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
    assert Path(out) == (BACKEND / "data" / "dataone" / "harvest_2099_01_02"
                         / "dataone_full_harvest_versions.parquet")


def test_the_site_files_are_part_1s():
    assert len(ml.SITE_FILE_NAMES) == 8
    assert sorted(ml.SITE_API_FILES) == ["bcsee_status_by_gbif_species.parquet", "download_info.json",
                                         "species_card_gbif.parquet", "species_hex.parquet"]


def test_build_api_datasets_reads_and_writes_where_it_is_told(tmp_path, monkeypatch):
    sys.path.insert(0, str(BACKEND / "pipeline"))
    import build_api_datasets as b
    seen = {}

    def fake_build(**kwargs):
        seen["build"] = kwargs
        return "datasets", "links", {}

    def fake_write(datasets, links, info, out_dir=None, replace=False):
        seen["out_dir"] = out_dir
        return []

    monkeypatch.setattr(b, "build", fake_build)
    monkeypatch.setattr(b, "write", fake_write)
    monkeypatch.setattr(b, "report", lambda *args: None)
    monkeypatch.setattr(sys, "argv", ["build_api_datasets.py", "--lunaris-links", "L.parquet",
                                      "--dataone-links", "D.parquet", "--out-dir", str(tmp_path)])
    b.main()
    assert seen == {"build": {"lunaris_links_path": "L.parquet", "dataone_links_path": "D.parquet"},
                    "out_dir": str(tmp_path)}
    monkeypatch.setattr(sys, "argv", ["build_api_datasets.py"])
    b.main()
    assert seen["build"] == {"lunaris_links_path": b.LUNARIS_LINKS, "dataone_links_path": b.DATAONE_LINKS}
    assert seen["out_dir"] == b.OUT_DIR
