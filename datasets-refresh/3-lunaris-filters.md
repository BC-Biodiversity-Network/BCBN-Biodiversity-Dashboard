# Part 3. The Lunaris filters

This is Part 3 of the [datasets refresh](README.md): Lunaris filter 2 (is
it biodiversity data? L3, with two models on Fir) and filter 3 (were the
data collected in BC? L4 to L8c, rules first, then a geography model on
Fir). Previous part: [Part 2, Fir](2-fir.md) (or
[Part 1](1-harvest.md) if Fir is set up). Next part:
[Part 4, the DataONE filters](4-dataone-filters.md), and at the same time
[Part 5, sections 1 to 3](5-export-and-links.md).

This guide was written from the code and the notes of the last real runs;
every step here last ran on the Lunaris harvest of October 20, 2026. It
has not been run end to end in this form.

## The order of the steps

**The normal path:**

1. Filter 2: make the batches (2.1); run both models on Fir (2.2); hand
   decisions on the records that failed (2.3); merge, copy back and name
   the runs in the settings (2.4).
2. Filter 3: the rules (3.1); the geography input (3.2) and run on Fir
   (3.3); the first filter 3 table (3.4); the compare of the two filter 2
   runs (3.5); the second geography run on Fir (3.6); the union (3.7).
3. Check the hand decisions against the new harvest (section 4).

This order is the code's: filter 3 was first built on the 4b run (L4 to
L7), and L8 adds what only the 35b run keeps. DataONE uses a simpler order
(both models, their union, one filter 3), but the Lunaris scripts do not
offer it yet.

**The path after a stop:** read the last lines; most stops name a record
with no hand decision, a file that is missing, or an output that is
already there. Add the hand decision, or move the output aside, and run
the same step again. On Fir, see [Part 2](2-fir.md#the-order-of-the-steps).

```mermaid
flowchart TD
  A["2.1 L3a batches"] --> B["2.2 L3b on Fir: 4b and 35b"] --> C["2.3 hand decisions"] --> D["2.4 L3c merge, copy back"]
  D --> E["3.1 L4 rules on the 4b run"] --> F["3.2 L6a input"] --> G["3.3 L6b on Fir"] --> H["3.4 L7 first table"]
  H --> I["3.5 L8a compare 4b and 35b"] --> J["3.6 L8b on Fir"] --> K["3.7 L8c union"]
  K --> P4["Part 4 and Part 5"]
```

## How to read the commands

As in [Part 1](1-harvest.md#how-to-read-the-commands). Laptop commands are
typed in the repository's `backend` folder; Fir commands are in
[Part 2](2-fir.md).

| Placeholder | What to write | Example (October 2026) |
|---|---|---|
| `<YYYY_MM_DD>` | The Lunaris harvest's day | `2026_10_20` |
| `<4b csv>` | The 4b run's merged CSV on the laptop | `data/lunaris_llm_runs/harvest_2026_10_20/trial_qwen3.5-4b-fir_v6_harvest_2026_10_20.csv` |

## 1. What this part does

| Step | Script | Where | What it does | Last run |
|---|---|---|---|---|
| L3a | `pipeline/lunaris/llm/make_batches.py` | Laptop | The filter 2 run folder: batches of 3,000 records, each with its prompt's fingerprint (prompt v6). | October 2026 |
| L3b | `fir/submit.sh` | Fir | Asks each model about every record. | October 2026 |
| L3c | `merge_results.py` | Fir | One CSV per run. | October 2026 |
| L4 | `pipeline/lunaris/build_bc_filter_rules.py` | Laptop | The BC rules on every record the 4b run keeps: bc, not_bc or needs_llm. | October 22, 2026 (rules v2) |
| L6a | `pipeline/lunaris/llm/geo_filter_prepare.py` | Laptop | The geography input: every needs_llm record. | October 2026 |
| L6b | `fir/geo_filter_submit.sh` | Fir | Pass 1 finds place names, GeoNames looks them up, pass 2 gives five facts; code works out the class. | October 2026 |
| L7 | `pipeline/lunaris/build_filter3_final.py` | Laptop | The first filter 3 table, with checks to read. | October 27, 2026 |
| L8a | `pipeline/lunaris/compare_filter2_35b.py` | Laptop | Compares the two filter 2 runs; the rules and the geography input for what only 35b keeps. | October 2026 |
| L8b | `fir/geo_filter_submit.sh` | Fir | The geography run on those records. | October 2026 |
| L8c | `pipeline/lunaris/build_filter3_union.py` | Laptop | The final filter 3 table for both runs, with every hand decision. | October 2026 (hand decisions added in November) |

What each reads and writes:
[the Lunaris README, section 3](../backend/pipeline/lunaris/README.md#3-the-scripts).

Next: [2.1](#21-make-the-batches-l3a).

## 2. Filter 2: is it biodiversity data?

### 2.1 Make the batches (L3a)

Last run: Lunaris, October 2026.

**What it does:** makes the 4b run folder from the new harvest: 3,000
records a batch, so a batch ends inside Fir's 3-hour limit.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/llm/make_batches.py --harvest data/lunaris/harvest_<YYYY_MM_DD>/lunaris_full_harvest.parquet --run-dir data/lunaris_llm_runs/harvest_<YYYY_MM_DD> --batch-size 3000
```

**Example (October 2026):**
`../.venv/bin/python pipeline/lunaris/llm/make_batches.py --harvest data/lunaris/harvest_2026_10_20/lunaris_full_harvest.parquet --run-dir data/lunaris_llm_runs/harvest_2026_10_20 --batch-size 3000`
**Good result:** the record count and the batch count, and how many
prompts may be too long for the default context. October 2026: 168,067
records (each id once), 57 batches (0 to 56), about 60 MB.
**If not:** it stops if the run folder already holds a run: give a new
folder.

TO CONFIRM: whether to run the 900-record answer key test again before the
full run (it checks the models answer as in October; worth it if Ollama,
a model or prompt v6 changed). How: make a test folder with `--records
pipeline/lunaris/llm/test_set_reviewed_harvest_2026_10.csv`, run it on
Fir, and score it with `score_table.py` and `score_trial.py`, as in
[section 10 B of the Fir README](../backend/pipeline/lunaris/llm/fir/README.md#b-the-answer-key-test-the-900-test-records-fir).
Since 2026-12-17 the test set has 29 records whose email addresses were
removed, so those 29 prompts differ from October's
([why](../backend/pipeline/lunaris/README.md#the-llm-check-on-the-keyword-filter)).

Next: [2.2](#22-run-both-models-on-fir-l3b).

### 2.2 Run both models on Fir (L3b)

Last run: Lunaris, October 2026.

Follow [Part 2, section 3](2-fir.md#3-a-filter-2-run) twice:

1. Copy the code (3.1) and this run folder up (3.2).
2. Submit the 4b run, 19 at once: `$B/code/fir/submit.sh 0-56%19` (with
   your last batch number) (3.4).
3. Make the 35b folder from it (3.3) and submit it, 8 at once:
   `$B/code/fir/submit.sh 0-56%8` (3.4). The two runs use different slices
   and can run at the same time.
4. Watch and resubmit (3.5, 3.6); the `context_full` records with
   `NUM_CTX=65536` (3.7).

**Good result (October 2026):** 4b about 6.5 h of wall time (about 2.1 to
2.4 s a record on a 1g.10gb slice); 35b about 30 H100-hours (about 0.8 s
a record on a 3g.40gb slice). Every batch done.
**If not:** [Part 2, section 5](2-fir.md#5-things-that-went-wrong-before).

Next: [2.3](#23-hand-decisions-on-the-records-that-failed).

### 2.3 Hand decisions on the records that failed

Last run: Lunaris, October 21, 2026 (3 records of the 4b run, all "yes").

A record that never got an answer is kept or left out by its row in
`backend/pipeline/lunaris/filter2_hand_decisions.csv`. L4 and L8a stop on
a failed record with no row. The status on Fir lists the failed records;
the merged CSV marks them in `model_error`.

**What it does:** opens the hand decisions to add a row per failed record.
**Where:** laptop, in `backend`.

```
nano pipeline/lunaris/filter2_hand_decisions.csv
```

The columns: `record_id`, `kept` (`yes` or `no`), `reason`,
`decided_by`, `decided_on`, `recorded_in`, `quote_from_record`. Read the
record's title and abstract in the harvest, decide by
[the scope rules](../backend/pipeline/lunaris/llm/scope_criteria.md), and
quote the words that decided it.
**Good result:** one row per failed record, saved.
**If not:** a step that later stops names the record still missing.

Next: [2.4](#24-merge-copy-back-and-name-the-runs).

### 2.4 Merge, copy back, and name the runs

Last run: Lunaris, October 2026.

1. Merge each run on Fir ([Part 2, 3.8](2-fir.md#38-merge)); with
   `--allow-incomplete` only once 2.3 covers every failed record.
2. Copy both back ([Part 2, 3.9](2-fir.md#39-copy-the-run-back)), for
   example into `data/lunaris_llm_runs/fir_harvest_<YYYY_MM_DD>/` and
   `data/lunaris_llm_runs/fir_harvest_<YYYY_MM_DD>_qwen3.6-35b-a3b_nofa/`.
3. Point the settings at the two merged CSVs.

**What it does:** opens the settings; set `FILTER2_RUN_4B_CSV` and
`FILTER2_RUN_35B_CSV` to the two merged CSVs (paths from `backend`).
**Where:** laptop, in `backend`.

```
nano pipeline/lunaris/lunaris_settings.py
```

**Example (October 2026):** `FILTER2_RUN_4B_CSV =
"data/lunaris_llm_runs/harvest_2026_10_20/trial_qwen3.5-4b-fir_v6_harvest_2026_10_20.csv"`
and `FILTER2_RUN_35B_CSV =
"data/lunaris_llm_runs/fir_harvest_2026_10_20_qwen3.6-35b-a3b_nofa/trial_qwen3.6-35b-a3b-fir-nofa_v6_harvest_2026_10_20_qwen3.6-35b-a3b_nofa.csv"`.
**Good result:** `ls` of both paths finds the files.
**If not:** check the folder names you copied back into.

Next: [3.1](#31-the-rules-l4).

## 3. Filter 3: were the data collected in BC?

### 3.1 The rules (L4)

Last run: Lunaris, October 22, 2026 (rules v2, `BC_RECTANGLE_MARGIN = 1.0`
in `bc_filter_rules.py`).

**What it does:** keeps every record the 4b run says is biodiversity data
(by `decide()`, plus the hand "yes" rows for failed records), and runs
the BC rules on it: bc, not_bc, or needs_llm when only a model can tell.
Writes `RULES_FIRST` from the settings.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/build_bc_filter_rules.py --llm-results <4b csv>
```

**Example (October 2026):**
`../.venv/bin/python pipeline/lunaris/build_bc_filter_rules.py --llm-results data/lunaris_llm_runs/harvest_2026_10_20/trial_qwen3.5-4b-fir_v6_harvest_2026_10_20.csv`
**Good result:** one row per kept record. October 2026: 18,440 records
kept by 4b; bc 1,496, not_bc 4,513, needs_llm 12,431.
**If not:** "no LLM answer and no hand decision" names failed records:
add them in 2.3. L4 writes over its own output, so it can simply be run
again.

The later steps read `RULES`. If you named `RULES_FIRST` and `RULES`
differently in [Part 1, 2.3](1-harvest.md#23-name-the-new-lunaris-harvest-in-the-settings),
give `--out` the `RULES` path instead.

Next: [3.2](#32-the-geography-input-l6a).

### 3.2 The geography input (L6a)

Last run: Lunaris, October 2026.

**What it does:** puts every needs_llm record in a small input folder for
Fir, with the fingerprint of each pass 1 prompt.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/llm/geo_filter_prepare.py --rules-class needs_llm --out data/lunaris_bc_filter/fir_inputs/needs_llm_<YYYY_MM_DD>
```

**Example (October 2026):** the folder was
`data/lunaris_bc_filter/fir_inputs/needs_llm`.
**Good result:** `sample.csv`, `records.jsonl.gz` and `input.json`;
October: 12,431 records.
**If not:** it writes nothing if a prompt built twice differs; that is a
code problem.

Next: [3.3](#33-the-geography-run-on-fir-l6b).

### 3.3 The geography run on Fir (L6b)

Last run: Lunaris, October 2026.

Follow [Part 2, section 4](2-fir.md#4-a-geography-run), with the input
`needs_llm_<YYYY_MM_DD>` and `qwen3.6:35b-a3b`, in 8 parts:

```
RUN_DIR=$B/bcf/runs/needs_llm_<YYYY_MM_DD>_qwen3.6-35b-a3b_nofa PARTS=8 $B/bcf/code/llm/fir/geo_filter_submit.sh qwen3.6:35b-a3b needs_llm_<YYYY_MM_DD>
```

**Good result (October 2026):** 12,431 records at about 2.7 s each, about
1.2 h of wall time with all 8 parts at once; every part exit 0.
**If not:** [Part 2, 4.3 and 4.4](2-fir.md#43-watch).

Copy it back into `data/lunaris_bc_filter/fir_runs/`
([Part 2, 4.5](2-fir.md#45-copy-the-run-back)) and set `GEO_RUN` in
`lunaris_settings.py` to it (October:
`data/lunaris_bc_filter/fir_runs/needs_llm_qwen3.6-35b-a3b_nofa`).

The Fir README also has a 20-record "longest prompt" test before a full
run
([section 9 B](../backend/pipeline/lunaris/llm/fir/README.md#b-the-longest-prompt-test-fir)).
TO CONFIRM: whether it is needed again with the same model and code.

Next: [3.4](#34-the-first-filter-3-table-l7).

### 3.4 The first filter 3 table (L7)

Last run: Lunaris, October 27, 2026.

**What it does:** puts the rules and the geography run together: one row
per record with its class, front end group and copy group, and checks to
read. All inputs come from the settings.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/build_filter3_final.py
```

**Good result:** `filter3_merged.csv` and `filter3_final_report.md` in
`FILTER3_FINAL_DIR`. October 2026: 18,440 rows; bc_data 2,880, pending
1,699, dropped 13,861.
**If not:** it stops if the run's records are not exactly the needs_llm
records of the rules file (the wrong `GEO_RUN` or `RULES`).

Read `filter3_final_report.md`, and look for the model's known mistakes:

- Jasper (Alberta) put in BC; check other Alberta places too (Banff,
  Waterton, Elk Island).
- Too much called "global": about 1 in 6 to 1 in 4 of those are not.
- Arctic studies called global.

Wrong classes go in `filter3_hand_decisions.csv` (section 4); they are
applied in L8c.

TO CONFIRM: L7's accuracy check reads the 200 labelled records of October
2026 (`LABELS_FINAL`) and the October 150-record run (`GEO_LABEL_RUN`). The
code looks each labelled record up in the new table; if a labelled record
is not in the new harvest, or is no longer needs_llm, it may stop. Not
tested.

Next: [3.5](#35-compare-the-two-filter-2-runs-l8a).

### 3.5 Compare the two filter 2 runs (L8a)

Last run: Lunaris, October 2026.

**What it does:** compares what the 4b and 35b runs keep; for the records
only 35b keeps, runs the rules and makes the second geography input.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/compare_filter2_35b.py --out <FILTER2_COMPARE_DIR>
```

Give `--out` the same folder as `FILTER2_COMPARE_DIR` in the settings (L8c
reads it from there).
**Example (October 2026):**
`../.venv/bin/python pipeline/lunaris/compare_filter2_35b.py --out data/lunaris_llm_runs/filter2_35b_compare`
**Good result:** `rules_newly_kept_35b.csv`, `fir_input_needs_llm/` and
`filter2_35b_compare_report.md` in `--out`. October 2026: 35b kept 1,928
records 4b did not; 1,247 of them were needs_llm.
**If not:** it stops if `--out` is not empty, if a failed 35b record has
no hand decision (2.3), or if the 4b keep set is not exactly L7's table.

Next: [3.6](#36-the-second-geography-run-l8b).

### 3.6 The second geography run (L8b)

Last run: Lunaris, October 2026.

**What it does:** copies the new input to Fir under its own name.
**Where:** laptop, in `backend`.

```
scp -r <FILTER2_COMPARE_DIR>/fir_input_needs_llm '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/bcf/inputs/needs_llm_new35b_<YYYY_MM_DD>'
```

**Good result:** the copy ends.
**If not:** copy again.

Then submit it as in [Part 2, 4.2](2-fir.md#42-submit), with the input
`needs_llm_new35b_<YYYY_MM_DD>` (1,247 records in October: one or two
parts), copy it back into `data/lunaris_bc_filter/fir_runs/`, and set
`GEO_RUN_NEW` in `lunaris_settings.py` to it (October:
`data/lunaris_bc_filter/fir_runs/needs_llm_new35b_qwen3.6-35b-a3b_nofa`).

Next: [3.7](#37-the-union-l8c).

### 3.7 The union (L8c)

Last run: Lunaris, October 2026; again in November 2026 with the later
filter 3 hand decisions.

Check the hand decisions first (section 4).

**What it does:** builds the final filter 3 table for both filter 2 runs,
with every hand decision, after a self-check that rebuilds L7's table
value for value.
**Where:** laptop, in `backend`.

```
../.venv/bin/python pipeline/lunaris/build_filter3_union.py
```

**Good result:** `filter3_merged.csv` and `filter3_union_report.md` in
`FILTER3_UNION_DIR`, and "Self-check passed". October and November 2026:
the 18,440 rows reused, the 1,928 records only 35b keeps added, 43 left
out by a filter 2 hand "no", 93 set by a filter 3 hand decision: 20,325
rows; bc_data 3,107, pending 1,876, dropped 15,342.
**If not:** it stops if `--out` is not empty, if the second run does not
hold exactly the new needs_llm records, if its model, prompts or flash
attention differ from the `GEO_RUN_` settings, or if a hand "yes" is kept
by neither run.

**What it does:** saves the settings of this part.
**Where:** laptop, in the repository's top folder.

```
git add backend/pipeline/lunaris/lunaris_settings.py backend/pipeline/lunaris/filter2_hand_decisions.csv backend/pipeline/lunaris/filter3_hand_decisions.csv
git commit -m "Lunaris filters on the <YYYY_MM_DD> harvest"
```

**Good result:** one commit.
**If not:** `git status` shows what is left.

Next: [Part 4](4-dataone-filters.md), and at the same time
[Part 5, sections 1 to 3](5-export-and-links.md).

## 4. The hand decisions after a new harvest

Last checked: November 2026.

Both files in `backend/pipeline/lunaris/` name records by id, so check them
against the new harvest:

- `filter2_hand_decisions.csv` (47 rows on 2026-12-17): the failed
  records of the October runs, and the 43 copies found not to be
  biodiversity data (the 54 CanWIN groups of 2026-11-02). Every id must
  still be in the harvest; L8c stops if a "yes" is kept by neither run.
- `filter3_hand_decisions.csv` (47 rows): the CanWIN copies of Open Canada
  records (33 groups) and the Alberta parks (14), applied to the whole copy
  group. Check each class still holds for the new text.

**What it does:** lists the hand decision ids that are not in the new
harvest.
**Where:** laptop, in `backend`.

```
../.venv/bin/python -c "import pandas as pd; h=set(pd.read_parquet('data/lunaris/harvest_<YYYY_MM_DD>/lunaris_full_harvest.parquet', columns=['id'])['id']); [print(f, sorted(set(pd.read_csv('pipeline/lunaris/'+f)['record_id']) - h)) for f in ('filter2_hand_decisions.csv', 'filter3_hand_decisions.csv')]"
```

**Good result:** two empty lists.
**If not:** decide for each id: a new id for the same dataset (change the
row), or a dataset that is gone (remove the row, and say so in the
commit).

Who decides: TO CONFIRM (so far Lucia; rows say "Claude's reading,
approved by Lucia" where Claude read the record first).

Next: back to [3.7](#37-the-union-l8c), or [Part 4](4-dataone-filters.md) if L8c is done.

## 5. Things that went wrong before

- **The model put Jasper in BC.** Jasper National Park is in Alberta. 14
  datasets naming Alberta parks were checked by hand (2026-11-02) and are
  in `filter3_hand_decisions.csv`.
- **Too much "global".** About 1 in 6 to 1 in 4 records the model called
  global were not. Arctic studies were often called global.
- **CanWIN copies of Open Canada records** showed the CanWIN copy where the
  Open Canada twin was in a better group (54 groups, 2026-11-02). Fixed by
  hand decisions and by L9's rule that a CanWIN copy gives way to its Open
  Canada twin.
- **The first rules counted "box covers BC" too often.** Rules v2
  (2026-10-22) limited it to boxes near BC's rectangle
  (`BC_RECTANGLE_MARGIN = 1.0`).
- **Three 4b records never got an answer** (2026-10-21). They are the
  three "yes" rows of that day.
- **The historical order.** L8 exists because the 35b run came after L4 to
  L7 were done. It works, but it is longer than DataONE's order.

Next: [6](#6-not-settled-yet-to-confirm).

## 6. Not settled yet (TO CONFIRM)

- Whether to run the 900-record answer key test again (2.1).
- Whether the 20-record longest-prompt test is needed again (3.3).
- Whether L7's accuracy check works on a new harvest (3.4).
- Whether a new harvest needs new label sets.
- Who decides the hand decisions (section 4).
- Whether to move Lunaris to DataONE's simpler order (this needs code).

Next: [Part 4](4-dataone-filters.md).
