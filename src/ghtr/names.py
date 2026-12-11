"""File names made from line ids (release 35, 2026-12-11).

A catalogue line id is `<page sha>:<cut id>` for a line on a layout, but `<page sha>:<label>` for an old-test line placed
without a box, and a label holds "/" (doc/page/line). The first real desk build named a picture by replacing ":" only,
and "/" made folders nobody made. A picture's name is now flat and safe: an id of the plain shape keeps the name every
earlier build gave it (so built training sets rebuild alike); any other id is named by its hash. The two forms never
meet: a plain name holds exactly one "_" after the page's hex digits, a hashed one starts with "id-".
"""
import hashlib
import re

PLAIN_ID = re.compile(r"[0-9a-f]+:[a-z0-9.-]+")      # lower case only: one file per id on a case-blind disk (the
                                                     # Mac); no id of the 18 server catalogue builds changes name
LONGEST_PLAIN = 120


def picture_stem(line_id):
    """A flat, safe file stem for the picture of a line: `<hex>_<rest>` for a plain, lower-case id up to 120
    characters, else `id-` + 40 hex digits of the id's sha256."""
    if PLAIN_ID.fullmatch(line_id) and len(line_id) <= LONGEST_PLAIN:
        return line_id.replace(":", "_")
    return "id-" + hashlib.sha256(line_id.encode("utf-8")).hexdigest()[:40]


def picture_path(line_id, folder="pictures", suffix=".png"):
    return f"{folder}/{picture_stem(line_id)}{suffix}"


def region_path(line_id, folder="pictures"):
    """The cut fix's picture of a line in its page (release 36): `region-<picture stem>.jpg`. A plain stem starts with a
    hex digit and a hashed one with "id-", so a region's name never meets a line picture's."""
    return f"{folder}/region-{picture_stem(line_id)}.jpg"
