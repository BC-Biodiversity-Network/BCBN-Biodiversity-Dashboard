"""What it checks: That the BCSEE pull finds the data sheet by its headings,
  takes the export date from the Metadata sheet or, without one, from the
  website's Last-Modified header (with a WARNING and a column saying
  which), and stops on a missing or empty needed column or on two sheets
  that both look like data.
Tests: backend/pipeline/bcsee/pull_bcsee.py
Test data: tiny made-up Excel files in the old shape (sheets
  "summaryExport" and "Metadata") and the October 2026 shape (one sheet
  "summaryExport (22)"), written in the test's own folder. The download is
  faked; nothing is fetched.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_pull_bcsee.py
"""

import datetime as dt
import json
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

# The pipeline scripts are not a package; add their folder to the path the
# way the scripts themselves do.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline" / "bcsee"))
import pull_bcsee  # noqa: E402
import match_bcsee_gbif  # noqa: E402
import build_bcsee_status_display  # noqa: E402

LAST_MODIFIED = "Thu, 29 Oct 2026 17:02:02 GMT"

# The province's headings for every needed column, plus one more that no
# step reads, in the province's own spelling.
HEADINGS = ["Element Code", "Scientific Name", "English Name", "Classification Level",
            "Name Category", "Kingdom", "Phylum", "Class", "Order", "Family",
            "Global Status", "Prov Status", "BC List", "COSEWIC", "COSEWIC Date",
            "SARA Schedule", "SARA Status", "SARA Date", "Global Status Review Date"]

ROWS = [
    ["PDPIN010M0", "Abies amabilis", "amabilis fir", "Species", "Vascular Plant",
     "Plantae", "Tracheophyta", "Pinopsida", "Pinales", "Pinaceae",
     "G5", "S5", "Yellow", None, None, None, None, None, "2020-03-01 00:00:00"],
    ["ABNKC12060", "Accipiter cooperii", "Cooper's Hawk", "Species", "Vertebrate Animal",
     "Animalia", "Chordata", "Aves", "Accipitriformes", "Accipitridae",
     "G5", "S3S4B", "Blue", "Not at Risk (May 2000)", "2000-05-01", "1", "Special Concern",
     "2005-01-12", None],
    [None, None, None, None, None, None, None, None, None, None,
     None, None, None, None, None, None, None, None, None],
]

METADATA = [["Search Criteria: all"], ["Open Government License – BC"],
            ["Generated May 5 2026"]]


def species_frame(headings=HEADINGS, rows=ROWS):
    return pd.DataFrame(rows, columns=headings)


def write_xlsx(path, sheets):
    """sheets: {name: (frame, write the header row)}."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, (frame, header) in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False, header=header)
    return path


def old_shape(path):
    return write_xlsx(path, {"summaryExport": (species_frame(), True),
                             "Metadata": (pd.DataFrame(METADATA), False)})


def new_shape(path, frame=None):
    return write_xlsx(path, {"summaryExport (22)": (
        species_frame() if frame is None else frame, True)})


def raw_path(folder):
    return folder / "bcsee_raw" / "SummaryExportAll.xlsx"


def run_pull(folder, *extra):
    return pull_bcsee.main(["--data-dir", str(folder), *extra])


def read_output(folder):
    con = duckdb.connect()
    frame = con.execute(f"SELECT * FROM '{folder / 'bcsee_status.parquet'}'").df()
    con.close()
    return frame


# ---------------------------------------------------------------------------


def test_old_shape_takes_the_date_from_the_metadata_sheet(tmp_path, capsys):
    old_shape(raw_path(tmp_path))
    assert run_pull(tmp_path) == 0
    out = capsys.readouterr().out
    frame = read_output(tmp_path)
    assert len(frame) == 2  # the blank row is dropped
    assert set(frame["source_generated"]) == {"2026-05-05"}
    assert set(frame["source_generated_from"]) == {"Metadata sheet"}
    assert set(frame["pulled_on"]) == {dt.date.today().isoformat()}
    assert "data sheet: 'summaryExport'; Metadata sheet: 'Metadata'" in out
    assert "BCSEE export date (source_generated): 2026-05-05, from: Metadata sheet" in out
    # Only the usual warning that May 5 is more than 180 days ago.
    assert [line for line in out.splitlines() if "WARNING" in line] == [
        "  WARNING: that is more than 180 days old. Recent status changes may be missing."]
    # The columns stay in the province's order, the four added ones last.
    assert list(frame.columns[-4:]) == ["source", "source_generated",
                                        "source_generated_from", "pulled_on"]
    assert frame.loc[frame["element_code"] == "PDPIN010M0",
                     "global_status_review_date"].item() == "2020-03-01"


def test_new_shape_takes_the_date_from_last_modified_with_a_warning(tmp_path, capsys):
    raw = new_shape(raw_path(tmp_path))
    pull_bcsee.write_download_info(raw, LAST_MODIFIED)
    assert run_pull(tmp_path) == 0
    out = capsys.readouterr().out
    frame = read_output(tmp_path)
    assert set(frame["source_generated"]) == {"2026-10-29"}
    assert set(frame["source_generated_from"]) == {"website Last-Modified"}
    assert "data sheet: 'summaryExport (22)'; no Metadata sheet" in out
    warning = [line for line in out.splitlines() if "WARNING" in line]
    assert warning == [
        "  WARNING: SummaryExportAll.xlsx: it has no Metadata sheet, so the date the province "
        "made it (source_generated) is taken from the website's Last-Modified header: "
        f"2026-10-29 ({LAST_MODIFIED})."]
    assert "BCSEE export date (source_generated): 2026-10-29, from: website Last-Modified" in out
    assert "the file on the website last changed on 2026-10-29" in out


def test_metadata_sheet_without_generated_line_falls_back_to_last_modified(tmp_path, capsys):
    raw = write_xlsx(raw_path(tmp_path), {
        "summaryExport": (species_frame(), True),
        "Metadata": (pd.DataFrame([["Search Criteria: all"]]), False)})
    pull_bcsee.write_download_info(raw, LAST_MODIFIED)
    assert run_pull(tmp_path) == 0
    out = capsys.readouterr().out
    assert "its Metadata sheet has no \"Generated <date>\" line" in out
    assert set(read_output(tmp_path)["source_generated_from"]) == {"website Last-Modified"}


def test_new_shape_without_any_date_keeps_it_unknown(tmp_path, capsys):
    new_shape(raw_path(tmp_path))  # a copy on disk with no download.json
    assert run_pull(tmp_path) == 0
    out = capsys.readouterr().out
    frame = read_output(tmp_path)
    assert frame["source_generated"].isna().all()
    assert frame["source_generated_from"].isna().all()
    assert "no website Last-Modified date is known for this copy" in out
    assert "WARNING: could not find the date the province made this copy" in out
    assert "BCSEE export date (source_generated): unknown, from: nowhere (unknown)" in out
    # Step 10 still reads it, as an empty date, as before.
    assert build_bcsee_status_display.read_status_source(tmp_path) == (
        "", dt.date.today().isoformat())


def test_download_info_of_another_copy_is_not_used(tmp_path, capsys):
    raw = new_shape(raw_path(tmp_path))
    pull_bcsee.write_download_info(raw, LAST_MODIFIED)
    new_shape(raw, species_frame(rows=ROWS[1:]))  # replaced by hand afterwards
    assert run_pull(tmp_path) == 0
    out = capsys.readouterr().out
    assert "was saved for another copy" in out
    assert read_output(tmp_path)["source_generated"].isna().all()


def test_download_saves_last_modified_next_to_the_file(tmp_path, monkeypatch, capsys):
    """A run with --refresh saves the header; the next run without it, on
    the copy on disk, still gets the date."""
    source = new_shape(tmp_path / "made" / "file.xlsx")

    class Answer(object):
        content = source.read_bytes()
        headers = {"Last-Modified": LAST_MODIFIED}

        def raise_for_status(self):
            pass

    asked = []
    monkeypatch.setattr(pull_bcsee.requests, "get",
                        lambda url, **kw: asked.append(url) or Answer())
    data = tmp_path / "data"
    assert run_pull(data, "--refresh") == 0
    assert asked == [pull_bcsee.SOURCE_URL]
    info = json.loads((data / "bcsee_raw" / "SummaryExportAll.download.json").read_text())
    assert info["url"] == pull_bcsee.SOURCE_URL
    assert info["last_modified"] == LAST_MODIFIED
    assert info["downloaded_at"].endswith("Z")
    assert info["size_bytes"] == len(Answer.content)
    assert set(read_output(data)["source_generated"]) == {"2026-10-29"}

    monkeypatch.setattr(pull_bcsee.requests, "get", None)  # no download this time
    (data / "bcsee_status.parquet").unlink()
    assert run_pull(data) == 0
    assert "using the copy already here" in capsys.readouterr().out
    assert set(read_output(data)["source_generated"]) == {"2026-10-29"}


def test_missing_column_stops_naming_it(tmp_path):
    headings = [("COSEWIC Status" if h == "COSEWIC" else h) for h in HEADINGS]
    new_shape(raw_path(tmp_path), species_frame(headings=headings))
    with pytest.raises(ValueError) as stop:
        run_pull(tmp_path)
    message = str(stop.value)
    assert "no sheet has every heading this script needs" in message
    assert "sheet 'summaryExport (22)': first cells ['Element Code', 'Scientific Name'" in message
    assert "lacks ['cosewic']" in message
    assert not (tmp_path / "bcsee_status.parquet").exists()


def test_empty_needed_column_stops_naming_it(tmp_path):
    frame = species_frame()
    frame["SARA Date"] = None
    new_shape(raw_path(tmp_path), frame)
    with pytest.raises(ValueError, match=r"no value in any row: \['sara_date'\]"):
        run_pull(tmp_path)
    assert not (tmp_path / "bcsee_status.parquet").exists()


def test_two_sheets_that_look_like_data_stop(tmp_path):
    write_xlsx(raw_path(tmp_path), {"summaryExport": (species_frame(), True),
                                    "summaryExport (22)": (species_frame(), True),
                                    "Metadata": (pd.DataFrame(METADATA), False)})
    with pytest.raises(ValueError) as stop:
        run_pull(tmp_path)
    message = str(stop.value)
    assert "2 sheets look like the data sheet (['summaryExport', 'summaryExport (22)'])" in message
    assert "sheet 'Metadata': first cells ['Search Criteria: all']" in message
    assert not (tmp_path / "bcsee_status.parquet").exists()


def test_required_covers_every_column_the_later_steps_read():
    """The columns steps 9 and 10 and check_sensitive_records.py select
    from bcsee_status.parquet are all in REQUIRED."""
    later = {"element_code", "scientific_name", "classification_level", "name_category",
             "kingdom", "phylum", "class", "order", "family",              # step 9
             "bc_list", "english_name", *build_bcsee_status_display.FEDERAL_FIELDS,  # step 10
             "sara_schedule", "cosewic"}                                   # sensitive check
    assert later <= set(pull_bcsee.REQUIRED)
    assert set(match_bcsee_gbif.HINTS) <= set(pull_bcsee.REQUIRED)


def test_later_steps_read_the_new_output(tmp_path):
    """Steps 9 and 10 read the table with the new column, as before."""
    raw = new_shape(raw_path(tmp_path))
    pull_bcsee.write_download_info(raw, LAST_MODIFIED)
    assert run_pull(tmp_path) == 0
    rows, left_out = match_bcsee_gbif.read_bcsee(tmp_path / "bcsee_status.parquet")
    assert sorted(rows["element_code"]) == ["ABNKC12060", "PDPIN010M0"]
    assert build_bcsee_status_display.read_status_source(tmp_path) == (
        "2026-10-29", dt.date.today().isoformat())
    assert build_bcsee_status_display.read_bcsee_names(tmp_path)["ABNKC12060"] == \
        "Accipiter cooperii"


@pytest.mark.parametrize("text, date", [
    (LAST_MODIFIED, dt.date(2026, 10, 29)),
    ("Fri, 30 Oct 2026 01:00:00 +0200", dt.date(2026, 10, 29)),  # in UTC
    ("not a date", None),
    ("", None),
    (None, None),
])
def test_last_modified_date(text, date):
    assert pull_bcsee.last_modified_date(text) == date
