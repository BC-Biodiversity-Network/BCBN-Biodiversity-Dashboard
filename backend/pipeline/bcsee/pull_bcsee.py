"""
What it does: Downloads the province's full BCSEE list and saves it as
  one clean table of every species and community with its status.
When to run: Every month, step 8 of the monthly update, with --refresh
  (without it, the copy already on disk is used again).
Input:
  - SummaryExportAll.xlsx from www.env.gov.bc.ca, or, without
    --refresh, the copy already in --data-dir/bcsee_raw/.
Output: in --data-dir.
  - bcsee_raw/SummaryExportAll.xlsx: the province's file. Read again by
    this script's next run without --refresh.
  - bcsee_raw/SummaryExportAll.download.json: where and when the file
    was downloaded, the website's Last-Modified header, and the file's
    size and sha256. Written with every download; read again by a run
    that reuses the copy on disk.
  - bcsee_status.parquet: one row per species or community. Read by
    match_bcsee_gbif.py (step 9), build_bcsee_status_display.py
    (step 10) and check_sensitive_records.py.
Rules:
  1. Saves nothing, and ends with status 1, if what comes back is not
     an Excel file.
  2. Finds the data sheet by its first row, not its name: the one sheet
     whose first row holds every heading in REQUIRED. Stops, listing
     every sheet with its first cells and the headings it lacks, if no
     sheet or more than one sheet does.
  3. Stops if a column in REQUIRED (every column a later step or the
     site reads) is missing or has no value in any row, or if two
     headings tidy to the same name.
  4. Drops rows with no Element Code; stops if an Element Code appears
     twice.
  5. Cleans every cell: odd spaces become plain ones, dates lose the
     midnight time, and empty cells become blank.
  6. source_generated (the date the province made the file) comes from
     the "Generated <date>" line of the Metadata sheet. If the file has
     no Metadata sheet, or no such line, it comes from the website's
     Last-Modified header saved at download, with a WARNING; if neither
     is known it is empty, with a WARNING. source_generated_from says
     which: "Metadata sheet", "website Last-Modified", or empty.
  7. Warns, without stopping, if the province made its copy more than
     180 days ago.
  8. pulled_on is the day the script ran, even when it used a copy
     downloaded earlier.
Details: below.

Pull the current BC Species and Ecosystems Explorer list into one table.

BCSEE is the province's list of every species and ecological community it
tracks, with each one's conservation status (red, blue or yellow list,
provincial and global ranks, federal listings). It is a species list, not
observation data: one row is one species, with no locations or dates seen.

The province publishes a ready-made copy of the whole list at a fixed web
address, "Summary Export All". It is the same 93 columns you get by exporting
from the BCSEE website by hand, and when checked against a hand export on
2026-09-26 the names and conservation statuses matched for every species.
Using the fixed copy means no clicking through the website, so this script
can be rerun whenever a fresh copy is wanted.

The copy is not live. The province regenerates it from time to time. Up to
September 2026 the file had two sheets, "summaryExport" (the data) and
"Metadata" (the search criteria, the licence line and a "Generated <date>"
line). The copy of 29 October 2026 has one sheet, "summaryExport (22)",
with the same 93 columns and no Metadata sheet. So the data sheet is found
by its headings, and when there is no Metadata sheet the date is the
website's Last-Modified date instead (the day the file on the website last
changed, which is close to, but not written by the province as, the day it
was made). Either date is kept in the output with where it came from, so
anyone using the table can see how old it is.

One thing the Excel file loses: the website shows many dates as a month only,
like "Apr 2019", but the Excel file stores them as full dates on the first of
the month, "2019-04-01". So a day of 01 in a date column may just mean the
province only recorded the month.

Output:
    bcsee_status.parquet   one row per species or community, all 93 columns
                           with tidy names, plus four added columns: where
                           the data came from (source), the date the province
                           made the file (source_generated), where that date
                           came from (source_generated_from: "Metadata
                           sheet", "website Last-Modified" or empty), and the
                           date this script ran (pulled_on). That is the
                           download date only when the run downloaded the
                           file: a run without --refresh that finds a copy on
                           disk uses that copy and still writes today's date.

Usage:
    python pull_bcsee.py
    python pull_bcsee.py --data-dir ~/Desktop/BCBN/Results
    python pull_bcsee.py --refresh
"""

import argparse
import datetime as dt
import email.utils
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import duckdb
import pandas as pd
import requests


SOURCE_URL = "https://www.env.gov.bc.ca/atrisk/help/SummaryExportAll.xlsx"
HEADERS = {"User-Agent": "BCBN-Dashboard (UBC Biodiversity Research Centre)"}

# The sheet with the "Generated <date>" line, when the file has one: named
# "Metadata" up to September 2026 (a "Metadata (2)" is accepted too). The
# data sheet is found by its headings instead (find_sheets), since its name
# changed from "summaryExport" to "summaryExport (22)" in October 2026.
INFO_SHEET = re.compile(r"^Metadata( \(\d+\))?$", re.IGNORECASE)

# Where source_generated came from (the source_generated_from column).
FROM_METADATA = "Metadata sheet"
FROM_LAST_MODIFIED = "website Last-Modified"

# Every column of bcsee_status.parquet that this script, a later step or
# the site reads, after tidy_name has been applied. Every other column is
# kept too, but these must be there and must have a value in some row: if
# the province renames or empties one, the run stops naming it, instead of
# a later step turning it into empty cells.
#   this script (checks and report):      element_code, scientific_name,
#                                         bc_list, prov_status,
#                                         global_status, name_category
#   match_bcsee_gbif.py (step 9):         element_code, scientific_name,
#                                         classification_level, name_category,
#                                         kingdom, phylum, class, order, family
#   build_bcsee_status_display.py         element_code, scientific_name,
#     (step 10), and through its table    bc_list, english_name,
#     the API, the species card and the   classification_level, cosewic,
#     CSV exports (cosewic, sara columns) cosewic_date, sara_schedule,
#                                         sara_status, sara_date
#   gbif/check_sensitive_records.py:      element_code, bc_list,
#                                         sara_schedule, cosewic
# (source_generated and pulled_on, also read by step 10, are added by this
# script.)
REQUIRED = ["element_code", "scientific_name", "bc_list",
            "prov_status", "global_status", "name_category",
            "classification_level", "kingdom", "phylum", "class", "order", "family",
            "english_name",
            "cosewic", "cosewic_date", "sara_schedule", "sara_status", "sara_date"]

# If the province's copy is older than this, the script still runs but says
# so loudly. Statuses change a few times a year, so a copy this old may be
# missing recent changes.
STALE_AFTER_DAYS = 180


def download(path, refresh):
    """
    Fetch the province's file, unless a copy is already on disk.

    An Excel file is really a zip archive, and every zip file begins with the
    two letters "PK". Checking for them catches the case where the website
    hands back an error page instead of the file, which would otherwise
    surface later as a confusing message from the Excel reader.
    """
    if path.exists() and not refresh:
        print(f"  using the copy already here: {path} "
              f"({path.stat().st_size / 1e6:.1f} MB)")
        print("  add --refresh to download it again")
        return True

    print(f"  downloading {SOURCE_URL}")
    r = requests.get(SOURCE_URL, headers=HEADERS, timeout=300)
    r.raise_for_status()
    if not r.content.startswith(b"PK"):
        print("  what came back is not an Excel file, so nothing was saved")
        print(f"  it starts with: {r.content[:80]!r}")
        return False

    # Save under a temporary name first and rename at the end, so a download
    # that dies halfway never leaves a broken file behind with the real name.
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".partial")
    tmp.write_bytes(r.content)
    os.replace(tmp, path)
    print(f"  saved {path} ({path.stat().st_size / 1e6:.1f} MB)")
    modified = r.headers.get("Last-Modified")
    if modified:
        print(f"  the website says the file was last changed {modified}")
    else:
        print("  the website sent no Last-Modified header")
    write_download_info(path, modified)
    return True


def download_info_path(path):
    """The small JSON saved next to the downloaded file."""
    return path.with_name(path.stem + ".download.json")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_download_info(path, modified):
    """
    Save where and when the file was downloaded and the website's
    Last-Modified header (None if it sent none), with the file's size and
    sha256, so a later run that reuses this copy can still read the header
    and can tell if the file was replaced since.
    """
    info = {"url": SOURCE_URL,
            "last_modified": modified,
            "downloaded_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "file": path.name,
            "size_bytes": path.stat().st_size,
            "sha256": sha256(path)}
    target = download_info_path(path)
    tmp = target.with_suffix(target.suffix + ".partial")
    tmp.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    print(f"  saved {target.name} (download time and Last-Modified)")


def read_download_info(path):
    """
    Return what write_download_info saved for this copy, or None if there
    is no such file, it cannot be read, or it belongs to another file (the
    sha256 differs, for example after a copy was put there by hand).
    """
    target = download_info_path(path)
    if not target.exists():
        print(f"  no {target.name} next to the file, so the website's Last-Modified date "
              f"is not known for this copy")
        return None
    try:
        info = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"  WARNING: {target.name} cannot be read ({error}); it is not used")
        return None
    if info.get("sha256") != sha256(path):
        print(f"  WARNING: {target.name} was saved for another copy of {path.name} (its sha256 "
              f"differs), so its Last-Modified date is not used")
        return None
    return info


def last_modified_date(text):
    """
    Turn a Last-Modified header such as "Thu, 29 Oct 2026 17:02:02 GMT"
    into its date in UTC (2026-10-29). Returns None if it cannot be read.
    """
    if not text:
        return None
    try:
        when = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None
    if when is None:
        return None
    if when.tzinfo is not None:
        when = when.astimezone(dt.timezone.utc)
    return when.date()


def first_cells(row, n=6):
    """The first n non-empty cells of a sheet's first row, as text."""
    return [str(c) for c in row if not pd.isna(c) and str(c).strip()][:n]


def find_sheets(path):
    """
    Return (data sheet name, Metadata sheet name or None).

    The data sheet is the one sheet whose first row holds every heading in
    REQUIRED (after tidy_name). Stops if no sheet or more than one sheet
    does, listing every sheet with its first cells, and, when none does,
    the required headings each sheet lacks, so a renamed column shows by
    name.
    """
    with pd.ExcelFile(path) as book:
        names = list(book.sheet_names)
        tops = {}
        for name in names:
            top = pd.read_excel(book, sheet_name=name, header=None, nrows=1, dtype=str)
            tops[name] = [] if top.empty else list(top.iloc[0])
    lacking = {name: [c for c in REQUIRED
                      if c not in {tidy_name(h) for h in row if not pd.isna(h)}]
               for name, row in tops.items()}
    data = [name for name in names if not lacking[name]]

    def listing(with_lacking):
        lines = []
        for name in names:
            line = f"    sheet {name!r}: first cells {first_cells(tops[name])}"
            if with_lacking:
                line += f"; lacks {lacking[name]}"
            lines.append(line)
        return "\n".join(lines)

    print(f"  sheets in {path.name}: {names}")
    if len(data) != 1:
        if not data:
            problem = ("no sheet has every heading this script needs in its first row. "
                       "The province may have renamed a column or moved the header row")
        else:
            problem = (f"{len(data)} sheets look like the data sheet ({data}), so it is not "
                       f"clear which one to read")
        raise ValueError(f"{path.name}: {problem}. Every sheet:\n{listing(not data)}\n"
                         f"Needed headings (tidied): {REQUIRED}")
    info = [name for name in names if name != data[0] and INFO_SHEET.match(name.strip())]
    print(f"  data sheet: {data[0]!r}; Metadata sheet: {info[0]!r}" if info
          else f"  data sheet: {data[0]!r}; no Metadata sheet")
    return data[0], (info[0] if info else None)


def find_generated_date(path, info_sheet, download_info):
    """
    Return (date the province made this copy or None, where it came from
    or None): from the Metadata sheet if it has a Generated line, else
    from the website's Last-Modified header saved at download (with a
    WARNING), else (None, None) with a WARNING.
    """
    if info_sheet:
        generated = read_generated_date(path, info_sheet)
        if generated:
            return generated, FROM_METADATA
        why = f"its {info_sheet} sheet has no \"Generated <date>\" line"
    else:
        why = "it has no Metadata sheet"
    header = (download_info or {}).get("last_modified")
    modified = last_modified_date(header)
    if modified:
        print(f"  WARNING: {path.name}: {why}, so the date the province made it "
              f"(source_generated) is taken from the website's Last-Modified header: "
              f"{modified} ({header}).")
        return modified, FROM_LAST_MODIFIED
    known = (f"the saved Last-Modified header ({header!r}) cannot be read" if header
             else "no website Last-Modified date is known for this copy")
    print(f"  WARNING: {path.name}: {why}, and {known}, so the date the province made it "
          f"is unknown.")
    return None, None


def read_generated_date(path, sheet):
    """
    Find the date the province made this copy, from the file's Metadata sheet.

    The sheet holds a line like "Generated May 5 2026". If the wording ever
    changes and no date can be found, this returns None rather than
    guessing.
    """
    info = pd.read_excel(path, sheet_name=sheet, header=None, dtype=str)
    if info.empty:
        return None
    for cell in info[0].dropna():
        found = re.search(r"Generated\s+([A-Za-z]+\s+\d{1,2},?\s+\d{4})", cell)
        if found:
            text = found.group(1).replace(",", "")
            for fmt in ("%B %d %Y", "%b %d %Y"):
                try:
                    return dt.datetime.strptime(text, fmt).date()
                except ValueError:
                    pass
    return None


def tidy_name(name):
    """
    Turn a column heading into a short lowercase name with underscores.

    For example "Class (English)" becomes "class_english" and
    "Habitats (Type / Subtype / Dependence)" becomes
    "habitats_type_subtype_dependence". Anything that is not a letter or a
    digit becomes a single underscore.
    """
    name = re.sub(r"[^0-9a-zA-Z]+", "_", str(name)).strip("_")
    return name.lower()


def tidy_value(value):
    """
    Clean one cell so the same thing is always written the same way.

    Three things are fixed. Non-breaking spaces, which look like normal
    spaces but do not match them, become normal spaces. Runs of spaces and
    line breaks become a single space. Dates, which the Excel reader turns
    into "2020-03-01 00:00:00", lose the meaningless midnight on the end.
    An empty cell becomes a true blank rather than an empty string.
    """
    if pd.isna(value):
        return None
    # "\xa0" is a no-break space; it becomes a plain space.
    text = str(value).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^(\d{4}-\d{2}-\d{2}) 00:00:00$", r"\1", text)
    return text or None


def read_species(path, sheet):
    """
    Read the species sheet (found by find_sheets) and put it into a clean,
    predictable shape.

    Everything is read as text on purpose. Letting the reader guess types
    means a code like "0010" can turn into the number 10, and the guesses
    change between pandas versions. Text in, text out avoids both.

    Rows with no Element Code are dropped: the province's file has a couple
    of blank lines in it, and a species with no code cannot be linked to
    anything anyway.
    """
    frame = pd.read_excel(path, sheet_name=sheet, dtype=str)
    before = len(frame)

    names = [tidy_name(c) for c in frame.columns]
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        raise ValueError(f"two headings became the same name: {repeated}")
    frame.columns = names

    # Check before doing anything else, so a renamed column produces a clear
    # message instead of an error deep inside pandas.
    missing = [c for c in REQUIRED if c not in frame.columns]
    if missing:
        raise ValueError(
            f"{path.name} is missing columns this script needs: {missing}. "
            f"The province may have renamed them. Open the file and check "
            f"its header row.")

    frame = frame.apply(lambda col: col.map(tidy_value))
    frame = frame[frame["element_code"].notna()].copy()
    print(f"  read {before:,} rows, kept {len(frame):,} "
          f"(dropped {before - len(frame)} with no Element Code)")

    # A column that is there but blank in every row would reach the site as
    # empty cells just like a missing one, so it stops the run too.
    empty = [c for c in REQUIRED if frame[c].isna().all()]
    if empty:
        raise ValueError(
            f"{path.name}: these columns this script needs have no value in any row: {empty}. "
            f"The province may have emptied or moved them. Open the file and check.")
    print(f"  {len(frame.columns)} columns; all {len(REQUIRED)} needed columns are there "
          f"and have values")

    dupes = frame["element_code"][frame["element_code"].duplicated()]
    if len(dupes):
        raise ValueError(f"these Element Codes appear more than once: "
                         f"{sorted(dupes.unique())[:10]}")
    return frame


def plain_text_columns(frame):
    """
    Return a copy of the table with every text column in the oldest,
    most widely understood text format, and blanks as true blanks.

    pandas 3 stores text in a new format. Older copies of DuckDB, like the
    0.10.3 on the lab server, do not recognise it and stop with "Data type
    'str' not recognized". Converting text columns back to the old general
    format first lets any DuckDB version read the table.
    """
    out = frame.copy()
    for col in out.columns:
        if pd.api.types.is_string_dtype(out[col].dtype):
            values = out[col].astype(object)
            out[col] = values.where(values.notna(), None)
    return out


def write_parquet(frame, path):
    """
    Write the table, and do it so a failed run cannot leave a broken file.

    The table goes to a temporary file first and is renamed only once it is
    complete. A rename either happens or it does not, so the output is
    always a whole file from some run, never half of one.
    """
    tmp = path.with_suffix(path.suffix + ".partial")
    con = duckdb.connect()
    con.register("staging", plain_text_columns(frame))
    con.execute(f"COPY (SELECT * FROM staging) TO '{tmp}' "
                f"(FORMAT PARQUET, COMPRESSION ZSTD)")
    con.close()
    os.replace(tmp, path)
    print(f"  wrote {path} ({len(frame):,} rows, "
          f"{path.stat().st_size / 1e6:.1f} MB)")


def date_line(generated, generated_from):
    """The line giving source_generated and where it came from. The
    monthly script reads it from the log for its report."""
    return (f"  BCSEE export date (source_generated): {generated or 'unknown'}, "
            f"from: {generated_from or 'nowhere (unknown)'}")


def report(frame, generated, generated_from=None):
    """Print enough of the result that a problem with it would be visible."""
    print()
    print("=" * 70)
    print("RESULT")
    print("=" * 70)
    print()
    print(f"  {len(frame):,} species and communities, "
          f"{len(frame.columns)} columns")
    print(date_line(generated, generated_from))
    if generated:
        age = (dt.date.today() - generated).days
        made = ("the province made this copy on" if generated_from == FROM_METADATA
                else "the file on the website last changed on")
        print(f"  {made} {generated} ({age} days ago)")
        if age > STALE_AFTER_DAYS:
            print(f"  WARNING: that is more than {STALE_AFTER_DAYS} days old. "
                  f"Recent status changes may be missing.")
    else:
        print("  WARNING: could not find the date the province made this copy")
    print()
    print("  by BC list")
    for value, n in frame["bc_list"].value_counts(dropna=False).items():
        print(f"    {str(value):16s} {n:7,}")
    print()
    print("  by kind")
    for value, n in frame["name_category"].value_counts(dropna=False).items():
        print(f"    {str(value)[:40]:42s} {n:7,}")


def main(argv=None):
    """Download the province's copy, clean it, and write one table."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default="/home/songyanf/bcbn/data",
                        help="Where the download and the output go. Defaults "
                             "to the server's data folder, like the other "
                             "pipeline scripts. Not inside the repo.")
    parser.add_argument("--refresh", action="store_true",
                        help="Download the file again even if a copy is "
                             "already on disk.")
    args = parser.parse_args(argv)

    data = Path(args.data_dir).expanduser()
    raw = data / "bcsee_raw" / "SummaryExportAll.xlsx"

    print("=" * 70)
    print("DOWNLOAD")
    print("=" * 70)
    print()
    if not download(raw, args.refresh):
        return 1

    print()
    print("=" * 70)
    print("READ AND CLEAN")
    print("=" * 70)
    print()
    try:
        data_sheet, info_sheet = find_sheets(raw)
        generated, generated_from = find_generated_date(raw, info_sheet,
                                                        read_download_info(raw))
        frame = read_species(raw, data_sheet)
    except ImportError:
        print("  reading Excel files needs the openpyxl package:")
        print("      pip install openpyxl")
        return 1

    frame["source"] = "BCSEE Summary Export All"
    frame["source_generated"] = generated.isoformat() if generated else None
    frame["source_generated_from"] = generated_from
    frame["pulled_on"] = dt.date.today().isoformat()

    print()
    write_parquet(frame, data / "bcsee_status.parquet")
    report(frame, generated, generated_from)
    return 0


if __name__ == "__main__":
    sys.exit(main())
