# Part 2. Fir: logging in, setting up, and running a job

This is Part 2 of the [datasets refresh](README.md). It says how to use the
Alliance cluster Fir for the refresh's model runs: the first-time setup,
and the two kinds of run that Parts 3 and 4 use again and again. Previous
part: [Part 1, the harvests](1-harvest.md). Next part:
[Part 3, the Lunaris filters](3-lunaris-filters.md).

This guide was written from the code and the notes of the last real runs
(Lunaris October 2026, DataONE November 2026). The detailed, dated log of
those runs is
[backend/pipeline/lunaris/llm/fir/README.md](../backend/pipeline/lunaris/llm/fir/README.md)
(sections 0 to 10); this part links to it instead of copying it.

## The order of the steps

**First time only (section 2):**

1. Log in (2.1) and set `$B` (2.2).
2. The first-login checks (2.3).
3. Ollama and the Python environment (2.4).
4. The two models (2.5) and the GeoNames files (2.6).

**Every filter 2 run (section 3):** copy the code (3.1), copy the run
folder up (3.2), make the second model's folder (3.3), submit (3.4), watch
(3.5), resubmit what is unfinished (3.6), handle the long prompts and the
records that never finish (3.7), merge (3.8), copy back (3.9).

**Every geography run (section 4):** copy the code and the input (4.1),
submit (4.2), watch (4.3), resubmit (4.4), copy back (4.5).

**The path after a stop:** a job that ends badly loses nothing it has
written. Read its exit code (3.5 or 4.3), fix the cause if there is one,
and resubmit only the unfinished batches or parts. Only the missing records
are asked again.

```mermaid
flowchart TD
  C["Copy code and input to Fir"] --> S["Submit"] --> W["Watch: squeue and status"]
  W -->|all done| M["Merge (filter 2) or merged by the last part (geography)"] --> B["Copy back to the laptop"]
  W -->|batches or parts failed| R["Read the exit code; EXCLUDE a bad node"] --> RS["Resubmit only the unfinished ones, once none is queued"] --> W
  W -->|context_full left| X["Resubmit those with NUM_CTX=65536"] --> W
  W -->|a few never finish| H["Hand decisions on the laptop, then merge with --allow-incomplete"] --> B
```

## How to read the commands

The same rules as [Part 1](1-harvest.md#how-to-read-the-commands): each
command has what it does, where, an example from the last run, a good
result and what to do if not; `<...>` is replaced with the brackets;
**(shape only)** marks a line you build yourself.

| Placeholder | What to write | Example (last run) |
|---|---|---|
| `<fir-user>` | Your Alliance username (on Fir it is `$USER`) | |
| `<run>` | A filter 2 run folder's name on Fir | `harvest_2026_10_20`, `dataone_harvest_2026_11_18` |
| `<batches>` | Which batches, and how many at once after `%` | `0-56%19` |
| `<node>` | A Fir node name, or several with commas | `fc10713,fc10712` |
| `<input>` | A geography input folder's name under `$B/bcf/inputs` | `needs_llm`, `dataone_needs_llm` |
| `<parts>` | Part numbers of a geography run | `3,5` |

| Machine | The prompt looks like |
|---|---|
| Your laptop | `<user>@<computer> backend %` (in the repository's `backend` folder) |
| A Fir login node | `[<fir-user>@<login node> ~]$` |

TO CONFIRM: the exact prompt of Fir's login nodes.

**Where the files are on Fir.** Everything is on `/scratch` (`/home` is
small, and on 2026-10-19 it was unreachable from some nodes for hours):

| On Fir | What |
|---|---|
| `$B/code/` | the filter 2 code (`backend/pipeline/lunaris/llm/`) |
| `$B/venv/` | the Python environment of the login node (status, merge) |
| `$B/ollama/` | the Ollama 0.40.0 program |
| `$B/models/` | the store of `qwen3.5:4b` |
| `$B/bcf/models/qwen3.6-35b-a3b/` | the store of `qwen3.6:35b-a3b` |
| `$B/runs/<run>/` | one folder per filter 2 run |
| `$B/bcf/code/` | the geography code (all of `backend/pipeline/lunaris/`) |
| `$B/bcf/geonames/`, `$B/bcf/bc_boundary_gbif.wkt` | what the geography runs look places up in |
| `$B/bcf/inputs/<input>/`, `$B/bcf/runs/` | the geography inputs and runs |

Scratch is cleaned of old files, so copy every run back to the laptop when
it ends. (The October runs used a third code folder, `$B/f2code`, only so
that new code did not land under running jobs; two folders are enough.)

## 1. What runs on Fir

| Run | Step | Script on Fir | Model and slice | Last run, size, time |
|---|---|---|---|---|
| Lunaris filter 2, 4b | L3b | `fir/submit.sh` | `qwen3.5:4b`, 1g.10gb | October 2026: 168,067 records, 57 batches of 3,000, 19 at once; about 2.1 to 2.4 s a record; about 6.5 h of wall time |
| Lunaris filter 2, 35b | L3b | `fir/submit.sh` | `qwen3.6:35b-a3b`, 3g.40gb, flash attention off | October 2026: the same 57 batches, 8 at once; about 0.8 s a record; about 30 H100-hours |
| Lunaris geography | L6b | `fir/geo_filter_submit.sh` | `qwen3.6:35b-a3b`, 3g.40gb | October 2026: 12,431 records in 8 parts; about 2.7 s a record; about 1.2 h of wall time |
| Lunaris geography, second | L8b | `fir/geo_filter_submit.sh` | the same | October 2026: 1,247 records |
| DataONE filter 2, both models | D7b | `fir/submit.sh` | as for Lunaris | November 2026: 248,306 records, 83 batches; 4b about 147 slice-hours, 35b about 55 |
| DataONE geography | D8c | `fir/geo_filter_submit.sh` | `qwen3.6:35b-a3b`, 3g.40gb, `NUM_CTX=65536` | November 2026: 70,521 records in 30 parts, 8 at once; about 2.4 s a record; about 47.6 slice-hours |

The model only answers facts about each record. The keep or drop decision
is made afterwards on the laptop, by the rules in
`backend/pipeline/lunaris/llm/score_trial.py` (`decide()`). So changing a
rule means running the laptop steps again (minutes), not the model.

Next: [2.1](#21-log-in) the first time, otherwise [3](#3-a-filter-2-run).

## 2. First time only

### 2.1 Log in

Last run: Lunaris October 2026, DataONE November 2026.

**What it does:** logs you in to a Fir login node.
**Where:** laptop.

```
ssh <fir-user>@fir.alliancecan.ca
```

**Good result:** it asks for your SSH key's passphrase, then for Duo:
type `1` for a push to your phone, and accept it. Then the Fir prompt.
**If not:** an account or key problem is for the Alliance's help pages
(CCDB). Every `ssh` and `scp` asks for Duo again; the Fir README shows an
optional `~/.ssh/config` that reuses one login for 4 hours
([section 0](../backend/pipeline/lunaris/llm/fir/README.md#0-logging-in)).

Next: [2.2](#22-set-b-after-every-login).

### 2.2 Set `$B`, after every login

**What it does:** names the folder everything lives in. Every Fir command
in this guide uses `$B`.
**Where:** Fir.

```
export B=/scratch/$USER/lunaris_llm
```

**Good result:** no output; `echo $B` prints the path.
**If not:** if a later command says a folder under `/scratch` is missing,
`$B` was not set in this login: run the line again.

Next: [2.3](#23-the-first-login-checks).

### 2.3 The first-login checks

Last run: October 19, 2026.

Run the checks in
[section 1 of the Fir README](../backend/pipeline/lunaris/llm/fir/README.md#1-first-login-checks):
GPU types, modules, internet on the login node, disk quotas and which
accounts you can charge.

**What it does:** shows which Slurm accounts you can charge.
**Where:** Fir.

```
sacctmgr -n show assoc user=$USER format=account%30 | sort -u
```

**Good result:** a list that includes the allocation the refresh uses;
the runs so far used `def-srivast` (the job scripts ask for it:
`#SBATCH --account=def-srivast` in `fir/llm_array.sbatch`).
**If not:** if `def-srivast` is not on the list, the job scripts must name
another account.
TO CONFIRM: the account for the next refresh, and who changes the
`--account` line in `fir/llm_array.sbatch` and `fir/geo_filter.sbatch` if
it differs.

**Fir needs a GPU type in every request.** Plain `--gpus=1` is refused. The
submit scripts choose the slice for you (1g.10gb for `qwen3.5:4b`,
3g.40gb for `qwen3.6:35b-a3b`).

Next: [2.4](#24-ollama-and-the-python-environment).

### 2.4 Ollama and the Python environment

Last run: October 19, 2026.

Follow
[section 2 of the Fir README](../backend/pipeline/lunaris/llm/fir/README.md#2-one-time-setup-on-the-login-node):
`mkdir -p $B/runs $B/models`, the Ollama 0.40.0 program into `$B/ollama`,
and the Python 3.12 environment with pandas 3.0.5 into `$B/venv`.

**What it does:** checks Ollama is there.
**Where:** Fir.

```
$B/ollama/bin/ollama --version
```

**Good result:** a line with `0.40.0`.
**If not:** download it again as in the Fir README.

Next: [2.5](#25-the-two-models).

### 2.5 The two models

Last run: October 2026.

The jobs never download a model; a missing store stops the submit script.
Pull each model once, on the login node, as in
[section 2](../backend/pipeline/lunaris/llm/fir/README.md#2-one-time-setup-on-the-login-node)
(`qwen3.5:4b` into `$B/models`, expected ID `d8b0f5e9760c`) and
[section 8 B](../backend/pipeline/lunaris/llm/fir/README.md#b-model-downloads-only-after-lucia-approves)
(`qwen3.6:35b-a3b` into `$B/bcf/models/qwen3.6-35b-a3b`, about 24 GB).

**What it does:** checks the two stores are there.
**Where:** Fir.

```
ls $B/models/manifests $B/bcf/models/qwen3.6-35b-a3b/manifests
```

**Good result:** both list a `registry.ollama.ai` folder.
**If not:** pull the missing model. If a pull says the model needs a newer
Ollama, stop: a new Ollama version must be tested before a run.

TO CONFIRM: whether the same model builds can still be pulled at the next
refresh, and who approves a model download (the Fir README says Lucia).

Next: [2.6](#26-the-geonames-files-and-bcs-outline).

### 2.6 The GeoNames files and BC's outline

Last run: October 2026.

The geography runs look place names up in the GeoNames table, which only
L6b and D8c need, and measure boxes against BC's outline.

**What it does:** makes the geography folders on Fir.
**Where:** laptop, in `backend`.

```
ssh <fir-user>@fir.alliancecan.ca 'mkdir -p /scratch/<fir-user>/lunaris_llm/bcf/inputs /scratch/<fir-user>/lunaris_llm/bcf/geonames /scratch/<fir-user>/lunaris_llm/bcf/runs'
```

**Good result:** no output after Duo.
**If not:** check the username.

**What it does:** copies the GeoNames table and codes (about 680 MB) and
BC's outline.
**Where:** laptop, in `backend`.

```
scp data/geonames/geonames_lookup.parquet data/geonames/geonames_codes.json '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/bcf/geonames/'
scp ../frontend/src/geo/bc_boundary_gbif.wkt '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/bcf/'
```

**Good result:** both copies end at 100%.
**If not:** the GeoNames files are not in git; they are among the
[data not in git](README.md#data-a-refresh-reads-that-is-not-in-git).

Next: [3](#3-a-filter-2-run).

## 3. A filter 2 run

Used by L3b (Part 3) and D7b (Part 4). The run folder is made on the
laptop (L3a, D7a) and copied up.

Next: [3.1](#31-copy-the-code).

### 3.1 Copy the code

**What it does:** copies the filter 2 code to `$B/code`.
**Where:** laptop, in `backend`.

```
ssh <fir-user>@fir.alliancecan.ca 'mkdir -p /scratch/<fir-user>/lunaris_llm/code'
scp -r pipeline/lunaris/llm/* '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/code/'
```

**Good result:** the copy ends without an error.
**If not:** check the folder exists on Fir.

**What it does:** makes the job scripts runnable. Once after every code
copy.
**Where:** Fir.

```
chmod +x $B/code/fir/*.sh
```

**Good result:** no output.
**If not:** check `$B` is set (2.2).

Next: [3.2](#32-copy-the-run-folder-up).

### 3.2 Copy the run folder up

**What it does:** copies a run folder made on the laptop to `$B/runs`.
**Where:** laptop, in `backend`.

```
scp -r <run folder on the laptop> '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/runs/'
```

**Example (October 2026):**
`scp -r data/lunaris_llm_runs/harvest_2026_10_20 '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/runs/'`
**Good result:** the copy ends; on Fir, `ls $B/runs/<run>/inputs | wc -l`
gives the number of batches (57 in October).
**If not:** copy again.

Next: [3.3](#33-the-second-models-run-folder).

### 3.3 The second model's run folder

Both filter 2 models ask exactly the same prompts: the 35b folder is made
from the 4b folder's batches, byte for byte.

**What it does:** makes the 35b run folder from the 4b one.
**Where:** Fir.

```
module load python/3.12
python $B/code/new_model_run.py $B/runs/<run> $B/runs/<run>_qwen3.6-35b-a3b_nofa --model qwen3.6:35b-a3b --label qwen3.6:35b-a3b-fir-nofa
```

**Example (October 2026):**
`python $B/code/new_model_run.py $B/runs/harvest_2026_10_20 $B/runs/harvest_2026_10_20_qwen3.6-35b-a3b_nofa --model qwen3.6:35b-a3b --label qwen3.6:35b-a3b-fir-nofa`
**Good result:** the new folder, with the same batches and a `run.json`
naming the 35b model.
**If not:** it refuses a target folder that already exists.

Next: [3.4](#34-submit).

### 3.4 Submit

`fir/submit.sh` reads the model from the run folder's `run.json`, picks
the slice, CPUs and memory, and submits one Slurm array task per batch. It
is run from inside the run folder. Options are set in front of it, like
`EXCLUDE=fc10713`: `EXCLUDE` (nodes to leave out), `NUM_CTX` (the context,
default 16,384), `TIME` (default 3 hours, which keeps jobs in the fastest
partition), `GPU`, `NUM_THREAD`.

**What it does:** submits the 4b run, 19 batches at once.
**Where:** Fir.

```
cd $B/runs/<run>
$B/code/fir/submit.sh <batches>
```

**Example (October 2026):** `cd $B/runs/harvest_2026_10_20`, then
`$B/code/fir/submit.sh 0-56%19`. (DataONE November 2026: 83 batches,
`0-82%19`.)
**Good result:** a line like `submitting batches 0-56%19: qwen3.5:4b,
ollama, WORKERS=1 NUM_CTX=16384 NUM_THREAD=2 on nvidia_h100_80gb_hbm3_1g.10gb
(2 CPUs, 16G)`, then `Submitted batch job <number>`.
**If not:** the message says what is wrong (no `run.json` here, no model
store, a flash attention setting that differs from the run's record).

**What it does:** submits the 35b run, at most 8 at once.
**Where:** Fir.

```
cd $B/runs/<run>_qwen3.6-35b-a3b_nofa
$B/code/fir/submit.sh <batches>
```

**Example (October 2026):** `$B/code/fir/submit.sh 0-56%8` in
`$B/runs/harvest_2026_10_20_qwen3.6-35b-a3b_nofa`.
**Good result:** a `note` that flash attention is off
(`OLLAMA_FLASH_ATTENTION=0`, Ollama issue #17434), the slice
`nvidia_h100_80gb_hbm3_3g.40gb (6 CPUs, 32G)`, and the job number.
**If not:** as above. If a 3,000-record batch may not finish in 3 hours,
add `TIME=06:00:00` in front.

Next: [3.5](#35-watch).

### 3.5 Watch

**What it does:** lists your jobs.
**Where:** Fir.

```
squeue --me
```

**Good result:** the array tasks, running (`R`) or waiting (`PD`).
`TIME_LEFT` is the time left under the limit asked for (3 hours), not how
long the batch still needs.
**If not:** an empty list while batches are unfinished: the jobs ended;
see the status.

**What it does:** shows the run's progress, errors, speed and the line
that resubmits the unfinished batches.
**Where:** Fir.

```
$B/code/fir/status.sh $B/runs/<run>
```

**Good result:** all batches done, no open errors.
**If not:** it lists the jobs that stopped before their first record, with
the node and the reason. The exit codes, from the job script:

| Exit | Meaning | What to do |
|---|---|---|
| 2 | 5 requests in a row failed (the server stopped answering) | resubmit |
| 5 | Ollama fell back to the CPU, or the model is not all on the GPU | resubmit with `EXCLUDE=<node>` |
| 6 | the copy to the node, or the model load, failed or hung (`SETUP FAILED`) | resubmit later; `EXCLUDE=<node>` if it repeats |

The job logs are in `$B/runs/<run>/logs/`: `tail -5
$B/runs/<run>/logs/lunaris-llm_*_*.out`. More cases are in
[When something goes wrong](../backend/pipeline/lunaris/llm/fir/README.md#when-something-goes-wrong).

Next: [3.6](#36-resubmit-the-unfinished-batches).

### 3.6 Resubmit the unfinished batches

**Resubmit only when no task of that run is still queued or running**
(`squeue --me` shows none). While jobs are queued, the status's
"to (re)submit" line also lists batches that are only waiting, and they
would be asked twice.

**What it does:** resubmits only the unfinished batches, leaving out the
nodes that keep failing.
**Where:** Fir, inside the run folder.

```
EXCLUDE=<node> $B/code/fir/submit.sh <batches>   (shape only: copy the line status.sh prints)
```

**Example (November 2026):** nodes left out at times were
`fc10713,fc10712`, and `fc11013`, `fc10704`.
**Good result:** the new job number; only the missing records are asked.
**If not:** if the same batch fails on several nodes, read its log.

Next: [3.7](#37-long-prompts-and-records-that-never-finish).

### 3.7 Long prompts and records that never finish

Ollama 0.40 cuts a prompt longer than the context without saying so. The
code now records such a record as `context_full` instead of saving an
answer to a cut prompt.

**What it does:** once everything else is done, asks the `context_full`
records again with a 65,536-token context (for 4b on a 2g.20gb slice; 35b
stays on 3g.40gb).
**Where:** Fir, inside the run folder.

```
NUM_CTX=65536 $B/code/fir/submit.sh <batches>
```

**Example:** `NUM_CTX=65536 $B/code/fir/submit.sh 12,40` (the Fir README's
example; the status lists the batches that hold such records). The
October 4b run had 4 such prompts.
**Good result:** no `context_full` left.
**If not:** a record that still fails (for example `bad_json`, a reply
that is never valid JSON) will not finish. Judge it by hand: a row in
the catalogue's `filter2_hand_decisions.csv` (Part 3 or Part 4), then
merge with `--allow-incomplete` (3.8).

Next: [3.8](#38-merge).

### 3.8 Merge

**What it does:** gathers the run's answers into one CSV, one row per
record, with a `.about.json` beside it.
**Where:** Fir.

```
module load python/3.12 && source $B/venv/bin/activate
python $B/code/merge_results.py $B/runs/<run>
```

**Example (October 2026):** `python $B/code/merge_results.py $B/runs/harvest_2026_10_20`
**Good result:** `trial_<label>_v6_<run>.csv` in the run folder, for
example `trial_qwen3.5-4b-fir_v6_harvest_2026_10_20.csv` and
`trial_qwen3.6-35b-a3b-fir-nofa_v6_harvest_2026_10_20_qwen3.6-35b-a3b_nofa.csv`.
**If not:** it writes nothing while records are missing or failed. Add
`--allow-incomplete` **only after** the hand decisions cover every record
that failed: the laptop steps stop on a failed record with no hand
decision anyway.

Next: [3.9](#39-copy-the-run-back).

### 3.9 Copy the run back

Use `rsync`, not `scp`: an `scp` copy once broke halfway, and `rsync`
carries on where it stopped.

**What it does:** copies the run folder back, under the name the settings
give it (`fir_` in front).
**Where:** laptop, in `backend`.

```
rsync -a --size-only '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/runs/<run>/' <folder on the laptop>/
```

**Example (October 2026):**
`rsync -a --size-only '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/runs/harvest_2026_10_20_qwen3.6-35b-a3b_nofa/' data/lunaris_llm_runs/fir_harvest_2026_10_20_qwen3.6-35b-a3b_nofa/`
**Good result:** it ends without an error. Then compare the file counts.
**If not:** run the same line again.

**What it does:** counts the files on each side.
**Where:** Fir, then laptop.

```
find $B/runs/<run> -type f | wc -l
find <folder on the laptop> -type f | wc -l
```

**Good result:** the same number.
**If not:** run `rsync` again.

Next: back to the part you came from.

## 4. A geography run

Used by L6b and L8b (Part 3) and D8c (Part 4). `fir/geo_filter_submit.sh`
takes the model and the input folder's name; the run folder is
`$B/bcf/runs/<input>_<model>` unless `RUN_DIR` is given. `PARTS` splits the
records, one array task each; `MAX_AT_ONCE` limits how many run at once;
`ONLY` resubmits some parts; `NUM_CTX`, `EXCLUDE` and `GPU` as for filter
2. For `qwen3.6:*` it turns flash attention off by itself, and the first
job records that in the run folder.

Next: [4.1](#41-copy-the-code-and-the-input).

### 4.1 Copy the code and the input

**What it does:** copies the geography code (all of
`backend/pipeline/lunaris`) and one input folder.
**Where:** laptop, in `backend`.

```
ssh <fir-user>@fir.alliancecan.ca 'mkdir -p /scratch/<fir-user>/lunaris_llm/bcf/code'
scp -r pipeline/lunaris/* '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/bcf/code/'
scp -r <input folder on the laptop> '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/bcf/inputs/'
```

**Example (October 2026):** the input was
`data/lunaris_bc_filter/fir_inputs/needs_llm`.
**Good result:** the copies end without an error.
**If not:** copy again.

**What it does:** makes the job scripts runnable, once after each code
copy.
**Where:** Fir.

```
chmod +x $B/bcf/code/llm/fir/*.sh
```

**Good result:** no output.
**If not:** check `$B`.

Next: [4.2](#42-submit).

### 4.2 Submit

**What it does:** submits the geography run in parts.
**Where:** Fir.

```
RUN_DIR=$B/bcf/runs/<input>_qwen3.6-35b-a3b_nofa PARTS=<number of parts> $B/bcf/code/llm/fir/geo_filter_submit.sh qwen3.6:35b-a3b <input>
```

**Example (October 2026, Lunaris L6b):**
`RUN_DIR=$B/bcf/runs/needs_llm_qwen3.6-35b-a3b_nofa PARTS=8 $B/bcf/code/llm/fir/geo_filter_submit.sh qwen3.6:35b-a3b needs_llm`
**Example (November 2026, DataONE D8c):** 30 parts, 8 at once, a
65,536-token context:
`RUN_DIR=$B/bcf/runs/dataone_needs_llm_qwen3.6-35b-a3b_nofa PARTS=30 MAX_AT_ONCE=8 NUM_CTX=65536 $B/bcf/code/llm/fir/geo_filter_submit.sh qwen3.6:35b-a3b dataone_needs_llm`
Pick `PARTS` so each part fits in 3 hours: records times about 2.4 to
2.7 s, divided by parts.
**Good result:** `submitting qwen3.6:35b-a3b on <input> (<N> part(s), array
...)`, the slice, `flash attention off`, and the job number.
**If not:** the message says what is missing (no input, no model store).

TO CONFIRM: the exact submit line of the November DataONE run; the line
above is built from the notes (30 parts, 8 at once, `NUM_CTX=65536`) and
the run's `run.json`.

Next: [4.3](#43-watch).

### 4.3 Watch

**What it does:** shows the run's progress part by part.
**Where:** Fir.

```
module load python/3.12
python $B/bcf/code/llm/geo_filter_status.py $B/bcf/runs/<input>_qwen3.6-35b-a3b_nofa --parts <number of parts>
```

**Good result:** every part done (exit 0). The last part to finish writes
the merged `pass1/answers.jsonl`, `pass2/answers.jsonl` and `timing.csv`.
**If not:** each part's exit code says what to do; the table is in
[section 9 C of the Fir README](../backend/pipeline/lunaris/llm/fir/README.md#c-the-full-run-fir-only-once-b-is-clean)
(1 a setup problem: read the log; 2, 4 resubmit; 3 another job holds the
part; 5, 6 resubmit with `EXCLUDE=<node>`). Failed records are listed in
`logs/failures_part*.txt`.

Next: [4.4](#44-resubmit-parts).

### 4.4 Resubmit parts

**What it does:** resubmits only the parts that need it, with the same
`RUN_DIR` and `PARTS`.
**Where:** Fir.

```
RUN_DIR=<run folder> PARTS=<number of parts> ONLY=<parts> $B/bcf/code/llm/fir/geo_filter_submit.sh qwen3.6:35b-a3b <input>
```

**Example (October 2026):**
`RUN_DIR=$R PARTS=8 ONLY=3 EXCLUDE=fc11002 $B/bcf/code/llm/fir/geo_filter_submit.sh qwen3.6:35b-a3b needs_llm`
(with `R` set to the run folder).
**Good result:** only those parts run; only their missing records are
asked.
**If not:** records that fail with "the prompt filled the whole context"
need `NUM_CTX=65536` in front. Records that never finish (in November, 16
DataONE records that looped, with prompts of 65,641 to 176,864 tokens)
are judged by hand on the laptop (Part 4).

Next: [4.5](#45-copy-the-run-back).

### 4.5 Copy the run back

**What it does:** copies the geography run back.
**Where:** laptop, in `backend`.

```
rsync -a --size-only '<fir-user>@fir.alliancecan.ca:/scratch/<fir-user>/lunaris_llm/bcf/runs/<input>_qwen3.6-35b-a3b_nofa/' <folder on the laptop>/
```

**Example (October 2026):** into
`data/lunaris_bc_filter/fir_runs/needs_llm_qwen3.6-35b-a3b_nofa/`.
**Good result:** the file counts agree, as in 3.9.
**If not:** run `rsync` again.

Next: back to the part you came from.

## 5. Things that went wrong before

- **A node with a broken GPU** (fc10713): Ollama fell back to the CPU,
  jobs ended with exit 5 within a minute, and that node ate many array
  tasks. Leave such nodes out: `EXCLUDE=fc10713,fc10712` (at times
  `fc11013` and `fc10704` too).
- **"Numerical result out of range"** while copying to the node (exit 6,
  November 2026). `fir/job_setup.sh` now copies without permission lists
  and tries again in a fresh folder.
- **Resubmitting while jobs were queued** asked some batches twice. Wait
  until `squeue --me` shows nothing of that run.
- **Ollama cut long prompts without saying so** (prompts over 16,384
  tokens cut to 8,194, keeping the end; DataONE, 2026-11-21, 260
  records). The code now records them as `context_full`; ask them again
  with `NUM_CTX=65536`.
- **Records that never finish** (`bad_json`, loops): judge them by hand,
  then merge with `--allow-incomplete`.
- **`scp` broke halfway** copying a run back. Use `rsync --size-only` and
  compare file counts.
- **`/home` unreachable** (2026-10-19): everything now lives on
  `/scratch`, and jobs copy what they run to the node first.
- **Flash attention crashed `qwen3.6:35b-a3b`** on every prompt of 1,024
  tokens or more (Ollama issue #17434). The submit scripts now turn it off
  for `qwen3.6:*`, and a run never mixes settings.
- **Parts of one geography run stopped at once**
  (`FileNotFoundError ... sample.csv.tmp`, before 2026-10-26). Fixed: each
  job writes through a name of its own.
- **`TIME_LEFT` read as the time a batch needs.** It is only the time left
  under the 3-hour limit.

Next: [6](#6-not-settled-yet-to-confirm).

## 6. Not settled yet (TO CONFIRM)

- The exact prompt of Fir's login nodes.
- The Slurm account for the next refresh (`def-srivast` is written in the
  job scripts).
- Whether the same model builds can still be pulled, and who approves a
  model download.
- The exact submit line of the November DataONE geography run (4.2).

Next: [Part 3](3-lunaris-filters.md).
