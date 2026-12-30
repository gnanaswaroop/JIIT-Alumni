"""Every page's share picture is a file the build publishes.

A profile's share picture is the row's own photo under static/photos/, which the page
already serves, and the site-wide og.png stands in where the row has none. No card image is
made per person, so nothing under preview/ may be named.

This builds the site and checks four things: every og:image and twitter:image a page names
is a file the build publishes, a profile with a photo names that photo as a JPEG with no
width and height claimed for it, a profile without one names og.png with its real
dimensions, and no page names a preview card.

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
        self.tags = {}

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        a = dict(attrs)
        key = a.get("property") or a.get("name") or ""
        if key in ("og:image", "twitter:image", "og:image:type", "twitter:card",
                   "og:image:width", "og:image:height") and a.get("content"):
            self.tags.setdefault(key, a["content"])


def published_path(url, site):
    """The file a site-absolute URL points at, inside the built site."""
    return os.path.join(site, unquote(urlsplit(url).path).lstrip("/"))


def main():
    if not shutil.which("hugo"):
        print("SKIP: hugo is not installed, so there is no build to check")
        return 0

    site = tempfile.mkdtemp(prefix="share-image-")
    try:
        r = subprocess.run(["hugo", "--quiet", "--destination", site],
                           cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            print("FAIL: hugo failed\n" + (r.stderr or "")[-1500:])
            return 1

        missing, cards, wrong_type, wrong_dims, wrong_card = [], [], [], [], []
        with_photo, with_default = [], []
        checked = 0

        for root, _dirs, files in os.walk(site):
            for name in files:
                if not name.endswith(".html"):
                    continue
                page = os.path.join(root, name)
                rel = os.path.relpath(page, site)
                with open(page, encoding="utf-8") as fh:
                    parser = Meta()
                    parser.feed(fh.read())
                tags = parser.tags
                if "og:image" not in tags:
                    continue
                checked += 1
                for key in ("og:image", "twitter:image"):
                    url = tags.get(key)
                    if not url:
                        continue
                    if not os.path.exists(published_path(url, site)):
                        missing.append((rel, key, url))
                    if "/preview/" in url:
                        cards.append((rel, key, url))

                is_profile = os.sep + "persons" + os.sep in page
                if not is_profile:
                    continue
                image = tags["og:image"]
                if "/photos/" in image:
                    with_photo.append(rel)
                    if tags.get("og:image:type") != "image/jpeg":
                        wrong_type.append((rel, image, tags.get("og:image:type")))
                    if tags.get("twitter:card") != "summary":
                        wrong_card.append((rel, image, tags.get("twitter:card")))
                    if "og:image:width" in tags or "og:image:height" in tags:
                        wrong_dims.append((rel, image, tags.get("og:image:width"),
                                           tags.get("og:image:height")))
                else:
                    with_default.append(rel)
                    if tags.get("og:image:type") != "image/png":
                        wrong_type.append((rel, image, tags.get("og:image:type")))
                    if tags.get("twitter:card") != "summary_large_image":
                        wrong_card.append((rel, image, tags.get("twitter:card")))
                    if (tags.get("og:image:width"), tags.get("og:image:height")) != ("1200", "630"):
                        wrong_dims.append((rel, image, tags.get("og:image:width"),
                                           tags.get("og:image:height")))

        problems = []
        if missing:
            problems.append("%d share picture(s) name a file the build does not publish:" % len(missing))
            problems += ["  %s %s -> %s" % m for m in missing[:20]]
        if cards:
            problems.append("%d share picture(s) name a preview card, which no longer exists:" % len(cards))
            problems += ["  %s %s -> %s" % m for m in cards[:20]]
        if wrong_type:
            problems.append("%d page(s) give the wrong og:image:type:" % len(wrong_type))
            problems += ["  %s %s -> %s" % m for m in wrong_type[:10]]
        if wrong_dims:
            problems.append("%d page(s) claim the wrong dimensions:" % len(wrong_dims))
            problems += ["  %s %s -> %sx%s" % m for m in wrong_dims[:10]]
        if wrong_card:
            problems.append("%d page(s) give the wrong twitter:card for their picture:" % len(wrong_card))
            problems += ["  %s %s -> %s" % m for m in wrong_card[:10]]
        if not os.path.exists(os.path.join(site, "og.png")):
            problems.append("the site-wide og.png is not published, so the fallback is a broken link")
        if not with_photo:
            problems.append("no profile used its own photo, so the photo path is untested here")
        if not with_default:
            problems.append("no profile fell back to og.png, so the fallback is untested here")

        if problems:
            print("FAIL:\n" + "\n".join(problems))
            return 1
        print("OK: %d pages name a published share picture; %d profiles use their own photo "
              "as a JPEG with no size claimed and the small card, %d fall back to og.png at "
              "1200x630 with the wide card; no page names a preview card"
              % (checked, len(with_photo), len(with_default)))
        return 0
    finally:
        shutil.rmtree(site, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
