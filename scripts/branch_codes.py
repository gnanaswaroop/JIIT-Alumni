"""Branch codes for a campus and year, read from that campus and year's own meta.

The valid branch codes belong to one campus in one year: Noida 2005 has ECE, IT
and CSE, and another campus or year may have a different set. They live where
that year's data lives, in `data/campuses/<campus>/<year>/meta.json`, under
`branch_codes`, which holds a `source` and one entry per code with its `label`
and every `wording` that maps to it.

A row carries the code and nothing else: the label and the page slug come from
the same meta entry, and the wording list is what turns what a profile says into
a code at the moment a row is written.

Run the checks with `python3 -I scripts/test_branch_codes.py`.
"""

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAMPUSES = os.path.join(ROOT, "data", "campuses")


def normalise(wording):
    """The form a wording is compared in: collapsed whitespace, lower case."""
    return " ".join((wording or "").split()).lower()


def meta_path(campus, year, root=CAMPUSES):
    """Where one campus and year keeps its meta, codes included."""
    return os.path.join(root, str(campus), str(year), "meta.json")


def load_meta(campus, year, root=CAMPUSES):
    """One campus and year's meta, or None when there is no readable meta."""
    path = meta_path(campus, year, root)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def entry_for(campus, year, root=CAMPUSES):
    """The branch code set for one campus and year, or None when its meta has none."""
    meta = load_meta(campus, year, root)
    if not isinstance(meta, dict):
        return None
    entry = meta.get("branch_codes")
    return entry if isinstance(entry, dict) else None


def code_for_wording(entry, wording):
    """The code an entry gives this wording, or None when the entry does not carry it."""
    wanted = normalise(wording)
    if not wanted or entry is None:
        return None
    for code, spec in entry.get("codes", {}).items():
        for known in spec.get("wording", []):
            if normalise(known) == wanted:
                return code
    return None


def campus_year_for(data_path, root=CAMPUSES):
    """The campus and year a data file belongs to, from data/campuses/<campus>/<year>/<course>/."""
    parts = os.path.relpath(os.path.abspath(data_path), root).split(os.sep)
    if len(parts) < 3:
        return None, None
    return parts[0], parts[1]


def data_files(root=CAMPUSES):
    """Every campus, year and course data file, sorted."""
    found = []
    for dirpath, _dirnames, filenames in os.walk(root):
        if "alumni.json" in filenames:
            found.append(os.path.join(dirpath, "alumni.json"))
    return sorted(found)
