"""
What it does: Lists the species names that have more than one species
  key in the BC records, with each key's classification and record
  count.
When to run: Every month, step 4a of the monthly update, before
  lookup_duplicate_species_keys.py (step 4b).
Input:
  - bc_occurrence.parquet (--occurrence): one row per record. Written by
    build_dwca_tables.py (step 2).
Output:
  - duplicate_species_names.csv (--out): one row per species name and
    key, with columns species, specieskey, kingdom, phylum, class,
    order, family, genus and record_count. Read by
    backend/exploration/gbif/lookup_duplicate_species_keys.py (step 4b).
Rules:
  1. A record with no specieskey, or no species name, is left out
     (empty or only spaces counts as none).
  2. A species name is listed only if its records carry at least two
     different specieskeys. A name with one key is left out.
  3. One row per (species, specieskey). record_count is the number of
     records with that name and that key.
  4. One classification per row. If the key's records disagree, the
     whole combination of kingdom, phylum, class, order, family and
     genus found on the most records is used; a tie goes to the
     combination first in alphabetical order, level by level from
     kingdom down, a filled value before an empty one. This is the
     same rule build_species_tables.py (step 6) uses for the species
     card. Values are never mixed from different records.
  5. An empty classification value is written as an empty cell.
  6. Rows are sorted by species, then record_count from most to fewest,
     then specieskey.
  7. Writes to a temporary file first and replaces the real file only
     if every check passes: the columns step 4b needs are all there, no
     specieskey is empty, every name has at least two keys, no
     (species, specieskey) appears twice, and the record counts add up
     to the records of those names. Otherwise the real file is left as
     it was, and the run exits with status 1.
Details: below.

Why this step exists: some species names are carried by two (rarely more)
Catalogue of Life keys in GBIF's records, for example a name that came
into the Catalogue of Life twice from two source checklists. Step 4b looks
up each such key, and step 5 (make_species_key_merge.py) decides which
pairs are the same species. Until this script, the list was made by hand
on the server (October 13, 2026) and the query was not kept.

What step 4b and step 5 need from this file, from their code:
  - lookup_duplicate_species_keys.py stops unless the file has species,
    specieskey, kingdom, phylum and record_count. It reads record_count
    as a number (an empty cell counts as 0), and copies class, order,
    family and genus through to its own output.
  - make_species_key_merge.py then compares kingdom to genus and the
    species name between the keys of a name, letter for letter, and
    treats an empty cell (or only spaces) as an empty value. So each key
    must have exactly one classification, and a missing value must be an
    empty cell, never a word like "NULL".

The rule for a key whose records disagree (rule 4), with an example: a
key with 5 records saying family Apidae and 2 saying Megachilidae gets
Apidae, with all of its other levels taken from those same 5 records. A
key with 3 records with a family and 3 without gets the filled one,
because a filled value sorts before an empty one. GBIF gives every record
of a key the same classification within one download, so this should
almost never happen; the rule is there so the output is always the same.

Empty values: a classification value that is empty or only spaces is
treated as missing, so "" and a real missing value count as the same.

The query is plain SQL that runs on DuckDB 0.10.3 (the server's version)
and on newer versions.

Run (from backend/):
    python pipeline/gbif/find_duplicate_species_names.py \\
        --occurrence ~/bcbn/data/gbif_tables/bc_occurrence.parquet \\
        --out ~/bcbn/data/gbif_tables/duplicate_species_names.csv \\
        --memory-limit 8GB --threads 8 --temp-dir ~/bcbn/data/tmp/duckdb_duplicates
"""

import argparse
import csv
import os
import sys
from collections import defaultdict

import duckdb

from safe_outputs import (clear_temporary, replace_outputs, report_not_replaced,
                          temporary_path)

# The output columns, in order. The same as the file made by hand in
# October 2026, and the first nine columns of step 4b's own output.
COLUMNS = ["species", "specieskey", "kingdom", "phylum", "class", "order",
           "family", "genus", "record_count"]

# The columns lookup_duplicate_species_keys.py stops without (its
# read_input).
LOOKUP_NEEDS = ["species", "specieskey", "kingdom", "phylum", "record_count"]

# The classification levels written for each key, from the top down.
LEVELS = ["kingdom", "phylum", "class", "order", "family", "genus"]


def connect(threads, memory_limit, temp_dir):
    """Open a DuckDB connection with a thread count, a memory limit and,
    if given, a folder to spill to when the memory limit is reached."""
    con = duckdb.connect(config={"threads": threads, "memory_limit": memory_limit})
    if temp_dir:
        os.makedirs(temp_dir, exist_ok=True)
        con.execute(f"SET temp_directory='{sql_text(temp_dir)}'")
    return con


def sql_text(text):
    """Return text ready to go inside single quotes in SQL (a quote is
    doubled), for file paths."""
    return text.replace("'", "''")


def check_input(con, occurrence_path):
    """Stop if the occurrence file is missing or lacks a column this
    script reads."""
    if not os.path.exists(occurrence_path):
        raise SystemExit(f"{occurrence_path} not found: run build_dwca_tables.py first.")
    found = {row[0] for row in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{sql_text(occurrence_path)}')").fetchall()}
    missing = [c for c in ["species", "specieskey"] + LEVELS if c not in found]
    if missing:
        raise SystemExit(f"{occurrence_path} has no column(s) {missing}")


def duplicate_names_query(occurrence_path):
    """Return the SQL that gives one row per (species, specieskey) of every
    species name with two or more keys, already sorted (rules 1 to 6).

    Step by step:
      records  the records with a species name and a specieskey, with
               blank classification values turned into missing ones;
      names    the species names with two or more keys;
      combos   for each (species, specieskey) of those names, each
               classification combination and its record count;
      picked   the combination with the most records per (species,
               specieskey), ties alphabetical with filled values first;
      counts   the record count of each (species, specieskey).
    """
    levels = ", ".join(f'"{level}"' for level in LEVELS)
    prefixed = {table: ", ".join(f'{table}."{level}"' for level in LEVELS)
                for table in ("r", "p")}
    cleaned = ",\n                   ".join(
        f"NULLIF(trim(\"{level}\"), '') AS \"{level}\"" for level in LEVELS)
    order_levels = ", ".join(f'"{level}" ASC NULLS LAST' for level in LEVELS)
    return f"""
        WITH records AS (
            SELECT species, specieskey,
                   {cleaned}
            FROM read_parquet('{sql_text(occurrence_path)}')
            WHERE specieskey IS NOT NULL AND trim(specieskey) <> ''
              AND species IS NOT NULL AND trim(species) <> ''
        ),
        names AS (
            SELECT species
            FROM records
            GROUP BY species
            HAVING count(DISTINCT specieskey) >= 2
        ),
        combos AS (
            SELECT r.species, r.specieskey, {prefixed["r"]},
                   count(*) AS n
            FROM records r
            JOIN names USING (species)
            GROUP BY r.species, r.specieskey, {prefixed["r"]}
        ),
        picked AS (
            SELECT species, specieskey, {levels}
            FROM combos
            QUALIFY row_number() OVER (
                PARTITION BY species, specieskey
                ORDER BY n DESC, {order_levels}) = 1
        ),
        counts AS (
            SELECT species, specieskey, sum(n) AS record_count
            FROM combos
            GROUP BY species, specieskey
        )
        SELECT p.species, p.specieskey, {prefixed["p"]},
               c.record_count
        FROM picked p
        JOIN counts c USING (species, specieskey)
        ORDER BY p.species, c.record_count DESC, p.specieskey
    """


def write_names(con, occurrence_path, out_path):
    """Write the duplicate names CSV to out_path (the temporary file), with
    a header, empty cells for missing values, and no quotes unless a value
    needs them."""
    con.execute(
        f"""COPY ({duplicate_names_query(occurrence_path)})
            TO '{sql_text(out_path)}' (FORMAT CSV, HEADER TRUE, DELIMITER ',')""")


def expected_record_total(con, occurrence_path, names):
    """Return the number of records (with a species name and a specieskey)
    whose species name is one of names, counted straight from the
    occurrence file, for the record-count check."""
    if not names:
        return 0
    con.execute("CREATE OR REPLACE TEMP TABLE check_names (species VARCHAR)")
    con.executemany("INSERT INTO check_names VALUES (?)", [[n] for n in names])
    return con.execute(
        f"""SELECT count(*)
            FROM read_parquet('{sql_text(occurrence_path)}') o
            JOIN check_names USING (species)
            WHERE o.specieskey IS NOT NULL AND trim(o.specieskey) <> ''""").fetchone()[0]


def read_written(path):
    """Read the written CSV back the way step 4b reads it, and return its
    header and its rows as dicts."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def check_output(header, rows, expected_total):
    """Run every check on the written file. Returns (name, PASS or FAIL,
    detail) for each."""
    results = []
    missing = [c for c in COLUMNS if c not in header]
    results.append(("all columns there, step 4b's included",
                    "PASS" if not missing and header == COLUMNS else "FAIL",
                    f"missing {missing}" if missing else
                    ("in order" if header == COLUMNS else f"order is {header}")))
    if missing:
        return results

    empty_keys = [r for r in rows if not r["specieskey"].strip()]
    results.append(("no empty specieskey", "PASS" if not empty_keys else "FAIL",
                    f"{len(empty_keys):,} rows with none"))

    keys_per_name = defaultdict(set)
    for row in rows:
        keys_per_name[row["species"]].add(row["specieskey"])
    lonely = sorted(name for name, keys in keys_per_name.items() if len(keys) < 2)
    results.append(("every name has at least two keys", "PASS" if not lonely else "FAIL",
                    f"{len(lonely):,} names with one key"
                    + (f" (e.g. {', '.join(lonely[:3])})" if lonely else "")))

    pairs = [(r["species"], r["specieskey"]) for r in rows]
    repeated = len(pairs) - len(set(pairs))
    results.append(("one row per (species, specieskey)", "PASS" if not repeated else "FAIL",
                    f"{repeated:,} repeated rows"))

    total = sum(int(r["record_count"] or 0) for r in rows)
    results.append(("record counts add up to these names' records",
                    "PASS" if total == expected_total else "FAIL",
                    f"{total:,} in the file, {expected_total:,} in the records"))
    return results


def print_results(results):
    """Print each check as PASS or FAIL with its detail."""
    print("\nChecks:")
    for name, verdict, detail in results:
        print(f"  {verdict}  {name}: {detail}")


def main():
    """Write the duplicate names CSV under its temporary name, check it, and
    replace the real file only if every check passes."""
    parser = argparse.ArgumentParser(
        description="List the species names with more than one specieskey in "
        "bc_occurrence.parquet (step 4a of the monthly update).")
    parser.add_argument("--occurrence", required=True,
                        help="bc_occurrence.parquet from build_dwca_tables.py.")
    parser.add_argument("--out", required=True,
                        help="The CSV to write (duplicate_species_names.csv).")
    parser.add_argument(
        "--memory-limit", default="10GB",
        help="Most memory DuckDB may use before it spills to --temp-dir "
        "(default 10GB). Keep it below the memory your job is given.")
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument(
        "--temp-dir", default=None,
        help="Where DuckDB spills to when it reaches --memory-limit "
        "(default: DuckDB's own choice).")
    args = parser.parse_args()

    occurrence_path = os.path.expanduser(args.occurrence)
    out_path = os.path.expanduser(args.out)
    temp_dir = os.path.expanduser(args.temp_dir) if args.temp_dir else None
    tmp_path = temporary_path(out_path)

    con = connect(args.threads, args.memory_limit, temp_dir)
    check_input(con, occurrence_path)
    out_folder = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(out_folder, exist_ok=True)
    clear_temporary([out_path])

    print(f"Records: {occurrence_path}")
    print(f"Output:  {out_path}")
    write_names(con, occurrence_path, tmp_path)

    header, rows = read_written(tmp_path)
    names = sorted({r.get("species", "") for r in rows})
    expected_total = expected_record_total(con, occurrence_path, names)
    results = check_output(header, rows, expected_total)

    keys_per_name = defaultdict(int)
    for row in rows:
        keys_per_name[row.get("species", "")] += 1
    sizes = defaultdict(int)
    for count in keys_per_name.values():
        sizes[count] += 1
    print(f"\nNames with more than one key: {len(names):,}; rows (keys): {len(rows):,}")
    print(f"Keys per name: {dict(sorted(sizes.items()))}")
    print_results(results)

    if any(verdict == "FAIL" for _, verdict, _ in results):
        report_not_replaced([out_path])
        return 1
    replace_outputs([out_path])
    print(f"\nAll checks passed; wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
