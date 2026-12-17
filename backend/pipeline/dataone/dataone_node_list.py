"""
What it does: Saves DataONE's official list of member repositories (one
  request) and compares it with the names the Datasets page shows.
When to run: Not part of the update: a check from 2026-11-30 (the one
  allowed request was made then); kept for the record. --update-names
  rewrites dataone_repository_names.csv, which export_dataone_datasets.py
  (D9) reads.
Where it runs: the Mac (only --fetch asks DataONE).
Input:
  - --fetch: https://cn.dataone.org/cn/v2/node, one request.
  - data/dataone/node_list/node_list_2026-11-30.xml, the saved answer.
  - dataone_repository_names.csv next to this script. Hand-kept, in git.
  - data/dataone/export/dataone_datasets.parquet. Written by
    export_dataone_datasets.py (D9).
Output:
  - --fetch: node_list_2026-11-30.xml and its _request.json.
  - --update-names: dataone_repository_names.csv, written over.
  - Otherwise nothing; it prints the comparison.
Rules:
  1. --fetch sends exactly one request, no retry; anything but 200
     stops it; it stops before asking if the file is already there or
     git would not ignore it.
  2. Without --fetch it never uses the network.
  3. The date of the saved list (now 2026-11-30) comes from
     NODE_LIST_DATE in dataone_settings.py: a new list needs it
     changed there.
Details: below.

DataONE's official list of member nodes (repositories), for checking the
repository names the Datasets page shows ("Source: DataONE (name)", from
dataone_repository_names.csv).

Three things, each its own option:
  --fetch          asks DataONE's Coordinating Node for its node list,
                   exactly one request (Lucia allowed 1 on 2026-11-30):
                   GET https://cn.dataone.org/cn/v2/node, with the BCBN
                   User-Agent, no retry. The answer is saved exactly as
                   received (the bytes, not decoded or reformatted) to
                   data/dataone/node_list/node_list_2026-11-30.xml, with a
                   small note of the request next to it (..._request.json:
                   time, address, status, content type, bytes). Anything but
                   a 200 answer stops the script and saves no list. It stops
                   too, before asking, if the saved file is already there or
                   git would not ignore it.
  (no option)      reads the saved file, never the network, and prints every
                   member node's id and name, then the comparison: every
                   code in dataone_repository_names.csv and every datasource
                   code of the export (dataone_datasets.parquet), with our
                   name, the official name, same / different / not in the
                   official list, and how many export rows (bc_data, pending)
                   use it.
  --update-names   also rewrites dataone_repository_names.csv with the
                   official names (see updated_names), from the saved file.

Run, from backend/:
    ../.venv/bin/python pipeline/dataone/dataone_node_list.py --fetch     (once)
    ../.venv/bin/python pipeline/dataone/dataone_node_list.py
    ../.venv/bin/python pipeline/dataone/dataone_node_list.py --update-names
"""

import argparse
import json
import os
import sys
import time
import xml.etree.ElementTree as ET

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
from classify_multibox_records import check_ignored  # noqa: E402

NODE_LIST_URL = "https://cn.dataone.org/cn/v2/node"
import dataone_settings as settings  # noqa: E402

HEADERS = settings.HEADERS
TIMEOUT = 120
# The day of the saved list, and its folder, from dataone_settings.py.
LIST_DATE = settings.NODE_LIST_DATE
OUT_DIR = settings.NODE_LIST
SAVED = os.path.join(OUT_DIR, f"node_list_{LIST_DATE}.xml")
REQUEST_NOTE = os.path.join(OUT_DIR, f"node_list_{LIST_DATE}_request.json")
NAMES_CSV = os.path.join(HERE, "dataone_repository_names.csv")
EXPORT = os.path.join(settings.EXPORT, "dataone_datasets.parquet")
NODE_PREFIX = "urn:node:"
GROUPS = ["bc_data", "pending"]

pd.set_option("display.width", 250)
pd.set_option("display.max_colwidth", 90)
pd.set_option("display.max_rows", 200)


# --- The one request ---------------------------------------------------------------

def fetch(path=SAVED, note=REQUEST_NOTE):
    """
    Ask for the node list once and save the answer exactly as received.
    Stops, saving no list, if the file is already there, git would not
    ignore it, the request fails, or the answer is not 200 (a 404 too).
    """
    if os.path.exists(path):
        sys.exit(f"STOPPED: {path} is already there; nothing was asked")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    check_ignored(path)
    asked = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    try:
        answer = requests.get(NODE_LIST_URL, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as error:
        sys.exit(f"STOPPED: the request failed: {error!r}; nothing was saved")
    facts = {"asked": asked, "url": NODE_LIST_URL, "user_agent": HEADERS["User-Agent"],
             "status": answer.status_code, "content_type": answer.headers.get("Content-Type"),
             "bytes": len(answer.content)}
    with open(note, "w", encoding="utf-8") as handle:
        json.dump(facts, handle, indent=2)
    if answer.status_code != 200:
        sys.exit(f"STOPPED: DataONE answered {answer.status_code}; the list was not saved ({facts})")
    with open(path, "wb") as handle:
        handle.write(answer.content)
    print(f"saved {len(answer.content):,} bytes to {path} (status 200, {facts['content_type']})")


# --- Reading the saved list ---------------------------------------------------------------

def local_name(tag):
    """Return an XML tag without its namespace ({ns}node gives node)."""
    return tag.rsplit("}", 1)[-1]


def child_text(element, name):
    """Return the text of an element's first child with that local name, stripped, or '' when there is none."""
    for child in element:
        if local_name(child.tag) == name:
            return (child.text or "").strip()
    return ""


def read_nodes(path=SAVED):
    """
    Return every node of the saved node list as a table: id
    (urn:node:...), code (the id without urn:node:, as the harvest's
    datasource is written in the export), name, type (mn for a member
    node, cn for a coordinating node) and state, in the list's order.
    """
    root = ET.parse(path).getroot()
    rows = []
    for node in root.iter():
        if local_name(node.tag) != "node":
            continue
        identifier = child_text(node, "identifier")
        rows.append({"id": identifier, "code": identifier.replace(NODE_PREFIX, "", 1),
                     "name": child_text(node, "name"), "type": node.get("type", ""),
                     "state": node.get("state", "")})
    return pd.DataFrame(rows)


# --- The comparison ------------------------------------------------------------------------

def export_counts(path=EXPORT):
    """Return how many export rows use each datasource code, by front end group, with a total."""
    export = pd.read_parquet(path, columns=["source", "frontend_group"])
    table = pd.crosstab(export["source"], export["frontend_group"]).reindex(columns=GROUPS, fill_value=0)
    table["rows"] = table.sum(axis=1)
    return table


def compare(ours, nodes, counts):
    """
    Return the comparison table: every code in our names list or in the
    export, our name, the official name of the member node with that code,
    and whether they are the same, different, or the code is not in the
    official list, with the export rows (bc_data, pending, all) using it.
    """
    official = nodes[nodes["type"] == "mn"].drop_duplicates("code").set_index("code")["name"]
    our_names = dict(zip(ours["source"], ours["name"]))
    rows = []
    for code in sorted(set(our_names) | set(counts.index)):
        ours_name, theirs = our_names.get(code), official.get(code)
        if theirs is None:
            verdict = "not in the official list"
        elif ours_name is None:
            verdict = "not in our list"
        else:
            verdict = "same" if ours_name == theirs else "different"
        rows.append({"code": code, "our_name": ours_name or "", "official_name": theirs or "", "result": verdict,
                     **{group: int(counts.at[code, group]) if code in counts.index else 0 for group in GROUPS},
                     "rows": int(counts.at[code, "rows"]) if code in counts.index else 0})
    return pd.DataFrame(rows)


def updated_names(ours, nodes):
    """
    Return the names list with the official names: for a code in the
    official list (a member node), its name there and name_source saying so
    with the list's date; for any other code, our name kept and name_source
    saying it is not in the official list. The old note column is dropped.
    """
    official = nodes[nodes["type"] == "mn"].drop_duplicates("code").set_index("code")["name"]
    rows = []
    for code, name in zip(ours["source"], ours["name"]):
        if code in official.index:
            rows.append({"source": code, "name": official[code],
                         "name_source": f"DataONE member node list ({NODE_LIST_URL}), {LIST_DATE}"})
        else:
            rows.append({"source": code, "name": name,
                         "name_source": f"our name; the code is not in DataONE's member node list of {LIST_DATE}"})
    return pd.DataFrame(rows)


def main():
    """Fetch the list (with --fetch only), read the saved list, print the comparison, and update the names (with --update-names)."""
    parser = argparse.ArgumentParser(description="DataONE's member node list, and our repository names.")
    parser.add_argument("--fetch", action="store_true", help="make the one request and save the answer")
    parser.add_argument("--update-names", action="store_true", help="rewrite dataone_repository_names.csv")
    settings.add_set_option(parser)
    args = parser.parse_args()
    if args.fetch:
        fetch()
        return 0

    nodes = read_nodes()
    print(f"{len(nodes)} nodes in {os.path.relpath(SAVED, BACKEND)}: {nodes['type'].value_counts().to_dict()}")
    print(nodes.to_string(index=False))
    ours = pd.read_csv(NAMES_CSV, dtype=str, keep_default_na=False)
    table = compare(ours, nodes, export_counts())
    print("\nCOMPARISON")
    print(table.to_string(index=False))
    print("\n", table["result"].value_counts().to_dict())
    if args.update_names:
        updated_names(ours, nodes).to_csv(NAMES_CSV, index=False)
        print(f"\nrewrote {os.path.relpath(NAMES_CSV, BACKEND)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
