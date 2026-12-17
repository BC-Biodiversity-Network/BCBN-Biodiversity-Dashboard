"""
What it does: Holds every folder and file name of one Lunaris harvest
  and its runs, the files outside the repository, and the contact sent
  with web requests, so that no Lunaris script has them written into its
  own code.
When to run: Never run on its own; read by the Lunaris scripts that run
  on the Mac (L1 to L11, the trials and checks) and by
  pipeline/dataone/dataone_settings.py (the three Lunaris files DataONE
  reads) and pipeline/build_api_datasets.py (the Lunaris harvest date).
  The scripts that run on Fir do not read it.
Where it runs: the Mac.
Input: none, apart from the command line: any value below can be given
  for one run with --set NAME=VALUE (for example
  --set HARVEST_DIR=data/lunaris/harvest_2027_03_01), and
  RESULTS_DIR also from the environment variable BCBN_RESULTS_DIR.
Output: none; it gives the scripts their paths.
Rules:
  1. Today's values are those of the 2026-10-20 harvest and its runs;
     for a new harvest, change them here (and commit), or give them with
     --set.
  2. Paths in the repository are relative to backend/ (or the repository
     root for the BC boundary), never to a person's home folder.
  3. The hand-made files the steps read (the checked label set, the
     source check's hand checks) are in the repository, next to the code
     that reads them. Files that still live outside the repository (the
     November 2026 source check's table and not_checked.csv, the BC
     species summary) are under RESULTS_DIR, which is empty until a
     person fills it in; a step that needs one of them stops with a
     message saying which file and how to give it.
  4. --set accepts the names below and those of
     pipeline/dataone/dataone_settings.py (a DataONE script reads both
     files), and stops on any other.
Details: below.

How a value is given, in order (the last one wins):
  1. the value written in this file;
  2. for RESULTS_DIR only, the environment variable BCBN_RESULTS_DIR;
  3. --set NAME=VALUE on the command line of the script being run
     (several --set options can be given). Numbers are read as numbers.

The paths the scripts use (HARVEST, UNION_MERGED and so on) are worked out
from the values after these overrides, at the bottom of this file, so
overriding one name, such as HARVEST_DIR, moves every path built from it.
"""

import ast
import os
import re
import sys

BACKEND = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
REPO = os.path.dirname(BACKEND)

# ---------------------------------------------------------------------------
# The values. Each comment says what the value is, which step writes the
# folder or file, and which steps read it.
# ---------------------------------------------------------------------------

# The harvest folder, relative to backend/. Written by
# lunaris_harvest_only.py (L1, its --outdir, by default
# data/lunaris/harvest_YYYY_MM_DD of the day it starts; until 2026-12-16
# the harvests were kept in exploration/lunaris/): lunaris_full_harvest.parquet
# and lunaris_raw_xml.parquet (check_harvest.py, L2, is given the folder on
# its command line). Read by build_bc_filter_rules.py (L4),
# geo_filter_prepare.py (L6a), build_filter3_final.py (L7),
# compare_filter2_35b.py (L8a), build_filter3_union.py (L8c),
# export_lunaris_datasets.py (L9), the trials and checks, and DataONE's
# match_lunaris.py (D6), build_filter2_union.py (D7c) and
# build_filter3_final.py (D8d). pipeline/build_api_datasets.py reads the
# harvest date from this name, so the folder must stay harvest_YYYY_MM_DD.
HARVEST_DIR = "data/lunaris/harvest_2026_10_20"

# The merged CSVs of the two filter 2 runs on the harvest (qwen3.5:4b and
# qwen3.6:35b-a3b), relative to backend/. Written on Fir by the L3b scripts
# and merge_results.py (L3c), copied back. Read by compare_filter2_35b.py
# (L8a), build_filter3_union.py (L8c), export_lunaris_datasets.py (L9) and
# the filter 2 follow-up checks. (build_bc_filter_rules.py, L4, is given the
# 4b CSV on its command line, --llm-results.)
FILTER2_RUN_4B_CSV = "data/lunaris_llm_runs/harvest_2026_10_20/trial_qwen3.5-4b-fir_v6_harvest_2026_10_20.csv"
FILTER2_RUN_35B_CSV = ("data/lunaris_llm_runs/fir_harvest_2026_10_20_qwen3.6-35b-a3b_nofa/"
                       "trial_qwen3.6-35b-a3b-fir-nofa_v6_harvest_2026_10_20_qwen3.6-35b-a3b_nofa.csv")

# The merged CSVs of the two models' runs on the 900 test records, and the
# reviewed labels of those records, relative to backend/. The runs are
# written on Fir (L3b, L3c); the labels are hand-kept, in git, next to
# score_trial.py, whose decide() they were scored with. Read by
# compare_filter2_35b.py (L8a, the 35b run and the labels) and
# filter2_35b_followups.py (both runs and the labels).
FILTER2_TEST_4B_CSV = "data/lunaris_llm_runs/fir_test900/trial_qwen3.5-4b-fir_v6_test900.csv"
FILTER2_TEST_35B_CSV = ("data/lunaris_llm_runs/fir_test900_qwen3.6-35b-a3b_nofa/"
                        "trial_qwen3.6-35b-a3b-fir-nofa_v6_test900_qwen3.6-35b-a3b_nofa.csv")
TEST_SET_LABELS = "pipeline/lunaris/llm/test_set_reviewed_harvest_2026_10.csv"

# The rules files of filter 3, step 1, relative to backend/. Written by
# build_bc_filter_rules.py (L4): RULES_FIRST is its default output; RULES
# is the file of the current build (L4 run again on 2026-10-22 with its
# output named so). RULES is read by geo_filter_prepare.py (L6a),
# build_filter3_final.py (L7), compare_filter2_35b.py (L8a) and
# build_label_sample.py; RULES_FIRST by geo_pass1_trial.py.
RULES_FIRST = "data/lunaris_bc_filter/rules_2026_10.csv"
RULES = "data/lunaris_bc_filter/rules_2026_10_v2.csv"

# The geography run folders copied back from Fir, relative to backend/.
# Written on Fir by the L6b scripts. GEO_RUN (the needs_llm records of
# RULES) is read by build_filter3_final.py (L7) and
# export_lunaris_datasets.py (L9); GEO_LABEL_RUN (the 150 labelled records)
# by L7; GEO_RUN_NEW (L8b: the records only the 35b filter 2 run keeps) by
# build_filter3_union.py (L8c) and L9.
GEO_RUN = "data/lunaris_bc_filter/fir_runs/needs_llm_qwen3.6-35b-a3b_nofa"
GEO_LABEL_RUN = "data/lunaris_bc_filter/fir_runs/label150_qwen3.6-35b-a3b_nofa"
GEO_RUN_NEW = "data/lunaris_bc_filter/fir_runs/needs_llm_new35b_qwen3.6-35b-a3b_nofa"

# What build_filter3_union.py (L8c) requires of the GEO_RUN_NEW run: its
# model, prompts and flash attention setting (run.json and
# flash_attention.txt, written on Fir by the L6b scripts).
GEO_RUN_MODEL = "qwen3.6:35b-a3b"
GEO_RUN_PASS1_PROMPT = "v3"
GEO_RUN_PASS2_PROMPT = "C4"
GEO_RUN_FLASH_ATTENTION = "off"

# The filter 3 output folders, relative to backend/. FILTER3_FINAL_DIR is
# written by build_filter3_final.py (L7) and read by compare_filter2_35b.py
# (L8a), build_filter3_union.py (L8c) and the follow-up checks;
# FILTER2_COMPARE_DIR is the folder compare_filter2_35b.py (L8a) was given
# as --out (L8a has no default); it holds rules_newly_kept_35b.csv, read
# by L8c and filter2_35b_check_new.py;
# FILTER3_UNION_DIR by build_filter3_union.py (L8c), read by
# export_lunaris_datasets.py (L9), filter3_union_sample.py and DataONE's
# D6, D8a and D8d.
FILTER3_FINAL_DIR = "data/lunaris_bc_filter/filter3_final"
FILTER2_COMPARE_DIR = "data/lunaris_llm_runs/filter2_35b_compare"
FILTER3_UNION_DIR = "data/lunaris_bc_filter/filter3_final_union"

# The 200-record label sample of filter 3, relative to backend/. Written by
# build_label_sample.py; filled in by hand (the checked labels are
# LABELS_FINAL below).
LABEL_SAMPLE_DIR = "data/lunaris_bc_filter/label_set_2026_10"

# The export folder, relative to backend/. Written by
# export_lunaris_datasets.py (L9, lunaris_datasets.parquet) and
# export_dataset_species_links.py (L11c, dataset_species_links.parquet).
# Read by export_dataset_source_checks.py (L10), match_dataset_species.py
# (L11a), L11c, the place lookup trial, record_text_coordinates.py,
# DataONE's export_dataone_datasets.py (D9) and build_api_datasets.py.
EXPORT_DIR = "data/lunaris_export"

# BC's outline, relative to the repository root. Written by
# pipeline/gbif/make_gbif_boundary.py (a copy is kept here for the map).
# The default of every Lunaris script's --bc-boundary.
BC_BOUNDARY = "frontend/src/geo/bc_boundary_gbif.wkt"

# The checked labels of the 200-record label sample (final_label), made by
# hand from build_label_sample.py's files, relative to backend/ (in git;
# copied on 2026-12-17 from label_set_2026_10/ in Lucia's Results folder).
# Read by build_filter3_final.py (L7, the accuracy check).
LABELS_FINAL = "pipeline/lunaris/label_sets/label_set_2026_10/label_set_final_2026-10-26.csv"

# Lucia's hand checks of the November 2026 source check (the datasets the
# API check could not reach or read, checked by hand on 2 and 3 November
# 2026), relative to backend/ (in git, next to the source check scripts;
# copied on 2026-12-17 from lunaris_source_check_2026-11/ in the Results
# folder). Read by source_check/source_check_compare.py and
# export_dataset_source_checks.py (L10).
SOURCE_CHECK_HAND_FILE = "pipeline/lunaris/source_check/hand_check_2026-11-02.csv"

# The folder outside the repository that holds what is still not in git:
# the November 2026 source check's folder (its table is 3.7 MB, its raw
# answers 107 MB) and the BC species summary (3.4 MB) (on Lucia's computer,
# the Results folder next to the repository). Empty here on purpose: a
# person fills it in with --set RESULTS_DIR=... or the environment variable
# BCBN_RESULTS_DIR. Every name below until SOURCE_CHECK_HAND_DATE is a
# folder or file in it.
RESULTS_DIR = ""

# The folder of one run of the source check (the check of the original
# catalogues), in RESULTS_DIR. Written by the scripts in
# pipeline/lunaris/source_check/: source_check_fetch.py caches the raw
# answers in its raw_cache/, and source_check_compare.py writes
# source_check_table.csv, not_checked.csv and the lists and report there.
# Read by export_dataset_source_checks.py (L10): source_check_table.csv and
# not_checked.csv. SOURCE_CHECK_DATE is the day of the check, and
# SOURCE_CHECK_HAND_DATE the day of the FRDR, Water Hub and PANGAEA hand
# checks, written into each row L10 writes.
SOURCE_CHECK_DIR = "lunaris_source_check_2026-11"
SOURCE_CHECK_DATE = "2026-11-02"
SOURCE_CHECK_HAND_DATE = "2026-11-03"

# The BC species list the old taxon extraction matches names against.
# Written by pipeline/gbif/build_species_summary.py; read by
# build_lunaris_taxa.py (not part of the update).
BC_SPECIES_SUMMARY = "bc_species_summary.csv"

# The User-Agent of every web request the Lunaris scripts send: the
# project and a contact. Sent by lunaris_harvest_only.py (L1, the Lunaris
# feed), check_harvest.py --live (L2, the Lunaris feed) and
# check_dataset_species_names.py (L11b, GBIF's species API).
USER_AGENT = "BCBN-Dashboard (BC Biodiversity Network, UBC; bcbn@biodiversity.ubc.ca)"

# ---------------------------------------------------------------------------
# Overrides: the environment variable, then --set on the command line.
# ---------------------------------------------------------------------------

SET_OPTION = "--set"
_NAMES = [name for name in list(globals()) if name.isupper() and name not in ("BACKEND", "REPO", "SET_OPTION")]
# The other settings file: a DataONE script reads both, so a --set name of
# either is accepted by both.
OTHER_SETTINGS = os.path.join(BACKEND, "pipeline", "dataone", "dataone_settings.py")


class SettingsError(SystemExit):
    """A setting given on the command line, or a file a setting names, is wrong or missing."""


def setting_names(path):
    """
    Return the names of the values in a settings file (the upper-case names
    given a value before its SET_OPTION line), read without importing it;
    an empty set when the file is not there.
    """
    if not os.path.exists(path):
        return set()
    names = set()
    for node in ast.parse(open(path, encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if "SET_OPTION" in targets:
                break
            names.update(t for t in targets if t.isupper() and t not in ("BACKEND", "REPO"))
    return names


def _value_of(name, text):
    """Return text as the type of the setting's current value (a number for a number), or stop."""
    current = globals()[name]
    if isinstance(current, bool) or isinstance(current, dict):
        raise SettingsError(f"STOPPED: the setting {name} cannot be given with {SET_OPTION}")
    if isinstance(current, int):
        try:
            return int(text.replace("_", "").replace(",", ""))
        except ValueError:
            raise SettingsError(f"STOPPED: {SET_OPTION} {name}={text!r}: {name} must be a whole number") from None
    return text


def overrides_from(argv):
    """
    Return the --set NAME=VALUE pairs in argv that name a value of this
    file, as {name: value}. A name of the other settings file is left to
    it; any other name, or a pair without "=", stops with a message. Both
    "--set NAME=VALUE" and "--set=NAME=VALUE" are read.
    """
    found, others = {}, None
    for index, word in enumerate(argv):
        if word == SET_OPTION and index + 1 < len(argv):
            pair = argv[index + 1]
        elif word.startswith(SET_OPTION + "="):
            pair = word[len(SET_OPTION) + 1:]
        else:
            continue
        name, sep, text = pair.partition("=")
        if not sep:
            raise SettingsError(f"STOPPED: {SET_OPTION} needs NAME=VALUE, not {pair!r}")
        if name not in _NAMES:
            others = setting_names(OTHER_SETTINGS) if others is None else others
            if name in others:
                continue
            raise SettingsError(f"STOPPED: {SET_OPTION} {name}: there is no setting called {name} "
                                f"(see pipeline/lunaris/lunaris_settings.py)")
        found[name] = _value_of(name, text)
    return found


if os.environ.get("BCBN_RESULTS_DIR"):
    RESULTS_DIR = os.environ["BCBN_RESULTS_DIR"]
globals().update(overrides_from(sys.argv[1:]))


def add_set_option(parser):
    """Add --set NAME=VALUE to a script's argparse parser (the values are read when this file is imported)."""
    parser.add_argument(SET_OPTION, action="append", default=[], metavar="NAME=VALUE",
                        help="give a value of pipeline/lunaris/lunaris_settings.py for this run "
                             "(can be repeated), for example --set HARVEST_DIR=data/lunaris/harvest_2027_03_01")


# ---------------------------------------------------------------------------
# The paths the scripts use, worked out from the values above. Paths in the
# repository are given relative to backend/, as the scripts' defaults
# always were (the scripts are run from backend/), except the BC boundary.
# ---------------------------------------------------------------------------

HARVEST = os.path.join(HARVEST_DIR, "lunaris_full_harvest.parquet")
# The harvest's date, from its folder name (harvest_2026_10_20 gives
# 2026-10-20), for the reports; the folder name itself when it has none.
_DATE = re.search(r"harvest_(\d{4})_(\d{2})_(\d{2})$", HARVEST_DIR.rstrip("/"))
HARVEST_DATE = "-".join(_DATE.groups()) if _DATE else os.path.basename(HARVEST_DIR.rstrip("/"))
RAW_XML = os.path.join(HARVEST_DIR, "lunaris_raw_xml.parquet")
FILTER3_MERGED = os.path.join(FILTER3_FINAL_DIR, "filter3_merged.csv")
RULES_NEWLY_KEPT = os.path.join(FILTER2_COMPARE_DIR, "rules_newly_kept_35b.csv")
UNION_MERGED = os.path.join(FILTER3_UNION_DIR, "filter3_merged.csv")
EXPORT_DATASETS = os.path.join(EXPORT_DIR, "lunaris_datasets.parquet")
EXPORT_LINKS = os.path.join(EXPORT_DIR, "dataset_species_links.parquet")
BC_BOUNDARY_PATH = os.path.normpath(os.path.join(REPO, BC_BOUNDARY))
HEADERS = {"User-Agent": USER_AGENT}


def in_backend(path):
    """Return a path given relative to backend/ (or an absolute one) as an absolute path."""
    return os.path.normpath(os.path.join(BACKEND, os.path.expanduser(path)))


def results_path(*parts):
    """
    Return a path under RESULTS_DIR, or None when RESULTS_DIR is not filled
    in. Nothing is checked here; require_results says what is missing.
    """
    if not RESULTS_DIR:
        return None
    return os.path.join(os.path.expanduser(RESULTS_DIR), *parts)


def require_file(path, what, setting, option=None):
    """
    Return path if it is there; otherwise stop with a message that names
    the file (what), where it was looked for, and how to give another:
    the setting (--set SETTING=<path>) or the script's own option.
    """
    if os.path.exists(path):
        return path
    how = f"give it with {SET_OPTION} {setting}=<path>"
    if option:
        how += f" or {option}"
    raise SettingsError(f"STOPPED: {what} is needed and it is not at {path}; {how}.")


def require_results(path, what, option=None):
    """
    Return path if it is there; otherwise stop with a message that names
    the file (what), where it was looked for, and how to give it: the
    setting RESULTS_DIR (or BCBN_RESULTS_DIR), or the script's own option.
    """
    if path is not None and os.path.exists(path):
        return path
    how = (f"Fill in RESULTS_DIR (--set RESULTS_DIR=<folder> or the environment variable "
           f"BCBN_RESULTS_DIR), the folder outside the repository that holds it")
    if option:
        how += f", or give the file with {option}"
    where = "RESULTS_DIR is empty" if path is None else f"it is not at {path}"
    raise SettingsError(f"STOPPED: {what} is needed and {where}. {how}.")


# In the repository.
LABELS_FINAL_PATH = in_backend(LABELS_FINAL)
SOURCE_CHECK_HAND = in_backend(SOURCE_CHECK_HAND_FILE)
# Under RESULTS_DIR (None while it is empty).
SOURCE_CHECK = results_path(SOURCE_CHECK_DIR)
SOURCE_CHECK_CACHE = results_path(SOURCE_CHECK_DIR, "raw_cache")
SOURCE_CHECK_TABLE = results_path(SOURCE_CHECK_DIR, "source_check_table.csv")
SOURCE_CHECK_NOT_CHECKED = results_path(SOURCE_CHECK_DIR, "not_checked.csv")
BC_SPECIES_SUMMARY_PATH = results_path(BC_SPECIES_SUMMARY)
