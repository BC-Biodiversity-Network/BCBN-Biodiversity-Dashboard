"""
What it does: Writes the DataONE records for filter 2 as run folders in
  exactly the Lunaris filter 2 format, so the Lunaris Fir scripts can
  run them: a 200-record test run and the full run.
When to run: With a new DataONE harvest, step D7a (how often is not
  decided yet). The folders are then copied to Fir and run with the
  Lunaris L3b scripts (D7b).
Where it runs: the Mac; the folders are then copied to Fir.
Input:
  - dataone_full_harvest_versions.parquet, dataone_groups.parquet and
    dataone_lunaris_match.parquet in the harvest folder (HARVEST_NAME in
    dataone_settings.py). Written by mark_versions.py (D2),
    build_dataone_groups.py (D5) and match_lunaris.py (D6).
  - The first label set's label_set.csv, in
    pipeline/dataone/label_sets/ (LABEL_SETS_DIR/LABEL_SET_FIRST_DIR in
    dataone_settings.py; in git), or --label-set. Written by
    build_label_set.py.
Output: in data/dataone/filter2_input/.
  - The test and full run folders (FILTER2_TEST_RUN_NAME and
    FILTER2_FULL_RUN_NAME in dataone_settings.py, now dataone_test200/
    and dataone_harvest_2026_11_18/): run.json, inputs/
    and empty results/, errors/, logs/. Copied to Fir for D7b, where the
    L3b scripts read them (run_batch.py), and new_model_run.py makes the
    35b folders from them.
  - no_text_records.csv: the records left out for having no text. Read
    by build_filter2_union.py (D7c).
Rules:
  1. The full run: every record with to_filter2 true, less those with
     reuse_lunaris true; the test run: the label set records.
  2. Prompt v6 in its v6_dataone variant; run.json records the variant
     and its instructions fingerprint. Model qwen3.5:4b, label
     qwen3.5:4b-fir.
  3. Title, keywords and abstract: HTML entities decoded once, then the
     Lunaris clean_html; nothing else is changed.
  4. A record with no title, abstract or keywords after cleaning is not
     sent, and is listed in no_text_records.csv.
  5. Batches of 3,000 records, in the harvest file's order.
  6. Every batch is read back: counts, unique ids, positions and every
     prompt rebuilt to its fingerprint.
  7. An existing run folder is only written over with --replace, and
     only if it has never been run.
  8. Stops unless the Lunaris match table holds exactly the records with
     to_filter2 true, once each; unless every selected id is a latest
     record; unless the records written and the no-text records add up
     to the selection; and if the label set is missing, empty or holds
     an id twice. The counts are printed.
  9. The folder and file names come from dataone_settings.py; if the
     label set is not there it stops with a message.
Details: below.

Write the DataONE records for filter 2 as cluster run folders, in exactly
the format the Lunaris filter 2 runs used, so the same Fir job scripts
(pipeline/lunaris/llm/fir/) run them.

The format is that of pipeline/lunaris/llm/make_batches.py. A run folder
holds run.json, empty results/, errors/ and logs/ folders, and
inputs/batch_NNNN.jsonl.gz. Each line of a batch is one JSON object with
position, record_id, title, subjects, abstract and prompt_sha1. Only
title, subjects and abstract go into the prompt. run_batch.py on Fir
rebuilds each prompt and checks it against prompt_sha1 before asking the
model.

The prompt (decided by Lucia on 2026-11-20): prompt v6 with the variant
v6_dataone (pipeline/lunaris/llm/prompt_variants.py). It is v6 word for
word, with the same worked examples, schema and decide(), except that the
first sentence no longer says the catalogue is Canadian. run.json records
prompt_variant and that variant's instructions_sha1, so run_batch.py on
Fir builds the same prompt.

The fields are filled from DataONE's own fields:
  record_id   the DataONE id, unchanged
  title       title: HTML entities decoded once (html.unescape), then
              clean_html (lunaris_harvest_only.py): the listed HTML tags
              removed, whitespace collapsed, None if empty
  subjects    keywords, each decoded and cleaned the same way; empty ones
              dropped. A record with no keywords gets an empty list, as
              every Lunaris record without subjects had, so the prompt
              shows an empty "Subjects:" line just as it did for Lunaris
  abstract    abstract, decoded and cleaned the same way
The decoding is there because the Lunaris text was decoded once when its
XML was parsed, and DataONE's text arrives as JSON with entities such as
"&amp;" still in it. Only the text sent to the model changes; the
harvested files are only read. Then make_batches.cell_text turns each field
into the stored text (a list is joined with ", ", an empty list becomes
"[]"), as for the Lunaris harvest. Nothing else is changed: language tags
such as "@en", garbled characters and abstracts DataONE cut short are left
as they are.

Records left out: a record with no title, no abstract and no keywords
after cleaning is not sent to the model. Such records are listed in
filter2_input/no_text_records.csv (id, datasource, group, reason "no
text"), so they are recorded, not lost.

Two runs, in backend/data/dataone/filter2_input/ (git ignores it; checked
before writing):
  dataone_test200              the label set records, whatever their group
                               (pipeline/dataone/label_sets/
                               dataone_label_set_2026-11-19/label_set.csv),
                               in label set order, one batch
  dataone_harvest_2026_11_18   every record with to_filter2 true in
                               dataone_groups.parquet, minus those with
                               reuse_lunaris true in
                               dataone_lunaris_match.parquet (248,983 on
                               2026-11-20), less the records with no
                               text, in the harvest file's order, batches
                               of 3,000 as in the Lunaris full run
Both name qwen3.5:4b (label qwen3.5:4b-fir), like the Lunaris 4b runs. The
qwen3.6:35b-a3b run folders are made from them on Fir with
new_model_run.py, as for Lunaris (it keeps prompt_variant).

An existing run folder is never written over, unless --replace is given;
even then only a folder that has never been run (empty results/ and
errors/) is removed first.

After writing, every batch is read back: the counts, unique ids, positions,
and every prompt rebuilt with the run's variant must match its prompt_sha1.

Run, from backend/:
    ../.venv/bin/python pipeline/dataone/prepare_filter2_input.py [--replace]
"""

import argparse
import gzip
import html
import json
import os
import shutil
import sys
from pathlib import Path

import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris"))
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "lunaris", "llm"))
from classify_multibox_records import HARVEST, VERSIONS, check_ignored  # noqa: E402
from lunaris_harvest_only import clean_html  # noqa: E402
from make_batches import DEFAULT_LABEL, DEFAULT_MODEL, LONG_PROMPT_CHARS, cell_text, file_sha1  # noqa: E402
from prompt_v6 import PROMPT_VERSION, prompt_sha1  # noqa: E402
from prompt_variants import build_prompt_for, instructions_sha1, variant_of_run  # noqa: E402
from run_files import batch_name, batch_numbers, inputs_path, load_run, now_utc, read_inputs  # noqa: E402

import dataone_settings as settings  # noqa: E402

GROUPS = settings.GROUPS
MATCH = settings.MATCH
# The first label set's label_set.csv, in the repository (LABEL_SETS_DIR and
# LABEL_SET_FIRST_DIR in dataone_settings.py), or --label-set.
LABEL_SET = settings.LABEL_SET_FIRST_CSV
OUT_DIR = settings.FILTER2_INPUT
TEST_RUN = settings.FILTER2_TEST_RUN
FULL_RUN = settings.FILTER2_FULL_RUN
NO_TEXT_CSV = settings.NO_TEXT_CSV
PROMPT_VARIANT = "v6_dataone"
FULL_BATCH_SIZE = 3000      # the Lunaris full runs' batch size (data/lunaris_llm_runs/harvest_2026_10_20/run.json)
TEXT_COLUMNS = ["title", "subjects", "abstract"]
LINE_KEYS = ["position", "record_id", "title", "subjects", "abstract", "prompt_sha1"]


def decode(text):
    """Decode HTML entities once (html.unescape); a value that is not text is returned as it is."""
    return html.unescape(text) if isinstance(text, str) else text


def clean_text(text):
    """Decode entities once, then clean as Lunaris did (clean_html); None for a missing or empty value."""
    return clean_html(decode(text)) if isinstance(text, str) else None


def clean_keywords(keywords):
    """
    Return a record's keywords as Lunaris subjects were made, after
    decoding: each cleaned, empty ones dropped; an empty list when there
    are none.
    """
    if keywords is None:
        return []
    return [c for c in (clean_text(k) for k in keywords if isinstance(k, str)) if c]


def record_of(record_id, title, abstract, keywords):
    """Return one record with the three prompt fields cleaned and stored as make_batches stores them."""
    return {"record_id": str(record_id),
            "title": cell_text(clean_text(title)),
            "subjects": cell_text(clean_keywords(keywords)),
            "abstract": cell_text(clean_text(abstract))}


def has_no_text(record):
    """True when a record has no title, no abstract and no keywords after cleaning."""
    return record["title"] is None and record["abstract"] is None and record["subjects"] == "[]"


def read_latest(ids):
    """Return the latest records' id, title, abstract and keywords for the given ids, in the harvest file's order."""
    filters = [("version_status", "=", "latest"), ("id", "in", sorted(ids))]
    table = pq.read_table(VERSIONS, columns=["id", "title", "abstract", "keywords"], filters=filters)
    if table.num_rows and pc.count_distinct(table.column("id")).as_py() != table.num_rows:
        sys.exit("STOPPED: an id appears twice among the latest records")
    return table.to_pandas()


def full_ids(groups_path=GROUPS, match_path=MATCH):
    """
    Return the ids selected for the full run: to_filter2 true, minus
    reuse_lunaris true. Stops unless the Lunaris match table holds exactly
    the records with to_filter2 true, once each (match_lunaris.py writes one
    row for each), so the two files come from the same harvest and run.
    """
    groups = pd.read_parquet(groups_path, columns=["id", "to_filter2"])
    match = pd.read_parquet(match_path, columns=["id", "reuse_lunaris"])
    to_filter2 = set(groups.loc[groups["to_filter2"], "id"])
    if match["id"].duplicated().any() or set(match["id"]) != to_filter2:
        sys.exit(f"STOPPED: {match_path} does not hold exactly the {len(to_filter2):,} records with to_filter2 "
                 f"true in {groups_path}, once each; run match_lunaris.py (D6) again on this groups file")
    reuse = set(match.loc[match["reuse_lunaris"], "id"])
    ids = to_filter2 - reuse
    print(f"selected for the full run: {len(ids):,} records ({len(to_filter2):,} with to_filter2 true, "
          f"less {len(reuse):,} that reuse Lunaris)")
    return ids


def test_ids(path=None):
    """
    Return the label set ids in label set order. Stops if the label set is
    not there (with how to give it), is empty, or holds an id twice.
    """
    path = settings.require_file(path or LABEL_SET, "The first label set's label_set.csv (the test run)",
                                 "LABEL_SETS_DIR", "--label-set")
    labels = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    ids = labels["id"].tolist()
    if not ids or len(set(ids)) != len(ids):
        sys.exit(f"STOPPED: the label set {path} has {len(ids)} rows and {len(set(ids))} distinct ids; "
                 f"it must have at least one row and no id twice")
    print(f"test run: {len(ids)} label set records")
    return ids


def build_records(frame, order=None):
    """
    Return (records to send, ids left out for having no text), in file
    order or in the given id order.
    """
    if order is not None:
        frame = frame.set_index("id").loc[order].reset_index()
    records, no_text = [], []
    for r in frame.itertuples(index=False):
        record = record_of(r.id, r.title, r.abstract, r.keywords)
        if has_no_text(record):
            no_text.append(r.id)
        else:
            records.append(record)
    return records, no_text


def decoding_report(frame):
    """
    Print how many fields decoding changed (title, abstract, keywords
    lists) and two before and after examples, the after side as the model
    gets it.
    """
    changed = {"title": 0, "abstract": 0, "keywords (records)": 0, "keywords (single keywords)": 0}
    examples = {}   # the first changed title and the first changed abstract
    for r in frame.itertuples(index=False):
        for field in ("title", "abstract"):
            value = getattr(r, field)
            if isinstance(value, str) and decode(value) != value:
                changed[field] += 1
                examples.setdefault(field, (r.id, value, clean_text(value)))
        keywords = [k for k in (r.keywords if r.keywords is not None else []) if isinstance(k, str)]
        n = sum(decode(k) != k for k in keywords)
        changed["keywords (single keywords)"] += n
        changed["keywords (records)"] += n > 0
    print("   decoding changed: " + "; ".join(f"{k} {v:,}" for k, v in changed.items()))
    for field, (record_id, before, after) in examples.items():
        print(f"   example {record_id} ({field})\n      before: {before[:240]!r}\n      after:  {after[:240]!r}")
    return changed


def remove_unrun(run_dir):
    """
    Remove one of this script's own run folders before writing it again, but
    only if it has never been run: results/ and errors/ must be empty.
    """
    run_dir = Path(run_dir)
    if run_dir.resolve().parent != Path(OUT_DIR).resolve() or not (run_dir / "run.json").exists():
        sys.exit(f"STOPPED: {run_dir} is not a run folder of this script")
    for folder in ("results", "errors"):
        if any((run_dir / folder).iterdir()):
            sys.exit(f"STOPPED: {run_dir}/{folder} is not empty: this run has been used. Not removing it.")
    shutil.rmtree(run_dir)


def write_run(run_dir, records, batch_size, about_source, replace):
    """
    Write one run folder in make_batches.py's format, with the DataONE
    prompt variant, and return its run.json as a dict. Stops if the folder
    already holds a run (unless replace) or an id repeats.
    """
    run_dir = Path(run_dir)
    if (run_dir / "run.json").exists() or (run_dir / "inputs").exists():
        if not replace:
            sys.exit(f"STOPPED: {run_dir} already holds a run; pass --replace to write it again")
        remove_unrun(run_dir)
    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        sys.exit("STOPPED: the same record_id appears more than once")
    empty = long_prompts = 0
    for position, record in enumerate(records):
        prompt = build_prompt_for(record, PROMPT_VARIANT)
        record["position"] = position
        record["prompt_sha1"] = prompt_sha1(prompt)
        # Counted exactly as make_batches.py counts them.
        if not any(record[c] and record[c].strip() not in ("", "[]") for c in TEXT_COLUMNS):
            empty += 1
        if len(prompt) > LONG_PROMPT_CHARS:
            long_prompts += 1
    (run_dir / "inputs").mkdir(parents=True)
    for folder in ["results", "errors", "logs"]:
        (run_dir / folder).mkdir()
    batches = 0
    for start in range(0, len(records), batch_size):
        # mtime=0 keeps the gzip bytes the same from one make to the next, as in make_batches.py.
        with gzip.GzipFile(inputs_path(run_dir, batches), "wb", mtime=0) as raw:
            for record in records[start:start + batch_size]:
                line = {key: record[key] for key in LINE_KEYS}
                raw.write((json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8"))
        batches += 1
    about = {
        "created": now_utc(),
        "source": os.path.relpath(VERSIONS, BACKEND),
        "source_kind": "dataone_versions_parquet",
        "source_sha1": file_sha1(VERSIONS),
        "rows_in_source": about_source["rows"],
        "duplicate_rows_dropped": 0,
        "records": len(records),
        "batch_size": batch_size,
        "batches": batches,
        "prompt_version": PROMPT_VERSION,
        "prompt_variant": PROMPT_VARIANT,
        "instructions_sha1": instructions_sha1(PROMPT_VARIANT),
        "model": DEFAULT_MODEL,
        "label": DEFAULT_LABEL,
        "records_with_no_text": empty,
        "prompts_over_chars": {"limit": LONG_PROMPT_CHARS, "count": long_prompts},
        "dataone": about_source["dataone"],
    }
    (run_dir / "run.json").write_text(json.dumps(about, indent=1) + "\n", encoding="utf-8")
    return about


def verify_run(run_dir, expected_ids):
    """
    Read every batch back and stop unless: the ids are exactly the expected
    ones, none repeats, positions run 0, 1, 2, ... in order, and every
    prompt rebuilt with the run's own variant (read from its run.json, as
    run_batch.py does) matches its prompt_sha1.
    """
    variant = variant_of_run(load_run(run_dir))
    seen = []
    for number in batch_numbers(run_dir):
        for line in read_inputs(run_dir, number):
            if list(line) != LINE_KEYS:
                sys.exit(f"STOPPED: {batch_name(number)} has a line with keys {list(line)}")
            if prompt_sha1(build_prompt_for(line, variant)) != line["prompt_sha1"]:
                sys.exit(f"STOPPED: the prompt of {line['record_id']} does not match its fingerprint")
            if line["position"] != len(seen):
                sys.exit(f"STOPPED: position {line['position']} where {len(seen)} was expected")
            seen.append(line["record_id"])
    if len(seen) != len(set(seen)):
        sys.exit(f"STOPPED: {run_dir} has repeated ids")
    if set(seen) != set(expected_ids):
        sys.exit(f"STOPPED: {run_dir} does not hold exactly the expected records")
    return len(seen)


def write_no_text(ids):
    """Write the records left out for having no text to NO_TEXT_CSV: id, datasource, group, reason."""
    groups = pd.read_parquet(GROUPS, columns=["id", "datasource", "group"]).set_index("id")
    table = pd.DataFrame({"id": sorted(set(ids))})
    table["datasource"] = table["id"].map(groups["datasource"])
    table["group"] = table["id"].map(groups["group"])
    table["reason"] = "no text"
    table.to_csv(NO_TEXT_CSV + ".tmp", index=False, encoding="utf-8-sig")
    os.replace(NO_TEXT_CSV + ".tmp", NO_TEXT_CSV)
    print(f"wrote {len(table):,} records with no text -> {NO_TEXT_CSV} "
          f"({table['datasource'].value_counts().head(6).to_dict()})")


def summary(run_dir, about, left_out):
    """Print what one run folder holds: records, batches, size, variant, records left out, long prompts."""
    size = sum(p.stat().st_size for p in (Path(run_dir) / "inputs").iterdir())
    print(f"wrote {run_dir}")
    print(f"   {about['records']:,} records in {about['batches']} batch(es) of up to {about['batch_size']:,} "
          f"({batch_name(0)} to {batch_name(about['batches'] - 1)}), {size / 1e6:.1f} MB")
    print(f"   model {about['model']} (label {about['label']}), prompt v{about['prompt_version']} "
          f"variant {about['prompt_variant']}, instructions sha1 {about['instructions_sha1']}")
    print(f"   left out for having no text: {left_out:,}; records with no text in the run: "
          f"{about['records_with_no_text']:,}; prompts over {LONG_PROMPT_CHARS:,} characters: "
          f"{about['prompts_over_chars']['count']:,}")


def main():
    """Check the output folder, write both runs and the no-text list, read the runs back and print a summary."""
    parser = argparse.ArgumentParser(description="Write the DataONE filter 2 run folders (Lunaris format).")
    parser.add_argument("--replace", action="store_true",
                        help="write the run folders again (only folders that have never been run)")
    parser.add_argument("--label-set", default=None,
                        help="the first label set's label_set.csv (default: from dataone_settings.py)")
    settings.add_set_option(parser)
    args = parser.parse_args()
    check_ignored(OUT_DIR)
    sources = {"groups": os.path.relpath(GROUPS, BACKEND), "groups_sha1": file_sha1(GROUPS),
               "lunaris_match": os.path.relpath(MATCH, BACKEND), "lunaris_match_sha1": file_sha1(MATCH)}
    no_text_ids = []

    ids = test_ids(args.label_set)
    frame = read_latest(ids)
    if len(frame) != len(ids):
        sys.exit(f"STOPPED: only {len(frame)} of the {len(ids)} label set ids are latest records")
    records, no_text = build_records(frame, order=ids)
    no_text_ids += no_text
    print("TEST RUN")
    decoding_report(frame)
    about = write_run(TEST_RUN, records, len(ids),
                      {"rows": len(ids), "dataone": {**sources, "selection": "label set, less no-text records",
                                                     "label_set": args.label_set or LABEL_SET}}, args.replace)
    verify_run(TEST_RUN, [r["record_id"] for r in records])
    summary(TEST_RUN, about, len(no_text))

    ids = full_ids()
    frame = read_latest(ids)
    if len(frame) != len(ids):
        sys.exit(f"STOPPED: only {len(frame):,} of the {len(ids):,} selected ids are latest records")
    records, no_text = build_records(frame)
    no_text_ids += no_text
    if len(records) + len(no_text) != len(ids):
        sys.exit("STOPPED: the records written and left out do not add up to the selection")
    print("\nFULL RUN")
    decoding_report(frame)
    about = write_run(FULL_RUN, records, FULL_BATCH_SIZE,
                      {"rows": len(ids), "dataone": {**sources, "selection": "to_filter2 and not "
                                                            "reuse_lunaris, less no-text records"}}, args.replace)
    verify_run(FULL_RUN, [r["record_id"] for r in records])
    summary(FULL_RUN, about, len(no_text))

    print()
    write_no_text(no_text_ids)
    print("read back: ids, counts, positions and every prompt fingerprint check out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
