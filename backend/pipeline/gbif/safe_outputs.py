"""
What it does: Helps a step write its outputs under temporary names and
  replace the real files only when every check has passed.
When to run: Never on its own: fetch_col_names.py (step 3),
  find_duplicate_species_names.py (step 4a), build_species_tables.py
  (step 6), build_hex_aggregates.py (step 7) and build_species_image.py
  use it.
Input: None: it only renames or deletes the calling step's files.
Output: None of its own: the calling step's real files, put in place.
Rules:
  1. The temporary name puts ".tmp" before the file's extensions
     (species_hex.tmp.parquet, bc_hex_r5.tmp.csv.gz).
  2. Temporary files left by an earlier run are deleted before a new
     run starts.
  3. Each real file is replaced in one rename, so it is never half
     written. After a failed check the real files are left as they
     were, and the temporary ones stay for inspection.
Details: below.

Helpers so a pipeline step never overwrites good outputs with bad ones.

A step writes each output to a temporary name in the same folder first
(species_hex.parquet becomes species_hex.tmp.parquet, bc_hex_r5.csv.gz
becomes bc_hex_r5.tmp.csv.gz), runs all its checks on the temporary files,
and only then replaces the real files. If a check fails, the real files are
left exactly as they were, and the temporary files stay where they are so
they can be looked at.

Used by build_species_tables.py, build_hex_aggregates.py,
build_species_image.py, fetch_col_names.py and
find_duplicate_species_names.py.
"""

import os


def temporary_path(path):
    """Return the temporary name for an output: ".tmp" goes before the
    file's extensions, so "a/b.parquet" gives "a/b.tmp.parquet" and
    "a/b.csv.gz" gives "a/b.tmp.csv.gz"."""
    folder, name = os.path.split(path)
    stem, dot, extensions = name.partition(".")
    return os.path.join(folder, f"{stem}.tmp{dot}{extensions}")


def clear_temporary(paths):
    """Delete temporary files left over from an earlier run, so a new run
    never reads or reports an old one by mistake. paths are the real
    output paths."""
    for path in paths:
        temporary = temporary_path(path)
        if os.path.exists(temporary):
            os.remove(temporary)


def replace_outputs(paths):
    """Move each temporary file onto its real name. Each move is a single
    rename in the same folder, so a real file is never half written."""
    for path in paths:
        os.replace(temporary_path(path), path)


def report_not_replaced(paths):
    """Print which real files were NOT replaced and where the temporary
    files are, after a failed check."""
    print("\nA check FAILED, so these files were NOT replaced (the previous "
          "versions are untouched):")
    for path in paths:
        state = "kept as it was" if os.path.exists(path) else "does not exist yet"
        print(f"  {path}  ({state})")
    print("The new files from this run are left here for inspection:")
    for path in paths:
        print(f"  {temporary_path(path)}")
