"""The head names the home page's atlas, marked high priority, and leaves the land to the script.

The land is a content-hashed SVG of its own, drawn behind the pins, and on a batch page it
is the largest thing that paints. It is preloaded by a small inline script that picks the
file the saved theme needs, with a noscript block naming both files for a visitor with
scripts off. That stays script-driven on purpose: two media-scoped links in the head were
measured fetching two land files when the saved theme disagreed with the device, and the
static hint bought nothing measurable when they agreed.

The home page's atlas is the hero, so its preload carries fetchpriority="high".

This checks the built HTML: the atlas preload is there with that attribute and names the
same hashed file the stylesheet points at; on a batch page the only land links are the two
inside the noscript block, one per colour scheme, each naming the stylesheet's own file; and
every file named is one the build publishes.

What these checks do not prove is what the browser then fetches. They read the markup, so
they cannot see the script choosing a file, and they would pass whether the page fetched one
land file or two. That is covered in a real browser by tests/e2e/preloads.spec.js, which
counts the land requests in each saved-theme and device-theme combination.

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
NOSCRIPT = re.compile(r"<noscript\b[^>]*>(.*?)</noscript>", re.S | re.I)


def head_of(page):
    text = open(page, encoding="utf-8").read()
    end = text.lower().find("</head>")
    return text[: end if end >= 0 else len(text)]


def links(html, predicate):
    return [tag for tag in LINK.findall(html) if predicate(tag)]


def attr(tag, name):
    m = re.search(r'\b%s="([^"]*)"' % re.escape(name), tag)
    return m.group(1) if m else None


def image_preloads(html):
    return links(html, lambda t: attr(t, "rel") == "preload" and attr(t, "as") == "image")


def published(url, site):
    return os.path.exists(os.path.join(site, url.lstrip("/")))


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

        sheet = links(home_head, lambda t: attr(t, "rel") == "stylesheet")
        if not sheet:
            print("FAIL: the home page names no stylesheet")
            return 1
        css = open(os.path.join(site, attr(sheet[0], "href").lstrip("/")), encoding="utf-8").read()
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
        elif not published(atlas, site):
            problems.append("the atlas preload names a file the build does not publish: %s" % atlas)

        # batch: no land link in the head itself; both live in the noscript block, one per scheme
        outside = image_preloads(NOSCRIPT.sub("", batch_head))
        if outside:
            problems.append("batch page preloads %d image(s) outside the noscript block, expected none: %s"
                            % (len(outside), outside))
        blocks = NOSCRIPT.findall(batch_head)
        if len(blocks) != 1:
            problems.append("batch page has %d noscript blocks in the head, expected 1" % len(blocks))
        else:
            inside = image_preloads(blocks[0])
            if len(inside) != 2:
                problems.append("the noscript block names %d land preloads, expected 2: %s"
                                % (len(inside), inside))
            else:
                by_media = {attr(t, "media"): t for t in inside}
                for media, url, name in (
                    ("(prefers-color-scheme: light)", light, "light"),
                    ("(prefers-color-scheme: dark)", dark, "dark"),
                ):
                    tag = by_media.get(media)
                    if tag is None:
                        problems.append("the noscript block has no land link for %s" % name)
                    elif attr(tag, "href") != url:
                        problems.append("the %s land link names %s, the stylesheet draws %s"
                                        % (name, attr(tag, "href"), url))
                    elif not published(url, site):
                        problems.append("the %s land link names a file the build does not publish" % name)

        if problems:
            print("FAIL")
            for p in problems:
                print("  " + p)
            return 1
        print("PASS: atlas preload with fetchpriority=high on home; the two land links sit in the "
              "noscript block, one per colour scheme, naming the stylesheet's own files")
        return 0
    finally:
        shutil.rmtree(site, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
