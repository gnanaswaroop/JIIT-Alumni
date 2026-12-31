"""The page head names the map's land and the home page's atlas before the stylesheet does.

The land is a content-hashed SVG of its own, drawn behind the pins, and on a batch page it
is the largest thing that paints. The head therefore preloads it: one link for the device's
light colour scheme and one for its dark scheme, each scoped by media so only the matching
one is fetched, and a small script keeps exactly one of them when a saved theme disagrees
with the device. The home page's atlas is the hero, so its preload carries
fetchpriority="high".

These links used to sit inside a noscript block, which only a visitor with scripts off ever
saw. This checks the built HTML: that the preloads are there with those attributes, that
they are outside any noscript, that each names the same hashed file the stylesheet points
at, and that the file it names is one the build publishes.

What these checks do not prove is what the browser then fetches. They read the markup, so
they cannot see the script deciding between the two links, and they would pass if a browser
asked for both files. That is covered in a real browser by tests/e2e/preloads.spec.js,
which counts the land requests in each saved-theme and device-theme combination.

Skipped, with a message, on a machine without hugo.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = "index.html"
BATCH = os.path.join("noida", "2005", "index.html")
LAND = re.compile(r"--land-img:url\(([^)]+)\)")
ATLAS = re.compile(r"--land-img-atlas:url\(([^)]+)\)")
LINK = re.compile(r"<link\b[^>]*>", re.I)


def head_of(page):
    text = open(page, encoding="utf-8").read()
    end = text.lower().find("</head>")
    return text[: end if end >= 0 else len(text)]


def links(head, predicate):
    return [tag for tag in LINK.findall(head) if predicate(tag)]


def attr(tag, name):
    m = re.search(r'\b%s="([^"]*)"' % re.escape(name), tag)
    return m.group(1) if m else None


def image_preloads(head):
    return links(head, lambda t: attr(t, "rel") == "preload" and attr(t, "as") == "image")


def main():
    if not shutil.which("hugo"):
        print("SKIP: hugo is not installed, so there is no build to check")
        return 0

    site = tempfile.mkdtemp(prefix="preloads-")
    problems = []
    try:
        r = subprocess.run(["hugo", "--quiet", "--destination", site],
                           cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            print("FAIL: hugo failed\n" + (r.stderr or "")[-1500:])
            return 1

        home_head = head_of(os.path.join(site, HOME))
        batch_head = head_of(os.path.join(site, BATCH))

        # the stylesheet the page loads, and the two land addresses it points at
        sheet = links(home_head, lambda t: attr(t, "rel") == "stylesheet")
        if not sheet:
            print("FAIL: the home page names no stylesheet")
            return 1
        css_path = os.path.join(site, attr(sheet[0], "href").lstrip("/"))
        css = open(css_path, encoding="utf-8").read()
        light, dark = LAND.findall(css)[0], LAND.findall(css)[-1]
        atlas = ATLAS.findall(css)[0]

        # home: one image preload, the atlas, marked high
        home_images = image_preloads(home_head)
        if len(home_images) != 1:
            problems.append("home page has %d image preloads, expected 1: %s"
                            % (len(home_images), home_images))
        elif attr(home_images[0], "href") != atlas:
            problems.append("home page preloads %s, the stylesheet draws %s"
                            % (attr(home_images[0], "href"), atlas))
        elif attr(home_images[0], "fetchpriority") != "high":
            problems.append("the atlas preload does not carry fetchpriority=\"high\": %s"
                            % home_images[0])

        # batch: the two land files, one per colour scheme, each scoped by media
        batch_images = image_preloads(batch_head)
        if len(batch_images) != 2:
            problems.append("batch page has %d image preloads, expected 2: %s"
                            % (len(batch_images), batch_images))
        else:
            by_media = {attr(t, "media"): t for t in batch_images}
            for media, url, name in (
                ("(prefers-color-scheme: light)", light, "light"),
                ("(prefers-color-scheme: dark)", dark, "dark"),
            ):
                tag = by_media.get(media)
                if tag is None:
                    problems.append("batch page has no land preload for %s" % name)
                elif attr(tag, "href") != url:
                    problems.append("the %s land preload names %s, the stylesheet draws %s"
                                    % (name, attr(tag, "href"), url))
                elif not os.path.exists(os.path.join(site, attr(tag, "href").lstrip("/"))):
                    problems.append("the %s land preload names a file the build does not publish"
                                    % name)

        # nothing preloaded may sit inside a noscript block, on any page
        inside = []
        for root, _dirs, files in os.walk(site):
            for name in files:
                if not name.endswith(".html"):
                    continue
                page = os.path.join(root, name)
                head = head_of(page)
                for block in re.findall(r"<noscript\b[^>]*>(.*?)</noscript>", head, re.S | re.I):
                    if "rel=\"preload\"" in block:
                        inside.append(os.path.relpath(page, site))
                        break
        if inside:
            problems.append("%d page(s) still preload inside a noscript block: %s"
                            % (len(inside), inside[:5]))

        if problems:
            print("FAIL")
            for p in problems:
                print("  " + p)
            return 1
        print("PASS: atlas preload with fetchpriority=high on home; light and dark land "
              "preloads on batch pages, outside noscript, naming the stylesheet's own files")
        return 0
    finally:
        shutil.rmtree(site, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
