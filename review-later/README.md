# Review later

This folder lists every list that a person still has to go through by
hand. None of it is urgent. The site works as it is: each list is a
question about a few datasets or statuses, not a fault. Go through them
when there is time.

Lists that a pipeline step reads stay where they are, and this page links
to them. Lists that were only on Lucia's Mac are copied into this folder.
No step reads a file in this folder.

The numbers below were counted on 2026-12-17.

| # | List | Rows to review on 2026-12-17 | Where |
|---|---|---|---|
| 1 | Species name list: rows confirmed by the rules only, and rows not confirmed | 90 and 20 | [dataset_species_names_manual.csv](../backend/pipeline/lunaris/dataset_species_names_manual.csv) |
| 2 | Abbreviations the matching wrote out by itself | 38 (October 29) | [expanded_abbreviations.csv](expanded_abbreviations.csv) |
| 3 | Datasets that are not biodiversity data but got through filter 2 | No list | The Datasets page |
| 4 | BCSEE statuses that might belong on a second GBIF key | 104 pairs, 2 still open in December | [bcsee_extra_key_candidates.csv](../backend/pipeline/bcsee/bcsee_extra_key_candidates.csv) |
| 5 | BCSEE entries with a federal status and no GBIF key | 22 (21 still open) | [bcsee_federal_status_no_gbif_key.csv](bcsee_federal_status_no_gbif_key.csv) |
| 6 | BCSEE close spellings rejected by rule, Red and Blue | 5 | [bcsee_close_spellings_red_blue.csv](bcsee_close_spellings_red_blue.csv) |
| 7 | Records DataONE keeps and Lunaris drops | 4 (3 still open) | [dataone_yes_lunaris_no.csv](dataone_yes_lunaris_no.csv) |
| 8 | The "To review" lists of each monthly update | New every month | The monthly report folders |

At the end: [Not needed any more](#not-needed-any-more).

## 1. The species name list: rows confirmed by the rules only, and rows not confirmed

**What it is.** The Datasets page links a dataset to a species card when
an organism name in the dataset matches a species. When the name does not
match by itself (a misspelling, a common name, a form such as kokanee),
a row in the species name list can link it. Each row has the name as the
datasets write it (`name_as_written`), the species (`specieskey`,
`species_name`), why (`reason`), a `status` (confirmed, deferred or
rejected), `evidence`, `decided_by` (`rules` or `hand`), `checked_by` and
`checked_date`. Only confirmed rows link.

Step L11b sets the status of each `rules` row by fixed rules and GBIF's
answers. The rules can confirm a wrong link, or hold back a right one. No
person has looked at these rows.

**How many.** 111 rows on 2026-12-17, counted by `status` and `decided_by`
from the file in git (commit 095d5ba):

| status | decided_by rules | decided_by hand | All |
|---|---|---|---|
| confirmed | 90 | 1 | 91 |
| deferred | 19 | 0 | 19 |
| rejected | 1 | 0 | 1 |

So 90 rows are confirmed by the rules only, and 20 are not confirmed (19
deferred, 1 rejected). These are the same numbers as on 2026-10-28. Since
then, one rules row was checked again on 2026-12-17: `lithobates
catesbianus` now links to Aquarana catesbeiana (`LN27W`), its name in
Catalogue of Life 316691. The one hand row is `douglas fir` (Lucia,
2026-11-30).

**Where.** [backend/pipeline/lunaris/dataset_species_names_manual.csv](../backend/pipeline/lunaris/dataset_species_names_manual.csv).
Step L11a reads it every month, so it stays there.

**How to check one row.**

1. Read `name_as_written`, `species_name`, `reason` and `evidence`. In a
   deferred row, `evidence` starts with "needs human review:" and says
   what the rules could not decide.
2. See how the datasets use the name. On the site's Datasets page, open
   Filters, type the name in Organisms, and apply. Read a few titles and
   abstracts.
3. Open the species on the site (search for `species_name`), and, if
   needed, the name on GBIF or in the Catalogue of Life. Ask: do the
   datasets mean this species? Watch for forms, subspecies, varieties and
   populations (kokanee, coastal douglas fir), and for names with a second
   meaning.

**What to do with the answer.** Change the row in the file:

- `status`: confirmed or rejected (or leave it deferred);
- `evidence`: one line on what you checked;
- `decided_by`: `hand`;
- `checked_by`: your name; `checked_date`: the day, as YYYY-MM-DD.

A `hand` row is never changed by L11b again. This also works for a rules
row you agree with: `hand` then records that a person checked it. The
links change at the next run of
[monthly Part 2](../monthly-update/2-laptop-dataset-links.md)
(`monthly_dataset_links.py`, which runs L11a, L11c and the build), after
its install. Commit the name list with that month's files
([Part 2, 2.9](../monthly-update/2-laptop-dataset-links.md#29-commit-what-this-month-changed)).
The rules for `hand` rows are under "Hand decisions in the species name
list (L11b)" in
[the Lunaris README, section 5](../backend/pipeline/lunaris/README.md#5-things-to-know).

## 2. The abbreviations the matching wrote out by itself

**What it is.** Some datasets write a genus as one letter, such as
"O. keta". Step L11a writes the genus out when exactly one genus of the
site with that letter starts another name in the same dataset: "O. keta"
next to "Oncorhynchus nerka" becomes Oncorhynchus keta. This is a guess
from the dataset's own names, and the link it makes is shown on the site.
No person has checked these.

**How many.** 38 names, in 82 places (one name in one dataset), from the
Lunaris match of 2026-10-29. The count is as expected. Since then:

- In the Lunaris match of the December 17 monthly run (Part 2, on the
  laptop), there are 36 names in 79 places: 35 of the 38, and `O.kisutch`
  (written without a space). `G. angulata`, `S. purpuratus` and
  `Z. japonica` are gone, because their three CanWIN datasets are no
  longer in the Lunaris table.
- The DataONE datasets are matched the same way since November 2026. In
  the December 17 run, 29 DataONE names were written out. 3 of them are
  also in the October list (`O. mykiss`, `O. nerka`, `S. purpuratus`);
  26 have never been listed. To list them, read
  `backend/data/monthly_links/<links folder>/dataone/dataone_dataset_species_matches.parquet`
  (and `lunaris/dataset_species_matches.parquet`) on the laptop, rows with
  `status` `expanded_abbreviation`.

**Where.** [expanded_abbreviations.csv](expanded_abbreviations.csv) in
this folder. It is an exact copy of
`Results/species_dataset_match_2026-10-29/expanded_abbreviations.csv` on
Lucia's Mac, made on 2026-12-17.

| Column | What it means |
|---|---|
| `name_as_written` | The name as the dataset writes it. |
| `name_norm` | The same name written the way the site's search compares names (lower case, no full stop). |
| `expanded_name` | The name with the genus written out. |
| `full_genus` | The genus that was used. |
| `genus_seen_in` | The full names in the same dataset that start with that genus: why this genus was picked. |
| `example_dataset` | The id of one dataset that has the name. |
| `datasets` | How many datasets have the name. |
| `specieskey` | The GBIF species key the written-out name links to. |
| `species_name` | That species' name. |

**How to check one row.** Open the example dataset on the site: add
`?view=datasets&dataset=<example_dataset>` to the site's address. Read the
title, abstract and organism names. Ask: does the dataset mean this
genus? The guess is weakest when the dataset is about several genera with
the same first letter, and only one of them is on the site.

**What to do with the answer.** Write it in a new column of this copy,
such as `checked` (ok, or wrong with a note). No step reads this file. If
a row is wrong, no hand-kept file can stop it today: the species name list
is used only when the automatic match finds nothing. A wrong one needs a
change to `match_dataset_species.py` (step L11a), so tell the person who
looks after the code.

## 3. Datasets that are not biodiversity data but got through filter 2

**What it is.** Filter 2 is a language model that answers "is this
biodiversity data?". It says yes to some records that only mention
animals or plants. Examples on the site now:

- The City of Vancouver's "Animal control inventory - register" and
  "Animal control inventory - deceased animal", and Maple Ridge's "Dog
  Names and Breeds".
- Farm statistics linked to the wheat card. "wheat" is a common name of
  Triticum aestivum (`5944Q`): 77 datasets link to that card. 53 of them
  are Census of Agriculture tables (the odesi collection on Borealis) and
  grain statistics (Open Canada).

**How many.** No list exists. They are found by reading.

**Where.** The site's Datasets page.

**How to check.**

- On the card of a crop or farm animal (wheat, cattle and so on), open
  its datasets and read the titles.
- On the Datasets page, search for words such as farm, census,
  production, inventory, register, licence, statistics or price, and read
  the titles. The Repository filter can narrow this to one catalogue, such
  as Open Canada or a city's open data portal.
- A record is out of scope if its data are not about organisms in nature:
  pet registers, farm and market statistics, food safety, human health.
  The rules are in
  [scope_criteria.md](../backend/pipeline/lunaris/llm/scope_criteria.md).

**What to do with the answer.** Add a row with `kept` `no` to the filter 2
hand decisions file of the record's catalogue:
[backend/pipeline/lunaris/filter2_hand_decisions.csv](../backend/pipeline/lunaris/filter2_hand_decisions.csv)
for Lunaris, or
[backend/pipeline/dataone/filter2_hand_decisions.csv](../backend/pipeline/dataone/filter2_hand_decisions.csv)
for DataONE. One row per record id; a dataset with copies has one id per
copy. Fill in the reason, your name, the day, and a quote from the record.
The files and their columns are explained in
[datasets-refresh, Hand-kept files](../datasets-refresh/README.md#hand-kept-files),
[Part 3, 2.3](../datasets-refresh/3-lunaris-filters.md#23-hand-decisions-on-the-records-that-failed)
and [Part 4, 1.4](../datasets-refresh/4-dataone-filters.md#14-hand-decisions-on-filter-2).
The record leaves the site at the next datasets refresh (Lunaris from step
L8c on, DataONE from step D7c on).

## 4. BCSEE statuses that might belong on a second GBIF key

**What it is.** Some species had two GBIF keys under two names, with
records on both, while the BCSEE status sat on one key only. Cooper's
Hawk was the first case: its status was on `VP2T6`, and it had records
on a second key, `CVW5J`, too. In October a script looked for more pairs like it, in
Catalogue of Life 315557. Each row is a BCSEE entry and an extra key the
status might also apply to.

**How many.** Counted on 2026-12-17 from the file in git: 104 pairs, 93
`strong` and 11 `medium` (column `tier`). 13 have `refused_by_current_checks`
filled in: 7 whose extra key already has a BCSEE entry, and 6 whose status
is on a variety. `decision`, `checked_by` and `checked_date` are empty in
all 104.

Catalogue of Life 316691 (December 2026) settled most of them. Compared
with the site files of the December 17 run (species cards and BC
statuses, in `backend/data/api/`):

| What happened | Pairs |
|---|---|
| The BCSEE entry is now on the extra key itself: nothing to do. | 25 |
| The extra key has no species card any more. | 76 |
| Both keys still have a card: still open. Neotamias townsendii and Tamias (Neotamias) townsendii (`medium`); Agonum mutatum and Bembidion (Bembidion) mutatum (`medium`, refused: the extra key has its own BCSEE entry). | 2 |
| The BCSEE entry is not in the December statuses at all: Schedonorus arundinaceus (tall fescue, Exotic). Its extra key, Lolium arundinaceum (`3VVVJ`), has a card. Check on mank03 why the entry is missing. | 1 |

The Cooper's Hawk case itself was solved by GBIF in Catalogue of Life
316691: `VP2T6` is no longer in that release, and the status is on
`CVW5J` (Astur cooperii).

**Where.** [backend/pipeline/bcsee/bcsee_extra_key_candidates.csv](../backend/pipeline/bcsee/bcsee_extra_key_candidates.csv).
No step reads it, but it sits next to the file it feeds, so it stays there.

| Column | What it means |
|---|---|
| `element_code` | The BCSEE entry's code. |
| `extra_gbif_species_key` | The second GBIF key the status might also go on. |
| `bcsee_scientific_name` | The entry's name in BCSEE. |
| `extra_gbif_scientific_name` | GBIF's name for the extra key. |
| `tier` | `strong` or `medium`: how sure the script was. |
| `bcsee_status`, `bcsee_level`, `bcsee_english_name` | The entry's BC status, level (species, variety) and English name. |
| `status_key`, `status_key_name`, `status_key_authorship`, `status_key_family`, `status_key_records` | The key the status is on, its name, author, family, and its BC records in October. |
| `extra_key_authorship`, `extra_key_family`, `extra_key_records` | The same for the extra key. |
| `extra_key_bcsee_state` | Whether the extra key has a BCSEE entry of its own. |
| `found_by` | How the pair was found: same name, a Catalogue of Life synonym, or same epithet, author and family. |
| `flags` | Warnings: a different family, authors that do not agree, no synonym link. |
| `col_synonym_under` | The key the Catalogue of Life puts the synonym under, if any. |
| `refused_by_current_checks` | Why step 10 would refuse the pair today; empty if it would accept it. |
| `decision`, `checked_by`, `checked_date` | Empty, for the person who checks. |

**How to check one row.** Check against the current Catalogue of Life
release first: both keys must still have a species card. Then open both
keys on GBIF. Ask: is it the same species under two names? Compare the
authors, the family, and where the records are.

**What to do with the answer.** To accept a pair, copy its first four
columns into
[backend/pipeline/bcsee/bcsee_extra_keys.csv](../backend/pipeline/bcsee/bcsee_extra_keys.csv),
with a `reason`, `checked_by` and `checked_date`. Fill in `decision`,
`checked_by` and `checked_date` in the candidates file too, as a record.
BCSEE step 10 checks the row and adds the status to the extra key at the
next monthly Part 1. The rules are in
[the BCSEE README, section 4](../backend/pipeline/bcsee/README.md#4-hand-kept-files).

## 5. BCSEE entries with a federal status and no GBIF key

**What it is.** BCSEE entries with a COSEWIC or SARA status that the BCSEE
match (step 9) could not join to a GBIF species key. No species card
shows their status. Most are placeholder names for species with no
scientific name yet (the Salish Sucker is "Catostomus sp. 4"), or names
GBIF matched only to the genus (Haida Ermine, Mustela haidarum).

**How many.** 22. The list was made again on 2026-12-17 from the BCSEE
files behind the count of December 14: `bcsee_status.parquet` (BCSEE
pulled 2026-09-26) and `bcsee_gbif_match.parquet` (Catalogue of Life
315557). They are not in `backend/data/` (it has no BCSEE folder); they
were read from `Results/bcsee_federal_2026-12-15/` on Lucia's Mac. How
they were counted: 516 entries have a COSEWIC or SARA value; step 10 used
492; of the other 24, 22 are not joined (this list), and 2 are joined but
Extinct, which step 10 always leaves out (Passenger Pigeon, Dawson
Caribou). By BC status: 15 Red, 3 Blue, 4 Extinct.

The December 17 run used a newer BCSEE export (2026-10-29) and Catalogue
of Life 316691. Its BCSEE files are on mank03 only, so this list could
not be made from them. Its site file shows:

- 21 of the 22 are still not on any key. The Pygmy Longfin Smelt is
  solved: BCSEE now calls it Spirinchus thaleichthys pop. 1, joined to
  `4Z7D9`.
- 3 entries that had a federal status and a key on December 14 are not in
  the December statuses at all: Lobaria retigera (smoker's lung), the
  lewisi subspecies of Cutthroat Trout, and Coho Salmon (Interior Fraser
  Population). Either they are no longer joined, or BCSEE changed them.
  The run's own list of BCSEE names not joined, on mank03, says which:
  `~/bcbn/data/monthly/2026-12-17_2/to_review/bcsee_not_joined.csv`.

**Where.** [bcsee_federal_status_no_gbif_key.csv](bcsee_federal_status_no_gbif_key.csv)
in this folder.

| Column | What it means |
|---|---|
| `element_code` | The BCSEE entry's code. |
| `scientific_name`, `english_name` | The entry's names in BCSEE. |
| `bc_status` | The BC list: Red, Blue or Extinct. |
| `cosewic` | The COSEWIC status as BCSEE records it. |
| `sara` | The SARA schedule and status as BCSEE records them; empty if none. |
| `why_not_matched` | Why step 9 did not join it. |
| `gbif_answer` | GBIF's answer: match type, name and rank. |
| `note` | Extinct entries (step 10 leaves them out anyway), and the one solved in December. |

**How to check one row.** Look the name up on GBIF and in the Catalogue
of Life. Ask: is there one species key this status belongs on? For a
placeholder name there is usually no such key. For the two Brassy Minnow
populations, the species Hybognathus hankinsoni has a key (`3MY4Z`) with a
card; the stickleback populations of Gasterosteus aculeatus show their
statuses on that species' card in the same way.

**What to do with the answer.** Add a row to
[backend/pipeline/bcsee/bcsee_gbif_overrides.csv](../backend/pipeline/bcsee/bcsee_gbif_overrides.csv):
`element_code`, `gbif_species_key`, `source`, and a `note` saying what
you checked. The key must be a species key with a card, or step 10 stops.
It takes effect at the next monthly Part 1 (BCSEE step 10). The rules are
in [the BCSEE README, section 4](../backend/pipeline/bcsee/README.md#4-hand-kept-files).

## 6. BCSEE close spellings rejected by rule, Red and Blue

**What it is.** Names that BCSEE and GBIF spell a little differently: one
letter, or a Latin ending. In October, 41 close spellings at species level
were reviewed. Evan's strict rule of 2026-10-06 is that names that differ
are not matched for now. 7 were accepted anyway (they are the
`close_spelling_review` rows of the overrides file), and 34 were rejected.
6 of the rejected ones are Red or Blue. One of them, Cottus sp. 9, is a
placeholder name and is in list 5. The other 5 are this list: the first
review called each one the same species.

**How many.** 5: Diplocheila obtusus, Fisherola nuttalli and Hemileuca
nuttalli (Red); Didymodon maschalogena and Sorhagenia nimbosa (Blue).
Fisherola nuttalli and Hemileuca nuttalli also have a federal status, so
they are in list 5 too. In the December 17 site files, 4 of the 5 GBIF
keys still have a species card (with 3, 16, 19 and 18 records). Diplocheila
obtusa (`6D9Z7`) has none; it had no BC records in October either.

**Where.** [bcsee_close_spellings_red_blue.csv](bcsee_close_spellings_red_blue.csv)
in this folder. No file in `backend/data/` lists the rejected close
spellings, so these 5 rows were copied, with all their columns, from
`Results/close_spelling_review_final.csv` on Lucia's Mac.

| Column | What it means |
|---|---|
| `final_decision`, `final_note` | The decision after Evan's strict rule: reject. |
| `decision`, `note` | The first review's decision (accept) and why. |
| `bcsee_scientific_name`, `gbif_name` | The two spellings. |
| `difference` | What differs. |
| `bc_list`, `english_name`, `classification_level` | From BCSEE. |
| `gbif_status` | GBIF's status for its name. |
| `bc_clean_records` | Records on the GBIF key in BC, in October. |
| `bcsee_family`, `gbif_family` | The family on each side. |
| `element_code` | The BCSEE entry's code. |
| `gbif_key`, `gbif_species_key` | GBIF's key for its name, and its species key. |

**How to check one row.** Look for an authority that lists both spellings
as one species: a Latin ending often changes with the gender of the genus.
Compare the authors and the family.

**What to do with the answer.** Ask Evan whether the strict rule allows
an exception. If it does, add a row to
[backend/pipeline/bcsee/bcsee_gbif_overrides.csv](../backend/pipeline/bcsee/bcsee_gbif_overrides.csv)
with `source` `close_spelling_review` and a note, like the 7 rows there.
It takes effect at the next monthly Part 1.

## 7. The records DataONE keeps and Lunaris drops

**What it is.** Some DataONE records are copies of Lunaris records (the
same DOI or UUID). A copy reuses the Lunaris filter 2 answer only when the
two titles are close (similarity 0.9 or more). The others went through
DataONE's filter 2 again. For 4 of them, DataONE said yes (the 4b model
only) and Lunaris said no. They come from the filter 2 union's check of
2026-11-24 (`backend/data/dataone/filter2_results/lunaris_low_similarity_check_before_2026-11-30.csv`:
`union` yes, `lunaris_decision` no).

**How many.** 4. One is settled: the SARS-CoV-2 Omicron record was left
out by hand on 2026-11-30. 3 are open: a Gulf of Alaska satellite
chlorophyll record (Hakai), "Optimal polyandry in fruit flies" (Dryad)
and a rabies antibody study of dogs (Borealis). None of the 3 is on the
site: filter 3 leaves them out (2 "elsewhere", 1 "unknown"). So nothing
changes on the site unless filter 3 changes.

Related, and not in this file: 11 more records that DataONE keeps and
Lunaris dropped, matched by title only (9 Borealis, 2 CanWIN). They are
in `backend/data/dataone/filter2_results/filter2_union.parquet`
(`match_type` title_only, `lunaris_decision` no, `keep_union` true).

**Where.** [dataone_yes_lunaris_no.csv](dataone_yes_lunaris_no.csv) in this
folder, made from that check, `filter2_union.parquet`, the two Lunaris
filter 2 runs and `filter3_final.parquet`.

| Column | What it means |
|---|---|
| `dataone_id`, `dataone_title`, `datasource`, `dataone_link` | The DataONE record. |
| `matched_by`, `title_similarity` | How it was matched to Lunaris, and how close the titles are (0 to 1). |
| `dataone_4b`, `dataone_35b` | Each model's answer in DataONE filter 2, with the rule that gave it. |
| `lunaris_id`, `lunaris_title` | The Lunaris record. |
| `lunaris_4b`, `lunaris_35b` | Each model's answer in Lunaris filter 2, with the rule. |
| `dataone_filter3` | The DataONE record's filter 3 class and group (`dropped` means not shown). |
| `status_now` | Settled or open. |

The rule letters are those of `decide()`: a experimental animals, c
physical environment, d human health, f not about living things, i about
organisms (yes).

**How to check one row.** Open both records (the DataONE link, and the
Lunaris record in its catalogue). Decide by
[the scope rules](../backend/pipeline/lunaris/llm/scope_criteria.md).

**What to do with the answer.** If DataONE's yes is wrong, add a row with
`kept` `no` to
[backend/pipeline/dataone/filter2_hand_decisions.csv](../backend/pipeline/dataone/filter2_hand_decisions.csv)
([Part 4, 1.4](../datasets-refresh/4-dataone-filters.md#14-hand-decisions-on-filter-2)).
If Lunaris's no is wrong, add a row with `kept` `yes` to
[backend/pipeline/lunaris/filter2_hand_decisions.csv](../backend/pipeline/lunaris/filter2_hand_decisions.csv).
Either takes effect at the next datasets refresh.

## 8. Every month: the "To review" lists

Each monthly update writes lists for a person to read. They change every
month, so they are not copied here.

- Part 1, on mank03: the report's "To review" section, with a CSV per
  list in `~/bcbn/data/monthly/<run folder>/to_review/` (for example
  species names with two keys that were not merged, and BCSEE names not
  joined). See
  [Part 1, 3.7](../monthly-update/1-lab-server-gbif-bcsee.md#37-when-it-ends).
- Part 2, on the laptop: the report's "To review" section, with a CSV per
  list in `backend/data/monthly_links/<links folder>/to_review/` (for
  example links lost and gained, and names no longer matched). See
  [Part 2, 2.5](../monthly-update/2-laptop-dataset-links.md#25-read-the-report).

## Not needed any more

The old evidence for the species key merges, in `Results/merge_lists/` on
Lucia's Mac. It was made to decide which pairs of GBIF species keys with
the same name to merge by hand. In Catalogue of Life 315557 (October
2026), 347 names had two keys; in 316691 (December 2026), 3 do. GBIF
merged the rest itself, so this evidence is no longer needed for review.
Keep it only as a record.
