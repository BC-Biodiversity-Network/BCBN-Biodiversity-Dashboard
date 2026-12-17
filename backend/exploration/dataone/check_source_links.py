"""
Status: one-off check from 2026-11-30; not part of any update; kept for the record.

check_source_links.py (read only, 2026-11-30)

For the DataONE records the site would link to their DataONE page (no DOI:
link_type "url" in data/dataone/export/dataone_datasets.parquet), what
links to the original source we have, so we can decide whether the site
can link to the source instead. It reads only files on this machine and
sends no request; it never opens a link, so whether a link works is only
judged by how it looks. Outputs go to
~/Desktop/BCBN/Results/dataone_source_links_2026-11-30/.

Where a source link can be (latest version of each record in
harvest_2026_11_18/dataone_full_harvest_versions.parquet):
  webUrl     the record's web addresses, as DataONE's index gives them;
  seriesId   when it is a web address (OBIS, HydroShare, BCO-DMO, Borealis
             handles and others use their own address as the series id);
  id         when the record id itself is a web address (EDI and LTER:
             the PASTA address of the metadata document).
Other fields that hold addresses are not source links of the record and are
left out: formatId (a schema address), the licence fields, obsoletes (an
older version), and addresses inside the abstract.

What kind each link is (kind_of), the first rule that holds:
  file_download  an ftp:// address, or a path ending in a file extension
                 (FILE_EXTENSIONS: .zip, .csv, .nc, .xml, .txt, .tif, ...);
  metadata_document  a PASTA metadata address (/package/metadata/eml/),
                 which returns the EML document, not a web page;
  data_service   an API or service address: /api/, thredds, erddap, OGC
                 services (service=, wms, wfs), opendap;
  resolver       doi.org, dx.doi.org or hdl.handle.net, which forward to a
                 landing page;
  landing_page   any other http or https address (a web page about the
                 dataset, or a site's page);
  other          anything else (no http, https or ftp).
May get wrong: a page whose address ends in .html counts as a landing page,
but a .pdf counts as a file download (a document, not a page about the
dataset); an address with no extension that serves a file counts as a
landing page; a site's home page (no path) counts as a landing page,
and is listed apart as "site home page" in the oddities.

The pick (pick_link), per record, among its links:
  1. a landing page (or resolver) on the repository's own site (OWN_SITES,
     from the repository names and the addresses seen), not a site home page;
  2. any other landing page or resolver that is not a site home page;
  3. a file download, metadata document or data service (only a file);
  4. nothing.
Within a step the link from webUrl comes first, then seriesId, then id, in
their stored order.

Oddities listed (oddities.csv): http instead of https; a link to another
site than the repository's own; a link that looks broken (spaces, a doubled
slash in the path, no host, ending in "=" or "?"); a site home page only;
the same link on 3 or more records.

The rules (source_links, kind_of, pick_link and the rest) are in
pipeline/dataone/source_links.py, which the export uses for its links; this
script imports them from there.

Run, from backend/:
    ../.venv/bin/python exploration/dataone/check_source_links.py
"""

import os
import sys
from collections import Counter

import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(BACKEND, "pipeline", "dataone"))
# The link rules live in the pipeline module the export uses (moved there on 2026-11-30).
from source_links import host_of, is_home_page, is_own_site, kind_of, looks_broken, pick_link, source_links  # noqa: E402
EXPORT = os.path.join(BACKEND, "data", "dataone", "export", "dataone_datasets.parquet")
VERSIONS = os.path.join(BACKEND, "data", "dataone", "harvest_2026_11_18", "dataone_full_harvest_versions.parquet")
OUT = os.path.expanduser("~/Desktop/BCBN/Results/dataone_source_links_2026-11-30")

GROUPS = ["bc_data", "pending"]
SAME_LINK_MIN = 3
EXAMPLES = 3

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 120)
pd.set_option("display.max_rows", 200)


# --- The tables ------------------------------------------------------------------------

def read_records():
    """Return the shown records linked to their DataONE page, with their group, title and stored webUrl, seriesId and id."""
    export = pd.read_parquet(EXPORT, columns=["id", "source", "frontend_group", "title", "link_type"])
    export = export[export["link_type"] == "url"].drop(columns="link_type")
    harvest = pq.read_table(VERSIONS, columns=["id", "seriesId", "webUrl", "version_status"],
                            filters=[("id", "in", list(export["id"]))]).to_pandas()
    harvest = harvest[harvest["version_status"] == "latest"].drop_duplicates("id").set_index("id")
    if set(export["id"]) - set(harvest.index):
        sys.exit("STOPPED: some records have no latest version in the harvest")
    return export.join(harvest[["seriesId", "webUrl"]], on="id").reset_index(drop=True)


def per_record(records):
    """Return one row per record: its links (field: address), their kinds, the pick, its kind and step, and how many links it has."""
    rows = []
    for record in records.to_dict("records"):
        links = source_links(record)
        link, kind, step = pick_link(links, record["source"])
        rows.append({"id": record["id"], "datasource": record["source"], "frontend_group": record["frontend_group"],
                     "title": record["title"], "links": len(links),
                     "all_links": " | ".join(f"{field}: {address}" for field, address in links),
                     "kinds": " | ".join(kind_of(address) for _f, address in links),
                     "picked": link, "picked_kind": kind, "picked_step": step,
                     "picked_own_site": bool(link) and is_own_site(link, record["source"]),
                     "picked_http_only": link.lower().startswith("http://")})
    return pd.DataFrame(rows)


def link_rows(records):
    """Return one row per record and link: field, address, kind, own site or not, http or https, broken signs, home page."""
    rows = []
    for record in records.to_dict("records"):
        for field, link in source_links(record):
            rows.append({"id": record["id"], "datasource": record["source"], "frontend_group": record["frontend_group"],
                         "field": field, "link": link, "kind": kind_of(link),
                         "own_site": is_own_site(link, record["source"]), "host": host_of(link),
                         "http_only": link.lower().startswith("http://"), "broken_signs": looks_broken(link),
                         "home_page": is_home_page(link)})
    return pd.DataFrame(rows)


def count_links(table):
    """Return records with 0, 1 or more than 1 source link, by datasource and front end group, with totals."""
    table = table.assign(how_many=table["links"].map(lambda n: "0" if n == 0 else "1" if n == 1 else "2 or more"))
    return pd.crosstab([table["datasource"]], [table["frontend_group"], table["how_many"]], margins=True,
                       margins_name="total")


def oddities(links):
    """Return the oddities: http only, another site, broken signs, home pages, and links shared by SAME_LINK_MIN or more records."""
    shared = links.groupby("link")["id"].nunique()
    rows = []
    for r in links.to_dict("records"):
        notes = []
        if r["http_only"]:
            notes.append("http, not https")
        if not r["own_site"] and r["kind"] not in ("metadata_document",):
            notes.append(f"another site than the repository's own ({r['host']})")
        if r["broken_signs"]:
            notes.append("looks broken: " + r["broken_signs"])
        if r["home_page"]:
            notes.append("site home page only")
        if shared[r["link"]] >= SAME_LINK_MIN:
            notes.append(f"same link on {shared[r['link']]} records")
        if notes:
            rows.append({**{k: r[k] for k in ("id", "datasource", "field", "link", "kind")}, "notes": "; ".join(notes)})
    return pd.DataFrame(rows)


def write_csv(frame, name, index=False):
    """Write a table to the output folder as UTF-8 with a BOM; stop rather than write over a file."""
    path = os.path.join(OUT, name)
    if os.path.exists(path):
        sys.exit(f"STOPPED: {path} is already there")
    frame.to_csv(path, index=index, encoding="utf-8-sig")


def main():
    """Read the records, build the tables, print them and write the CSVs."""
    os.makedirs(OUT, exist_ok=True)
    records = read_records()
    table, links = per_record(records), link_rows(records)
    print(f"records linked to their DataONE page: {len(table)}; by group {table['frontend_group'].value_counts().to_dict()}")
    print(f"links where they come from: {links['field'].value_counts().to_dict()}")

    counts = count_links(table)
    print("\n1. RECORDS WITH 0, 1 OR MORE SOURCE LINKS")
    print(counts.to_string())

    kinds = pd.crosstab(links["datasource"], links["kind"], margins=True, margins_name="total")
    print("\n2. LINKS BY KIND AND DATASOURCE")
    print(kinds.to_string())

    picks = pd.crosstab([table["datasource"]], [table["picked_kind"]], margins=True, margins_name="total")
    steps = pd.crosstab(table["picked_step"].map({1: "1 own-site page", 2: "2 other page", 3: "3 file or service only",
                                                  4: "4 nothing"}), table["frontend_group"], margins=True,
                        margins_name="total")
    print("\n3. WHAT THE RULE PICKS, BY DATASOURCE")
    print(picks.to_string())
    print("\n   by step and group:")
    print(steps.to_string())
    print("   picked pages that are http only:", int((table["picked_http_only"] & table["picked_kind"]
                                                      .isin(["landing_page", "resolver"])).sum()))

    examples = table.groupby("datasource", sort=True).head(EXAMPLES).sort_values(["datasource", "id"])
    print("\n4. EXAMPLES (first 3 per datasource)")
    for r in examples.to_dict("records"):
        print(f"- {r['datasource']} | {r['id']} | links: {r['all_links'] or '(none)'} | picks: "
              f"{r['picked'] or '(nothing)'} [{r['picked_kind']}]")

    odd = oddities(links)
    print("\n5. ODDITIES (links)")
    summary = Counter(note.split(" (")[0].split(":")[0] if not note.startswith("same link") else "same link on 3+ records"
                      for notes in odd["notes"] for note in notes.split("; "))
    print("  ", dict(summary))
    shared = links.groupby("link").agg(records=("id", "nunique"), datasource=("datasource", "first"))
    print("   links on 3 or more records:")
    print(shared[shared["records"] >= SAME_LINK_MIN].sort_values("records", ascending=False).to_string())
    print("   other sites:", links.loc[~links["own_site"] & (links["kind"] != "metadata_document"), "host"]
          .value_counts().to_dict())
    print("   broken signs:", links.loc[links["broken_signs"] != "", ["datasource", "link", "broken_signs"]]
          .to_dict("records"))

    write_csv(table, "per_record.csv")
    write_csv(links, "per_link.csv")
    write_csv(counts, "counts_links_per_record.csv", index=True)
    write_csv(kinds, "counts_link_kinds.csv", index=True)
    write_csv(picks, "counts_rule_picks.csv", index=True)
    write_csv(examples, "examples_3_per_datasource.csv")
    write_csv(odd, "oddities.csv")
    print(f"\nwritten to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
