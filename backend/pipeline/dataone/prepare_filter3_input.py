"""
What it does: Makes the input folders for DataONE filter 3's geography
  run on Fir, in exactly the Lunaris format, with the DataONE prompt
  variant.
When to run: With a new DataONE harvest, step D8b (how often is not
  decided yet). The folder is then run on Fir with the Lunaris L6b
  scripts (geo_filter_submit.sh with this folder; D8c).
Where it runs: the Mac; the folders are then copied to Fir.
Input:
  - data/dataone/filter3/filter3_rules.parquet. Written by
    build_filter3_rules.py (D8a).
  - The records' fields and boxes, through filter3_records.py.
  - data/dataone/filter2_results/filter2_union.parquet, for how many
    records filter 2 keeps. Written by build_filter2_union.py (D7c).
  - The three label files, in pipeline/dataone/label_sets/ (the LABEL
    settings in dataone_settings.py; in git).
  - --bc-boundary (default frontend/src/geo/bc_boundary_gbif.wkt, the
    setting BC_BOUNDARY) and bc_places.csv (pipeline/lunaris).
Output: in data/dataone/filter3_input/.
  - The full and test folders (FILTER3_FULL_INPUT_NAME and
    FILTER3_TEST_INPUT_NAME in dataone_settings.py, now
    dataone_needs_llm/ and dataone_label_test/): sample.csv,
    records.jsonl.gz and input.json (with geo_prompt_variant dataone).
    Read by geo_filter_run.py (L6b) on Fir; dataone_needs_llm also by
    build_filter3_final.py (D8d).
Rules:
  1. dataone_needs_llm: every record with route llm, in the rules
     table's order; dataone_label_test: the labelled records with route
     llm, set by set.
  2. Every pass 1 prompt is built twice, from the record and its JSON
     copy, and must be the same; after writing, the folder is read back
     as geo_filter_run.py reads it and every prompt checked.
  3. A folder is only written again with --replace, and only if never
     run; stops if git does not ignore it.
  4. Stops unless the rules table holds as many records as filter 2
     keeps (read from filter2_union.parquet), so it is not left over
     from an older filter 2 result; the number going to the model is
     printed.
  5. Stops, saying how to give them, if the label files are not there.
Details: below.

Step 2 of DataONE filter 3: make the input folders for the geography LLM
run on Fir (pipeline/lunaris/llm/geo_filter_run.py), on the Mac, in exactly
the format of the Lunaris inputs (geo_filter_prepare.py), with the DataONE
prompt variant. The run on Fir then needs no harvest and no pyarrow:
everything it reads about the records is in the folder.

Which records: those filter3_rules.parquet (build_filter3_rules.py) sends to
the LLM (route llm), assembled as geography prompt records by
filter3_records.read_geo_records.

Two folders, in data/dataone/filter3_input/ (ignored by git; checked):
  dataone_label_test  every record of the three label sets with route llm,
                      to score filter 3: the first label set
                      (lucia_labels_final_and_comparison.csv), then the BC
                      first 50 and the BC strict 50
                      (claude_bc_labels_first50.csv, _strict50.csv), each
                      in its row order
  dataone_needs_llm   every record with route llm, in the rules table's order

Each folder holds, as geo_filter_prepare.py writes them:
  sample.csv        the records, numbered: record_id, source (the DataONE
                    member repository), title, reason (why the record goes
                    to the LLM), text_mentions_bc (the Lunaris BC word check
                    on title, keywords and abstract), evidence (what the
                    rules said)
  records.jsonl.gz  one line per record: number, record_id, the record (as
                    read_geo_records gives it) and pass1_sha1, the
                    fingerprint of its pass 1 prompt in the dataone variant
  input.json        what was used, with "geo_prompt_variant": "dataone" and
                    both passes' instructions fingerprints
Before anything is written, every record's pass 1 prompt is built twice,
from the record and from its JSON copy, and the two must be identical; and
after writing, the folder is read back as geo_filter_run.py reads it and
every prompt is rebuilt and checked against its fingerprint. The script
stops if a folder already holds files, unless --replace.

Run, from backend/:
    ../.venv/bin/python pipeline/dataone/prepare_filter3_input.py
"""

import argparse
import gzip
import json
import os
import shutil
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
LLM = os.path.join(BACKEND, "pipeline", "lunaris", "llm")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(LLM))
sys.path.insert(0, LLM)
import geo_prompt_variants  # noqa: E402
from bc_filter_rules import bc_mentions, load_bc_shape, read_bc_places  # noqa: E402
from build_filter3_rules import LABELS, OUT as RULES, kept_count  # noqa: E402
from classify_multibox_records import BC_BOUNDARY, check_ignored  # noqa: E402
from filter3_records import read_geo_records  # noqa: E402
from geo_filter_prepare import SAMPLE_COLUMNS, json_copy, plain, same_value  # noqa: E402
from geo_filter_run import read_input, read_variant  # noqa: E402
from prompt_v6 import prompt_sha1  # noqa: E402
from make_batches import file_sha1  # noqa: E402
from run_files import now_utc  # noqa: E402

VARIANT = "dataone"
import dataone_settings as settings  # noqa: E402

# The two input folders, from dataone_settings.py.
OUT_DIR = settings.FILTER3_INPUT
TEST = settings.FILTER3_TEST_INPUT
FULL = settings.FILTER3_FULL_INPUT


def stop(message):
    """Stop the script with a message that starts with STOPPED."""
    sys.exit(f"STOPPED: {message}")


def read_rules():
    """Return the rules table (filter3_rules.parquet) indexed by id, after checking no id repeats."""
    rules = pd.read_parquet(RULES)
    if rules["id"].duplicated().any():
        stop("filter3_rules.parquet lists a record twice")
    return rules.set_index("id", drop=False)


def llm_ids(rules, kept):
    """
    Return the ids of the records going to the model (route llm), in the
    rules table's order, after checking the rules table holds as many
    records as filter 2 keeps now (kept, from build_filter3_rules.kept_count);
    if not, it was built from an older filter 2 result and
    build_filter3_rules.py must run again. The count is printed.
    """
    if len(rules) != kept:
        stop(f"filter3_rules.parquet holds {len(rules):,} records, but filter 2 keeps {kept:,}; "
             "run build_filter3_rules.py again first")
    ids = list(rules.loc[rules["route"] == "llm", "id"])
    print(f"records going to the model (route llm): {len(ids):,} of {len(rules):,} kept records")
    return ids


def label_test_ids(rules):
    """
    Return the ids for the label test folder, in order (each label set in
    its file's row order, a record only once), and how many come from each
    set: every labelled record whose route is llm.
    """
    ids, counts, seen = [], {}, set()
    for name, path, _ in LABELS:
        path = settings.require_file(path, f"The label file of the {name} (for the label test folder)",
                                     "LABEL_SETS_DIR")
        labels = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        if "row" in labels.columns:
            labels = labels.sort_values("row", key=lambda c: c.astype(int))
        wanted = [i for i in labels["id"] if i in rules.index and rules.at[i, "route"] == "llm" and i not in seen]
        counts[name] = (len(labels), int(labels["id"].isin(rules.index).sum()), len(wanted))
        ids += wanted
        seen.update(wanted)
    return ids, counts


def text_mentions_bc(record, places):
    """Return True if the Lunaris BC word check finds BC in the record's title, keywords or abstract."""
    parts = [record.get("title"), "; ".join(str(s) for s in record.get("subjects") or []), record.get("abstract")]
    return any(bc_mentions(p if isinstance(p, str) else "", places) for p in parts)


def build_lines(ids, rules, shape):
    """
    Return (sample, lines) for the given ids: the sample table and the
    records.jsonl.gz lines, each with its pass 1 fingerprint in the dataone
    variant. Stops if a record does not survive the JSON copy unchanged, or
    its pass 1 prompt from the copy differs.
    """
    records = read_geo_records(ids)
    places = read_bc_places()
    rows, lines, differ = [], [], []
    for number, record_id in enumerate(ids):
        record = records[record_id]
        copy = json_copy(record)
        prompt = geo_prompt_variants.build_pass1_prompt(record, shape, VARIANT)
        if not same_value(plain(record), copy) or geo_prompt_variants.build_pass1_prompt(copy, shape, VARIANT) != prompt:
            differ.append(record_id)
        rule = rules.loc[record_id]
        rows.append({"record_id": record_id, "source": rule["datasource"], "title": record["title"] or "",
                     "reason": rule["route_reason"], "text_mentions_bc": text_mentions_bc(record, places),
                     "evidence": rule["rule_evidence"]})
        lines.append({"number": number, "record_id": record_id, "record": plain(record),
                      "pass1_sha1": prompt_sha1(prompt)})
    if differ:
        stop(f"{len(differ)} records do not survive the JSON copy unchanged, such as {differ[0]}; nothing written")
    return pd.DataFrame(rows, columns=SAMPLE_COLUMNS), lines


def write_folder(folder, sample, lines, about, replace):
    """Write sample.csv, records.jsonl.gz and input.json to a new folder (or one never run, with replace)."""
    if os.path.isdir(folder) and os.listdir(folder):
        if not replace:
            stop(f"{os.path.relpath(folder, BACKEND)} already holds files; add --replace to write it again")
        shutil.rmtree(folder)
    os.makedirs(folder)
    sample.to_csv(os.path.join(folder, "sample.csv"), index_label="number")
    with gzip.open(os.path.join(folder, "records.jsonl.gz"), "wt", encoding="utf-8") as handle:
        for line in lines:
            handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    with open(os.path.join(folder, "input.json"), "w", encoding="utf-8") as handle:
        json.dump(about, handle, indent=2)
        handle.write("\n")


def verify_folder(folder, ids, shape):
    """
    Read a folder back as geo_filter_run.py reads it and stop unless it holds
    exactly ids, in order, once each, its variant is dataone, and every pass
    1 prompt rebuilds to its fingerprint. Returns the longest pass 1 prompts
    as (characters, record id) pairs, longest first.
    """
    sample, records = read_input(folder)
    if read_variant(folder) != VARIANT:
        stop(f"{folder} is not a {VARIANT} input")
    found = [records[n]["record_id"] for n in sorted(records)]
    if found != list(ids) or len(set(found)) != len(found):
        stop(f"{folder} does not hold exactly the chosen records, once each, in order")
    lengths = []
    for number in sorted(records):
        prompt = geo_prompt_variants.build_pass1_prompt(records[number]["record"], shape, VARIANT)
        if prompt_sha1(prompt) != records[number]["pass1_sha1"]:
            stop(f"{folder}: the pass 1 prompt of {records[number]['record_id']} does not match its fingerprint")
        lengths.append((len(prompt), records[number]["record_id"]))
    return sorted(lengths, reverse=True)


def about_folder(name, ids, extra):
    """Return input.json for a folder: what was used, the variant and the instructions fingerprints."""
    return {"made": now_utc(), "records": len(ids), "name": name, "rules": os.path.relpath(RULES, BACKEND),
            "rules_sha1": file_sha1(RULES), "pass1_prompt": "v3", "pass2_prompt": "C4",
            **geo_prompt_variants.fingerprints(VARIANT), **extra}


def folder_size(folder):
    """Return the size of a folder's files in bytes."""
    return sum(os.path.getsize(os.path.join(folder, f)) for f in os.listdir(folder))


def main():
    """Choose the records, write both input folders, read them back and print what they hold."""
    parser = argparse.ArgumentParser(description="Make the DataONE filter 3 input folders for Fir.")
    parser.add_argument("--replace", action="store_true", help="write the folders again (only if never run)")
    parser.add_argument("--bc-boundary", default=BC_BOUNDARY)
    settings.add_set_option(parser)
    args = parser.parse_args()
    for folder in (TEST, FULL):
        check_ignored(os.path.join(folder, "records.jsonl.gz"))
    shape = load_bc_shape(args.bc_boundary)
    rules = read_rules()
    full_ids = llm_ids(rules, kept_count())
    test_ids, counts = label_test_ids(rules)
    for name, folder, ids, extra in (
            ("dataone_label_test", TEST, test_ids, {"label_sets": {n: {"rows": c[0], "kept": c[1], "route_llm": c[2]}
                                                                   for n, c in counts.items()}}),
            ("dataone_needs_llm", FULL, full_ids, {"selection": "route llm in filter3_rules.parquet"})):
        sample, lines = build_lines(ids, rules, shape)
        write_folder(folder, sample, lines, about_folder(name, ids, extra), args.replace)
        longest = verify_folder(folder, ids, shape)
        print(f"wrote {os.path.relpath(folder, BACKEND)}: {len(ids):,} records, {folder_size(folder) / 1e6:.1f} MB; "
              f"every pass 1 prompt rebuilds to its fingerprint (variant {VARIANT})")
        print(f"   longest pass 1 prompts (characters): {[(n, i[:40]) for n, i in longest[:5]]}")
        if name == "dataone_label_test":
            for set_name, (rows, kept, llm) in counts.items():
                print(f"   {set_name}: {rows} rows, {kept} kept by filter 2, {llm} with route llm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
