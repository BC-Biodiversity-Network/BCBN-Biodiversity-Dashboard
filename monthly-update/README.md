# The monthly update

The website's data is updated once a month, in three parts, in this order.
Who this guide is for, and what "TO CONFIRM:" means, is at the
[top of Part 1](1-lab-server-gbif-bcsee.md).

| Part | What | Where it runs | Roughly how long |
|---|---|---|---|
| [1. GBIF and BC status data](1-lab-server-gbif-bcsee.md) | `backend/pipeline/monthly_gbif_bcsee.py` builds the species maps, cards and BC statuses; then you copy its site files to your laptop. | The lab server mank03 (you type on your laptop; the copy goes through files.zoology) | About 2 hours in December 2026: GBIF took about 55 minutes to prepare the download and about 30 minutes to send it; the 14 steps then took 45 minutes. |
| [2. Dataset links](2-laptop-dataset-links.md) | `backend/pipeline/monthly_dataset_links.py` rebuilds the dataset links against the new species cards, then installs the new files. | Your laptop | The script takes under a minute; reading the report and looking at the site take longer. |
| [3. Deploy](3-deploy.md) | `deploy/deploy.sh` sends the new files to the website. | Your laptop, to the website's server | Not in the guide yet. |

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
   paste the line its report gives
   ([Part 1, 3.6](1-lab-server-gbif-bcsee.md#36-when-it-stops)).
6. Read the report: `less ~/bcbn/data/monthly/<run folder>/report.md`
   ([Part 1, 3.7](1-lab-server-gbif-bcsee.md#37-when-it-ends)).
7. Copy the site files to your laptop in two `scp` hops, and check them
   against `MANIFEST.txt`
   ([Part 1, 3.8](1-lab-server-gbif-bcsee.md#38-copy-the-site-files-to-your-laptop)).

Part 2, on your laptop, from `~/Desktop/BCBN/BCBN-Dashboard/backend`:

8. Get the newest code: `git pull`
   ([Part 2, 2.2](2-laptop-dataset-links.md#22-go-to-the-code-and-update-it)).
9. Dry run:
   `../.venv/bin/python pipeline/monthly_dataset_links.py --site-files ~/bcbn_site_files/site_files_<run folder> --dry-run`
   ([Part 2, 2.3](2-laptop-dataset-links.md#23-look-at-the-plan-first-dry-run)).
10. Real run: the same line without `--dry-run`
    ([Part 2, 2.4](2-laptop-dataset-links.md#24-the-real-run)).
11. Read the report, `backend/data/monthly_links/<date>/report.md`
    ([Part 2, 2.5](2-laptop-dataset-links.md#25-read-the-report)).
12. Install:
    `../.venv/bin/python pipeline/monthly_dataset_links.py --run-dir ~/Desktop/BCBN/BCBN-Dashboard/backend/data/monthly_links/<date> --install`
    ([Part 2, 2.7](2-laptop-dataset-links.md#27-install-the-new-files)).
13. Look at the site on your laptop: the API with `uvicorn`, then
    `npm run build` and `npm run dev`
    ([Part 2, 2.8](2-laptop-dataset-links.md#28-look-at-the-site-on-your-laptop)).
14. Commit and push the four `bc_hex_r*.csv.gz` files
    ([Part 2, 2.9](2-laptop-dataset-links.md#29-commit-the-four-overview-map-files)).

Part 3, on your laptop, from `~/Desktop/BCBN/BCBN-Dashboard`:

15. Deploy dry run: `./deploy/deploy.sh --dry-run --with-data`
    ([Part 3, 1.1](3-deploy.md#11-look-at-the-plan-dry-run)).
16. Deploy: `./deploy/deploy.sh --with-data`
    ([Part 3, 1.2](3-deploy.md#12-deploy)).

## Where to find the rest

- First time only (logging in, the Python environment, the code, the
  GBIF login): [Part 1, section 2](1-lab-server-gbif-bcsee.md#2-first-time-only).
- When something goes wrong: Part 1's
  [Troubleshooting](1-lab-server-gbif-bcsee.md#4-troubleshooting) and
  [When it stops](1-lab-server-gbif-bcsee.md#36-when-it-stops); Part 2's
  [When it stops](2-laptop-dataset-links.md#3-when-it-stops); for the
  deploy, "How to roll back" in [deploy/README.md](../deploy/README.md).
- What is not settled yet (TO CONFIRM): the lists at the end of
  [Part 1](1-lab-server-gbif-bcsee.md#5-not-settled-yet-to-confirm) and
  [Part 2](2-laptop-dataset-links.md#4-not-settled-yet-to-confirm) (Part 2's
  list also holds Part 3's one open point).
- Undoing an install: [Part 2, 2.10](2-laptop-dataset-links.md#210-undo-the-install-only-if-needed).
