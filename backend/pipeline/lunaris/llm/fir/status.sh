#!/bin/bash
# What it does: Shows a filter 2 run's progress and errors, by running
#   status.py in the right Python environment.
# When to run: With a new Lunaris harvest, during step L3b, as often as
#   wanted (how often the harvest is run is not decided yet).
# Where it runs: Fir (login node).
# Input:
#   - The run folder given (default: the current folder). Written by
#     make_batches.py (L3a) and run_batch.py (L3b).
#   - The login Python environment on /scratch (LUNARIS_LLM_VENV, default
#     $LUNARIS_BASE/venv).
# Output: none; status.py only prints.
# Rules: None: it only loads Python and runs status.py.
# Details: in the comments below.
#
# Show a run's progress and errors in one command, on the Fir login node.
#
#   /scratch/$USER/lunaris_llm/code/fir/status.sh /scratch/$USER/lunaris_llm/runs/test900
#
# status.py needs pandas, which lives in the login virtual environment on
# /scratch (not /home, see fir/job_setup.sh), so this
# loads the Python module and the environment first and then runs it. It only
# reads files and asks squeue, so it is safe to run at any time.

module load python/3.12 >/dev/null 2>&1   # the same module as llm_array.sbatch
source "${LUNARIS_LLM_VENV:-${LUNARIS_BASE:-${SCRATCH:-/scratch/$USER}/lunaris_llm}/venv}/bin/activate"
python "$(dirname "$0")/../status.py" "${1:-.}" "${@:2}"
