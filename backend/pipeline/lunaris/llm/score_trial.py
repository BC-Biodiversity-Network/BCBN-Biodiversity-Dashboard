"""
What it does: Holds decide(), the one place filter 2's yes or no is
  made from a model's facts, and scores trial CSVs against hand labels.
When to run: decide() is never run on its own: it is imported by
  build_bc_filter_rules.py (L4), compare_filter2_35b.py (L8a),
  build_filter3_union.py (L8c) through L4, DataONE's filter2_common.py
  (D7c) and the follow-up checks. Run as a script only to score a test
  run (llm/fir/README.md, part 5).
Where it runs: either (the Mac in practice; on Fir it is only copied
  with this folder, and nothing there imports it).
Input (as a script):
  - --trial: one or more merged trial CSVs. Written by merge_results.py
    (L3c) or exploration/llm/run_trial.py.
  - --labels (default exploration/llm/test_set_labelled_fixed.csv, the
    first labelled set): a labelled test set; for the reviewed labels
    give test_set_reviewed_harvest_2026_10.csv next to this script.
Output (as a script): the scores, printed; --disagreements (default
  exploration/llm/for_evan_disagreements.csv), the records the models
  disagree on, when more than one trial is given.
Rules:
  1. decide() applies the scope rules of scope_criteria.md (next to this
     script), in a fixed order: the whole category rules first, then the
     five criteria.
  2. Rows with a model_error are left out of the scores.
  3. Scores are weighted back to the corpus (weights_for), as the test
     set was drawn by stratum.
Details: below. (Moved here from exploration/llm/ on 2026-12-16; the code
did not change.)

Turn the model's facts into a yes or no, then score it against the labels.

run_trial.py only collected facts. This applies the scope rules to those
facts, which is where the biodiversity decision actually gets made. Keeping it
here means a change to the criteria costs one edit and one rerun of this
script, with no API calls at all.

Three things get scored against the same labels:

  the keyword filter   what it already does, from the stratum column
  each model           the rules below, applied to what the model reported

One thing to be careful about, and the reason this is not a plain crosstab:
the sample is stratified. 500 records were drawn from a pool of 18,931 and 400
from a pool of 104,548, so a sampled dropped record stands for about 261 real
records while a sampled kept record stands for about 38. Counting them equally
would make the dropped pool look 7 times smaller than it is. Every corpus level
figure below is weighted accordingly.

Usage:

    python pipeline/lunaris/llm/score_trial.py \
        --trial exploration/llm/trial_gemini-3.5-flash-lite.csv \
        --trial exploration/llm/trial_gemini-3.1-flash-lite.csv
"""

import argparse
import sys

import pandas as pd


# Pool sizes, used to weight the two strata back to the real corpus.
KEPT_POOL = 18931
DROPPED_POOL = 104548


def out_as_whole_category(record):
    """
    Return True if the record falls in a category that is out of scope as a whole.

    Three rules live here, and they are checked before anything else can say
    yes:

      experimental animals and extinct species, the two "whole category"
      rules in scope_criteria.md agreed with Evan on 2026-09-24

      physical environment data, from criterion 1 and boundary question 4

    Trial files from before prompt version 4 do not have the experimental
    animals and extinct species columns at all. For those, those two rules
    simply never fire. The physical environment rule uses the topic column,
    which every trial file has, so it does change the scores of older files.
    """
    # Whole category rule: experimental animals are out. Lab mice, fruit fly
    # behaviour studies, experimental E. coli populations, and experiments run
    # on farmed animals such as the broiler chicken leg health trial.
    if record.get("experimental_animals") == "yes":
        return True

    # Whole category rule: extinct species are out, such as the ancient DNA
    # study of Ice Age deer.
    if record.get("extinct_only") == "yes":
        return True

    # Physical environment data is out: water quality, currents, temperature,
    # conductivity, weather, irradiance, carbon and gas fluxes. This is
    # criterion 1 and boundary question 4, "environmental data not ecological".
    # The model often files such a record under physical_environment and still
    # says it concerns living things, because it mentions an ecosystem or a
    # forest. Going by the topic catches those. It was checked on the 259
    # reviewed records before being added: it fixed 6 errors for 3.5 and 11 for
    # 3.1. The only reviewed yes records it turned to no were rows 283 and 451,
    # permafrost soil measurements the review had marked UNSURE, and those were
    # then relabelled no on 2026-10-07 under the same reading of criterion 1.
    if record.get("topic") == "physical_environment":
        return True

    return False


def decide(record):
    """
    Apply the scope rules to one model answer and return "yes" or "no".

    This is the only place the biodiversity decision is made. Each block below
    is one of the rules, in the order they are checked: the whole category
    rules first (experimental animals, extinct species, physical environment
    data), then the five base criteria. If Evan draws a line somewhere
    else, this function is what changes, and nothing has to be asked of the
    model again.
    """
    topic = record.get("topic")
    alive = bool(record.get("concerns_living_things"))

    # Whole category rules: experimental animals, extinct species and physical
    # environment data. These come first because a broiler chicken trial would
    # otherwise pass as agriculture about the organisms under criterion 2, and
    # a water quality record that mentions an ecosystem would otherwise pass
    # as concerning living things.
    if out_as_whole_category(record):
        return "no"

    # Criterion 5. Human health and biomedical records are out, unless the
    # subject is wild organisms, in which case the model would not have called
    # the topic human_health in the first place.
    if topic == "human_health":
        return "no"

    # Criterion 4. Government administrative records are out.
    if topic == "administrative":
        return "no"

    # Criterion 1. Nothing living in it, nothing to index. Purely physical
    # measurements are mostly caught already by the physical environment rule
    # above. This catches the rest.
    if not alive:
        return "no"

    # Criterion 2. Forestry, agriculture and fisheries count only when the
    # record is about the organisms, not about tenure, volumes or prices.
    if topic == "forestry_agriculture_fisheries":
        return "yes" if record.get("about_organisms_themselves") == "yes" else "no"

    # Criterion 3. Boundaries, land cover and maps count only when an
    # ecological or conservation purpose is stated.
    if topic == "land_and_boundaries":
        return "yes" if record.get("ecological_purpose_stated") == "yes" else "no"

    # Everything else that concerns living things is in.
    return "yes"


def decide_loose_rule3(record):
    """
    The same decision, but with criterion 3 relaxed.

    Under this version a boundary or land cover record counts as biodiversity
    data whenever it concerns living things, whether or not it spells out an
    ecological purpose. This exists so the sensitivity of the result to that
    one line can be reported rather than assumed away. Only criterion 3 is
    relaxed, so the whole category rules still apply first.
    """
    if out_as_whole_category(record):
        return "no"
    if record.get("topic") == "land_and_boundaries" and bool(record.get("concerns_living_things")):
        return "yes"
    return decide(record)


def decide_strict_rule2(record):
    """
    The same decision, but with criterion 2 tightened.

    Under this version forestry, agriculture and fisheries records are out
    entirely, even when they are about the organisms. Some of the records that
    turned up in the dropped pool sit exactly on this line.
    """
    if record.get("topic") == "forestry_agriculture_fisheries":
        return "no"
    return decide(record)


def weights_for(frame):
    """
    Give each record the number of real records it stands for.

    A record drawn from the kept pool represents 18,931 / 500 of the corpus, a
    record from the dropped pool 104,548 / 400. Without this the dropped pool,
    which is where the filter's misses live, would be counted as if it were the
    same size as the kept pool.

    If the labels came out of a hand review, that review covered some groups in
    full and others by sample, so merge_review.py worked out a weight per record
    that accounts for both stages. Where that column exists it is used instead.
    """
    if "review_weight" in frame.columns and frame["review_weight"].notna().all():
        return frame["review_weight"]
    kept_n = (frame["stratum"] == "kept").sum()
    dropped_n = (frame["stratum"] == "dropped").sum()
    if not kept_n or not dropped_n:
        raise ValueError("the scored records do not cover both strata")
    return frame["stratum"].map({
        "kept": KEPT_POOL / kept_n,
        "dropped": DROPPED_POOL / dropped_n,
    })


def score(predicted, truth, weight):
    """
    Work out precision, recall and the four cells, weighted to the corpus.

    predicted and truth are both series of "yes" and "no". weight says how many
    real records each row stands for.
    """
    p = predicted == "yes"
    t = truth == "yes"
    tp = weight[p & t].sum()
    fp = weight[p & ~t].sum()
    fn = weight[~p & t].sum()
    tn = weight[~p & ~t].sum()
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": tp / (tp + fp) if (tp + fp) else float("nan"),
        "recall": tp / (tp + fn) if (tp + fn) else float("nan"),
        "agreement": (tp + tn) / (tp + fp + fn + tn),
    }


def print_scores(name, s):
    """Print one method's numbers as a short block."""
    print(f"  {name}")
    print(f"    precision {s['precision'] * 100:5.1f}%   of what it keeps, this share is real")
    print(f"    recall    {s['recall'] * 100:5.1f}%   of the real records, this share survives")
    print(f"    agreement {s['agreement'] * 100:5.1f}%   weighted to the corpus")
    print(f"    would keep {s['tp'] + s['fp']:,.0f} records, of which "
          f"{s['fp']:,.0f} are not biodiversity data")
    print(f"    would lose {s['fn']:,.0f} real records")


def main():
    """Score every trial file against the labels and print the comparison."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", default="exploration/llm/test_set_labelled_fixed.csv")
    parser.add_argument("--trial", action="append", required=True,
                        help="A trial CSV from run_trial.py. Give this more than "
                             "once to compare models.")
    parser.add_argument("--disagreements", default="exploration/llm/for_evan_disagreements.csv",
                        help="Where to write the records worth a human look")
    parser.add_argument("--reviewed-only", action="store_true",
                        help="Score only the records a person reviewed, using the "
                             "weights merge_review.py worked out. Use this with a "
                             "reviewed label file.")
    args = parser.parse_args()

    labels = pd.read_csv(args.labels, encoding="utf-8-sig")
    labels["record_id"] = labels["record_id"].astype(str)

    if args.reviewed_only:
        if "reviewed_by_hand" not in labels.columns:
            print("ERROR: --reviewed-only needs a label file from merge_review.py")
            return 1
        before = len(labels)
        labels = labels[labels["reviewed_by_hand"] == True]
        print(f"scoring only the {len(labels):,} reviewed records of {before:,}, "
              f"weighted back to the corpus")

    # Load every trial and attach its verdict.
    trials = {}
    for path in args.trial:
        frame = pd.read_csv(path, encoding="utf-8-sig")
        frame["record_id"] = frame["record_id"].astype(str)
        if "model_error" in frame.columns:
            failed = frame["model_error"].notna().sum()
            if failed:
                print(f"note: {failed} records failed in {path}, leaving them out")
            frame = frame[frame["model_error"].isna()]
        name = frame["model"].dropna().iloc[0] if "model" in frame.columns else path
        frame["verdict"] = frame.apply(decide, axis=1)
        frame["verdict_loose3"] = frame.apply(decide_loose_rule3, axis=1)
        frame["verdict_strict2"] = frame.apply(decide_strict_rule2, axis=1)
        trials[name] = frame
        print(f"loaded {len(frame):,} scored records from {name}")

    # Only score records every trial answered, so the models are compared on
    # exactly the same rows. A part finished run is fine, it just narrows this.
    common = set(labels["record_id"])
    for frame in trials.values():
        common &= set(frame["record_id"])
    common = sorted(common)

    base = labels[labels["record_id"].isin(common)].set_index("record_id").loc[common]
    print()
    print(f"scoring {len(common):,} records answered by every model "
          f"(the labelled set has {len(labels):,})")
    kept_n = (base["stratum"] == "kept").sum()
    print(f"  {kept_n:,} from the kept pool, {len(base) - kept_n:,} from the dropped pool")

    weight = weights_for(base)
    truth = base["is_biodiversity"]

    print()
    print("=" * 70)
    print("SCORED AGAINST THE LABELS, WEIGHTED TO THE FULL CORPUS")
    print("=" * 70)
    print()

    # The keyword filter's own verdict is simply which pool a record is in.
    filter_verdict = base["stratum"].map({"kept": "yes", "dropped": "no"})
    print_scores("keyword filter (what runs today)", score(filter_verdict, truth, weight))

    for name, frame in trials.items():
        verdicts = frame.set_index("record_id").loc[common, "verdict"]
        print()
        print_scores(name, score(verdicts, truth, weight))

    # How much of the answer rides on the two criteria still being confirmed.
    print()
    print("=" * 70)
    print("HOW MUCH THE TWO UNSETTLED CRITERIA MOVE THE RESULT")
    print("=" * 70)
    print()
    print("  Criterion 2 is forestry, agriculture and fisheries. Criterion 3 is")
    print("  boundaries and land cover. These are the two lines Evan has not")
    print("  confirmed yet, so here is each model under a different reading.")
    print()
    for name, frame in trials.items():
        indexed = frame.set_index("record_id").loc[common]
        print(f"  {name}")
        for label, column in [("as written", "verdict"),
                              ("criterion 3 relaxed", "verdict_loose3"),
                              ("criterion 2 tightened", "verdict_strict2")]:
            s = score(indexed[column], truth, weight)
            print(f"    {label:24s} precision {s['precision'] * 100:5.1f}%  "
                  f"recall {s['recall'] * 100:5.1f}%")
        print()

    # The question the whole trial exists to answer.
    print("=" * 70)
    print("THE RECORDS STRING MATCHING CANNOT REACH")
    print("=" * 70)
    print()
    blind = base[(base["stratum"] == "kept")
                 & (base["filter2_found"] == "no")
                 & (base["is_biodiversity"] == "yes")]
    print(f"  {len(blind):,} sampled records are biodiversity data that filter 2")
    print( "  found no organism name in. A longer keyword list cannot reach the")
    print( "  ones that never write a name down. Can a model?")
    print()
    for name, frame in trials.items():
        verdicts = frame.set_index("record_id").loc[blind.index, "verdict"]
        found = (verdicts == "yes").sum()
        print(f"    {name}: {found} of {len(blind)} recovered "
              f"({found / len(blind) * 100:.0f}%)")

    # Records worth a person's time, chosen by where the machines disagree.
    if len(trials) >= 2:
        names = list(trials)
        frames = [trials[n].set_index("record_id").loc[common, "verdict"] for n in names]
        differ = frames[0] != frames[1]
        print()
        print("=" * 70)
        print("WHERE THE TWO MODELS DISAGREE WITH EACH OTHER")
        print("=" * 70)
        print()
        print(f"  {differ.sum():,} of {len(common):,} records "
              f"({differ.sum() / len(common) * 100:.1f}%)")
        print( "  These are the ones worth a person reading, because the machines")
        print( "  could not settle them between themselves.")

        out = base.loc[differ[differ].index, ["row", "title", "is_biodiversity", "notes", "stratum"]].copy()
        for name, verdicts in zip(names, frames):
            out[f"verdict_{name}"] = verdicts[differ]
        out.to_csv(args.disagreements, index=False, encoding="utf-8-sig")
        print(f"  written to {args.disagreements}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
