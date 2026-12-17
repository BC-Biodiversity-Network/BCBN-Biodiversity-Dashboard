"""
What it does: Holds every folder and file name of one DataONE harvest
  and its runs, the files outside the repository, and the request limits,
  so that no DataONE script has them written into its own code.
When to run: Never run on its own; read by every DataONE script (D1 to
  D9, the label set scripts, prepare_cut_rerun.py, dataone_node_list.py)
  and by pipeline/build_api_datasets.py.
Where it runs: either.
Input: none, apart from the command line: any value below can be given
  for one run with --set NAME=VALUE (for example
  --set HARVEST_NAME=harvest_2027_03_01), and RESULTS_DIR also from the
  environment variable BCBN_RESULTS_DIR.
Output: none; it gives the scripts their paths.
Rules:
  1. Today's values are those of the 2026-11-18 harvest and its runs;
     for a new harvest, change them here (and commit), or give them with
     --set.
  2. Paths in the repository are relative to backend/ (or the repository
     root for the BC boundary), never to a person's home folder.
  3. The label sets are in the repository, in LABEL_SETS_DIR
     (pipeline/dataone/label_sets). The folders of results written for
     people to read (D8d's counts and scores) are outside it, under
     RESULTS_DIR, which is empty until a person fills it in; a step that
     needs one of them stops with a message saying which file and how to
     give it.
  4. --set accepts the names below and those of
     pipeline/lunaris/lunaris_settings.py (read by this file), and stops
     on any other.
  5. The three Lunaris files DataONE reads come from
     pipeline/lunaris/lunaris_settings.py, not from here.
Details: below.

How a value is given, in order (the last one wins):
  1. the value written in this file;
  2. for RESULTS_DIR only, the environment variable BCBN_RESULTS_DIR;
  3. --set NAME=VALUE on the command line of the script being run
     (several --set options can be given). Numbers are read as numbers.

The paths every script uses (HARVEST, FILTER2_RUN_DIRS and so on) are
worked out from the values after these overrides, at the bottom of this
file, so overriding one name, such as HARVEST_NAME, moves every path
built from it.
"""

import os
import sys

BACKEND = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
REPO = os.path.dirname(BACKEND)

# ---------------------------------------------------------------------------
# The values. Each comment says what the value is, which step writes the
# folder or file, and which steps read it.
# ---------------------------------------------------------------------------

# The DataONE data folder, relative to backend/. Every folder below lives
# in it. (A check run can point it at another folder with --set.)
DATA_DIR = "data/dataone"

# The harvest folder, in DATA_DIR. Written by harvest_dataone.py (D1, its
# --outdir), then filled by mark_versions.py (D2), fetch_multibox_documents.py
# (D3), classify_multibox_records.py (D4), build_dataone_groups.py (D5) and
# match_lunaris.py (D6). Read by D2 to D9, the label set scripts and
# build_api_datasets.py (which also reads the harvest date from this name,
# so it must stay harvest_YYYY_MM_DD).
HARVEST_NAME = "harvest_2026_11_18"

# The filter 2 input folders, in DATA_DIR/filter2_input. Written by
# prepare_filter2_input.py (D7a); copied to Fir and run there with the
# Lunaris L3b scripts (D7b). The full run's name is also how the cut
# reruns name the run they repeat (prepare_cut_rerun.py writes it into
# their run.json; build_filter2_union.py, D7c, checks it).
FILTER2_FULL_RUN_NAME = "dataone_harvest_2026_11_18"
FILTER2_TEST_RUN_NAME = "dataone_test200"

# The filter 2 run folders copied back from Fir, in DATA_DIR/filter2_runs:
# the full runs of each model and the test runs of each model. Written on
# Fir by the Lunaris L3b scripts and merge_results.py (L3c), from the D7a
# folders above. Read by build_filter2_union.py (D7c; the test runs for its
# run-to-run report), prepare_cut_rerun.py and export_dataone_datasets.py
# (D9, for the organisms).
FILTER2_FIR_RUN_4B = "fir_dataone_harvest_2026_11_18"
FILTER2_FIR_RUN_35B = "fir_dataone_harvest_2026_11_18_qwen3.6-35b-a3b_nofa"
FILTER2_FIR_TEST_4B = "fir_dataone_test200"
FILTER2_FIR_TEST_35B = "fir_dataone_test200_qwen3.6-35b-a3b_nofa"

# The one-off reruns of the prompts Ollama cut in the 2026-11-21 runs. The
# input folders, in DATA_DIR/filter2_input, are written by
# prepare_cut_rerun.py; the run folders, in DATA_DIR/filter2_runs, are
# written on Fir and copied back, and read by build_filter2_union.py (D7c,
# only if they are there) and export_dataone_datasets.py (D9).
CUT_RERUN_INPUT_4B = "dataone_cut_rerun_2026_11_23"
CUT_RERUN_INPUT_35B = "dataone_cut_rerun_2026_11_23_qwen3.6-35b-a3b_nofa"
FILTER2_FIR_RERUN_4B = "fir_dataone_cut_rerun_2026_11_23"
FILTER2_FIR_RERUN_35B = "fir_dataone_cut_rerun_2026_11_23_qwen3.6-35b-a3b_nofa"

# The filter 3 input folders, in DATA_DIR/filter3_input. Written by
# prepare_filter3_input.py (D8b); the full one is run on Fir with the
# Lunaris L6b scripts (D8c), and read again by build_filter3_final.py (D8d).
FILTER3_FULL_INPUT_NAME = "dataone_needs_llm"
FILTER3_TEST_INPUT_NAME = "dataone_label_test"

# The filter 3 run folder copied back from Fir, in DATA_DIR/filter3_runs.
# Written on Fir by the Lunaris L6b scripts (D8c). Read by
# build_filter3_final.py (D8d) and export_dataone_datasets.py (D9).
FILTER3_FIR_RUN = "dataone_needs_llm_qwen3.6-35b-a3b_nofa"

# The day of the saved DataONE node list, in DATA_DIR/node_list. Written by
# dataone_node_list.py --fetch; read by dataone_node_list.py.
NODE_LIST_DATE = "2026-11-30"

# The Lunaris files DataONE reads (the Lunaris harvest, its filter 3 table
# and its export) are not set here: they come from
# pipeline/lunaris/lunaris_settings.py (HARVEST_DIR, FILTER3_UNION_DIR and
# EXPORT_DIR), so each is written in one place only. See LUNARIS_HARVEST_PATH
# and the two next to it at the bottom of this file.

# BC's outline, relative to the repository root. Written by
# pipeline/gbif/make_gbif_boundary.py (a copy is kept here for the map).
# Read by D4, D5, D8a, D8b, D8d, D9 and build_bc_label_set.py (each also
# takes --bc-boundary).
BC_BOUNDARY = "frontend/src/geo/bc_boundary_gbif.wkt"

# The folder of the label sets, relative to backend/ (in git; copied on
# 2026-12-17 from Lucia's Results folder: the files the steps read, not
# the .xlsx copies made for labelling). Every label set name below until
# LABELS_BC_STRICT_FILE is a folder or file in it. To use another copy,
# for example the originals: --set LABEL_SETS_DIR=<folder>.
LABEL_SETS_DIR = "pipeline/dataone/label_sets"

# The first label set (200 records, 2026-11-19). Written by
# build_label_set.py; label_set.csv is read by prepare_filter2_input.py
# (D7a, the test run) and build_bc_label_set.py; the labels Lucia filled in
# (LABELS_FIRST_FILE) are read by build_filter3_rules.py (D8a),
# prepare_filter3_input.py (D8b) and build_filter3_final.py (D8d).
LABEL_SET_FIRST_DIR = "dataone_label_set_2026-11-19"
LABELS_FIRST_FILE = "lucia_labels_final_and_comparison.csv"

# The two BC label sets of 50 (2026-11-23). Written by build_bc_label_set.py
# (the second with --strict; the strict draw also reads the first set's
# label_set.csv, to leave its records out); the labels filled in (the
# _FILE names) are read by D8a, D8b and D8d.
LABEL_SET_BC_DIR = "dataone_bc_label_set_2026-11-23"
LABELS_BC_FILE = "claude_bc_labels_first50.csv"
LABEL_SET_BC_STRICT_DIR = "dataone_bc_label_set_2026-11-23_strict"
LABELS_BC_STRICT_FILE = "claude_bc_labels_strict50.csv"

# The folder outside the repository that holds the folders of results
# written for people to read (on Lucia's computer, the Results folder next
# to the repository). Empty here on purpose: a person fills it in with
# --set RESULTS_DIR=... or the environment variable BCBN_RESULTS_DIR. Every
# name below until FILTER3_EARLIER_SCORES is a folder or file in it.
RESULTS_DIR = ""

# The folder build_filter3_final.py (D8d) writes its counts, scores and
# disagreements to (its --results), and the 2026-11-23 scores it prints
# beside the new ones if that file is there (read only).
FILTER3_RESULTS_DIR = "dataone_filter3_final_2026-11-24"
FILTER3_EARLIER_SCORES = "dataone_filter3_test_2026-11-23/filter3_test_scores.csv"

# Request limits of the two scripts that ask DataONE (kept as limits).
# harvest_dataone.py (D1): the most requests one harvest folder may ever
# send, counting every run (a full harvest needs about 127).
HARVEST_REQUEST_LIMIT = 200
# fetch_multibox_documents.py (D3): the most requests one originals folder
# may ever send, and how many 404 answers stop it.
DOCUMENT_REQUEST_LIMIT = 5400
DOCUMENT_MAX_404 = 20

# The User-Agent of every request to DataONE (D1, D3 and
# dataone_node_list.py --fetch): the project and a contact, as DataONE asks.
USER_AGENT = "BCBN-Dashboard (BC Biodiversity Network, UBC; bcbn@biodiversity.ubc.ca)"

# The group counts of the 2026-11-19 report, before the sign check on
# single-box records. build_dataone_groups.py (D5) only prints them beside
# the new counts; they stop nothing.
LAST_GROUP_COUNTS = {"no_box": 246_155, "west_gt_east": 11_824, "inside_bc": 2_058, "touches_bc_partly": 12_737,
                     "entirely_outside": 925_791, "multi:touches_bc_all_inside": 1, "multi:touches_bc_partly": 158,
                     "multi:send_to_llm": 238, "multi:entirely_outside": 4_931}

# ---------------------------------------------------------------------------
# Overrides: the environment variable, then --set on the command line.
# ---------------------------------------------------------------------------

SET_OPTION = "--set"
_NAMES = [name for name in list(globals()) if name.isupper() and name not in ("BACKEND", "REPO", "SET_OPTION")]

# The Lunaris settings file, which this one reads (and whose --set names
# are therefore accepted too; it reads its own).
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris"))
import lunaris_settings  # noqa: E402


class SettingsError(SystemExit):
    """A setting given on the command line, or a file a setting names, is wrong or missing."""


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
    file, as {name: value}. A name of pipeline/lunaris/lunaris_settings.py
    is left to it; any other name, or a pair without "=", stops with a
    message. Both "--set NAME=VALUE" and "--set=NAME=VALUE" are read.
    """
    found = {}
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
            if name in lunaris_settings._NAMES:
                continue
            raise SettingsError(f"STOPPED: {SET_OPTION} {name}: there is no setting called {name} "
                                f"(see pipeline/dataone/dataone_settings.py)")
        found[name] = _value_of(name, text)
    return found


if os.environ.get("BCBN_RESULTS_DIR"):
    RESULTS_DIR = os.environ["BCBN_RESULTS_DIR"]
globals().update(overrides_from(sys.argv[1:]))


def add_set_option(parser):
    """Add --set NAME=VALUE to a script's argparse parser (the values are read when this file is imported)."""
    parser.add_argument(SET_OPTION, action="append", default=[], metavar="NAME=VALUE",
                        help="give a value of pipeline/dataone/dataone_settings.py for this run "
                             "(can be repeated), for example --set HARVEST_NAME=harvest_2027_03_01")


# ---------------------------------------------------------------------------
# The paths the scripts use, worked out from the values above.
# ---------------------------------------------------------------------------

def in_backend(path):
    """Return a path given relative to backend/ (or an absolute one) as an absolute path."""
    return os.path.normpath(os.path.join(BACKEND, os.path.expanduser(path)))


DATA = in_backend(DATA_DIR)
HARVEST = os.path.join(DATA, HARVEST_NAME)
VERSIONS = os.path.join(HARVEST, "dataone_full_harvest_versions.parquet")
GROUPS = os.path.join(HARVEST, "dataone_groups.parquet")
MULTIBOX = os.path.join(HARVEST, "dataone_multibox_groups.parquet")
MATCH = os.path.join(HARVEST, "dataone_lunaris_match.parquet")
BOXES = os.path.join(HARVEST, "originals_boxes.parquet")
ORIGINALS = os.path.join(HARVEST, "originals")

FILTER2_INPUT = os.path.join(DATA, "filter2_input")
FILTER2_FULL_RUN = os.path.join(FILTER2_INPUT, FILTER2_FULL_RUN_NAME)
FILTER2_TEST_RUN = os.path.join(FILTER2_INPUT, FILTER2_TEST_RUN_NAME)
NO_TEXT_CSV = os.path.join(FILTER2_INPUT, "no_text_records.csv")
CUT_RERUN_INPUTS = {"4b": os.path.join(FILTER2_INPUT, CUT_RERUN_INPUT_4B),
                    "35b": os.path.join(FILTER2_INPUT, CUT_RERUN_INPUT_35B)}

FILTER2_RUNS = os.path.join(DATA, "filter2_runs")
FILTER2_RUN_DIRS = {"4b": os.path.join(FILTER2_RUNS, FILTER2_FIR_RUN_4B),
                    "35b": os.path.join(FILTER2_RUNS, FILTER2_FIR_RUN_35B)}
FILTER2_TEST_RUN_DIRS = {"4b": os.path.join(FILTER2_RUNS, FILTER2_FIR_TEST_4B),
                         "35b": os.path.join(FILTER2_RUNS, FILTER2_FIR_TEST_35B)}
FILTER2_RERUN_DIRS = {"4b": os.path.join(FILTER2_RUNS, FILTER2_FIR_RERUN_4B),
                      "35b": os.path.join(FILTER2_RUNS, FILTER2_FIR_RERUN_35B)}

FILTER2_RESULTS = os.path.join(DATA, "filter2_results")
FILTER2_UNION = os.path.join(FILTER2_RESULTS, "filter2_union.parquet")

FILTER3 = os.path.join(DATA, "filter3")
FILTER3_RULES = os.path.join(FILTER3, "filter3_rules.parquet")
FILTER3_FINAL = os.path.join(FILTER3, "filter3_final.parquet")
FILTER3_INPUT = os.path.join(DATA, "filter3_input")
FILTER3_FULL_INPUT = os.path.join(FILTER3_INPUT, FILTER3_FULL_INPUT_NAME)
FILTER3_TEST_INPUT = os.path.join(FILTER3_INPUT, FILTER3_TEST_INPUT_NAME)
FILTER3_RUN = os.path.join(DATA, "filter3_runs", FILTER3_FIR_RUN)

EXPORT = os.path.join(DATA, "export")
NODE_LIST = os.path.join(DATA, "node_list")

# The three Lunaris files, from pipeline/lunaris/lunaris_settings.py.
LUNARIS_HARVEST_PATH = lunaris_settings.in_backend(lunaris_settings.HARVEST)
LUNARIS_FILTER3_PATH = lunaris_settings.in_backend(lunaris_settings.UNION_MERGED)
LUNARIS_EXPORT_PATH = lunaris_settings.in_backend(lunaris_settings.EXPORT_DATASETS)
BC_BOUNDARY_PATH = os.path.normpath(os.path.join(REPO, BC_BOUNDARY))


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
    the setting (--set SETTING=<folder>) or the script's own option.
    """
    if os.path.exists(path):
        return path
    how = f"give its folder with {SET_OPTION} {setting}=<folder>"
    if option:
        how += f", or the file with {option}"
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


# The label sets, in the repository (LABEL_SETS_DIR).
LABEL_SETS = in_backend(LABEL_SETS_DIR)
LABEL_SET_FIRST = os.path.join(LABEL_SETS, LABEL_SET_FIRST_DIR)
LABEL_SET_FIRST_CSV = os.path.join(LABEL_SET_FIRST, "label_set.csv")
LABEL_SET_BC = os.path.join(LABEL_SETS, LABEL_SET_BC_DIR)
LABEL_SET_BC_STRICT = os.path.join(LABEL_SETS, LABEL_SET_BC_STRICT_DIR)
# The three filled-in label files filter 3 is scored on: (name, path, label column).
LABELS = [("first label set", os.path.join(LABEL_SET_FIRST, LABELS_FIRST_FILE), "lucia_bc_class_final"),
          ("BC set, first 50", os.path.join(LABEL_SET_BC, LABELS_BC_FILE), "bc_class"),
          ("BC set, strict 50", os.path.join(LABEL_SET_BC_STRICT, LABELS_BC_STRICT_FILE), "bc_class")]
# Under RESULTS_DIR (None while it is empty).
FILTER3_RESULTS = results_path(FILTER3_RESULTS_DIR)
FILTER3_EARLIER_SCORES_PATH = results_path(FILTER3_EARLIER_SCORES)
HEADERS = {"User-Agent": USER_AGENT}
