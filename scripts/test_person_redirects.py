"""Every old profile address points at the row's own page.

A row whose name was corrected takes a new slug, so an address built from the old name
stops existing. data/redirects/persons.json lists those addresses and the page each one
now belongs to; content/_content.gotmpl turns each into a page with the redirect layout.

This builds the site and checks, for every entry, that the old address is published, that
it carries noindex, that its canonical address and its refresh both name the row's page,
and that the row's page is published. It also checks that no old address is a live profile
page, since a redirect would then hide a real profile.

Skipped, with a message, on a machine without hugo.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "redirects", "persons.json")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def main():
    hugo = shutil.which("hugo")
    if not hugo:
        print("SKIP: hugo is not installed, so there is no build to check")
        return 0

    if not os.path.exists(DATA):
        print("FAIL: data/redirects/persons.json is missing, so no old address redirects")
        return 1
    entries = json.loads(read(DATA))
    if not entries:
        print("FAIL: data/redirects/persons.json lists no old addresses")
        return 1

    site = tempfile.mkdtemp(prefix="person-redirects-")
    try:
        r = subprocess.run(["hugo", "--quiet", "--destination", site],
                           cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            print("FAIL: hugo failed\n" + (r.stderr or "")[-1500:])
            return 1

        problems = []
        for entry in entries:
            old = "/%s/%s/persons/%s/" % (entry["campus"], entry["batch"], entry["from"])
            new = "/%s/%s/persons/%s/" % (entry["campus"], entry["batch"], entry["to"])
            old_file = os.path.join(site, old.strip("/"), "index.html")
            new_file = os.path.join(site, new.strip("/"), "index.html")

            if not os.path.exists(new_file):
                problems.append("%s points at %s, which the build does not publish" % (old, new))
            if not os.path.exists(old_file):
                problems.append("%s is not published, so the old address still 404s" % old)
                continue

            page = read(old_file)
            if not re.search(r'<meta name="robots" content="noindex">', page):
                problems.append("%s carries no noindex" % old)
            canonical = re.search(r'<link rel="canonical" href="([^"]+)">', page)
            if not canonical or canonical.group(1) != new:
                problems.append("%s has canonical %s, not %s"
                                % (old, canonical.group(1) if canonical else "none", new))
            refresh = re.search(r'<meta http-equiv="refresh" content="0; url=([^"]+)">', page)
            if not refresh or refresh.group(1) != new:
                problems.append("%s refreshes to %s, not %s"
                                % (old, refresh.group(1) if refresh else "nothing", new))
            if re.search(r'class="row"', page):
                problems.append("%s is a live profile page as well as a redirect" % old)

        if problems:
            print("FAIL:\n" + "\n".join("  " + p for p in problems))
            return 1
        print("OK: %d old profile address(es) redirect to a published page, each with "
              "noindex and the row's page as its canonical address" % len(entries))
        return 0
    finally:
        shutil.rmtree(site, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
