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
                self.assertTrue(
                    spec.get("wording"),
                    "%s/%s code %s lists no wording that maps to it" % (campus, year, code),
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

    def test_code_agrees_with_the_stored_wording(self):
        for campus, year, entry, rows in self.entries():
            if entry is None:
                continue
            for row in rows:
                wording = row.get("branch") or ""
                if not wording.strip():
                    continue
                expected = branch_codes.code_for_wording(entry, wording)
                self.assertIsNotNone(
                    expected,
                    "row %s (%s) stores branch %r, which is not in the %s/%s codes; "
                    "add the wording there if it belongs to one of that year's codes"
                    % (row.get("id"), row.get("name"), wording, campus, year),
                )
                self.assertEqual(
                    row.get("branch_code"),
                    expected,
                    "row %s (%s) stores branch %r, which is %s, but branch_code is %r"
                    % (row.get("id"), row.get("name"), wording, expected, row.get("branch_code")),
                )

    def test_only_a_row_without_a_branch_may_have_no_code(self):
        for _campus, _year, _entry, rows in self.entries():
            for row in rows:
                if row.get("branch_code") == "":
                    self.assertFalse(
                        (row.get("branch") or "").strip(),
                        "row %s (%s) has branch %r but no branch_code"
                        % (row.get("id"), row.get("name"), row.get("branch")),
                    )

    def test_every_code_in_a_set_is_used_by_a_row(self):
        for campus, year, entry, rows in self.entries():
            if entry is None:
                continue
            used = {row.get("branch_code") for row in rows}
            for code in (entry.get("codes") or {}):
                self.assertIn(
                    code,
                    used,
                    "%s/%s lists code %s but no row uses it" % (campus, year, code),
                )


if __name__ == "__main__":
    unittest.main()
