"""What it checks: The API refuses to start with a missing or wrong data file,
  and names every problem.
Tests: backend/api/db.py (open_data), run when the API starts
Test data: conftest.py (a tiny copy of the API's data files in a temporary
  folder), some broken on purpose.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_startup_checks.py

Tests for the checks db.py runs when the API starts: a missing or wrong
data file must stop the start-up with a message naming every problem."""

import logging
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from api.db import DataFilesError, open_data
from api.main import create_app
from api.settings import Settings, SettingsError
from conftest import BCSEE_SQL, CARD_SQL, DATASETS_SQL, DOWNLOAD_INFO, SOURCE_CHECKS_SQL, write_test_data


def test_good_data_opens(settings):
    """The test data passes every check."""
    data = open_data(settings)
    data.close()


def test_missing_folder(tmp_path):
    """A folder that does not exist says which setting to change."""
    with pytest.raises(DataFilesError, match="BCBN_API_DATA_DIR"):
        open_data(Settings(data_dir=tmp_path / "not_there"))


def test_every_missing_file_is_listed(settings, data_dir):
    """With two files gone, both are named, not just the first."""
    (data_dir / "species_hex.parquet").unlink()
    (data_dir / "download_info.json").unlink()
    with pytest.raises(DataFilesError) as raised:
        open_data(settings)
    assert "species_hex.parquet is missing" in str(raised.value)
    assert "download_info.json is missing" in str(raised.value)


def test_missing_column(tmp_path):
    """A card file without a column the API reads is refused."""
    write_test_data(tmp_path, card_sql=f"SELECT * EXCLUDE (merged_keys) FROM ({CARD_SQL})")
    with pytest.raises(DataFilesError, match="species_card_gbif.parquet has no column.*merged_keys"):
        open_data(Settings(data_dir=tmp_path))


def test_a_datasets_file_without_creators_is_refused(tmp_path):
    """A datasets file written before the creators column was added is refused, by name."""
    write_test_data(tmp_path, datasets_sql=f"SELECT * EXCLUDE (creators) FROM ({DATASETS_SQL})")
    with pytest.raises(DataFilesError, match="datasets.parquet has no column.*creators"):
        open_data(Settings(data_dir=tmp_path))



@pytest.mark.parametrize("column", ["catalogue", "added_to_dataone", "text_repaired", "licence_class",
                                    "boxes_not_listed", "boxes_not_listed_extent"])
def test_a_datasets_file_without_a_dataone_column_is_refused(tmp_path, column):
    """A datasets file without one of the columns added with DataONE (for example the Lunaris-only file
    from before 2026-11-30) is refused, naming the column."""
    write_test_data(tmp_path, datasets_sql=f"SELECT * EXCLUDE ({column}) FROM ({DATASETS_SQL})")
    with pytest.raises(DataFilesError, match=f"datasets.parquet has no column.*{column}"):
        open_data(Settings(data_dir=tmp_path))


def test_a_source_check_without_its_access_column_is_refused(tmp_path):
    """The source check file must have every column the API reads."""
    write_test_data(tmp_path, source_checks_sql=f"SELECT * EXCLUDE (access) FROM ({SOURCE_CHECKS_SQL})")
    with pytest.raises(DataFilesError, match="dataset_source_checks.parquet has no column.*access"):
        open_data(Settings(data_dir=tmp_path))


@pytest.mark.parametrize("change, message", [
    (f"SELECT * FROM ({SOURCE_CHECKS_SQL}) UNION ALL "
     f"SELECT * FROM ({SOURCE_CHECKS_SQL}) WHERE dataset_id LIKE '%salmon'",
     "these datasets are checked twice: oai:catalogue.hakai.org:salmon"),
    (f"SELECT * REPLACE ('oai:x:gone' AS dataset_id) FROM ({SOURCE_CHECKS_SQL}) WHERE dataset_id LIKE '%salmon'",
     "these dataset ids are not Lunaris datasets on the site: oai:x:gone"),
    # The source check covered Lunaris datasets only, so a DataONE dataset may not have one.
    (f"SELECT * REPLACE ('sha256:kelp' AS dataset_id) FROM ({SOURCE_CHECKS_SQL}) WHERE dataset_id LIKE '%salmon'",
     "these dataset ids are not Lunaris datasets on the site: sha256:kelp"),
    (f"SELECT * REPLACE ('maybe' AS access) FROM ({SOURCE_CHECKS_SQL})",
     "these access values are not ones the API knows: maybe"),
    (f"SELECT * REPLACE ('2027-02-01' AS access_until) FROM ({SOURCE_CHECKS_SQL}) WHERE dataset_id LIKE '%salmon'",
     "a date with an access value that takes none.*salmon"),
    (f"SELECT * REPLACE ('some_files_locked' AS access, '1 Feb 2027' AS access_until) FROM ({SOURCE_CHECKS_SQL}) "
     "WHERE dataset_id LIKE '%salmon'", "or a date that is not YYYY-MM-DD: oai:catalogue.hakai.org:salmon"),
    (f"SELECT * REPLACE ('' AS catalogue_checked) FROM ({SOURCE_CHECKS_SQL}) WHERE dataset_id LIKE '%salmon'",
     "no catalogue or no day of the check: oai:catalogue.hakai.org:salmon"),
])
def test_a_source_check_the_site_cannot_show_is_refused(tmp_path, change, message):
    """A dataset checked twice or not on the site, an unknown access value, a misplaced or badly written date,
    or no catalogue: the API does not start."""
    write_test_data(tmp_path, source_checks_sql=change)
    with pytest.raises(DataFilesError, match=message):
        open_data(Settings(data_dir=tmp_path))


def test_missing_download_field(tmp_path):
    """download_info.json without a DOI is refused, so the page always has
    the download to cite."""
    info = {key: value for key, value in DOWNLOAD_INFO.items() if key != "doi_url"}
    write_test_data(tmp_path, download_info=info)
    with pytest.raises(DataFilesError, match="no value for doi_url"):
        open_data(Settings(data_dir=tmp_path))


def test_two_col_releases_are_refused(tmp_path):
    """Cards from two Catalogue of Life releases mean mixed builds."""
    card = (f"SELECT * REPLACE (CASE WHEN specieskey = 'BBBB' THEN 'other release' "
            f"ELSE col_release END AS col_release) FROM ({CARD_SQL})")
    write_test_data(tmp_path, card_sql=card)
    with pytest.raises(DataFilesError, match="exactly one col_release"):
        open_data(Settings(data_dir=tmp_path))


def test_two_bcsee_dates_are_refused(tmp_path):
    """Statuses from two BCSEE exports mean mixed builds."""
    bcsee = (f"SELECT * REPLACE (CASE WHEN gbif_species_key = 'ZZZZ' THEN '2025-01-01' "
             f"ELSE status_source_date END AS status_source_date) FROM ({BCSEE_SQL})")
    write_test_data(tmp_path, bcsee_sql=bcsee)
    with pytest.raises(DataFilesError, match="exactly one status_source"):
        open_data(Settings(data_dir=tmp_path))


def test_merged_key_with_its_own_card_is_refused(tmp_path):
    """An old key that still has a card would give two answers."""
    card = (f"SELECT * REPLACE (CASE WHEN specieskey = 'BBBB' THEN ['AAAA'] "
            f"ELSE merged_keys END AS merged_keys) FROM ({CARD_SQL})")
    write_test_data(tmp_path, card_sql=card)
    with pytest.raises(DataFilesError, match="still have a card of their own: AAAA"):
        open_data(Settings(data_dir=tmp_path))


def test_merged_key_on_two_cards_is_refused(tmp_path):
    """An old key merged into two different cards would give two answers."""
    card = (f"SELECT * REPLACE (CASE WHEN specieskey = 'CCCC' THEN ['OLD1'] "
            f"ELSE merged_keys END AS merged_keys) FROM ({CARD_SQL})")
    write_test_data(tmp_path, card_sql=card)
    with pytest.raises(DataFilesError, match="more than one card: OLD1"):
        open_data(Settings(data_dir=tmp_path))


def test_repeated_card_key_is_refused(tmp_path):
    """Two cards with the same key would give two answers."""
    write_test_data(tmp_path, card_sql=f"{CARD_SQL} UNION ALL SELECT * FROM ({CARD_SQL}) WHERE specieskey = 'AAAA'")
    with pytest.raises(DataFilesError, match="1 repeated specieskey"):
        open_data(Settings(data_dir=tmp_path))


def test_sensitive_setting_stops_start_up(settings):
    """Settings made in code with a sensitive resolution are refused too,
    both by open_data and by the API's own start-up."""
    asking = replace(settings, sensitive_max_res=5)
    with pytest.raises(SettingsError, match="not implemented yet"):
        open_data(asking)
    with pytest.raises(SettingsError, match="not implemented yet"):
        with TestClient(create_app(asking)):
            pass


def duckdb_limits(data):
    """Return the memory limit and thread count DuckDB reports for the API's
    connection."""
    return data.connection.execute(
        "SELECT current_setting('memory_limit'), current_setting('threads')").fetchone()


def test_the_connection_keeps_to_the_default_duckdb_limits(settings):
    """With the default settings DuckDB gets 2GB (which it shows as 1.8 GiB)
    and 2 threads, not its own defaults of 80% of memory and every core."""
    data = open_data(settings)
    try:
        assert duckdb_limits(data) == ("1.8 GiB", 2)
        # A request's cursor shares the connection's limits.
        assert data.cursor().execute("SELECT current_setting('threads')").fetchone()[0] == 2
    finally:
        data.close()


def test_the_connection_keeps_to_duckdb_limits_from_the_settings(settings):
    """Other limits in the settings reach DuckDB."""
    data = open_data(replace(settings, duckdb_memory_limit="500MB", duckdb_threads=1))
    try:
        assert duckdb_limits(data) == ("476.8 MiB", 1)
    finally:
        data.close()


def test_the_duckdb_limits_are_logged_once_at_start_up(settings, caplog):
    """Start-up logs one line naming the limits asked for and DuckDB's own
    reading of them, on uvicorn's logger so it shows under uvicorn."""
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        with TestClient(create_app(replace(settings, duckdb_memory_limit="1GB", duckdb_threads=3))):
            pass
    lines = [record for record in caplog.records if "DuckDB limits" in record.getMessage()]
    assert len(lines) == 1
    assert lines[0].name == "uvicorn.error"
    assert lines[0].getMessage().startswith(
        "DuckDB limits: memory_limit 1GB (DuckDB shows 953.6 MiB), threads 3.")


@pytest.mark.parametrize("changes", [{"duckdb_memory_limit": "-1GB"}, {"duckdb_threads": 0}])
def test_bad_duckdb_limits_stop_start_up(settings, changes):
    """Bad DuckDB limits made in code stop both open_data and the API's own
    start-up, before any connection is opened."""
    with pytest.raises(SettingsError):
        open_data(replace(settings, **changes))
    with pytest.raises(SettingsError):
        with TestClient(create_app(replace(settings, **changes))):
            pass


def test_bad_duckdb_limits_from_the_environment_stop_start_up(data_dir, monkeypatch):
    """A bad environment variable stops the API's start-up with its message,
    as uvicorn would show it."""
    monkeypatch.setenv("BCBN_API_DATA_DIR", str(data_dir))
    monkeypatch.setenv("BCBN_DUCKDB_THREADS", "zero")
    with pytest.raises(SettingsError, match="BCBN_DUCKDB_THREADS is 'zero'"):
        with TestClient(create_app()):
            pass
