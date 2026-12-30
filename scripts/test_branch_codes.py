"""Locks `branch_code` to the code set of each row's own campus and year.

The valid codes belong to one campus in one year, so they live where that year's
data lives: `data/campuses/<campus>/<year>/meta.json`, under `branch_codes`.
This test reads each campus and year's own meta and checks that year's rows
against it. A campus or year whose meta has no codes is a failure, not a
default: a new year's codes come from that year's own list.

Run: python3 -I scripts/test_branch_codes.py
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import branch_codes  # noqa: E402


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class BranchCodeSetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = branch_codes.data_files()

    def entries(self):
        """(campus, year, entry, rows) for every campus and year that has data."""
        for path in self.files:
            campus, year = branch_codes.campus_year_for(path)
            yield campus, year, branch_codes.entry_for(campus, year), load(path)

    def test_there_is_data_to_check(self):
        self.assertTrue(self.files, "no campus data files found")

    def test_every_campus_and_year_has_codes_in_its_own_meta(self):
        for campus, year, entry, _rows in self.entries():
            self.assertIsNotNone(
                entry,
                "%s/%s has data but no branch_codes in %s; add that year's codes there, "
                "taken from its own list rather than another year's"
                % (campus, year, os.path.relpath(branch_codes.meta_path(campus, year), branch_codes.ROOT)),
            )

    def test_every_code_has_a_label_and_a_wording(self):
        for campus, year, entry, _rows in self.entries():
            if entry is None:
                continue
            codes = entry.get("codes") or {}
            self.assertTrue(codes, "%s/%s lists no codes" % (campus, year))
            self.assertTrue(
                (entry.get("source") or "").strip(),
                "%s/%s does not say where its codes came from" % (campus, year),
            )
            for code, spec in codes.items():
                self.assertTrue(
                    (spec.get("label") or "").strip(),
                    "%s/%s code %s has no label" % (campus, year, code),
                )
                wordings = spec.get("wording") or []
                self.assertTrue(
                    wordings,
                    "%s/%s code %s lists no wording that maps to it" % (campus, year, code),
                )
                for wording in wordings:
                    self.assertIsInstance(
                        wording, str,
                        "%s/%s code %s has a wording that is not text: %r"
                        % (campus, year, code, wording),
                    )
                    self.assertTrue(
                        wording.strip(),
                        "%s/%s code %s lists a wording that is only whitespace (%r); "
                        "remove it rather than letting it sit in the mapping"
                        % (campus, year, code, wording),
                    )

    def test_every_row_carries_a_code_from_its_own_campus_and_year(self):
        for campus, year, entry, rows in self.entries():
            if entry is None:
                continue
            valid = set((entry.get("codes") or {}).keys())
            for row in rows:
                self.assertIn(
                    row.get("branch_code"),
                    valid,
                    "row %s (%s) has branch_code %r, which is not one of %s for %s/%s"
                    % (row.get("id"), row.get("name"), row.get("branch_code"),
                       ", ".join(sorted(valid)), campus, year),
                )

    def test_a_wording_maps_back_to_its_own_code(self):
        # The wordings are what turn what a profile says into a code when a row is
        # written, so each one has to answer with its own code and no other.
        for campus, year, entry, _rows in self.entries():
            if entry is None:
                continue
            for code, spec in (entry.get("codes") or {}).items():
                for wording in spec.get("wording") or []:
                    self.assertEqual(
                        branch_codes.code_for_wording(entry, wording),
                        code,
                        "%s/%s maps the wording %r to something other than %s"
                        % (campus, year, wording, code),
                    )

    def test_a_code_has_a_label_and_a_page_slug(self):
        for campus, year, entry, _rows in self.entries():
            if entry is None:
                continue
            slugs = {}
            for code, spec in (entry.get("codes") or {}).items():
                self.assertTrue(
                    (spec.get("label") or "").strip(),
                    "%s/%s code %s has no label" % (campus, year, code),
                )
                slug = (spec.get("slug") or "").strip()
                self.assertTrue(
                    slug,
                    "%s/%s code %s has no slug, so its branch page has no address" % (campus, year, code),
                )
                self.assertEqual(
                    slug, slug.lower(),
                    "%s/%s code %s has slug %r; branch addresses are lower case" % (campus, year, code, slug),
                )
                self.assertNotIn(
                    slug, slugs,
                    "%s/%s gives %s and %s the same slug %r, so their pages would collide"
                    % (campus, year, code, slugs.get(slug), slug),
                )
                slugs[slug] = code

    def test_every_name_a_branch_has_carried_leads_to_one_code(self):
        # A branch page is addressed by its code, and every other name the branch has
        # carried becomes a redirect to it. The codes' own addresses are reserved before
        # any name is given one, so a name that folds to another branch's address is a
        # failure rather than something that displaces that branch's page.
        def slug(name):
            return "-".join("".join(ch if ch.isalnum() else " " for ch in name.lower()).split())

        for campus, year, entry, _rows in self.entries():
            if entry is None:
                continue
            codes = entry.get("codes") or {}
            owner = {}
            for code, spec in codes.items():
                address = spec.get("slug") or code.lower()
                self.assertNotIn(
                    address, owner,
                    "%s/%s: %s and %s both claim the address %r" % (campus, year, owner.get(address), code, address),
                )
                owner[address] = code
            for code, spec in codes.items():
                names = [spec.get("label") or ""] + list(spec.get("previous") or []) + list(spec.get("wording") or [])
                for name in names:
                    key = slug(name)
                    if not key:
                        continue
                    if key in owner and owner[key] != code:
                        self.fail(
                            "%s/%s: %s and %s both answer to %r, so one would redirect to the other's branch"
                            % (campus, year, owner[key], code, key),
                        )
                    owner[key] = code

    def test_a_row_carries_the_code_and_no_wording(self):
        # The label and the words a branch is called live in the campus and year's
        # meta. A row that carries them again is how the two drift apart.
        for campus, year, entry, rows in self.entries():
            for row in rows:
                for field in ("branch", "branch_label", "branch_group"):
                    self.assertNotIn(
                        field, row,
                        "row %s (%s) in %s/%s carries %r; the label belongs in that year's meta"
                        % (row.get("id"), row.get("name"), campus, year, field),
                    )
                self.assertIsInstance(
                    row.get("branch_code", ""), str,
                    "row %s (%s) has a branch_code that is not text" % (row.get("id"), row.get("name")),
                )

    def test_every_code_in_a_set_is_used_by_a_row(self):
        # A campus and year can hold several courses, and a code is valid for the
        # whole year, so its use is counted across every course under it.
        used = {}
        for campus, year, _entry, rows in self.entries():
            bucket = used.setdefault((campus, year), set())
            bucket.update(row.get("branch_code") for row in rows)
        for (campus, year), codes_used in used.items():
            entry = branch_codes.entry_for(campus, year)
            if entry is None:
                continue
            for code in (entry.get("codes") or {}):
                self.assertIn(
                    code,
                    codes_used,
                    "%s/%s lists code %s but no row in any of its courses uses it"
                    % (campus, year, code),
                )


if __name__ == "__main__":
    unittest.main()
