#!/usr/bin/env python3
"""What stamp_updated.py is allowed to write.

The script used to walk the whole history and stamp every row, so after a merge every
row took the merge commit's timestamp and every last_source was emptied. It now stamps
only the rows the branch changed, measured against the merge base, and leaves every other
row byte for byte as it was.

These tests build a throwaway repository and run the real script in it: a branch that
changes one row and then merges the base branch in, a branch that changes two rows in two
commits, rows that carry no stamp fields and end in a boolean, a number or null, the base
branch itself where there is nothing to stamp, a row only a merge commit changed, and a
base reference that does not exist.
Standard library only. Usage: python3 scripts/test_stamp_updated_scoped.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "stamp_updated.py")
DATA = "data/campuses/noida/2005/btech/alumni.json"
STAMPS = ("updated_at", "status", "status_label", "last_source")

sys.path.insert(0, HERE)
import stamp_updated  # noqa: E402  the script's own row finder, so the check reads the same spans


def a_row(rid, name, role, when):
    return {
        "id": rid, "name": name, "profile_url": "https://www.linkedin.com/in/" + rid,
        "branch_code": "CSE", "role": role, "career_status": "confirmed",
        "timeline": [{"kind": "work", "co": "Acme", "qual": role, "field": "", "from": "2010", "to": "now"}],
        "sources": [], "updated_at": when, "status": "verified", "status_label": "Verified",
        "last_source": "",
    }


def unstamped_row(rid, name, **last):
    """A row as a branch adds it: no stamp fields yet, and whatever member comes last."""
    row = {
        "id": rid, "name": name, "profile_url": "https://www.linkedin.com/in/" + rid,
        "branch_code": "CSE", "role": "Engineer", "career_status": "confirmed", "timeline": [],
    }
    row.update(last)
    return row


def nested_row(rid, name, role, when):
    """A row whose nested object carries every stamp field's name, ahead of the row's own."""
    row = a_row(rid, name, role, when)
    row["meta"] = {"last_source": "nested", "updated_at": "1999", "status": "nested",
                   "status_label": "Nested", "sources": [{"label": "nested"}]}
    return row


def nested_row_without_stamps(rid, name, role):
    """The same, on a row that has no stamp fields of its own yet."""
    row = unstamped_row(rid, name)
    row["role"] = role
    row["meta"] = {"last_source": "nested", "updated_at": "1999"}
    row["region_pin"] = True
    return row


class Repo:
    """A throwaway git repository holding one data file."""

    def __init__(self):
        self.path = tempfile.mkdtemp(prefix="stamp-scoped-")
        self.git("init", "-q", "-b", "main")
        # git needs an identity to commit; this is not an address, it is a label for the fixture
        self.git("config", "user.email", "stamp-scoped-test")
        self.git("config", "user.name", "Test")
        self.write([
            a_row("r1", "Alpha One", "Engineer", "2026-12-21T10:00:00+05:30"),
            a_row("r2", "Beta Two", "Manager", "2026-12-21T11:00:00+05:30"),
            a_row("r3", "Gamma Three", "Lead", "2026-12-21T12:00:00+05:30"),
        ])
        self.commit("base", "2026-12-21T09:00:00+05:30")

    def git(self, *args, env=None, check=True):
        return subprocess.run(["git", *args], cwd=self.path, check=check, env=env,
                              capture_output=True, text=True).stdout

    def file(self):
        return os.path.join(self.path, DATA)

    def write(self, rows):
        os.makedirs(os.path.dirname(self.file()), exist_ok=True)
        with open(self.file(), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")

    def text(self):
        with open(self.file(), encoding="utf-8") as fh:
            return fh.read()

    def rows(self):
        return json.loads(self.text())

    def commit(self, msg, when=None):
        """Commit with a fixed clock, so two commits never share a timestamp."""
        env = dict(os.environ)
        if when:
            env["GIT_COMMITTER_DATE"] = when
            env["GIT_AUTHOR_DATE"] = when
        self.git("add", "-A")
        self.git("commit", "-qm", msg, env=env)
        return self.git("show", "-s", "--format=%cI", "HEAD").strip()

    def edit(self, index, when=None, **changes):
        rows = self.rows()
        rows[index].update(changes)
        self.write(rows)
        return self.commit("change row %d" % (index + 1), when)

    def merge(self, branch, when):
        env = dict(os.environ)
        env["GIT_COMMITTER_DATE"] = when
        env["GIT_AUTHOR_DATE"] = when
        return self.git("merge", "-q", "--no-edit", branch, env=env, check=False)

    def stamp(self, *args):
        before = self.text()
        p = subprocess.run([sys.executable, SCRIPT, *args], cwd=self.path,
                           capture_output=True, text=True)
        return before, self.text(), p

    def close(self):
        shutil.rmtree(self.path, ignore_errors=True)


def moved(before_text, after_text):
    """Row names whose stamp fields differ, plus a byte check on every other row.

    Unchanged rows are compared as the file's own text, not as re-serialised objects: a
    run that reformatted a row without stamping it would still have rewritten it.
    """
    before, after = json.loads(before_text), json.loads(after_text)
    before_rows = [before_text[lo:hi] for lo, hi in stamp_updated.row_spans(before_text)]
    after_rows = [after_text[lo:hi] for lo, hi in stamp_updated.row_spans(after_text)]
    assert len(before_rows) == len(after_rows) == len(before) == len(after)
    names = [old["name"] for old, new in zip(before, after)
             if any(old.get(k) != new.get(k) for k in STAMPS)]
    for old, was, now in zip(before, before_rows, after_rows):
        if old["name"] not in names and was != now:
            raise AssertionError("%s was rewritten without being one of the moved rows" % old["name"])
    return names


class ScopedStamping(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_a_merge_does_not_stamp_rows_the_branch_did_not_change(self):
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        own = repo.edit(0, "2026-12-30T10:00:00+05:30",
                        role="Senior Engineer", sources=[{"label": "LinkedIn profile", "url": None}])
        repo.git("checkout", "-q", "main")
        repo.edit(2, "2026-12-30T11:00:00+05:30", caveat="touched on main")
        repo.git("checkout", "-q", "branch")
        merge_when = "2026-12-30T12:00:00+05:30"
        repo.merge("main", merge_when)

        before, after, p = repo.stamp()
        self.assertEqual(p.returncode, 0, p.stderr)
        json.loads(after)  # the whole file, not only the rows checked below
        self.assertEqual(moved(before, after), ["Alpha One"], p.stdout)
        self.assertIn("stamped 1 of 3", p.stdout)
        rows = {r["name"]: r for r in json.loads(after)}
        self.assertEqual(rows["Alpha One"]["last_source"], "LinkedIn profile")
        # the changed row keeps the time of the commit that changed it, not the merge's
        self.assertEqual(rows["Alpha One"]["updated_at"], own)
        self.assertNotEqual(rows["Alpha One"]["updated_at"], merge_when)
        # the two rows the branch did not touch keep the stamps they had on 21 December
        self.assertEqual(rows["Beta Two"]["updated_at"], "2026-12-21T11:00:00+05:30")
        self.assertEqual(rows["Gamma Three"]["updated_at"], "2026-12-21T12:00:00+05:30")
        self.assertNotEqual(rows["Gamma Three"]["updated_at"], merge_when)

    def test_two_rows_in_two_commits_each_take_their_own_commit(self):
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        first = repo.edit(0, "2026-12-30T10:00:00+05:30", role="Senior Engineer")
        second = repo.edit(1, "2026-12-30T11:00:00+05:30", role="Head of Ops")
        self.assertNotEqual(first, second)

        before, after, p = repo.stamp()
        self.assertEqual(p.returncode, 0, p.stderr)
        json.loads(after)
        self.assertEqual(sorted(moved(before, after)), ["Alpha One", "Beta Two"], p.stdout)
        self.assertIn("stamped 2 of 3", p.stdout)
        rows = {r["name"]: r for r in json.loads(after)}
        self.assertEqual(rows["Alpha One"]["updated_at"], first)
        self.assertEqual(rows["Beta Two"]["updated_at"], second)
        self.assertEqual(rows["Gamma Three"]["updated_at"], "2026-12-21T12:00:00+05:30")

    def test_nothing_is_written_when_the_branch_changes_nothing(self):
        before, after, p = self.repo.stamp()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(before, after)
        self.assertIn("nothing to stamp", p.stdout)

    def test_new_rows_end_in_a_value_that_is_not_a_string(self):
        """A row with no stamp fields takes them after whatever member it ends with.

        true, false, a number and null end without a quote, so the separator has to come
        from whether the object holds a member at all.
        """
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        added = [
            unstamped_row("n1", "Bool True", region_pin=True),
            unstamped_row("n2", "Bool False", region_pin=False),
            unstamped_row("n3", "Number Int", grad_year=2005),
            unstamped_row("n4", "Number Float", score=1.5),
            unstamped_row("n5", "Null Value", note=None),
            unstamped_row("n6", "String Value", tag="x"),
            unstamped_row("n7", "Array Value", aliases=["a", "b"]),
            unstamped_row("n8", "Object Value", meta={"a": 1}),
            unstamped_row("n9", "\u00c1lvaro \u00d1\u00fa\u00f1ez", tag="\u00ff"),
        ]
        repo.write(repo.rows() + added)
        repo.commit("add rows", "2026-12-30T10:00:00+05:30")

        before, after, p = repo.stamp()
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = json.loads(after)  # the file has to parse
        self.assertEqual(len(rows), 3 + len(added))
        self.assertIn("stamped %d of %d" % (len(added), 3 + len(added)), p.stdout)
        for row in rows:
            self.assertEqual(list(row).count("last_source"), 1, row["name"])
            if row["name"] in {r["name"] for r in added}:
                for field in STAMPS:
                    self.assertIn(field, row, "%s is missing %s" % (row["name"], field))
                self.assertEqual(row["status"], "verified", row["name"])
                self.assertEqual(row["updated_at"], "2026-12-30T10:00:00+05:30", row["name"])
        # and the rows that were already there are untouched
        self.assertEqual(moved(before, after), [r["name"] for r in added])

    def test_a_nested_key_is_never_the_one_written(self):
        """A nested object can carry the same key names; only the row's own member counts."""
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        rows = repo.rows()
        rows[0] = nested_row("r1", "Alpha One", "Senior Engineer", "2026-12-21T10:00:00+05:30")
        rows.append(nested_row_without_stamps("n1", "Nested Keys", "Engineer"))
        repo.write(rows)
        repo.commit("rows with nested keys", "2026-12-30T10:00:00+05:30")

        before, after, p = repo.stamp()
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = json.loads(after)
        self.assertIn("stamped 2 of 4", p.stdout)
        # the row that already had stamps keeps its nested object exactly as it was
        self.assertEqual(rows[0]["meta"], {"last_source": "nested", "updated_at": "1999", "status": "nested",
                                           "status_label": "Nested", "sources": [{"label": "nested"}]})
        self.assertEqual(rows[0]["updated_at"], "2026-12-30T10:00:00+05:30")
        self.assertEqual(rows[0]["status"], "verified")
        # and the row with no stamps of its own takes them at its own level, not inside meta
        new = [r for r in rows if r["name"] == "Nested Keys"][0]
        self.assertEqual(new["meta"], {"last_source": "nested", "updated_at": "1999"})
        for field in STAMPS:
            self.assertIn(field, new)
        self.assertEqual(new["updated_at"], "2026-12-30T10:00:00+05:30")
        self.assertEqual(new["last_source"], "")
        self.assertNotIn("nothing to stamp", p.stdout)

    def test_an_existing_stamp_field_holding_null_is_replaced(self):
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        rows = repo.rows()
        rows[0]["last_source"] = None
        repo.write(rows)
        repo.commit("null source", "2026-12-30T10:00:00+05:30")
        repo.edit(0, "2026-12-30T11:00:00+05:30", role="Senior Engineer")

        before, after, p = repo.stamp()
        self.assertEqual(p.returncode, 0, p.stderr)
        json.loads(after)
        row = json.loads(after)[0]
        first_row = after[stamp_updated.row_spans(after)[0][0]:stamp_updated.row_spans(after)[0][1]]
        self.assertEqual(row["last_source"], "")
        self.assertEqual(first_row.count('"last_source"'), 1, "the null was duplicated, not replaced")

    def test_a_row_changed_only_in_a_merge_commit_is_reported(self):
        """A conflict resolved in the merge leaves a row no branch commit explains."""
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        repo.edit(0, "2026-12-30T10:00:00+05:30", role="Head of Ops")
        repo.git("checkout", "-q", "main")
        repo.edit(0, "2026-12-30T11:00:00+05:30", role="Senior Engineer")
        repo.git("checkout", "-q", "branch")
        repo.merge("main", "2026-12-30T12:00:00+05:30")
        # resolve the conflict, and while resolving it also rewrite a row no branch commit touched
        repo.write([a_row("r1", "Alpha One", "Resolved In Merge", "2026-12-21T10:00:00+05:30"),
                    a_row("r2", "Beta Two", "Resolved Too", "2026-12-21T11:00:00+05:30"),
                    a_row("r3", "Gamma Three", "Lead", "2026-12-21T12:00:00+05:30")])
        repo.commit("merge main", "2026-12-30T12:00:00+05:30")

        before, after, p = repo.stamp()
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("only a merge commit changed them", p.stdout)
        self.assertIn("Beta Two", p.stdout)
        self.assertNotIn("Alpha One,", p.stdout)
        self.assertIn("stamped 1 of 3", p.stdout)
        self.assertNotIn("nothing to stamp", p.stdout)
        json.loads(after)  # whatever was written still parses

    def test_an_explicit_base_that_does_not_exist_fails(self):
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        repo.edit(0, "2026-12-30T10:00:00+05:30", role="Senior Engineer")

        before, after, p = repo.stamp("--base=no-such-ref")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no-such-ref", p.stderr + p.stdout)
        self.assertNotIn("nothing to stamp", p.stdout)
        self.assertEqual(before, after)

    def test_a_row_reverted_to_the_base_value_is_reported(self):
        """Changed, stamped, then put back: the stamps no longer describe the row."""
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        repo.edit(0, "2026-12-30T10:00:00+05:30", role="Senior Engineer")
        before, stamped, p = repo.stamp()
        self.assertEqual(p.returncode, 0, p.stderr)
        json.loads(stamped)
        repo.commit("stamped", "2026-12-30T11:00:00+05:30")
        kept = json.loads(stamped)[0]
        # put the row's data back to what the base has, keeping the stamps it was given
        rows = repo.rows()
        rows[0] = a_row("r1", "Alpha One", "Engineer", "2026-12-21T10:00:00+05:30")
        rows[0]["updated_at"] = kept["updated_at"]
        rows[0]["last_source"] = kept["last_source"]
        repo.write(rows)
        repo.commit("revert the data", "2026-12-30T12:00:00+05:30")

        before2, after2, p = repo.stamp()
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("their data matches the base but their stamps do not", p.stdout)
        self.assertIn("Alpha One", p.stdout)
        self.assertNotIn("nothing to stamp", p.stdout)
        json.loads(after2)
        self.assertEqual(before2, after2)

    def test_no_base_branch_resolving_is_an_error(self):
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        repo.edit(0, "2026-12-30T10:00:00+05:30", role="Senior Engineer")
        repo.git("branch", "-m", "main", "not-a-base")

        before, after, p = repo.stamp()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--base=", p.stdout)
        self.assertNotIn("nothing to stamp", p.stdout)
        self.assertEqual(before, after)

    def test_an_explicit_base_that_exists_is_used(self):
        repo = self.repo
        repo.git("checkout", "-q", "-b", "branch")
        repo.edit(0, "2026-12-30T10:00:00+05:30", role="Senior Engineer")
        repo.git("branch", "-m", "main", "upstream-main")

        before, after, p = repo.stamp("--base=upstream-main")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(moved(before, after), ["Alpha One"], p.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
