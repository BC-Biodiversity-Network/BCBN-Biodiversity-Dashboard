"""What it checks: The DataONE settings file works, and the checks pass on a
  new harvest but still stop a broken one.
Tests: backend/pipeline/dataone/dataone_settings.py and the scripts that use it
  (prepare_filter2_input.py, prepare_cut_rerun.py, build_filter2_union.py,
  prepare_filter3_input.py, build_filter3_final.py)
Test data: small fake harvests in a temporary folder.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_dataone_settings.py

Tests for dataone_settings.py and for the DataONE checks that used to stop
on a count written into the code (2026-12-16). Each check is run on a small
fake harvest whose counts differ from the 2026-11-18 ones, which must pass,
and on a broken one, which must still stop.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

BACKEND = Path(__file__).resolve().parents[1]
for folder in ("pipeline/dataone", "pipeline/lunaris/llm", "pipeline/lunaris"):
    sys.path.insert(0, str(BACKEND / folder))
import build_filter3_final as lunaris_final  # noqa: E402,F401  (the Lunaris one, first, as build_filter3_rules needs)
import build_filter2_union as bfu  # noqa: E402
import dataone_settings as settings  # noqa: E402
import prepare_cut_rerun as pcr  # noqa: E402
import prepare_filter2_input as pf2  # noqa: E402
import prepare_filter3_input as pf3  # noqa: E402

SPEC = importlib.util.spec_from_file_location("dataone_build_filter3_final_for_settings",
                                              BACKEND / "pipeline" / "dataone" / "build_filter3_final.py")
f3 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(f3)

DATAONE = BACKEND / "pipeline" / "dataone"


# --- The settings file ---------------------------------------------------------------

def test_no_path_to_a_home_folder_in_the_dataone_code():
    for path in list(DATAONE.glob("*.py")) + [BACKEND / "pipeline" / "build_api_datasets.py"]:
        text = path.read_text(encoding="utf-8")
        assert "/Users/" not in text and "~/Desktop" not in text and "expanduser(\"~" not in text, path.name


def test_todays_values_are_the_2026_11_18_ones():
    assert settings.HARVEST == str(BACKEND / "data" / "dataone" / "harvest_2026_11_18")
    assert settings.FILTER2_RUN_DIRS["4b"].endswith("filter2_runs/fir_dataone_harvest_2026_11_18")
    assert settings.FILTER3_RUN.endswith("filter3_runs/dataone_needs_llm_qwen3.6-35b-a3b_nofa")
    assert settings.BC_BOUNDARY_PATH == str(BACKEND.parent / "frontend" / "src" / "geo" / "bc_boundary_gbif.wkt")
    assert (settings.HARVEST_REQUEST_LIMIT, settings.DOCUMENT_REQUEST_LIMIT) == (200, 5400)


def test_set_reads_names_and_numbers_and_stops_on_anything_else():
    assert settings.overrides_from(["x", "--set", "HARVEST_NAME=harvest_2027_03_01",
                                    "--set=HARVEST_REQUEST_LIMIT=150"]) == {
        "HARVEST_NAME": "harvest_2027_03_01", "HARVEST_REQUEST_LIMIT": 150}
    with pytest.raises(SystemExit, match="no setting called HARVEST"):
        settings.overrides_from(["--set", "HARVEST=x"])
    with pytest.raises(SystemExit, match="NAME=VALUE"):
        settings.overrides_from(["--set", "HARVEST_NAME"])
    with pytest.raises(SystemExit, match="whole number"):
        settings.overrides_from(["--set", "HARVEST_REQUEST_LIMIT=many"])


def test_set_on_the_command_line_moves_every_path_built_from_it():
    code = ("import dataone_settings as s; print(s.HARVEST); print(s.MATCH); print(s.FILTER2_FULL_RUN); "
            "print(s.LABELS[0][1])")
    out = subprocess.run([sys.executable, "-c", code, "--set", "HARVEST_NAME=harvest_2027_03_01",
                          "--set", "FILTER2_FULL_RUN_NAME=dataone_harvest_2027_03_01",
                          "--set", "RESULTS_DIR=/tmp/results"],
                         cwd=DATAONE, capture_output=True, text=True, check=True,
                         env={**os.environ, "BCBN_RESULTS_DIR": ""}).stdout.split("\n")
    assert out[0].endswith("data/dataone/harvest_2027_03_01")
    assert out[1].endswith("data/dataone/harvest_2027_03_01/dataone_lunaris_match.parquet")
    assert out[2].endswith("filter2_input/dataone_harvest_2027_03_01")
    # The label sets are in the repository: RESULTS_DIR does not move them.
    assert out[3] == str(BACKEND / "pipeline/dataone/label_sets/dataone_label_set_2026-11-19/"
                                   "lucia_labels_final_and_comparison.csv")


LABEL_SETS = BACKEND / "pipeline" / "dataone" / "label_sets"


def test_the_label_sets_are_in_the_repository_by_default():
    assert settings.LABEL_SET_FIRST_CSV == str(LABEL_SETS / "dataone_label_set_2026-11-19" / "label_set.csv")
    assert [(name, path, column) for name, path, column in settings.LABELS] == [
        ("first label set", str(LABEL_SETS / "dataone_label_set_2026-11-19" / "lucia_labels_final_and_comparison.csv"),
         "lucia_bc_class_final"),
        ("BC set, first 50", str(LABEL_SETS / "dataone_bc_label_set_2026-11-23" / "claude_bc_labels_first50.csv"),
         "bc_class"),
        ("BC set, strict 50", str(LABEL_SETS / "dataone_bc_label_set_2026-11-23_strict" /
                                  "claude_bc_labels_strict50.csv"), "bc_class")]
    assert pf2.LABEL_SET == settings.LABEL_SET_FIRST_CSV and f3.LABELS == settings.LABELS
    # Every file a step reads is there, with the id and label columns it reads.
    for _, path, column in settings.LABELS:
        assert {"id", column} <= set(pd.read_csv(path, nrows=0, encoding="utf-8-sig").columns), path
    for folder in ("dataone_label_set_2026-11-19", "dataone_bc_label_set_2026-11-23"):
        assert "id" in pd.read_csv(LABEL_SETS / folder / "label_set.csv", nrows=0, encoding="utf-8-sig").columns
    assert (LABEL_SETS / "dataone_label_set_2026-11-19" / "README.txt").is_file()
    assert len(pf2.test_ids()) == 200


def test_the_label_sets_are_not_ignored_by_git():
    paths = [str(p) for p in LABEL_SETS.rglob("*") if p.is_file()]
    assert len(paths) == 6
    done = subprocess.run(["git", "check-ignore", *paths], cwd=BACKEND, capture_output=True, text=True)
    assert done.stdout == ""


def test_set_label_sets_dir_moves_every_label_file_and_results_dir_does_not():
    code = "import dataone_settings as s; print(s.LABEL_SET_FIRST_CSV); print(s.LABELS[2][1]); print(s.FILTER3_RESULTS)"
    out = subprocess.run([sys.executable, "-c", code, "--set", "LABEL_SETS_DIR=/tmp/old_results",
                          "--set", "RESULTS_DIR=/tmp/results"], cwd=DATAONE, capture_output=True, text=True,
                         check=True, env={**os.environ, "BCBN_RESULTS_DIR": ""}).stdout.split("\n")
    assert out[:3] == ["/tmp/old_results/dataone_label_set_2026-11-19/label_set.csv",
                       "/tmp/old_results/dataone_bc_label_set_2026-11-23_strict/claude_bc_labels_strict50.csv",
                       "/tmp/results/dataone_filter3_final_2026-11-24"]


def test_a_missing_label_file_stops_with_the_setting_that_moves_it(tmp_path):
    with pytest.raises(SystemExit, match="is not at .*missing.csv; give its folder with --set LABEL_SETS_DIR=<folder>, "
                                         "or the file with --label-set"):
        settings.require_file(str(tmp_path / "missing.csv"), "The first label set", "LABEL_SETS_DIR", "--label-set")


def test_a_file_outside_the_repository_that_is_not_given_stops_with_how_to_give_it(tmp_path):
    with pytest.raises(SystemExit, match="RESULTS_DIR is empty.*BCBN_RESULTS_DIR.*--label-set"):
        settings.require_results(None, "The first label set", "--label-set")
    with pytest.raises(SystemExit, match="it is not at"):
        settings.require_results(str(tmp_path / "missing.csv"), "The first label set")
    present = tmp_path / "there.csv"
    present.write_text("id\n", encoding="utf-8")
    assert settings.require_results(str(present), "The first label set") == str(present)


# --- A small fake harvest ------------------------------------------------------------

def fake_harvest(tmp_path, to_filter2=7, reuse=2, no_text=1, extra_match=None):
    """
    Write a groups file (to_filter2 records r0..r<to_filter2-1>, plus two not
    sent), a match file (one row per record sent, the first `reuse` reusing
    Lunaris), a multi-box file and a no-text list (the last `no_text` records
    not reused), with counts far from the 2026-11-18 ones.
    """
    ids = [f"r{n}" for n in range(to_filter2)]
    groups = pd.DataFrame({"id": ids + ["out1", "out2"], "datasource": "urn:node:X",
                           "group": ["no_box"] * to_filter2 + ["entirely_outside"] * 2, "reason": "",
                           "to_filter2": [True] * to_filter2 + [False, False]})
    match_ids = ids + (extra_match or [])
    match = pd.DataFrame({"id": match_ids, "reuse_lunaris": [n < reuse for n in range(len(match_ids))],
                          "lunaris_filter2_summary": "yes"})
    paths = {name: tmp_path / name for name in ("groups.parquet", "match.parquet", "multibox.parquet",
                                                 "no_text.csv")}
    groups.to_parquet(paths["groups.parquet"], index=False)
    match.to_parquet(paths["match.parquet"], index=False)
    pd.DataFrame({"id": ["r1"]}).to_parquet(paths["multibox.parquet"], index=False)
    pd.DataFrame({"id": ids[len(ids) - no_text:]}).to_csv(paths["no_text.csv"], index=False)
    return paths, ids


# --- D7a: the selection and the label set --------------------------------------------

def test_the_full_run_selection_works_for_any_count(tmp_path, capsys):
    paths, ids = fake_harvest(tmp_path, to_filter2=7, reuse=2)
    selected = pf2.full_ids(paths["groups.parquet"], paths["match.parquet"])
    assert selected == set(ids[2:])
    assert "selected for the full run: 5 records (7 with to_filter2 true, less 2 that reuse Lunaris)" in \
        capsys.readouterr().out


def test_the_full_run_selection_stops_when_the_match_table_is_from_another_groups_file(tmp_path):
    paths, _ = fake_harvest(tmp_path, extra_match=["from_another_run"])
    with pytest.raises(SystemExit, match="does not hold exactly the 7 records"):
        pf2.full_ids(paths["groups.parquet"], paths["match.parquet"])


def test_a_label_set_of_any_size_is_read_and_a_repeated_id_stops(tmp_path):
    good = tmp_path / "label_set.csv"
    pd.DataFrame({"id": ["a", "b", "c"]}).to_csv(good, index=False)
    assert pf2.test_ids(str(good)) == ["a", "b", "c"]
    bad = tmp_path / "twice.csv"
    pd.DataFrame({"id": ["a", "a"]}).to_csv(bad, index=False)
    with pytest.raises(SystemExit, match="no id twice"):
        pf2.test_ids(str(bad))
    with pytest.raises(SystemExit, match="it is not at"):
        pf2.test_ids(str(tmp_path / "missing.csv"))


# --- D7c: the context of the union ---------------------------------------------------

def test_the_union_context_works_for_any_count(tmp_path):
    paths, ids = fake_harvest(tmp_path, to_filter2=7, reuse=2, no_text=1)
    groups, multibox, match, no_text = bfu.read_context(paths["groups.parquet"], paths["multibox.parquet"],
                                                        paths["match.parquet"], paths["no_text.csv"])
    assert len(groups) == 7 and no_text == {"r6"} and multibox == {"r1"}
    assert bfu.run_records(groups, match, no_text) == {"r2", "r3", "r4", "r5"}


def test_the_union_context_stops_when_the_files_do_not_fit_together(tmp_path):
    paths, _ = fake_harvest(tmp_path, extra_match=["stray"])
    with pytest.raises(SystemExit, match="does not hold exactly the 7 records sent to filter 2"):
        bfu.read_context(paths["groups.parquet"], paths["multibox.parquet"], paths["match.parquet"],
                         paths["no_text.csv"])
    paths, _ = fake_harvest(tmp_path)
    pd.DataFrame({"id": ["r0"]}).to_csv(paths["no_text.csv"], index=False)   # r0 reuses Lunaris
    with pytest.raises(SystemExit, match="not selected for the filter 2 run"):
        bfu.read_context(paths["groups.parquet"], paths["multibox.parquet"], paths["match.parquet"],
                         paths["no_text.csv"])


# --- The cut reruns ------------------------------------------------------------------

def patch_cut(monkeypatch, cut_4b, cut_35b, errors_4b, errors_35b, results=None):
    """Make choose_ids read made-up cut sets and error kinds instead of the real run folders."""
    monkeypatch.setattr(pcr, "RUN_DIRS", {"4b": "run4b", "35b": "run35b"})
    monkeypatch.setattr(pcr, "cut_ids_from_union", lambda: {"4b": set(cut_4b), "35b": set(cut_35b)})
    by_run = results or {"run4b": set(cut_4b), "run35b": set(cut_35b)}
    monkeypatch.setattr(pcr, "cut_ids_from_results", lambda run_dir: by_run[run_dir])
    monkeypatch.setattr(pcr, "last_error_kinds", lambda run_dir: {"run4b": errors_4b, "run35b": errors_35b}[run_dir])


def test_the_cut_records_are_chosen_for_any_count(monkeypatch):
    patch_cut(monkeypatch, {"a", "b"}, {"a", "b", "c", "d"}, {"c": "bad_json", "d": "timeout"}, {})
    ids, counts, one_side = pcr.choose_ids()
    assert ids == {"a", "b", "c", "d"} and counts == {"4b": 2, "35b": 4}
    assert one_side == {"4b": {}, "35b": {"c": "bad_json", "d": "timeout"}}
    assert pcr.one_side_note(one_side) == {"bad_json_in_4b_cut_in_35b": "c", "timeout_in_4b_cut_in_35b": "d"}


def test_the_cut_records_stop_when_the_run_folders_disagree_or_a_good_answer_would_be_replaced(monkeypatch):
    patch_cut(monkeypatch, {"a"}, {"a"}, {}, {}, results={"run4b": {"a", "x"}, "run35b": {"a"}})
    with pytest.raises(SystemExit, match="are not the union file's"):
        pcr.choose_ids()
    patch_cut(monkeypatch, {"a"}, {"a", "c"}, {}, {})          # c was answered by 4b: no error there
    with pytest.raises(SystemExit, match="have no error in the 4b run"):
        pcr.choose_ids()
    patch_cut(monkeypatch, set(), set(), {}, {})
    with pytest.raises(SystemExit, match="nothing to ask again"):
        pcr.choose_ids()


# --- D8b and D8d ---------------------------------------------------------------------

def test_the_records_for_the_model_are_any_number_when_the_rules_table_is_current():
    rules = pd.DataFrame({"id": ["a", "b", "c"], "route": ["llm", "rule", "llm"]})
    assert pf3.llm_ids(rules, kept=3) == ["a", "c"]
    with pytest.raises(SystemExit, match="filter 2 keeps 4"):
        pf3.llm_ids(rules, kept=4)


def test_any_number_of_lunaris_disagreements_is_found_without_stopping():
    union = pd.DataFrame({"id": ["a", "b", "c", "d"], "datasource": "urn:node:X",
                          "match_type": ["doi", "uuid", "doi", "title_only"],
                          "reuse_lunaris": [False, False, False, False], "title_similarity": [0.5, 0.6, 0.7, 0.8],
                          "keep_union": [False, True, True, False],
                          "lunaris_decision": ["yes", "no", "yes", "yes"]})
    differ = f3.low_similarity_disagreements(union)
    assert list(differ["id"]) == ["a", "b"]
