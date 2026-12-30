#!/usr/bin/env python3
"""Stamp each row with when it last changed, and how well it is sourced.

updated_at is read from git: only the rows this branch changed, against its merge base
with the base branch, are stamped, and each takes the timestamp of the last commit on the
branch that changed it. Every other row is left exactly as it is, byte for byte, so running
this on a branch never rewrites the file's other 225 rows and never lets a merge commit
stamp rows it did not touch. Nothing is typed by hand and the field stays right as the data
moves.

A row that only a merge commit changed has no commit of its own to take a time from: the
run names it and exits nonzero rather than passing it off as unchanged. So do a --base=
reference that does not exist, no base branch at all, and a row whose data is back to the
base's while its stamps are not.

status is derived from the row itself:
  verified     a branch, a LinkedIn profile URL, and a current role or a job
               history whose last job has ended
  unverified   everything else, shown as "Not verified"
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ALUMNI = "data/campuses/noida/2005/btech/alumni.json"
# Career histories were a separate file beside alumni.json until they moved into each row.
OLD_CAREERS = "careers.json"


STAMPS = ("updated_at", "status", "status_label", "last_source")
# Fields since removed from the data; dropping one is not a change to what is known about a person.
RETIRED = ("out_of_date",)


def git(*args):
    return subprocess.check_output(["git", *args], encoding="utf-8", stderr=subprocess.DEVNULL)


def row_key(name, url, shared):
    """What identifies a row from one revision to the next: its name, and for a
    name two people share, the profile URL too."""
    if name not in shared:
        return name
    return (name, (url or "").lower().replace("www.", "").rstrip("/"))


def shared_names(rows):
    names = [r.get("name") for r in rows]
    return {n for n in names if names.count(n) > 1}


def rows_by_key(rows, shared):
    return {row_key(r.get("name"), r.get("profile_url"), shared): r
            for r in rows if isinstance(r, dict) and r.get("name")}


def old_careers(revision, path, shared):
    """row key -> career fields from the separate file a past revision had; {} once it is gone."""
    beside = path.rsplit("/", 1)[0] + "/" + OLD_CAREERS
    try:
        people = json.loads(git("show", f"{revision}:{beside}"))["people"]
    except subprocess.CalledProcessError:
        return {}
    return {row_key(p.get("name"), p.get("url"), shared): {"career_status": p.get("status"), "current": p.get("current"),
                            "timeline": p.get("timeline")} for p in people}


def known(row):
    """What a row says about a person. An id, or where a photo is served from,
    is bookkeeping: only having a photo or not is a change to the person."""
    out = {k: v for k, v in row.items() if k not in STAMPS + RETIRED + ("id",)}
    if "photo_url" in out:
        out["photo_url"] = bool(out["photo_url"])
    return out


def rows_at(revision, path, shared):
    """The rows at a revision, without the fields this script writes; {} if the file is not there."""
    try:
        rows = rows_by_key(json.loads(git("show", f"{revision}:{path}")), shared)
    except subprocess.CalledProcessError:
        return {}
    careers = old_careers(revision, path, shared)
    return {n: known({**careers.get(n, {}), **r}) for n, r in rows.items()}


def stamps_at(revision, path, shared):
    """row key -> its stamp fields, so a row whose data went back to the base's is visible."""
    try:
        rows = rows_by_key(json.loads(git("show", f"{revision}:{path}")), shared)
    except subprocess.CalledProcessError:
        return {}
    return {n: tuple(r.get(f) for f in STAMPS) for n, r in rows.items()}


def source_label(source):
    return str(source.get("label") or source.get("url") or "").strip()


def sources_added(before, after):
    """The label of the one source the commit added, or "" when it added none or several."""
    seen = {source_label(s) for s in (before.get("sources") or []) if isinstance(s, dict)}
    new = [source_label(s) for s in (after.get("sources") or []) if isinstance(s, dict)]
    added = [label for label in new if label and label not in seen]
    return added[0] if len(added) == 1 else ""


def status_for(row):
    """The owner's rule, set on 23 December 2026.

    A row is verified when it has a branch, a LinkedIn profile URL and up to date
    career details: a current role, or a job history whose last job has ended.
    A link on its own is not enough. Every other row is not verified.
    """
    role = (row.get("role") or "").strip()
    if role.startswith(("Not stated", "Not shown", "Not named")):
        role = ""
    work = [t for t in row.get("timeline") or [] if t.get("kind") == "work"]
    # Only a history read from their own profile counts, and only when nothing
    # is still running and the latest job has a real end date.
    latest = max(work, key=lambda t: str(t.get("from") or ""), default=None)
    ended = (
        row.get("career_status") == "confirmed"
        and latest is not None
        and not any(str(t.get("to") or "").lower() == "now" for t in work)
        and re.fullmatch(r"\d{4}(-\d{2})?", str(latest.get("to") or "")) is not None
    )
    linked = "linkedin.com/in/" in (row.get("profile_url") or "").lower()
    if linked and (row.get("branch_code") or "").strip() and (role or ended):
        return "verified", "Verified"
    return "unverified", "Not verified"


def row_spans(text):
    """Start and end offset of every object in the file's top-level array, in file order.

    Rows are located by position, not by name: two people can share a name, and
    looking a row up by name would write one person's fields into the other's.
    """
    spans = []
    depth = 0
    start = None
    in_str = esc = in_array = False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "[" and not in_array:
            in_array = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                spans.append((start, i + 1))
    return spans


def merge_base(ref=None):
    """The commit this branch forked from, or None when there is no base to compare with.

    A ref can be named on the command line; otherwise the first of origin/main and main that
    exists is used. On the default branch itself the merge base is HEAD, which stamps nothing.
    """
    candidates = [ref] if ref else ["origin/main", "main", "master"]
    for name in candidates:
        if not name:
            continue
        try:
            return git("merge-base", "HEAD", name).strip()
        except subprocess.CalledProcessError:
            if ref:
                # a base named on the command line that does not resolve is a mistake to
                # report, not a reason to stamp nothing and say the branch changed nothing
                raise SystemExit("no such base reference: %s" % ref)
            continue
    return None


def changed_rows(base, shared):
    """row key -> (ISO timestamp, label of the source that change added, or "") for rows
    this branch changed since the merge base, taken from the commits on the branch.

    Only non-merge commits are read: a merge commit shows every row of the branch as
    changed against its first parent, which is how a merge used to stamp the whole file.
    """
    if not base:
        return {}, [], []
    head_rows = rows_at("HEAD", ALUMNI, shared)
    base_rows = rows_at(base, ALUMNI, shared)
    touched = {name for name, row in head_rows.items() if base_rows.get(name) != row}
    # a row whose data is back to the base's but whose stamps are not was changed and then
    # reverted: nothing to stamp, but its stamps no longer describe it, so it is named
    head_stamps, base_stamps = stamps_at("HEAD", ALUMNI, shared), stamps_at(base, ALUMNI, shared)
    reverted = sorted((n for n, row in head_rows.items()
                       if base_rows.get(n) == row and head_stamps.get(n) != base_stamps.get(n)), key=str)
    if not touched:
        return {}, [], reverted

    stamped = {}
    for sha in git("rev-list", "--no-merges", "--date-order", "--reverse", "%s..HEAD" % base).split():
        when = git("show", "-s", "--format=%cI", sha).strip()
        now = rows_at(sha, ALUMNI, shared)
        before = rows_at("%s^" % sha, ALUMNI, shared)
        for name in touched:
            row = now.get(name)
            if row is None or before.get(name) == row:
                continue
            stamped[name] = (when, sources_added(before.get(name) or {}, row))
    # a row changed only inside a merge commit has no commit of its own to take a time
    # from; it is reported rather than passed off as unchanged
    return stamped, sorted(touched - set(stamped), key=str), reverted


def members(obj):
    """(key, start, end) for each member of the row object itself, in file order.

    Read from the row's own level, so a nested object that happens to carry a key of
    the same name is never the one found or written.
    """
    out = []
    depth, i, n = 0, 0, len(obj)
    in_str = esc = reading_key = pending = False
    key = keystart = start = None
    while i < n:
        ch = obj[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
                if reading_key:
                    key = obj[keystart + 1:i]
                    reading_key = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            if depth == 1 and key is None and not pending:
                keystart = i
                reading_key = True
            elif depth == 1 and pending:
                start = i
                pending = False
        elif ch in "{[":
            if depth == 1 and pending:
                start = i
                pending = False
            depth += 1
        elif ch in "}]":
            if depth == 1 and start is not None:
                out.append((key, start, i))
                key = start = None
            depth -= 1
        elif depth == 1 and ch == ":" and key is not None:
            pending = True
        elif depth == 1 and ch == ",":
            if start is not None:
                out.append((key, start, i))
            key = start = None
            pending = False
        elif depth == 1 and pending and not ch.isspace():
            start = i
            pending = False
        i += 1
    # a value's span runs to the comma or brace that ends it; trim the space before it
    return [(k, lo, hi - (len(obj[lo:hi]) - len(obj[lo:hi].rstrip()))) for k, lo, hi in out]


def set_field(obj, key, value):
    """Write one field's value into a row object, keeping the file's own layout.

    The member is found at the row's own level, so a nested object carrying the same
    key, a field holding a number or null, and a value of any shape are all safe.
    """
    for name, lo, hi in members(obj):
        if name == key:
            return obj[:lo] + json.dumps(value) + obj[hi:]
    # the field is not there: add it beside its neighbours, matching the row's indentation
    indent = re.search(r'\n(\s*)"(?:id|name)":', obj)
    pad = indent.group(1) if indent else "  "
    tail = obj.rstrip()
    close = tail.rfind("}")
    body = tail[:close].rstrip()
    # a comma is needed when the object already holds a member. That is decided by the
    # object, not by the last value: true, false, a number and null end without a quote.
    sep = "," if body.lstrip().startswith("{") and body.lstrip()[1:].strip() else ""
    return body + sep + '\n%s"%s": %s\n%s}' % (pad, key, json.dumps(value), pad[:-2] if len(pad) >= 2 else "")


def main():
    ref = None
    if len(sys.argv) > 1 and sys.argv[1].startswith("--base="):
        ref = sys.argv[1].split("=", 1)[1]
    root = Path(git("rev-parse", "--show-toplevel").strip())
    alumni_path = root / ALUMNI
    alumni = json.loads(alumni_path.read_text(encoding="utf-8"))

    shared = shared_names(alumni)
    base = merge_base(ref)
    if not base:
        # no comparison was made, so a "nothing to stamp" answer here would be a false one
        print("no base branch resolved: nothing was compared. Name one with --base=REF")
        return 1
    alumni_when, unstamped, reverted = changed_rows(base, shared)

    # What this branch changed, and what it did not: only the first is written.
    todo, counts, missing = [], {}, []
    for row in alumni:
        key = row_key(row.get("name"), row.get("profile_url"), shared)
        here = alumni_when.get(key)
        if not here:
            continue
        if not here[0]:
            missing.append(row.get("name"))
            continue
        row["updated_at"] = here[0]
        # the source behind that change, when the commit that made it added exactly one
        row["last_source"] = here[1]
        slug, label = status_for(row)
        row["status"] = slug
        row["status_label"] = label
        counts[slug] = counts.get(slug, 0) + 1
        todo.append(row)

    if unstamped:
        print("not stamped, only a merge commit changed them: " + ", ".join(map(str, unstamped)))
    if reverted:
        print("not stamped, their data matches the base but their stamps do not: " + ", ".join(map(str, reverted)))
    if not todo:
        if not unstamped and not reverted:
            print("nothing to stamp: no row differs from the merge base")
        return 1 if (unstamped or reverted) else 0

    # write the fields back into the file text, and only into the rows this branch changed
    text = alumni_path.read_text(encoding="utf-8")
    spans = row_spans(text)
    if len(spans) != len(alumni):
        raise SystemExit("%s holds %d rows but %d objects" % (ALUMNI, len(alumni), len(spans)))
    by_identity = {id(row): (lo, hi) for (lo, hi), row in zip(spans, alumni)}
    for row in sorted(todo, key=lambda r: by_identity[id(r)][0], reverse=True):
        lo, hi = by_identity[id(row)]
        obj = text[lo:hi]
        for key in ("updated_at", "status", "status_label", "last_source"):
            obj = set_field(obj, key, row.get(key, ""))
        text = text[:lo] + obj + text[hi:]
    alumni_path.write_text(text, encoding="utf-8", newline="\n")
    if missing:
        print("not stamped, no commit on this branch changed them: " + ", ".join(missing))
    print("stamped", len(todo), "of", len(alumni), "rows:", counts)
    return 1 if (unstamped or reverted) else 0


if __name__ == "__main__":
    sys.exit(main())
