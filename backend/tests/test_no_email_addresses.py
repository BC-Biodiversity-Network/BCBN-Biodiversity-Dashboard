"""What it checks: No email address (or mailto: link) is in the files copied
  into the repository from the Results folder, so a later copy cannot bring
  one back into the public repository.
Tests: every file under backend/pipeline/lunaris/source_check/,
  backend/pipeline/lunaris/label_sets/ and backend/pipeline/dataone/label_sets/
  (__pycache__ left out)
Test data: those files, read as text; a few made-up lines for the pattern.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_no_email_addresses.py

The label sets and the source check hold dataset descriptions copied from
the catalogues, and some descriptions give a person's email address. On
2026-12-17 each one was replaced with "[email removed]".
"""

import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
FOLDERS = [BACKEND / "pipeline" / "lunaris" / "source_check",
           BACKEND / "pipeline" / "lunaris" / "label_sets",
           BACKEND / "pipeline" / "dataone" / "label_sets"]
# An address (name@domain.tld) or a mailto: link with anything after it.
EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|mailto:\S+", re.IGNORECASE)


def copied_files():
    """Every file in the three folders, less __pycache__."""
    return [p for folder in FOLDERS for p in sorted(folder.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts]


def test_the_folders_hold_the_copied_files():
    names = {p.name for p in copied_files()}
    assert {"source_check_compare.py", "hand_check_2026-11-02.csv", "label_set_final_2026-10-26.csv",
            "label_set.csv", "lucia_labels_final_and_comparison.csv"} <= names


@pytest.mark.parametrize("line, found", [
    ("please email someone@example.org for the data", True),
    ("Email: [a.b@uni.example.ca](mailto:a.b@uni.example.ca)", True),
    ("contact mailto:<name>", True),
    ("Email: [[email removed]]([email removed])", False),
    ("doi:10.6085/AA/pisco_predation_competition.1.3", False),
])
def test_the_pattern_finds_addresses_and_mailto_links(line, found):
    assert bool(EMAIL.search(line)) is found


def test_no_copied_file_holds_an_email_address():
    found = []
    for path in copied_files():
        text = path.read_bytes().decode("utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), start=1):
            for match in EMAIL.finditer(line):
                found.append(f"{path.relative_to(BACKEND)}:{number}: {match.group()}")
    assert found == []
