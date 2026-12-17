"""
What it does: Part 2 of the monthly update, on the laptop. Takes the site
  files the lab server made (RUN/site_files of
  pipeline/monthly_gbif_bcsee.py, copied to the laptop), rebuilds the
  links between datasets and species against this month's species cards,
  assembles a complete new backend/data/api in its run folder, checks the
  API would start on it, compares it with the current one, and writes a
  report. With --install, and only then, it puts the new files in place.
When to run: Every month, after Part 1 has ended well and its site files
  are on the laptop (monthly-update/1-lab-server-gbif-bcsee.md, 3.8). It replaces running
  Lunaris L11a and L11c, the DataONE link step D10 and
  build_api_datasets.py by hand, and copying the files into data/api.
Where it runs: the Mac (the laptop), with the repository's .venv.
Input:
  - --site-files FOLDER (required for a new run): the site_files folder of
    a Part 1 run, with MANIFEST.txt (name, size, sha256 of each file).
  - The Lunaris and DataONE dataset tables, which do not change monthly:
    data/lunaris_export/lunaris_datasets.parquet (L9),
    data/dataone/export/dataone_datasets.parquet and
    dataone_lunaris_copies.parquet (D9), and the DataONE versions file
    (D2), read by build_api_datasets.py. The versions file is in the
    harvest folder, so its path comes from dataone/dataone_settings.py
    (VERSIONS, built from HARVEST_NAME), as in the DataONE scripts.
  - pipeline/lunaris/dataset_species_names_manual.csv: the hand-checked
    name list (in git). The run uses a copy of it, in RUN/inputs/.
  - The current backend/data/api: the files the API needs that do not
    change monthly (dataset_source_checks.parquet and the three reserve
    files) are copied from it; and it is what the new files are compared
    with.
  - frontend/public/data/bc_hex_r4 to r7.csv.gz: compared with the new
    ones.
Output: all in RUN = backend/data/monthly_links/YYYY-MM-DD (or _2, _3,
  ...; ignored by git, like all of data/), until --install.
  - report.md: what happened, the checks, the comparison, what to review
    and what to do next. Written after every step, so a stopped run has
    one too.
  - to_review/*.csv: one CSV per list in "To review" that is not empty.
  - api_candidate/: a complete backend/data/api, ready to install.
  - lunaris/, dataone/, api_build/: the step scripts' own outputs.
  - steps/NN_name.done, logs/NN_name.log, run_info.json and the step
    results (site_check.json, hand_list_check.json, api_check.json,
    compare.json, install.json).
  With --install only: backend/data/api moves to
  backend/data/api_backup_YYYY-MM-DD, api_candidate is copied to
  backend/data/api, and the four bc_hex_r*.csv.gz go into
  frontend/public/data/ (the current ones are kept in the backup folder).
Rules:
  1. Every step script gets this month's species cards and BC statuses
     from the site files, never the ones in backend/data/api (last
     month's), which are their defaults.
  2. Writes nothing outside RUN unless --install is given. --dry-run
     prints the folder and every command, and runs and writes nothing.
  3. Stops at step 1 if a file in MANIFEST.txt is missing or has another
     size or sha256, or one of the 8 site files is missing.
  4. Stops at step 2 if a confirmed row of the hand-checked list names a
     species key with no card this month, or another name than the card's
     (match_dataset_species.py would stop on them too); every such row is
     listed with the cards that may replace its key.
  5. Step 6 runs the API's own start-up checks (api/db.py open_data and
     the start-up preparations of api/main.py) on RUN/api_candidate; if
     they fail, step 7 still runs, so the report shows what changed, and
     the run ends as failed.
  6. --install refuses unless steps 1 to 7 ended well, the API check
     passed, backend/data/api is unchanged since step 7, and
     backend/data/api_backup_YYYY-MM-DD does not exist yet.
  7. L11b (check_dataset_species_names.py) asks GBIF's API and writes a
     person's name into the list, so it runs only with --with-name-check
     NAME, inside step 2, on the run's copy of the list.
Details: "Part 2. Dataset links on your laptop" in monthly-update/2-laptop-dataset-links.md.

The steps (the numbers used by --from-step and in steps/ and logs/):
   1 site_files     this script: the site files against MANIFEST.txt
   2 lunaris_match  match_dataset_species.py on the Lunaris datasets (L11a);
                    with --with-name-check: L11a, L11b, then L11a again
   3 lunaris_links  export_dataset_species_links.py (L11c)
   4 dataone_links  the same two scripts on the DataONE datasets (D10)
   5 api_datasets   build_api_datasets.py, into RUN/api_build
   6 api_candidate  this script: assemble RUN/api_candidate, run the API's
                    start-up checks on it
   7 compare        this script: compare with the current backend/data/api
   8 install        this script, only with --install

Run, from backend/:
    ../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17 --dry-run
    ../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17
    ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir data/monthly_links/2026-12-17 --install
    ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir data/monthly_links/2026-12-17 --from-step 2
"""

import argparse
import datetime as dt
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import monthly_gbif_bcsee as part1  # noqa: E402

# The DataONE settings: where the harvest folder is (HARVEST_NAME).
sys.path.append(str(HERE / "dataone"))
import dataone_settings  # noqa: E402

BACKEND_DIR = HERE.parent
REPO_DIR = BACKEND_DIR.parent
SCRIPT_PATH = Path(__file__).resolve()
# Where the step scripts are (lunaris/ and build_api_datasets.py). The
# tests point it at fake step scripts.
PIPELINE_DIR = HERE
# The folders this script reads and, with --install, writes. The tests
# point them at their own folders.
API_DIR = BACKEND_DIR / "data" / "api"
FRONTEND_DATA_DIR = REPO_DIR / "frontend" / "public" / "data"
RUNS_ROOT = BACKEND_DIR / "data" / "monthly_links"
MANUAL_LIST = HERE / "lunaris" / "dataset_species_names_manual.csv"
NAME_CHECK_CACHE = BACKEND_DIR / "data" / "lunaris_species_match" / "gbif_name_checks.json"
# The dataset tables, as the step scripts' defaults give them
# (lunaris_settings.EXPORT_DATASETS and dataone_settings.EXPORT);
# test_monthly_dataset_links.py checks they still agree. The DataONE
# versions file is taken from dataone_settings.VERSIONS itself, so a new
# harvest only needs HARVEST_NAME changed there.
LUNARIS_DATASETS = BACKEND_DIR / "data" / "lunaris_export" / "lunaris_datasets.parquet"
DATAONE_DATASETS = BACKEND_DIR / "data" / "dataone" / "export" / "dataone_datasets.parquet"
DATAONE_COPIES = BACKEND_DIR / "data" / "dataone" / "export" / "dataone_lunaris_copies.parquet"
DATAONE_VERSIONS = Path(dataone_settings.VERSIONS)

EXIT_ENDED_WELL = 0
EXIT_FAILED = 1
EXIT_NOT_STARTED = 2

ENDED_WELL_LINE = "**Result:** ended well."
LOG_TAIL_LINES = 30
NO_KEY_TABLE_ROWS = 20
WARNING_LINES_PER_STEP = 15
WARNING_PATTERN = re.compile(r"WARNING|NOTE|Traceback|\bERROR\b|Error\b|\bFAIL\b|refused|STOPPED")

# The 8 site files, as Part 1 names them in site_files/.
SITE_FILE_NAMES = [name for name, _, _ in part1.SITE_FILES]
# The site files that go into backend/data/api (the others are the four
# overview map files, for frontend/public/data/).
SITE_API_FILES = [name for name in SITE_FILE_NAMES if "/" not in name]
HEX_FILES = [name for name in SITE_FILE_NAMES if "/" in name]
# The files build_api_datasets.py writes (step 5).
BUILD_FILES = ["datasets.parquet", "dataset_species_links.parquet", "datasets_info.json"]


class Step(object):
    def __init__(self, number, name, title):
        self.number, self.name, self.title = number, name, title

    @property
    def label(self):
        return f"{self.number:02d}_{self.name}"


STEPS = [
    Step(1, "site_files", "Check the site files"),
    Step(2, "lunaris_match", "Lunaris: match names to species (L11a)"),
    Step(3, "lunaris_links", "Lunaris: write the links (L11c)"),
    Step(4, "dataone_links", "DataONE: match and write the links (D10)"),
    Step(5, "api_datasets", "Merge datasets and links (build_api_datasets.py)"),
    Step(6, "api_candidate", "Assemble the new data/api and check the API would start"),
    Step(7, "compare", "Compare with the current backend/data/api"),
    Step(8, "install", "Install (only with --install)"),
]
STEP_BY_NAME = {s.name: s for s in STEPS}
STEP_BY_NUMBER = {s.number: s for s in STEPS}
INSTALL = STEP_BY_NAME["install"]


class StepFailed(Exception):
    """A step ended badly. The message says why, in plain words."""


shown = part1.shown
RESUME_NOTE = part1.RESUME_NOTE
shell_path = part1.shell_path
read_json, write_json, write_csv, read_csv = part1.read_json, part1.write_json, part1.write_csv, part1.read_csv
sha256, now_text, duration_text, size_text = part1.sha256, part1.now_text, part1.duration_text, part1.size_text
command_text, sql_text, md_cell = part1.command_text, part1.sql_text, part1.md_cell


def number_text(value):
    return "not known" if value is None else f"{value:,}"


def query(sql):
    con = duckdb.connect()
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def parquet(path):
    return f"read_parquet({sql_text(path)})"


def api_modules():
    """Import the API's own modules (from backend/), only when needed."""
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    from api import db, reserves  # noqa: E402
    return db, reserves


def api_file_names():
    """Return (required, optional): the data files the API reads, from its
    own code (api/db.py and api/reserves.py), as deploy/deploy.sh does."""
    db, reserves = api_modules()
    required = list(db.REQUIRED_COLUMNS) + [db.DOWNLOAD_INFO_FILE, db.DATASETS_INFO_FILE]
    optional = [reserves.OUTLINES_FILE, reserves.CELLS_FILE, reserves.INFO_FILE]
    return required, optional


def python_text():
    """The Python to write in commands people paste: ../.venv/bin/python
    when it is the repository's, from backend/."""
    exe = Path(sys.executable)
    if str(exe).startswith(str(REPO_DIR / ".venv") + os.sep):
        return "../.venv/bin/python"
    return shell_path(exe)


def is_inside(path, folder):
    try:
        Path(path).resolve().relative_to(Path(folder).resolve())
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# The run


class Run(object):
    def __init__(self, run_dir, info, dry_run=False):
        self.dir = Path(run_dir)
        self.info = info
        self.dry_run = dry_run
        self.out = sys.stdout

    @property
    def site(self):
        return Path(self.info["site_files"])

    @property
    def manual(self):
        """The run's copy of the hand-checked list."""
        return self.dir / "inputs" / MANUAL_LIST.name

    @property
    def card(self):
        return self.site / "species_card_gbif.parquet"

    @property
    def bcsee(self):
        return self.site / "bcsee_status_by_gbif_species.parquet"

    @property
    def candidate(self):
        return self.dir / "api_candidate"

    def path(self, *parts):
        return self.dir.joinpath(*parts)

    def done_path(self, step):
        return self.dir / "steps" / f"{step.label}.done"

    def log_path(self, step):
        return self.dir / "logs" / f"{step.label}.log"

    def save(self):
        if not self.dry_run:
            write_json(self.dir / "run_info.json", self.info)

    def say(self, text=""):
        self.out.write(shown(text) + "\n")
        self.out.flush()

    def option(self, name):
        return self.info["options"].get(name)

    def step_state(self, step):
        return self.info.setdefault("steps", {}).setdefault(step.name, {})

    def mark(self, step, status, **fields):
        state = self.step_state(step)
        state.clear()
        state["status"] = status
        state.update(fields)
        self.save()

    def write_done(self, step, seconds, commands=()):
        lines = [f"step: {step.label}", f"ended: {now_text()}",
                 f"took: {duration_text(seconds)} ({seconds:.0f} s)"]
        lines += [f"command: {c}" for c in commands]
        path = self.done_path(step)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def log_text(self, step):
        path = self.log_path(step)
        if not path.exists():
            return ""
        text = path.read_text(encoding="utf-8", errors="replace")
        marker = text.rfind("===== attempt started ")
        return text[marker:] if marker >= 0 else text

    def resume_line(self, step, extra=()):
        options = ["--run-dir", shell_path(self.dir), "--from-step", str(step.number)]
        options += [shlex.quote(str(e)) for e in extra]
        return (f"cd {shell_path(BACKEND_DIR)} && {python_text()} "
                f"{SCRIPT_PATH.relative_to(BACKEND_DIR)} " + " ".join(options))

    def install_line(self):
        return (f"cd {shell_path(BACKEND_DIR)} && {python_text()} "
                f"{SCRIPT_PATH.relative_to(BACKEND_DIR)} --run-dir {shell_path(self.dir)} --install")

    # The step scripts' commands ------------------------------------------
    def script(self, relative):
        return str(Path(PIPELINE_DIR) / relative)

    def match_command(self, datasets, out, report_dir):
        return [sys.executable, self.script("lunaris/match_dataset_species.py"),
                "--datasets", str(datasets), "--species", str(self.card), "--bcsee", str(self.bcsee),
                "--manual", str(self.manual), "--out", str(out), "--report-dir", str(report_dir)]

    def links_command(self, matches, datasets, out):
        return [sys.executable, self.script("lunaris/export_dataset_species_links.py"),
                "--matches", str(matches), "--manual", str(self.manual), "--datasets", str(datasets),
                "--species", str(self.card), "--out", str(out)]

    def name_check_command(self, matches):
        return [sys.executable, self.script("lunaris/check_dataset_species_names.py"),
                "--manual", str(self.manual), "--matches", str(matches),
                "--cache", str(self.path("name_check", NAME_CHECK_CACHE.name)),
                "--species", str(self.card), "--bcsee", str(self.bcsee),
                "--checked-by", str(self.option("with_name_check"))]

    def build_command(self):
        return [sys.executable, self.script("build_api_datasets.py"),
                "--lunaris-links", str(self.path("lunaris", "dataset_species_links.parquet")),
                "--dataone-links", str(self.path("dataone", "dataone_dataset_species_links.parquet")),
                "--out-dir", str(self.path("api_build"))]

    def commands(self, step):
        """Return [(argv, outputs to clear first)] for a step that runs
        step scripts, in order."""
        lun, one = self.path("lunaris"), self.path("dataone")
        if step.name == "lunaris_match":
            final = (self.match_command(LUNARIS_DATASETS, lun / "dataset_species_matches.parquet",
                                        lun / "report"),
                     [lun / "dataset_species_matches.parquet", lun / "report"])
            if not self.option("with_name_check"):
                return [final]
            first = self.path("name_check", "first_pass_matches.parquet")
            return [(self.match_command(LUNARIS_DATASETS, first, self.path("name_check", "first_pass_report")),
                     [first, self.path("name_check", "first_pass_report")]),
                    (self.name_check_command(first), []),
                    final]
        if step.name == "lunaris_links":
            return [(self.links_command(lun / "dataset_species_matches.parquet", LUNARIS_DATASETS,
                                        lun / "dataset_species_links.parquet"),
                     [lun / "dataset_species_links.parquet"])]
        if step.name == "dataone_links":
            matches = one / "dataone_dataset_species_matches.parquet"
            links = one / "dataone_dataset_species_links.parquet"
            return [(self.match_command(DATAONE_DATASETS, matches, one / "report"), [matches, one / "report"]),
                    (self.links_command(matches, DATAONE_DATASETS, links), [links])]
        if step.name == "api_datasets":
            return [(self.build_command(), [self.path("api_build")])]
        return []


def clear(path):
    """Delete a step's earlier output (always inside RUN)."""
    path = Path(path)
    if path.is_dir():
        shutil.rmtree(str(path))
    elif path.exists():
        path.unlink()


def run_scripts(run, step):
    """Run the step's scripts in order, each line they print going to the
    step's log and the screen. Raises StepFailed at the first one that
    ends badly."""
    log_path = run.log_path(step)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    done = []
    with open(log_path, "a", encoding="utf-8") as log:
        log.write(f"===== attempt started {now_text()} =====\n")
        for argv, outputs in run.commands(step):
            for output in outputs:
                if not is_inside(output, run.dir):
                    raise StepFailed(f"Refusing to delete {output}: it is not inside the run folder.")
                clear(output)
            for output in outputs:
                Path(output).parent.mkdir(parents=True, exist_ok=True)
            log.write(f"$ {command_text(argv)}\n")
            log.flush()
            env = dict(os.environ, PYTHONUNBUFFERED="1")
            proc = subprocess.Popen(argv, cwd=str(BACKEND_DIR), env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, universal_newlines=True, bufsize=1,
                                    errors="replace")
            for line in proc.stdout:
                log.write(line)
                log.flush()
                run.out.write("    " + line)
            status = proc.wait()
            if status != 0:
                log.write(f"===== ended with status {status} at {now_text()} =====\n")
                raise StepFailed(f"{Path(argv[1]).name} ended with status {status}.")
            done.append(command_text(argv))
        log.write(f"===== ended with status 0 at {now_text()} =====\n")
    run.out.flush()
    return done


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
        text = shown(text)
        self.handle.write(text + "\n")
        self.handle.flush()
        self.run.out.write("    " + text + "\n")

    def close(self, status):
        self.handle.write(f"===== ended with status {status} at {now_text()} =====\n")
        self.handle.close()


def internal(action):
    """Wrap a step done by this script: its own log, and StepFailed noted
    in it."""

    def wrapped(run, step):
        log = InternalLog(run, step)
        try:
            result = action(run, log)
        except StepFailed as problem:
            log(str(problem))
            log.close(1)
            raise
        except Exception as error:
            log(f"{type(error).__name__}: {error}")
            log.close(1)
            raise
        log.close(0)
        return result

    return wrapped


# ---------------------------------------------------------------------------
# Step 1: the site files


def read_manifest(folder):
    """Return [(name, size, sha256)] from MANIFEST.txt."""
    path = Path(folder) / "MANIFEST.txt"
    rows = []
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 3 or not parts[1].isdigit():
            raise StepFailed(f"MANIFEST.txt has a line that is not name, size, sha256: {line!r}")
        rows.append((parts[0], int(parts[1]), parts[2]))
    return rows


def release_of(download_info, card_path):
    """Return (Catalogue of Life release, where it comes from): from
    download_info.json's col_release, else the species cards' col_release
    column."""
    value = download_info.get("col_release")
    key = part1.release_key(value)
    if key:
        return key, "download_info.json"
    number, label = part1.card_release(card_path)
    if number:
        return number, f"the species cards' col_release column (\"{label}\")"
    return None, "not recorded"


def check_site_files(run, log):
    folder = run.site
    check = {"folder": str(folder), "problems": [], "notes": [], "files": []}
    if not (folder / "MANIFEST.txt").exists():
        raise StepFailed(f"{folder / 'MANIFEST.txt'} is missing. Copy the whole site_files folder of "
                         f"the Part 1 run (monthly-update/1-lab-server-gbif-bcsee.md, 3.8).")
    manifest = read_manifest(folder)
    listed = {name for name, _, _ in manifest}
    for name, size, digest in manifest:
        path = folder / name
        entry = {"file": name, "size": size}
        if not path.is_file():
            check["problems"].append(f"{name} is listed in MANIFEST.txt but missing")
            entry["result"] = "missing"
        elif os.path.getsize(path) != size:
            check["problems"].append(f"{name} is {os.path.getsize(path):,} bytes, MANIFEST.txt says {size:,}")
            entry["result"] = "wrong size"
        elif sha256(path) != digest:
            check["problems"].append(f"{name}: its sha256 is not the one in MANIFEST.txt (damaged on the way)")
            entry["result"] = "wrong sha256"
        else:
            entry["result"] = "ok"
        log(f"{name}: {entry['result']} ({size_text(size)})")
        check["files"].append(entry)
    for name in SITE_FILE_NAMES:
        if name not in listed:
            check["problems"].append(f"{name} is one of the 8 site files but is not in MANIFEST.txt"
                                     + ("" if (folder / name).exists() else " (and not in the folder)"))
    for name in sorted(listed - set(SITE_FILE_NAMES)):
        check["notes"].append(f"MANIFEST.txt also lists {name}, which this script does not use.")

    # The files on this laptop the steps read.
    for what, path in (("Lunaris datasets (L9)", LUNARIS_DATASETS), ("DataONE datasets (D9)", DATAONE_DATASETS),
                       ("DataONE copies of Lunaris datasets (D9)", DATAONE_COPIES),
                       ("DataONE versions file (D2)", DATAONE_VERSIONS),
                       ("the hand-checked name list", MANUAL_LIST)):
        if not Path(path).exists():
            check["problems"].append(f"{what} is missing: {path}")
    required, optional = api_file_names()
    for name in required + optional:
        if name in SITE_API_FILES or name in BUILD_FILES:
            continue
        if not (API_DIR / name).exists():
            (check["problems"] if name in required else check["notes"]).append(
                f"{name} is not in {API_DIR}, so it cannot be copied into the new folder"
                + ("" if name in required else "; the API starts without it, with the reserves off"))

    if not check["problems"]:
        info = read_json(folder / "download_info.json")
        release, source = release_of(info, folder / "species_card_gbif.parquet")
        check.update(download_key=info.get("download_key"), doi=info.get("doi"), date=info.get("date"),
                     total_records=info.get("total_records"), col_release=release, col_release_source=source)
        run.info["site"] = {k: check[k] for k in ("download_key", "doi", "date", "total_records", "col_release",
                                                   "col_release_source")}
        log(f"GBIF download {check['download_key']}, DOI {check['doi']}; Catalogue of Life release "
            f"{release} (from {source})")
    write_json(run.path("site_check.json"), check)
    run.save()
    if check["problems"]:
        raise StepFailed("The site files are not complete: " + "; ".join(check["problems"])
                         + ". Copy the folder again (monthly-update/1-lab-server-gbif-bcsee.md, 3.8).")
    return {"key_numbers": [f"{len(manifest)} files match MANIFEST.txt",
                            f"release {check['col_release']}"]}


# ---------------------------------------------------------------------------
# Step 2: the hand-checked list, then L11a

NAME_DIFFERS = "name differs, check by hand"
MAX_NAME_DIFFERS = 10
# Latin endings that change with the genus's gender (-us/-a/-um, -is/-e,
# -er/-ra/-rum) or a patronym's spelling (-ii/-i). epithet_stem takes the
# first that fits off, so catesbeianus and catesbeiana give one stem.
EPITHET_ENDINGS = [("rum", "r"), ("ra", "r"), ("er", "r"), ("ii", ""), ("us", ""), ("um", ""), ("is", ""),
                   ("a", ""), ("e", ""), ("i", "")]


def genus_and_epithet(name):
    """("Bombus", "vosnesenskii") from "Bombus (Pyrobombus) vosnesenskii";
    ("", "") when the name has no second word."""
    words = [w for w in (name or "").split() if not w.startswith("(")]
    return (words[0], words[1]) if len(words) >= 2 else ("", "")


def epithet_stem(word):
    """The species epithet without its Latin ending, in lower case."""
    word = word.lower().strip()
    for ending, keep in EPITHET_ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            return word[:-len(ending)] + keep
    return word



def check_hand_list(run, log):
    """Copy the hand-checked list into RUN/inputs and check its rows
    against this month's cards. Returns the check (also written to
    hand_list_check.json)."""
    run.manual.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(MANUAL_LIST), str(run.manual))
    rows = read_csv(run.manual)
    card = parquet(run.card)
    cards = {key: name for key, name in query(f"SELECT specieskey, col_name FROM {card}")}
    merged = {}
    for key, old in query(f"SELECT specieskey, unnest(merged_keys) FROM {card} WHERE merged_keys IS NOT NULL"):
        merged.setdefault(old, []).append(key)
    by_name = {}
    for key, name in cards.items():
        by_name.setdefault(name, []).append(key)

    # Cards by the stem of their species epithet, for keys that are gone:
    # a species moved to another genus often keeps its epithet, with the
    # Latin ending of the new genus's gender.
    families = {key: family for key, family in query(f"SELECT specieskey, family FROM {card}")}
    by_stem = {}
    for key, name in cards.items():
        epithet = genus_and_epithet(name)[1]
        if epithet:
            by_stem.setdefault(epithet_stem(epithet), []).append(key)
    old_families = {}
    old_card = API_DIR / "species_card_gbif.parquet"
    if old_card.exists():
        old_families = {key: family for key, family in
                        query(f"SELECT specieskey, family FROM {parquet(old_card)}")}

    def name_differs(old_key, old_names):
        """Cards whose species epithet is the old one's, with another genus
        or another Latin ending (never one of old_names). Another genus only
        within the old key's family, when last month's cards give it."""
        found = set()
        lowered = {n.lower() for n in old_names}
        family = old_families.get(old_key)
        for old in old_names:
            genus, epithet = genus_and_epithet(old)
            if not epithet:
                continue
            for k in by_stem.get(epithet_stem(epithet), []):
                if cards[k].lower() in lowered:
                    continue
                same_genus = genus_and_epithet(cards[k])[0].lower() == genus.lower()
                if same_genus or not family or families.get(k) == family:
                    found.add(k)
        return found

    gone, new_rows = [], []
    for row in rows:
        name = (row.get("name_as_written") or "").strip()
        if not name:
            continue
        status = (row.get("status") or "").strip()
        key = (row.get("specieskey") or "").strip()
        species = (row.get("species_name") or "").strip()
        if not status or not (row.get("decided_by") or "").strip():
            new_rows.append([name, key, species, status or "(empty)", (row.get("decided_by") or "").strip()])
        if not key:
            continue
        if key not in cards:
            maybe = sorted(set(merged.get(key, []) + by_name.get(species, [])))
            similar = sorted(name_differs(key, [species or name]) - set(maybe),
                             key=lambda k: (cards[k], k))
            more = len(similar) - MAX_NAME_DIFFERS
            gone.append([name, status, key, species, "the key has no card this month",
                         "; ".join([f"{k} {cards[k]}" for k in maybe]
                                   + [f"{k} {cards[k]} ({NAME_DIFFERS})" for k in similar[:MAX_NAME_DIFFERS]]
                                   + ([f"and {more} more with this epithet"] if more > 0 else []))])
        elif species and cards[key] != species:
            gone.append([name, status, key, species, f"the card's name is now {cards[key]}",
                         ""])
    check = {"rows": len(rows), "sha256": sha256(run.manual), "key_problems": gone, "new_rows": new_rows,
             "with_name_check": run.option("with_name_check")}
    write_json(run.path("hand_list_check.json"), check)
    log(f"Hand-checked list: {len(rows)} rows, copied to {run.manual}")
    log(f"Rows whose key has no card this month, or whose name is not the card's: {len(gone)}")
    log(f"Rows not checked yet (no status or no decided_by): {len(new_rows)}")
    return check


def do_lunaris_match(run, step):
    log = InternalLog(run, step)
    try:
        check = check_hand_list(run, log)
    except Exception as error:
        log(f"{type(error).__name__}: {error}")
        log.close(1)
        raise
    blocking = [r for r in check["key_problems"]
                if r[1] == "confirmed" or run.option("with_name_check")]
    if blocking:
        log.close(1)
        names = ", ".join(f"{r[0]!r} ({r[2]}: {r[4]})" for r in blocking[:10])
        raise StepFailed(
            f"{len(blocking)} row(s) of the hand-checked list name a species key with no card this month, "
            f"or a name that is not the card's: {names}"
            + (" and more" if len(blocking) > 10 else "")
            + ". match_dataset_species.py would stop on them"
            + (", and check_dataset_species_names.py cannot check them" if run.option("with_name_check") else "")
            + ". Fix each row in pipeline/lunaris/dataset_species_names_manual.csv (in git; the list "
              "hand_rows_key_gone.csv in to_review/ gives the cards that may replace each key), then go on "
              "from step 2.")
    log.close(0)
    if run.option("with_name_check") and NAME_CHECK_CACHE.exists():
        target = run.path("name_check", NAME_CHECK_CACHE.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copy2(str(NAME_CHECK_CACHE), str(target))
    commands = run_scripts(run, step)
    if run.option("with_name_check"):
        check["after_name_check_sha256"] = sha256(run.manual)
        write_json(run.path("hand_list_check.json"), check)
    numbers = match_numbers(run.path("lunaris", "dataset_species_matches.parquet"))
    return {"commands": commands, "key_numbers": numbers}


def match_numbers(path):
    linked = "('scientific', 'common', 'expanded_abbreviation', 'manual')"
    rows, datasets, names_linked, with_link = query(
        f"SELECT count(*), count(DISTINCT dataset_id), count(*) FILTER (WHERE status IN {linked}), "
        f"count(DISTINCT dataset_id) FILTER (WHERE status IN {linked}) FROM {parquet(path)}")[0]
    return [f"names {rows:,}", f"linked {names_linked:,}", f"datasets with a link {with_link:,} of {datasets:,}"]


def links_numbers(path):
    rows, linked, species = query(
        f"SELECT count(*), count(specieskey), count(DISTINCT specieskey) FROM {parquet(path)}")[0]
    return [f"names {rows:,}", f"linked {linked:,}", f"species {species:,}"]


def do_lunaris_links(run, step):
    commands = run_scripts(run, step)
    return {"commands": commands, "key_numbers": links_numbers(run.path("lunaris", "dataset_species_links.parquet"))}


def do_dataone_links(run, step):
    commands = run_scripts(run, step)
    return {"commands": commands,
            "key_numbers": links_numbers(run.path("dataone", "dataone_dataset_species_links.parquet"))}


def do_api_datasets(run, step):
    commands = run_scripts(run, step)
    datasets = query(f"SELECT count(*) FROM {parquet(run.path('api_build', 'datasets.parquet'))}")[0][0]
    return {"commands": commands, "key_numbers": [f"datasets {datasets:,}"]
            + links_numbers(run.path("api_build", "dataset_species_links.parquet"))[1:]}


# ---------------------------------------------------------------------------
# Step 6: the candidate folder and the API's start-up checks


def candidate_sources(run):
    """Return [(name, source path, where from)] for every file of the new
    backend/data/api; optional files missing from the current one are left
    out."""
    required, optional = api_file_names()
    out = []
    for name in required + optional:
        if name in SITE_API_FILES:
            out.append((name, run.site / name, "site files"))
        elif name in BUILD_FILES:
            out.append((name, run.path("api_build", name), "step 5"))
        elif (API_DIR / name).exists() or name in required:
            out.append((name, API_DIR / name, "the current backend/data/api, unchanged"))
    return out


def api_start_check(folder):
    """Run the API's start-up on folder, as api/main.py does (open_data,
    then the search, rank card and dataset preparations), without a
    server. Returns {ok, problems, reserves, species, records}."""
    db, _ = api_modules()
    from api.settings import SettingsError, load_settings
    from api.search import prepare_search
    from api.ranks import prepare_rank_cards
    from api.datasets import prepare_datasets
    result = {"ok": False, "problems": [], "reserves": None}
    try:
        settings = load_settings({"BCBN_API_DATA_DIR": str(folder)})
        data = db.open_data(settings)
    except db.DataFilesError as error:
        lines = str(error).splitlines()
        result["problems"] = [line.strip()[2:] for line in lines if line.strip().startswith("- ")] or [str(error)]
        return result
    except SettingsError as error:
        result["problems"] = [f"settings: {error}"]
        return result
    try:
        for prepare in (prepare_search, prepare_rank_cards, prepare_datasets):
            try:
                prepare(data)
            except Exception as error:
                result["problems"].append(f"{prepare.__name__}: {type(error).__name__}: {error}")
        result["reserves"] = None if data.reserves.available else (data.reserves.problem or "off")
        meta = data.meta or {}
        result["species"] = meta.get("species_count")
        result["records"] = meta.get("record_count")
    finally:
        data.close()
    result["ok"] = not result["problems"]
    return result


def assemble_candidate(run, log):
    folder = run.candidate
    if folder.exists():
        shutil.rmtree(str(folder))
    folder.mkdir(parents=True)
    sources = candidate_sources(run)
    missing = [str(source) for _, source, _ in sources if not Path(source).exists()]
    if missing:
        raise StepFailed("These files are missing, so the new folder cannot be put together: "
                         + ", ".join(missing))
    files = []
    for name, source, where in sources:
        shutil.copy2(str(source), str(folder / name))
        files.append({"file": name, "from": where, "source": str(source)})
        log(f"{name}: from {where}")
    check = api_start_check(folder)
    check["files"] = files
    write_json(run.path("api_check.json"), check)
    if check["ok"]:
        log("The API's start-up checks pass on " + str(folder))
        if check.get("reserves"):
            log(f"NOTE: the reserve layer would be off: {check['reserves']}")
        return {"key_numbers": [f"{len(files)} files", "the API would start"]}
    for problem in check["problems"]:
        log(f"- {problem}")
    raise StepFailed(f"The API would not start on {folder}: {len(check['problems'])} check(s) failed "
                     f"(see \"Will the API start?\").")


# ---------------------------------------------------------------------------
# Step 7: compared with the current backend/data/api


def file_state(before, after):
    if not before.exists() and not after.exists():
        return None
    if not before.exists():
        return "new"
    if not after.exists():
        return "missing"
    return "same" if sha256(before) == sha256(after) else "changed"


def compare_with_current(run, log):
    result = {"files": [], "extra_in_current": [], "lists": {}, "notes": []}
    required, optional = api_file_names()
    sources = {name: where for name, _, where in candidate_sources(run)}
    current_hashes = {}
    for name in required + optional:
        before, after = API_DIR / name, run.candidate / name
        state = file_state(before, after)
        if before.exists():
            current_hashes[name] = sha256(before)
        if state:
            result["files"].append([f"backend/data/api/{name}", state, sources.get(name, "")])
    for name in HEX_FILES:
        base = Path(name).name
        state = file_state(FRONTEND_DATA_DIR / base, run.site / name)
        if state:
            result["files"].append([f"frontend/public/data/{base}", state, "site files"])
    if API_DIR.is_dir():
        needed = set(required + optional)
        result["extra_in_current"] = sorted(p.name for p in API_DIR.iterdir() if p.name not in needed)
    result["current_hashes"] = current_hashes
    for path, state, _ in result["files"]:
        log(f"{path}: {state}")

    # Species with a card.
    before_card, after_card = API_DIR / "species_card_gbif.parquet", run.candidate / "species_card_gbif.parquet"
    if before_card.exists():
        a, b = parquet(before_card), parquet(after_card)
        result["cards_before"] = query(f"SELECT count(*) FROM {a}")[0][0]
        result["cards_now"] = query(f"SELECT count(*) FROM {b}")[0][0]
        result["lists"]["species_gone"] = query(
            f"SELECT p.specieskey, p.col_name, p.record_count, "
            f"(SELECT string_agg(n.specieskey || ' ' || n.col_name, '; ') FROM {b} n "
            f" WHERE n.col_name = p.col_name OR list_contains(n.merged_keys, p.specieskey)) "
            f"FROM {a} p WHERE p.specieskey NOT IN (SELECT specieskey FROM {b}) "
            f"ORDER BY p.record_count DESC, p.specieskey")
        result["lists"]["species_new"] = query(
            f"SELECT n.specieskey, n.col_name, n.record_count FROM {b} n "
            f"WHERE n.specieskey NOT IN (SELECT specieskey FROM {a}) ORDER BY n.record_count DESC, n.specieskey")
        log(f"Species with a card: {result['cards_before']:,} -> {result['cards_now']:,}")
    else:
        result["notes"].append(f"Species cards: not compared, {before_card} was not found.")

    # Dataset to species links.
    before_links, after_links = API_DIR / "dataset_species_links.parquet", run.candidate / "dataset_species_links.parquet"
    datasets_now = run.candidate / "datasets.parquet"
    if before_links.exists():
        lb, la, d = parquet(before_links), parquet(after_links), parquet(datasets_now)
        card_now = parquet(after_card)
        old_card = parquet(before_card) if before_card.exists() else None
        result["links_before"] = query(f"SELECT count(specieskey) FROM {lb}")[0][0]
        result["links_now"] = query(f"SELECT count(specieskey) FROM {la}")[0][0]
        def old_name_of(key):
            return (f"(SELECT max(c.col_name) FROM {old_card} c WHERE c.specieskey = {key})"
                    if old_card else "NULL")
        old_name = old_name_of("b.specieskey")
        result["lists"]["links_lost"] = query(
            f"SELECT b.dataset_id, coalesce(d.title, ''), coalesce(d.catalogue, ''), b.name_as_written, "
            f"b.specieskey, {old_name}, "
            f"CASE WHEN b.specieskey NOT IN (SELECT specieskey FROM {card_now}) "
            f"     THEN 'the key has no card this month' ELSE 'the name no longer matches it' END, "
            f"coalesce(n.match_status, 'not in the dataset now'), coalesce(n.specieskey, ''), "
            f"coalesce(n.matched_name, '') "
            f"FROM {lb} b LEFT JOIN {la} n ON n.dataset_id = b.dataset_id AND n.name_as_written = b.name_as_written "
            f"LEFT JOIN {d} d ON d.id = b.dataset_id "
            f"WHERE b.specieskey IS NOT NULL AND (n.specieskey IS NULL OR n.specieskey <> b.specieskey "
            f"OR b.specieskey NOT IN (SELECT specieskey FROM {card_now})) "
            f"ORDER BY b.name_as_written, b.dataset_id")
        result["lists"]["links_gained"] = query(
            f"SELECT n.dataset_id, coalesce(d.title, ''), coalesce(d.catalogue, ''), n.name_as_written, "
            f"n.specieskey, n.matched_name, n.match_status, coalesce(b.specieskey, '') "
            f"FROM {la} n LEFT JOIN {lb} b ON b.dataset_id = n.dataset_id AND b.name_as_written = n.name_as_written "
            f"LEFT JOIN {d} d ON d.id = n.dataset_id "
            f"WHERE n.specieskey IS NOT NULL AND (b.specieskey IS NULL OR b.specieskey <> n.specieskey) "
            f"ORDER BY n.name_as_written, n.dataset_id")
        result["lists"]["names_unmatched_now"] = query(
            f"WITH was AS (SELECT name_as_written, max(specieskey) AS key, count(DISTINCT dataset_id) AS datasets "
            f"             FROM {lb} WHERE specieskey IS NOT NULL GROUP BY name_as_written), "
            f"now AS (SELECT name_as_written, count(specieskey) AS linked, string_agg(DISTINCT match_status, ', ') "
            f"        AS statuses FROM {la} GROUP BY name_as_written) "
            f"SELECT w.name_as_written, w.key, {old_name_of('w.key')}, w.datasets, "
            f"coalesce(n.statuses, 'not in the datasets now') "
            f"FROM was w LEFT JOIN now n ON n.name_as_written = w.name_as_written "
            f"WHERE coalesce(n.linked, 0) = 0 ORDER BY w.datasets DESC, w.name_as_written")
        lost = result["lists"]["links_lost"]
        result["links_lost_relinked"] = sum(1 for r in lost if r[8] and r[8] != r[4])
        result["lists"]["links_lost_no_key_now"] = links_with_no_key_now(lost)
        log(f"Links: {result['links_before']:,} -> {result['links_now']:,}; lost {len(lost):,} "
            f"({result['links_lost_relinked']:,} of them now link the name to another key); gained "
            f"{len(result['lists']['links_gained']):,}")
    else:
        result["notes"].append(f"Dataset links: not compared, {before_links} was not found.")

    counts = {name: len(rows) for name, rows in result["lists"].items()}
    summary = {k: v for k, v in result.items() if k != "lists"}
    summary["counts"] = counts
    write_lists(run, result["lists"])
    write_json(run.path("compare.json"), summary)
    changed = sum(1 for _, state, _ in result["files"] if state != "same")
    return {"key_numbers": [f"files changed or new {changed}",
                            f"cards {number_text(result.get('cards_now'))}",
                            f"links lost {counts.get('links_lost', 'n/a')}",
                            f"gained {counts.get('links_gained', 'n/a')}"]}


def links_with_no_key_now(lost):
    """The lost links whose name now links to no species (an empty
    specieskey_now), the names that lose the most datasets first."""
    no_key = [r for r in lost if not r[8]]
    datasets = {}
    for r in no_key:
        datasets.setdefault(r[3], set()).add(r[0])
    rows = [[r[2], r[1], r[3], r[4], r[5] or "", r[6], len(datasets[r[3]]), r[0]] for r in no_key]
    return sorted(rows, key=lambda r: (-r[6], r[2], r[0], r[1], r[7]))


COMPARE_COLUMNS = {
    "species_gone": ["specieskey", "col_name", "records_before", "cards_now_with_this_name_or_merged_key"],
    "species_new": ["specieskey", "col_name", "records_now"],
    "links_lost": ["dataset_id", "title", "catalogue", "name_as_written", "old_specieskey", "old_species_name",
                   "why", "match_status_now", "specieskey_now", "species_name_now"],
    "links_lost_no_key_now": ["catalogue", "title", "name_as_written", "old_specieskey", "old_species_name", "why",
                              "datasets_lost_for_this_name", "dataset_id"],
    "links_gained": ["dataset_id", "title", "catalogue", "name_as_written", "specieskey", "species_name",
                     "match_status", "old_specieskey"],
    "names_unmatched_now": ["name_as_written", "old_specieskey", "old_species_name", "datasets_before",
                            "match_status_now"],
}


def write_lists(run, lists):
    folder = run.path("to_review")
    folder.mkdir(parents=True, exist_ok=True)
    for name, columns in COMPARE_COLUMNS.items():
        path = folder / f"{name}.csv"
        if path.exists():
            path.unlink()
        if lists.get(name):
            write_csv(path, columns, lists[name])


# ---------------------------------------------------------------------------
# Step 8: install


def backup_dir(today=None):
    return API_DIR.parent / f"api_backup_{today or dt.date.today().isoformat()}"


def undo_lines(backup):
    """The commands that put back what --install replaced, from the
    repository's top folder."""
    b = shell_path(backup)
    api = shell_path(API_DIR)
    return [f"mv {api} {shell_path(API_DIR.parent / ('api_installed_' + backup.name[len('api_backup_'):]))}",
            f"cp {b}/frontend_public_data/bc_hex_r*.csv.gz {shell_path(FRONTEND_DATA_DIR)}/",
            f"rm -r {b}/frontend_public_data {b}/UNDO.txt",
            f"mv {b} {api}"]


def next_lines():
    return [
        "1. Look at the site on this laptop (see monthly-update/2-laptop-dataset-links.md, 2.8). "
        "Restart the API so it reads the new files (stop it with Ctrl+C, then from backend/: "
        "../.venv/bin/python -m uvicorn api.main:app --reload --port 8000). Open "
        "http://127.0.0.1:8000/api/meta and check the species and record totals are the report's "
        "(\"Will the API start?\"). Then from frontend/: npm run dev, and look at "
        "http://localhost:5173/?view=map.",
        "2. Commit the four overview map files (from the repository's top folder): git add "
        "frontend/public/data/bc_hex_r4.csv.gz frontend/public/data/bc_hex_r5.csv.gz "
        "frontend/public/data/bc_hex_r6.csv.gz frontend/public/data/bc_hex_r7.csv.gz, then git commit "
        "-m \"Overview map files from the <month> GBIF download\" and git push.",
        "3. Deploy (deploy/README.md): ./deploy/deploy.sh --dry-run --with-data, read the plan, then "
        "./deploy/deploy.sh --with-data.",
    ]


def check_install(run):
    """Return the reasons --install cannot go ahead (empty: it can)."""
    reasons = []
    for step in STEPS:
        if step.number < INSTALL.number and not run.done_path(step).exists():
            reasons.append(f"step {step.number} {step.name} has not ended well")
    check_path = run.path("api_check.json")
    if not check_path.exists() or not read_json(check_path).get("ok"):
        reasons.append("the API's start-up checks did not pass on api_candidate")
    compare_path = run.path("compare.json")
    if compare_path.exists():
        recorded = read_json(compare_path).get("current_hashes", {})
        now = {p.name: sha256(p) for p in API_DIR.iterdir() if p.name in recorded} if API_DIR.is_dir() else {}
        if now != recorded:
            reasons.append(f"{API_DIR} changed after step 7 compared it; run step 7 again "
                           f"({run.resume_line(STEP_BY_NAME['compare'])})")
    backup = backup_dir()
    if backup.exists():
        reasons.append(f"{backup} exists already (an earlier install today?). Look at it, and move it "
                       f"away or delete it if it is no longer needed, then run --install again")
    return reasons


def do_install(run, step):
    log = InternalLog(run, step)
    try:
        reasons = check_install(run)
        if reasons:
            raise StepFailed("Not installed: " + "; ".join(reasons) + ".")
        backup = backup_dir()
        record = {"started": now_text(), "backup": str(backup), "api_dir": str(API_DIR),
                  "frontend_data_dir": str(FRONTEND_DATA_DIR), "moved": False, "copied": False,
                  "hex_copied": []}
        write_json(run.path("install.json"), record)
        if API_DIR.exists():
            shutil.move(str(API_DIR), str(backup))
        else:
            backup.mkdir(parents=True)
        record["moved"] = True
        write_json(run.path("install.json"), record)
        log(f"Moved {API_DIR} to {backup}")
        shutil.copytree(str(run.candidate), str(API_DIR))
        record["copied"] = True
        log(f"Copied {run.candidate} to {API_DIR}")
        kept = backup / "frontend_public_data"
        kept.mkdir(parents=True, exist_ok=True)
        for name in HEX_FILES:
            base = Path(name).name
            current = FRONTEND_DATA_DIR / base
            if current.exists():
                shutil.copy2(str(current), str(kept / base))
            FRONTEND_DATA_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(run.site / name), str(current))
            record["hex_copied"].append(base)
            log(f"Copied {base} into {FRONTEND_DATA_DIR} (the old one is in {kept})")
        undo = undo_lines(backup)
        (backup / "UNDO.txt").write_text(
            "What --install of pipeline/monthly_dataset_links.py replaced on " + now_text() + ":\n"
            f"  {API_DIR} (now in this folder) and the four bc_hex_r*.csv.gz of {FRONTEND_DATA_DIR}\n"
            "  (now in frontend_public_data/ here).\n"
            f"The new files came from {run.dir}.\n\n"
            "To undo, from the repository's top folder:\n  " + "\n  ".join(undo) + "\n", encoding="utf-8")
        record["ended"] = now_text()
        record["undo"] = undo
        write_json(run.path("install.json"), record)
    except StepFailed as problem:
        log(str(problem))
        log.close(1)
        raise
    except Exception as error:
        log(f"{type(error).__name__}: {error}")
        log.close(1)
        raise StepFailed(f"The install stopped halfway ({type(error).__name__}: {error}). See install.json "
                         f"in the run folder for what was done; the old files are in {backup_dir()}.")
    log.close(0)
    return {"key_numbers": [f"backup {backup.name}"]}


STEP_ACTIONS = {
    "site_files": internal(check_site_files),
    "lunaris_match": do_lunaris_match,
    "lunaris_links": do_lunaris_links,
    "dataone_links": do_dataone_links,
    "api_datasets": do_api_datasets,
    "api_candidate": internal(assemble_candidate),
    "compare": internal(compare_with_current),
    "install": do_install,
}


# ---------------------------------------------------------------------------
# To review


class ReviewList(object):
    def __init__(self, name, title, action, columns, step, build):
        self.name, self.title, self.action = name, title, action
        self.columns, self.step, self.build = columns, step, build


def hand_rows(run, field):
    path = run.path("hand_list_check.json")
    return read_json(path).get(field, []) if path.exists() else []


def name_check_notes(run):
    text = run.log_text(STEP_BY_NAME["lunaris_match"])
    marker = "where the rules would say otherwise (note only):"
    if marker not in text:
        return []
    rows = []
    for line in text.split(marker, 1)[1].splitlines()[1:]:
        if not line.startswith("  "):
            break
        rows.append([line.strip()])
    return rows


REVIEW_LISTS = [
    ReviewList("hand_rows_key_gone", "Hand-checked list rows whose key has no card this month (or whose name "
               "is not the card's)",
               "Check each row and change its specieskey and species_name in "
               "pipeline/lunaris/dataset_species_names_manual.csv (in git). The last column gives the cards "
               "of this month with the same name, or that took the old key in a merge, then those with the "
               "same species epithet under another genus or Latin ending (in the old key's family when "
               "last month's cards give it), marked \"name differs, check by hand\". A confirmed row "
               "stops step 2 until it is fixed.",
               ["name_as_written", "status", "old_specieskey", "species_name", "problem",
                "cards_that_may_replace_it"], None, lambda run: hand_rows(run, "key_problems")),
    ReviewList("hand_rows_not_checked", "Hand-checked list rows not checked yet (L11b needed)",
               "These rows were added since the last name check. Run this script again with "
               "--with-name-check \"<your name>\" (it asks GBIF's API), or settle each row by hand "
               "(decided_by hand). Until then they link nothing.",
               ["name_as_written", "specieskey", "species_name", "status", "decided_by"], None,
               lambda run: hand_rows(run, "new_rows")),
    ReviewList("name_check_notes", "Hand rows where the name check's rules would say otherwise",
               "Only a note: rows decided by hand are never changed. Look whether your decision still "
               "holds.", ["note"], "lunaris_match", name_check_notes),
]

COMPARE_LISTS = [
    ("names_unmatched_now", "Names matched last month but not this month",
     "Look at the biggest ones: often a species key that moved, or a name BCSEE no longer gives. A name "
     "you have checked can go into the hand-checked list."),
    ("links_lost", "Dataset links lost (the old key has no card, or the name no longer matches it)",
     "When specieskey_now is another key, the name still links, to the new key: usually nothing to do. "
     "When it is the same key, the new links point to a key with no card (the API will not start). "
     "Otherwise check the name: those with an empty specieskey_now are the next list."),
    ("links_lost_no_key_now", "Lost links whose name now links to no species",
     "These datasets lose the species: the name links to no card this month. Check each name, the ones "
     "that lose the most datasets first. When you find the species's card this month (a new genus or "
     "spelling), the name can go into the hand-checked list "
     "(pipeline/lunaris/dataset_species_names_manual.csv) with that key, and the links come back on the "
     "next run of step 2."),
    ("links_gained", "Dataset links gained", "Glance at them; usually nothing to do."),
    ("species_gone", "Species that no longer have a card", "The same list as Part 1's species_gone.csv; "
     "here for the links."),
    ("species_new", "Species with a new card", "Usually nothing to do."),
]


def step_passed(run, name):
    return run.done_path(STEP_BY_NAME[name]).exists()


def rebuild_review_lists(run):
    folder = run.path("to_review")
    out = []
    for item in REVIEW_LISTS:
        path = folder / f"{item.name}.csv"
        if item.name == "name_check_notes" and not run.option("with_name_check"):
            continue
        if item.step and not step_passed(run, item.step) and not run.log_text(STEP_BY_NAME[item.step]):
            out.append((item, None, "not checked yet"))
            continue
        if item.step is None and not run.path("hand_list_check.json").exists():
            out.append((item, None, "not checked yet (step 2)"))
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


def tail(run, step, n=LOG_TAIL_LINES):
    return run.log_text(step).splitlines()[-n:]


def warning_lines(run, step):
    return [line.strip() for line in run.log_text(step).splitlines()
            if WARNING_PATTERN.search(line) and not line.startswith("=====") and not line.startswith("$ ")]


def section_summary(run, lines):
    info = run.info
    status = info.get("status", "running")
    stop = info.get("stop") or {}
    if status == "ended well":
        lines.append(ENDED_WELL_LINE)
    elif status == "failed":
        lines.append(f"**Result:** failed at step {stop.get('step_number')} ({stop.get('step')}). "
                     f"{stop.get('reason', '')}")
    else:
        lines.append(f"**Result:** still running (now at step {info.get('current_step')}).")
    lines.append("")
    if status == "failed":
        lines.append("Find the cause under \"What failed\" first, and fix it. Then go on with:")
        lines.append("")
        lines += ["```", run.resume_line(STEP_BY_NAME[stop["step"]]), "```", "", RESUME_NOTE, ""]
    site = info.get("site") or {}
    lines.append(f"- Started: {info.get('started')}")
    lines.append(f"- Ended: {info.get('ended') or 'not yet'}")
    lines.append(f"- Site files: {info.get('site_files')}")
    lines.append(f"- GBIF download: {site.get('download_key') or 'not known yet'}"
                 + (f", DOI https://doi.org/{site['doi']}" if site.get("doi") else ""))
    if site.get("col_release"):
        lines.append(f"- Catalogue of Life release: {site['col_release']}, from {site.get('col_release_source')}")
    else:
        lines.append("- Catalogue of Life release: not known yet")
    lines.append(f"- Run folder: {run.dir}")
    check = read_json(run.path("hand_list_check.json")) if run.path("hand_list_check.json").exists() else {}
    if check:
        line = f"- Hand-checked name list: {check.get('rows')} rows, a copy in {run.manual}"
        if check.get("with_name_check"):
            line += (f". The name check (L11b) ran on this copy with --checked-by "
                     f"\"{check['with_name_check']}\"")
        lines.append(line)
    lines.append("")


def section_steps(run, lines):
    lines.append("## Steps")
    lines.append("")
    lines.append("| Step | What | Result | Time | Key numbers |")
    lines.append("|---|---|---|---|---|")
    for step in STEPS:
        state = run.info.get("steps", {}).get(step.name, {})
        status = state.get("status", "not run")
        result = {"passed": "passed", "failed": "**failed**", "running": "running",
                  "not asked": "not run: no --install"}.get(status, "not run")
        numbers = "; ".join(state.get("key_numbers") or [])
        lines.append(f"| {step.number} | {md_cell(step.title)} | {result} | "
                     f"{duration_text(state.get('seconds'))} | {md_cell(numbers)} |")
    lines.append("")
    lines.append("Each step's full output is in logs/, and steps/ holds a .done file for each step that "
                 "ended well, with its commands.")
    lines.append("")
    stop = run.info.get("stop") or {}
    failed = [s for s in STEPS if run.info.get("steps", {}).get(s.name, {}).get("status") == "failed"]
    for step in failed:
        state = run.info["steps"][step.name]
        lines.append(f"### What failed: step {step.number}, {step.title}")
        lines.append("")
        lines.append(state.get("reason", ""))
        lines.append("")
        if step.name != "api_candidate":
            lines.append(f"The last {LOG_TAIL_LINES} lines of {run.log_path(step)}:")
            lines.append("")
            lines += ["```"] + tail(run, step) + ["```", ""]
    if stop.get("step") == "api_candidate":
        lines.append("Step 7 still ran, so the comparison below shows what changed.")
        lines.append("")


def section_site_files(run, lines):
    lines.append("## Site files check")
    lines.append("")
    path = run.path("site_check.json")
    if not path.exists():
        lines += ["Not done yet.", ""]
        return
    c = read_json(path)
    ok = [f for f in c.get("files", []) if f.get("result") == "ok"]
    if not c.get("problems"):
        lines.append(f"- All {len(ok)} files in MANIFEST.txt are there, with the right size and sha256, "
                     f"and the 8 site files are all there.")
    for problem in c.get("problems", []):
        lines.append(f"- **{problem}**")
    for note in c.get("notes", []):
        lines.append(f"- {note}")
    lines.append("")


def section_compare(run, lines):
    lines.append("## Compared with the current backend/data/api")
    lines.append("")
    path = run.path("compare.json")
    if not path.exists():
        lines += ["Not done yet (step 7).", ""]
        return
    c = read_json(path)
    lines.append("| File | Compared with the current one | New file from |")
    lines.append("|---|---|---|")
    for name, state, source in c.get("files", []):
        lines.append(f"| {name} | {state if state == 'same' else '**' + state + '**'} | {md_cell(source)} |")
    lines.append("")
    counts = c.get("counts", {})
    if "cards_before" in c:
        lines.append(f"- Species with a card: {c['cards_before']:,} now on the site, {c['cards_now']:,} in the "
                     f"new files; {counts.get('species_gone', 0):,} gone, {counts.get('species_new', 0):,} new.")
    if "links_before" in c:
        lines.append(f"- Dataset to species links (names linked to a species): {c['links_before']:,} now on the "
                     f"site, {c['links_now']:,} in the new files; {counts.get('links_lost', 0):,} lost "
                     f"({c.get('links_lost_relinked', 0):,} of them because the key moved and the name now "
                     f"links to the new key), {counts.get('links_gained', 0):,} gained.")
        lines.append(f"- Names matched last month but not this month: {counts.get('names_unmatched_now', 0):,}.")
    extra = c.get("extra_in_current", [])
    if extra:
        lines.append(f"- backend/data/api also holds {len(extra)} file(s) the API does not read (older copies "
                     f"such as {extra[0]}). They are not copied into the new folder; after --install they "
                     f"are only in the backup folder.")
    for note in c.get("notes", []):
        lines.append(f"- {note}")
    lines.append("")


def section_api(run, lines):
    lines.append("## Will the API start?")
    lines.append("")
    path = run.path("api_check.json")
    if not path.exists():
        lines += ["Not checked yet (step 6).", ""]
        return
    c = read_json(path)
    if c.get("ok"):
        lines.append(f"**Yes.** The API's start-up checks (api/db.py and the start-up of api/main.py) pass on "
                     f"{run.candidate}. /api/meta would give {number_text(c.get('species'))} species and "
                     f"{number_text(c.get('records'))} records.")
    else:
        lines.append(f"**No.** These start-up checks fail on {run.candidate}:")
        lines.append("")
        for problem in c.get("problems", []):
            lines.append(f"- {problem}")
    if c.get("reserves"):
        lines.append("")
        lines.append(f"The reserve layer would be off: {c['reserves']}")
    lines.append("")


def section_review(run, lines, review):
    lines.append("## To review")
    lines.append("")
    lines.append("Each list's CSV is in to_review/. An empty list is written as \"none\".")
    lines.append("")
    for item, count, note in review:
        if count is None:
            lines.append(f"- {item.title}: {note}.")
        elif count == 0:
            lines.append(f"- {item.title}: none.")
        else:
            lines.append(f"- {item.title}: **{count:,}**, in to_review/{item.name}.csv. {item.action}")
    compare = read_json(run.path("compare.json")) if run.path("compare.json").exists() else None
    for name, title, action in COMPARE_LISTS:
        if compare is None:
            lines.append(f"- {title}: not checked yet (step 7).")
        elif name == "links_lost_no_key_now" and name not in compare.get("counts", {}) \
                and "links_lost" in compare.get("counts", {}):
            lines.append(f"- {title}: not made (this run's step 7 ran before this list existed); run step 7 "
                         f"again to get it: {run.resume_line(STEP_BY_NAME['compare'])}")
        elif name not in compare.get("counts", {}):
            lines.append(f"- {title}: not compared (the current file is missing).")
        elif compare["counts"][name] == 0:
            lines.append(f"- {title}: none.")
        else:
            lines.append(f"- {title}: **{compare['counts'][name]:,}**, in to_review/{name}.csv. {action}")
            if name == "links_lost_no_key_now":
                lines += no_key_table(run)
    samples = [p for p in (run.path("lunaris", "report", "sample30.csv"), run.path("dataone", "report",
                                                                                   "sample30.csv")) if p.exists()]
    if samples:
        lines.append("- A sample of 30 linked names per catalogue, for a glance: "
                     + " and ".join(str(p.relative_to(run.dir)) for p in samples) + ".")
    lines.append("")


def no_key_table(run, limit=NO_KEY_TABLE_ROWS):
    """The first rows of to_review/links_lost_no_key_now.csv as a table,
    to read without opening the CSV."""
    path = run.path("to_review", "links_lost_no_key_now.csv")
    if not path.exists():
        return []
    rows = read_csv(path)
    out = ["", f"  The first {min(limit, len(rows))} of {len(rows)}:" if len(rows) > limit
           else f"  All {len(rows)}:", "",
           "  | Name as written | Datasets losing it | Old key | Old species name | Why | Catalogue | Dataset |",
           "  |---|---|---|---|---|---|---|"]
    for r in rows[:limit]:
        out.append("  | " + " | ".join(md_cell(r.get(c, "")) for c in (
            "name_as_written", "datasets_lost_for_this_name", "old_specieskey", "old_species_name", "why",
            "catalogue", "title")) + " |")
    out.append("")
    return out


def section_problems(run, lines):
    lines.append("## Problems met")
    lines.append("")
    found = False
    for step in STEPS:
        found_lines = warning_lines(run, step)
        if not found_lines:
            continue
        found = True
        lines.append(f"- Step {step.number} {step.name} ({len(found_lines)} line(s)):")
        for line in found_lines[:WARNING_LINES_PER_STEP]:
            lines.append(f"    - `{line[:300]}`")
        if len(found_lines) > WARNING_LINES_PER_STEP:
            lines.append(f"    - and {len(found_lines) - WARNING_LINES_PER_STEP} more, in {run.log_path(step)}")
    if not found:
        lines.append("None.")
    lines.append("")


def installed_here(run):
    """True when the install is this run's last step that ran: install.json
    says it ended, and 08_install.done is still there (a run that goes on
    from an earlier step deletes it)."""
    path = run.path("install.json")
    return (path.exists() and bool(read_json(path).get("ended"))
            and run.done_path(INSTALL).exists())


def print_next(run):
    """The last lines of a run that ended well: what to do next."""
    run.say(f"Ended well. Report: {run.dir / 'report.md'}")
    if installed_here(run):
        install = read_json(run.path("install.json"))
        run.say("")
        run.say("Installed. What to do next:")
        for line in next_lines():
            run.say("  " + line)
        run.say("")
        run.say("To undo the install, from the repository's top folder:")
        for line in install["undo"]:
            run.say("  " + line)
    else:
        run.say("Read the report's \"To review\", then install the new files with:")
        run.say("  " + run.install_line())


def section_next(run, lines):
    lines.append("## Next steps")
    lines.append("")
    install = read_json(run.path("install.json")) if run.path("install.json").exists() else None
    status = run.info.get("status")
    if installed_here(run):
        lines.append(f"Installed on {install['ended']}:")
        lines.append("")
        lines.append(f"- {install['api_dir']} was moved to {install['backup']}.")
        lines.append(f"- {run.candidate} was copied to {install['api_dir']}.")
        lines.append(f"- {', '.join(install.get('hex_copied', []))} were copied into "
                     f"{install['frontend_data_dir']}; the old ones are in "
                     f"{Path(install['backup']) / 'frontend_public_data'}.")
        lines.append("")
        lines += next_lines()
        lines.append("")
        lines.append("To undo the install, from the repository's top folder (also written in UNDO.txt in "
                     "the backup folder):")
        lines.append("")
        lines += ["```"] + install.get("undo", []) + ["```", ""]
    elif install and install.get("moved") and not install.get("ended"):
        lines.append(f"**The install stopped halfway.** The old files are in {install['backup']}; see "
                     f"install.json. Put them back with the undo lines in the backup folder's UNDO.txt, "
                     f"or ask for help.")
        lines.append("")
    elif status == "ended well":
        lines.append("Read \"To review\" first. When you are happy with the new files, install them (this "
                     f"moves backend/data/api to backend/data/api_backup_<today> and puts the new files in "
                     f"place):")
        lines.append("")
        lines += ["```", run.install_line(), "```", ""]
        lines.append("Then the install prints what to do next: a look at the site on this laptop, the commit "
                     "of the four overview map files, and the deploy (Part 3).")
        lines.append("")
        if install and install.get("ended"):
            lines.append(f"Note: this run's files were installed once already, on {install['ended']} (backup "
                         f"{install['backup']}); steps were run again after that, so step 7 compared with "
                         f"those installed files.")
            lines.append("")
        check = read_json(run.path("hand_list_check.json")) if run.path("hand_list_check.json").exists() else {}
        if check.get("with_name_check") and check.get("after_name_check_sha256") != sha256(MANUAL_LIST):
            lines.append("The name check (L11b) wrote its results into the run's copy of the hand-checked "
                         "list. To keep them, copy it back into git and commit it:")
            lines.append("")
            lines += ["```", f"cp {shell_path(run.manual)} {shell_path(MANUAL_LIST)}",
                      f"cp {shell_path(run.path('name_check', NAME_CHECK_CACHE.name))} "
                      f"{shell_path(NAME_CHECK_CACHE)}", "```", ""]
    else:
        lines.append("Nothing can be installed until the run ends well (see the top of this report).")
        lines.append("")


def write_report(run):
    if run.dry_run:
        return
    review = rebuild_review_lists(run)
    lines = ["# Monthly dataset links update", ""]
    section_summary(run, lines)
    section_steps(run, lines)
    section_site_files(run, lines)
    section_compare(run, lines)
    section_api(run, lines)
    section_review(run, lines, review)
    section_problems(run, lines)
    section_next(run, lines)
    text = shown("\n".join(lines) + "\n").replace("—", ",")
    tmp = run.path("report.md.partial")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(run.path("report.md")))


# ---------------------------------------------------------------------------
# Setting up and running


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Part 2 of the monthly update, on the laptop: rebuild the dataset to species links "
        "against this month's site files, assemble a new backend/data/api in a run folder, check the API "
        "would start on it, compare it with the current one and write a report (RUN/report.md). Nothing "
        "outside the run folder changes without --install. Steps: "
        + "; ".join(f"{s.number} {s.name}" for s in STEPS) + ".")
    parser.add_argument("--site-files", metavar="FOLDER",
                        help="The site_files folder of a Part 1 run, copied to this laptop (with "
                        "MANIFEST.txt). Required for a new run.")
    resume = parser.add_argument_group("going on with an existing run")
    resume.add_argument("--run-dir", help="An existing run folder (backend/data/monthly_links/YYYY-MM-DD).")
    resume.add_argument("--from-step", type=int,
                        help="With --run-dir: start again at this step (1 to 8). Default: the first step "
                        "without a .done file.")
    parser.add_argument("--with-name-check", metavar="NAME",
                        help="Also run L11b (check_dataset_species_names.py) in step 2, on the run's copy "
                        "of the hand-checked list, with --checked-by NAME. It asks GBIF's API. Needed only "
                        "when rows were added to dataset_species_names_manual.csv (the report says so).")
    parser.add_argument("--install", action="store_true",
                        help="After steps 1 to 7 end well: move backend/data/api to "
                        "backend/data/api_backup_YYYY-MM-DD, copy the new folder in its place, and copy "
                        "the four bc_hex_r*.csv.gz into frontend/public/data/.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the run folder and every command, in order; run nothing and write "
                        "nothing.")
    args = parser.parse_args(argv)
    if args.from_step is not None and not args.run_dir:
        parser.error("--from-step needs --run-dir")
    if args.from_step is not None and args.from_step not in STEP_BY_NUMBER:
        parser.error(f"--from-step must be 1 to {len(STEPS)}")
    if args.run_dir and args.site_files:
        parser.error("--run-dir goes on with the run's own site files; don't give --site-files with it")
    if not args.run_dir and not args.site_files:
        parser.error("give --site-files FOLDER (a new run) or --run-dir FOLDER (go on with a run)")
    if args.with_name_check is not None and not args.with_name_check.strip():
        parser.error("--with-name-check needs the name of the person running the check")
    return args


def new_run_dir(today=None):
    today = today or dt.date.today().isoformat()
    base = Path(RUNS_ROOT) / today
    candidate, number = base, 1
    while candidate.exists():
        number += 1
        candidate = base.with_name(f"{today}_{number}")
    return candidate


def new_run(args):
    site = Path(os.path.expanduser(args.site_files)).resolve()
    if not site.is_dir():
        raise SystemExit(f"The site files folder does not exist: {site}")
    info = {"started": now_text(), "status": "running", "site_files": str(site),
            "options": {"with_name_check": args.with_name_check, "install": args.install}, "steps": {}}
    return Run(new_run_dir(), info, dry_run=args.dry_run)


def existing_run(args):
    run_dir = Path(os.path.expanduser(args.run_dir)).resolve()
    info_path = run_dir / "run_info.json"
    if not info_path.exists():
        raise SystemExit(f"{info_path} not found: is {run_dir} a run folder made by this script?")
    info = read_json(info_path)
    options = info.setdefault("options", {})
    if args.with_name_check is not None:
        options["with_name_check"] = args.with_name_check
    options["install"] = args.install
    return Run(run_dir, info, dry_run=args.dry_run)


def start_step(run, args):
    if args.from_step:
        return args.from_step
    for step in STEPS:
        if step.name == "install" and not run.option("install"):
            return None
        if not run.done_path(step).exists():
            return step.number
    return None


def print_plan(run, first):
    say = run.say
    say("Dry run: nothing is run and nothing is written.")
    say("")
    say(f"Run folder:  {run.dir}" + ("" if run.dir.exists() else " (would be made)"))
    say(f"Site files:  {run.site}")
    say(f"Hand list:   {MANUAL_LIST} (copied to {run.manual})")
    say(f"Name check:  " + (f"yes, L11b with --checked-by {run.option('with_name_check')!r} (asks GBIF's API)"
                            if run.option("with_name_check") else "no (--with-name-check not given)"))
    say(f"Install:     " + ("yes, after step 7 if every check passes" if run.option("install")
                            else "no (--install not given)"))
    say("")
    say(f"Steps, in order, from step {first} (each step script runs from {BACKEND_DIR}):")
    for step in STEPS:
        if step.number < first:
            continue
        say("")
        say(f"{step.number} {step.name}: {step.title}")
        say(f"   log: {run.log_path(step)}")
        if step.name == "site_files":
            say(f"   checks every file of {run.site / 'MANIFEST.txt'} (size and sha256) and that the 8 site "
                f"files are there: " + ", ".join(SITE_FILE_NAMES))
            continue
        if step.name == "lunaris_match":
            say(f"   first copies the hand list to {run.manual} and checks its keys against {run.card}")
        if step.name == "api_candidate":
            say(f"   puts together {run.candidate}:")
            for name, source, where in candidate_sources(run):
                say(f"     {name} <- {source}")
            say("   then runs the API's start-up checks on it (api/db.py open_data and the start-up of "
                "api/main.py), without a server")
            continue
        if step.name == "compare":
            say(f"   compares {run.candidate} with {API_DIR} and the four bc_hex_r*.csv.gz with "
                f"{FRONTEND_DATA_DIR}; writes compare.json and to_review/*.csv")
            continue
        if step.name == "install":
            if run.option("install"):
                say(f"   moves {API_DIR} to {backup_dir()}, copies {run.candidate} to {API_DIR}, and "
                    f"copies the four bc_hex_r*.csv.gz into {FRONTEND_DATA_DIR} (the old ones into the "
                    f"backup folder)")
            else:
                say("   not run: --install not given")
            continue
        for argv, _ in run.commands(step):
            say("   " + command_text(argv))
    say("")
    say(f"Report: {run.dir / 'report.md'} (written after every step)")


def run_steps(run, first):
    failed = None
    for step in STEPS:
        if step.number < first:
            continue
        if step.name == "install" and not run.option("install"):
            run.mark(step, "not asked")
            break
        if failed is not None and not (failed.name == "api_candidate" and step.name == "compare"):
            break
        run.info["current_step"] = step.number
        run.mark(step, "running", started=now_text())
        write_report(run)
        run.say("")
        run.say(f"=== Step {step.number} {step.name}: {step.title}  ({now_text()})")
        started = time.time()
        try:
            result = STEP_ACTIONS[step.name](run, step) or {}
        except Exception as error:
            seconds = time.time() - started
            reason = str(error) if isinstance(error, StepFailed) else f"{type(error).__name__}: {error}"
            run.mark(step, "failed", seconds=seconds, reason=reason)
            run.say(f"FAILED at step {step.number} {step.name}: {reason}")
            if failed is None:
                failed = step
                run.info["stop"] = {"step": step.name, "step_number": step.number, "reason": reason}
            write_report(run)
            continue
        seconds = time.time() - started
        run.mark(step, "passed", seconds=seconds, key_numbers=result.get("key_numbers"),
                 commands=result.get("commands"))
        run.write_done(step, seconds, result.get("commands") or ())
        run.say(f"passed in {duration_text(seconds)}")
        write_report(run)

    run.info["ended"] = now_text()
    run.info["status"] = "failed" if failed else "ended well"
    if not failed:
        run.info.pop("stop", None)
    run.save()
    write_report(run)
    run.say("")
    if failed:
        run.say(f"Report: {run.dir / 'report.md'}")
        run.say("To go on once the cause is fixed:")
        run.say("  " + run.resume_line(failed))
        run.say(RESUME_NOTE)
        return EXIT_FAILED
    print_next(run)
    return EXIT_ENDED_WELL


def main(argv=None):
    args = parse_args(argv)
    run = existing_run(args) if args.run_dir else new_run(args)
    first = start_step(run, args)
    if first is None:
        run.say(f"Every step of {run.dir} has ended well already; nothing to do. To run steps again, "
                f"give --from-step.")
        print_next(run)
        return EXIT_ENDED_WELL
    missing = [s for s in STEPS if s.number < first and not run.done_path(s).exists()]
    if missing:
        raise SystemExit(f"Cannot start at step {first}: these earlier steps have no .done file in "
                         f"{run.dir / 'steps'}: " + ", ".join(s.label for s in missing)
                         + f". Start at step {missing[0].number} instead.")
    if args.dry_run:
        print_plan(run, first)
        return EXIT_ENDED_WELL
    for folder in ("steps", "logs", "to_review"):
        run.path(folder).mkdir(parents=True, exist_ok=True)
    for step in STEPS:
        if step.number >= first and run.done_path(step).exists():
            run.done_path(step).unlink()
    run.info["status"] = "running"
    run.info.pop("ended", None)
    run.info.pop("stop", None)
    run.save()
    run.say(f"Run folder: {run.dir}")
    return run_steps(run, first)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as stop:
        if isinstance(stop.code, str):
            sys.exit(shown(stop.code))
        raise
