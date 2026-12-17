"""
What it does: Runs the whole monthly GBIF and BCSEE update on the lab
  server (mank03) from start to end, one step script after another, checks
  their results, and writes a report a person can read the next morning.
When to run: Once a month, on mank03, in the conda env "bcbn". It
  replaces running steps 1 to 10 of backend/pipeline/gbif/README.md and
  backend/pipeline/bcsee/README.md by hand.
Input:
  - The step scripts in pipeline/gbif/ and pipeline/bcsee/, run as they
    are, with the same Python as this script.
  - One of: a new GBIF download (default; needs the GBIF login), an
    existing download (--key KEY), or a zip already downloaded (--zip
    PATH, with its KEY.download.json next to it).
  - The GBIF login, only for a new download: GBIF_USER, GBIF_PWD and
    GBIF_EMAIL from the environment if all three are set, otherwise the
    file given with --credentials (default ~/.gbif_credentials), three
    lines USER=..., PASSWORD=..., EMAIL=..., readable by its owner only.
  - The previous run, to compare with: --previous-run, the newest run in
    DATA_ROOT/monthly/ that ended well, or the flat October 2026 files
    (--previous-flat DATA_ROOT).
  - frontend/src/geo/bc_boundary_gbif.wkt (BC's outline for step 1),
    pipeline/bcsee/bcsee_gbif_overrides.csv (read only to leave the
    hand-checked names out of the "not joined" list).
Output: all in RUN = DATA_ROOT/monthly/YYYY-MM-DD (or _2, _3, ...), except
  the GBIF zip (DATA_ROOT/gbif_dwca/) and the Catalogue of Life names
  (DATA_ROOT/col/RELEASE/), which the step scripts keep there.
  - report.md: what happened, the checks, the comparison with the
    previous run, what to review and how to copy the site files. Written
    after every step, so a stopped run has one too.
  - to_review/*.csv: one CSV per list in the report's "To review"
    section that is not empty.
  - site_files/: every file the website needs from this run, with
    MANIFEST.txt (size, sha256 and the step that made each file).
  - steps/NN_name.done and logs/NN_name.log for every step;
    run_info.json and download_check.json, read by the next run.
  - gbif_tables/, species/, hex/, frontend_data/, bcsee/: the steps'
    own outputs.
Rules:
  1. Never prints, logs or writes the GBIF password (or the email); the
     login reaches step 1 through the environment only, and every line a
     step prints is cleaned of them before it is shown or logged.
  2. Refuses a credentials file that anyone but its owner can read.
  3. Stops before building anything (step 2) if the zip's size is not
     the one GBIF reported, the zip cannot be read, or the download uses
     another Catalogue of Life release than the previous run, unless
     that release is accepted with --accept-col-release.
  4. Stops before step 4 if RUN/tmp has less than --min-free-gb free.
  4a. Stops after step 4, before step 5, if bc_occurrence holds more than
     10% fewer records than the previous run's, unless the drop is
     accepted with --accept-record-drop.
  5. Stops at the first step that fails, and writes the report with the
     end of its log and the command to resume.
  6. Deletes RUN/tmp, and nothing else, at the end of a run that ended
     well.
  7. --dry-run prints the folder and every command, and runs and writes
     nothing.
Details: below, and "Running the whole monthly update with one command"
  in pipeline/gbif/README.md.

The steps (the numbers used by --from-step and in steps/ and logs/):
   1 download          request_gbif_download.py (skipped with --zip)
   2 download_checks   this script: size, file list, counts, release
   3 col_names         fetch_col_names.py, only if the release's names
                       are not in DATA_ROOT/col/RELEASE/ yet
   4 gbif_tables       build_dwca_tables.py            (GBIF step 2)
   5 duplicate_names   find_duplicate_species_names.py (GBIF step 4a)
   6 duplicate_lookup  lookup_duplicate_species_keys.py (GBIF step 4b)
   7 key_merge         make_species_key_merge.py       (GBIF step 5)
   8 species_tables    build_species_tables.py         (GBIF step 6)
   9 hex_tables        build_hex_aggregates.py         (GBIF step 7)
  10 bcsee_pull        pull_bcsee.py --refresh         (BCSEE step 8)
  11 bcsee_match       match_bcsee_gbif.py --refresh   (BCSEE step 9)
  12 bcsee_status      build_bcsee_status_display.py   (BCSEE step 10)
  13 compare           this script: compare with the previous run
  14 site_files        this script: gather the site files

Written for Python 3.9 and DuckDB 0.10.3 (mank03): no match statements,
no "X | Y" type hints, no newer DuckDB functions.

Run (from anywhere; the step scripts are run from backend/):
    python pipeline/monthly_gbif_bcsee.py --dry-run
    python pipeline/monthly_gbif_bcsee.py
    python pipeline/monthly_gbif_bcsee.py --key 0006179-261214114630708
    python pipeline/monthly_gbif_bcsee.py --zip ~/bcbn/data/gbif_dwca/0006179-261214114630708.zip \\
        --previous-flat ~/bcbn/data
    python pipeline/monthly_gbif_bcsee.py --run-dir ~/bcbn/data/monthly/2026-12-17 --from-step 8
"""

import argparse
import csv
import datetime as dt
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import duckdb


BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
# Where the step scripts are (gbif/ and bcsee/). The tests point it at
# fake step scripts.
PIPELINE_DIR = BACKEND_DIR / "pipeline"
SCRIPT_PATH = Path(__file__).resolve()
WKT_PATH = REPO_DIR / "frontend" / "src" / "geo" / "bc_boundary_gbif.wkt"

ENV_USER, ENV_PASSWORD, ENV_EMAIL = "GBIF_USER", "GBIF_PWD", "GBIF_EMAIL"

# Exit statuses.
EXIT_ENDED_WELL = 0
EXIT_STEP_FAILED = 1
EXIT_NOT_STARTED = 2
EXIT_COL_RELEASE = 3      # stopped on purpose: a new release or a record drop
EXIT_STOPPED = EXIT_COL_RELEASE

# The line at the top of a report that ended well. The next run looks for
# it to pick the previous run.
ENDED_WELL_LINE = "**Result:** ended well."
# Under every line that goes on with a run (this script's and Part 2's).
RESUME_NOTE = ("You do not need to start over: this runs the step that stopped again, and every step "
               "after it.")
# The last lines of a run that ended well, and the end of the report's
# "Site files".
NEXT_AFTER_PART_1 = ("Next: copy the site files to your laptop (Part 1, 3.8), then Part 2. Don't deploy yet: "
                     "the dataset links still point to last month's species keys, and the API would refuse "
                     "to start until Part 2 rebuilds them.")

# Thresholds of the checks and comparisons.
RECORDS_FALL_SHARE = 0.01          # download: records fell by more than 1%
RECORDS_KEPT_FALL_SHARE = 0.10     # bc_occurrence: records fell by more than 10%
DATASET_FALL_SHARE = 0.10          # a dataset's records fell by more than 10%
DATASET_FALL_RECORDS = 1000        # ... and by more than 1,000 records
YEAR_FALL_SHARE = 0.50             # a species' records in the latest year
YEAR_FALL_RECORDS = 1000
LOG_TAIL_LINES = 30
WARNING_LINES_PER_STEP = 15

# Lines of a step's log that go to "Problems met".
WARNING_PATTERN = re.compile(r"WARNING|NOTE|Traceback|\berror\b|Error\b|\bFAIL\b|refused")

GBIF = "GBIF (api.gbif.org)"
CHECKLISTBANK = "ChecklistBank (api.checklistbank.org)"
BCGW = "the BC Geographic Warehouse (delivery.maps.gov.bc.ca), for BC's boundary"
BCSEE_SITE = "the province's BCSEE file (www.env.gov.bc.ca)"


class Step(object):
    """One step of the run: its number, short name, a title for the
    report, its script (relative to PIPELINE_DIR, None for a step done
    here) and the outside services it uses."""

    def __init__(self, number, name, title, script, services):
        self.number = number
        self.name = name
        self.title = title
        self.script = script
        self.services = services

    @property
    def label(self):
        return f"{self.number:02d}_{self.name}"


STEPS = [
    Step(1, "download", "Ask GBIF for the download and save the zip",
         "gbif/request_gbif_download.py", [GBIF, CHECKLISTBANK]),
    Step(2, "download_checks", "Check the download", None, []),
    Step(3, "col_names", "Catalogue of Life names", "gbif/fetch_col_names.py", [CHECKLISTBANK]),
    Step(4, "gbif_tables", "Build the record tables from the zip (GBIF step 2)",
         "gbif/build_dwca_tables.py", [BCGW, GBIF + ", for the DOI"]),
    Step(5, "duplicate_names", "Names with two species keys (GBIF step 4a)",
         "gbif/find_duplicate_species_names.py", []),
    Step(6, "duplicate_lookup", "Look up those keys (GBIF step 4b)",
         "gbif/lookup_duplicate_species_keys.py", [GBIF, CHECKLISTBANK]),
    Step(7, "key_merge", "Decide which keys to merge (GBIF step 5)",
         "gbif/make_species_key_merge.py", []),
    Step(8, "species_tables", "Species maps and cards (GBIF step 6)",
         "gbif/build_species_tables.py", []),
    Step(9, "hex_tables", "Overview map hexagons (GBIF step 7)",
         "gbif/build_hex_aggregates.py", []),
    Step(10, "bcsee_pull", "Download the BCSEE list (BCSEE step 8)",
         "bcsee/pull_bcsee.py", [BCSEE_SITE]),
    Step(11, "bcsee_match", "Match BCSEE names to GBIF (BCSEE step 9)",
         "bcsee/match_bcsee_gbif.py", [GBIF + ", name matching"]),
    Step(12, "bcsee_status", "BC statuses per species (BCSEE step 10)",
         "bcsee/build_bcsee_status_display.py", [GBIF + ", only for names not saved yet"]),
    Step(13, "compare", "Compare with the previous run", None, []),
    Step(14, "site_files", "Gather the site files", None, []),
]
STEP_BY_NAME = {s.name: s for s in STEPS}
STEP_BY_NUMBER = {s.number: s for s in STEPS}

# The files the website needs from this run: (name in site_files/, file in
# RUN, step that made it). The list of data files the API reads is
# REQUIRED_COLUMNS, DOWNLOAD_INFO_FILE and DATASETS_INFO_FILE in
# backend/api/db.py (deploy/deploy.sh sends the same list); four of them
# come from this run. The overview map reads bc_hex_r4 to r7.csv.gz from
# frontend/public/data/ (pipeline/gbif/README.md, section 1).
SITE_FILES = [
    ("species_card_gbif.parquet", "species/species_card_gbif.parquet", "species_tables"),
    ("species_hex.parquet", "species/species_hex.parquet", "species_tables"),
    ("download_info.json", "gbif_tables/download_info.json", "gbif_tables"),
    ("bcsee_status_by_gbif_species.parquet", "bcsee/bcsee_status_by_gbif_species.parquet",
     "bcsee_status"),
] + [
    (f"frontend_public_data/bc_hex_r{r}.csv.gz", f"frontend_data/bc_hex_r{r}.csv.gz", "hex_tables")
    for r in (4, 5, 6, 7)
]
# The other data files the API reads, which other pipelines make.
SITE_FILES_FROM_ELSEWHERE = [
    "datasets.parquet", "dataset_species_links.parquet", "dataset_source_checks.parquet",
    "datasets_info.json", "reserves_outlines.geojson", "reserve_cells.parquet",
    "reserves_info.json",
]


# ---------------------------------------------------------------------------
# Small helpers


class StepFailed(Exception):
    """A step ended badly. The message says why, in plain words."""


class RunStopped(Exception):
    """The run stopped on purpose: the Catalogue of Life release changed,
    or the records kept fell. extra holds the options that go on anyway
    (None: those of the release check)."""

    def __init__(self, message, extra=None, kind="col_release"):
        Exception.__init__(self, message)
        self.extra = extra
        self.kind = kind


class CredentialsError(Exception):
    """The GBIF login could not be read. Never holds a secret."""


def now_text():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def duration_text(seconds):
    """Return a time like "45 s", "12 min" or "2 h 05 min"."""
    if seconds is None:
        return ""
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d} min"


def size_text(n_bytes):
    """Return a size like "13.80 GB" or "512 KB"."""
    if n_bytes is None:
        return "not recorded"
    if n_bytes >= 1e9:
        return f"{n_bytes / 1e9:,.2f} GB"
    if n_bytes >= 1e6:
        return f"{n_bytes / 1e6:,.1f} MB"
    return f"{n_bytes / 1e3:,.0f} KB"


def number_text(value):
    return "not recorded" if value is None else f"{value:,}"


def sql_text(path):
    """Return a path as a quoted SQL string."""
    return "'" + str(path).replace("'", "''") + "'"


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, data):
    path = Path(path)
    tmp = path.with_name(path.name + ".partial")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def command_text(argv):
    return " ".join(shlex.quote(str(a)) for a in argv)


def release_key(value):
    """Return the ChecklistBank key from a col_release value (a dict with
    checklistbank_key, or a number), or None."""
    if isinstance(value, dict):
        value = value.get("checklistbank_key")
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


class Redactor(object):
    """Replaces the password and the email with *** in any text."""

    def __init__(self, secrets=()):
        self.secrets = [s for s in secrets if s]

    def __call__(self, text):
        for secret in self.secrets:
            text = text.replace(secret, "***")
        return text


# ---------------------------------------------------------------------------
# Paths as people read them


def home_prefixes():
    """Return (real prefix, short form) pairs, longest first: the real path
    of ~/bcbn/data (on mank03 a link into /SciBorg/array0/<user>/bcbn/data)
    as ~/bcbn/data, and the home folder (as given and as its real path) as
    ~."""
    home = os.path.expanduser("~")
    if not home or home == "/" or home.startswith("~"):
        return []
    pairs = []
    data_link = os.path.join(home, "bcbn", "data")
    data_real = os.path.realpath(data_link)
    if os.path.exists(data_link) and data_real != data_link:
        pairs.append((data_real, "~/bcbn/data"))
    real_home = os.path.realpath(home)
    if real_home != home:
        pairs.append((real_home, "~"))
    pairs.append((home, "~"))
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


def shown(text):
    """Return text with every path under the home folder written with ~,
    and every path under the real ~/bcbn/data written as ~/bcbn/data. Only
    for text people read: the JSON files and the commands the script runs
    keep the full real paths."""
    text = str(text)
    for prefix, short in home_prefixes():
        # The prefix must end where a path component ends.
        pattern = re.escape(prefix) + r"(?=/|[\s'\"`),;:]|\.(?:\s|$)|$)"
        text = re.sub(pattern, lambda _match: short, text)
    return text


def shell_path(path):
    """Return a path for a command people paste: in its short form, quoted
    only where needed, with a leading ~/ left outside the quotes so the
    shell still expands it."""
    text = shown(path)
    if text == "~":
        return text
    if text.startswith("~/"):
        return "~/" + shlex.quote(text[2:])
    return shlex.quote(text)


def current_log_dir():
    """Return the folder of the file this script's output goes to (the log
    of `nohup ... > LOG`), or None if the output is not a file."""
    try:
        fd = sys.stdout.fileno()
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
    except (AttributeError, OSError, ValueError):
        return None
    proc_link = f"/proc/self/fd/{fd}"
    if os.path.islink(proc_link):
        target = os.readlink(proc_link)
        return os.path.dirname(target) if os.path.isabs(target) else None
    try:
        import fcntl
        get_path = getattr(fcntl, "F_GETPATH", None)
        if get_path is not None:
            raw = fcntl.fcntl(fd, get_path, b"\0" * 1024)
            target = raw.split(b"\0", 1)[0].decode("utf-8", "replace")
            return os.path.dirname(target) if os.path.isabs(target) else None
    except (ImportError, OSError, ValueError):
        pass
    return None


# ---------------------------------------------------------------------------
# The GBIF login


def load_credentials(path):
    """Return ({user, password, email}, where they came from). From the
    environment if all three variables are set, otherwise from the file.
    Raises CredentialsError (never holding a value) if they can't be read,
    or if anyone but the file's owner can read the file."""
    from_env = {name: os.environ.get(name, "").strip()
                for name in (ENV_USER, ENV_PASSWORD, ENV_EMAIL)}
    if all(from_env.values()):
        return ({"user": from_env[ENV_USER], "password": from_env[ENV_PASSWORD],
                 "email": from_env[ENV_EMAIL]},
                f"the environment variables {ENV_USER}, {ENV_PASSWORD} and {ENV_EMAIL}")

    path = Path(os.path.expanduser(str(path)))
    if not path.exists():
        raise CredentialsError(
            f"No GBIF login found. Either set {ENV_USER}, {ENV_PASSWORD} and {ENV_EMAIL}, "
            f"or write {path} with three lines USER=..., PASSWORD=..., EMAIL=... and run "
            f"chmod 600 {path}. (A new download needs the login; --key and --zip do not.)")
    mode = stat.S_IMODE(os.stat(path).st_mode)
    if mode & 0o077:
        raise CredentialsError(
            f"{path} can be read by other people on this machine (its permissions are "
            f"{mode:o}, they must be 600). Fix it with: chmod 600 {path}")
    values = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            values[name.strip().upper()] = value.strip().strip('"').strip("'")
    missing = [n for n in ("USER", "PASSWORD", "EMAIL") if not values.get(n)]
    if missing:
        raise CredentialsError(f"{path} has no value for {', '.join(missing)}. It needs three "
                               f"lines: USER=..., PASSWORD=..., EMAIL=...")
    return ({"user": values["USER"], "password": values["PASSWORD"], "email": values["EMAIL"]},
            f"the file {path}")


# ---------------------------------------------------------------------------
# Folders and the previous run


def run_folder_sort_key(path):
    """Sort YYYY-MM-DD, YYYY-MM-DD_2, ... by date, then number."""
    name = Path(path).name
    match = re.match(r"^(\d{4}-\d{2}-\d{2})(?:_(\d+))?$", name)
    if not match:
        return ("", 0)
    return (match.group(1), int(match.group(2) or 1))


def new_run_dir(data_root, today=None):
    """Return the folder a new run would use: DATA_ROOT/monthly/YYYY-MM-DD,
    or _2, _3, ... if it exists. Creates nothing."""
    today = today or dt.date.today().isoformat()
    base = Path(data_root) / "monthly" / today
    candidate, number = base, 1
    while candidate.exists():
        number += 1
        candidate = base.with_name(f"{today}_{number}")
    return candidate


def ended_well(run_dir):
    report = Path(run_dir) / "report.md"
    if not report.exists():
        return False
    with open(report, encoding="utf-8") as handle:
        return any(line.strip() == ENDED_WELL_LINE for line in handle)


def find_previous_run(data_root, exclude=None):
    """Return the newest folder in DATA_ROOT/monthly/ whose report says it
    ended well, or None."""
    folders = [p for p in glob.glob(str(Path(data_root) / "monthly" / "*")) if os.path.isdir(p)]
    folders = [p for p in folders if run_folder_sort_key(p)[0]]
    if exclude:
        folders = [p for p in folders if Path(p).resolve() != Path(exclude).resolve()]
    for folder in sorted(folders, key=run_folder_sort_key, reverse=True):
        if ended_well(folder):
            return Path(folder)
    return None


def previous_files(previous):
    """Return the paths of the previous run's files, for its layout:
    "monthly" (a folder made by this script) or "flat" (the October 2026
    files straight in the data folder)."""
    kind, root = previous.get("kind"), previous.get("path")
    if not root:
        return {}
    root = Path(root)
    if kind == "monthly":
        return {
            "card": root / "species" / "species_card_gbif.parquet",
            "datasets": root / "gbif_tables" / "bc_datasets.parquet",
            "download_info": root / "gbif_tables" / "download_info.json",
            "download_check": root / "download_check.json",
            "lookup_cache": root / "gbif_tables" / "duplicate_species_lookup_cache.jsonl",
            "key_merge": root / "gbif_tables" / "species_key_merge.csv",
            "bcsee_match": root / "bcsee" / "bcsee_gbif_match.parquet",
            "run_info": root / "run_info.json",
            "occurrence": root / "gbif_tables" / "bc_occurrence.parquet",
        }
    card = root / "gbif_tables" / "species_merged" / "species_card_gbif.parquet"
    if not card.exists() and (root / "gbif_tables" / "species_card_gbif.parquet").exists():
        card = root / "gbif_tables" / "species_card_gbif.parquet"
    return {
        "card": card,
        "datasets": root / "gbif_tables" / "bc_datasets.parquet",
        "occurrence": root / "gbif_tables" / "bc_occurrence.parquet",
        "download_info": root / "gbif_tables" / "download_info.json",
        "lookup_cache": root / "gbif_tables" / "duplicate_species_lookup_cache.jsonl",
        "key_merge": root / "gbif_tables" / "species_key_merge.csv",
        "bcsee_match": root / "bcsee_gbif_match.parquet",
        "dwca_dir": root / "gbif_dwca",
        "col_dir": root / "col",
    }


def card_release(card_path):
    """Return the ChecklistBank release named in a species card's
    col_release column ("COL26.6 XR (ChecklistBank 315557)"), or None."""
    try:
        con = duckdb.connect()
        rows = con.execute(f"SELECT DISTINCT col_release FROM read_parquet({sql_text(card_path)})"
                           ).fetchall()
        con.close()
    except Exception:
        return None, None
    labels = [r[0] for r in rows if r[0]]
    numbers = {int(m) for label in labels for m in re.findall(r"ChecklistBank (\d+)", label)}
    if len(numbers) == 1:
        return numbers.pop(), labels[0]
    return None, None


def previous_download(previous):
    """Return what is known of the previous run's download: key, records,
    datasets, zip size, the uncompressed sizes and the Catalogue of Life
    release, with where the release came from. Missing values are None."""
    files = previous_files(previous)
    found = {"key": None, "total_records": None, "number_datasets": None, "zip_size": None,
             "sizes": {}, "n_dataset_xml": None, "col_release": None,
             "col_release_source": None}
    if not files:
        return found
    if previous["kind"] == "monthly":
        if files["download_check"].exists():
            check = read_json(files["download_check"])
            for name in ("key", "total_records", "number_datasets", "zip_size", "sizes",
                         "n_dataset_xml"):
                found[name] = check.get(name, found[name])
        if files["run_info"].exists():
            info = read_json(files["run_info"])
            found["col_release"] = release_key(info.get("col_release"))
            if found["col_release"]:
                found["col_release_source"] = f"the previous run's record, {files['run_info']}"
        return found

    # The flat October 2026 files.
    info = read_json(files["download_info"]) if files["download_info"].exists() else {}
    key = info.get("download_key")
    found["key"] = key
    download_json = files["dwca_dir"] / f"{key}.download.json" if key else None
    recorded = {}
    if download_json and download_json.exists():
        recorded = read_json(download_json)
        found["total_records"] = recorded.get("total_records")
        found["number_datasets"] = recorded.get("number_datasets")
    if found["total_records"] is None:
        found["total_records"] = info.get("total_records")
    zip_path = files["dwca_dir"] / f"{key}.zip" if key else None
    if zip_path and zip_path.exists():
        found["zip_size"] = os.path.getsize(zip_path)
        try:
            listing = zip_listing(zip_path)
            found["sizes"], found["n_dataset_xml"] = listing["sizes"], listing["n_dataset_xml"]
        except (zipfile.BadZipFile, OSError):
            pass
    elif recorded.get("size_bytes"):
        found["zip_size"] = recorded["size_bytes"]

    for source, value in ((download_json, recorded.get("col_release")),
                          (files["download_info"], info.get("col_release"))):
        if release_key(value):
            found["col_release"] = release_key(value)
            found["col_release_source"] = f"{source}"
            return found
    # October's download.json has no col_release: take the Catalogue of Life
    # folder in use, the one the species cards were built with.
    folders = sorted(int(Path(p).name) for p in glob.glob(str(files["col_dir"] / "*"))
                     if Path(p).name.isdigit()
                     and glob.glob(str(Path(p) / "col_names_*.parquet")))
    from_card, label = card_release(files["card"]) if files["card"].exists() else (None, None)
    if from_card and from_card in folders:
        found["col_release"] = from_card
        found["col_release_source"] = (
            f"the Catalogue of Life folder in use, {files['col_dir'] / str(from_card)}. The "
            f"October download.json does not record a release, and the species cards in use "
            f"name \"{label}\"")
    elif len(folders) == 1:
        found["col_release"] = folders[0]
        found["col_release_source"] = (
            f"the only Catalogue of Life folder, {files['col_dir'] / str(folders[0])}. The "
            f"October download.json does not record a release")
    return found


# ---------------------------------------------------------------------------
# The zip


def zip_listing(zip_path):
    """Read the zip's file list (without unpacking) and return the
    uncompressed sizes of the three text files and the number of
    dataset/*.xml files."""
    with zipfile.ZipFile(zip_path) as archive:
        infos = archive.infolist()
    sizes = {}
    for info in infos:
        if info.filename in ("occurrence.txt", "verbatim.txt", "multimedia.txt"):
            sizes[info.filename] = info.file_size
    n_xml = sum(1 for i in infos if i.filename.startswith("dataset/") and i.filename.endswith(".xml"))
    return {"sizes": sizes, "n_dataset_xml": n_xml, "n_files": len(infos)}


def key_from_zip(zip_path):
    return Path(zip_path).name[:-len(".zip")] if str(zip_path).endswith(".zip") else None


# ---------------------------------------------------------------------------
# The run


class Run(object):
    """A run folder and what is known about it (run_info.json)."""

    def __init__(self, run_dir, info, dry_run=False):
        self.dir = Path(run_dir)
        self.info = info
        self.dry_run = dry_run
        self.redact = Redactor()
        self.credentials = None
        self.out = sys.stdout

    # Paths ----------------------------------------------------------------
    @property
    def data_root(self):
        return Path(self.info["data_root"])

    @property
    def dwca_dir(self):
        return self.data_root / "gbif_dwca"

    @property
    def col_dir(self):
        return self.data_root / "col"

    @property
    def tmp_dir(self):
        return Path(self.info["options"]["temp_dir"] or (self.dir / "tmp"))

    @property
    def tables(self):
        return self.dir / "gbif_tables"

    @property
    def key(self):
        return self.info.get("key")

    @property
    def zip_path(self):
        if self.info.get("zip"):
            return Path(self.info["zip"])
        return self.dwca_dir / f"{self.key}.zip" if self.key else None

    @property
    def release(self):
        return self.info.get("col_release")

    def col_names_path(self, release=None):
        release = release or self.release or "RELEASE"
        return self.col_dir / str(release) / f"col_names_{release}.parquet"

    def done_path(self, step):
        return self.dir / "steps" / f"{step.label}.done"

    def log_path(self, step):
        return self.dir / "logs" / f"{step.label}.log"

    def save(self):
        if not self.dry_run:
            write_json(self.dir / "run_info.json", self.info)

    def say(self, text=""):
        self.out.write(self.redact(shown(text)) + "\n")
        self.out.flush()

    # Commands -------------------------------------------------------------
    def script(self, step):
        return str(Path(PIPELINE_DIR) / step.script)

    def duckdb_options(self, temp=True):
        o = self.info["options"]
        options = ["--memory-limit", o["memory_limit"], "--threads", str(o["threads"])]
        if temp:
            options += ["--temp-dir", str(self.tmp_dir)]
        return options

    def command(self, step):
        """Return the argv of a step script, with the real paths."""
        py = sys.executable
        key = self.key or "<KEY from step 1>"
        release = self.release or "<RELEASE from step 2>"
        merge = self.tables / "species_key_merge.csv"
        card = self.dir / "species" / "species_card_gbif.parquet"
        name = step.name
        if name == "download":
            argv = [py, self.script(step), "--wkt", str(WKT_PATH), "--outdir", str(self.dwca_dir)]
            if self.key:
                argv += ["--key", self.key]
            return argv
        if name == "col_names":
            return [py, self.script(step), "--release", str(release), "--outdir", str(self.col_dir)]
        if name == "gbif_tables":
            zip_path = self.zip_path or (self.dwca_dir / f"{key}.zip")
            o = self.info["options"]
            return [py, self.script(step), "--zip", str(zip_path), "--outdir", str(self.tables),
                    "--workdir", str(self.tmp_dir), "--memory-limit", o["memory_limit"],
                    "--threads", str(o["threads"])]
        if name == "duplicate_names":
            return [py, self.script(step),
                    "--occurrence", str(self.tables / "bc_occurrence.parquet"),
                    "--out", str(self.tables / "duplicate_species_names.csv")] + self.duckdb_options()
        if name == "duplicate_lookup":
            return [py, self.script(step), "--input", str(self.tables / "duplicate_species_names.csv")]
        if name == "key_merge":
            return [py, self.script(step),
                    "--lookup", str(self.tables / "duplicate_species_lookup.csv"),
                    "--col-names", str(self.col_names_path()),
                    "--occurrence", str(self.tables / "bc_occurrence.parquet")]
        if name == "species_tables":
            return [py, self.script(step), "--tables", str(self.tables),
                    "--outdir", str(self.dir / "species"), "--key-merge", str(merge),
                    "--col-names", str(self.col_names_path()), "--col-release", str(release)
                    ] + self.duckdb_options()
        if name == "hex_tables":
            return [py, self.script(step),
                    "--species-hex", str(self.dir / "species" / "species_hex.parquet"),
                    "--outdir", str(self.dir / "hex"),
                    "--frontend-dir", str(self.dir / "frontend_data")] + self.duckdb_options()
        if name == "bcsee_pull":
            return [py, self.script(step), "--data-dir", str(self.dir / "bcsee"), "--refresh"]
        if name == "bcsee_match":
            return [py, self.script(step), "--data-dir", str(self.dir / "bcsee"), "--refresh"]
        if name == "bcsee_status":
            return [py, self.script(step), "--data-dir", str(self.dir / "bcsee"),
                    "--key-merge", str(merge), "--species-card", str(card),
                    "--col-release", str(release)]
        raise ValueError(name)

    def resume(self, step, extra=()):
        """Return the command to go on from `step`, for people to paste:
        (the line that keeps running after logging out, the same command to
        watch in the open, its log file). Folders are where this script and
        its current log really are, written with ~ under the home folder."""
        script = SCRIPT_PATH.relative_to(BACKEND_DIR)
        options = ["--run-dir", shell_path(self.dir), "--from-step", str(step.number)]
        options += [shlex.quote(str(e)) for e in extra]
        log_dir = current_log_dir() or os.path.join(os.path.expanduser("~"), "bcbn", "logs")
        log = os.path.join(log_dir, f"monthly_{self.dir.name}_from_step_{step.number}.log")
        start = f"cd {shell_path(BACKEND_DIR)} && "
        command = f"python -u {script} " + " ".join(options)
        line = f"{start}nohup {command} > {shell_path(log)} 2>&1 &"
        return line, start + command, shell_path(log)

    def resume_text(self, step, extra=(), markdown=False):
        """Return the lines that tell a person how to go on from `step`."""
        line, plain, log = self.resume(step, extra)
        fence = ["```"] if markdown else []
        indent = "" if markdown else "  "
        sentence = (f"First turn on the environment: eval \"$(conda shell.bash hook)\" then "
                    f"conda activate bcbn. Check progress with: tail -f {log}")
        return (["To go on, paste this line on mank03 (it keeps running after you log out):"]
                + ([""] if markdown else []) + fence + [indent + line] + fence
                + ([""] if markdown else []) + [RESUME_NOTE]
                + ([""] if markdown else []) + [sentence]
                + ([""] if markdown else [])
                + ["To watch it in the open instead (it stops if you log out):"]
                + ([""] if markdown else []) + fence + [indent + plain] + fence)

    # Step bookkeeping -----------------------------------------------------
    def step_state(self, step):
        return self.info.setdefault("steps", {}).setdefault(step.name, {})

    def mark(self, step, status, **fields):
        state = self.step_state(step)
        state.clear()
        state["status"] = status
        state.update(fields)
        self.save()

    def write_done(self, step, seconds, command=None, skipped=None):
        lines = [f"step: {step.label}", f"ended: {now_text()}",
                 f"took: {duration_text(seconds)} ({seconds:.0f} s)"]
        if skipped:
            lines.append(f"skipped: {skipped}")
        if command:
            lines.append(f"command: {command}")
        path = self.done_path(step)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def log_text(self, step):
        """Return the output of the step's latest attempt."""
        path = self.log_path(step)
        if not path.exists():
            return ""
        text = path.read_text(encoding="utf-8", errors="replace")
        marker = text.rfind("===== attempt started ")
        return text[marker:] if marker >= 0 else text


# ---------------------------------------------------------------------------
# Running one step script


def run_script(run, step, argv, env, watch=None):
    """Run one step script, sending every line it prints (cleaned of the
    password and email) to its log and to the screen. Returns the exit
    status."""
    log_path = run.log_path(step)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as log:
        log.write(f"===== attempt started {now_text()} =====\n$ {command_text(argv)}\n")
        log.flush()
        proc = subprocess.Popen(argv, cwd=str(BACKEND_DIR), env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, universal_newlines=True, bufsize=1,
                                errors="replace")
        for line in proc.stdout:
            line = run.redact(line)
            log.write(line)
            log.flush()
            run.out.write("    " + line)
            if watch:
                watch(line)
        status = proc.wait()
        log.write(f"===== ended with status {status} at {now_text()} =====\n")
    run.out.flush()
    return status


def step_env(run, with_login=False):
    """The environment for a step: this one without the GBIF login, which
    only step 1 gets (and only to submit a new download)."""
    env = {k: v for k, v in os.environ.items() if k not in (ENV_USER, ENV_PASSWORD, ENV_EMAIL)}
    env["PYTHONUNBUFFERED"] = "1"
    if with_login and run.credentials:
        env[ENV_USER] = run.credentials["user"]
        env[ENV_PASSWORD] = run.credentials["password"]
        env[ENV_EMAIL] = run.credentials["email"]
    return env


class InternalLog(object):
    """Writes the lines of a step done by this script to its log and the
    screen."""

    def __init__(self, run, step):
        self.run = run
        path = run.log_path(step)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = open(path, "a", encoding="utf-8")
        self.handle.write(f"===== attempt started {now_text()} =====\n")

    def __call__(self, text=""):
        text = self.run.redact(shown(text))
        self.handle.write(text + "\n")
        self.handle.flush()
        self.run.out.write("    " + text + "\n")

    def close(self, status):
        self.handle.write(f"===== ended with status {status} at {now_text()} =====\n")
        self.handle.close()


# ---------------------------------------------------------------------------
# The steps


def do_download(run, step):
    """Step 1: run request_gbif_download.py (submit, or pick up --key)."""
    if run.info["mode"] == "zip":
        return {"skipped": f"the zip was given with --zip ({run.info['zip']})"}
    if not WKT_PATH.exists():
        raise StepFailed(f"BC's outline for GBIF is missing: {WKT_PATH}")
    submitting = not run.key
    argv = run.command(step)

    def watch(line):
        match = re.search(r"Download key: (\S+)", line)
        if match and not run.info.get("key"):
            run.info["key"] = match.group(1)
            run.save()

    status = run_script(run, step, argv, step_env(run, with_login=submitting), watch)
    if status != 0:
        raise StepFailed(f"request_gbif_download.py ended with status {status}.")
    if not run.key:
        raise StepFailed("request_gbif_download.py ended well but printed no download key.")
    if not run.zip_path.exists():
        raise StepFailed(f"The zip is not where it should be: {run.zip_path}")
    return {"command": command_text(argv)}


def do_download_checks(run, step):
    """Step 2: check the zip and the download's record against GBIF's own
    numbers and the previous run, and the Catalogue of Life release."""
    log = InternalLog(run, step)
    try:
        result = check_download(run, log)
    except (StepFailed, RunStopped) as problem:
        log(str(problem))
        log.close("stopped")
        raise
    log.close(0)
    return result


def check_download(run, log):
    zip_path = run.zip_path
    key = run.key
    json_path = zip_path.with_name(f"{key}.download.json")
    log(f"Zip: {zip_path}")
    if not zip_path.exists():
        raise StepFailed(f"The zip is missing: {zip_path}")
    if not json_path.exists():
        raise StepFailed(f"{json_path.name} is missing. It must sit next to the zip "
                         f"({json_path}); request_gbif_download.py writes it.")
    recorded = read_json(json_path)
    check = {"key": key, "zip": str(zip_path), "doi": recorded.get("doi"),
             "created": recorded.get("created"),
             "total_records": recorded.get("total_records"),
             "number_datasets": recorded.get("number_datasets"),
             "size_bytes": recorded.get("size_bytes"),
             "zip_size": os.path.getsize(zip_path), "notes": [], "review": []}

    # The zip's size against GBIF's.
    if check["size_bytes"] is None:
        check["notes"].append("GBIF's size for the zip is not recorded in the download's "
                              "record, so the size could not be checked.")
        check["size_ok"] = None
    else:
        check["size_ok"] = check["zip_size"] == check["size_bytes"]
        log(f"Size: {check['zip_size']:,} bytes; GBIF says {check['size_bytes']:,}")
        if not check["size_ok"]:
            write_json(run.dir / "download_check.json", check)
            raise StepFailed(
                f"The zip is {check['zip_size']:,} bytes but GBIF says {check['size_bytes']:,}. "
                f"It is probably not fully downloaded. Delete it and run step 1 again.")

    # The file list, without unpacking.
    try:
        listing = zip_listing(zip_path)
    except (zipfile.BadZipFile, OSError) as error:
        raise StepFailed(f"The zip's file list cannot be read ({error}). The file is damaged.")
    check["sizes"], check["n_dataset_xml"] = listing["sizes"], listing["n_dataset_xml"]
    for name in ("occurrence.txt", "verbatim.txt", "multimedia.txt"):
        log(f"{name}: {size_text(check['sizes'].get(name))} unpacked")
    log(f"dataset/*.xml: {check['n_dataset_xml']:,} files")
    if "occurrence.txt" not in check["sizes"]:
        raise StepFailed("The zip has no occurrence.txt.")

    # Compared with the previous download.
    previous = run.info.get("previous_download") or {}
    check["previous"] = previous
    before, after = previous.get("total_records"), check["total_records"]
    if before and after is not None and (before - after) / before > RECORDS_FALL_SHARE:
        check["review"].append({
            "measure": "records in the download", "previous": before, "now": after,
            "change": after - before, "change_pct": round(100.0 * (after - before) / before, 2)})
        log(f"Records fell by more than {RECORDS_FALL_SHARE:.0%}: {before:,} -> {after:,}")

    # The Catalogue of Life release.
    new = release_key(recorded.get("col_release"))
    source = f"{json_path.name}, which recorded it when the download was submitted"
    if new is None and run.info["options"].get("col_release"):
        new = int(run.info["options"]["col_release"])
        source = "--col-release (the download's record does not say)"
    if new is None:
        raise StepFailed(
            f"{json_path.name} does not record which Catalogue of Life release the download "
            f"used. Find it (pipeline/gbif/README.md, step 3) and go on with: "
            f"{run.resume(STEP_BY_NAME['download_checks'], ['--col-release', 'RELEASE'])[0]}")
    run.info["col_release"] = new
    run.info["col_release_source"] = source
    check["col_release"] = new
    old = previous.get("col_release")
    check["previous_col_release"] = old
    accepted = run.info["options"].get("accept_col_release")
    log(f"Catalogue of Life release: {new}; previous run: {old if old else 'not known'}")
    no_previous = (run.info.get("previous") or {}).get("kind") == "none"
    if no_previous:
        check["notes"].append("No previous run (--no-previous), so the Catalogue of Life "
                              "release was not compared with anything.")
    write_json(run.dir / "download_check.json", check)
    run.save()
    if old != new and not no_previous:
        if accepted is not None and int(accepted) == new:
            run.info["col_release_changed"] = {"old": old, "new": new}
            log(f"The release changed and {new} was accepted with --accept-col-release.")
        else:
            run.info["col_release_changed"] = {"old": old, "new": new, "accepted": False}
            run.save()
            wrong = ""
            if accepted is not None:
                wrong = f" (--accept-col-release {accepted} was given, but the new release is {new})"
            raise RunStopped(f"The Catalogue of Life release changed from "
                             f"{old if old else 'an unknown release'} to {new}{wrong}.")
    return {"key_numbers": download_check_numbers(check)}


def download_check_numbers(check):
    sizes = check.get("sizes") or {}
    return [f"records {number_text(check.get('total_records'))}",
            f"zip {size_text(check.get('zip_size'))}",
            f"occurrence.txt {size_text(sizes.get('occurrence.txt'))}"]


def do_col_names(run, step):
    """Step 3: fetch the release's names, unless they are already there."""
    names = run.col_names_path()
    if names.exists() and (names.parent / "col_release.json").exists():
        return {"skipped": f"the names of release {run.release} are already there, reused: {names}"}
    return run_step_script(run, step)


def free_space_check(run):
    run.tmp_dir.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(str(run.tmp_dir)).free
    need = run.info["options"]["min_free_gb"] * 1e9
    if free < need:
        raise StepFailed(
            f"Not enough free disk space in {run.tmp_dir}: {free / 1e9:,.0f} GB free, and this "
            f"step needs about 60 GB (the run asks for {need / 1e9:,.0f} GB to be safe). "
            f"Free some space, or give --temp-dir a folder with more room, then resume.")
    return free


def do_gbif_tables(run, step):
    """Step 4: check the free space, then run build_dwca_tables.py."""
    free_space_check(run)
    return run_step_script(run, step)


def copy_from_previous(run, what, target, why):
    """Copy one of the previous run's files into this run, if it is there
    and the target is not, and remember it for the report."""
    source = previous_files(run.info.get("previous") or {}).get(what)
    if not source or not Path(source).exists() or Path(target).exists():
        return
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(source), str(target))
    run.info.setdefault("copied", []).append(
        f"{Path(target).name}, from {Path(source).parent} into {Path(target).parent}: {why}")
    run.save()


def do_duplicate_lookup(run, step):
    """Step 6: reuse the previous run's saved answers (the script only uses
    those of the release it uses today), then run step 4b."""
    copy_from_previous(run, "lookup_cache",
                       run.tables / "duplicate_species_lookup_cache.jsonl",
                       "step 4b reuses saved answers of the same Catalogue of Life release only")
    return run_step_script(run, step)


def do_key_merge(run, step):
    """Step 7: copy last month's merge list next to the lookup, so step 5
    prints what changed, then run step 5."""
    copy_from_previous(run, "key_merge", run.tables / "species_key_merge.csv",
                       "step 5 reads it only to print which merges changed; it then writes "
                       "this month's list over it")
    return run_step_script(run, step)


def run_step_script(run, step):
    argv = run.command(step)
    status = run_script(run, step, argv, step_env(run))
    if status != 0:
        raise StepFailed(f"{Path(step.script).name} ended with status {status}.")
    return {"command": command_text(argv)}


def do_compare(run, step):
    log = InternalLog(run, step)
    try:
        result = compare_with_previous(run, log)
    except Exception as error:
        log(f"error: {error}")
        log.close(1)
        raise StepFailed(f"The comparison failed: {error}")
    log.close(0)
    return result


def do_site_files(run, step):
    log = InternalLog(run, step)
    try:
        result = gather_site_files(run, log)
    except StepFailed as problem:
        log(str(problem))
        log.close(1)
        raise
    log.close(0)
    return result


# The records kept are compared with the previous run's after this step
# (gbif_tables), before the next one runs.
RECORD_CHECK_AFTER = 4


def parquet_rows(path):
    """Return the number of rows in a parquet file (read from its footer)."""
    return query(f"SELECT count(*) FROM read_parquet({sql_text(path)})")[0][0]


def previous_records_kept(run):
    """Return (records in the previous run's bc_occurrence, where that number
    comes from), or (None, why not)."""
    previous = run.info.get("previous") or {}
    files = previous_files(previous)
    if not files:
        return None, "there is no previous run"
    run_info = files.get("run_info")
    if run_info and Path(run_info).exists():
        recorded = (read_json(run_info).get("record_check") or {}).get("now")
        if recorded is not None:
            return int(recorded), f"the previous run's record, {run_info}"
    occurrence = files.get("occurrence")
    if occurrence and Path(occurrence).exists():
        return parquet_rows(occurrence), str(occurrence)
    return None, f"{occurrence} was not found"


def check_records_kept(run):
    """After step 4: compare the records in bc_occurrence with the previous
    run's, record both in run_info.json, and stop (RunStopped) if they fell
    by more than RECORDS_KEPT_FALL_SHARE, unless --accept-record-drop."""
    now = parquet_rows(run.tables / "bc_occurrence.parquet")
    before, source = previous_records_kept(run)
    check = {"now": now, "previous": before, "previous_source": source}
    accepted = bool(run.info["options"].get("accept_record_drop"))
    fell = bool(before) and (before - now) / before > RECORDS_KEPT_FALL_SHARE
    if before:
        check["change_pct"] = round(100.0 * (now - before) / before, 2)
    check["status"] = ("accepted" if fell and accepted else "fell" if fell
                       else "passed" if before else "not compared")
    run.info["record_check"] = check
    run.save()
    run.say(f"Records kept (bc_occurrence): {now:,}; previous run: "
            f"{number_text(before)} ({source})")
    if fell and not accepted:
        raise RunStopped(
            f"The records kept fell by more than {RECORDS_KEPT_FALL_SHARE:.0%}: "
            f"{before:,} in the previous run, {now:,} now ({check['change_pct']:+.2f}%). "
            f"Checked after step 4, before step 5.",
            extra=["--accept-record-drop"], kind="record_drop")


STEP_ACTIONS = {
    "download": do_download,
    "download_checks": do_download_checks,
    "col_names": do_col_names,
    "gbif_tables": do_gbif_tables,
    "duplicate_names": run_step_script,
    "duplicate_lookup": do_duplicate_lookup,
    "key_merge": do_key_merge,
    "species_tables": run_step_script,
    "hex_tables": run_step_script,
    "bcsee_pull": run_step_script,
    "bcsee_match": run_step_script,
    "bcsee_status": run_step_script,
    "compare": do_compare,
    "site_files": do_site_files,
}


# ---------------------------------------------------------------------------
# Compared with the previous run


# The limits this script's own DuckDB queries keep to (the machine is
# shared); set from the run's options in main().
DUCKDB_SETTINGS = {}


def query(sql):
    con = duckdb.connect()
    try:
        for name, value in DUCKDB_SETTINGS.items():
            con.execute(f"SET {name} = {value}" if isinstance(value, int)
                        else f"SET {name} = {sql_text(value)}")
        return con.execute(sql).fetchall()
    finally:
        con.close()


def latest_complete_year(run):
    created = None
    check_path = run.dir / "download_check.json"
    if check_path.exists():
        created = read_json(check_path).get("created")
    year = int(str(created)[:4]) if created and str(created)[:4].isdigit() else dt.date.today().year
    return year - 1


def compare_with_previous(run, log):
    """Write the comparisons with the previous run (section 4 of the
    report) to compare.json and their lists to to_review/."""
    files = previous_files(run.info.get("previous") or {})
    card_now = run.dir / "species" / "species_card_gbif.parquet"
    datasets_now = run.tables / "bc_datasets.parquet"
    hex_now = run.dir / "species" / "species_hex.parquet"
    result = {"lists": {}, "notes": []}

    def missing(what, path):
        result["notes"].append(f"{what}: not compared, {path} was not found.")
        log(result["notes"][-1])

    # Species with a card, and species that lost their image.
    card_before = files.get("card")
    result["cards_now"] = query(f"SELECT count(*) FROM read_parquet({sql_text(card_now)})")[0][0]
    if card_before and Path(card_before).exists():
        a, b = sql_text(card_before), sql_text(card_now)
        result["cards_before"] = query(f"SELECT count(*) FROM read_parquet({a})")[0][0]
        result["lists"]["species_gone"] = query(
            f"SELECT p.specieskey, p.scientificname, p.record_count FROM read_parquet({a}) p "
            f"WHERE p.specieskey NOT IN (SELECT specieskey FROM read_parquet({b}) "
            f"WHERE specieskey IS NOT NULL) ORDER BY p.record_count DESC, p.specieskey")
        result["lists"]["species_new"] = query(
            f"SELECT n.specieskey, n.scientificname, n.record_count FROM read_parquet({b}) n "
            f"WHERE n.specieskey NOT IN (SELECT specieskey FROM read_parquet({a}) "
            f"WHERE specieskey IS NOT NULL) ORDER BY n.record_count DESC, n.specieskey")
        result["lists"]["species_lost_image"] = query(
            f"SELECT n.specieskey, n.scientificname, n.record_count, p.image_identifier "
            f"FROM read_parquet({b}) n JOIN read_parquet({a}) p ON p.specieskey = n.specieskey "
            f"WHERE p.image_identifier IS NOT NULL AND n.image_identifier IS NULL "
            f"ORDER BY n.record_count DESC, n.specieskey")
        log(f"Species with a card: {result['cards_before']:,} -> {result['cards_now']:,}")
    else:
        missing("Species cards", card_before)

    # Records per dataset.
    datasets_before = files.get("datasets")
    if datasets_before and Path(datasets_before).exists():
        a, b = sql_text(datasets_before), sql_text(datasets_now)
        rows = query(
            f"SELECT p.datasetkey, coalesce(n.title, p.title), p.bc_record_count, "
            f"coalesce(n.bc_record_count, 0) FROM read_parquet({a}) p "
            f"LEFT JOIN read_parquet({b}) n ON n.datasetkey = p.datasetkey "
            f"WHERE p.bc_record_count > 0 ORDER BY p.bc_record_count DESC, p.datasetkey")
        result["lists"]["datasets_left"] = [r for r in rows if r[3] == 0]
        result["lists"]["datasets_fell"] = [
            r + (r[3] - r[2], round(100.0 * (r[3] - r[2]) / r[2], 1)) for r in rows
            if r[3] > 0 and r[2] - r[3] > DATASET_FALL_RECORDS
            and (r[2] - r[3]) / r[2] > DATASET_FALL_SHARE]
        log(f"Datasets that left: {len(result['lists']['datasets_left']):,}; fell: "
            f"{len(result['lists']['datasets_fell']):,}")
    else:
        missing("Records per dataset", datasets_before)

    # Species whose records in the latest complete year fell (this run only).
    year = latest_complete_year(run)
    result["year"] = year
    h, c = sql_text(hex_now), sql_text(card_now)
    rows = query(
        f"WITH y AS (SELECT specieskey, "
        f"sum(CASE WHEN year = {year} THEN occurrences ELSE 0 END) AS latest, "
        f"sum(CASE WHEN year = {year - 1} THEN occurrences ELSE 0 END) AS before "
        f"FROM read_parquet({h}) WHERE specieskey IS NOT NULL AND year IN ({year}, {year - 1}) "
        f"GROUP BY specieskey) "
        f"SELECT y.specieskey, c.scientificname, y.before, y.latest FROM y "
        f"LEFT JOIN read_parquet({c}) c ON c.specieskey = y.specieskey "
        f"ORDER BY y.before - y.latest DESC, y.specieskey")
    result["lists"]["species_year_fell"] = [
        r + (r[3] - r[2], round(100.0 * (r[3] - r[2]) / r[2], 1)) for r in rows
        if r[2] and r[2] - r[3] > YEAR_FALL_RECORDS and (r[2] - r[3]) / r[2] > YEAR_FALL_SHARE]
    log(f"Species whose {year} records fell against {year - 1}: "
        f"{len(result['lists']['species_year_fell']):,}")

    # BCSEE entries joined, now and before.
    match_now = run.dir / "bcsee" / "bcsee_gbif_match.parquet"
    match_before = files.get("bcsee_match")
    for label, path in (("bcsee_joined_now", match_now), ("bcsee_joined_before", match_before)):
        if path and Path(path).exists():
            result[label] = query(f"SELECT count(*) FROM read_parquet({sql_text(path)}) "
                                  f"WHERE join_ok")[0][0]

    counts = {name: len(rows) for name, rows in result["lists"].items()}
    summary = {k: v for k, v in result.items() if k != "lists"}
    summary["counts"] = counts
    write_compare_csvs(run, result["lists"])
    write_json(run.dir / "compare.json", summary)
    return {"key_numbers": [f"cards {result['cards_now']:,}",
                            f"gone {counts.get('species_gone', 'n/a')}",
                            f"new {counts.get('species_new', 'n/a')}"]}


COMPARE_COLUMNS = {
    "species_gone": ["specieskey", "scientificname", "records_before"],
    "species_new": ["specieskey", "scientificname", "records_now"],
    "species_lost_image": ["specieskey", "scientificname", "records_now", "image_before"],
    "datasets_left": ["datasetkey", "title", "records_before", "records_now"],
    "datasets_fell": ["datasetkey", "title", "records_before", "records_now", "change",
                      "change_pct"],
    "species_year_fell": ["specieskey", "scientificname", "records_year_before",
                          "records_latest_year", "change", "change_pct"],
}


def write_compare_csvs(run, lists):
    folder = run.dir / "to_review"
    folder.mkdir(parents=True, exist_ok=True)
    for name, columns in COMPARE_COLUMNS.items():
        path = folder / f"{name}.csv"
        if path.exists():
            path.unlink()
        if lists.get(name):
            write_csv(path, columns, lists[name])


# ---------------------------------------------------------------------------
# Site files


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def gather_site_files(run, log):
    folder = run.dir / "site_files"
    missing = [str(run.dir / source) for _, source, _ in SITE_FILES
               if not (run.dir / source).exists()]
    if missing:
        raise StepFailed("These site files are missing: " + ", ".join(missing))
    if folder.exists():
        shutil.rmtree(str(folder))
    lines = ["file\tsize_bytes\tsha256\tmade_by_step"]
    for name, source, maker in SITE_FILES:
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(run.dir / source), str(target))
        step = STEP_BY_NAME[maker]
        lines.append(f"{name}\t{os.path.getsize(target)}\t{sha256(target)}\t"
                     f"{step.number} {step.name} ({Path(step.script).name})")
        log(f"{name}: {size_text(os.path.getsize(target))}")
    (folder / "MANIFEST.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    total = sum(os.path.getsize(folder / n) for n, _, _ in SITE_FILES)
    return {"key_numbers": [f"{len(SITE_FILES)} files", size_text(total)]}


# ---------------------------------------------------------------------------
# To review


def step_passed(run, name):
    return run.done_path(STEP_BY_NAME[name]).exists()


def manual_rows_refused(run):
    """The manual merge rows step 5 refused, from its log, and the ones it
    skipped because their old key is gone, from its list."""
    rows = []
    skipped = run.tables / "species_key_merge_manual_skipped.csv"
    if step_passed(run, "key_merge") and skipped.exists():
        for row in read_csv(skipped):
            rows.append(["species_key_merge_manual.csv",
                         f"{row.get('old_key')} -> {row.get('kept_key')}",
                         f"skipped: {row.get('reason')}. The row is no longer needed: GBIF now "
                         f"files these records under another key. Remove it from "
                         f"species_key_merge_manual.csv (in git) once you have checked the "
                         f"new key on the species card ({row.get('kept_name')})."])
    text = run.log_text(STEP_BY_NAME["key_merge"])
    if "manual rows refused:" in text and not step_passed(run, "key_merge"):
        part = text.rsplit("manual rows refused:", 1)[1]
        for line in part.splitlines()[1:]:
            match = re.match(r"^\s+(\S+) -> (\S+): (.*)$", line)
            if not match:
                break
            rows.append(["species_key_merge_manual.csv", f"{match.group(1)} -> {match.group(2)}",
                         match.group(3)])
    return rows


def bcsee_hand_rows_refused(run):
    """The override and extra-key rows step 10 refused, from its log."""
    rows = []
    if step_passed(run, "bcsee_status"):
        return rows
    text = run.log_text(STEP_BY_NAME["bcsee_status"])
    if "are not species keys of this run" in text:
        # The last one: a traceback shows the source line with the same words first.
        part = text.rsplit("check these rows again by hand:", 1)[-1]
        for line in part.splitlines()[1:]:
            match = re.match(r"^\s+(\S+): (\S+)(.*)$", line)
            if not match:
                break
            rows.append(["bcsee_gbif_overrides.csv", match.group(1),
                         f"key {match.group(2)}{match.group(3)} is not a species key of this run"])
    for match in re.finditer(r"^ValueError: bcsee_extra_keys\.csv: (.*)$", text, re.M):
        for problem in match.group(1).split("; "):
            rows.append(["bcsee_extra_keys.csv", "", problem.strip()])
    return rows


def bcsee_not_joined(run):
    path = run.dir / "bcsee" / "bcsee_gbif_match.parquet"
    overrides_path = Path(PIPELINE_DIR) / "bcsee" / "bcsee_gbif_overrides.csv"
    overridden = set()
    if overrides_path.exists():
        overridden = {r.get("element_code", "").strip() for r in read_csv(overrides_path)}
    rows = query(
        f"SELECT element_code, scientific_name, name_category, gbif_match_type, gbif_status, "
        f"gbif_species_key, gbif_scientific_name, join_ok, needs_review "
        f"FROM read_parquet({sql_text(path)}) WHERE needs_review OR NOT coalesce(join_ok, false) "
        f"ORDER BY needs_review DESC, scientific_name")
    out = []
    for code, name, category, match_type, status, key, gbif_name, join_ok, review in rows:
        if code in overridden:
            continue
        if not key:
            why = "GBIF gave no species key"
        elif match_type in ("VARIANT", "CANONICAL", "AMBIGUOUS"):
            why = f"close spelling or unclear match ({match_type})"
        elif re.search(r" sp\.\s*\S| aff\. | cf\. | nr\. |^\S+ \S+ complex\b", name or ""):
            why = "placeholder name"
        elif status in ("DOUBTFUL", "AMBIGUOUS_SYNONYM", "MISAPPLIED", "PROPARTE_SYNONYM"):
            why = f"GBIF calls the name {status}"
        else:
            why = f"match type {match_type}"
        out.append([code, name, category, why, "yes" if join_ok else "no",
                    "yes" if review else "no", key or "", gbif_name or ""])
    return out


def lookup_errors(run):
    path = run.tables / "duplicate_species_lookup.csv"
    return [[r.get("species"), r.get("specieskey"), r.get("record_count"), r.get("error")]
            for r in read_csv(path) if (r.get("error") or "").strip()]


def not_merged(run):
    path = run.tables / "species_key_not_merged.csv"
    return [[r.get("species"), r.get("key_1"), r.get("record_count_1"), r.get("key_2"),
             r.get("record_count_2"), r.get("rule"), r.get("reason")] for r in read_csv(path)]


class ReviewList(object):
    def __init__(self, name, title, action, columns, step, build):
        self.name, self.title, self.action = name, title, action
        self.columns, self.step, self.build = columns, step, build


REVIEW_LISTS = [
    ReviewList("download_records_fell", "Download: the record count fell by more than 1%",
               "Check on GBIF whether a large dataset left or was reprocessed before using "
               "this download.",
               ["measure", "previous", "now", "change", "change_pct"], "download_checks",
               lambda run: [[r["measure"], r["previous"], r["now"], r["change"], r["change_pct"]]
                            for r in read_json(run.dir / "download_check.json").get("review", [])]),
    ReviewList("species_keys_not_merged", "Species names with two keys that were not merged",
               "Read the rule that stopped each pair; add a row to species_key_merge_manual.csv "
               "only for a pair you have checked in the Catalogue of Life.",
               ["species", "key_1", "records_1", "key_2", "records_2", "rule", "reason"],
               "key_merge", not_merged),
    ReviewList("lookup_errors", "Keys the Catalogue of Life lookup (step 4b) could not find",
               "If it says \"not in this Catalogue of Life release\", the key may have changed; "
               "otherwise run step 4b again later.",
               ["species", "specieskey", "record_count", "error"], "duplicate_lookup",
               lookup_errors),
    ReviewList("hand_rows_no_longer_match", "Hand-kept rows that no longer match",
               "Check each row again by hand in the new data and fix or remove it in its file "
               "(in git), then resume the run.",
               ["file", "row", "problem"], None,
               lambda run: manual_rows_refused(run) + bcsee_hand_rows_refused(run)),
    ReviewList("bcsee_not_joined", "BCSEE names not joined to a GBIF species",
               "Look at the close spellings and odd matches; a match you have checked can go into "
               "bcsee_gbif_overrides.csv. Names already in that file are left out of this list.",
               ["element_code", "scientific_name", "name_category", "why", "join_ok",
                "needs_review", "gbif_species_key", "gbif_scientific_name"], "bcsee_match",
               bcsee_not_joined),
]

COMPARE_LISTS = [
    ("species_gone", "Species that no longer have a card",
     "Check the biggest ones: a merge, a new Catalogue of Life key or a dataset that left."),
    ("species_new", "Species with a new card", "Glance at the biggest ones; usually nothing to do."),
    ("species_lost_image", "Species that lost their image",
     "Check whether the image's record or dataset left, or its licence changed."),
    ("datasets_left", "Datasets that left (no records now)",
     "Check on GBIF whether the dataset was removed or moved; tell Evan if it was a big one."),
    ("datasets_fell", "Datasets whose records fell by more than 10% and 1,000 records",
     "Check on GBIF whether the publisher removed records or changed their coordinates."),
    ("species_year_fell", "Species whose records fell by more than 50% and 1,000 records "
     "between the two latest complete years of this run",
     "Check whether records are missing or moved to another key, like the Cooper's Hawk in 2025."),
]


def rebuild_review_lists(run):
    """Write the to_review CSVs of the lists that come from the steps'
    outputs, and return [(list, count or None, note)]."""
    folder = run.dir / "to_review"
    out = []
    for item in REVIEW_LISTS:
        path = folder / f"{item.name}.csv"
        ready = (item.step is None or step_passed(run, item.step)
                 or (item.name == "download_records_fell"
                     and (run.dir / "download_check.json").exists()))
        if not ready:
            if path.exists() and not run.dry_run:
                path.unlink()
            out.append((item, None, f"not checked (step {STEP_BY_NAME[item.step].number} "
                                    f"{item.step} has not ended well)"))
            continue
        try:
            rows = item.build(run)
        except Exception as error:
            out.append((item, None, f"could not be read ({error})"))
            continue
        if path.exists():
            path.unlink()
        if rows:
            folder.mkdir(parents=True, exist_ok=True)
            write_csv(path, item.columns, rows)
        out.append((item, len(rows), ""))
    return out


# ---------------------------------------------------------------------------
# The report

KEY_NUMBER_PATTERNS = {
    "download": [(r"Ready: ([\d,]+) records from ([\d,]+) datasets", "records {0}; datasets {1}")],
    "col_names": [(r"Read ([\d,]+) names", "names {0}")],
    "gbif_tables": [(r"bc_occurrence:\s+([\d,]+) records", "records kept {0}"),
                    (r"bc_datasets:\s+([\d,]+) datasets", "datasets {0}"),
                    (r"bc_species_image:\s+([\d,]+) species", "species with an image {0}")],
    "duplicate_names": [(r"Names with more than one key: ([\d,]+); rows \(keys\): ([\d,]+)",
                         "names {0}; keys {1}")],
    "duplicate_lookup": [(r"([\d,]+) keys already in the cache, ([\d,]+) to look up",
                          "keys saved before {0}; looked up {1}"),
                         (r"= ChecklistBank dataset (\d+)", "release {0}")],
    "key_merge": [(r"Merged: ([\d,]+) pairs \(([\d,]+) automatic, (\d+) manual\)",
                   "merged {0} ({2} by hand)"),
                  (r"Kept apart: ([\d,]+) pairs", "kept apart {0}")],
    "species_tables": [(r"species_card_gbif\.parquet:\s+([\d,]+) rows", "species {0}"),
                       (r"species_hex\.parquet:\s+([\d,]+) rows", "map rows {0}"),
                       (r"species with an image:\s+([\d,]+)", "with an image {0}")],
    "hex_tables": [(r"front end total: ([\d,]+) bytes", "CSV files {0} bytes")],
    "bcsee_pull": [(r"wrote \S*bcsee_status\.parquet \(([\d,]+) rows", "BCSEE entries {0}"),
                   (r"BCSEE export date \(source_generated\): (\S+), from: (.+)$",
                    "export date {0} (from {1})")],
    "bcsee_match": [(r"([\d,]+) BCSEE entries sent to GBIF", "sent {0}"),
                    (r"([\d,]+) BCSEE entries can be joined", "joined {0}")],
    "bcsee_status": [(r"([\d,]+) GBIF species in BCSEE", "species with BCSEE entries {0}")],
}

# Lines that mean an outside service did not answer, and which one.
SERVICE_PATTERNS = [
    (r"could not read the GBIF download API", GBIF),
    (r"could not look up the Catalogue of Life release", GBIF + " or " + CHECKLISTBANK),
    (r"could not check the status", GBIF),
]


def bcsee_export_date(run):
    """Return (date, where it came from) as step 10 (pull_bcsee.py) printed
    them in its latest attempt, or None if it has not printed them (not run
    yet, failed before, or an older pull_bcsee.py)."""
    match = re.search(KEY_NUMBER_PATTERNS["bcsee_pull"][1][0],
                      run.log_text(STEP_BY_NAME["bcsee_pull"]), re.M)
    return (match.group(1), match.group(2).strip()) if match else None


def key_numbers(run, step):
    state = run.info.get("steps", {}).get(step.name, {})
    if state.get("key_numbers"):
        return "; ".join(state["key_numbers"])
    if step.name == "download_checks" and (run.dir / "download_check.json").exists():
        return "; ".join(download_check_numbers(read_json(run.dir / "download_check.json")))
    text = run.log_text(step)
    found = []
    for pattern, template in KEY_NUMBER_PATTERNS.get(step.name, []):
        match = re.search(pattern, text, re.M)
        if match:
            found.append(template.format(*match.groups()))
    return "; ".join(found)


def warning_lines(run, step):
    text = run.log_text(step)
    lines = [line.strip() for line in text.splitlines()
             if WARNING_PATTERN.search(line) and not line.startswith("=====")
             and not line.startswith("$ ")]
    return lines


def tail(run, step, n=LOG_TAIL_LINES):
    lines = [line for line in run.log_text(step).splitlines()]
    return lines[-n:]


def boundary_failed(run):
    text = run.log_text(STEP_BY_NAME["gbif_tables"])
    return "Fetching BC's legal boundary" in text and "BC legal boundary: type=" not in text


def md_cell(text):
    return str(text).replace("|", "/").replace("\n", " ")


def stop_resume_text(run, markdown=False):
    """Return the lines that say how to go on from where the run stopped."""
    info = run.info
    stop = info.get("stop") or {}
    step = STEP_BY_NAME[stop["step"]]
    extra = stop.get("extra")
    if extra is None:
        # A run_info.json written before "extra" was recorded.
        changed = info.get("col_release_changed") or {}
        extra = (["--accept-col-release", str(changed["new"])]
                 if info.get("status") == "stopped" and changed.get("new") else [])
    return run.resume_text(step, extra, markdown=markdown)


def section_summary(run, lines):
    info = run.info
    status = info.get("status", "running")
    if status == "ended well":
        lines.append(ENDED_WELL_LINE)
    elif status == "stopped":
        stop = info.get("stop", {})
        lines.append(f"**Result:** stopped at step {stop.get('step_number')} "
                     f"({stop.get('step')}). {stop.get('reason', '')}")
    elif status == "failed":
        stop = info.get("stop", {})
        lines.append(f"**Result:** failed at step {stop.get('step_number')} "
                     f"({stop.get('step')}). {stop.get('reason', '')}")
    else:
        current = info.get("current_step")
        lines.append(f"**Result:** still running (now at step {current}).")
    lines.append("")
    if status in ("stopped", "failed"):
        if status == "stopped" and (info.get("stop") or {}).get("kind") == "record_drop":
            lines.append("Read the section below on the records kept first.")
        elif status == "stopped":
            lines.append("Read the section below on the new release first.")
        else:
            lines.append("Find the cause under \"What failed\" first, and fix it.")
        lines.append("")
        lines.extend(stop_resume_text(run, markdown=True))
        lines.append("")
    started = info.get("started")
    ended = info.get("ended")
    seconds = sum((s.get("seconds") or 0) for s in info.get("steps", {}).values())
    lines.append(f"- Started: {started}")
    lines.append(f"- Ended: {ended or 'not yet'}")
    if started and ended:
        wall = (dt.datetime.strptime(ended, "%Y-%m-%d %H:%M:%S")
                - dt.datetime.strptime(started, "%Y-%m-%d %H:%M:%S")).total_seconds()
        if wall - seconds > 60:
            lines.append(f"- Total time: {duration_text(wall)}, of which "
                         f"{duration_text(seconds)} in the steps. The rest is time between a "
                         f"stop and the restart.")
        else:
            lines.append(f"- Total time: {duration_text(wall)}")
    check_path = run.dir / "download_check.json"
    check = read_json(check_path) if check_path.exists() else {}
    lines.append(f"- GBIF download: {run.key or 'not known yet'}"
                 + (f", DOI https://doi.org/{check['doi']}" if check.get("doi") else ""))
    if run.release:
        lines.append(f"- Catalogue of Life release: {run.release}, from "
                     f"{info.get('col_release_source')}")
    else:
        lines.append("- Catalogue of Life release: not known yet")
    export = bcsee_export_date(run)
    if export:
        date, source = export
        line = f"- BCSEE export date (source_generated): {date}, from the {source}"
        if source == "website Last-Modified":
            line = (f"- BCSEE export date (source_generated): {date}, from the website's "
                    f"Last-Modified header, because the province's file has no Metadata sheet "
                    f"with a Generated date (see \"Problems met\")")
        elif date == "unknown":
            line = ("- BCSEE export date (source_generated): **unknown**: neither the file's "
                    "Metadata sheet nor the website's Last-Modified header gave one (see "
                    "\"Problems met\")")
        lines.append(line)
    lines.append(f"- Run folder: {run.dir}")
    if info.get("login_source"):
        lines.append(f"- GBIF login: user {info.get('login_user')}, from {info['login_source']}")
    changed = info.get("col_release_changed")
    if changed and changed.get("accepted", True) is not False:
        lines.append(f"- The Catalogue of Life release changed from {changed.get('old')} to "
                     f"{changed.get('new')}, and the change was accepted with "
                     f"--accept-col-release. See \"To review\".")
    lines.append("")


def section_record_stop(run, lines):
    stop = run.info.get("stop") or {}
    if run.info.get("status") != "stopped" or stop.get("kind") != "record_drop":
        return
    check = run.info.get("record_check") or {}
    lines.append("## The records kept fell")
    lines.append("")
    lines.append(f"- Previous run: {number_text(check.get('previous'))} records in "
                 f"bc_occurrence (from {check.get('previous_source')}).")
    lines.append(f"- This run: {number_text(check.get('now'))} records "
                 f"({check.get('change_pct', 0):+.2f}%).")
    lines.append("")
    lines.append(
        f"A fall of more than {RECORDS_KEPT_FALL_SHARE:.0%} is rarely real. Before going on, "
        f"look at step 4's log (logs/04_gbif_tables.log): the records in the download, the "
        f"count of each occurrenceStatus value, and \"Records by the first filter that removes "
        f"them\". A filter that no longer matches GBIF's values (like PRESENT becoming DETECTED "
        f"in December 2026) shows up there. Nothing after step 4 has run yet.")
    lines.append("")
    lines.append("When you are sure the fall is real, use the line at the top of this report: "
                 "it gives --accept-record-drop.")
    lines.append("")


def section_col_stop(run, lines):
    changed = run.info.get("col_release_changed") or {}
    if run.info.get("status") != "stopped" or changed.get("accepted") is not False:
        return
    old, new = changed.get("old"), changed.get("new")
    lines.append("## The Catalogue of Life release changed")
    lines.append("")
    lines.append(f"- Previous run: {old if old else 'not known'}")
    if old:
        lines.append(f"- Where the previous release comes from: "
                     f"{run.info.get('previous_download', {}).get('col_release_source')}.")
    lines.append(f"- This download: {new}")
    lines.append("")
    lines.append(
        "Our species keys are ids in one Catalogue of Life release. A new release can give "
        "many species new keys, merge some and split others. So before going on, these must be "
        "checked against the new release: the species key merges (step 5 and "
        "species_key_merge_manual.csv), the BCSEE matches and the hand-checked BCSEE keys "
        "(bcsee_gbif_overrides.csv, bcsee_extra_keys.csv), and the dataset links "
        "(dataset_species_links.parquet, made on the Mac). The run stopped before building "
        "anything, so nothing has changed yet.")
    lines.append("")
    lines.append(f"When you are ready to go on with release {new}, use the line at the top "
                 f"of this report: it gives --accept-col-release {new}.")
    lines.append("")


def section_steps(run, lines):
    lines.append("## Steps")
    lines.append("")
    lines.append("| Step | What | Result | Time | Key numbers |")
    lines.append("|---|---|---|---|---|")
    for step in STEPS:
        state = run.info.get("steps", {}).get(step.name, {})
        status = state.get("status", "not run")
        if status == "skipped":
            result = f"skipped: {state.get('reason', '')}"
        elif status == "passed":
            result = "passed"
        elif status == "failed":
            result = "**failed**"
        elif status == "stopped":
            result = "**stopped**"
        elif status == "running":
            result = "running"
        else:
            result = "not run"
        lines.append(f"| {step.number} | {md_cell(step.title)} | {md_cell(result)} | "
                     f"{duration_text(state.get('seconds'))} | "
                     f"{md_cell(key_numbers(run, step) if status in ('passed', 'failed', 'stopped') else '')} |")
    lines.append("")
    lines.append("Each step's full output is in logs/, and steps/ holds a .done file for each "
                 "step that ended well, with its command.")
    lines.append("")
    for item in run.info.get("copied", []):
        lines.append(f"- Copied from the previous run: {item}.")
    if step_passed(run, "bcsee_pull"):
        lines.append("- Nothing was copied from the old data folder for the BCSEE steps: steps "
                     "8 and 9 run with --refresh, and step 10 looks up the names it has not "
                     "saved.")
    if run.info.get("copied") or step_passed(run, "bcsee_pull"):
        lines.append("")
    stop = run.info.get("stop") or {}
    if run.info.get("status") == "failed" and stop.get("step"):
        step = STEP_BY_NAME[stop["step"]]
        lines.append(f"### What failed: step {step.number}, {step.title}")
        lines.append("")
        lines.append(stop.get("reason", ""))
        lines.append("")
        if step.services:
            names = list(step.services)
            if step.name == "gbif_tables" and boundary_failed(run):
                names = [BCGW]
                lines.append(f"The log stops while fetching BC's boundary: {BCGW} did not answer.")
            else:
                lines.append("This step uses these outside services, so one of them may have "
                             "failed: " + "; ".join(names) + ".")
            lines.append("")
        lines.append(f"The last {LOG_TAIL_LINES} lines of {run.log_path(step)}:")
        lines.append("")
        lines.append("```")
        lines.extend(tail(run, step))
        lines.append("```")
        lines.append("")


def section_download_checks(run, lines):
    lines.append("## Download checks")
    lines.append("")
    path = run.dir / "download_check.json"
    if not path.exists():
        lines.append("Not done yet.")
        lines.append("")
        return
    c = read_json(path)
    p = c.get("previous") or {}
    sizes, psizes = c.get("sizes") or {}, p.get("sizes") or {}
    if c.get("size_ok") is True:
        lines.append(f"- The zip is complete: {c['zip_size']:,} bytes, the size GBIF reported.")
    elif c.get("size_ok") is False:
        lines.append(f"- **The zip is not complete**: {c['zip_size']:,} bytes, but GBIF reported "
                     f"{c['size_bytes']:,}.")
    else:
        lines.append("- The zip's size could not be checked: GBIF's size is not recorded.")
    if sizes:
        lines.append("- The zip's file list reads.")
    lines.append("")
    lines.append(f"| | Previous run ({p.get('key') or 'none'}) | This run ({c.get('key')}) |")
    lines.append("|---|---|---|")
    lines.append(f"| Records | {number_text(p.get('total_records'))} | "
                 f"{number_text(c.get('total_records'))} |")
    lines.append(f"| Datasets | {number_text(p.get('number_datasets'))} | "
                 f"{number_text(c.get('number_datasets'))} |")
    lines.append(f"| dataset/*.xml files | {number_text(p.get('n_dataset_xml'))} | "
                 f"{number_text(c.get('n_dataset_xml'))} |")
    lines.append(f"| Zip (compressed) | {size_text(p.get('zip_size'))} | "
                 f"{size_text(c.get('zip_size'))} |")
    for name in ("occurrence.txt", "verbatim.txt", "multimedia.txt"):
        lines.append(f"| {name} (unpacked) | {size_text(psizes.get(name))} | "
                     f"{size_text(sizes.get(name))} |")
    lines.append("")
    before, after = p.get("total_records"), c.get("total_records")
    if before and after is not None:
        change = 100.0 * (after - before) / before
        if c.get("review"):
            lines.append(f"- **The record count fell by {abs(change):.2f}%** ({before:,} to "
                         f"{after:,}), more than {RECORDS_FALL_SHARE:.0%}. See \"To review\".")
        else:
            lines.append(f"- The record count changed by {change:+.2f}% ({before:,} to {after:,}).")
    if p.get("zip_size") and c.get("zip_size") and c["zip_size"] < p["zip_size"]:
        occ_before, occ_now = psizes.get("occurrence.txt"), sizes.get("occurrence.txt")
        grew = occ_before and occ_now and occ_now >= occ_before
        lines.append("- The zip is smaller than last time. A smaller zip alone is not a problem: "
                     "GBIF may compress better. Look at the records and occurrence.txt instead"
                     + (". Here occurrence.txt grew, so the smaller zip is not a sign of "
                        "missing records." if grew else "."))
    for note in c.get("notes", []):
        lines.append(f"- {note}")
    kept = run.info.get("record_check") or {}
    if kept:
        if kept.get("previous"):
            lines.append(f"- Records kept in bc_occurrence (after step 4): "
                         f"{number_text(kept.get('previous'))} in the previous run, "
                         f"{number_text(kept.get('now'))} now ({kept.get('change_pct', 0):+.2f}%)"
                         + ("; the fall was accepted with --accept-record-drop."
                            if kept.get("status") == "accepted" else "."))
        else:
            lines.append(f"- Records kept in bc_occurrence (after step 4): "
                         f"{number_text(kept.get('now'))}; not compared ("
                         f"{kept.get('previous_source')}).")
    new, old = c.get("col_release"), c.get("previous_col_release")
    source = (run.info.get("previous_download") or {}).get("col_release_source")
    if new:
        if old == new:
            lines.append(f"- Catalogue of Life release: {new}, the same as the previous run.")
        else:
            lines.append(f"- Catalogue of Life release: **{new}; the previous run used "
                         f"{old if old else 'a release that is not known'}**.")
        if old and source:
            lines.append(f"- Where the previous release comes from: {source}.")
    lines.append("")


def section_compare(run, lines):
    lines.append("## Compared with the previous run")
    lines.append("")
    previous = run.info.get("previous") or {}
    if previous.get("path"):
        lines.append(f"Previous run: {previous['path']} ({previous.get('kind')}"
                     f"{', the flat October 2026 files' if previous.get('kind') == 'flat' else ''}).")
    else:
        lines.append("No previous run was given (--no-previous), so nothing is compared.")
    lines.append("")
    path = run.dir / "compare.json"
    if not path.exists():
        lines.append("Not done yet (step 13).")
        lines.append("")
        return
    c = read_json(path)
    counts = c.get("counts", {})
    if "cards_before" in c:
        lines.append(f"- Species with a card: {c['cards_before']:,} before, {c['cards_now']:,} "
                     f"now; {counts.get('species_gone', 0):,} gone, "
                     f"{counts.get('species_new', 0):,} new.")
        lines.append(f"- Species that lost their image: {counts.get('species_lost_image', 0):,}.")
    if "datasets_left" in counts:
        lines.append(f"- Datasets that left: {counts['datasets_left']:,}; datasets whose records "
                     f"fell by more than 10% and 1,000 records: {counts['datasets_fell']:,}.")
    if "bcsee_joined_now" in c:
        before = c.get("bcsee_joined_before")
        lines.append(f"- BCSEE entries joined to a GBIF species: {c['bcsee_joined_now']:,} now"
                     + (f", {before:,} before." if before is not None else "."))
    for note in c.get("notes", []):
        lines.append(f"- {note}")
    lines.append("")


def section_within_run(run, lines):
    lines.append("## Within this run")
    lines.append("")
    path = run.dir / "compare.json"
    if not path.exists():
        lines.append("Not done yet (step 13).")
        lines.append("")
        return
    c = read_json(path)
    year = c.get("year")
    count = c.get("counts", {}).get("species_year_fell", 0)
    lines.append(f"This compares this run's own records in the two latest complete years, "
                 f"{year - 1} and {year}, not this run with the previous one.")
    lines.append("")
    lines.append(f"- Species whose records fell by more than 50% and 1,000 records from "
                 f"{year - 1} to {year}: {count:,}.")
    lines.append("")


def section_review(run, lines, review):
    lines.append("## To review")
    lines.append("")
    lines.append("Each list's CSV is in to_review/. An empty list is written as \"none\".")
    lines.append("")
    changed = run.info.get("col_release_changed")
    if changed and changed.get("accepted", True) is not False:
        lines.append(f"- **The Catalogue of Life release changed** ({changed.get('old')} to "
                     f"{changed.get('new')}). Check the species key merges, the BCSEE matches, "
                     f"the hand-checked BCSEE keys and the dataset links (made on the Mac) "
                     f"against the new release.")
    for item, count, note in review:
        if count is None:
            lines.append(f"- {item.title}: {note}.")
        elif count == 0:
            lines.append(f"- {item.title}: none.")
        else:
            lines.append(f"- {item.title}: **{count:,}**, in to_review/{item.name}.csv. "
                         f"{item.action}")
    compare = read_json(run.dir / "compare.json") if (run.dir / "compare.json").exists() else None
    for name, title, action in COMPARE_LISTS:
        if compare is None:
            lines.append(f"- {title}: not checked (step 13 compare has not ended well).")
        elif name not in compare.get("counts", {}):
            lines.append(f"- {title}: not compared (the previous run's file is missing).")
        elif compare["counts"][name] == 0:
            lines.append(f"- {title}: none.")
        else:
            lines.append(f"- {title}: **{compare['counts'][name]:,}**, in to_review/{name}.csv. "
                         f"{action}")
    lines.append("")


def section_problems(run, lines):
    lines.append("## Problems met")
    lines.append("")
    found = False
    services = []
    lookup_release = re.search(r"= ChecklistBank dataset (\d+)",
                               run.log_text(STEP_BY_NAME["duplicate_lookup"]))
    if lookup_release and run.release and int(lookup_release.group(1)) != int(run.release):
        found = True
        lines.append(f"- Step 4b looked keys up in Catalogue of Life release "
                     f"{lookup_release.group(1)} (the one GBIF uses today), but the download used "
                     f"{run.release}. Keys missing from {lookup_release.group(1)} are marked "
                     f"\"not in this Catalogue of Life release\" and kept apart.")
    for step in STEPS:
        lines_found = warning_lines(run, step)
        for pattern, service in SERVICE_PATTERNS:
            if re.search(pattern, run.log_text(step)):
                services.append(f"step {step.number} {step.name}: {service}")
        if not lines_found:
            continue
        found = True
        lines.append(f"- Step {step.number} {step.name} ({len(lines_found)} line(s)):")
        for line in lines_found[:WARNING_LINES_PER_STEP]:
            lines.append(f"    - `{line[:300]}`")
        if len(lines_found) > WARNING_LINES_PER_STEP:
            lines.append(f"    - and {len(lines_found) - WARNING_LINES_PER_STEP} more, in "
                         f"{run.log_path(step)}")
    stop = run.info.get("stop") or {}
    if run.info.get("status") == "failed" and stop.get("step"):
        step = STEP_BY_NAME[stop["step"]]
        if step.name == "gbif_tables" and boundary_failed(run):
            services.append(f"step {step.number} {step.name}: {BCGW}")
        elif step.services:
            services.append(f"step {step.number} {step.name} failed; it uses "
                            + "; ".join(step.services))
    if services:
        found = True
        lines.append("- Outside services that did not answer or may have failed:")
        for service in services:
            lines.append(f"    - {service}")
    if not found:
        lines.append("None.")
    lines.append("")


def section_site_files(run, lines):
    lines.append("## Site files")
    lines.append("")
    folder = run.dir / "site_files"
    if not (folder / "MANIFEST.txt").exists():
        lines.append("Not gathered yet (step 14).")
        lines.append("")
        return
    lines.append(f"Every file the website needs from this run is in {folder}, listed with its "
                 f"size, sha256 and the step that made it in MANIFEST.txt:")
    lines.append("")
    for name, _, maker in SITE_FILES:
        lines.append(f"- {name} ({size_text(os.path.getsize(folder / name))}, step "
                     f"{STEP_BY_NAME[maker].number} {maker})")
    lines.append("")
    lines.append("How to copy them to your laptop: section 3.8 of Part 1 of the monthly update "
                 "guide, monthly-update/1-lab-server-gbif-bcsee.md (two scp copies through "
                 "files.zoology.ubc.ca, then a check against MANIFEST.txt). Copy the whole "
                 f"folder {folder}.")
    lines.append("")
    lines.append("Then, on the Mac, do not copy them into backend/data/api by hand: run "
                 "pipeline/monthly_dataset_links.py --site-files <the copied folder> (Part 2 of "
                 "monthly-update/2-laptop-dataset-links.md). It rebuilds the dataset links "
                 "against these species cards, checks the API would start, compares with the "
                 "current files, and installs them (with a backup) only when given --install.")
    lines.append("")
    lines.append("- The four CSV files are committed from the Mac after the install (Part 2).")
    lines.append("- The website's other data files (" + ", ".join(SITE_FILES_FROM_ELSEWHERE)
                 + ") come from other steps and are not in this folder.")
    lines.append("- Deploy with deploy/deploy.sh --with-data (deploy/README.md) only after Part 2.")
    lines.append("")
    lines.append(f"**{NEXT_AFTER_PART_1}**")
    lines.append("")


def write_report(run):
    """Write RUN/report.md from what is known now."""
    if run.dry_run:
        return
    review = rebuild_review_lists(run)
    lines = ["# Monthly GBIF and BCSEE update", ""]
    section_summary(run, lines)
    section_col_stop(run, lines)
    section_record_stop(run, lines)
    section_steps(run, lines)
    section_download_checks(run, lines)
    section_compare(run, lines)
    section_within_run(run, lines)
    section_review(run, lines, review)
    section_problems(run, lines)
    section_site_files(run, lines)
    text = run.redact(shown("\n".join(lines) + "\n"))
    tmp = run.dir / "report.md.partial"
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(run.dir / "report.md"))


# ---------------------------------------------------------------------------
# Setting up and running


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Run the monthly GBIF and BCSEE update on mank03 from start to end and "
        "write a report (RUN/report.md). Steps: " + "; ".join(
            f"{s.number} {s.name}" for s in STEPS) + ".")
    start = parser.add_argument_group("how to start (pick at most one; default: a new download)")
    start.add_argument("--key", help="Pick up an existing GBIF download by its key (no login).")
    start.add_argument("--zip", help="Use a zip already downloaded; its KEY.download.json must "
                       "sit next to it. Skips step 1.")
    start.add_argument("--credentials", default="~/.gbif_credentials",
                       help="File with the GBIF login (USER=, PASSWORD=, EMAIL=), readable by "
                       "its owner only (chmod 600). Used only for a new download, and only when "
                       "GBIF_USER, GBIF_PWD and GBIF_EMAIL are not all set (default "
                       "~/.gbif_credentials).")
    parser.add_argument("--data-root", default=None,
                        help="The data folder (default ~/bcbn/data). The run goes in "
                        "DATA_ROOT/monthly/YYYY-MM-DD.")
    resume = parser.add_argument_group("going on with an existing run")
    resume.add_argument("--run-dir", help="An existing run folder to go on with.")
    resume.add_argument("--from-step", type=int,
                        help="With --run-dir: start again at this step (1 to 14). Default: the "
                        "first step without a .done file.")
    prev = parser.add_argument_group("the previous run, to compare with")
    prev.add_argument("--previous-run", help="Its folder (default: the newest folder in "
                      "DATA_ROOT/monthly/ whose report says it ended well).")
    prev.add_argument("--previous-flat", metavar="DATA_ROOT",
                      help="For the first run: compare with the October 2026 files kept flat "
                      "in this folder (gbif_dwca/, gbif_tables/, bcsee_*.parquet, col/).")
    prev.add_argument("--no-previous", action="store_true",
                      help="Compare with nothing (and skip the Catalogue of Life release check).")
    col = parser.add_argument_group("the Catalogue of Life release")
    col.add_argument("--accept-col-release", type=int, metavar="RELEASE",
                     help="Go on although the download uses another release than the previous "
                     "run; give the new release number.")
    parser.add_argument("--accept-record-drop", action="store_true", default=None,
                        help="Go on although bc_occurrence holds more than 10%% fewer records "
                        "than the previous run's.")
    col.add_argument("--col-release", type=int, metavar="RELEASE",
                     help="Only for a download whose KEY.download.json does not record its "
                     "release.")
    duck = parser.add_argument_group("DuckDB, for the steps that use it (the machine is shared)")
    duck.add_argument("--memory-limit", default=None, help="Default 8GB.")
    duck.add_argument("--threads", type=int, default=None, help="Default 4.")
    duck.add_argument("--temp-dir", default=None,
                      help="Where DuckDB spills and step 4 (build_dwca_tables.py) unpacks the "
                      "zip (default RUN/tmp).")
    parser.add_argument("--min-free-gb", type=float, default=None,
                        help="Free space needed in the temp folder before building the record "
                        "tables (default 80).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the run folder and every command, in order; run nothing and "
                        "write nothing.")
    args = parser.parse_args(argv)
    # The options as given, to repeat them in a message (no_previous_message).
    args.given = list(sys.argv[1:] if argv is None else argv)
    if args.key and args.zip:
        parser.error("give --key or --zip, not both")
    chosen = [bool(args.previous_run), bool(args.previous_flat), args.no_previous]
    if sum(chosen) > 1:
        parser.error("give only one of --previous-run, --previous-flat and --no-previous")
    if args.from_step is not None and not args.run_dir:
        parser.error("--from-step needs --run-dir")
    if args.from_step is not None and args.from_step not in STEP_BY_NUMBER:
        parser.error(f"--from-step must be 1 to {len(STEPS)}")
    if args.run_dir and (args.key or args.zip or args.previous_run or args.previous_flat
                         or args.no_previous or args.data_root):
        parser.error("--run-dir goes on with the run's own download, data folder and previous "
                     "run; don't give --key, --zip, --data-root or a previous run with it")
    return args


def options_from(args, stored=None):
    stored = dict(stored or {})
    defaults = {"memory_limit": "8GB", "threads": 4, "temp_dir": None, "min_free_gb": 80.0,
                "col_release": None, "accept_col_release": None,
                "accept_record_drop": None}
    for name, default in defaults.items():
        value = getattr(args, name, None)
        if value is not None:
            stored[name] = value
        stored.setdefault(name, default)
    if stored["temp_dir"]:
        stored["temp_dir"] = str(Path(os.path.expanduser(stored["temp_dir"])).resolve())
    return stored


def choose_previous(args, data_root, run_dir):
    if args.no_previous:
        return {"kind": "none", "path": None, "how": "--no-previous"}
    if args.previous_flat:
        path = Path(os.path.expanduser(args.previous_flat)).resolve()
        return {"kind": "flat", "path": str(path), "how": "--previous-flat"}
    if args.previous_run:
        path = Path(os.path.expanduser(args.previous_run)).resolve()
        return {"kind": "monthly", "path": str(path), "how": "--previous-run",
                "ended_well": ended_well(path)}
    found = find_previous_run(data_root, exclude=run_dir)
    if found:
        return {"kind": "monthly", "path": str(found),
                "how": "the newest run in monthly/ whose report says it ended well"}
    return None


def option_text(token):
    """Return one word of a command line as people paste it: a path written
    with ~ (shell_path), anything else quoted only where needed."""
    name, sep, value = token.partition("=")
    if sep and name.startswith("--"):
        return f"{name}={option_text(value)}"
    if token.startswith("/"):
        return shell_path(token)
    return shlex.quote(token)


def dry_run_line(args, extra):
    """Return the ready-to-paste dry run with the options given this time
    (but --dry-run) and the extra ones."""
    given = [option_text(t) for t in (getattr(args, "given", None) or []) if t != "--dry-run"]
    script = SCRIPT_PATH.relative_to(BACKEND_DIR)
    return (f"cd {shell_path(BACKEND_DIR)} && python {script} "
            + " ".join(given + list(extra) + ["--dry-run"]))


def no_previous_message(args, data_root):
    """The message when no previous run is found: the three choices, each
    with its dry run ready to paste."""
    lines = [
        f"No previous run found: no folder in {data_root / 'monthly'} has a report that says it "
        f"ended well. Choose one of these:",
        "  1. Normally: give last month's run folder with --previous-run <folder>. It may belong "
        "to another person; you must be able to read it. Replace <previous run folder>, "
        "together with the angle brackets, with that folder's full path, and paste:",
        "       " + dry_run_line(args, ["--previous-run", "<previous run folder>"]),
        f"  2. Only for the very first run, on the old October 2026 layout: "
        f"--previous-flat {data_root}. Paste:",
        "       " + dry_run_line(args, ["--previous-flat", shell_path(data_root)]),
        "  3. --no-previous runs without the comparison with last month and without the "
        "Catalogue of Life check. Not recommended. Paste:",
        "       " + dry_run_line(args, ["--no-previous"]),
        "Each line is a dry run: it runs nothing. When its plan looks right, start the real run "
        "with the same options (section 3.4 of monthly-update/1-lab-server-gbif-bcsee.md).",
    ]
    return shown("\n".join(lines))


def new_run(args):
    """Set up a new run's info (nothing is written yet)."""
    data_root = Path(os.path.expanduser(args.data_root or "~/bcbn/data")).resolve()
    run_dir = new_run_dir(data_root)
    info = {"started": now_text(), "data_root": str(data_root), "status": "running",
            "options": options_from(args), "steps": {}}
    if args.zip:
        zip_path = Path(os.path.expanduser(args.zip)).resolve()
        info.update(mode="zip", zip=str(zip_path), key=key_from_zip(zip_path))
    elif args.key:
        info.update(mode="key", key=args.key.strip())
    else:
        info.update(mode="new", key=None)

    previous = choose_previous(args, data_root, run_dir)
    if previous is None:
        raise SystemExit(no_previous_message(args, data_root))
    if previous.get("path") and not Path(previous["path"]).is_dir():
        raise SystemExit(f"The previous run's folder does not exist: {previous['path']}")
    info["previous"] = previous
    info["previous_download"] = previous_download(previous) if previous.get("path") else {}
    return Run(run_dir, info, dry_run=args.dry_run)


def existing_run(args):
    run_dir = Path(os.path.expanduser(args.run_dir)).resolve()
    info_path = run_dir / "run_info.json"
    if not info_path.exists():
        raise SystemExit(f"{info_path} not found: is {run_dir} a run folder made by this script?")
    info = read_json(info_path)
    info["options"] = options_from(args, info.get("options"))
    return Run(run_dir, info, dry_run=args.dry_run)


def check_start(run, args):
    """Stop early, with a clear message, if the run cannot start."""
    mode = run.info["mode"]
    if mode == "zip":
        zip_path = run.zip_path
        if not zip_path.exists():
            raise SystemExit(f"The zip does not exist: {zip_path}")
        if not run.key or not re.match(r"^\d{7}-\d{15}$", run.key):
            raise SystemExit(f"{zip_path.name} is not named like a GBIF download "
                             f"(KEY.zip, for example 0006179-261214114630708.zip).")
        json_path = zip_path.with_name(f"{run.key}.download.json")
        if not json_path.exists():
            raise SystemExit(f"{json_path.name} must sit next to the zip: {json_path} not found.")


def start_step(run, args):
    if args.from_step:
        return args.from_step
    for step in STEPS:
        if not run.done_path(step).exists():
            return step.number
    return None


def needs_login(run, first):
    return run.info["mode"] == "new" and not run.key and first <= 1


def print_plan(run, first):
    """--dry-run: print the folder and every command, with real paths."""
    say = run.say
    say("Dry run: nothing is run and nothing is written.")
    say("")
    say(f"Run folder:   {run.dir}" + ("" if run.dir.exists() else " (would be made)"))
    say(f"Data folder:  {run.data_root}")
    mode = run.info["mode"]
    say("Download:     " + {"new": "a new GBIF download (needs the GBIF login)",
                            "key": f"pick up download {run.key}",
                            "zip": f"the zip {run.zip_path}"}[mode])
    if run.info.get("login_source"):
        say(f"GBIF login:   user {run.info.get('login_user')}, from {run.info['login_source']}")
    previous = run.info.get("previous") or {}
    say(f"Previous run: {previous.get('path') or 'none'} ({previous.get('kind')}, "
        f"{previous.get('how')})")
    pd = run.info.get("previous_download") or {}
    if pd.get("key"):
        say(f"              download {pd.get('key')}, {number_text(pd.get('total_records'))} "
            f"records")
    say(f"              Catalogue of Life release {pd.get('col_release') or 'not known'}"
        + (f", from {pd.get('col_release_source')}" if pd.get("col_release") else ""))
    if mode != "new" and run.key:
        json_path = (run.zip_path or run.dwca_dir / f"{run.key}.zip").with_name(
            f"{run.key}.download.json")
        if json_path.exists() and not run.release:
            new = release_key(read_json(json_path).get("col_release"))
            if new:
                run.info["col_release"] = new
                say(f"This download's Catalogue of Life release: {new} (from {json_path.name})")
                if pd.get("col_release") and pd["col_release"] != new:
                    accepted = run.info["options"].get("accept_col_release")
                    say("  It differs from the previous run's: the real run would stop at step 2"
                        + (" (unless --accept-col-release " + str(new) + ")"
                           if accepted != new else ", but it was accepted") + ".")
    o = run.info["options"]
    say(f"DuckDB:       --memory-limit {o['memory_limit']} --threads {o['threads']} "
        f"--temp-dir {run.tmp_dir}")
    say("")
    say(f"Steps, in order, from step {first} (each step script runs from {BACKEND_DIR}):")
    for step in STEPS:
        if step.number < first:
            continue
        say("")
        say(f"{step.number:>2} {step.name}: {step.title}")
        say(f"   log: {run.log_path(step)}")
        if step.name == "download" and mode == "zip":
            say("   skipped: the zip was given with --zip")
            continue
        if step.name == "download_checks":
            say(f"   reads {run.zip_path or run.dwca_dir / '<KEY>.zip'} and its .download.json; "
                f"checks the size, the file list, the counts against the previous run and the "
                f"Catalogue of Life release; writes {run.dir / 'download_check.json'}")
            continue
        if step.name == "col_names":
            names = run.col_names_path()
            if run.release and names.exists() and (names.parent / "col_release.json").exists():
                say(f"   skipped: {names} is already there (reused)")
                continue
            if run.release:
                say(f"   runs because {names} is not there yet:")
            else:
                say("   runs only if the release's names are not in "
                    f"{run.col_dir}/RELEASE/ yet:")
        if step.name == "gbif_tables":
            say(f"   first checks that {run.tmp_dir} has at least {o['min_free_gb']:g} GB free")
            say(f"   then, before step 5, compares the records kept with the previous run's and "
                f"stops if they fell by more than {RECORDS_KEPT_FALL_SHARE:.0%}"
                + (" (a fall is accepted: --accept-record-drop)" if o.get("accept_record_drop")
                   else ", unless --accept-record-drop"))
        if step.name == "duplicate_lookup":
            source = previous_files(previous).get("lookup_cache")
            target = run.tables / "duplicate_species_lookup_cache.jsonl"
            if source and Path(source).exists() and not target.exists():
                say(f"   first copies {source} into {run.tables} (saved answers)")
        if step.name == "key_merge":
            source = previous_files(previous).get("key_merge")
            target = run.tables / "species_key_merge.csv"
            if source and Path(source).exists() and not target.exists():
                say(f"   first copies {source} into {run.tables} (only to print what changed)")
        if step.name == "compare":
            say(f"   compares with {previous.get('path') or 'nothing'}; writes "
                f"{run.dir / 'compare.json'} and {run.dir / 'to_review'}/*.csv")
            continue
        if step.name == "site_files":
            say(f"   copies into {run.dir / 'site_files'} (with MANIFEST.txt):")
            for name, source, _ in SITE_FILES:
                say(f"     {run.dir / source} -> {name}")
            continue
        say("   " + command_text(run.command(step)))
    say("")
    say(f"Report: {run.dir / 'report.md'} (written after every step)")
    if needs_login(run, first):
        say("Step 1 gets the GBIF login through the environment only.")


def run_steps(run, first):
    """Run the steps from `first` on. Returns the exit status."""
    records_checked = False
    for step in STEPS:
        if step.number < first:
            continue
        run.info["current_step"] = step.number
        run.mark(step, "running", started=now_text())
        write_report(run)
        run.say("")
        run.say(f"=== Step {step.number} {step.name}: {step.title}  ({now_text()})")
        started = time.time()
        try:
            if step.number > RECORD_CHECK_AFTER and not records_checked:
                records_checked = True
                check_records_kept(run)
            result = STEP_ACTIONS[step.name](run, step) or {}
        except RunStopped as stop:
            seconds = time.time() - started
            run.mark(step, "stopped", seconds=seconds, reason=str(stop))
            changed = run.info.get("col_release_changed") or {}
            run.info["status"] = "stopped"
            run.info["ended"] = now_text()
            extra = stop.extra
            if extra is None:
                extra = ["--accept-col-release", str(changed.get("new"))]
            run.info["stop"] = {
                "step": step.name, "step_number": step.number, "reason": str(stop),
                "resume": run.resume(step, extra)[0], "extra": extra, "kind": stop.kind}
            run.save()
            write_report(run)
            run.say(f"STOPPED: {stop}")
            run.say(f"Report: {run.dir / 'report.md'}")
            for line in stop_resume_text(run):
                run.say(line)
            return EXIT_STOPPED
        except (StepFailed, Exception) as error:
            seconds = time.time() - started
            reason = str(error) if isinstance(error, StepFailed) else \
                f"{type(error).__name__}: {error}"
            run.mark(step, "failed", seconds=seconds, reason=reason)
            run.info["status"] = "failed"
            run.info["ended"] = now_text()
            run.info["stop"] = {"step": step.name, "step_number": step.number,
                                "reason": reason, "resume": run.resume(step)[0], "extra": []}
            run.save()
            write_report(run)
            run.say(f"FAILED at step {step.number} {step.name}: {reason}")
            run.say(f"Report: {run.dir / 'report.md'}")
            for line in stop_resume_text(run):
                run.say(line)
            return EXIT_STEP_FAILED
        seconds = time.time() - started
        if result.get("skipped"):
            log = InternalLog(run, step)
            log(f"skipped: {result['skipped']}")
            log.close(0)
            run.mark(step, "skipped", seconds=seconds, reason=result["skipped"])
            run.write_done(step, seconds, skipped=result["skipped"])
        else:
            run.mark(step, "passed", seconds=seconds, key_numbers=result.get("key_numbers"),
                     command=result.get("command"))
            run.write_done(step, seconds, command=result.get("command"))
            run.say(f"passed in {duration_text(seconds)}")
        write_report(run)

    run.info["status"] = "ended well"
    run.info["ended"] = now_text()
    run.info.pop("stop", None)
    run.save()
    tmp = run.dir / "tmp"
    if tmp.is_dir():
        shutil.rmtree(str(tmp))
    write_report(run)
    run.say("")
    run.say(f"Ended well. Report: {run.dir / 'report.md'}")
    run.say(NEXT_AFTER_PART_1)
    return EXIT_ENDED_WELL


def main(argv=None):
    args = parse_args(argv)
    if args.run_dir:
        run = existing_run(args)
    else:
        run = new_run(args)
        check_start(run, args)

    first = start_step(run, args)
    if first is None:
        run.say(f"Every step of {run.dir} has ended well already; nothing to do. To run steps "
                f"again, give --from-step.")
        return EXIT_ENDED_WELL
    missing = [s for s in STEPS if s.number < first and not run.done_path(s).exists()]
    if missing:
        raise SystemExit(
            f"Cannot start at step {first}: these earlier steps have no .done file in "
            f"{run.dir / 'steps'}: " + ", ".join(s.label for s in missing)
            + f". Start at step {missing[0].number} instead.")

    if needs_login(run, first):
        try:
            run.credentials, source = load_credentials(args.credentials)
        except CredentialsError as error:
            if not args.dry_run:
                raise SystemExit(f"GBIF login: {error}")
            run.say(f"GBIF login problem (the real run would stop here): {error}")
        else:
            run.redact = Redactor([run.credentials["password"], run.credentials["email"]])
            run.info["login_source"] = source
            run.info["login_user"] = run.credentials["user"]

    if args.dry_run:
        print_plan(run, first)
        return EXIT_ENDED_WELL

    for folder in ("steps", "logs", "to_review"):
        (run.dir / folder).mkdir(parents=True, exist_ok=True)
    for step in STEPS:
        if step.number >= first and run.done_path(step).exists():
            run.done_path(step).unlink()
    run.info["status"] = "running"
    run.info.pop("ended", None)
    run.info.pop("stop", None)
    run.save()
    run.say(f"Run folder: {run.dir}")
    options = run.info["options"]
    DUCKDB_SETTINGS.update(memory_limit=options["memory_limit"], threads=int(options["threads"]),
                           temp_directory=str(run.tmp_dir))
    return run_steps(run, first)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as stop:
        # A message to a person: paths under the home folder written with ~.
        if isinstance(stop.code, str):
            sys.exit(shown(stop.code))
        raise
