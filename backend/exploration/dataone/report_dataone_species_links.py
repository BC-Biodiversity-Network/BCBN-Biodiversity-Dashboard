"""
Status: one-off check from 2026-11-30; not part of any update; kept for the record.
Could still be useful: checking the DataONE species links after step D10.

report_dataone_species_links.py (read only, 2026-11-30)

A report on the species links of the DataONE export, for Lucia's hand
check, before the API reads them.

The links were made with the Lunaris code, unchanged, given the DataONE
files as arguments. The two commands are kept in
pipeline/dataone/README.md (step D10); as run on 2026-11-30, from
backend/:
    ../.venv/bin/python pipeline/lunaris/match_dataset_species.py \
        --datasets data/dataone/export/dataone_datasets.parquet \
        --out data/dataone/export/dataone_dataset_species_matches.parquet \
        --report-dir <a folder without sample30.csv>
    ../.venv/bin/python pipeline/lunaris/export_dataset_species_links.py \
        --matches data/dataone/export/dataone_dataset_species_matches.parquet \
        --datasets data/dataone/export/dataone_datasets.parquet \
        --out data/dataone/export/dataone_dataset_species_links.parquet

What this script reads (nothing is changed, and no request is sent):
  the DataONE links and match table above, the DataONE export (title,
  front end group, link), the Lunaris links the site uses
  (data/api/dataset_species_links.parquet) and the species cards
  (data/api/species_card_gbif.parquet).

What it prints, by front end group (bc_data, pending) and in all:
  - datasets with at least one species link, and the links (one per
    dataset and organism name that links to a species; two names of one
    dataset for the same species, such as "Sitka spruce" and "Picea
    sitchensis", are two links, so distinct dataset-species pairs are
    counted too);
  - distinct species linked, and how many of them no Lunaris dataset links
    to today;
  - the names that matched more than one species (ambiguous), and the
    30 names that matched none (unmatched or a group word such as "fish"),
    by the number of datasets that give them.

What it writes, to ~/Desktop/BCBN/Results/dataone_species_links_2026-11-30/
(UTF-8 with a BOM, so Excel shows accents; it stops rather than write over
a file):
  sample30_links.csv        30 links drawn at random with SEED
  new_species_links.csv     every link whose species no Lunaris dataset
                            links to
Both have the same columns (LINK_COLUMNS). Every species card on the site
is one species (a GBIF species key), so species_rank is always "species";
matched_name is the site name the organism matched, which can be a common
name or a BCSEE label of that species.

Run, from backend/:
    ../.venv/bin/python exploration/dataone/report_dataone_species_links.py
"""

import os
import sys
from urllib.parse import quote

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
EXPORT = os.path.join(BACKEND, "data", "dataone", "export")
DATASETS = os.path.join(EXPORT, "dataone_datasets.parquet")
MATCHES = os.path.join(EXPORT, "dataone_dataset_species_matches.parquet")
LINKS = os.path.join(EXPORT, "dataone_dataset_species_links.parquet")
LUNARIS_LINKS = os.path.join(BACKEND, "data", "api", "dataset_species_links.parquet")
SPECIES = os.path.join(BACKEND, "data", "api", "species_card_gbif.parquet")
OUT = os.path.expanduser("~/Desktop/BCBN/Results/dataone_species_links_2026-11-30")

# The site's address on Lucia's computer; a species card opens at ?species=<key> (frontend/src/route.js).
SITE = "http://localhost:5173/"
SEED = 20261130
SAMPLE = 30
TOP_UNMATCHED = 30
GROUPS = ["bc_data", "pending"]
# Statuses of a name that links to nothing (see match_dataset_species.py).
NOT_MATCHED = ["unmatched", "group_word"]
LINK_COLUMNS = ["frontend_group", "dataset_title", "organism_entry", "name_as_written", "match_status",
                "matched_name", "matched_field", "species_name", "species_rank", "english_name", "specieskey",
                "species_on_site", "dataset_id", "dataset_link"]

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 60)
pd.set_option("display.max_rows", 200)


def species_link(key):
    """Return the address of a species' card on the site: the species map with ?species=<key>."""
    return SITE + "?species=" + quote(key, safe="")


def read_links():
    """
    Return (links, datasets): every row of the DataONE links table (one per
    dataset and organism name, linked or not) with the organism entry the
    name came from and the name written the search way (both from the match
    table), and the dataset's title, group and link; and the DataONE
    datasets by id.
    """
    links = pd.read_parquet(LINKS)
    matches = pd.read_parquet(MATCHES, columns=["dataset_id", "name", "entry", "name_norm"])
    # The match table and the links table hold the same rows in the same order (one per dataset and name).
    if list(zip(matches["dataset_id"], matches["name"])) != list(zip(links["dataset_id"], links["name_as_written"])):
        sys.exit("STOPPED: the match table and the links table do not hold the same names; rerun both")
    links["organism_entry"] = matches["entry"].values
    links["name_norm"] = matches["name_norm"].values    # the name written the search way, as the matcher compares it
    datasets = pd.read_parquet(DATASETS, columns=["id", "title", "frontend_group", "link"]).set_index("id")
    links["dataset_title"] = links["dataset_id"].map(datasets["title"])
    links["frontend_group"] = links["dataset_id"].map(datasets["frontend_group"])
    links["dataset_link"] = links["dataset_id"].map(datasets["link"])
    return links, datasets


def add_species(linked, english):
    """Return the linked rows with the species' card name, rank, English name and site address added."""
    cards = pd.read_parquet(SPECIES, columns=["specieskey", "col_name"]).set_index("specieskey")["col_name"]
    out = linked.copy()
    out["species_name"] = out["specieskey"].map(cards)
    out["species_rank"] = "species"
    out["english_name"] = out["specieskey"].map(english)
    out["species_on_site"] = out["specieskey"].map(species_link)
    return out


def english_names(links):
    """Return {specieskey: an English name it was matched by} from the links matched by a common name (for reading only)."""
    common = links[links["matched_field"] == "english_name"]
    return common.drop_duplicates("specieskey").set_index("specieskey")["matched_name"].to_dict()


def counts(linked, datasets, lunaris_keys):
    """Return the counts table: per front end group and in all, datasets linked, links, pairs, species, species new to the site's links."""
    rows = []
    for group in GROUPS + ["all"]:
        part = linked if group == "all" else linked[linked["frontend_group"] == group]
        total = len(datasets) if group == "all" else int((datasets["frontend_group"] == group).sum())
        species = set(part["specieskey"])
        rows.append({"group": group, "datasets": total,
                     "datasets_with_a_link": part["dataset_id"].nunique(),
                     "links": len(part),
                     "dataset_species_pairs": len(part.drop_duplicates(["dataset_id", "specieskey"])),
                     "distinct_species": len(species),
                     "species_no_lunaris_link": len(species - lunaris_keys)})
    return pd.DataFrame(rows)


def name_table(links, statuses):
    """Return the names (written the search way) with a given status, by how many datasets give them, split by front end group."""
    part = links[links["match_status"].isin(statuses)]
    table = part.groupby(["name_norm", "frontend_group"])["dataset_id"].nunique().unstack(fill_value=0)
    table = table.reindex(columns=GROUPS, fill_value=0)
    table["all"] = table.sum(axis=1)
    table["status"] = part.groupby("name_norm")["match_status"].agg(lambda s: "+".join(sorted(set(s))))
    return table.sort_values(["all", "bc_data"], ascending=False)


def write_csv(frame, name):
    """Write a table to the Results folder as UTF-8 with a BOM; stop if the file is already there."""
    path = os.path.join(OUT, name)
    if os.path.exists(path):
        sys.exit(f"STOPPED: {path} is already there")
    frame.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def main():
    """Read the links, print the counts and name lists, and write the two CSVs for the hand check."""
    links, datasets = read_links()
    linked = add_species(links[links["specieskey"].notna()], english_names(links))
    lunaris_keys = set(pd.read_parquet(LUNARIS_LINKS, columns=["specieskey"])["specieskey"].dropna())

    print("1. LINKS BY FRONT END GROUP")
    print(counts(linked, datasets, lunaris_keys).to_string(index=False))
    print("\n   links by match status:", linked["match_status"].value_counts().to_dict())

    ambiguous = links[links["match_status"] == "ambiguous"]
    print(f"\n2. NAMES THAT MATCHED MORE THAN ONE SPECIES: {ambiguous['name_as_written'].nunique()}")
    print(name_table(links, ["ambiguous"]).to_string())

    none = name_table(links, NOT_MATCHED)
    print(f"\n3. NAMES THAT MATCHED NO SPECIES: {len(none):,} distinct names "
          f"({int(links['match_status'].isin(NOT_MATCHED).sum()):,} rows); the {TOP_UNMATCHED} given by most datasets:")
    print(none.head(TOP_UNMATCHED).to_string())

    os.makedirs(OUT, exist_ok=True)
    sample = linked.sample(n=min(SAMPLE, len(linked)), random_state=SEED)
    path = write_csv(sample[LINK_COLUMNS], "sample30_links.csv")
    print(f"\n4. {len(sample)} links drawn with seed {SEED} -> {path}")
    print(sample[["frontend_group", "dataset_title", "organism_entry", "species_name", "specieskey"]]
          .to_string(index=False))

    new = linked[~linked["specieskey"].isin(lunaris_keys)].sort_values(["species_name", "dataset_id"])
    path = write_csv(new[LINK_COLUMNS], "new_species_links.csv")
    print(f"\n5. {len(new)} links to {new['specieskey'].nunique()} species no Lunaris dataset links to -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
