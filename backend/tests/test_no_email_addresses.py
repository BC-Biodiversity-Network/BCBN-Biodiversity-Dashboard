"""What it checks: No real email address is in a file tracked by git (the
  repository is public), apart from the project's own contact, example
  addresses and the files listed in LEFT_ON_PURPOSE; and no address or
  mailto: link at all in the files copied from the Results folder.
Tests: every file `git ls-files` lists (text files only); every file under
  backend/pipeline/lunaris/source_check/, backend/pipeline/lunaris/label_sets/
  and backend/pipeline/dataone/label_sets/ (__pycache__ left out)
Test data: those files, read as text; a few made-up lines for the patterns.
Run with: .venv/bin/python -m pytest backend/tests -q (from the repo root);
  only this file:
  .venv/bin/python -m pytest backend/tests/test_no_email_addresses.py

Dataset descriptions copied from the catalogues often give a person's or an
office's email address. On 2026-12-17 each one in the repository was
replaced with "[email removed]" (a mailto: link with its address too), the
exploration scripts' User-Agent contact became the project's, and the test
data's addresses became example ones. A test fails if one comes back.
"""

import re
import subprocess
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FOLDERS = [BACKEND / "pipeline" / "lunaris" / "source_check",
           BACKEND / "pipeline" / "lunaris" / "label_sets",
           BACKEND / "pipeline" / "dataone" / "label_sets"]
# An address (name@domain.tld) or a mailto: link with anything after it.
EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|mailto:\S+", re.IGNORECASE)
# An address alone, for the whole repository (code may say "mailto:").
ADDRESS = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# Kept on purpose: the project's contact, and strings that are not anyone's
# address (example domains, placeholders, git's SSH user).
ALLOWED = {"bcbn@biodiversity.ubc.ca", "a@b.org", "name@domain.tld", "git@github.com"}
EXAMPLE_DOMAIN = re.compile(r"(^|\.)example\.(org|com|net|ca)$|\.invalid$")

# Files that keep real addresses for a reason, with how many: the test fails
# if the number changes, so nothing new comes in unnoticed. (The addresses
# themselves are not written here, so this file does not repeat them.)
LEFT_ON_PURPOSE = {
    # The labelled test set the October 2026 filter 2 test runs were built
    # from: make_batches.py (L3a) makes each prompt from its title, subjects
    # and abstract, and each run.json records the file's sha1. Left until
    # Lucia decides (29 abstracts).
    "backend/pipeline/lunaris/llm/test_set_reviewed_harvest_2026_10.csv": 44,
    # The probe searches the BC Data Catalogue for the CDC's contact address
    # (IDENTIFIERS); it is the search term, not text about someone.
    "backend/exploration/bcsee/find_cdc.py": 1,
}


def allowed(address):
    """True for an address kept on purpose: the project's, an example, or not an address at all."""
    address = address.lstrip("'")  # a quote before it belongs to the code: 'bcbn@...
    local, _, domain = address.rpartition("@")
    return (address.lower() in ALLOWED or bool(EXAMPLE_DOMAIN.search(domain.lower()))
            or not re.search(r"[A-Za-z0-9]", local))  # '@deck.gl and other npm names


def tracked_text_files():
    """Every file git tracks, less binary ones (a NUL byte in the first 8,000 bytes, as git decides)."""
    names = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    for name in names.decode("utf-8").split("\0"):
        path = REPO / name
        if name and path.is_file():
            data = path.read_bytes()
            if b"\0" not in data[:8000]:
                yield name, data.decode("utf-8", errors="replace")


def copied_files():
    """Every file in the three folders copied from Results, less __pycache__."""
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


# Given as (before @, after @), so this file holds no address that is not allowed.
@pytest.mark.parametrize("local, domain, kept", [
    ("bcbn", "biodiversity.ubc.ca", True), ("'bcbn", "biodiversity.ubc.ca", True), ("someone", "example.org", True),
    ("a.b", "uni.example.ca", True), ("test", "example.invalid", True), ("'", "deck.gl", True),
    ("git", "github.com", True), ("person", "gov.bc.ca", False), ("info", "example-lab.org", False),
    ("a", "b.org.ca", False),
])
def test_the_allow_list_keeps_only_the_project_contact_and_examples(local, domain, kept):
    assert allowed(f"{local}@{domain}") is kept


def test_no_copied_file_holds_an_email_address():
    found = []
    for path in copied_files():
        text = path.read_bytes().decode("utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), start=1):
            for match in EMAIL.finditer(line):
                found.append(f"{path.relative_to(BACKEND)}:{number}: {match.group()}")
    assert found == []


def test_no_tracked_file_holds_a_real_email_address():
    found, left = [], {}
    for name, text in tracked_text_files():
        for number, line in enumerate(text.splitlines(), start=1):
            for match in ADDRESS.finditer(line):
                if allowed(match.group()):
                    continue
                if name in LEFT_ON_PURPOSE:
                    left[name] = left.get(name, 0) + 1
                else:
                    found.append(f"{name}:{number}")  # where, not the address
    assert found == []
    assert left == LEFT_ON_PURPOSE
