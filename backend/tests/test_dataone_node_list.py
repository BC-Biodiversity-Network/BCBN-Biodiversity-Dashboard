"""What it checks: DataONE's list of member repositories is read and compared
  with our repository names correctly.
Tests: backend/pipeline/dataone/dataone_node_list.py
Test data: a made-up node list in this file; the real names list in git; the
  saved node list when it is on this machine.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_dataone_node_list.py

Tests for pipeline/dataone/dataone_node_list.py, DataONE's member node list
and our repository names.

What they check, on a made-up node list (no request is ever made here):
  - the saved list is read for each node's id, code, name, type and state;
  - the comparison says same, different, not in the official list or not
    in our list, with the export rows using each code;
  - the names list takes the official names and says where each comes
    from; a code not in the official list keeps our name and says so.
The last test checks the real names list (in git), and, when the saved
node list is on this machine, that every name is the official one."""

import sys
from pathlib import Path

import pandas as pd
import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND / "pipeline" / "dataone"))
import dataone_node_list as nl  # noqa: E402

NODE_LIST = """<?xml version="1.0" encoding="UTF-8"?>
<ns2:nodeList xmlns:ns2="http://ns.dataone.org/service/types/v2.0">
  <node replicate="false" synchronize="true" type="mn" state="up">
    <identifier>urn:node:KNB</identifier>
    <name>KNB Data Repository</name>
    <description>A repository.</description>
  </node>
  <node replicate="false" synchronize="true" type="mn" state="down">
    <identifier>urn:node:DRYAD</identifier>
    <name>Dryad Digital Repository</name>
  </node>
  <node replicate="false" synchronize="false" type="cn" state="up">
    <identifier>urn:node:CN</identifier>
    <name>DataONE Coordinating Node</name>
  </node>
</ns2:nodeList>
"""


@pytest.fixture
def nodes(tmp_path):
    """The made-up node list, saved to a file and read back as the script reads it."""
    path = tmp_path / "node_list.xml"
    path.write_text(NODE_LIST, encoding="utf-8")
    return nl.read_nodes(str(path))


def test_every_node_is_read_with_its_code_name_type_and_state(nodes):
    assert nodes.to_dict("records") == [
        {"id": "urn:node:KNB", "code": "KNB", "name": "KNB Data Repository", "type": "mn", "state": "up"},
        {"id": "urn:node:DRYAD", "code": "DRYAD", "name": "Dryad Digital Repository", "type": "mn", "state": "down"},
        {"id": "urn:node:CN", "code": "CN", "name": "DataONE Coordinating Node", "type": "cn", "state": "up"},
    ]


def test_the_comparison_says_how_each_code_stands(nodes):
    ours = pd.DataFrame({"source": ["KNB", "DRYAD", "OLD", "CN"],
                         "name": ["KNB Data Repository", "Dryad", "Old repository", "Coordinating"]})
    counts = pd.DataFrame({"bc_data": [2, 0], "pending": [3, 1]}, index=["DRYAD", "NEW"])
    counts["rows"] = counts.sum(axis=1)
    table = nl.compare(ours, nodes, counts).set_index("code")
    assert table.loc["KNB", "result"] == "same" and table.loc["KNB", "rows"] == 0
    assert table.loc["DRYAD", "result"] == "different" and table.loc["DRYAD", "official_name"] == "Dryad Digital Repository"
    assert (table.loc["DRYAD", "bc_data"], table.loc["DRYAD", "pending"], table.loc["DRYAD", "rows"]) == (2, 3, 5)
    assert table.loc["OLD", "result"] == "not in the official list"
    assert table.loc["CN", "result"] == "not in the official list"     # a coordinating node is not a member node
    assert table.loc["NEW", "result"] == "not in the official list" and table.loc["NEW", "our_name"] == ""


def test_the_names_take_the_official_name_and_say_where_it_comes_from(nodes):
    ours = pd.DataFrame({"source": ["DRYAD", "OLD"], "name": ["Dryad", "Old repository"], "note": ["", "unchecked"]})
    updated = nl.updated_names(ours, nodes)
    assert list(updated.columns) == ["source", "name", "name_source"]
    assert updated.loc[0, "name"] == "Dryad Digital Repository"
    assert updated.loc[0, "name_source"] == f"DataONE member node list ({nl.NODE_LIST_URL}), {nl.LIST_DATE}"
    assert updated.loc[1, "name"] == "Old repository" and "not in DataONE's member node list" in updated.loc[1, "name_source"]


def test_the_real_names_list_says_where_each_name_comes_from():
    names = pd.read_csv(nl.NAMES_CSV, dtype=str, keep_default_na=False)
    assert list(names.columns) == ["source", "name", "name_source"]
    assert names["source"].is_unique and (names["name"] != "").all() and (names["name_source"] != "").all()
    assert not names["name_source"].str.contains("unchecked|not checked").any()
    if Path(nl.SAVED).exists():
        official = nl.read_nodes().query("type == 'mn'").set_index("code")["name"]
        listed = names[names["source"].isin(official.index)]
        assert (listed["name"] == listed["source"].map(official)).all()
