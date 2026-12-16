"""
What it does: Decides if a species card image can be shown with credit.
Where you see it: Species card, the picture (through api/images.py);
  GET /api/species/{key}.
Used by: api/images.py, pipeline/gbif/build_species_image.py,
  exploration/images/count_passing_images.py and its tests.
Details: below.

The rule
--------
An image is shown only when all four of these are true:

- It has an image URL (a web address; URL is short for Uniform Resource
  Locator) where the picture can be loaded. Column: identifier.
- It has a link to the original, the page the picture came from.
  Column: references.
- It has a creator: the person named in the creator column. The rights
  holder does not count as a creator, even when it is filled in.
- Its licence code can be read. Column: license_code.

"Has" means the column holds text with something other than spaces in
it. Spaces around the text are dropped.

A licence code "can be read" when it is exactly one of these Creative
Commons (CC) codes. CC is a family of standard public licences that say
how a picture may be reused, and each has a web page the card links to.

- CC0_1_0: CC0, the creator gave up all rights.
- PDM_1_0: the Public Domain Mark.
- CC BY with a version, for example CC_BY_4_0, optionally with NC, SA
  and ND after BY, for example CC_BY_NC_SA_3_0. The version is two
  numbers, so CC_BY_2_5 passes and CC_BY_4 does not.

Everything else fails: no code at all; a CC code with no version, such
as CC_BY_SA (CC BY asks for a link to the licence, and without a version
that link would be a guess); a code in lower case or with spaces around
it; and any other code. pipeline/gbif/build_dwca_tables.py writes these
codes from each record's licence text and leaves the code empty when it
cannot read the text (for example "All rights reserved" on its own).

Why it lives here
-----------------
The pipeline picks each species' image with SQL (Structured Query
Language, the language for asking a database for rows). The API checks
that image again in Python before sending it to the page. Both forms of
the check, credit() and passes() in Python and passes_sql() in SQL, are
built from the same column lists and licence pattern below, so the
pipeline only picks images the API will show.

tests/test_image_credit.py runs both forms over every mix of missing,
empty, spaces-only and filled-in values and many licence codes, and
checks they give the same answer. It also checks that api/images.py has
a licence label for exactly the codes that pass. One gap: the test does
not try tabs or line breaks. A value made only of those counts as empty
in Python but as text in SQL, so the two forms would disagree on it.

Column names
------------
The names here are those of the bc_media and bc_species_image tables:
identifier (image URL), references (link to the original), creator,
rightsholder and license_code. rightsholder is not part of the rule.
The species card stores the same values with an image_ prefix
(image_identifier, image_references, ...); api/images.py removes the
prefix before it calls this module.

Adding a fallback later (none is used now)
------------------------------------------
A fallback is a second place to look when the first one is empty. Each
part of the credit comes from the first column in its list that has
text (URL_COLUMNS, LINK_COLUMNS, CREATOR_COLUMNS); today each list has
one column. To let the rights holder stand in for a missing creator,
add "rightsholder" to CREATOR_COLUMNS: the Python and SQL forms both
follow, and a test checks that. A fallback that is not a column, such
as the record's page on GBIF, would go in link_of() and link_sql().

Two places do not follow on their own. exploration/images/
count_passing_images.py repeats the column checks itself and would need
the same change. And a change to which licences pass also needs a label
in describe_licence() in api/images.py; the test fails until it has one.
"""

import re

# The columns that can supply each part of the credit, in order of
# preference. Only the first column of each is used today.
URL_COLUMNS = ("identifier",)
LINK_COLUMNS = ("references",)
CREATOR_COLUMNS = ("creator",)
LICENCE_COLUMN = "license_code"

# The licence codes that can be read and shown with a label and a link: CC0,
# the Public Domain Mark, and CC BY with any of NC, SA, ND and a version
# (CC_BY_NC_4_0). A CC code with no version (CC_BY_SA, which
# build_dwca_tables.py writes when the record names none) fails: CC BY asks
# for a link to the licence, and without a version that link would be a
# guess. Written so both Python's re and DuckDB's regexp_full_match read it
# the same way.
READABLE_LICENCE_PATTERN = r"CC0_1_0|PDM_1_0|CC_BY(?:_NC)?(?:_SA)?(?:_ND)?_[0-9]+_[0-9]+"


# ---------------------------------------------------------------- Python

def has_text(value):
    """True if value is a string with something other than spaces in it."""
    return isinstance(value, str) and value.strip() != ""


def first_text(image, columns):
    """Return the first of these columns of image (a dict) that has text,
    without the spaces around it, or None if none has."""
    for column in columns:
        value = image.get(column)
        if has_text(value):
            return value.strip()
    return None


def link_of(image):
    """Return the link to the original for an image dict, or None."""
    return first_text(image, LINK_COLUMNS)


def licence_is_readable(code):
    """True if code is a licence code the card can show."""
    return isinstance(code, str) and re.fullmatch(READABLE_LICENCE_PATTERN, code) is not None


def credit(image):
    """Return the credit to show for an image dict, as a dict with url,
    link, creator and license_code, or None if the image fails any of the
    four checks and must not be shown."""
    url = first_text(image, URL_COLUMNS)
    link = link_of(image)
    creator = first_text(image, CREATOR_COLUMNS)
    code = image.get(LICENCE_COLUMN)
    if url is None or link is None or creator is None or not licence_is_readable(code):
        return None
    return {"url": url, "link": link, "creator": creator, "license_code": code}


def passes(image):
    """True if an image dict passes all four checks."""
    return credit(image) is not None


# ------------------------------------------------------------------- SQL

def first_text_sql(alias, columns):
    """SQL for the first of these columns of table alias that has text,
    or NULL. Column names are quoted, because "references" is a SQL word."""
    parts = [f"nullif(trim({alias}.\"{column}\"), '')" for column in columns]
    return parts[0] if len(parts) == 1 else f"coalesce({', '.join(parts)})"


def link_sql(alias):
    """SQL for the link to the original of table alias, or NULL."""
    return first_text_sql(alias, LINK_COLUMNS)


def passes_sql(alias):
    """SQL that is true when the image in table alias passes all four
    checks, and false otherwise (never NULL). Plain SQL that DuckDB 0.10.3
    can run."""
    return (
        f"({first_text_sql(alias, URL_COLUMNS)} IS NOT NULL"
        f" AND {link_sql(alias)} IS NOT NULL"
        f" AND {first_text_sql(alias, CREATOR_COLUMNS)} IS NOT NULL"
        f" AND regexp_full_match(coalesce({alias}.\"{LICENCE_COLUMN}\", ''),"
        f" '{READABLE_LICENCE_PATTERN}'))"
    )
