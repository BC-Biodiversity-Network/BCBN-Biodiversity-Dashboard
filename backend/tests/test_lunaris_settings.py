"""What it checks: The Lunaris settings file works, the checks pass on a new
  harvest but stop a broken one, and no personal paths are left in the code.
Tests: backend/pipeline/lunaris/lunaris_settings.py and the scripts that use it
  (build_bc_filter_rules.py, build_filter3_union.py, build_label_sample.py,
  export_dataset_source_checks.py, source_check/source_check_fetch.py and
  source_check_compare.py)
Test data: small fake harvests in a temporary folder; the pipeline's code, read
  as text.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_lunaris_settings.py

Tests for lunaris_settings.py and for the Lunaris checks that used to stop
on a value written into the code (2026-12-16): the settings and --set, the
files outside the repository, the failed filter 2 records read from the
hand decisions, the label sample's trial count, and no personal paths or
contact details left in the code. A fake harvest with counts different from
the 2026-10-20 ones must pass; a broken one must still stop.
"""

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
LUNARIS = BACKEND / "pipeline" / "lunaris"
for folder in ("pipeline/lunaris/llm", "pipeline/lunaris"):
    sys.path.insert(0, str(BACKEND / folder))
import build_bc_filter_rules as build  # noqa: E402
import build_filter3_union as un  # noqa: E402
import build_label_sample as sample  # noqa: E402
import export_dataset_source_checks as sc  # noqa: E402
import lunaris_settings as settings  # noqa: E402

CONTACT = "BCBN-Dashboard (BC Biodiversity Network, UBC; bcbn@biodiversity.ubc.ca)"
# The scripts that run on Fir, and the files they import there: none may
# read lunaris_settings.py when it is imported (the filter 2 code folder on
# Fir holds only llm/).
FIR_IMPORTED = ["llm/geo_filter_run.py", "llm/run_batch.py", "llm/place_pick_run.py", "llm/merge_results.py",
                "llm/status.py", "llm/geo_filter_status.py", "llm/new_model_run.py", "llm/geo_env_check.py",
                "llm/bench_decode.py", "llm/geo_pass1_trial.py", "llm/geo_pass2_trial.py", "bc_filter_rules.py",
                "check_harvest.py", "geonames_lookup.py"]


def run_python(code, *args, cwd=LUNARIS, env=None):
    """Run a few lines of Python in a new process with the given command line words; return its output lines."""
    done = subprocess.run([sys.executable, "-c", code, *args], cwd=cwd, capture_output=True, text=True,
                          env={**os.environ, "BCBN_RESULTS_DIR": "", **(env or {})})
    return done


# --- No personal paths or contact details ------------------------------------------

def code_files():
    """Every file of the Lunaris and DataONE code (Python, shell, Slurm, README) and build_api_datasets.py."""
    files = [p for p in LUNARIS.rglob("*") if p.suffix in (".py", ".sh", ".sbatch", ".md") and "__pycache__" not in p.parts]
    files += list((BACKEND / "pipeline" / "dataone").glob("*.py")) + list((BACKEND / "pipeline" / "dataone").glob("*.md"))
    return files + [BACKEND / "pipeline" / "build_api_datasets.py"]


def test_no_path_to_a_home_folder_or_a_person_s_account_in_the_code():
    found = []
    for path in code_files():
        text = path.read_text(encoding="utf-8")
        for bad in ("/Users/", "~/Desktop", "/home/songyanf", "songyanf", "student.ubc.ca", 'expanduser("~'):
            if bad in text:
                found.append(f"{path.relative_to(BACKEND)}: {bad}")
    assert found == []


def test_every_user_agent_names_the_project_contact():
    assert settings.USER_AGENT == CONTACT and settings.HEADERS == {"User-Agent": CONTACT}
    for path in code_files():
        for line in path.read_text(encoding="utf-8").splitlines():
            if re.search(r"[\"']User-Agent[\"']\s*:", line) and "USER_AGENT" not in line:
                pytest.fail(f"a User-Agent written outside the settings in {path.name}: {line.strip()}")
    text = (LUNARIS / "lunaris_harvest_only.py").read_text(encoding="utf-8")
    assert "Sickle(LUNARIS_OAI, headers=settings.HEADERS)" in text
    assert "live_counts(settings.HEADERS)" in (LUNARIS / "check_harvest.py").read_text(encoding="utf-8")


# --- The settings file --------------------------------------------------------------

def test_todays_values_are_the_2026_10_20_ones():
    assert settings.HARVEST == "data/lunaris/harvest_2026_10_20/lunaris_full_harvest.parquet"
    assert settings.HARVEST_DATE == "2026-10-20"
    assert settings.RULES.endswith("rules_2026_10_v2.csv") and settings.RULES_FIRST.endswith("rules_2026_10.csv")
    assert settings.UNION_MERGED == "data/lunaris_bc_filter/filter3_final_union/filter3_merged.csv"
    assert settings.EXPORT_DATASETS == "data/lunaris_export/lunaris_datasets.parquet"
    assert settings.BC_BOUNDARY_PATH == str(BACKEND.parent / "frontend" / "src" / "geo" / "bc_boundary_gbif.wkt")
    assert (settings.GEO_RUN_MODEL, settings.GEO_RUN_PASS1_PROMPT, settings.GEO_RUN_PASS2_PROMPT,
            settings.GEO_RUN_FLASH_ATTENTION) == ("qwen3.6:35b-a3b", "v3", "C4", "off")
    assert un.EXPECTED_RUN == {"model": "qwen3.6:35b-a3b", "pass1_prompt": "v3", "pass2_prompt": "C4"}
    assert (sc.CHECKED_ON, sc.FRDR_CHECKED_ON) == ("2026-11-02", "2026-11-03")


def test_set_reads_names_and_stops_on_anything_else():
    assert settings.overrides_from(["x", "--set", "HARVEST_DIR=data/lunaris/harvest_2027_03_01",
                                    "--set=RULES=data/r.csv"]) == {
        "HARVEST_DIR": "data/lunaris/harvest_2027_03_01", "RULES": "data/r.csv"}
    with pytest.raises(SystemExit, match="no setting called HARVEST\\b"):
        settings.overrides_from(["--set", "HARVEST=x"])
    with pytest.raises(SystemExit, match="NAME=VALUE"):
        settings.overrides_from(["--set", "HARVEST_DIR"])


def test_a_name_of_the_dataone_settings_is_left_to_that_file():
    """A DataONE script reads both settings files, so each accepts the other's names."""
    assert settings.overrides_from(["--set", "HARVEST_NAME=harvest_2027_03_01"]) == {}
    assert "HARVEST_NAME" in settings.setting_names(settings.OTHER_SETTINGS)
    assert settings.setting_names("/nowhere/dataone_settings.py") == set()


def test_set_on_the_command_line_moves_every_path_built_from_it():
    code = ("import lunaris_settings as s; print(s.HARVEST); print(s.HARVEST_DATE); print(s.RAW_XML); "
            "print(s.UNION_MERGED); print(s.SOURCE_CHECK_TABLE); print(s.LABELS_FINAL_PATH)")
    done = run_python(code, "--set", "HARVEST_DIR=data/lunaris/harvest_2027_03_01",
                      "--set", "FILTER3_UNION_DIR=data/union_2027", "--set", "RESULTS_DIR=/tmp/results")
    assert done.returncode == 0, done.stderr
    out = done.stdout.split("\n")
    assert out[:4] == ["data/lunaris/harvest_2027_03_01/lunaris_full_harvest.parquet", "2027-03-01",
                       "data/lunaris/harvest_2027_03_01/lunaris_raw_xml.parquet",
                       "data/union_2027/filter3_merged.csv"]
    assert out[4] == "/tmp/results/lunaris_source_check_2026-11/source_check_table.csv"
    # The checked labels are in the repository: RESULTS_DIR does not move them.
    assert out[5] == str(BACKEND / "pipeline/lunaris/label_sets/label_set_2026_10/label_set_final_2026-10-26.csv")


def test_an_unknown_set_name_stops_a_script_at_once():
    done = run_python("import lunaris_settings", "--set", "HARVEST_FOLDER=x")
    assert done.returncode != 0 and "no setting called HARVEST_FOLDER" in done.stderr


def test_dataone_and_the_api_build_read_the_lunaris_paths_from_this_file():
    code = ("import dataone_settings as d; print(d.LUNARIS_HARVEST_PATH); print(d.LUNARIS_FILTER3_PATH); "
            "print(d.LUNARIS_EXPORT_PATH)")
    done = run_python(code, "--set", "HARVEST_DIR=data/lunaris/harvest_2027_03_01",
                      "--set", "EXPORT_DIR=data/lunaris_export_2027", cwd=BACKEND / "pipeline" / "dataone")
    assert done.returncode == 0, done.stderr
    out = done.stdout.split("\n")
    assert out[0] == str(BACKEND / "data/lunaris/harvest_2027_03_01/lunaris_full_harvest.parquet")
    assert out[1] == str(BACKEND / "data/lunaris_bc_filter/filter3_final_union/filter3_merged.csv")
    assert out[2] == str(BACKEND / "data/lunaris_export_2027/lunaris_datasets.parquet")
    done = run_python("import build_api_datasets as b; print(b.harvest_date(b.lunaris_settings.HARVEST_DIR)); "
                      "print(b.LUNARIS)", "--set", "HARVEST_DIR=data/lunaris/harvest_2027_03_01",
                      cwd=BACKEND / "pipeline")
    assert done.returncode == 0, done.stderr
    assert done.stdout.split("\n")[:2] == ["2027-03-01", str(BACKEND / "data/lunaris_export/lunaris_datasets.parquet")]


def test_a_file_outside_the_repository_that_is_not_given_stops_with_how_to_give_it(tmp_path):
    with pytest.raises(SystemExit, match="RESULTS_DIR is empty.*BCBN_RESULTS_DIR.*--labels"):
        settings.require_results(None, "The checked label set", "--labels")
    with pytest.raises(SystemExit, match="it is not at"):
        settings.require_results(str(tmp_path / "missing.csv"), "The checked label set")
    present = tmp_path / "there.csv"
    present.write_text("id\n", encoding="utf-8")
    assert settings.require_results(str(present), "The checked label set") == str(present)


def test_the_source_check_export_stops_before_reading_anything_when_results_is_not_given(tmp_path):
    done = subprocess.run([sys.executable, "pipeline/lunaris/export_dataset_source_checks.py",
                           "--out", str(tmp_path / "out.parquet")], cwd=BACKEND, capture_output=True, text=True,
                          env={**os.environ, "BCBN_RESULTS_DIR": ""})
    assert done.returncode != 0 and "source_check_table.csv) is needed and RESULTS_DIR is empty" in done.stderr
    assert not (tmp_path / "out.parquet").exists()


# --- The hand-made files in the repository (copied from Results on 2026-12-17) -------

def test_the_checked_labels_and_the_hand_checks_are_in_the_repository_by_default():
    labels = BACKEND / "pipeline/lunaris/label_sets/label_set_2026_10/label_set_final_2026-10-26.csv"
    hand = BACKEND / "pipeline/lunaris/source_check/hand_check_2026-11-02.csv"
    assert (settings.LABELS_FINAL_PATH, settings.SOURCE_CHECK_HAND) == (str(labels), str(hand))
    assert labels.is_file() and hand.is_file()
    import build_filter3_final as l7
    assert (l7.DEFAULT_LABELS, sc.DEFAULT_HAND) == (str(labels), str(hand))
    # The files L7 and L10 read from them: the columns they use.
    assert {"label_id", "record_id", "final_label"} <= set(labels.read_text(encoding="utf-8-sig").split("\n")[0].split(","))
    assert hand.read_text(encoding="utf-8").startswith("catalogue,record_id,title,link_checked,")


def test_the_repository_files_are_not_ignored_by_git():
    paths = [settings.LABELS_FINAL_PATH, settings.SOURCE_CHECK_HAND] + [str(p) for p in (LUNARIS / "source_check").glob("*")
                                                                         if p.suffix in (".py", ".md", ".csv", ".txt")]
    done = subprocess.run(["git", "check-ignore", *paths], cwd=BACKEND, capture_output=True, text=True)
    assert done.stdout == ""


def test_set_moves_the_repository_files_and_results_dir_does_not():
    code = "import lunaris_settings as s; print(s.LABELS_FINAL_PATH); print(s.SOURCE_CHECK_HAND); print(s.SOURCE_CHECK_CACHE)"
    done = run_python(code, "--set", "LABELS_FINAL=/tmp/labels.csv", "--set", "SOURCE_CHECK_HAND_FILE=/tmp/hand.csv",
                      "--set", "RESULTS_DIR=/tmp/results", "--set", "SOURCE_CHECK_DIR=check_2027-04")
    assert done.returncode == 0, done.stderr
    assert done.stdout.split("\n")[:3] == ["/tmp/labels.csv", "/tmp/hand.csv", "/tmp/results/check_2027-04/raw_cache"]
    done = run_python(code, "--set", "RESULTS_DIR=/tmp/results")
    assert done.stdout.split("\n")[:2] == [str(BACKEND / settings.LABELS_FINAL), str(BACKEND / settings.SOURCE_CHECK_HAND_FILE)]


def test_a_missing_repository_file_stops_with_the_setting_that_moves_it(tmp_path):
    with pytest.raises(SystemExit, match="is not at .*missing.csv; give it with --set LABELS_FINAL=<path> or --labels"):
        settings.require_file(str(tmp_path / "missing.csv"), "The checked label set", "LABELS_FINAL", "--labels")
    present = tmp_path / "there.csv"
    present.write_text("id\n", encoding="utf-8")
    assert settings.require_file(str(present), "The checked label set", "LABELS_FINAL") == str(present)


def test_l7_stops_on_a_missing_label_file_before_reading_anything(tmp_path):
    done = subprocess.run([sys.executable, "pipeline/lunaris/build_filter3_final.py", "--out", str(tmp_path / "out"),
                           "--labels", str(tmp_path / "missing.csv")], cwd=BACKEND, capture_output=True, text=True)
    assert done.returncode != 0 and "The checked label set (final_label) is needed and it is not at" in done.stderr
    assert not (tmp_path / "out").exists()


# --- The source check scripts -------------------------------------------------------

SOURCE_CHECK = LUNARIS / "source_check"


@pytest.mark.parametrize("name", ["source_check_fetch.py", "source_check_compare.py"])
def test_the_source_check_scripts_give_help_and_take_set(name):
    done = subprocess.run([sys.executable, str(SOURCE_CHECK / name), "--help"], cwd=BACKEND, capture_output=True,
                          text=True)
    assert done.returncode == 0, done.stderr
    assert "--cache" in done.stdout and "--set NAME=VALUE" in done.stdout


def test_the_source_check_reads_the_datasets_and_contact_from_the_settings():
    done = run_python("import source_check_common as c; print(c.DATASETS); print(c.USER_AGENT)", cwd=SOURCE_CHECK)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split("\n")[:2] == [str(BACKEND / "data/lunaris_export/lunaris_datasets.parquet"), CONTACT]


def test_every_source_check_file_has_the_pipeline_header():
    for path in SOURCE_CHECK.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for heading in ("What it does:", "When to run:", "Where it runs:", "Input:", "Output:", "Rules:"):
            assert f"\n{heading}" in text or text.startswith(f'"""\n{heading}'), (path.name, heading)


@pytest.mark.parametrize("name", ["source_check_fetch.py", "source_check_compare.py"])
def test_the_source_check_stops_when_results_dir_is_empty_and_no_folder_is_given(name):
    done = subprocess.run([sys.executable, str(SOURCE_CHECK / name)], cwd=BACKEND, capture_output=True, text=True,
                          env={**os.environ, "BCBN_RESULTS_DIR": ""})
    assert done.returncode != 0 and "RESULTS_DIR is empty" in done.stderr and "--cache" in done.stderr


def test_the_compare_stops_before_writing_over_an_earlier_table(tmp_path):
    (tmp_path / "cache").mkdir()
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "source_check_table.csv").write_text("id\nkept\n", encoding="utf-8")
    done = subprocess.run([sys.executable, str(SOURCE_CHECK / "source_check_compare.py"), "--cache",
                           str(tmp_path / "cache"), "--out", str(tmp_path / "out")], cwd=BACKEND,
                          capture_output=True, text=True)
    assert done.returncode != 0 and "already holds source_check_table.csv" in done.stderr
    assert (tmp_path / "out" / "source_check_table.csv").read_text(encoding="utf-8") == "id\nkept\n"


def test_no_source_check_request_goes_to_the_water_hub_or_the_hand_checked_catalogues():
    sys.path.insert(0, str(SOURCE_CHECK))
    import source_check_common as common
    rows = [{"source": "polardata.ca", "link": "https://www.polardata.ca/x", "id": "p", "platform": "Polar Data Catalogue"},
            {"source": common.CANWIN, "link": "https://canwin-datahub.ad.umanitoba.ca/data/dataset/lake-blitz",
             "id": f"oai:{common.CANWIN}:lake-blitz", "platform": "CanWIN"},
            {"source": "frdr-dfdr.ca-x", "link": "https://doi.org/10.20383/101", "id": "f", "platform": "FRDR"}]
    hosts = {common.host_of(url) for row in rows for _, url in common.jobs_for(row).values()}
    assert hosts == {"canwin-datahub.ad.umanitoba.ca", "doi.org", "api.datacite.org"}


def test_the_source_check_dates_are_settings():
    code = "import export_dataset_source_checks as sc; print(sc.CHECKED_ON, sc.FRDR_CHECKED_ON, sorted(set(sc.HAND_CHECKED_ON.values())))"
    done = run_python(code, "--set", "SOURCE_CHECK_DATE=2027-04-01", "--set", "SOURCE_CHECK_HAND_DATE=2027-04-03")
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "2027-04-01 2027-04-03 ['2027-04-03']"


# --- Every Mac script takes --set; no Fir script reads the settings ------------------

def header(path):
    text = path.read_text(encoding="utf-8")
    return text, (re.search(r"^Where it runs: (.*)$", text, re.M) or [None, ""])[1]


def test_every_mac_script_with_options_accepts_set():
    missing = []
    for path in sorted(list(LUNARIS.glob("*.py")) + list((LUNARIS / "llm").glob("*.py"))
                       + list((LUNARIS / "source_check").glob("*.py"))):
        text, where = header(path)
        if "parse_args()" in text and where.startswith("the Mac") and "add_set_option(parser)" not in text:
            missing.append(path.name)
    assert missing == []


def test_no_file_imported_on_fir_reads_the_settings_when_imported():
    for name in FIR_IMPORTED:
        tree = ast.parse((LUNARIS / name).read_text(encoding="utf-8"))
        top = [alias.name for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
               for alias in node.names] + [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]
        assert "lunaris_settings" not in top, name


# --- Values that used to be written into the code ------------------------------------

def test_the_label_sample_takes_any_number_of_trial_records():
    trial_ids = {f"t{n}" for n in range(25)}
    sample.check_trials_found(25, trial_ids, "sample.csv")
    with pytest.raises(SystemExit, match="expected all 25 trial records of sample.csv in the population, found 24"):
        sample.check_trials_found(24, trial_ids, "sample.csv")


def test_failed_filter2_records_follow_the_hand_decisions_for_any_harvest(tmp_path):
    """A fake run with 4 failed records, none of them the 2026-10-20 three."""
    import pandas as pd
    rows = [{"record_id": f"ok{n}", "concerns_living_things": True, "organisms": "", "organism_level": "none",
             "topic": "organisms", "about_organisms_themselves": "not_applicable",
             "ecological_purpose_stated": "not_applicable", "experimental_animals": "no", "extinct_only": "no",
             "form": "dataset", "language": "english", "model_reason": "", "model_error": None} for n in range(6)]
    rows += [{"record_id": f"bad{n}", "model_error": "timeout"} for n in range(4)]
    path = tmp_path / "run.csv"
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    hand = tmp_path / "hand.csv"
    hand.write_text("record_id,kept\nbad0,yes\nbad1,no\nbad2,yes\nbad3,no\n", encoding="utf-8")
    ids, answered_yes, failed_kept = build.biodiversity_ids(path, build.failed_decisions(hand))
    assert (answered_yes, failed_kept) == (6, 2) and {"bad0", "bad2"} <= ids and "bad1" not in ids
    hand.write_text("record_id,kept\nbad0,yes\nbad1,no\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="2 records .* have no LLM answer and no hand decision"):
        build.biodiversity_ids(path, build.failed_decisions(hand))
