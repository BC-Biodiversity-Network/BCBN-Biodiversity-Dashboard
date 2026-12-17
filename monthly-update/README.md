# The monthly update

The website's data is updated once a month, in three parts, in this order.
A new harvest of the datasets is not monthly: see
[datasets-refresh/](../datasets-refresh/README.md).
Who this guide is for, how to read its commands, and what "TO CONFIRM:"
means, is at the [top of Part 1](1-lab-server-gbif-bcsee.md).

## The order of the steps

Each part has the same two paths: the normal one, and the one after a stop.

| | The normal path | The path after a stop |
|---|---|---|
| 1 | Part 1 on the lab server: run `monthly_gbif_bcsee.py`, read its report, copy its site files to your laptop. | Read why it stopped (the last lines, or the top of the report). |
| 2 | Part 2 on your laptop: run `monthly_dataset_links.py`, read its report, install, look at the site, commit. | Fix the cause, by that part's section on stops, or any other way. |
| 3 | Part 3 on your laptop: deploy, then check the live site. | Parts 1 and 2: paste the line the script printed. Part 3: run the same deploy command again. |
| 4 | Done until next month. | Follow the new log or the new last lines. |
| 5 | | When it ends well, go on as if the first run had ended well. It can stop again: then start again at 1. |

```mermaid
flowchart LR
  P1["Part 1: lab server"] --> P2["Part 2: laptop"] --> P3["Part 3: deploy"] --> D["Done"]
  P1 -->|stops| S1["Read why, fix, paste the printed line"] --> P1
  P2 -->|stops| S2["Read why, fix, paste the printed line"] --> P2
  P3 -->|stops| S3["Read why, fix, run the deploy again"] --> P3
```

**Don't deploy after Part 1: Part 2 must rebuild the dataset links first,
or the API refuses to start.**

| Part | What | Where it runs | How long (December 2026) |
|---|---|---|---|
| [1. GBIF and BC status data](1-lab-server-gbif-bcsee.md) | `backend/pipeline/monthly_gbif_bcsee.py` builds the species maps, cards and BC statuses; then you copy its site files to your laptop. | The lab server mank03 (you type on your laptop; the copy goes through files.zoology) | GBIF took about an hour to prepare the download and about 30 minutes to send it; then 45 minutes in the steps. |
| [2. Dataset links](2-laptop-dataset-links.md) | `backend/pipeline/monthly_dataset_links.py` rebuilds the dataset links against the new species cards, then installs the new files. | Your laptop (a Mac, or Windows with WSL) | Under a minute per run; reading the report and looking at the site take longer. |
| [3. Deploy](3-deploy.md) | `deploy/deploy.sh` sends the new files to the website. | Your laptop, to the website's server | About 6 minutes, mostly the tests. |

The examples in this guide are from the update of December 17, 2026. Its
Part 1 run folder is `2026-12-17_2`. The `_2` is there only because the
December run was started twice that day; in a normal month the name is the
date alone, like `2027-01-15`.

## A normal month, in short

Only the main commands. Each step links to its section, which says what a
good result looks like and what to do if not.

Part 1, on the lab server:

1. Log in to mank03: three `ssh` lines, through files.zoology and flex
   ([Part 1, 2.1](1-lab-server-gbif-bcsee.md#21-log-in-to-mank03)).
2. Turn on the environment and get the newest code:
   `eval "$(conda shell.bash hook)"`, `conda activate bcbn`,
   `cd ~/bcbn/BCBN-Biodiversity-Dashboard/backend`, `git pull`
   ([Part 1, 3.1](1-lab-server-gbif-bcsee.md#31-get-ready)).
3. Dry run: `python pipeline/monthly_gbif_bcsee.py --dry-run`
   ([Part 1, 3.2](1-lab-server-gbif-bcsee.md#32-look-at-the-plan-first-dry-run)).
4. Real run, in the background:
   `nohup python -u pipeline/monthly_gbif_bcsee.py > ~/bcbn/logs/monthly_$(date +%F).log 2>&1 &`
   ([Part 1, 3.4](1-lab-server-gbif-bcsee.md#34-start-the-real-run)).
5. Check on it: `tail -f ~/bcbn/logs/monthly_$(date +%F).log`
   ([Part 1, 3.5](1-lab-server-gbif-bcsee.md#35-check-on-it)). If it stops,
   paste the line its report gives, then follow the new log
   ([Part 1, 3.6](1-lab-server-gbif-bcsee.md#36-when-it-stops)).
6. Read the report: `less ~/bcbn/data/monthly/<run folder>/report.md`
   ([Part 1, 3.7](1-lab-server-gbif-bcsee.md#37-when-it-ends)).
7. Copy the site files to your laptop in two `scp` hops, and check them
   against `MANIFEST.txt`
   ([Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop)).
   Do not deploy yet.

Part 2, on your laptop, in your copy of the repository's `backend` folder
(on the Mac of December 2026, `~/Desktop/BCBN/BCBN-Dashboard/backend`):

8. Get the newest code: `git pull`
   ([Part 2, 2.2](2-laptop-dataset-links.md#22-go-to-the-code-and-update-it)).
9. Dry run:
   `../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder> --dry-run`
   ([Part 2, 2.3](2-laptop-dataset-links.md#23-look-at-the-plan-first-dry-run)).
10. Real run: the same line without `--dry-run`
    ([Part 2, 2.4](2-laptop-dataset-links.md#24-the-real-run)). If it
    stops, fix the cause and paste the line it printed
    ([Part 2, 3](2-laptop-dataset-links.md#3-when-it-stops-or-something-is-wrong)).
11. Read the report, above all "To review":
    `less ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<links folder>/report.md`
    ([Part 2, 2.5](2-laptop-dataset-links.md#25-read-the-report)). Only if it
    asks: the name check
    ([Part 2, 2.6](2-laptop-dataset-links.md#26-only-when-rows-were-added-to-the-name-list-the-name-check)).
12. Install:
    `../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<links folder> --install`
    ([Part 2, 2.7](2-laptop-dataset-links.md#27-install-the-new-files)).
13. Look at the site on your laptop: the API with `uvicorn`, `/api/meta`,
    then `npm run dev`
    ([Part 2, 2.8](2-laptop-dataset-links.md#28-look-at-the-site-on-your-laptop)).
14. Commit and push the four `bc_hex_r*.csv.gz` files, and the name list if
    you changed it
    ([Part 2, 2.9](2-laptop-dataset-links.md#29-commit-what-this-month-changed)).

Part 3, on your laptop, in the repository's top folder:

15. Deploy dry run: `./deploy/deploy.sh --dry-run --with-data`, and read
    the plan (the list of commits opens in a reader: `q` to leave it)
    ([Part 3, 2.1](3-deploy.md#21-look-at-the-plan-dry-run) and
    [2.2](3-deploy.md#22-read-the-plan)).
16. Deploy: `./deploy/deploy.sh --with-data`, then type `yes`
    ([Part 3, 2.3](3-deploy.md#23-the-real-deploy) to
    [2.5](3-deploy.md#25-the-tests)).
17. Check the live site in a private browser window
    ([Part 3, 2.6](3-deploy.md#26-the-end-of-a-deploy-and-the-browser-check)).

## Where to find the rest

- First time only (logging in, the Python environment, the code, the
  GBIF login): [Part 1, section 2](1-lab-server-gbif-bcsee.md#2-first-time-only).
  Setting up a laptop to deploy:
  "[First time on a new computer](../deploy/README.md#first-time-on-a-new-computer)"
  in deploy/README.md.
- When something goes wrong: Part 1's
  [When it stops](1-lab-server-gbif-bcsee.md#36-when-it-stops) and
  [Troubleshooting](1-lab-server-gbif-bcsee.md#4-troubleshooting); Part 2's
  [When it stops or something is wrong](2-laptop-dataset-links.md#3-when-it-stops-or-something-is-wrong);
  Part 3's [When the deploy stops or fails](3-deploy.md#3-when-the-deploy-stops-or-fails).
- Undoing: the laptop's install,
  [Part 2, 3.6](2-laptop-dataset-links.md#36-undo-the-install); the live
  site, [Part 3, 2.7](3-deploy.md#27-undo-a-deploy-only-if-needed).
- What is not settled yet (TO CONFIRM): the lists at the end of
  [Part 1](1-lab-server-gbif-bcsee.md#5-not-settled-yet-to-confirm),
  [Part 2](2-laptop-dataset-links.md#4-not-settled-yet-to-confirm) and
  [Part 3](3-deploy.md#4-not-settled-yet-to-confirm).
- Lists to go through by hand when there is time, none urgent:
  [review-later/](../review-later/README.md).
