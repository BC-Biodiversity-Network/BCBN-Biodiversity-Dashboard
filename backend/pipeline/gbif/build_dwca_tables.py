"""
What it does: Turns the GBIF download zip into the tables of BC records,
  their media, the datasets, one picture per species, and the citation
  details.
When to run: Every month, step 2 of the monthly update.
Input:
  - <key>.zip (--zip): the GBIF download. Written by
    request_gbif_download.py (step 1).
  - <key>.download.json next to the zip, if there: the Catalogue of
    Life release. Written by request_gbif_download.py (step 1).
  - BC's legal boundary (ABMS), downloaded from the BC Geographic
    Warehouse on every run (build_bc_clean.get_bc_geometry).
  - GBIF's record of the download, from its website, for the DOI and
    other details. The run goes on without it if GBIF can't be reached.
Output: all in --outdir.
  - bc_occurrence.parquet: one row per kept record, with its hexagons.
    Read by build_species_tables.py (step 6), build_species_image.py,
    build_species_summary.py, check_sensitive_records.py and
    find_duplicate_species_names.py (step 4a).
  - bc_media.parquet: the images, sounds and videos of kept records.
    Read by build_species_image.py.
  - bc_datasets.parquet: one row per dataset. Read by
    build_species_tables.py (step 6, for dataset titles),
    build_species_image.py and check_sensitive_records.py.
  - bc_species_image.parquet: one picture per species. Read by
    build_species_tables.py (step 6).
  - download_info.json: the download key, DOI, citation, date, query
    and Catalogue of Life release. Read by build_species_tables.py
    (step 6) and by the site's API (backend/api/db.py), which shows the
    GBIF citation.
Rules:
  1. Stops if the zip's name is not a GBIF download key (like
     0009771-260928105237408.zip), if the zip has no occurrence.txt, or
     if occurrence.txt lacks one of the 50 columns used.
  2. Stops if a number field can't be read as a number, rather than
     leaving it blank.
  3. Keeps a record only if all of these hold (the filter in
     build_bc_clean.py): it is inside BC's exact boundary;
     occurrenceStatus is DETECTED or PRESENT (GBIF's new and old name for
     the same value); basisOfRecord is filled in and is not
     FOSSIL_SPECIMEN or LIVING_SPECIMEN; it has a species name; it has
     a latitude and a longitude; and GBIF gave it none of the 12
     coordinate-quality flags in build_bc_clean.GEO_ISSUES.
  4. Counts the records each filter removed, and stops if that count's
     "kept" differs from what the filter kept.
  4a. Prints how many records carry each occurrenceStatus value, and
      stops if a value is not DETECTED, NOT_DETECTED, PRESENT, ABSENT or
      empty.
  4b. Stops, before writing bc_occurrence.parquet, if no record is kept
      or fewer than --min-kept-share (default 0.80) of the download's
      records; October 2026 kept about 95%.
  5. Puts each record in its H3 hexagon at resolutions 4, 5, 6 and 7,
     each worked out straight from its coordinates, never from a
     smaller hexagon.
  6. Keeps a media item only if its record was kept, and reads a short
     licence code from its licence text. A text it can't read, or one
     naming both SA and ND, gets no code.
  7. Gives each dataset the publisher named on most of its records (all
     its records in the zip, before filtering; a tie goes to the name
     first in alphabetical order), and warns when a dataset names more
     than one.
  8. Picks one picture per species with the code of
     build_species_image.py: only a StillImage that passes the credit
     check in shared/image_credit.py; best licence first, then the
     newest record, then the lowest gbifid. Its checks are printed as
     PASS or FAIL, but a FAIL does not stop the run.
  9. Takes the DOI from the zip, or else from GBIF's website.
  10. Leaves the Catalogue of Life release empty if <key>.download.json
      is missing or has none; step 6 then needs it given with
      --col-release.
  11. Writes every output straight over the old one, with no checks
      before replacing (unlike steps 6 and 7).
Details: below.

Turn a GBIF Darwin Core Archive download (the zip GBIF emails you) into the
tables the dashboard reads: occurrences, media, datasets and one image per
species.

Input:  <download key>.zip   (a GBIF "Darwin Core Archive" download:
                              occurrence.txt, multimedia.txt, dataset/*.xml,
                              metadata.xml)
Output, all in --outdir:
    bc_occurrence.parquet     one row per record. The same filters and exact
                              BC boundary clip as build_bc_clean.py, the 48
                              bc_clean columns that exist in a download (same
                              names and types as bc_clean), plus `references`
                              and the H3 cell at resolutions 4-7.
    bc_media.parquet          one row per media item (image, sound, video) of
                              a record kept in bc_occurrence, with a short
                              license_code parsed from the license value.
    bc_datasets.parquet       one row per dataset in the archive: title,
                              citation, license, DOI, publisher and how many
                              records it has in bc_occurrence.
    bc_species_image.parquet  one image per species, from the images with
                              an image URL, a link to the original, a creator
                              and a readable licence (the API's credit check),
                              picked by license: CC0 or Public Domain Mark
                              first, then each CC BY license down to CC
                              BY-NC-ND (see build_species_image.py, which can
                              also redo this step on its own). license_rank
                              and license_source say which.
    download_info.json        download key, DOI, citation, date and query,
                              GBIF's own record of the request (predicate,
                              created, total_records, license), the zip's
                              name, and col_release (the Catalogue of Life
                              release, copied from <key>.download.json).

How the occurrence table is built:
  1. occurrence.txt is copied to a temporary parquet with the bc_clean column
     names and types. The ";"-joined fields become lists, as in bc_clean, and
     the dates become timestamps the same way the GBIF snapshot does it.
     (bc_clean's lastinterpreted is 9999-12-31 on every row, a placeholder
     from the snapshot; here it is the real date from the download.)
  2. That file is passed to build_bc_clean.build_clean(), so the filters and
     the boundary clip are the exact same code that makes bc_clean.
  3. The H3 cells are computed straight from the coordinates, the same way
     build_hex_aggregates.py bins records, once per resolution. This uses the
     h3 Python package, which wraps the same H3 library as duckdb's h3
     extension, because that extension does not exist for DuckDB 0.10.3,
     the version on the lab server (mank03). The cells are added in batches while bc_occurrence is
     written.

Disk and memory: DuckDB cannot read inside a zip, so only occurrence.txt and
multimedia.txt are extracted to a temporary folder (--workdir picks where),
never verbatim.txt. occurrence.txt is deleted as soon as it has been copied to
parquet, and the whole folder is deleted at the end. Every step streams:
DuckDB reads and writes the files in chunks and spills to that folder when it
reaches --memory-limit, and the Python passes over multimedia.txt and over the
kept records go a batch at a time. For a full BC download (about 43M records,
occurrence.txt about 50 GB) plan on roughly 60 GB free in --workdir and
--memory-limit 8GB to 10GB; the script prints how much temporary space it
used at the end.

Works on DuckDB 0.10.3 (mank03's version) and newer.

Run:
    python build_dwca_tables.py --zip ~/bcbn/data/gbif_dwca/0009771-260928105237408.zip --outdir ~/bcbn/data/gbif_tables --workdir ~/bcbn/data/tmp_dwca --memory-limit 8GB
"""

import argparse
import json
import os
import re
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile

import duckdb
import h3
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
import requests

# The species image selection lives in build_species_image.py, which can
# also run on its own; this script calls the same code, so the two always
# pick the same images.
from build_species_image import (
    BEATY_BLANK_LICENSE_RANK,
    BEATY_DATASET_KEYS,
    beaty_blank_license_counts,
    build_species_image,
    check_species_image,
    find_beaty_datasets,
    species_without_image,
)
from build_bc_clean import (
    GEO_ISSUES,
    NOT_PRESENT_STATUSES,
    PRESENT_STATUSES,
    PRESENT_STATUSES_SQL,
    build_clean,
    get_bc_geometry,
    write_boundary_parquet,
)


# The 48 bc_clean columns that a download contains, in bc_clean's order, with
# bc_clean's types. "LIST" means a ";"-joined field in the download that
# bc_clean holds as VARCHAR[]. bc_clean's other two columns,
# verbatimscientificnameauthorship and publishingorgkey, are not in a
# Darwin Core Archive download.
OCC_COLUMNS = [
    ("gbifid", "VARCHAR"),
    ("datasetkey", "VARCHAR"),
    ("occurrenceid", "VARCHAR"),
    ("kingdom", "VARCHAR"),
    ("phylum", "VARCHAR"),
    ("class", "VARCHAR"),
    ("order", "VARCHAR"),
    ("family", "VARCHAR"),
    ("genus", "VARCHAR"),
    ("species", "VARCHAR"),
    ("infraspecificepithet", "VARCHAR"),
    ("taxonrank", "VARCHAR"),
    ("scientificname", "VARCHAR"),
    ("verbatimscientificname", "VARCHAR"),
    ("countrycode", "VARCHAR"),
    ("locality", "VARCHAR"),
    ("stateprovince", "VARCHAR"),
    ("occurrencestatus", "VARCHAR"),
    ("individualcount", "INTEGER"),
    ("decimallatitude", "DOUBLE"),
    ("decimallongitude", "DOUBLE"),
    ("coordinateuncertaintyinmeters", "DOUBLE"),
    ("coordinateprecision", "DOUBLE"),
    ("elevation", "DOUBLE"),
    ("elevationaccuracy", "DOUBLE"),
    ("depth", "DOUBLE"),
    ("depthaccuracy", "DOUBLE"),
    ("eventdate", "TIMESTAMP"),
    ("day", "INTEGER"),
    ("month", "INTEGER"),
    ("year", "INTEGER"),
    ("taxonkey", "VARCHAR"),
    ("specieskey", "VARCHAR"),
    ("basisofrecord", "VARCHAR"),
    ("institutioncode", "VARCHAR"),
    ("collectioncode", "VARCHAR"),
    ("catalognumber", "VARCHAR"),
    ("recordnumber", "VARCHAR"),
    ("identifiedby", "LIST"),
    ("dateidentified", "TIMESTAMP"),
    ("license", "VARCHAR"),
    ("rightsholder", "VARCHAR"),
    ("recordedby", "LIST"),
    ("typestatus", "LIST"),
    ("establishmentmeans", "VARCHAR"),
    ("lastinterpreted", "TIMESTAMP"),
    ("mediatype", "LIST"),
    ("issue", "LIST"),
]

# Extra download columns added after the bc_clean ones. `publisher` is only
# kept long enough to build bc_datasets; it is not written to bc_occurrence.
EXTRA_COLUMNS = ["references"]
STAGING_ONLY_COLUMNS = ["publisher"]

# H3 resolutions stored on every record: the province (4), regional (5),
# local (6) and closest (7) map tiers of build_hex_aggregates.py.
H3_RESOLUTIONS = [4, 5, 6, 7]

# Columns of bc_media, in order. Names on the right are multimedia.txt's.
MEDIA_COLUMNS = [
    ("type", "type"),
    ("format", "format"),
    ("identifier", "identifier"),
    ("references", "references"),
    ("title", "title"),
    ("creator", "creator"),
    ("rightsholder", "rightsHolder"),
    ("license", "license"),
    ("created", "created"),
]

# A GBIF download key looks like 0009659-260928105237408.
DOWNLOAD_KEY_PATTERN = re.compile(r"^\d{7}-\d{15}$")

# A download DOI, e.g. 10.15468/dl.abc123.
DOWNLOAD_DOI_PATTERN = re.compile(r"10\.15468/dl\.[a-z0-9]+", re.IGNORECASE)

GBIF_DOWNLOAD_API = "https://api.gbif.org/v1/occurrence/download/"


def download_key_from_zip(zip_path):
    """Return the GBIF download key from the zip's file name, or stop if
    the name does not look like one."""
    key = os.path.basename(zip_path)
    if key.lower().endswith(".zip"):
        key = key[:-4]
    if not DOWNLOAD_KEY_PATTERN.match(key):
        raise ValueError(
            f"Zip name {os.path.basename(zip_path)!r} is not a GBIF download "
            f"key (expected something like 0009659-260928105237408.zip)"
        )
    return key


def extract_member(archive, member, out_dir):
    """Extract one file from the archive into out_dir and return its path,
    or None if the archive does not contain it."""
    if member not in archive.namelist():
        return None
    return archive.extract(member, out_dir)


def read_header(txt_path):
    """Return the column names on the first line of a tab-separated file."""
    with open(txt_path, encoding="utf-8") as f:
        return f.readline().rstrip("\r\n").split("\t")


def log(t_start, message):
    """Print a progress line with the time since t_start, as [h:mm:ss]."""
    elapsed = int(time.time() - t_start)
    print(f"[{elapsed // 3600}:{elapsed // 60 % 60:02d}:{elapsed % 60:02d}] {message}",
          flush=True)


def dir_size(path):
    """Return the total size in bytes of the files under path."""
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass  # a spill file DuckDB removed while we were counting
    return total


def connect(threads, memory_limit, temp_dir):
    """Open a duckdb connection with the spatial extension loaded, a memory
    limit, a folder to spill to when it is reached, and a macro that turns
    GBIF's date text into a timestamp."""
    con = duckdb.connect(config={"threads": threads, "memory_limit": memory_limit})
    con.execute(f"SET temp_directory='{temp_dir}'")
    con.execute("INSTALL spatial; LOAD spatial;")
    # GBIF writes dates as text in several shapes: "1934", "1965-09",
    # "2020-09-10T09:05:43Z", or a range like "1988-07-04/1988-07-09". The
    # GBIF snapshot, and so bc_clean, stores the start of a range, without
    # the "Z", with a missing month or day filled in as 01. Checked against
    # bc_clean on the 175,347 records this test download shares with it.
    # A time with no seconds ("2014-05-11T13:05", 16 characters) gets ":00",
    # because DuckDB 0.10.3 cannot cast it without them.
    #
    # gbif_date_start is the part before any "/", without the "Z". nullif is
    # there because DuckDB 0.10.3's split_part turns NULL into '', which
    # would then fail the cast; newer versions keep NULL.
    con.execute(
        "CREATE MACRO gbif_date_start(txt) AS "
        "nullif(rtrim(split_part(txt, '/', 1), 'Z'), '')"
    )
    con.execute(
        """
        CREATE MACRO gbif_timestamp(txt) AS (
            CASE length(gbif_date_start(txt))
                WHEN 4 THEN gbif_date_start(txt) || '-01-01'
                WHEN 7 THEN gbif_date_start(txt) || '-01'
                WHEN 16 THEN gbif_date_start(txt) || ':00'
                ELSE gbif_date_start(txt)
            END
        )::TIMESTAMP
        """
    )
    return con


def column_sql(name, sql_type, source):
    """Return the SQL that turns one occurrence.txt text column into the
    bc_clean column `name` of type `sql_type`."""
    src = f'"{source}"'
    if sql_type == "LIST":
        # GBIF joins list items with a bare ";". A "; " with a space is part
        # of one item, e.g. the single recordedBy "Robert Forsyth; Tammy
        # Forsyth", which bc_clean also holds as one item. So "; " is hidden
        # behind a placeholder (chr(1)) while splitting, then put back.
        # string_split keeps NULL as NULL, which matches bc_clean, where an
        # empty list field is NULL.
        expr = (
            f"list_transform(string_split(replace({src}, '; ', chr(1)), ';'), "
            f"item -> replace(item, chr(1), '; '))"
        )
    elif sql_type == "TIMESTAMP":
        expr = f"gbif_timestamp({src})"
    elif sql_type == "VARCHAR":
        expr = src
    else:
        # A plain CAST (not TRY_CAST) so a malformed number stops the run
        # instead of quietly turning into NULL.
        expr = f"CAST({src} AS {sql_type})"
    return f'{expr} AS "{name}"'


def stage_occurrence(con, occ_txt, out_path):
    """Copy occurrence.txt to a parquet with bc_clean's column names and
    types, plus references and publisher. Returns the number of rows."""
    header = read_header(occ_txt)
    by_lower = {h.lower(): h for h in header}
    wanted = [name for name, _ in OCC_COLUMNS] + EXTRA_COLUMNS + STAGING_ONLY_COLUMNS
    missing = [name for name in wanted if name not in by_lower]
    if missing:
        raise RuntimeError(f"occurrence.txt is missing columns: {missing}")

    select = [column_sql(name, t, by_lower[name]) for name, t in OCC_COLUMNS]
    select += [f'"{by_lower[name]}" AS "{name}"' for name in EXTRA_COLUMNS]
    select += [f'"{by_lower[name]}" AS "{name}"' for name in STAGING_ONLY_COLUMNS]

    # GBIF's text files are tab-separated with no quoting at all, so quote
    # and escape are switched off: a stray " inside a locality must not be
    # read as the start of a quoted field. Everything is read as text and
    # converted above. Empty fields come in as NULL.
    con.execute(
        f"""
        COPY (
            SELECT {", ".join(select)}
            FROM read_csv('{occ_txt}', delim='\t', header=true, quote='',
                          escape='', all_varchar=true)
        ) TO '{out_path}' (FORMAT PARQUET)
        """
    )
    return con.execute(f"SELECT count(*) FROM read_parquet('{out_path}')").fetchone()[0]


def removal_breakdown(con, staged_path, boundary_path):
    """Count the staged records by the first filter of build_bc_clean.py
    that removes them, or 'kept'.

    This is a report only: the records are actually filtered by
    build_clean(). The 'kept' count is checked against its result, so this
    breakdown cannot drift from the real filter without the run stopping.
    The NULL cases are listed separately because build_clean's SQL drops a
    row when a condition is NULL, not only when it is false.
    """
    geo_issues_sql = "[" + ", ".join(f"'{issue}'" for issue in GEO_ISSUES) + "]"
    return con.execute(
        f"""
        SELECT reason, count(*) AS n
        FROM (
            SELECT CASE
                WHEN occ.decimallatitude IS NULL OR occ.decimallongitude IS NULL
                    THEN 'no coordinates'
                WHEN NOT ST_Contains(bc.geom, ST_Point(occ.decimallongitude, occ.decimallatitude))
                    THEN 'outside the exact BC boundary'
                WHEN occ.occurrencestatus IS NULL
                     OR occ.occurrencestatus NOT IN {PRESENT_STATUSES_SQL}
                    THEN 'occurrencestatus not DETECTED or PRESENT'
                WHEN occ.basisofrecord IS NULL
                    THEN 'basisofrecord missing'
                WHEN occ.basisofrecord IN ('FOSSIL_SPECIMEN', 'LIVING_SPECIMEN')
                    THEN 'fossil or living specimen'
                WHEN occ.species IS NULL
                    THEN 'no species-level id'
                WHEN list_has_any(coalesce(occ.issue, []::VARCHAR[]), {geo_issues_sql})
                    THEN 'coordinate-quality issue'
                ELSE 'kept'
            END AS reason
            FROM read_parquet('{staged_path}') AS occ
            CROSS JOIN (
                SELECT ST_GeomFromText(geom_wkt) AS geom
                FROM read_parquet('{boundary_path}')
            ) AS bc
        )
        GROUP BY reason
        ORDER BY n DESC
        """
    ).fetchall()


def status_counts(con, staged_path):
    """Return [(occurrencestatus value, records)] for every value in the
    staged records, most records first; an empty status is None."""
    return con.execute(
        f"""SELECT occurrencestatus, count(*) FROM read_parquet('{staged_path}')
            GROUP BY occurrencestatus ORDER BY 2 DESC, 1"""
    ).fetchall()


def unknown_statuses(counts):
    """Return the (value, records) of counts whose value is not one this
    script knows: DETECTED, NOT_DETECTED, PRESENT, ABSENT or empty. A new
    value could mean present or not, so the run must not guess."""
    known = set(PRESENT_STATUSES) | set(NOT_PRESENT_STATUSES)
    return [(value, n) for value, n in counts if value is not None and value not in known]


def kept_problem(n_download, n_kept, breakdown, min_share):
    """Return why too few records were kept, or None. Too few is none at
    all, or fewer than min_share of the download's records. breakdown is
    removal_breakdown()'s list of (reason, records)."""
    if n_kept > 0 and n_kept >= min_share * n_download:
        return None
    share = n_kept / n_download if n_download else 0.0
    removed = [(reason, n) for reason, n in breakdown if reason != "kept"][:3]
    reasons = "; ".join(f"{reason}: {n:,}" for reason, n in removed) or "none"
    return (f"Only {n_kept:,} of the {n_download:,} records in the download were kept "
            f"({share:.1%}), fewer than {min_share:.0%}. bc_occurrence.parquet was not written. "
            f"The biggest removal reasons: {reasons}. Check the filter against the download "
            f"before going on; --min-kept-share changes the limit.")


def h3_cells(latitudes, longitudes, resolution):
    """Return the H3 cell (15-character string) of each point at one
    resolution, or None where a coordinate is missing."""
    return [
        h3.latlng_to_cell(lat, lon, resolution)
        if lat is not None and lon is not None else None
        for lat, lon in zip(latitudes, longitudes)
    ]


def write_occurrence(kept_path, out_path, batch_size=200_000):
    """Write bc_occurrence.parquet from the filtered records: leave out the
    staging-only columns and add the H3 cell at each resolution.

    Goes through the records batch_size at a time, so memory stays small
    however many records there are.
    """
    columns = [name for name, _ in OCC_COLUMNS] + EXTRA_COLUMNS
    kept = pq.ParquetFile(kept_path)
    schema = kept.schema_arrow
    schema = pa.schema(
        [schema.field(c) for c in columns]
        + [pa.field(f"h3_r{r}", pa.string()) for r in H3_RESOLUTIONS]
    )

    with pq.ParquetWriter(out_path, schema, compression="zstd") as writer:
        for batch in kept.iter_batches(batch_size=batch_size, columns=columns):
            latitudes = batch.column("decimallatitude").to_pylist()
            longitudes = batch.column("decimallongitude").to_pylist()
            # Each resolution is binned straight from the coordinates, as in
            # build_hex_aggregates.py (never rolled up from a finer cell).
            arrays = batch.columns + [
                pa.array(h3_cells(latitudes, longitudes, r), pa.string())
                for r in H3_RESOLUTIONS
            ]
            writer.write_table(pa.Table.from_arrays(arrays, schema=schema))


def stage_multimedia(txt_path, out_path):
    """Copy multimedia.txt to parquet with every column as text, adding
    file_row, the line's position in the file (0 = first data line).
    Returns the number of rows.

    Read with pyarrow's streaming reader, which hands the lines over in
    file order, so file_row is exactly the file order that media_order is
    based on.
    """
    header = read_header(txt_path)
    parse_options = pacsv.ParseOptions(
        delimiter="\t", quote_char=False, escape_char=False
    )
    # Only an empty field is NULL. pyarrow would otherwise also read text
    # like "NA" or "null" (which could be a real title) as NULL.
    convert_options = pacsv.ConvertOptions(
        column_types={c: pa.string() for c in header},
        null_values=[""],
        strings_can_be_null=True,
    )
    reader = pacsv.open_csv(
        txt_path,
        read_options=pacsv.ReadOptions(block_size=64 << 20),
        parse_options=parse_options,
        convert_options=convert_options,
    )

    schema = pa.schema([(c, pa.string()) for c in header] + [("file_row", pa.int64())])
    n_rows = 0
    with pq.ParquetWriter(out_path, schema) as writer:
        for batch in reader:
            file_row = pa.array(range(n_rows, n_rows + batch.num_rows), pa.int64())
            table = pa.Table.from_batches([batch]).append_column("file_row", file_row)
            writer.write_table(table)
            n_rows += batch.num_rows
    return n_rows


def write_empty_multimedia(out_path):
    """Write an empty staged multimedia file, for an archive that has no
    multimedia.txt."""
    names = ["gbifID"] + [source for _, source in MEDIA_COLUMNS] + ["file_row"]
    types = [pa.string()] * (len(names) - 1) + [pa.int64()]
    pq.write_table(pa.schema(list(zip(names, types))).empty_table(), out_path)


# License values read as the Public Domain Mark when they are the whole
# value. Case, punctuation and extra spaces don't matter ("Public Domain."
# matches "public domain"). A value that only mentions the public domain,
# such as "Not in the public domain", is not read as PDM. Add forms here.
PUBLIC_DOMAIN_MARK_TEXTS = [
    "public domain",
    "public domain mark",
    "public domain mark 1.0",
    "pdm",
    "pdm 1.0",
    "cc pdm",
    "cc pdm 1.0",
]


def normalise_license_text(value):
    """Return value lowercased, with every run of characters other than
    letters and digits turned into one space, and trimmed."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", value.lower()).split())


def parse_license_code(value):
    """Return a short standard code (CC0_1_0, CC_BY_4_0, CC_BY_NC_SA_3_0,
    PDM_1_0, ...) for a license value, or None if it can't be read.

    Reads Creative Commons URLs ("http://creativecommons.org/licenses/by/4.0/"),
    short forms anywhere in free text ("Anna Feng (cc-by-sa)",
    "CC BY-NC 4.0"), GBIF's underscore codes ("CC_BY_NC_4_0", "CC0_1_0") and
    spelled-out names ("Creative Commons Attribution NonCommercial 4.0").
    When the value names no version, as in "(cc-by-sa)", the code has no
    version either (CC_BY_SA), rather than guessing one.

    A value that is exactly one of PUBLIC_DOMAIN_MARK_TEXTS ("Public
    Domain", "CC PDM 1.0") is read as the Public Domain Mark.
    """
    if not value:
        return None
    text = value.strip().lower()

    # Word edges are written as "no letter or digit next to it" rather
    # than \b, because \b treats "_" as part of a word, so it would never
    # find the end of "by" in "cc_by_4_0".
    # CC0 and the Public Domain Mark have a single version, 1.0.
    if "publicdomain/zero" in text or re.search(
        r"(?<![a-z0-9])cc[\s_-]?0(?![a-z0-9])", text
    ):
        return "CC0_1_0"
    if "publicdomain/mark" in text or normalise_license_text(text) in {
        normalise_license_text(t) for t in PUBLIC_DOMAIN_MARK_TEXTS
    }:
        return "PDM_1_0"

    url = re.search(r"creativecommons\.org/licenses/([a-z-]+)/(\d+(?:\.\d+)?)", text)
    short = re.search(
        r"(?<![a-z0-9])cc[\s_-]+(by(?:[\s_-]+(?:nc|sa|nd))*)(?![a-z0-9])"
        r"(?:[\s_-]+v?(\d+(?:[._]\d+)?))?",
        text,
    )
    if url:
        parts = url.group(1).split("-")
        version = url.group(2)
    elif short:
        parts = re.split(r"[\s_-]+", short.group(1))
        version = short.group(2)
    elif "creative commons" in text and "attribution" in text:
        parts = ["by"]
        if re.search(r"non[\s-]?commercial", text):
            parts.append("nc")
        if re.search(r"share[\s-]?alike", text):
            parts.append("sa")
        if re.search(r"no[\s-]?deriv", text):
            parts.append("nd")
        found = re.search(r"\b(\d\.\d)\b", text)
        version = found.group(1) if found else None
    else:
        return None

    # A real CC license is BY plus any of NC, SA, ND, never both SA and ND.
    if parts[0] != "by" or not set(parts[1:]) <= {"nc", "sa", "nd"}:
        return None
    if "sa" in parts and "nd" in parts:
        return None

    # Write the parts in the standard order (BY_NC_SA, not BY_SA_NC).
    code = "CC_" + "_".join(["BY"] + [p.upper() for p in ("nc", "sa", "nd") if p in parts])
    if version:
        version = version.replace("_", ".")
        if "." not in version:
            version += ".0"
        code += "_" + version.replace(".", "_")
    return code


def build_media(con, staged_media_path, occurrence_path, out_path):
    """Write bc_media.parquet: the media items of records kept in
    bc_occurrence, numbered within each record in file order, with a
    license_code."""
    # The license values repeat a lot, so each distinct value is parsed
    # once in Python and joined back on.
    licenses = [
        row[0]
        for row in con.execute(
            f"""SELECT DISTINCT license FROM read_parquet('{staged_media_path}')
                WHERE license IS NOT NULL"""
        ).fetchall()
    ]
    license_table = pa.table(
        {
            "license": pa.array(licenses, pa.string()),
            "license_code": pa.array([parse_license_code(v) for v in licenses], pa.string()),
        }
    )
    con.register("license_codes", license_table)

    renamed = ", ".join(f'"{source}" AS "{name}"' for name, source in MEDIA_COLUMNS)
    # Every output column is named explicitly: duckdb names are not case
    # sensitive, so without an alias "gbifID" would keep its original case.
    select = ", ".join(f'm."{name}" AS "{name}"' for name, _ in MEDIA_COLUMNS)
    # media_order is numbered over all of a record's items before any are
    # dropped. Only whole records are dropped, so this is the same as
    # numbering after.
    con.execute(
        f"""
        COPY (
            SELECT m.gbifid AS gbifid, m.media_order AS media_order, {select},
                   lc.license_code AS license_code
            FROM (
                SELECT "gbifID" AS gbifid, file_row, {renamed},
                       CAST(row_number() OVER (PARTITION BY "gbifID" ORDER BY file_row)
                            AS INTEGER) AS media_order
                FROM read_parquet('{staged_media_path}')
            ) AS m
            LEFT JOIN license_codes AS lc ON lc.license = m.license
            WHERE m.gbifid IN (SELECT gbifid FROM read_parquet('{occurrence_path}'))
            ORDER BY m.file_row
        ) TO '{out_path}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )
    con.unregister("license_codes")


def clean_text(element):
    """Return an XML element's text with runs of whitespace collapsed to
    one space, or None if the element is missing or empty."""
    if element is None:
        return None
    text = " ".join("".join(element.itertext()).split())
    return text or None


def normalise_doi(value):
    """Return a bare DOI ("10.15468/qqawta") from a DOI written as
    "doi:...", "https://doi.org/..." or bare, or None if value isn't one."""
    if not value:
        return None
    found = re.search(r"\b(10\.\d{4,9}/\S+)", value.strip())
    return found.group(1).rstrip(".") if found else None


def read_dataset_eml(xml_bytes):
    """Return the datasetkey, title, citation, license and DOI from one
    dataset/*.xml (EML) file of the archive."""
    root = ET.fromstring(xml_bytes)
    dataset = root.find("dataset")

    # The license is in <licensed> on most datasets; older metadata only
    # links it from the <intellectualRights> text.
    license_value = None
    licensed = dataset.find("licensed")
    if licensed is not None:
        license_value = clean_text(licensed.find("identifier")) or clean_text(
            licensed.find("url")
        )
    if license_value is None:
        rights = dataset.find("intellectualRights")
        if rights is not None:
            link = rights.find(".//ulink")
            license_value = link.get("url") if link is not None else clean_text(rights)

    citation = clean_text(root.find("additionalMetadata/metadata/gbif/citation"))

    # The DOI is one of the <alternateIdentifier>s. If none is a DOI, fall
    # back to the doi.org link in the citation.
    doi = None
    for alt in dataset.findall("alternateIdentifier"):
        doi = normalise_doi(clean_text(alt))
        if doi:
            break
    if doi is None and citation:
        found = re.search(r"doi\.org/(10\.\S+)", citation)
        doi = normalise_doi(found.group(1)) if found else None

    return {
        "datasetkey": root.get("packageId"),
        "title": clean_text(dataset.find("title")),
        "citation": citation,
        "license": license_value,
        "doi": doi,
    }


def build_datasets(con, archive, staged_path, occurrence_path, out_path):
    """Write bc_datasets.parquet: one row per dataset in the archive's
    dataset/ folder (plus any dataset that has records but no metadata
    file), with its publisher and record count in bc_occurrence.

    Returns a list of (datasetkey, publishers) for datasets whose records
    name more than one publisher, so the summary can report them.
    """
    emls = [
        read_dataset_eml(archive.read(name))
        for name in archive.namelist()
        if name.startswith("dataset/") and name.endswith(".xml")
    ]
    con.register("emls", pa.Table.from_pylist(
        emls,
        schema=pa.schema([(c, pa.string()) for c in
                          ["datasetkey", "title", "citation", "license", "doi"]]),
    ))

    # Publisher is taken from all of a dataset's records in the download,
    # before filtering, so datasets with nothing left in BC still get one.
    # A dataset should have a single publisher; if not, the most common one
    # is kept and the dataset is reported.
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE publishers AS
        SELECT datasetkey, publisher, count(*) AS n
        FROM read_parquet('{staged_path}')
        GROUP BY ALL
        """
    )
    con.execute(
        f"""
        COPY (
            WITH pub AS (
                SELECT datasetkey, publisher FROM publishers
                WHERE publisher IS NOT NULL
                QUALIFY row_number() OVER (
                    PARTITION BY datasetkey ORDER BY n DESC, publisher) = 1
            ),
            counts AS (
                SELECT datasetkey, count(*) AS bc_record_count
                FROM read_parquet('{occurrence_path}')
                GROUP BY datasetkey
            ),
            keys AS (
                SELECT datasetkey FROM emls
                UNION
                SELECT DISTINCT datasetkey FROM publishers
            )
            SELECT k.datasetkey, e.title, e.citation, e.license, e.doi,
                   pub.publisher,
                   coalesce(c.bc_record_count, 0)::BIGINT AS bc_record_count
            FROM keys AS k
            LEFT JOIN emls AS e USING (datasetkey)
            LEFT JOIN pub USING (datasetkey)
            LEFT JOIN counts AS c USING (datasetkey)
            ORDER BY bc_record_count DESC, k.datasetkey
        ) TO '{out_path}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )
    con.unregister("emls")

    return con.execute(
        """SELECT datasetkey, list(publisher ORDER BY n DESC)
           FROM publishers WHERE publisher IS NOT NULL
           GROUP BY datasetkey HAVING count(*) > 1"""
    ).fetchall()


def read_download_metadata(archive):
    """Return the archive date, human-readable query and any download DOI
    found in the archive's metadata.xml, citations.txt and rights.txt."""
    root = ET.fromstring(archive.read("metadata.xml"))
    date = clean_text(root.find("additionalMetadata/metadata/gbif/dateStamp"))

    # The query is the JSON-like block in the abstract, between "matching
    # the query:" and the list of datasets.
    query = None
    abstract = "".join(root.find("dataset/abstract").itertext())
    found = re.search(r"matching the query:\s*(\{.*?\n\})", abstract, re.DOTALL)
    if found:
        try:
            query = json.loads(found.group(1))
        except json.JSONDecodeError:
            query = found.group(1)

    doi = None
    for name in ("metadata.xml", "citations.txt", "rights.txt"):
        if name in archive.namelist():
            match = DOWNLOAD_DOI_PATTERN.search(archive.read(name).decode("utf-8", "replace"))
            if match:
                doi = match.group(0).lower()
                break
    return date, query, doi


def fetch_download_api(key):
    """Return GBIF's download API record for this key, or None if the API
    can't be reached."""
    try:
        resp = requests.get(GBIF_DOWNLOAD_API + key, timeout=30)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as err:
        print(f"WARNING: could not read the GBIF download API for {key}: {err}")
        return None


def read_col_release(zip_path, key):
    """Return the col_release that request_gbif_download.py recorded in
    <key>.download.json next to the zip, or None if there is none."""
    path = os.path.join(os.path.dirname(os.path.abspath(zip_path)), f"{key}.download.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f).get("col_release")


def write_download_info(archive, key, zip_path, out_path):
    """Write download_info.json: the download key, DOI, date, query and the
    Catalogue of Life release. The DOI comes from the archive if it has one,
    otherwise from the GBIF download API. The release (col_release) is
    copied from <key>.download.json next to the zip, where
    request_gbif_download.py recorded it; it is null if that file or the
    value is missing. Returns the dict written."""
    date, query, doi = read_download_metadata(archive)
    doi_source = "archive" if doi else None

    api = fetch_download_api(key)
    if doi is None and api and api.get("doi"):
        doi = api["doi"].lower()
        doi_source = "gbif_download_api"

    info = {
        "download_key": key,
        "doi": doi,
        "doi_url": f"https://doi.org/{doi}" if doi else None,
        "doi_source": doi_source,
        # When GBIF built the archive, from metadata.xml.
        "date": date,
        # The query as GBIF wrote it in metadata.xml.
        "query": query,
        # The machine-readable query and other details, from the API.
        "predicate": (api or {}).get("request", {}).get("predicate"),
        "created": (api or {}).get("created"),
        "total_records": (api or {}).get("totalRecords"),
        "license": (api or {}).get("license"),
        "source_zip": os.path.basename(zip_path),
        # Which Catalogue of Life release the specieskeys are ids in.
        "col_release": read_col_release(zip_path, key),
    }
    if doi:
        info["citation"] = (
            f"GBIF.org ({(date or '')[:10]}) GBIF Occurrence Download "
            f"https://doi.org/{doi}"
        )
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return info


def count(con, path):
    """Return the number of rows in a parquet file."""
    return con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]


def print_media_licenses(con, media_path):
    """Print how many media items have each license_code, and the original
    license values that could not be read."""
    print("\nbc_media license_code counts:")
    for code, n in con.execute(
        f"""SELECT coalesce(license_code, '(empty)'), count(*)
            FROM read_parquet('{media_path}') GROUP BY 1 ORDER BY 2 DESC"""
    ).fetchall():
        print(f"  {code:<20} {n:>10,}")

    unread = con.execute(
        f"""SELECT license, count(*) FROM read_parquet('{media_path}')
            WHERE license IS NOT NULL AND license_code IS NULL
            GROUP BY 1 ORDER BY 2 DESC"""
    ).fetchall()
    print(f"License values that could not be read ({len(unread)}):")
    for value, n in unread:
        print(f"  {n:>6,}  {value}")


def main():
    """Build every table from one GBIF Darwin Core Archive download."""
    parser = argparse.ArgumentParser(
        description="Build the BC occurrence, media, dataset and species image "
        "tables from a GBIF Darwin Core Archive download."
    )
    parser.add_argument("--zip", required=True, help="The GBIF download zip.")
    parser.add_argument("--outdir", required=True, help="Directory to write the tables into.")
    parser.add_argument(
        "--workdir",
        default=None,
        help="Where to put the temporary files (default: the system temp "
        "folder). Needs room for occurrence.txt unzipped, about 60 GB for all "
        "of BC.",
    )
    parser.add_argument(
        "--memory-limit",
        default="10GB",
        help="Most memory DuckDB may use before it spills to --workdir "
        "(default 10GB). Keep it below the memory your job is given.",
    )
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument(
        "--min-kept-share",
        type=float,
        default=0.80,
        help="Stop if fewer than this share of the download's records are kept "
        "(default 0.80; October 2026 kept about 0.95).",
    )
    args = parser.parse_args()
    if not 0 <= args.min_kept_share <= 1:
        parser.error("--min-kept-share must be between 0 and 1")

    key = download_key_from_zip(args.zip)
    os.makedirs(args.outdir, exist_ok=True)
    occurrence_path = os.path.join(args.outdir, "bc_occurrence.parquet")
    media_path = os.path.join(args.outdir, "bc_media.parquet")
    datasets_path = os.path.join(args.outdir, "bc_datasets.parquet")
    species_image_path = os.path.join(args.outdir, "bc_species_image.parquet")
    info_path = os.path.join(args.outdir, "download_info.json")

    print(f"Download: {key}")
    print(f"Zip:      {args.zip}")
    print(f"Output:   {args.outdir}\n")
    t_all = time.time()

    geometry = get_bc_geometry()

    # Everything temporary goes in one folder, deleted at the end even if
    # the run fails: the extracted text files, the intermediate parquets and
    # DuckDB's spill files.
    tmp = tempfile.TemporaryDirectory(dir=args.workdir)
    tmpdir = tmp.name
    spill_dir = os.path.join(tmpdir, "duckdb_spill")
    con = connect(args.threads, args.memory_limit, spill_dir)
    peak_tmp = 0
    try:
        archive = zipfile.ZipFile(args.zip)
        boundary_path = os.path.join(tmpdir, "bc_boundary.parquet")
        staged_path = os.path.join(tmpdir, "occurrence_staged.parquet")
        kept_path = os.path.join(tmpdir, "occurrence_kept.parquet")
        staged_media_path = os.path.join(tmpdir, "multimedia_staged.parquet")

        write_boundary_parquet(con, geometry, boundary_path)

        # Only occurrence.txt is extracted here, and it is deleted as soon as
        # it is in parquet, so it never sits on disk next to multimedia.txt.
        log(t_all, "Extracting occurrence.txt...")
        occ_txt = extract_member(archive, "occurrence.txt", tmpdir)
        if occ_txt is None:
            raise RuntimeError("The archive has no occurrence.txt")
        log(t_all, "Converting occurrence.txt to bc_clean's columns and types...")
        n_staged = stage_occurrence(con, occ_txt, staged_path)
        peak_tmp = max(peak_tmp, dir_size(tmpdir))
        os.remove(occ_txt)
        print(f"Records in the download: {n_staged:,}")
        counts = status_counts(con, staged_path)
        print("Records by occurrenceStatus:")
        for value, n in counts:
            print(f"  {value if value is not None else '(empty)':<42} {n:>10,}")
        unknown = unknown_statuses(counts)
        if unknown:
            raise SystemExit(
                "occurrence.txt has occurrenceStatus values this script does not know: "
                + "; ".join(f"{value} ({n:,} records)" for value, n in unknown)
                + ". Known: " + ", ".join(PRESENT_STATUSES + NOT_PRESENT_STATUSES)
                + " and empty. Find out what the new value means before going on "
                "(build_bc_clean.PRESENT_STATUSES).")

        # The real filter: build_bc_clean's own function.
        log(t_all, "Filtering with build_bc_clean.build_clean()...")
        n_kept = build_clean(staged_path, boundary_path, kept_path)
        log(t_all, "Counting what each filter removed...")
        breakdown = removal_breakdown(con, staged_path, boundary_path)
        kept_in_breakdown = dict(breakdown).get("kept", 0)
        if kept_in_breakdown != n_kept:
            raise RuntimeError(
                f"Removal breakdown says {kept_in_breakdown:,} kept but "
                f"build_clean kept {n_kept:,}; the breakdown no longer matches "
                f"build_bc_clean.py's filter"
            )
        problem = kept_problem(n_staged, n_kept, breakdown, args.min_kept_share)
        if problem:
            print("\nRecords by the first filter that removes them:")
            for reason, n in breakdown:
                print(f"  {reason:<42} {n:>10,}")
            raise SystemExit(problem)
        log(t_all, "Writing bc_occurrence with the H3 cells...")
        write_occurrence(kept_path, occurrence_path)
        peak_tmp = max(peak_tmp, dir_size(tmpdir))
        os.remove(kept_path)

        log(t_all, "Building bc_media...")
        media_txt = extract_member(archive, "multimedia.txt", tmpdir)
        if media_txt is None:
            print("The archive has no multimedia.txt; bc_media will be empty.")
            write_empty_multimedia(staged_media_path)
            n_media_all = 0
        else:
            n_media_all = stage_multimedia(media_txt, staged_media_path)
            peak_tmp = max(peak_tmp, dir_size(tmpdir))
            os.remove(media_txt)
        build_media(con, staged_media_path, occurrence_path, media_path)

        log(t_all, "Building bc_datasets...")
        multi_publisher = build_datasets(
            con, archive, staged_path, occurrence_path, datasets_path
        )

        log(t_all, "Building bc_species_image...")
        beaty, beaty_missing, beaty_near_misses = find_beaty_datasets(con, datasets_path)
        build_species_image(con, occurrence_path, media_path, species_image_path)

        log(t_all, "Writing download_info.json...")
        info = write_download_info(archive, key, args.zip, info_path)
        archive.close()
        peak_tmp = max(peak_tmp, dir_size(tmpdir))
        # Summary.
        n_occ = count(con, occurrence_path)
        n_media = count(con, media_path)
        n_datasets = count(con, datasets_path)
        n_species_image = count(con, species_image_path)
        n_species = con.execute(
            f"""SELECT count(DISTINCT specieskey) FROM read_parquet('{occurrence_path}')"""
        ).fetchone()[0]

        print("\nRecords by the first filter that removes them:")
        for reason, n in breakdown:
            print(f"  {reason:<42} {n:>10,}")
        print(f"  {'removed in total':<42} {n_staged - n_occ:>10,}")

        print(f"\nbc_occurrence:    {n_occ:>10,} records")
        print(f"bc_media:         {n_media:>10,} items "
              f"(of {n_media_all:,} in multimedia.txt)")
        print(f"bc_datasets:      {n_datasets:>10,} datasets")
        print(f"bc_species_image: {n_species_image:>10,} species "
              f"(of {n_species:,} species with records)")
        for reason, n in species_without_image(
            con, occurrence_path, media_path, species_image_path
        ):
            print(f"  no image, {reason}: {n:,}")
        for description, ok in check_species_image(
            con, occurrence_path, media_path, species_image_path
        ):
            print(f"  {'PASS' if ok else 'FAIL'}  {description}")
        print("  species by license_rank:")
        for rank, source, n in con.execute(
            f"""SELECT license_rank, license_source, count(*)
                FROM read_parquet('{species_image_path}') GROUP BY ALL ORDER BY 1"""
        ).fetchall():
            print(f"    {rank}  {source:<26} {n:>10,}")

        blank_counts = beaty_blank_license_counts(
            con, occurrence_path, media_path, species_image_path
        )
        print(f"\nBeaty Biodiversity Museum datasets ({len(beaty)} of "
              f"{len(BEATY_DATASET_KEYS)} listed). Their images with no license are "
              f"ranked {BEATY_BLANK_LICENSE_RANK} but fail the credit check, so none "
              f"is used for now. Columns: records, media items, blank license, of "
              f"those StillImages, species pictures from it:")
        for datasetkey, title, publisher, n in beaty:
            n_media, n_blank, n_blank_still, n_species = blank_counts[datasetkey]
            print(f"  {datasetkey}  {n:>9,} {n_media:>9,} {n_blank:>9,} "
                  f"{n_blank_still:>9,} {n_species:>7,}  {title}  [{publisher}]")
        for datasetkey in beaty_missing:
            print(f"  WARNING: listed Beaty dataset {datasetkey} is not in bc_datasets")
        print(f"Not on the Beaty list but possibly related ({len(beaty_near_misses)}):")
        for datasetkey, title, publisher, n in beaty_near_misses:
            print(f"  {datasetkey}  {n:>9,} records  {title}  [{publisher}]")

        print_media_licenses(con, media_path)

        for datasetkey, publishers in multi_publisher:
            print(f"WARNING: dataset {datasetkey} has several publishers: {publishers}")

        print(f"\nDOI: {info['doi']} (from {info['doi_source']})")
        release = info.get("col_release")
        if release:
            print(f"Catalogue of Life release: {release['checklistbank_key']} "
                  f"{release.get('alias')} (looked up {release.get('when')})")
        else:
            print(f"Catalogue of Life release: not recorded ({key}.download.json next to "
                  f"the zip has none); pass it to build_species_tables.py --col-release")
        print(f"Temporary space used: about {peak_tmp / 1e9:,.1f} GB at most "
              f"(not counting DuckDB's spill files)")
        print(f"\nDone in {time.time() - t_all:.1f}s")

    finally:
        con.close()
        tmp.cleanup()


if __name__ == "__main__":
    main()
