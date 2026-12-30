"""Every page's share picture is a file the build publishes.

baseof.html points og:image and twitter:image at preview/<campus>/<batch>/<slug>.png for a
profile, but not every profile has one of those files, so a link to those profiles showed
no picture at all. The site-wide og.png stands in where a profile has no preview of its own.

This builds the site and checks three things: every og:image and twitter:image that a page
names is a file the build publishes, a profile without a preview of its own falls back to
og.png, and a profile with one still uses it. It builds nothing else and generates no
image: the preview files belong to the owner.

Skipped, with a message, on a machine without hugo.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        a = dict(attrs)
        key = a.get("property") or a.get("name") or ""
        if key in ("og:image", "twitter:image") and a.get("content"):
            self.images.append((key, a["content"]))


def build(dest):
    return subprocess.run(
        ["hugo", "--quiet", "--destination", dest],
        cwd=ROOT, capture_output=True, text=True,
    )


def published_path(url, site):
    """The file a site-absolute URL points at, inside the built site."""
    path = unquote(urlsplit(url).path)
    return os.path.join(site, path.lstrip("/"))


def main():
    hugo = shutil.which("hugo")
    if not hugo:
        print("SKIP: hugo is not installed, so there is no build to check")
        return 0
    site = tempfile.mkdtemp(prefix="share-image-")
    try:
        r = build(site)
        if r.returncode != 0:
            print("FAIL: hugo failed\n" + (r.stderr or "")[-1500:])
            return 1

        missing = []
        fallback = []
        own = []
        checked = 0
        for root, _dirs, files in os.walk(site):
            for name in files:
                if not name.endswith(".html"):
                    continue
                page = os.path.join(root, name)
                with open(page, encoding="utf-8") as fh:
                    parser = Meta()
                    parser.feed(fh.read())
                if not parser.images:
                    continue
                is_profile = os.sep + "persons" + os.sep in page
                uses_fallback = False
                uses_own = False
                for key, url in parser.images:
                    checked += 1
                    target = published_path(url, site)
                    if not os.path.exists(target):
                        missing.append((os.path.relpath(page, site), key, url))
                    elif os.path.basename(target) == "og.png":
                        uses_fallback = True
                    else:
                        uses_own = True
                if is_profile:
                    # One entry per profile page, whichever tags it carries.
                    if uses_fallback:
                        fallback.append(os.path.relpath(page, site))
                    if uses_own:
                        own.append(os.path.relpath(page, site))

        problems = []
        if missing:
            problems.append(
                "%d share picture(s) point at a file the build does not publish:" % len(missing)
            )
            problems += ["  %s %s -> %s" % m for m in missing[:20]]
        if not os.path.exists(os.path.join(site, "og.png")):
            problems.append("the site-wide og.png is not published, so the fallback is a broken link")
        if not fallback:
            problems.append("no profile fell back to og.png, so the fallback is untested here")
        if not own:
            problems.append("no profile used its own preview, so a preview would never be used")

        if problems:
            print("FAIL:\n" + "\n".join(problems))
            return 1
        print(
            "OK: %d share picture tags across the build all point at published files; "
            "%d profiles use their own preview, %d fall back to og.png"
            % (checked, len(own), len(fallback))
        )
        return 0
    finally:
        shutil.rmtree(site, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
