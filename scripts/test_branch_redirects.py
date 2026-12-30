#!/usr/bin/env python3
"""Checks the built site's branch addresses against the data it was built from.

A branch page's address is its code, and every other name the branch has carried is
published as a redirect to it. Two things can go wrong that no reading of the data
alone would show: a redirect can point at a branch page the course does not have,
and a name can fold to another branch's address and displace that branch's page.

So this builds the site from a copy of the data with a second course added, one that
offers only some of the year's codes, and reads the output. Standard library only,
plus the `hugo` on PATH; the test is skipped, with a message, when hugo is not
installed, so the rest of the suite still runs on a machine without it.

Run: python3 -I scripts/test_branch_redirects.py
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUGO = shutil.which("hugo")


def redirects(site):
    """Every built redirect page, as (path, target) with both as site-relative paths."""
    found = []
    for dirpath, _dirnames, filenames in os.walk(site):
        if "index.html" not in filenames:
            continue
        path = os.path.join(dirpath, "index.html")
        with open(path, encoding="utf-8") as fh:
            head = fh.read(2000)
        if 'http-equiv="refresh"' not in head:
            continue
        marker = 'rel="canonical" href="'
        start = head.find(marker)
        if start == -1:
            continue
        target = head[start + len(marker):].split('"', 1)[0]
        found.append((os.path.relpath(dirpath, site), target))
    return found


@unittest.skipIf(HUGO is None, "hugo is not installed, so the site cannot be built here")
class BranchRedirectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="branch-redirects-")
        # The real data, plus a course that offers only CSE.
        data = os.path.join(cls.tmp, "data")
        shutil.copytree(os.path.join(ROOT, "data"), data)
        year = os.path.join(data, "campuses", "noida", "2005")
        with open(os.path.join(year, "btech", "alumni.json"), encoding="utf-8") as fh:
            rows = json.load(fh)
        pick = [row for row in rows if row.get("branch_code") == "CSE"][:2]
        assert pick, "the fixture needs two CSE rows to copy"
        for row in pick:
            row["id"] = row["id"] + "x"
            row["name"] = row["name"] + " M"
            row.pop("slug", None)
        course = os.path.join(year, "mtech")
        os.makedirs(course)
        with open(os.path.join(course, "course.json"), "w", encoding="utf-8") as fh:
            json.dump({"label": "M.Tech"}, fh)
        with open(os.path.join(course, "alumni.json"), "w", encoding="utf-8") as fh:
            json.dump(pick, fh, indent=2, ensure_ascii=False)

        # hugo has no flag for the data directory, so it is chosen with a second config
        # file: hugo merges the configs it is given, and the later one wins.
        override = os.path.join(cls.tmp, "data-dir.toml")
        with open(override, "w", encoding="utf-8") as fh:
            fh.write('dataDir = "%s"\n' % data)
        cls.site = os.path.join(cls.tmp, "site")
        done = subprocess.run(
            [HUGO, "--source", ROOT, "--config", "hugo.toml,%s" % override,
             "--destination", cls.site, "--quiet", "--baseURL", "https://example.invalid/"],
            capture_output=True, text=True,
        )
        if done.returncode != 0:
            raise AssertionError("hugo failed:\n%s" % (done.stderr or done.stdout))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_every_redirect_lands_on_a_page_that_exists(self):
        found = redirects(self.site)
        self.assertTrue(found, "no redirect pages were built at all")
        for path, target in found:
            landing = os.path.join(self.site, target.strip("/"), "index.html")
            self.assertTrue(
                os.path.isfile(landing),
                "%s redirects to %s, which the build does not publish" % (path, target),
            )

    def test_a_course_gets_only_the_addresses_of_the_branches_it_offers(self):
        course = os.path.join(self.site, "noida", "2005", "mtech")
        self.assertTrue(os.path.isdir(course), "the fixture course was not built")
        # The course has CSE rows only, so its own branch page and CSE's names are there.
        self.assertTrue(os.path.isdir(os.path.join(course, "cse")))
        self.assertTrue(os.path.isdir(os.path.join(course, "computer-science")))
        # A code the course does not use has no page here, and must not be given an
        # address that would land on the not-found page.
        for absent in ("ece", "it", "electronics-and-electrical", "electronics-and-communication",
                       "information-technology"):
            self.assertFalse(
                os.path.exists(os.path.join(course, absent)),
                "%s is published for a course that has no %s rows" % (absent, absent),
            )


if __name__ == "__main__":
    unittest.main()
