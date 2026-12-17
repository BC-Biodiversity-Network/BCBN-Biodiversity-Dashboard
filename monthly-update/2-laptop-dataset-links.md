# Part 2. Dataset links on your laptop

This is Part 2 of the [monthly update](README.md): the dataset links, made by `backend/pipeline/monthly_dataset_links.py` on your laptop. Previous part: [Part 1, GBIF and BC status data on the lab server](1-lab-server-gbif-bcsee.md). Next part: [Part 3, deploy](3-deploy.md).

## The order of the steps

**The normal path:**

1. Check the site files you copied in Part 1 (2.1; you can skip this right
   after Part 1, 3.8).
2. Go to the code and get the newest version (2.2).
3. Look at the plan with a dry run (2.3).
4. Run it (2.4). It takes under a minute.
5. Read the report, above all "To review" (2.5).
6. Only if the report asks for it: the name check (2.6).
7. Install the new files (2.7).
8. Look at the site on your laptop (2.8).
9. Commit what this month changed (2.9).
10. Go to Part 3 and deploy (2.10).

**The path after a stop:**

1. Read why it stopped: the last lines it printed, or the top of the
   report (section 3).
2. Fix the cause, by section 3 or any other way.
3. Paste the line the script printed. It ends with `--from-step <N>`.
4. Read the new last lines it prints.
5. When it ends well, go on as if the first run had ended well: read the
   report (2.5). It can stop again: then start this list again at 1.

```mermaid
flowchart TD
  A["2.1 to 2.3: site files, code, dry run"] --> B["2.4 Run"]
  B -->|Ended well| C["2.5 Read the report"]
  C --> D["2.6 Name check, only if asked"] --> E["2.7 Install"]
  E --> F["2.8 Look at the site"] --> G["2.9 Commit"] --> H["Part 3: deploy"]
  B -->|FAILED at step N| S["Section 3: read why, fix the cause"]
  S --> P["Paste the printed line"] --> B
```

Lines that start with "TO CONFIRM:" are facts that are not settled yet.
They are all listed again at the end of this part (section 4).

## How to read the commands

The rules are the ones in Part 1's
[How to read the commands](1-lab-server-gbif-bcsee.md#how-to-read-the-commands):
each command comes with what it does, where to type it, the command, a real
example from December 17, 2026, a good result and what to do if not; and
anything in `<...>` is replaced, together with the angle brackets. Lines
in a quote box marked "This only shows the shape" are never typed: copy
the real line the script printed.

The placeholders in this part:

| Placeholder | What to write | Example (December 17, 2026) |
|---|---|---|
| `<run folder>` | The name of Part 1's run folder | `2026-12-17_2` |
| `<links folder>` | The name of this part's run folder, in `backend/data/monthly_links/` | `2026-12-17` |
| `<N>` | A step number | `2` |
| `<date>` | The day of the install, in the backup folder's name | `2026-12-17` |
| `<epithet start>` | The start of a species epithet, before its Latin ending | `catesbei` |
| `<release>` | A Catalogue of Life release number | `316691` |
| `<your name>` | Your name, written into the name list by the name check | `Lucia` |
| `<month>` | The month and year of the GBIF download | `December 2026` |
| `<download key>` | The GBIF download key | `0006179-261214114630708` |

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Your copy of the repository.** Every command in this part runs on your
laptop, in your copy of the code repository. This guide writes it as it is
on the Mac where December's update ran: `~/Desktop/BCBN/BCBN-Dashboard`.
If yours is somewhere else, change that part of each command. The laptop
can be a Mac or Windows with WSL (the Ubuntu terminal). On WSL the copy is
a folder in your Ubuntu home, like `~/BCBN-Dashboard`, and the prompt looks
like `<user>@<computer>:~/BCBN-Dashboard/backend$`; on a Mac it looks like
`<user>@<computer> backend %`.

**Where.** Unless a command says otherwise, type it on your laptop, in the
repository's `backend` folder (2.2). The commands start with
`../.venv/bin/python`: the repository's own Python, one folder up from
`backend`.

**Looking at a file, and opening one to edit.**

- To read a file in the terminal, use `less <file>` (long files) or
  `cat <file>` (short ones).
- To edit a file: on a Mac, `open -a "Visual Studio Code" <file>`; on any
  laptop, VS Code's File > Open. Do not rely on the `code` command: a Mac
  does not have it unless someone set it up.

**Long text opens in a reader.** `less`, `git diff` and `git log` show long
text one screen at a time. The bottom line shows `:` (more to come) or
`(END)`. Press the space bar for the next page, `G` for the end, and `q` to
leave. The command waits there until you press `q`.

## 1. What this does and where it runs

The website links each dataset to the species it names ("2 BC research
datasets from Lunaris and DataONE mention this species" on a species
card). Those links point at species keys, and the keys come from the
species cards that Part 1 just made. When the Catalogue of Life release
changes, many keys move: in December 2026 the release went from 315557 to
316691, and the American bullfrog's key VJF78 (Lithobates catesbeianus)
became LN27W (Aquarana catesbeiana). The website refuses to start if a link
points at a key that has no card. So the links must be rebuilt every month,
on your laptop, against the new cards.

One script, `backend/pipeline/monthly_dataset_links.py`, does this. It
reads the site files you copied in
[Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop)
and builds a complete new copy of the website's data folder
(`backend/data/api`) in a run folder of its own. It checks that the website
would start on it, compares it with the current folder, and writes a
report. It changes nothing else on your laptop. Only when you run it again
with `--install` does it put the new files in place, after keeping the old
ones in a backup folder.

It runs on your laptop, in the repository, with the repository's Python
(`.venv`). One run takes under a minute: about half a minute in December
2026.

The script runs 8 steps. The numbers are the script's own; you need them
to go on after a stop.

| Step | Name | What it does | How long (Dec 2026) |
|---|---|---|---|
| 1 | site_files | Checks every site file against `MANIFEST.txt` (size and checksum), and reads the GBIF download key, DOI and Catalogue of Life release. | 0 s |
| 2 | lunaris_match | Checks the hand-checked name list against the new cards, then matches the Lunaris datasets' organism names to species (Lunaris step L11a). | 9 s |
| 3 | lunaris_links | Writes the Lunaris links (L11c). | 1 s |
| 4 | dataone_links | The same two scripts on the DataONE datasets (DataONE step D10). | 12 s |
| 5 | api_datasets | Merges the datasets and links into the files the website reads (`build_api_datasets.py`). | 2 s |
| 6 | api_candidate | Puts the new data folder together and runs the website's own start-up checks on it. | 2 s |
| 7 | compare | Compares the new folder with the files installed now in `backend/data/api`. | 1 s |
| 8 | install | Only with `--install`: puts the new files in place. | 0 s |

The run folder is `backend/data/monthly_links/<links folder>`, named after
the day the run starts. A second run on the same day gets `_2` at the end,
a third `_3`. Git ignores it, like the rest of `backend/data/`.

**Step 7 compares with the files installed in `backend/data/api`.** Before
`--install` those are last month's, so the report shows what this month
changes. So run `--install` only after reading "To review" (2.5). Running
step 7 again after `--install` compares the month with itself and shows 0
lost links.

Next: [2. Every month](#2-every-month).

## 2. Every month

Do these in order. On a Mac, use a terminal that is allowed to read the
Desktop folder if that is where your repository is (the VS Code terminal
was; another terminal app was not).

### 2.1 Check the copied site files

You can skip this right after
[Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop),
whose last step checked every file against `MANIFEST.txt`. Step 1 of the
run checks them again.

**What it does:** lists what is in the site files folder, one name per
line.
**Where:** your laptop.

```
ls -1 ~/bcbn_site_files/site_files_<run folder> ~/bcbn_site_files/site_files_<run folder>/frontend_public_data
```

**Example (December 17, 2026):**

```
ls -1 ~/bcbn_site_files/site_files_2026-12-17_2 ~/bcbn_site_files/site_files_2026-12-17_2/frontend_public_data
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:**

```
/Users/<user>/bcbn_site_files/site_files_2026-12-17_2:
MANIFEST.txt
bcsee_status_by_gbif_species.parquet
download_info.json
frontend_public_data
species_card_gbif.parquet
species_hex.parquet

/Users/<user>/bcbn_site_files/site_files_2026-12-17_2/frontend_public_data:
bc_hex_r4.csv.gz
bc_hex_r5.csv.gz
bc_hex_r6.csv.gz
bc_hex_r7.csv.gz
```

On WSL the first line starts with `/home/<user>/` instead.
**If not:** if the folder is not there, or a file is missing, do
[Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop)
again.

Next: [2.2](#22-go-to-the-code-and-update-it).

### 2.2 Go to the code and update it

**What it does:** moves into the repository's `backend` folder.
**Where:** your laptop.

```
cd ~/Desktop/BCBN/BCBN-Dashboard/backend
```

**Good result:** no output; the prompt ends in `backend`.
**If not:** "No such file or directory": your copy of the repository is
somewhere else (see "Your copy of the repository" above).

**What it does:** gets the newest version of the code.
**Where:** your laptop, in `backend`.

```
git pull
```

**Good result:** `Already up to date.` or a list of changed files.
**If not:** if git says your local changes would be overwritten, stop and
ask someone who knows the code before going on. Do not force it.

Next: [2.3](#23-look-at-the-plan-first-dry-run).

### 2.3 Look at the plan first (dry run)

**What it does:** prints the run folder and every command, with the real
folders. It runs nothing and writes nothing.
**Where:** your laptop, in `backend`.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder> --dry-run
```

**Example (December 17, 2026):**

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17_2 --dry-run
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result** (the start):

```
Dry run: nothing is run and nothing is written.

Run folder:  ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 (would be made)
Site files:  ~/bcbn_site_files/site_files_2026-12-17_2
Hand list:   ~/Desktop/BCBN/BCBN-Dashboard/backend/pipeline/lunaris/dataset_species_names_manual.csv (copied to ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/inputs/dataset_species_names_manual.csv)
Name check:  no (--with-name-check not given)
Install:     no (--install not given)

Steps, in order, from step 1 (each step script runs from ~/Desktop/BCBN/BCBN-Dashboard/backend):
```

Then the 8 steps follow, each with its log file and its commands. Check
that every `--species` and `--bcsee` in the commands points into the site
files folder (`~/bcbn_site_files/site_files_2026-12-17_2/...`), not into
`backend/data/api`. Step 8 ends with `not run: --install not given`, and
the last line is `Report: ... (written after every step)`.
**If not:**

- `The site files folder does not exist`: the path after `--site-files` is
  wrong. Check it with `ls` (2.1).
- `No such file or directory` for `../.venv/bin/python`: you are not in
  `backend`. Do 2.2 again.
- Another error: see section 3.

Next: [2.4](#24-the-real-run).

### 2.4 The real run

**What it does:** runs steps 1 to 7 and writes the report. It changes
nothing outside its run folder.
**Where:** your laptop, in `backend`.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder>
```

**Example (December 17, 2026):**

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17_2
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** it prints what each step prints, and the last lines say
`Ended well`. December's run ended well after it went on from step 2
(section 3.3); a run that ends well the first time ends with the same
lines. Step 7 and the end:

```
=== Step 7 compare: Compare with the current backend/data/api  (2026-12-17 04:35:50)
    ...
    Species with a card: 38,991 -> 39,233
    Links: 5,885 -> 5,873; lost 56 (30 of them now link the name to another key); gained 44
passed in 1 s

Ended well. Report: ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/report.md
Read the report's "To review", then install the new files with:
  cd ~/Desktop/BCBN/BCBN-Dashboard/backend && ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 --install
```

Do not install yet: read the report first (2.5).
**If not:** the last lines say `FAILED at step <N>`, then `Report:` and a
line to go on with. December's first run stopped at step 2 like this:

```
=== Step 2 lunaris_match: Lunaris: match names to species (L11a)  (2026-12-17 04:26:23)
    Hand-checked list: 111 rows, copied to ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/inputs/dataset_species_names_manual.csv
    Rows whose key has no card this month, or whose name is not the card's: 1
    Rows not checked yet (no status or no decided_by): 0
FAILED at step 2 lunaris_match: 1 row(s) of the hand-checked list name a species key with no card this month, or a name that is not the card's: 'lithobates catesbianus' (VJF78: the key has no card this month). match_dataset_species.py would stop on them. Fix each row in pipeline/lunaris/dataset_species_names_manual.csv (in git; the list hand_rows_key_gone.csv in to_review/ gives the cards that may replace each key), then go on from step 2.

Report: ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/report.md
To go on once the cause is fixed:
  cd ~/Desktop/BCBN/BCBN-Dashboard/backend && ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 --from-step 2
You do not need to start over: this runs the step that stopped again, and every step after it.
```

Find the cause in section 3 (December's is 3.3), fix it, then paste the
line the script printed. Its shape:

> `cd ~/Desktop/BCBN/BCBN-Dashboard/backend && ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<links folder> --from-step <N>`
>
> This only shows the shape. Do not type it: copy the real line the script printed.

However you find and fix the cause, go on with the line the script
printed. You do not start over: it runs the step that stopped again, and
every step after it.

Next: [2.5](#25-read-the-report).

### 2.5 Read the report

**What it does:** opens the report in the reader.
**Where:** your laptop.

```
less ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<links folder>/report.md
```

**Example (December 17, 2026):**

```
less ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/report.md
```

**Good result:** the report opens, and its top says:

```
**Result:** ended well.
```

Press the space bar for the next page and `q` to leave.
**If not:** if the top says `failed at step <N>`, see section 3. If `less`
says the file does not exist, list the run folders with
`ls -t ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/`.

Its sections, in order:

- **The top:** the Result line, the GBIF download key and DOI, the
  Catalogue of Life release, and the run folder.
- **Steps:** a table with each step's result, time and key numbers.
- **Site files check:** `All 8 files in MANIFEST.txt are there, with the
  right size and sha256, and the 8 site files are all there.`
- **Compared with the current backend/data/api:** one line per file (same,
  changed, new or missing), then the species and the links. December:

  ```
  - Species with a card: 38,991 now on the site, 39,233 in the new files; 1,747 gone, 1,989 new.
  - Dataset to species links (names linked to a species): 5,885 now on the site, 5,873 in the new files; 56 lost (30 of them because the key moved and the name now links to the new key), 44 gained.
  ```

- **Will the API start?:** `**Yes.**`, with the numbers the website will
  show. December: `/api/meta would give 39,233 species and 40,078,406
  records.`
- **To review:** the lists to look at, each also a CSV file in the run
  folder's `to_review/`.
- **Problems met:** warning lines from the steps, or `None.`
- **Next steps:** the `--install` line.

Remember: step 7 compares with the files installed now in
`backend/data/api`. Run `--install` only after reading "To review"; running
step 7 again after `--install` compares the month with itself and shows 0
lost links.

**What to look at in "To review".**

1. **The truly lost links.** "Lost links whose name now links to no
   species" lists the dataset links that are gone this month: the name in
   the dataset now links to no species at all. Its CSV is
   `to_review/links_lost_no_key_now.csv`, and the report shows the first 20
   as a table, the names that lose the most datasets first. December 2026
   had 56 lost links: 30 of them now link the name to the new key (nothing
   to do), and 26 have no key now. The start of December's table:

   ```
   - Lost links whose name now links to no species: **26**, in to_review/links_lost_no_key_now.csv. ...

     The first 20 of 26:

     | Name as written | Datasets losing it | Old key | Old species name | Why | Catalogue | Dataset |
     |---|---|---|---|---|---|---|
     | cutthroat trout | 4 | 6SN65 | Oncorhynchus clarkii | the name no longer matches it | DataONE | Discovery-IHNV |
     ...
     | Raja rhina | 3 | D52RX | Beringraja rhina | the key has no card this month | DataONE | Forage species in predator diets: synthesis of data from the California Current |
     ...
     | Anas americana | 1 | VN73W | Anas americana | the key has no card this month | Lunaris | Data from: The ecology of avian influenza viruses in wild dabbling ducks (Anas spp.) in Canada |
   ```

   Most of December's 26 are names that became synonyms in Catalogue of
   Life 316691: the species has a new accepted name and key (Raja rhina is
   now Caliraja rhina, V9F7Y; Anas americana is now Mareca americana,
   VJFB9; Puffinus griseus is now Ardenna grisea, D5KCJ), but the dataset
   still writes the old name, so the name no longer matches. The script
   does not match synonyms yet; this is a known gap, in the handover list.
   What you can do: when you find the species's card this month (3.3 shows
   how to search the cards), put the name into the hand-checked list
   `backend/pipeline/lunaris/dataset_species_names_manual.csv` with the new
   key, as in 3.3, with `status` `confirmed` and `decided_by` `hand`. Then
   go on from step 2 with the line the script printed (shape in 2.4), and
   the links come back. Do this before `--install`. It is not needed to
   finish the month: a name left as it is only loses its link until
   someone adds it.
2. **Whether the name check (2.6) is needed.** Look at two lines:
   - In what step 2 printed (and in `logs/02_lunaris_match.log`):
     `Rows not checked yet (no status or no decided_by): 0`.
   - In "To review": `Hand-checked list rows not checked yet (L11b needed): none.`

   Both say 0 or `none` (as in December 2026): skip 2.6. When it is needed,
   step 2 prints a number above 0, and "To review" says:

   ```
   - Hand-checked list rows not checked yet (L11b needed): **1**, in to_review/hand_rows_not_checked.csv. These rows were added since the last name check. Run this script again with --with-name-check "<your name>" (it asks GBIF's API), or settle each row by hand (decided_by hand). Until then they link nothing.
   ```

3. **The other lists.** Glance at them; usually nothing to do.
   - "Names matched last month but not this month" (17 in December):
     often a key that moved.
   - "Dataset links lost" (56 in December): every lost link. When
     `specieskey_now` holds another key, the name still links, to the new
     key. The ones with an empty `specieskey_now` are the list in item 1.
   - "Dataset links gained" (44), "Species that no longer have a card"
     (1,747) and "Species with a new card" (1,989): the same species as in
     Part 1's report, here for the links.

**What it does:** shows one list as it is (the first line is the column
names).
**Where:** your laptop.

```
cat ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<links folder>/to_review/links_lost_no_key_now.csv
```

**Example (December 17, 2026):**

```
cat ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/to_review/links_lost_no_key_now.csv
```

**Good result:** the column names, then one line per lost link:

```
catalogue,title,name_as_written,old_specieskey,old_species_name,why,datasets_lost_for_this_name,dataset_id
DataONE,Discovery-IHNV,cutthroat trout,6SN65,Oncorhynchus clarkii,the name no longer matches it,4,sha256:8c37fe7053d35628856519e19985d3aefe6d7b1809841bee6e358ffad43b5605
...
```

**If not:** "No such file or directory": the list is empty this month (the
report says `none`), or the run folder's name is wrong.

Next: [2.6](#26-only-when-rows-were-added-to-the-name-list-the-name-check)
if the report asks for it; otherwise [2.7](#27-install-the-new-files).

### 2.6 Only when rows were added to the name list: the name check

Skip this unless 2.5 said it is needed. In December 2026 it was not.

The hand-checked name list,
`backend/pipeline/lunaris/dataset_species_names_manual.csv`, links names
the matcher cannot link on its own. A new row links nothing until the name
check (Lunaris step L11b) has looked at it, or until someone settles it by
hand (`decided_by` `hand`). The name check asks GBIF's species API (so you
need the internet) and writes your name as the checker. It works on the
run's copy of the list, never on the list in git.

**What it does:** runs the whole run again, with the name check in step 2,
in a new run folder.
**Where:** your laptop, in `backend`.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder> --with-name-check "<your name>"
```

**Example (December 17, 2026, not needed that month):**

```
../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_2026-12-17_2 --with-name-check "Lucia"
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** `Ended well`, as in 2.4, in a new run folder (a second run
on the same day gets `_2`). The report's "Next steps" then also gives two
`cp` lines that copy the checked list (and the saved GBIF answers) back
into place. Run them, look at the change with `git diff`, and commit the
list with the rest in 2.9.
**If not:** if step 2 fails with `rows refused`, a row of the list is not
written the way the check expects; the message names the row. Fix it in
the list and run again.

TO CONFIRM: the real output of a run with `--with-name-check` (it has not
been run on real data yet).

Next: [2.7](#27-install-the-new-files).

### 2.7 Install the new files

Only when the report says `ended well`, "Will the API start?" says
`**Yes.**`, and you have read "To review" (2.5).

**What it does:** moves the current `backend/data/api` to
`backend/data/api_backup_<today>`, copies the new folder in its place, and
copies the four overview map files into `frontend/public/data/` (the old
ones go into the backup folder too). It refuses if the backup folder for
today already exists, if a check failed, or if `backend/data/api` changed
after step 7.
**Where:** your laptop, in `backend`.

```
../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<links folder> --install
```

**Example (December 17, 2026):** the last line the run printed (2.4) is
this command, with a `cd` in front:

```
../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17 --install
```

**Good result:**

```
=== Step 8 install: Install (only with --install)  (2026-12-17 04:42:41)
    Moved ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api to ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17
    Copied ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/api_candidate to ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api
    Copied bc_hex_r4.csv.gz into ~/Desktop/BCBN/BCBN-Dashboard/frontend/public/data (the old one is in ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17/frontend_public_data)
    ...
passed in 0 s

Ended well. Report: ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/report.md

Installed. What to do next:
  1. Look at the site on this laptop (see monthly-update/2-laptop-dataset-links.md, 2.8). Restart the API so it reads the new files ...
  2. Commit the four overview map files (from the repository's top folder): ...
  3. Deploy (deploy/README.md): ./deploy/deploy.sh --dry-run --with-data, read the plan, then ./deploy/deploy.sh --with-data.

To undo the install, from the repository's top folder:
  mv ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_installed_2026-12-17
  ...
```

The three things to do next are 2.8, 2.9 and Part 3 of this guide. The
undo lines are also in the report and in `UNDO.txt` in the backup folder;
use them only as in 3.6.
**If not:**

- `exists already (an earlier install today?)`: you already installed
  today. Look in `backend/data/api_backup_<today>`. If you are sure it is
  no longer needed, move it away, then run `--install` again.
- `changed after step 7 compared it`: something changed `backend/data/api`
  after the run. The message gives a line that runs step 7 again; paste
  it, read "To review" again, then `--install` again.
- `the API's start-up checks did not pass`: do not install; see 3.4.

Next: [2.8](#28-look-at-the-site-on-your-laptop).

### 2.8 Look at the site on your laptop

The website on your laptop reads the newly installed files. More on
running it: "[Running the website locally](../README.md#running-the-website-locally)"
in the main README.

**What it does:** starts the website's API with the new files. If it is
already running in a terminal, stop it there first with Ctrl+C: it reads
the data files only when it starts.
**Where:** your laptop, terminal 1, in `backend`.

```
../.venv/bin/python -m uvicorn api.main:app --reload --port 8000
```

**Good result:** a line `Application startup complete.`; the terminal stays
busy while the API runs.
**If not:** if it stops with a list of problems with the data files, undo
the install (3.6) and ask for help.

**What it does:** asks the API for its totals.
**Where:** your laptop, a second terminal (or open the address in a
browser).

```
curl -s http://127.0.0.1:8000/api/meta
```

**Good result** (the start, December 17, 2026):

```
{"species_count":39233,"record_count":40078406,...
```

Both numbers must be the same as in this part's report ("Will the API
start?") and in Part 1's report ("Species with a card" under "Compared
with the previous run", and the records kept by step 4).
**If not:** "Connection refused": the API is not running (the command
above). Other numbers: the install did not put this month's files in
place; read the install's lines again (2.7).

**What it does:** starts the map on your laptop. You do not need
`npm run build` to look; the deploy builds the site by itself (Part 3).
**Where:** your laptop, a third terminal.

```
cd ~/Desktop/BCBN/BCBN-Dashboard/frontend
npm run dev
```

**Good result:** a `Local:` line with the address `http://localhost:5173/`.
**If not:** if it says some packages are missing, run `npm ci` in
`frontend` once, then `npm run dev` again.

Then open `http://localhost:5173/?view=map` and check:

| What to check | How | December 2026 |
|---|---|---|
| A species from the report's lists | Search for a species named in "To review" or in 3.3, and open its card. | American bullfrog: the card is Aquarana catesbeiana (Shaw, 1802), 2,909 records, BCSEE Exotic, and says "2 BC research datasets from Lunaris and DataONE mention this species". |
| A common species' latest year | Open a common species' card and look at the latest full year. | Cooper's Hawk, 2025: 11,449 records; eBird is the biggest source. |
| The BCSEE date on a card | On a card with federal statuses, read the line under them. | "Federal statuses as recorded in BCSEE (export of October 29, 2026)". |
| The map | Look at the overview map, zoom in, click a hexagon. | The hexagons show and the panel opens. |

When you are done, stop `npm run dev` and the API with Ctrl+C in their
terminals.

Next: [2.9](#29-commit-what-this-month-changed).

### 2.9 Commit what this month changed

The four overview map files are in git, so they go in a commit. So does the
hand-checked name list, if you changed it in 3.3 or 2.5. In December 2026
that was one row: the bullfrog.

**What it does:** lists every file that changed, short form.
**Where:** your laptop, in the repository's top folder.

```
cd ~/Desktop/BCBN/BCBN-Dashboard
git status --short
```

**Good result:** the four map files, and the name list if you changed it,
each with `M` in front:

```
 M backend/pipeline/lunaris/dataset_species_names_manual.csv
 M frontend/public/data/bc_hex_r4.csv.gz
 M frontend/public/data/bc_hex_r5.csv.gz
 M frontend/public/data/bc_hex_r6.csv.gz
 M frontend/public/data/bc_hex_r7.csv.gz
```

(In December the name list was committed on its own before the run went
on, so on the day only the four map files showed here.)
**If not:** if other files show, someone changed them by hand: do not add
them; ask. If the map files do not show, they did not change this month
(possible but rare); skip their commit.

**What it does:** commits the name list, only if it changed.
**Where:** your laptop, in the top folder.

```
git add backend/pipeline/lunaris/dataset_species_names_manual.csv
git commit -m "Name list: <what changed> in COL <release>"
```

**Example (December 17, 2026):**

```
git add backend/pipeline/lunaris/dataset_species_names_manual.csv
git commit -m "Name list: American bullfrog moved to Aquarana catesbeiana (LN27W) in COL 316691"
```

**Good result:** `1 file changed, 1 insertion(+), 1 deletion(-)` for one
row.
**If not:** many more lines changed: see the line endings in 3.3.

**What it does:** commits the four overview map files.
**Where:** your laptop, in the top folder.

```
git add frontend/public/data/bc_hex_r4.csv.gz frontend/public/data/bc_hex_r5.csv.gz frontend/public/data/bc_hex_r6.csv.gz frontend/public/data/bc_hex_r7.csv.gz
git commit -m "Overview map files from the <month> GBIF download (<download key>)"
```

**Example (December 17, 2026):**

```
git add frontend/public/data/bc_hex_r4.csv.gz frontend/public/data/bc_hex_r5.csv.gz frontend/public/data/bc_hex_r6.csv.gz frontend/public/data/bc_hex_r7.csv.gz
git commit -m "Overview map files from the December 2026 GBIF download (0006179-261214114630708)"
```

**Good result:** `4 files changed, 0 insertions(+), 0 deletions(-)` (they
are binary files).
**If not:** "nothing to commit": they are already committed, or did not
change.

**What it does:** sends the commits to GitHub.
**Where:** your laptop, in the top folder.

```
git push
```

**Good result:** the last line ends in `main -> main`.
**If not:** if it is refused because GitHub has newer commits, run
`git pull`, then `git push` again.

Next: [2.10](#210-next-deploy).

### 2.10 Next: deploy

If everything above went well, go to [Part 3](3-deploy.md) now.

## 3. When it stops or something is wrong

**In short:** read why it stopped (the last lines it printed, or the top of
the report), fix the cause with the subsection below or any other way, then
paste the line the script printed. However you find and fix the cause, go
on with the line the script printed. You do not start over: it runs the
step that stopped again, and every step after it. When it ends well, go on
from 2.5 as if the first run had ended well.

| Where it stops | What it means | What to do |
|---|---|---|
| Step 1 | The site files are not complete or were damaged on the way. | 3.1 |
| Step 2 | A hand-checked row names a key with no card this month. December 2026: 'lithobates catesbianus' (VJF78). | 3.3 |
| Steps 2 to 5, with another error | A step's script stopped. | 3.5 |
| Step 6 | The API would not start on the new files. | 3.4 |
| `--install` refuses | See the "If not" of 2.7. | 2.7 |
| The site looks wrong after `--install` | The new files have a problem the checks did not catch. | 3.6 |

### 3.1 Step 1: the site files are not complete

The report lists each file that is missing, has another size, or has
another checksum than in `MANIFEST.txt`. The copy was damaged on the way.
Copy the folder again
([Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop),
steps 3 to 6), then start a new run (2.4).

Next: [2.4](#24-the-real-run).

### 3.2 How the run folder and the line to paste fit together

The line the script printed holds the run folder (`--run-dir`) and the step
to go on from (`--from-step`). The run remembers its own site files, so do
not give `--site-files` with it. Every step before `<N>` must have its
`.done` file in the run folder's `steps/`; if one is missing, the script
says which and where to start instead.

Next: back to the subsection you came from.

### 3.3 Step 2: a hand-checked row names a key with no card

A confirmed row of `backend/pipeline/lunaris/dataset_species_names_manual.csv`
names a species key that has no card this month (the key moved), or a name
that is no longer the card's. The run stops at step 2 (2.4 shows
December's last lines) and lists each such row in
`to_review/hand_rows_key_gone.csv`.

**What it does:** shows that list.
**Where:** your laptop.

```
cat ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<links folder>/to_review/hand_rows_key_gone.csv
```

**Example (December 17, 2026):**

```
cat ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/2026-12-17/to_review/hand_rows_key_gone.csv
```

**Good result:**

```
name_as_written,status,old_specieskey,species_name,problem,cards_that_may_replace_it
lithobates catesbianus,confirmed,VJF78,Lithobates catesbeianus,the key has no card this month,"LN27W Aquarana catesbeiana (name differs, check by hand)"
```

**If not:** "No such file or directory": the run did not stop at step 2 for
this reason; read the report's top again.

**How to read the last column, `cards_that_may_replace_it`.** It lists
this month's cards that may be the same species, as `key name`, separated
by `;`:

- first, cards with exactly the row's species name, and cards that took the
  old key in a merge;
- then cards whose species epithet (the second word) is the old one's, but
  whose genus or Latin ending differs (`-us`, `-a`, `-um` and the like),
  marked `(name differs, check by hand)`. A card with another genus is
  listed only if it is in the same family as the old key last month.
  At most 10 of these are listed, then `and <N> more with this epithet`.

A card marked "name differs, check by hand" is only a lead: check on the
card (or on gbif.org) that it is the same species before you use it. In
December the bullfrog moved from Lithobates to Aquarana, and its epithet
changed its ending with the genus: catesbeianus became catesbeiana.

**When the column is empty**, search this month's cards by the species
epithet yourself.

**What it does:** lists this month's cards whose name has a word starting
with the epithet you give, biggest first.
**Where:** your laptop, in `backend`.

```
../.venv/bin/python -c "import duckdb; duckdb.sql(\"SELECT specieskey, col_name, record_count FROM '$HOME/bcbn_site_files/site_files_<run folder>/species_card_gbif.parquet' WHERE col_name ILIKE '% <epithet start>%' ORDER BY record_count DESC\").show()"
```

Write only the start of the epithet, before its ending (`catesbei`, not
`catesbeianus`), so every ending is found.
**Example (December 17, 2026):**

```
../.venv/bin/python -c "import duckdb; duckdb.sql(\"SELECT specieskey, col_name, record_count FROM '$HOME/bcbn_site_files/site_files_2026-12-17_2/species_card_gbif.parquet' WHERE col_name ILIKE '% catesbei%' ORDER BY record_count DESC\").show()"
```

The `_2` is there only because the December run was started twice that
day; in a normal month the name is the date alone, like `2027-01-15`.

**Good result:** a small table:

```
┌────────────┬──────────────────────┬──────────────┐
│ specieskey │       col_name       │ record_count │
│  varchar   │       varchar        │    int64     │
├────────────┼──────────────────────┼──────────────┤
│ LN27W      │ Aquarana catesbeiana │         2909 │
└────────────┴──────────────────────┴──────────────┘
```

**If not:** an empty table: no card has that epithet this month. Then set
the row's `status` to `deferred` and tell someone who knows the code.

**What it does:** opens the name list to edit (on a Mac; elsewhere use VS
Code's File > Open).
**Where:** your laptop, in the top folder of the repository.

```
cd ~/Desktop/BCBN/BCBN-Dashboard
open -a "Visual Studio Code" backend/pipeline/lunaris/dataset_species_names_manual.csv
```

**Good result:** the list opens in VS Code. Find the row by its
`name_as_written`, write the new key in `specieskey` and the card's name in
`species_name`. December 2026, the row before and after:

```
lithobates catesbianus,VJF78,Lithobates catesbeianus,Spelling: ...
lithobates catesbianus,LN27W,Aquarana catesbeiana,Spelling: ...
```

December's row also got a note at the end of its `evidence` ("2026-12-17:
key VJF78 gone in Catalogue of Life 316691, the species is now Aquarana
catesbeiana (LN27W)") and the new date in `checked_date`. Save the file.
**If not:** if VS Code does not open, open the file with File > Open.

**What it does:** checks that only the rows you meant changed.
**Where:** your laptop, in the top folder.

```
git diff --stat
```

**Good result:** `1 file changed, 1 insertion(+), 1 deletion(-)` for one
row. To see the change itself, `git diff` (it opens in the reader; `q` to
leave).
**If not:** if every line changed (in December a first edit, made by a
script, rewrote all 112 lines with Windows line endings), put the line
endings back:

```
perl -pi -e 's/\r\n/\n/' backend/pipeline/lunaris/dataset_species_names_manual.csv
```

then run `git diff --stat` again.

Do not commit yet: 2.9 does it, with the map files. Then paste the line the
script printed, which goes on from step 2. Its shape:

> `cd ~/Desktop/BCBN/BCBN-Dashboard/backend && ../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<links folder> --from-step 2`
>
> This only shows the shape. Do not type it: copy the real line the script printed.

However you find and fix the cause, go on with the line the script
printed. You do not start over: it runs the step that stopped again, and
every step after it. In December step 2 then printed
`Rows whose key has no card this month, or whose name is not the card's: 0`,
and the run ended well (2.4).

Next: [2.4](#24-the-real-run), the last lines.

### 3.4 Step 6: the API would not start

"Will the API start?" says `**No.**` and lists each failed check. Step 7
still runs, so the comparison and the lists are there. The usual one is
`these species keys have dataset links but no card`: a link points at a
key that moved. Look for those keys in `to_review/links_lost.csv` (the
rows where `specieskey_now` is the same key as `old_specieskey`). This
should not happen, because step 2 checks the hand-checked keys first, so
ask someone who knows the code. Do not install.

Next: once it is fixed, paste the line the script printed, then
[2.5](#25-read-the-report).

### 3.5 Steps 2 to 5: a script stops with an error

The report shows the last lines of the step's log (all of it is in the run
folder's `logs/`). Errors that start with `ERROR:` or `STOPPED:` say what
is wrong in plain words. If you cannot fix it, send the report to someone
who knows the code. However you find and fix the cause, go on with the line
the script printed. You do not start over: it runs the step that stopped
again, and every step after it.

Next: [2.4](#24-the-real-run), the last lines.

### 3.6 Undo the install

Only when 2.8 shows a problem with the new files. This undoes the laptop
only: it puts back the folder and map files that `--install` replaced. The
live site has its own undo, in
[Part 3](3-deploy.md#27-undo-a-deploy-only-if-needed).

**What it does:** puts back the old `backend/data/api` and the old map
files. The new folder is kept as `backend/data/api_installed_<date>`.
**Where:** your laptop, in the repository's top folder. Use the lines the
install printed (also in the report, and in
`backend/data/api_backup_<date>/UNDO.txt`).

**Example (December 17, 2026)** (not run in December; these are the lines
that install printed):

```
cd ~/Desktop/BCBN/BCBN-Dashboard
mv ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_installed_2026-12-17
cp ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17/frontend_public_data/bc_hex_r*.csv.gz ~/Desktop/BCBN/BCBN-Dashboard/frontend/public/data/
rm -r ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17/frontend_public_data ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17/UNDO.txt
mv ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17 ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api
```

**Good result:** no output. `git status --short frontend/public/data` lists
nothing (if you had not committed the map files yet).
**If not:** if a `mv` says `No such file or directory`, a folder name is
wrong; check it with `ls ~/Desktop/BCBN/BCBN-Dashboard/backend/data`.

**Keep the backup folder for a while.** Whether you undo or not, keep
`backend/data/api_backup_<date>` until the live site has run fine for some
days after Part 3. Then delete it.

**What it does:** deletes the backup folder of an install.
**Where:** your laptop.

```
rm -r ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_<date>
```

**Example (December 17, 2026):**

```
rm -r ~/Desktop/BCBN/BCBN-Dashboard/backend/data/api_backup_2026-12-17
```

**Good result:** no output.
**If not:** "No such file or directory": check the name with
`ls ~/Desktop/BCBN/BCBN-Dashboard/backend/data`. Never delete
`backend/data/api` itself.

Next: after an undo, find the cause (3.4, 3.5 or ask), then start again at
[2.4](#24-the-real-run).

## 4. Not settled yet (TO CONFIRM)

- The real output of a run with `--with-name-check` (2.6).
- Part 2 has only run on a Mac. On Windows with WSL, the folders, the
  `.venv` path and the copy of the site files are not tested yet
  ("Your copy of the repository" in How to read the commands).

Next: [Part 3, deploy](3-deploy.md).
