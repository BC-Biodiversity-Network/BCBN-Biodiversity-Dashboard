# Part 4. The DataONE filters

This is Part 4 of the [datasets refresh](README.md): DataONE's match with
Lunaris (D6), filter 2 with both models on Fir (D7) and filter 3 with the
geography model on Fir (D8). The Fir runs use the Lunaris scripts
unchanged. Previous part: [Part 3, the Lunaris filters](3-lunaris-filters.md):
D6 reads its final table (L8c), so this part cannot start before it ends.
Next part: [Part 5, export, source check and links](5-export-and-links.md).

This guide was written from the code and the notes of the last real runs;
every step here last ran on the DataONE harvest of November 18, 2026, from
November 18 to 30. It has not been run end to end in this form.

## The order of the steps

**The normal path:**

1. Match with Lunaris (1.1).
2. Filter 2: the run folders (1.2); both models on Fir, the 200-record
   test run and the full run (1.3); hand decisions (1.4); the union (1.5).
3. Filter 3: the routes (2.1); the geography inputs (2.2); the run on Fir
   (2.3); hand decisions on the records that never finish (2.4); the final
   table (2.5).

DataONE's order is the simple one: both filter 2 models first, their
union, then one filter 3 run.

**The path after a stop:** read the last lines; add the hand decision, or
move the output aside (or `--replace` where the step has it), and run the
same step again. D7a and D8b remove a folder only if it has never been
run. On Fir, see [Part 2](2-fir.md#the-order-of-the-steps).

```mermaid
flowchart TD
  L8c["Part 3: L8c"] --> D6["1.1 D6 match with Lunaris"] --> D7a["1.2 D7a run folders"] --> D7b["1.3 D7b on Fir: test and full, 4b and 35b"]
  D7b --> H2["1.4 hand decisions"] --> D7c["1.5 D7c union"]
  D7c --> D8a["2.1 D8a routes"] --> D8b["2.2 D8b inputs"] --> D8c["2.3 D8c on Fir"] --> H3["2.4 hand decisions"] --> D8d["2.5 D8d final table"] --> P5["Part 5: D9"]
```

## How to read the commands

As in [Part 1](1-harvest.md#how-to-read-the-commands). Laptop commands are
typed in the repository's `backend` folder; Fir commands are in
[Part 2](2-fir.md). Every DataONE step reads its folders from
[dataone_settings.py](../backend/pipeline/dataone/dataone_settings.py),
set in [Part 1, 3.1](1-harvest.md#31-name-the-new-dataone-harvest).

| Placeholder | What to write | Example (November 2026) |
|---|---|---|
| `<YYYY_MM_DD>` | The DataONE harvest's day | `2026_11_18` |
| `<full run>` | `FILTER2_FULL_RUN_NAME` | `dataone_harvest_2026_11_18` |
| `<test run>` | `FILTER2_TEST_RUN_NAME` | `dataone_test200` |
| `<results folder>` | A folder outside the repository for D8d's reports | `~/Desktop/BCBN/Results` on Lucia's Mac |

## 1. Filter 2: is it biodiversity data?

### 1.1 Match with Lunaris (D6)

Last run: DataONE, November 2026.

A DataONE record that is the same dataset as a Lunaris record (by DOI or
UUID, with a title similarity of at least 0.9) reuses the Lunaris answers
and skips filter 2. Rule approved by Lucia on 2026-11-20.

**What it does:** matches every record going to filter 2 against the new
Lunaris harvest and its final filter 3 table (`HARVEST_DIR` and
`FILTER3_UNION_DIR` in `lunaris_settings.py`).
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/match_lunaris.py
```

**Good result:** `dataone_lunaris_match.parquet` in the harvest folder.
November 2026: 274,072 records; 25,089 reuse Lunaris.
**If not:** it stops if the output is there (`--replace` to write it
again, for example after Lunaris changed).

Next: [1.2](#12-the-run-folders-d7a).

### 1.2 The run folders (D7a)

Last run: DataONE, November 2026.

**What it does:** writes the two filter 2 run folders in the Lunaris
format (prompt v6, variant v6_dataone): the 200 records of the first label
set (`label_sets/dataone_label_set_2026-11-19/label_set.csv`, in git) and
the full run.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/prepare_filter2_input.py
```

**Good result:** `data/dataone/filter2_input/<test run>/` and
`<full run>/`, and `no_text_records.csv`. November 2026: 274,072 records,
less 25,089 that reuse Lunaris and 677 with no text: 248,306 records in 83
batches of 3,000; the test run 200 records in one batch.
**If not:** it stops if a label set id is not a latest record, or if a
folder exists (`--replace` only for a folder never run).

Next: [1.3](#13-both-models-on-fir-d7b).

### 1.3 Both models on Fir (D7b)

Last run: DataONE, November 21 to 23, 2026.

Follow [Part 2, section 3](2-fir.md#3-a-filter-2-run) for four runs: the
test run and the full run, each with 4b and then 35b (made with
`new_model_run.py`). D7c needs all four.

**What it does:** copies the two run folders up.
**Where:** laptop, in `backend`.

```
scp -r data/dataone/filter2_input/<test run> data/dataone/filter2_input/<full run> '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/runs/'
```

**Example (November 2026):** `data/dataone/filter2_input/dataone_test200`
and `data/dataone/filter2_input/dataone_harvest_2026_11_18`.
**Good result:** both copies end.
**If not:** copy again.

On Fir: the test runs with `$B/code/fir/submit.sh 0`; the full 4b run with
`$B/code/fir/submit.sh 0-82%19` (with your last batch number); the full
35b run with at most 8 at once.
**Good result (November 2026):** 4b about 147 slice-hours, 35b about 55.
**If not:** [Part 2, section 5](2-fir.md#5-things-that-went-wrong-before).

Merge each run ([Part 2, 3.8](2-fir.md#38-merge)) and copy each back into
`data/dataone/filter2_runs/` under the names in the settings: `fir_` and
the Fir folder's name (`FILTER2_FIR_RUN_4B`, `FILTER2_FIR_RUN_35B`,
`FILTER2_FIR_TEST_4B`, `FILTER2_FIR_TEST_35B`)
([Part 2, 3.9](2-fir.md#39-copy-the-run-back)).

Next: [1.4](#14-hand-decisions-on-filter-2).

### 1.4 Hand decisions on filter 2

Last run: DataONE, November 2026 (12 rows on 2026-12-17).

`backend/pipeline/dataone/filter2_hand_decisions.csv` has the same columns
as the Lunaris file ([Part 3, 2.3](3-lunaris-filters.md#23-hand-decisions-on-the-records-that-failed)).
A record that failed in both models needs a row (D7c writes the list,
`failed_both.csv`). The rows of the November harvest must all still be
latest records: D7c stops if one is not in the union.

**What it does:** opens the hand decisions.
**Where:** laptop, in `backend`.

```
nano pipeline/dataone/filter2_hand_decisions.csv
```

**Good result:** a row per record that failed in both, and no row for a
record that is gone.
**If not:** D7c names what is missing.

Next: [1.5](#15-the-filter-2-union-d7c).

### 1.5 The filter 2 union (D7c)

Last run: DataONE, November 30, 2026.

**What it does:** keeps a record if either model's answer gives yes (by
`decide()`), takes the Lunaris decision for the records that reuse it,
then applies the hand decisions. Also reports how often the full runs
agree with the test runs.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/build_filter2_union.py
```

**Good result:** `data/dataone/filter2_results/filter2_union.parquet`,
`failed_both.csv` and `lunaris_low_similarity_check.csv`. November 2026:
78,736 kept (after the 11 hand decisions of 2026-11-30).
**If not:** it stops if a test run has failed records, if a hand decision
names a record not in the union, or if a cut rerun folder from the
settings is there but does not match this run (see
[Part 1, 3.1](1-harvest.md#31-name-the-new-dataone-harvest)).

Next: [2.1](#21-the-routes-d8a).

## 2. Filter 3: were the data collected in BC?

### 2.1 The routes (D8a)

Last run: DataONE, November 2026.

**What it does:** for every kept record: the Lunaris filter 3 class (a
record that reuses Lunaris), the Lunaris BC rules (`rule`), or the
geography model (`llm`). Compares the routes with the three label sets
(in git, `label_sets/`) for the report only.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/build_filter3_rules.py
```

**Good result:** `data/dataone/filter3/filter3_rules.parquet`. November
2026: 70,521 records to the model (70,516 in the current file, after later
hand decisions), about 6,900 by Lunaris, about 1,300 by rule.
**If not:** it stops if the output is there (`--replace`), or if git does
not ignore it.

Next: [2.2](#22-the-geography-inputs-d8b).

### 2.2 The geography inputs (D8b)

Last run: DataONE, November 2026.

**What it does:** makes two input folders in the Lunaris format, with the
dataone prompt variant: every `llm` record, and the labelled records with
that route, to score the model first.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/prepare_filter3_input.py
```

**Good result:** `data/dataone/filter3_input/` with the two folders named
in the settings. November 2026: `dataone_needs_llm` 70,521 records,
`dataone_label_test` 141 records.
**If not:** it stops, saying how to give them, if a label file is missing.

Next: [2.3](#23-the-geography-run-on-fir-d8c).

### 2.3 The geography run on Fir (D8c)

Last run: DataONE, November 23 to 24, 2026.

Follow [Part 2, section 4](2-fir.md#4-a-geography-run). Copy both input
folders to `$B/bcf/inputs/`. Run the 141-record label test first (one
part), then the full run in 30 parts, 8 at once, with a 65,536-token
context:

```
RUN_DIR=$B/bcf/runs/<input>_qwen3.6-35b-a3b_nofa PARTS=30 MAX_AT_ONCE=8 NUM_CTX=65536 $B/bcf/code/llm/fir/geo_filter_submit.sh qwen3.6:35b-a3b <input>
```

**Example (November 2026):** the input `dataone_needs_llm`, the run folder
`$B/bcf/runs/dataone_needs_llm_qwen3.6-35b-a3b_nofa` (its `run.json` says
`num_ctx` 65536 and the dataone variant).
**Good result (November 2026):** about 47.6 slice-hours (2.4 s a record);
all parts done except 16 records.
**If not:** [Part 2, 4.3 and 4.4](2-fir.md#43-watch).

Copy the runs back into `data/dataone/filter3_runs/` under
`FILTER3_FIR_RUN` ([Part 2, 4.5](2-fir.md#45-copy-the-run-back)).

TO CONFIRM: how the label test run was scored in November (its run folder
is `data/dataone/filter3_runs/dataone_label_test_qwen3.6-35b-a3b_nofa`;
D8d scores the full run on the label sets).

Next: [2.4](#24-hand-decisions-on-filter-3).

### 2.4 Hand decisions on filter 3

Last run: DataONE, November 24, 2026 (16 records).

In November 16 records never finished: the model looped, on prompts of
65,641 to 176,864 tokens. Each was judged by hand in
`backend/pipeline/dataone/filter3_hand_decisions.csv` (28 rows on
2026-12-17, with later decisions).

**What it does:** opens the hand decisions.
**Where:** laptop, in `backend`.

```
nano pipeline/dataone/filter3_hand_decisions.csv
```

**Good result:** a row per record the run could not finish, with the
class, reason and quote; every older row's id still kept by filter 2.
**If not:** D8d names what is missing.

Next: [2.5](#25-the-final-filter-3-table-d8d).

### 2.5 The final filter 3 table (D8d)

Last run: DataONE, November 24, 2026; again on November 30 with later hand
decisions.

**What it does:** one row per kept record with its final class and front
end group; the scores on the three label sets go to a folder outside the
repository.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/dataone/build_filter3_final.py --set RESULTS_DIR=<results folder>
```

**Example (November 2026):** the reports went to
`dataone_filter3_final_2026-11-24/` in Lucia's Results folder
(`FILTER3_RESULTS_DIR`). Or give the folder with `--results <folder>`.
**Good result:** `data/dataone/filter3/filter3_final.parquet`, and
`filter3_final_counts.csv`, `filter3_final_scores.csv`,
`filter3_final_disagreements.csv` in the results folder. November 2026:
bc_data 2,112, pending 2,959 (the current file, after the later hand
decisions: 78,738 rows; bc_data 2,102, pending 2,958, dropped 73,678).
**If not:** it stops before any work if the results folder is not given
or a label file is missing; it stops if a record has no class (add it in
2.4).

TO CONFIRM: what D8d does when a labelled record is not in the new
harvest, and whether the label sets still score fairly then (their records
are November's; not tested).

**What it does:** saves this part's hand decisions.
**Where:** laptop, in the repository's top folder.

```
git add backend/pipeline/dataone/filter2_hand_decisions.csv backend/pipeline/dataone/filter3_hand_decisions.csv backend/pipeline/dataone/dataone_settings.py
git commit -m "DataONE filters on the <YYYY_MM_DD> harvest"
```

**Good result:** one commit.
**If not:** `git status` shows what is left.

Next: [Part 5, section 4](5-export-and-links.md#4-the-dataone-export-d9).

## 3. Things that went wrong before

- **Ollama cut 260 long prompts without saying so** (the full runs of
  2026-11-21). `prepare_cut_rerun.py` made one-off reruns with a
  65,536-token context (2026-11-23). The code now records such records as
  `context_full` in the run itself, so a new run should not need it; set
  the rerun names in the settings to names that do not exist.
- **16 records looped in the geography run** (prompts of 65,641 to
  176,864 tokens). Judged by hand.
- **Dryad abstracts are cut by DataONE** at about 1,000 characters. It did
  not change the results.
- **Records with no text** (677 in November) are not sent to the model;
  `no_text_records.csv` lists them.
- **DataONE keeps only the first box** in its search index; D3 reads every
  box from the original documents ([Part 1, 3.4](1-harvest.md#34-documents-with-several-boxes-d3)).

Next: [4](#4-things-to-watch).

## 4. Things to watch

- **The label sets are November's.** The first label set's 200 records are
  the test run of filter 2; the three label sets score filter 3. All are in
  git (`backend/pipeline/dataone/label_sets/`).
- **D6 must run after every Lunaris change**, because it reads the Lunaris
  final table.

Next: [5](#5-not-settled-yet-to-confirm).

## 5. Not settled yet (TO CONFIRM)

- How the November label test run (D8c) was scored (2.3).
- Whether the label sets still score fairly on a new harvest (2.5).
- Who decides the hand decisions after Lucia leaves.

Next: [Part 5](5-export-and-links.md).
