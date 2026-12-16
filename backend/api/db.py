"""
What it does: Checks the data files when the API starts, then opens them.
Where you see it: Nowhere directly; every request reads the data it opens,
  and GET /api/meta gives the figures it works out.
Used by: main.py, datasets.py, rank_search.py, ranks.py, species.py,
  pipeline/build_api_datasets.py and its tests.
Details: below.

Opens the API's data: checks that the eight files are there and have the
columns the API reads (datasets_info.json the harvest dates), that every
species key has one answer, that every dataset id (Lunaris and DataONE)
has one answer, that every link between a dataset and a species points at
both and that the source check only holds datasets on the site, once each,
with values the API knows, opens one DuckDB connection over them, and works
out the figures /api/meta returns and the lookup from merged (old) keys to
kept keys.

The five small files (the species cards, the BCSEE statuses, the
datasets, their links to species and the source check) are
copied into memory when
the API starts. species_hex is read in place (a DuckDB
view over read_parquet): it is sorted by species key, so a request for one
species only reads the few parquet row groups that hold it. Either way it
stays fast without a database server.

Each request should use its own cursor (connection.cursor()), which is
DuckDB's way of sharing one database between threads.

The reserve files (reserves_outlines.geojson, reserve_cells.parquet,
reserves_info.json) are optional and read by reserves.py, not here: when
they are missing the API still starts, with the reserve layer and
reminders off. They never become DuckDB tables.

Only plain SQL is used, so this also runs on the cluster's DuckDB 0.10.3.
"""

import json
import logging
import re

import duckdb

from api.reserves import ReserveData, load_reserves
from api.settings import (RESOLUTIONS, duckdb_config, refuse_bad_duckdb_limits, refuse_sensitive_setting,
                          refuse_unknown_reserve_rule)

# uvicorn's own start-up logger, so the line saying which DuckDB limits are
# in use appears with uvicorn's "INFO:" lines. A logger of this module's own
# would print nothing under uvicorn, which only shows its own loggers' INFO
# lines.
startup_logger = logging.getLogger("uvicorn.error")

# The columns the API reads from each parquet file, so a file from an older
# build is caught when the API starts rather than halfway through a request.
REQUIRED_COLUMNS = {
    "species_card_gbif.parquet": [
        "specieskey", "scientificname", "col_name", "col_authorship",
        "name_source", "col_release",
        "kingdom", "phylum", "class", "order", "family", "genus",
        "record_count", "records_no_year", "first_year", "last_year",
        "n_datasets", "min_lat", "max_lat", "min_lon", "max_lon",
        "image_identifier", "image_references", "image_creator",
        "image_rightsholder", "image_license_code",
        "top_datasets", "merged_keys", "merged_record_count", "merged_names",
    ],
    "species_hex.parquet": [
        "specieskey", "year", "h3_r4", "h3_r5", "h3_r6", "h3_r7", "occurrences",
    ],
    "bcsee_status_by_gbif_species.parquet": [
        "gbif_species_key", "status_display", "statuses", "entries",
        "status_source", "status_source_date", "status_pulled_on",
    ],
    # The Lunaris and DataONE datasets in one file, written by
    # pipeline/build_api_datasets.py: the Lunaris columns, then catalogue
    # ("Lunaris" or "DataONE") and the DataONE columns the API reads (null on
    # Lunaris rows). The file has more columns (the harvested text and other
    # build columns); the endpoints leave some of them out (datasets.py).
    "datasets.parquet": [
        "id", "title", "abstract", "subjects", "creators", "publisher", "places", "issued",
        "source", "source_name", "link", "link_type", "licences", "final_class", "frontend_group",
        "location_type", "location_source", "boxes", "points", "looked_up_places",
        "box_swapped", "box_zero_width", "box_most_of_world", "box_matches_bc_rectangle",
        "box_matches_canada_extent", "box_shared_by", "mappable",
        "organisms_4b", "organisms_35b", "organism_level_4b", "organism_level_35b",
        "organisms", "organism_level", "copy_count", "other_copies",
        "catalogue", "added_to_dataone", "text_repaired", "licence_class", "boxes_not_listed",
        "boxes_not_listed_extent",
    ],
    # Written by pipeline/build_api_datasets.py (the Lunaris and DataONE links
    # together): one row per dataset and organism name, with the species
    # only when it links.
    "dataset_species_links.parquet": [
        "dataset_id", "position", "name_as_written", "match_status", "specieskey",
        "matched_name", "matched_field",
    ],
    # Written by pipeline/lunaris/export_dataset_source_checks.py: what the
    # November 2026 source check found, one row per checked dataset.
    "dataset_source_checks.parquet": [
        "dataset_id", "catalogue_checked", "checked_on", "checked_how", "access", "access_until",
        "access_note", "access_matches_record", "licences", "removed",
    ],
}

# The fields of download_info.json the API passes on, for citing the GBIF
# download the data came from.
DOWNLOAD_INFO_FILE = "download_info.json"
REQUIRED_DOWNLOAD_FIELDS = ["download_key", "doi", "doi_url", "date"]

# datasets_info.json, written by pipeline/build_api_datasets.py next to
# datasets.parquet: each catalogue's harvest date (YYYY-MM-DD), for the CSV
# download's source line. Every catalogue of DATASET_CATALOGUES must have one.
DATASETS_INFO_FILE = "datasets_info.json"

# The catalogues the datasets come from, the one whose datasets the
# November 2026 source check covered, and the link types a dataset or
# another copy can have: "doi" (https://doi.org/...), "url" (a page at the
# original source) and "dataone_page" (the record's DataONE page, for
# DataONE records with no other page). A copy with no link has "".
DATASET_CATALOGUES = ["Lunaris", "DataONE"]
LUNARIS_CATALOGUE = "Lunaris"
DATASET_LINK_TYPES = ["doi", "url", "dataone_page"]
# The fields of every other_copies entry.
DATASET_COPY_FIELDS = ["id", "source", "source_name", "link", "link_type", "catalogue"]

# The BCSEE statuses the site shows, the same list as SHOWN_STATUSES in
# build_bcsee_status_display.py. Other BCSEE values (Not Reviewed, Unknown,
# Accidental, No Status, Extinct, Other) are not shown as a status.
SHOWN_STATUSES = ["Red", "Blue", "Yellow", "Exotic"]

# The ranks a rank card can be about, highest first (see ranks.py). Kept
# here, with no imports of its own, so ranks.py and rank_search.py can both
# use it without importing each other.
RANKS = ("kingdom", "phylum", "class", "order", "family", "genus")

# The front end groups and classes a dataset can have. The exports
# only write these (the "dropped" group and the elsewhere and unknown
# classes are left out), and the dataset filters take only these.
DATASET_FRONTEND_GROUPS = ["bc_data", "pending"]
# The group shown when none is asked for: the Datasets page's default list,
# and the datasets a species card counts.
DATASET_DEFAULT_FRONTEND_GROUPS = ["bc_data"]
DATASET_FINAL_CLASSES = ["bc_only", "canada_incl_bc", "bc_and_outside_canada", "all_canada", "global"]

# How a name of a dataset links to a species (the match statuses of
# match_dataset_species.py that link): exactly, by scientific or common
# name or with its genus written out, or by a confirmed row of the
# hand-checked list. Every other status is a name that does not link.
LINKED_MATCH_STATUSES = ["scientific", "common", "expanded_abbreviation", "manual"]

# The access values the source check can give (ACCESS_VALUES in
# export_dataset_source_checks.py), and whether each is open for the Access
# filter; every other value counts as restricted there. SOURCE_ACCESS_DATED
# are the values that come with a date (access_until).
SOURCE_ACCESS_OPEN = {
    "open": True, "restricted": False, "on_request": False, "embargoed": False, "not_downloadable": False,
    "government_only": False, "government_bceid_only": False, "named_users_only": False, "ubc_only": False,
    "limited": False, "no_files": False, "some_files_locked": False,
}
SOURCE_ACCESS_DATED = ["embargoed", "some_files_locked"]

# The name each parquet file is given inside DuckDB.
VIEW_NAMES = {
    "species_card_gbif.parquet": "species_card",
    "species_hex.parquet": "species_hex",
    "bcsee_status_by_gbif_species.parquet": "bcsee_status",
    "datasets.parquet": "datasets",
    "dataset_species_links.parquet": "dataset_species_links",
    "dataset_source_checks.parquet": "dataset_source_checks",
}

# The files copied into memory when the API starts, rather than read from
# disk on every request. The card file is sorted by species name, not key,
# so finding one key in it on disk means reading the whole file (about
# 30 ms); in memory it takes under 2 ms. Both files are small (about 4 MB
# and 0.5 MB). species_hex stays on disk: it is ten times larger and sorted
# by key, so DuckDB only reads the part that holds the species asked for.
# The datasets (Lunaris and DataONE, about 10 MB) are searched as a whole on
# every request, so they are kept in memory too, and so are their links to
# species (about 0.6 MB) and the source check (about 0.2 MB).
LOADED_INTO_MEMORY = {"species_card_gbif.parquet", "bcsee_status_by_gbif_species.parquet",
                      "datasets.parquet", "dataset_species_links.parquet",
                      "dataset_source_checks.parquet"}


class DataFilesError(RuntimeError):
    """The data folder is missing a file, or a file is not what the API
    expects. The message lists every problem found, not just the first."""


def sql_text(text):
    """Write text as a SQL string literal, doubling any single quote, so a
    folder name with a quote in it cannot break the query."""
    return "'" + str(text).replace("'", "''") + "'"


def check_parquet_files(con, data_dir):
    """Return a list of problems with the parquet files in data_dir: files
    that are missing, cannot be read, or lack a column the API reads. An
    empty list means all of them are fine."""
    problems = []

    for file_name, columns in REQUIRED_COLUMNS.items():
        path = data_dir / file_name
        if not path.is_file():
            problems.append(f"{file_name} is missing from {data_dir}")
            continue

        try:
            described = con.execute(
                f"DESCRIBE SELECT * FROM read_parquet({sql_text(path)})").fetchall()
        except duckdb.Error as error:
            problems.append(f"{file_name} could not be read: {error}")
            continue

        # DESCRIBE gives one row per column; the first field is its name.
        present = {row[0] for row in described}
        missing = [column for column in columns if column not in present]
        if missing:
            problems.append(f"{file_name} has no column(s) {', '.join(missing)}")

    return problems


def read_download_info(data_dir):
    """Read download_info.json and return (fields, problems): fields is a
    dict of the fields the API passes on, and problems is a list of what
    is wrong (empty when the file is fine)."""
    path = data_dir / DOWNLOAD_INFO_FILE
    if not path.is_file():
        return None, [f"{DOWNLOAD_INFO_FILE} is missing from {data_dir}"]

    try:
        with open(path, encoding="utf-8") as handle:
            info = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        return None, [f"{DOWNLOAD_INFO_FILE} could not be read: {error}"]

    missing = [field for field in REQUIRED_DOWNLOAD_FIELDS if not info.get(field)]
    if missing:
        return None, [f"{DOWNLOAD_INFO_FILE} has no value for {', '.join(missing)}"]

    return {field: info[field] for field in REQUIRED_DOWNLOAD_FIELDS}, []


def read_datasets_info(data_dir):
    """Read datasets_info.json and return (info, problems): info is
    {catalogue: {"harvest_date": "YYYY-MM-DD", ...}} for every catalogue
    of DATASET_CATALOGUES, and problems lists what is wrong (a missing or
    unreadable file, a catalogue without a harvest date in that form)."""
    path = data_dir / DATASETS_INFO_FILE
    if not path.is_file():
        return None, [f"{DATASETS_INFO_FILE} is missing from {data_dir}"]
    try:
        with open(path, encoding="utf-8") as handle:
            catalogues = json.load(handle).get("catalogues") or {}
    except (OSError, json.JSONDecodeError, AttributeError) as error:
        return None, [f"{DATASETS_INFO_FILE} could not be read: {error}"]
    problems = []
    for catalogue in DATASET_CATALOGUES:
        date = str((catalogues.get(catalogue) or {}).get("harvest_date") or "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            problems.append(f"{DATASETS_INFO_FILE} has no harvest_date (YYYY-MM-DD) for {catalogue}")
    return (None if problems else catalogues), problems


def check_single_values(con):
    """Return a list of problems with values that must be the same on every
    row: the Catalogue of Life release on the cards, and the BCSEE source
    and dates on the statuses. Two different values would mean files from
    different builds were mixed, and the page would then show a source
    label that is wrong for some species."""
    problems = []

    releases = con.execute(
        "SELECT DISTINCT col_release FROM species_card ORDER BY 1").fetchall()
    if len(releases) != 1 or releases[0][0] is None:
        problems.append(
            "species_card_gbif.parquet should have exactly one col_release, "
            f"found {[row[0] for row in releases]}")

    sources = con.execute(
        """SELECT DISTINCT status_source, status_source_date, status_pulled_on
           FROM bcsee_status ORDER BY 1, 2, 3""").fetchall()
    if len(sources) != 1 or None in sources[0]:
        problems.append(
            "bcsee_status_by_gbif_species.parquet should have exactly one "
            "status_source, status_source_date and status_pulled_on, "
            f"found {sources}")

    return problems


def check_keys(con):
    """Return a list of problems with the species keys: every card key
    must appear once, and every old key in merged_keys must belong to
    exactly one card and must not be a card key itself. Otherwise a
    request for that key would have more than one answer."""
    problems = []

    rows, keys = con.execute(
        "SELECT count(*), count(DISTINCT specieskey) FROM species_card").fetchone()
    if rows != keys:
        problems.append(
            f"species_card_gbif.parquet has {rows - keys} repeated specieskey(s)")

    repeated = con.execute(
        """SELECT old_key FROM (
               SELECT unnest(merged_keys) AS old_key FROM species_card)
           GROUP BY old_key HAVING count(*) > 1
           ORDER BY old_key""").fetchall()
    if repeated:
        problems.append(
            "these merged keys belong to more than one card: "
            + ", ".join(row[0] for row in repeated))

    also_cards = con.execute(
        """SELECT DISTINCT m.old_key FROM (
               SELECT unnest(merged_keys) AS old_key FROM species_card) AS m
           JOIN species_card AS c ON c.specieskey = m.old_key
           ORDER BY m.old_key""").fetchall()
    if also_cards:
        problems.append(
            "these merged keys still have a card of their own: "
            + ", ".join(row[0] for row in also_cards))

    return problems


def check_copy_fields(con):
    """Return a list of problems with the fields of the other_copies entries:
    each must have every field of DATASET_COPY_FIELDS (the page shows them
    all), checked by asking for each field, so a file from an older build
    is named even when no dataset has another copy."""
    missing = []
    for field in DATASET_COPY_FIELDS:
        try:
            con.execute(f"SELECT c.{field} FROM (SELECT unnest(other_copies) AS c FROM datasets) LIMIT 0")
        except duckdb.Error:
            missing.append(field)
    return [f"datasets.parquet: other_copies entries have no {', '.join(missing)}"] if missing else []


def check_datasets(con):
    """Return a list of problems with the datasets (Lunaris and DataONE):
    every id must appear once, and the id of another copy must belong to
    one dataset and must not be a shown id itself, or a request for it
    would have more than one answer. Every dataset must also have a front
    end group, class, catalogue and link type the dataset endpoints know
    (DATASET_FRONTEND_GROUPS, DATASET_FINAL_CLASSES, DATASET_CATALOGUES,
    DATASET_LINK_TYPES), and every other copy all the fields of
    DATASET_COPY_FIELDS, with a known catalogue and a known link type (or
    none, when it has no link)."""
    field_problems = check_copy_fields(con)
    problems = list(field_problems)
    rows, ids = con.execute(
        "SELECT count(*), count(DISTINCT id) FROM datasets").fetchone()
    if rows != ids:
        problems.append(f"datasets.parquet has {rows - ids} repeated id(s)")

    copies = """SELECT c.id AS copy_id FROM (
                    SELECT unnest(other_copies) AS c FROM datasets)"""
    repeated = con.execute(
        f"SELECT copy_id FROM ({copies}) GROUP BY copy_id HAVING count(*) > 1 ORDER BY 1").fetchall()
    if repeated:
        problems.append("these copy ids belong to more than one dataset: "
                        + ", ".join(row[0] for row in repeated))
    also_shown = con.execute(
        f"""SELECT DISTINCT copy_id FROM ({copies}) AS c
            JOIN datasets AS d ON d.id = c.copy_id ORDER BY 1""").fetchall()
    if also_shown:
        problems.append("these copy ids are also shown as datasets: "
                        + ", ".join(row[0] for row in also_shown))

    for column, allowed in (("frontend_group", DATASET_FRONTEND_GROUPS),
                            ("final_class", DATASET_FINAL_CLASSES),
                            ("catalogue", DATASET_CATALOGUES),
                            ("link_type", DATASET_LINK_TYPES)):
        found = [row[0] for row in con.execute(
            f"SELECT DISTINCT {column} FROM datasets ORDER BY 1").fetchall()]
        unknown = [value for value in found if value not in allowed]
        if unknown:
            problems.append(f"datasets.parquet has {column} value(s) the API does not "
                            f"know: {', '.join(str(v) for v in unknown)}")

    # The values of the copies can only be read when every field is there.
    if not field_problems:
        catalogues = ", ".join(sql_text(value) for value in DATASET_CATALOGUES)
        link_types = ", ".join(sql_text(value) for value in DATASET_LINK_TYPES)
        bad = [row[0] for row in con.execute(
            f"""SELECT DISTINCT c.id FROM (SELECT unnest(other_copies) AS c FROM datasets)
                WHERE c.id IS NULL OR c.source IS NULL OR coalesce(c.catalogue NOT IN ({catalogues}), true)
                   OR NOT (c.link_type IN ({link_types})
                           OR (coalesce(c.link_type, '') = '' AND coalesce(c.link, '') = ''))
                ORDER BY 1""").fetchall()]
        if bad:
            problems.append("datasets.parquet: these other copies have no id or source, or a catalogue or link "
                            f"type the API does not know: {', '.join(str(v) for v in bad[:10])}"
                            + (f" and {len(bad) - 10} more" if len(bad) > 10 else ""))
    return problems


def check_species_links(con):
    """Return a list of problems with the links between datasets and
    species: every link must be from a dataset on the site to a species
    card (a key merged into a card is not enough), a name must have a
    species exactly when its match status is one that links
    (LINKED_MATCH_STATUSES), and a dataset's names must not share a
    position. Otherwise a species card would count, or a dataset list,
    datasets or species the site does not have."""
    problems = []
    linked = ", ".join(sql_text(status) for status in LINKED_MATCH_STATUSES)
    for query, what in (
            ("""SELECT DISTINCT l.dataset_id FROM dataset_species_links AS l
                ANTI JOIN datasets AS d ON d.id = l.dataset_id ORDER BY 1""",
             "these dataset ids have species links but are not datasets on the site"),
            ("""SELECT DISTINCT l.specieskey FROM dataset_species_links AS l
                ANTI JOIN species_card AS c ON c.specieskey = l.specieskey
                WHERE l.specieskey IS NOT NULL ORDER BY 1""",
             "these species keys have dataset links but no card"),
            (f"""SELECT DISTINCT dataset_id || ' ' || name_as_written FROM dataset_species_links
                 WHERE (specieskey IS NOT NULL) <> coalesce(match_status IN ({linked}), false) ORDER BY 1""",
             "these names have a species without a linking match status, or the other way round"),
            ("""SELECT dataset_id FROM dataset_species_links
                GROUP BY dataset_id, position HAVING count(*) > 1 ORDER BY 1""",
             "these datasets have two names at the same position")):
        found = [str(row[0]) for row in con.execute(query).fetchall()]
        if found:
            problems.append(f"dataset_species_links.parquet: {what}: {', '.join(found[:10])}"
                            + (f" and {len(found) - 10} more" if len(found) > 10 else ""))
    return problems


def check_source_checks(con):
    """Return a list of problems with the source check: each row must be for
    a Lunaris dataset on the site (the check covered only Lunaris datasets,
    so no DataONE dataset may get its wording or result), once; access must
    be a value the API knows
    (SOURCE_ACCESS_OPEN), with a date (YYYY-MM-DD) only for the values that
    take one; and the catalogue and the day of the check must be given.
    Otherwise a dataset page or the Access filter would show a value the
    site cannot put into words."""
    problems = []
    known = ", ".join(sql_text(value) for value in SOURCE_ACCESS_OPEN)
    dated = ", ".join(sql_text(value) for value in SOURCE_ACCESS_DATED)
    for query, what in (
            ("""SELECT dataset_id FROM dataset_source_checks
                GROUP BY dataset_id HAVING count(*) > 1 ORDER BY 1""",
             "these datasets are checked twice"),
            (f"""SELECT s.dataset_id FROM dataset_source_checks AS s
                 ANTI JOIN datasets AS d ON d.id = s.dataset_id AND d.catalogue = {sql_text(LUNARIS_CATALOGUE)}
                 ORDER BY 1""",
             "these dataset ids are not Lunaris datasets on the site"),
            (f"""SELECT DISTINCT access FROM dataset_source_checks
                 WHERE access IS NOT NULL AND access NOT IN ({known}) ORDER BY 1""",
             "these access values are not ones the API knows"),
            (f"""SELECT dataset_id FROM dataset_source_checks
                 WHERE access_until IS NOT NULL
                   AND (coalesce(access NOT IN ({dated}), true)
                        OR NOT regexp_matches(access_until, '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$'))
                 ORDER BY 1""",
             "these datasets have a date with an access value that takes none, or a date that is not YYYY-MM-DD"),
            ("""SELECT dataset_id FROM dataset_source_checks
                WHERE coalesce(catalogue_checked, '') = '' OR coalesce(checked_on, '') = '' ORDER BY 1""",
             "these datasets have no catalogue or no day of the check")):
        found = [str(row[0]) for row in con.execute(query).fetchall()]
        if found:
            problems.append(f"dataset_source_checks.parquet: {what}: {', '.join(found[:10])}"
                            + (f" and {len(found) - 10} more" if len(found) > 10 else ""))
    return problems


def read_merged_keys(con):
    """Return a dict from each old (merged-away) key to the key it was
    merged into. It has a few hundred entries, so it is kept in memory and
    a request for an old key needs no extra query."""
    return dict(con.execute(
        """SELECT old_key, specieskey FROM (
               SELECT specieskey, unnest(merged_keys) AS old_key
               FROM species_card)""").fetchall())


def bcsee_includes_species_without_status(con):
    """True if the BCSEE file has rows for species whose BCSEE entries have
    no shown status (none of Red, Blue, Yellow, Exotic).

    build_bcsee_status_display.py now keeps those species (the current file
    has them), so this is True and a species with no row is really not in
    BCSEE. An older file left them out; with such a file a species with no
    row may still be in BCSEE (as Not Reviewed, Unknown and so on), and the
    card says "unknown" instead of "not in BCSEE"."""
    shown = ", ".join(sql_text(status) for status in SHOWN_STATUSES)
    count = con.execute(
        f"""SELECT count(*) FROM bcsee_status
            WHERE NOT list_has_any(coalesce(statuses, []::VARCHAR[]), [{shown}])""").fetchone()[0]
    return count > 0


def create_views(con, data_dir):
    """Give each parquet file a short name inside DuckDB (species_card,
    species_hex, bcsee_status), so queries never repeat the file paths.
    The files in LOADED_INTO_MEMORY become in-memory tables; the others
    stay views that read the file on disk."""
    for file_name, view_name in VIEW_NAMES.items():
        kind = "TABLE" if file_name in LOADED_INTO_MEMORY else "VIEW"
        con.execute(
            f"CREATE {kind} {view_name} AS "
            f"SELECT * FROM read_parquet({sql_text(data_dir / file_name)})")


def dataset_harvests(datasets_info):
    """Return each dataset catalogue's harvest date, {"Lunaris": "2026-10-20",
    "DataONE": "2026-11-18"}, from datasets_info.json (as read_datasets_info
    gives it), for /api/meta: the Datasets page's footer names both dates
    from here, so no date is written into the front end."""
    return {catalogue: info["harvest_date"] for catalogue, info in datasets_info.items()}


def build_meta(con, download_info, sensitive_max_res, includes_without_status):
    """Work out the figures /api/meta returns. They only change when the
    data files change, so this runs once when the API starts.
    includes_without_status is bcsee_includes_species_without_status().

    Every species count is distinct specieskey after the merge, which is
    one card row per species."""
    species_count = con.execute("SELECT count(*) FROM species_card").fetchone()[0]

    record_count, records_no_year, first_year, last_year = con.execute(
        """SELECT coalesce(sum(occurrences), 0),
                  coalesce(sum(occurrences) FILTER (WHERE year IS NULL), 0),
                  min(year), max(year)
           FROM species_hex""").fetchone()

    col_release = con.execute(
        "SELECT DISTINCT col_release FROM species_card").fetchone()[0]

    # Normally every card says "Catalogue of Life, via GBIF". Listing each
    # value with its count shows at a glance if any key was not found there.
    name_sources = [
        {"name_source": name_source, "species_count": count}
        for name_source, count in con.execute(
            """SELECT name_source, count(*) FROM species_card
               GROUP BY name_source ORDER BY count(*) DESC, name_source""").fetchall()
    ]

    status_source, status_source_date, status_pulled_on = con.execute(
        """SELECT DISTINCT status_source, status_source_date, status_pulled_on
           FROM bcsee_status""").fetchone()

    # Only species with a card count here; BCSEE species with no records in
    # BC have no card and are not shown. species_in_bcsee counts every card
    # species with a BCSEE row; species_with_status only those with a shown
    # status (Red, Blue, Yellow or Exotic), not Not Reviewed, Unknown, ...
    shown = ", ".join(sql_text(status) for status in SHOWN_STATUSES)
    species_in_bcsee, species_with_status = con.execute(
        f"""SELECT count(*),
                   count(*) FILTER (WHERE list_has_any(
                       coalesce(b.statuses, []::VARCHAR[]), [{shown}]))
            FROM species_card AS c
            JOIN bcsee_status AS b ON b.gbif_species_key = c.specieskey""").fetchone()

    return {
        "species_count": species_count,
        "record_count": record_count,
        "records_no_year": records_no_year,
        "first_year": first_year,
        "last_year": last_year,
        "resolutions": list(RESOLUTIONS),
        "sensitive_max_res": sensitive_max_res,
        "names": {
            "col_release": col_release,
            "name_sources": name_sources,
        },
        "statuses": {
            "status_source": status_source,
            "status_source_date": status_source_date,
            "status_pulled_on": status_pulled_on,
            "species_in_bcsee": species_in_bcsee,
            "species_with_status": species_with_status,
            "includes_species_without_status": includes_without_status,
        },
        "gbif_download": download_info,
    }


class ApiData:
    """The API's open data, made by open_data() when the API starts:
    connection    the DuckDB connection
    settings      the Settings it was opened with
    meta          the /api/meta figures
    merged_keys   a dict from each old (merged-away) key to its kept key
    bcsee_includes_without_status
                  whether a species with no BCSEE row is really not in
                  BCSEE (see bcsee_includes_species_without_status)
    search_keys   every card key and merged key in lower case, to the card
                  key and merged_from; filled in by search.prepare_search()
    dataset_copies
                  the id of every other copy of a dataset, to the
                  id shown; filled in by datasets.prepare_datasets()
    dataset_catalogues
                  each repository of the Catalogue filter (a source id, or
                  the repository several sources are counted under, see
                  dataset_repositories.csv), to its readable name; filled in
                  by datasets.prepare_datasets()
    datasets_info each catalogue's harvest date and counts, from
                  datasets_info.json (read_datasets_info)
    dataset_columns
                  the columns of the datasets the detail returns; filled in
                  by datasets.prepare_datasets()
    reserves      the reserve outlines and the cells that touch them
                  (reserves.ReserveData; off when the files are missing)
    licence_decisions
                  the hand-decided list of datasets whose own licence is
                  set aside, by dataset id (dataset_licences.py); filled in
                  by datasets.prepare_datasets()"""

    def __init__(self, connection, settings, meta, merged_keys,
                 bcsee_includes_without_status, reserves=None, datasets_info=None):
        """Keep everything the endpoints need."""
        self.connection = connection
        self.reserves = reserves if reserves is not None else ReserveData()
        self.settings = settings
        self.meta = meta
        self.merged_keys = merged_keys
        self.bcsee_includes_without_status = bcsee_includes_without_status
        self.search_keys = {}
        self.dataset_copies = {}
        self.dataset_catalogues = {}
        self.licence_decisions = {}
        self.datasets_info = datasets_info or {}
        self.dataset_columns = []

    def cursor(self):
        """Return a new cursor for one request. Each request gets its own,
        so requests running at the same time do not get in each other's
        way."""
        return self.connection.cursor()

    def close(self):
        """Close the connection when the API stops."""
        self.connection.close()


def log_duckdb_limits(con, settings):
    """Log, once at start-up, the memory and thread limits the connection
    con really has: the values asked for and DuckDB's own reading of them
    (it shows "2GB" as "1.8 GiB", since a GB is 1000^3 bytes and a GiB
    1024^3)."""
    memory, threads = con.execute(
        "SELECT current_setting('memory_limit'), current_setting('threads')").fetchone()
    startup_logger.info(
        "DuckDB limits: memory_limit %s (DuckDB shows %s), threads %s. Change them with "
        "BCBN_DUCKDB_MEMORY_LIMIT and BCBN_DUCKDB_THREADS.",
        settings.duckdb_memory_limit, memory, threads)


def open_data(settings):
    """Check the data folder, open it and return an ApiData.

    Every check runs before anything is returned, and if any fails this
    raises DataFilesError listing all the problems, so the API refuses to
    start rather than serve wrong or partial answers. A value for the
    sensitive-species setting, or DuckDB limits it does not accept, stop it
    first, with SettingsError. The connection keeps to the DuckDB memory
    and thread limits in settings, and they are logged once."""
    refuse_sensitive_setting(settings)
    refuse_unknown_reserve_rule(settings)
    refuse_bad_duckdb_limits(settings)

    data_dir = settings.data_dir
    if not data_dir.is_dir():
        raise DataFilesError(
            f"The data folder {data_dir} does not exist. Copy the files into "
            "it or set BCBN_API_DATA_DIR to the folder that has them.")

    # Every cursor of this connection (one per request) shares its limits.
    con = duckdb.connect(config=duckdb_config(settings))
    try:
        log_duckdb_limits(con, settings)
        problems = check_parquet_files(con, data_dir)
        download_info, download_problems = read_download_info(data_dir)
        problems += download_problems
        datasets_info, datasets_info_problems = read_datasets_info(data_dir)
        problems += datasets_info_problems

        # The value checks need readable files with the right columns.
        if not problems:
            create_views(con, data_dir)
            problems += check_single_values(con)
            problems += check_keys(con)
            problems += check_datasets(con)
            problems += check_species_links(con)
            problems += check_source_checks(con)

        if problems:
            raise DataFilesError(
                f"The API cannot start; problems with the data in {data_dir}:\n  - "
                + "\n  - ".join(problems))

        includes_without_status = bcsee_includes_species_without_status(con)
        meta = build_meta(con, download_info, settings.sensitive_max_res,
                          includes_without_status)
        meta["dataset_harvests"] = dataset_harvests(datasets_info)
        merged_keys = read_merged_keys(con)
    except BaseException:
        con.close()
        raise

    # The reserve files are optional: when they are missing the API still
    # starts, with the reserves off and one message logged (reserves.py).
    reserves = load_reserves(data_dir, duckdb_config(settings))
    return ApiData(con, settings, meta, merged_keys, includes_without_status, reserves, datasets_info)
