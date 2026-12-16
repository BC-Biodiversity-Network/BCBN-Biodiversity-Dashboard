"""
What it does: Builds the species card: names, BC status, records, picture.
Where you see it: Species map, the species card; GET /api/species/{key}.
Used by: main.py, cells.py, datasets.py, hexes.py, search.py and
  species_list.py.
Details: below.

Builds the species card for GET /api/species/{key}.

Where each part comes from:
    name, taxonomy, record counts, extent, image, top datasets
        species_card_gbif.parquet, one row per species after the key
        merge (so every count is by specieskey after the merge)
    conservation status and English name
        bcsee_status_by_gbif_species.parquet, joined on gbif_species_key
    the datasets (Lunaris and DataONE) that mention the species
        dataset_species_links.parquet (see datasets.py): how many datasets
        of the default group (bc_data, as the Datasets page shows by
        default) have a name linked to it

Years: with no year range the card is exactly as stored. With one (years,
checked by year_range in hexes.py, as for every other endpoint), the record
count and the first and last year count only the records from those years,
from species_year (each species' records per year, summed from
species_hex.parquet when the API starts, see prepare_rank_cards in
ranks.py; its totals are the card's own); records with no year are left
out and counted (records_no_year_left_out). The rest has no per-year
counts in the data, so it stays for all years, and the card lists those
numbers in all_years: the number of GBIF datasets, the GBIF datasets
with the most records, the records from merged keys and the extent.

A key that was merged into another (listed in a card's merged_keys) gets
the kept key's card, with merged_from saying which key was asked for.
name.merged_names lists the merged keys whose Catalogue of Life name is not
the card's own (a key merged because the Catalogue of Life lists its name
as a synonym, such as Accipiter cooperii in Astur cooperii), from the
card's merged_names column. A name that differs only by a subgenus in
brackets ("Acyrthosiphon pisum" for "Acyrthosiphon (Acyrthosiphon) pisum")
is left out: it is the same name.

The BCSEE block's state is one of:
    listed              BCSEE gives the species at least one shown status
                        (Red, Blue, Yellow, Exotic)
    in_bcsee_no_status  the species has BCSEE entries, none with a shown
                        status (Not Reviewed, Unknown, ...)
    not_in_bcsee        the species has no BCSEE entry at all
    unknown             the species has no row in the BCSEE file, and the
                        file leaves out species without a shown status, so
                        it cannot say which of the two cases above applies.
                        Only an older file gives this: the current one keeps
                        the species without a shown status, so a species
                        with no row is not_in_bcsee.
Every state carries the BCSEE source, its date and the date it was pulled,
so "not in BCSEE" is always "not in BCSEE as of that export".
"""

import re

from api.db import DATASET_DEFAULT_FRONTEND_GROUPS, SHOWN_STATUSES
from api.images import card_image

# The federal status fields of each BCSEE entry, the same list as
# FEDERAL_FIELDS in pipeline/bcsee/build_bcsee_status_display.py. They are
# passed on to the card as they are; the card decides how to show them.
FEDERAL_FIELDS = ["cosewic", "cosewic_date", "sara_schedule", "sara_status", "sara_date"]

# The card columns the endpoint reads, in the order the query returns them.
CARD_COLUMNS = [
    "specieskey", "scientificname", "col_name", "col_authorship", "name_source",
    "col_release", "kingdom", "phylum", "class", "order", "family", "genus",
    "record_count", "records_no_year", "first_year", "last_year", "n_datasets",
    "min_lat", "max_lat", "min_lon", "max_lon",
    "image_identifier", "image_references", "image_creator", "image_rightsholder",
    "image_license_code", "top_datasets", "merged_keys", "merged_record_count",
    "merged_names",
]

# A subgenus in brackets inside a name, such as " (Pyrobombus)". The same
# pattern as the subgenus-free names in search.py.
SUBGENUS = re.compile(r"\s*\([^)]*\)")

# The BCSEE columns the endpoint reads. bcsee_key is NULL when the species
# has no BCSEE row.
BCSEE_COLUMNS = ["bcsee_key", "statuses", "entries", "has_separate_bcsee_species"]

# One query for the card and its BCSEE row. "order" is quoted because it
# is a SQL word.
SPECIES_QUERY = f"""
    SELECT {", ".join(f'c."{column}"' for column in CARD_COLUMNS)},
           b.gbif_species_key AS bcsee_key, b.statuses, b.entries,
           b.has_separate_bcsee_species
    FROM species_card AS c
    LEFT JOIN bcsee_status AS b ON b.gbif_species_key = c.specieskey
    WHERE c.specieskey = ?
"""


def resolve_key(key, merged_keys):
    """Return (card_key, merged_from) for a requested key: the key whose
    card to show, and the old key that was asked for if it was merged
    (otherwise None). merged_keys is the old-key-to-kept-key dict made
    when the API starts."""
    if key in merged_keys:
        return merged_keys[key], key
    return key, None


def read_species_row(cursor, card_key):
    """Return the card and BCSEE columns for one key as a dict, or None if
    there is no card with that key."""
    row = cursor.execute(SPECIES_QUERY, [card_key]).fetchone()
    if row is None:
        return None
    return dict(zip(CARD_COLUMNS + BCSEE_COLUMNS, row))


def bcsee_state(row, includes_without_status):
    """Work out the BCSEE state of a species (see the top of this file):
    listed, in_bcsee_no_status, not_in_bcsee or unknown."""
    if row["bcsee_key"] is None:
        return "not_in_bcsee" if includes_without_status else "unknown"
    if any(status in SHOWN_STATUSES for status in row["statuses"] or []):
        return "listed"
    return "in_bcsee_no_status"


def without_subgenus(name):
    """Return a name without any subgenus in brackets."""
    return SUBGENUS.sub("", name or "").strip()


def merged_names(row):
    """Return the names of the keys merged into this card that are not the
    card's own name, as [{key, col_name, col_authorship}]. Names that differ
    only by a subgenus are the same name and are left out."""
    own = without_subgenus(row["col_name"])
    return [{"key": item["key"], "col_name": item["name"],
             "col_authorship": item["authorship"] or ""}
            for item in row["merged_names"] or []
            if without_subgenus(item["name"]) != own]


def english_name(entries):
    """Return the species' English name from BCSEE: the common name of its
    species-level BCSEE entry. Subspecies and population names ("White
    Sturgeon (Upper Kootenay River Population)") are not names of the
    species, so a species with no species-level entry has none (None)."""
    for entry in entries or []:
        if entry["is_species_level"] and (entry["common_label"] or "").strip():
            return entry["common_label"].strip()
    return None


def bcsee_block(row, includes_without_status, source):
    """Build the conservation status block. source holds status_source,
    status_source_date and status_pulled_on, from /api/meta.

    Each entry repeats the source and dates, so no status can ever be shown
    without them. scientific_label_source says where the entry's scientific
    label came from ("GBIF", or "BCSEE" when GBIF has no entry at that
    rank); it is called name_source in the BCSEE file, renamed here so it
    is not mixed up with the card's own name_source. Each entry also has
    its federal status (FEDERAL_FIELDS: COSEWIC's assessment and date, the
    SARA schedule, status and date) exactly as the BCSEE file has it, null
    when empty or when the file is older than those fields."""
    entries = [
        {
            "status": entry["status"],
            "scientific_label": entry["scientific_label"],
            "scientific_label_source": entry["name_source"],
            "common_label": entry["common_label"] or None,
            # BCSEE's own level for the entry (Species, Subspecies, Variety or
            # Population); None in a BCSEE file built before it was kept.
            "classification_level": entry.get("classification_level"),
            "is_species_level": entry["is_species_level"],
            "is_gbif_synonym": entry["is_gbif_synonym"],
            "element_codes": entry["element_codes"],
            # The entry's federal status, word for word from BCSEE; None in
            # a BCSEE file built before these fields were kept.
            **{field: entry.get(field) for field in FEDERAL_FIELDS},
            **source,
        }
        for entry in row["entries"] or []
    ]

    return {
        "state": bcsee_state(row, includes_without_status),
        **source,
        "statuses": row["statuses"] or [],
        "has_separate_bcsee_species": bool(row["has_separate_bcsee_species"]),
        "entries": entries,
    }


def mentioning_datasets(cursor, card_key):
    """Return how many datasets (Lunaris and DataONE) of the default front
    end group (DATASET_DEFAULT_FRONTEND_GROUPS) have a name linked to the
    species, with that group: {"count": N, "frontend_group": [...]}. The
    Datasets page filtered to the species shows the same datasets."""
    groups = list(DATASET_DEFAULT_FRONTEND_GROUPS)
    count = cursor.execute(
        """SELECT count(DISTINCT l.dataset_id)
           FROM dataset_species_links AS l JOIN datasets AS d ON d.id = l.dataset_id
           WHERE l.specieskey = ? AND list_contains(CAST(? AS VARCHAR[]), d.frontend_group)""",
        [card_key, groups]).fetchone()[0]
    return {"count": count, "frontend_group": groups}


def species_labels(cursor, keys):
    """Return {specieskey: {"col_name": ..., "english_name": ...}} for the
    keys that have a card: the card's Catalogue of Life name and its
    English name from BCSEE (None when it has none), as the card shows
    them."""
    if not keys:
        return {}
    rows = cursor.execute(
        """SELECT c.specieskey, c.col_name, b.entries
           FROM species_card AS c LEFT JOIN bcsee_status AS b ON b.gbif_species_key = c.specieskey
           WHERE list_contains(CAST(? AS VARCHAR[]), c.specieskey)""", [list(keys)]).fetchall()
    return {key: {"col_name": col_name, "english_name": english_name(entries)}
            for key, col_name, entries in rows}


def details_from_row(col_name, name_source, entries, statuses):
    """Return a species' details as the lists show them: {col_name,
    name_source, english_name, statuses}, the shown BCSEE statuses in the
    site's order (Red, Blue, Yellow, Exotic)."""
    return {"col_name": col_name, "name_source": name_source, "english_name": english_name(entries),
            "statuses": [status for status in SHOWN_STATUSES if status in (statuses or [])]}


def species_details(cursor, keys):
    """Return {specieskey: {col_name, name_source, english_name, statuses}}
    for the keys that have a card (see details_from_row)."""
    if not keys:
        return {}
    rows = cursor.execute(
        """SELECT c.specieskey, c.col_name, c.name_source, b.entries, b.statuses
           FROM species_card AS c LEFT JOIN bcsee_status AS b ON b.gbif_species_key = c.specieskey
           WHERE list_contains(CAST(? AS VARCHAR[]), c.specieskey)""", [list(keys)]).fetchall()
    return {key: details_from_row(col_name, name_source, entries, statuses)
            for key, col_name, name_source, entries, statuses in rows}


# The numbers of a card that stay for all years when a year range is asked
# for, because the data has no per-year counts for them, as the card lists
# them in all_years (a field of the card, "records.n_datasets" for one
# inside records).
ALL_YEARS_FIELDS = ["records.n_datasets", "records.merged_record_count", "top_datasets", "extent"]


def records_in_years(cursor, card_key, years):
    """Return one species' records for a year range (years, (from, to)) from
    species_year (as the rank card counts them): {record_count, first_year,
    last_year} for the records with a year in the range (first and last
    year None when there are none), and records_no_year_left_out and
    records_outside_years, the records that range leaves out (with no
    year, or with a year outside it)."""
    low, high = years
    count, first, last, no_year, outside = cursor.execute(
        """SELECT coalesce(sum(records) FILTER (WHERE year BETWEEN ? AND ?), 0),
                  min(year) FILTER (WHERE year BETWEEN ? AND ?),
                  max(year) FILTER (WHERE year BETWEEN ? AND ?),
                  coalesce(sum(records) FILTER (WHERE year IS NULL), 0),
                  coalesce(sum(records) FILTER (
                      WHERE year IS NOT NULL AND (year < ? OR year > ?)), 0)
           FROM species_year
           WHERE specieskey = ?""",
        [low, high, low, high, low, high, low, high, card_key]).fetchone()
    return {"record_count": int(count), "first_year": first, "last_year": last,
            "records_no_year_left_out": int(no_year), "records_outside_years": int(outside)}


# What a result shows for a key with no card (the API's checks make every
# key in species_hex have one, so this is only a guard).
NO_CARD = {"col_name": None, "name_source": None, "english_name": None, "statuses": []}


def build_species_card(data, key, years=None, year_from=None, year_to=None):
    """Return the species card for a requested key, or None if the key is
    neither a card key nor a key merged into one. data is the ApiData.
    years is the year range to count ((from, to), checked by year_range in
    hexes.py), or None for all years, which gives the card exactly as
    stored; year_from and year_to are the bounds as asked for (one may be
    None), returned as they are, as the map's answer does (see the top of
    this file)."""
    card_key, merged_from = resolve_key(key, data.merged_keys)
    cursor = data.cursor()
    row = read_species_row(cursor, card_key)
    if row is None:
        return None

    statuses = data.meta["statuses"]
    source = {
        "status_source": statuses["status_source"],
        "status_source_date": statuses["status_source_date"],
        "status_pulled_on": statuses["status_pulled_on"],
    }

    card = {
        "specieskey": row["specieskey"],
        "requested_key": key,
        "merged_from": merged_from,
        "name": {
            "col_name": row["col_name"],
            "col_authorship": row["col_authorship"],
            "scientificname": row["scientificname"],
            "name_source": row["name_source"],
            "col_release": row["col_release"],
            "merged_names": merged_names(row),
        },
        "english_name": english_name(row["entries"]),
        "english_name_source": source["status_source"],
        "taxonomy": {rank: row[rank] for rank in
                     ("kingdom", "phylum", "class", "order", "family", "genus")},
        "records": {
            "record_count": row["record_count"],
            "records_no_year": row["records_no_year"],
            "first_year": row["first_year"],
            "last_year": row["last_year"],
            "n_datasets": row["n_datasets"],
            "merged_keys": row["merged_keys"] or [],
            "merged_record_count": row["merged_record_count"],
        },
        # The furthest records north, south, east and west, as stored. Not
        # coarsened for any species: sensitive-species handling is not
        # decided yet, and the API refuses to start if it is asked for.
        "extent": {edge: row[edge] for edge in
                   ("min_lat", "max_lat", "min_lon", "max_lon")},
        "image": card_image(row),
        "top_datasets": row["top_datasets"] or [],
        "bcsee": bcsee_block(row, data.bcsee_includes_without_status, source),
        # The datasets (Lunaris and DataONE) that mention the species (not
        # the GBIF datasets of its records, which are in records.n_datasets).
        "mentioned_in_datasets": mentioning_datasets(cursor, card_key),
    }
    if years is None:
        return card

    # A year range: the record count and the first and last year count only
    # those years; the numbers listed in all_years stay for all years.
    card["records"].update(records_in_years(cursor, card_key, years))
    card["year_from"] = year_from
    card["year_to"] = year_to
    card["years_counted"] = list(years)
    card["all_years"] = list(ALL_YEARS_FIELDS)
    return card
