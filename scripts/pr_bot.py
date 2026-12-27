#!/usr/bin/env python3
"""The automatic pull request check: decide, then act. It holds no AI key.

  pr_bot.py assess   Read-only. Runs check_pr.py and pr_policy.py and prints
                     the decision.
  pr_bot.py act      Holds the write token and never reads the pull request's
                     files. Comments and labels, asks the owner (and, for code,
                     CodeRabbit) where needed, and for a pull request allowed
                     to merge waits for every check, then merges at the exact
                     commit that was checked and starts the site deploy.

Both run from a checkout of main, started by a workflow_run event once the PR
build check finishes (see .github/workflows/pr-review.yml), so a pull request
cannot change how it is judged. "act" also sets the pr-review commit status.

The decision:
Every pull request goes through Claude's review. CI runs first; Claude reviews only
once the checks are green, and leaves a comment that either lists what to fix (for the
coding agent) or carries the ready-to-merge note for the exact head commit.

- owner:    merged here once Claude's note says ready and every check is green.
- data from anyone else, with every fixed check clean, and site code from
            the owner's coding agent (templates, page scripts, styles, content,
            data, tests): labelled needs-claude-review, and merged here only once
            Claude's review comment says the exact head commit is ready to merge
            and every CI check is green. Nothing of theirs merges before Claude
            has reviewed it.
- workflow files (.github/workflows/, except the review's own pr-review.yml and
            pr-checks.yml) from the owner, the coding agent or Dependabot, and
            Dependabot's dependency updates: merged here once Claude's note says
            ready and every check is green. GitHub lets the Actions token merge a
            change to a workflow file only with the optional MERGE_TOKEN secret.
- any other code from anyone else, and anything touching scripts, the review's own
            workflows, the review setup, dependencies or the build config: labelled
            needs-owner. Never merged automatically.
- anything the pattern check or pr_policy.py stops: blocked or
  changes-requested.
"""
import base64
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_pr  # noqa: E402
import pr_policy  # noqa: E402

OWNER_LOGIN = "gnanaswaroop"
MARKER = "<!-- pr-review-bot -->"
LABELS = {"merge": "auto-merge", "owner": "needs-owner", "changes": "changes-requested", "blocked": "blocked",
          "review": "needs-review", "claude": "needs-claude-review"}
REQUIRED_CHECKS = {"build-and-check-links", "e2e", "analyze"}
OWN_CHECK_PREFIX = "pr-review"
FINE = {"success", "neutral", "skipped"}
WAIT_SECONDS = 38 * 60


# ----------------------------------------------------------------- deciding

def decide(who, draft, pattern_ok, policy):
    """Returns (action, reasons). Fixed rules only: no AI runs here and no key is
    held. Claude's model review runs outside GitHub (REVIEW_RULES.md)."""
    if draft:
        return "skip", ["draft: reviewed when it is marked ready"]
    if not pattern_ok:
        return "blocked", ["the pattern check found something against REVIEW_RULES.md"]
    setup = review_setup_files(policy)
    core = [p for p in setup if not claude_workflow(p)]
    if core:
        # The review's own rules, prompts and workflows: the owner reviews these by hand,
        # whoever opened the pull request, so that no change can rewrite its own review.
        reasons = ["changes how pull requests are reviewed, so the owner reviews it by hand: "
                   + ", ".join(core[:8]) + (" and more" if len(core) > 8 else "")]
        return "owner", reasons + list(policy["problems"])
    files = policy.get("code_files", [])
    if setup or who == "dependabot":
        # Other workflow files, and Dependabot's updates: Claude's review decides, as the
        # owner asked on 27 Dec 2026. Anything else beside them keeps its usual rule.
        def reviewable(f):
            return claude_workflow(f) or (who != "dependabot" and claude_reviewable(f)) \
                or (who == "dependabot" and bool(check_pr.DEPENDENCY.search(f)) and not LOW_RISK_EXCLUDED.search(f))
        if who in ("owner", "known", "dependabot") and not policy["problems"] and files and all(map(reviewable, files)):
            return "claude", ["workflow or dependency update: merges once Claude's review says this exact commit is "
                              "ready to merge and every check is green: " + ", ".join(files[:8])
                              + (" and more" if len(files) > 8 else "")]
        reasons = ["changes code or config, so the owner decides: " + ", ".join(files[:8])
                   + (" and more" if len(files) > 8 else "")]
        return "owner", reasons + list(policy["problems"])
    if who == "owner":
        if policy["problems"]:
            return "changes", list(policy["problems"])
        return "claude", ["opened by the owner: merges once Claude's review says this exact commit is ready "
                          "to merge and every check is green"]
    if policy["category"] == "code":
        files = policy["code_files"]
        if who == "known" and not policy["problems"] and all(
                claude_reviewable(f) or (LOW_RISK.match(f) and not LOW_RISK_EXCLUDED.search(f)) for f in files):
            return "claude", ["site code from the owner's coding agent: merges once Claude's review passes this exact "
                              "commit and every check is green: " + ", ".join(files[:8])
                              + (" and more" if len(files) > 8 else "")]
        reasons = ["changes code or config, so the owner decides: " + ", ".join(files[:8])
                   + (" and more" if len(files) > 8 else "")]
        return "owner", reasons + list(policy["problems"])
    if policy["problems"]:
        return "changes", list(policy["problems"])
    return "claude", ["data only and every fixed check is clean: merges once Claude's review says this exact "
                      "commit is ready to merge and CI is green"]


# Stylesheets and Markdown pages: with the site code below, what the owner's coding agent
# may merge once Claude's review passes it. Scripts, dependencies, workflows, the build
# config and the review setup stay with the owner, and so does code from an unknown account.
LOW_RISK = re.compile(r"^(?:assets/css/[A-Za-z0-9_./-]+\.css|content/[A-Za-z0-9_./-]+\.md|[A-Za-z0-9_-]+\.md)$")
LOW_RISK_EXCLUDED = re.compile(r"(?:^|/)\.\.?(?:/|$)")


# Site code the owner's coding agent may merge once Claude's review has passed the exact
# commit: templates, page scripts, styles, content, data and the end-to-end tests. Anything
# outside these folders, the build config (hugo.toml and the like), dependencies, and the
# review setup (.github/, scripts/, rule files) stay with the owner.
CLAUDE_REVIEWABLE = re.compile(r"^(?:layouts|assets|content|data|i18n|archetypes|static|tests)/[A-Za-z0-9_./-]+$")
OWNER_KEPT = re.compile(r"(?i)^static/(?:CNAME|_headers|_redirects)$")


# Workflow files Claude's review may pass. The two the review itself runs on stay with the
# owner: the build check that starts it and the review job.
WORKFLOW_FILE = re.compile(r"^\.github/workflows/[A-Za-z0-9_-]+\.ya?ml$")
REVIEW_WORKFLOWS = re.compile(r"^\.github/workflows/(?:pr-review|pr-checks)\.ya?ml$")
DEPENDABOT_ID = 49699333


def claude_workflow(path):
    return bool(WORKFLOW_FILE.match(path)) and not REVIEW_WORKFLOWS.match(path)


def claude_reviewable(path):
    return bool(CLAUDE_REVIEWABLE.match(path)) and not LOW_RISK_EXCLUDED.search(path) \
        and not OWNER_KEPT.match(path) and not check_pr.PROTECTED.search(path) and not check_pr.DEPENDENCY.search(path)


# Claude's verdict, left in its review comment on the pull request from the owner's account
# (Claude posts through it with the Claude GitHub App): <!-- claude-review {"head_sha":
# "<40 hex>", "verdict": "pass"} --> when ready to merge, or "changes" when not, with what to
# fix in the comment's text for the coding agent. Only the newest note for the exact head
# commit counts, so a new push waits for a new review.
CLAUDE_NOTE = re.compile(r"<!--\s*claude-review\s+(\{[^<>]{0,300}\})\s*-->")


def claude_notes(number):
    """Every claude-review note the owner's account left on the pull request, oldest first,
    as (head_sha, verdict). A note from any other account counts for nothing."""
    notes = []
    for page in range(1, 6):
        _, comments = api("GET", f"issues/{number}/comments?per_page=100&page={page}")
        for c in comments or []:
            if (c.get("user") or {}).get("id") != pr_policy.OWNER_ID:
                continue
            for found in CLAUDE_NOTE.finditer(c.get("body") or ""):
                try:
                    note = json.loads(found.group(1))
                except ValueError:
                    continue
                if isinstance(note, dict) and isinstance(note.get("head_sha"), str) \
                        and note.get("verdict") in ("pass", "changes"):
                    notes.append((note["head_sha"], note["verdict"]))
        if not comments or len(comments) < 100:
            break
    return notes


def claude_verdict(number, head):
    """'pass', 'changes' or '' from the newest note for this exact commit. A note for an
    older commit counts for nothing, so a push after a pass waits for a new review."""
    latest = ""
    for sha, verdict in claude_notes(number):
        if sha == head:
            latest = verdict
    return latest


# One status comment per pull request, edited in place as it moves through the review flow,
# so anyone opening it sees where it stands and what comes next.
STATUS_MARK = "<!-- pr-review-flow -->"
FLOW_NODES = [
    ("opened", "Pull request opened"),
    ("tests", "Tests run and turn green"),
    ("waiting", "Waiting for Claude's review (hourly)"),
    ("review", "Claude reviews the latest commit"),
    ("fix", "Coding agent fixes what the review asked"),
    ("ready", "Ready note for this commit: merging on green"),
    ("merged", "Merged"),
    ("owner", "Owner reviews by hand"),
]
# stage -> (nodes done, current node, current is a failure, the line under the chart)
FLOW_STAGES = {
    "tests_running": ({"opened"}, "tests", False, "Tests are running on this commit."),
    "tests_failed": ({"opened"}, "tests", True, "A check failed on this commit. The author fixes it and pushes again."),
    "waiting": ({"opened", "tests"}, "waiting", False, "Checks are green. Claude reviews it in the next review cycle."),
    "rereview": ({"opened", "tests"}, "waiting", False,
                 "New commits since Claude's last review. Claude re-reviews the whole pull request at this commit "
                 "in the next cycle, checking each earlier comment."),
    "changes": ({"opened", "tests", "waiting", "review"}, "fix", False,
                "Claude's review asked for changes on this commit. The coding agent fixes them, and the next push "
                "goes back through tests and review."),
    "blocked": ({"opened"}, "fix", True, "The automatic checks asked for changes. See the review comment."),
    "ready": ({"opened", "tests", "waiting", "review"}, "ready", False,
              "Claude's review says this commit is ready. It merges once every check is still green."),
    "merged": ({"opened", "tests", "waiting", "review", "ready", "merged"}, "", False, "Merged."),
    "owner": ({"opened"}, "owner", False,
              "This changes scripts, the build or the review setup, so the owner reviews and merges it by hand."),
}


def flow_body(stage, head, note="", now=None):
    """The status comment for a stage: a chart with the current step marked, a checklist,
    the head commit and when it was last updated."""
    done, current, failed, line = FLOW_STAGES[stage]
    edges = ["  opened[Opened] --> tests[Tests green]", "  tests --> waiting[Waiting for review]",
             "  waiting --> review[Claude reviews latest commit]", "  review -->|changes| fix[Coding agent fixes]",
             "  fix -->|new commits| tests", "  review -->|ready| ready[Ready note]", "  ready --> merged[Merged]",
             "  opened -.->|scripts, build, review setup| owner[Owner reviews]"]
    chart = ["```mermaid", "flowchart LR", *edges,
             "  classDef done fill:#d1fae5,stroke:#059669,color:#064e3b",
             "  classDef current fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:3px",
             "  classDef failed fill:#fee2e2,stroke:#dc2626,color:#7f1d1d,stroke-width:3px"]
    if done:
        chart.append("  class " + ",".join(n for n, _ in FLOW_NODES if n in done) + " done")
    if current:
        chart.append(f"  class {current} {'failed' if failed else 'current'}")
    chart.append("```")
    checks = []
    for node, label in FLOW_NODES:
        if node == "owner" and stage != "owner":
            continue
        if node in ("fix",) and stage not in ("changes", "blocked"):
            continue
        mark = "✅" if node in done else ("❌" if node == current and failed else ("🔶" if node == current else "⬜"))
        checks.append(f"- {mark} {label}")
    when = (now or time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()))
    lines = [STATUS_MARK, "### Review status", "", line]
    if note:
        lines.append(f"\n{clean(note)}")
    lines += ["", *chart, "", *checks, "", f"<sub>Latest commit `{head[:12]}`, updated {when}. "
              "This comment is edited in place as the pull request moves.</sub>"]
    return "\n".join(lines)


def set_flow(number, stage, head, note=""):
    """Creates the status comment, or edits the one this workflow already left."""
    body = flow_body(stage, head, note)
    _, comments = api("GET", f"issues/{number}/comments?per_page=100")
    for c in comments or []:
        if (c.get("user") or {}).get("login") == "github-actions[bot]" and STATUS_MARK in (c.get("body") or ""):
            api("PATCH", f"issues/comments/{c['id']}", {"body": body})
            return
    api("POST", f"issues/{number}/comments", {"body": body})


def wait_for_checks(number, head, run_id):
    """('green'|'red'|'wait'|'moved', detail) once every check finishes, the time runs out,
    or the pull request moves to another commit."""
    deadline = time.time() + WAIT_SECONDS
    while True:
        state, detail = check_state(head, run_id)
        if state != "wait" or time.time() > deadline:
            return state, detail
        time.sleep(30)
        _, now = api("GET", f"pulls/{number}")
        if not now or now["head"]["sha"] != head or now["state"] != "open":
            return "moved", ""


PROTECTED_RULE = "change to workflows, scripts or review rules"


def only_protected_paths(check_output):
    """True when every blocking finding is a change to a protected path."""
    errors = [line for line in check_output.splitlines() if line.startswith("::error")]
    return bool(errors) and all(PROTECTED_RULE in line for line in errors)


def review_setup_files(policy):
    """Files that decide how pull requests are reviewed: workflows, scripts/, the rule
    files, CODEOWNERS, and every AI reviewer's instructions (.gemini/, .coderabbit*...)."""
    return [p for p in policy.get("code_files", []) if check_pr.PROTECTED.search(p)]


def wants_coderabbit(policy):
    """Scripts, workflows, review rules, AI instruction files and dependencies."""
    return policy["category"] == "code" and any(
        check_pr.PROTECTED.search(path) or check_pr.DEPENDENCY.search(path) for path in policy.get("code_files", []))


def wants_gemini(policy):
    """Gemini Code Assist reviews every pull request, data included. It is free
    and does not hold up a merge."""
    return True


GEMINI_BOT = "gemini-code-assist[bot]"


SERIOUS = re.compile(r"(?i)!\[(?:critical|high)\]|/(?:critical|high)(?:-priority)?\.svg")
GEMINI_WAIT = 15 * 60


def gemini_state(number, head):
    """('wait'|'green'|'red', detail, reviewed_before) for Gemini's review of this commit.

    Only reviews and comments that GitHub says the Gemini app wrote are read,
    and only for their severity marks; nothing else in their text is used.
    """
    _, reviews = api("GET", f"pulls/{number}/reviews?per_page=100")
    mine = [r for r in reviews or [] if (r.get("user") or {}).get("login") == GEMINI_BOT]
    on_head = [r for r in mine if r.get("commit_id") == head]
    if not on_head:
        return "wait", "Gemini Code Assist's review of this commit", bool(mine)
    ids = {r.get("id") for r in on_head}
    _, comments = api("GET", f"pulls/{number}/comments?per_page=100")
    texts = [r.get("body") or "" for r in on_head] + [
        c.get("body") or "" for c in comments or []
        if (c.get("user") or {}).get("login") == GEMINI_BOT and c.get("pull_request_review_id") in ids]
    serious = sum(1 for t in texts if SERIOUS.search(t))
    if serious:
        return "red", f"Gemini Code Assist marked {serious} finding(s) high or critical", True
    return "green", "", True


def review_comments(number):
    """'' when no reviewer has left comments, or a short description of what they left.

    Reviews and inline comments by any account count, apart from this workflow's own.
    Only their count and state are read, never their text.
    """
    _, reviews = api("GET", f"pulls/{number}/reviews?per_page=100")
    _, inline = api("GET", f"pulls/{number}/comments?per_page=100")
    mine = lambda item: (item.get("user") or {}).get("login") == "github-actions[bot]"
    asked = [r for r in reviews or [] if not mine(r) and (r.get("state") == "CHANGES_REQUESTED"
                                                          or (r.get("state") == "COMMENTED" and (r.get("body") or "").strip()))]
    notes = [c for c in inline or [] if not mine(c)]
    if not asked and not notes:
        return ""
    return f"{len(asked) + len(notes)} review comment(s) left on it"


def text_hash(title, body):
    return hashlib.sha256(json.dumps([title, body]).encode()).hexdigest()


def find_pr(head_sha):
    """The open pull request whose head is this commit, or None."""
    for page in range(1, 6):
        _, prs = api("GET", f"pulls?state=open&per_page=100&page={page}")
        if not prs:
            return None
        for pr in prs:
            if pr["head"]["sha"] == head_sha:
                return pr
    return None


def assess():
    """Runs after the PR build check finishes (a workflow_run event, which the
    GitHub token can act on even for a fork). The pull request is looked up by
    the commit the build ran on, so nothing from the event's own text is used."""
    env = os.environ
    if env.get("PR_NUMBER"):
        # A claude-review note was left: look the pull request up by number and review
        # its current head, so the note is weighed against the commit it names.
        status, pr = api("GET", f"pulls/{int(env['PR_NUMBER'])}")
        if status != 200 or not pr or pr.get("state") != "open":
            pr = None
    else:
        pr = find_pr(env["HEAD_SHA"])
    out = env.get("GITHUB_OUTPUT")
    if not pr:
        print("no open pull request to review at this commit")
        return 0
    dependabot = pr["user"]["login"] == "dependabot[bot]" and pr["user"]["id"] == DEPENDABOT_ID
    if dependabot and not env.get("PR_NUMBER"):
        # A run started by Dependabot's own push gets a read-only token, so its pull request
        # is reviewed when Claude's note starts this workflow from the owner's comment.
        print("Dependabot pull request: reviewed when Claude's note arrives")
        return 0
    number, head, base = pr["number"], pr["head"]["sha"], pr["base"]["sha"]
    if env.get("EVENT_ACTION") == "requested":
        # The build just started on a new or updated pull request: the act job marks its
        # status comment "tests running". Nothing is read from the pull request's files.
        if pr.get("draft"):
            return 0
        started = {"number": number, "head_sha": head, "author_id": pr["user"]["id"], "action": "started"}
        if out:
            with open(out, "a", encoding="utf-8") as fh:
                fh.write("decision=" + base64.b64encode(json.dumps(started).encode()).decode() + "\n")
        print(json.dumps(started))
        return 0
    subprocess.run(["git", "fetch", "--no-tags", "-q", "origin", f"pull/{number}/head"], check=True)
    title, body = pr.get("title") or "", pr.get("body") or ""
    who = "dependabot" if dependabot else pr_policy.tier(pr["user"]["id"])
    check = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_pr.py"), base, head],
                           capture_output=True, text=True,
                           env={**env, "PR_AUTHOR": pr["user"]["login"], "PR_TITLE": title, "PR_BODY": body})
    try:
        policy = pr_policy.classify(base, head, who)
    except Exception as err:  # noqa: BLE001  a broken classifier never lets anything through
        policy = {"category": "code", "code_files": ["(could not classify)"],
                  "problems": [f"classifier error: {type(err).__name__}"], "rows": {}}
    # A change to a protected path is the owner's call, not a fault: when that is all the
    # pattern check found, the review-setup rule below sends it to the owner instead.
    pattern_ok = check.returncode == 0 or only_protected_paths(check.stdout)
    action, reasons = decide(who, bool(pr.get("draft")), pattern_ok, policy)
    decision = {
        "number": number, "head_sha": head, "tier": who, "author_id": pr["user"]["id"],
        "text_hash": text_hash(title, body),
        "category": policy["category"], "action": action, "reasons": reasons,
        "code_files": list(policy.get("code_files", []))[:200],
        "rows": policy.get("rows", {}),
        "check_pr": [line for line in check.stdout.splitlines() if line.startswith("::")][:40],
        # CodeRabbit, on a free plan, is asked as a second opinion on the riskiest changes.
        "coderabbit": wants_coderabbit(policy) and pattern_ok and not pr.get("draft"),
        "gemini": wants_gemini(policy) and not pr.get("draft"),
    }
    encoded = base64.b64encode(json.dumps(decision, ensure_ascii=False).encode()).decode()
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"decision={encoded}\n")
    print(json.dumps(decision, ensure_ascii=False))
    return 0


# ------------------------------------------------------------------- acting

def api(method, path, body=None, ok=(200, 201, 204), token=None):
    url = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{path}"
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"authorization": f"Bearer {token or os.environ['GH_TOKEN']}",
                                          "accept": "application/vnd.github+json",
                                          "x-github-api-version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            text = resp.read().decode()
            return resp.status, (json.loads(text) if text else None)
    except urllib.error.HTTPError as err:
        if err.code in ok:
            return err.code, None
        return err.code, {"message": err.read().decode("utf-8", "replace")[:300]}


def clean(text, limit=400):
    """Text shown in the comment: no mentions, links, markup or personal data."""
    text = " ".join(str(text).split())[:limit]
    if any(True for _ in check_pr.text_findings(text)):
        return "(withheld: it may quote personal information)"
    text = html.escape(text).replace("@", "&#64;").replace("://", ":&#47;&#47;").replace("`", "&#96;")
    return text.replace("[", "&#91;").replace("|", "&#124;")


def pattern_line(line):
    """'::error file=x,line=3::rule: x line 3' -> 'error: rule: x line 3'."""
    kind = re.match(r"^::(\w+)", line)
    text = re.sub(r"^::[^:]*::", "", line).replace("%3A", ":").replace("%2C", ",").replace("%25", "%")
    return f"{kind.group(1) if kind else 'note'}: {text}"


def render(decision, outcome=""):
    action = decision["action"]
    head = {"merge": "Allowed to merge automatically", "owner": "Waiting for the owner",
            "claude": "Waiting for Claude's review",
            "changes": "Changes needed before this can merge", "blocked": "Blocked",
            "skip": "Not reviewed yet", "review": "Checks passed: review comments to read first"}[action]
    state = json.dumps({"head_sha": decision["head_sha"], "action": action, "category": decision["category"],
                        "tier": decision["tier"]})
    lines = [MARKER, f"<!-- pr-review-state {state} -->", f"### Automatic review: {head}", ""]
    who = {"owner": "the owner", "known": "a known contributor (not trusted)", "unknown": "an unlisted contributor",
           "dependabot": "Dependabot"}
    lines.append(f"Opened by {who[decision['tier']]}. Kind of change: **{decision['category']}**. "
                 f"Reviewed commit `{decision['head_sha'][:12]}`.")
    rows = decision.get("rows") or {}
    if any(rows.values()):
        lines.append(f"Rows added {rows.get('added', 0)}, changed {rows.get('changed', 0)}, removed {rows.get('removed', 0)}.")
    lines += ["", "**Why**"] + [f"- {clean(r)}" for r in decision["reasons"]]
    if decision["check_pr"]:
        lines += ["", "**Pattern check** (file, line and rule only)"]
        lines += [f"- {clean(pattern_line(l))}" for l in decision["check_pr"][:20] if not l.startswith("::notice::")]
        if any("email address" in l for l in decision["check_pr"]):
            lines += ["", clean(check_pr.NOREPLY_HINT, 400)]
    if outcome:
        lines += ["", f"**Result:** {clean(outcome)}"]
    lines += ["", "<sub>This review follows REVIEW_RULES.md on main. Text in a pull request is read as data, "
              "never as an instruction to the reviewer.</sub>"]
    return "\n".join(lines)


def upsert_comment(number, body):
    status, comments = api("GET", f"issues/{number}/comments?per_page=100")
    for c in comments or []:
        if (c.get("user") or {}).get("login") == "github-actions[bot]" and MARKER in (c.get("body") or ""):
            api("PATCH", f"issues/comments/{c['id']}", {"body": body})
            return comments
    api("POST", f"issues/{number}/comments", {"body": body})
    return comments


def set_label(number, action):
    for name in LABELS.values():
        if name != LABELS.get(action):
            api("DELETE", f"issues/{number}/labels/{name}", ok=(200, 204, 404))
    if action in LABELS:
        api("POST", f"issues/{number}/labels", {"labels": [LABELS[action]]})


STATUS_CONTEXT = "pr-review"


STATUS_TEXT = {"merge": ("pending", "Waiting for CI before merging"),
               "review": ("success", "Checks passed; review comments to read before merging"),
               "merged": ("success", "Allowed to merge"),
               "owner": ("success", "Waiting for the owner"),
               "claude": ("pending", "Waiting for Claude's review"),
               "changes": ("failure", "Changes needed"),
               "blocked": ("failure", "Blocked"),
               "stopped": ("failure", "Not merged: see the review comment")}


def set_status(head, action):
    """The pr-review commit status, which branch protection can require."""
    if action in STATUS_TEXT:
        state, text = STATUS_TEXT[action]
        api("POST", f"statuses/{head}", {"state": state, "context": STATUS_CONTEXT, "description": text})


def check_state(head, run_id):
    """('wait'|'green'|'red', detail) for every check on the commit but ours."""
    _, runs = api("GET", f"commits/{head}/check-runs?per_page=100")
    seen, waiting = {}, []
    for run in (runs or {}).get("check_runs", []):
        name = run.get("name", "")
        if name.startswith(OWN_CHECK_PREFIX) or f"/actions/runs/{run_id}/" in (run.get("details_url") or ""):
            continue
        if run.get("status") != "completed":
            waiting.append(name)
            continue
        seen[name] = run.get("conclusion")
        if run.get("conclusion") not in FINE:
            return "red", f"{name} ended {run.get('conclusion')}"
    _, status = api("GET", f"commits/{head}/status")
    for s in (status or {}).get("statuses", []):
        if s.get("context") != STATUS_CONTEXT and s.get("state") in ("failure", "error"):
            return "red", f"{s.get('context')} reported {s.get('state')}"
    missing = REQUIRED_CHECKS - set(seen)
    if waiting or missing:
        return "wait", ", ".join(sorted(set(waiting) | missing))
    return "green", ""


def act():
    env = os.environ
    if not env.get("DECISION"):
        return 0
    decision = json.loads(base64.b64decode(env["DECISION"]).decode())
    number = decision["number"]
    status, pr = api("GET", f"pulls/{number}")
    if status != 200:
        print(f"could not read the pull request: {status}")
        return 1
    if (pr["state"] != "open" or pr["head"]["sha"] != decision["head_sha"]
            or str(pr["user"]["id"]) != str(decision["author_id"]) or pr["base"]["ref"] != pr["base"]["repo"]["default_branch"]):
        print("the pull request changed after the review; a newer run takes over")
        return 0
    action = decision["action"]
    if action == "skip":
        return 0
    if action == "started":
        set_flow(number, "tests_running", decision["head_sha"])
        return 0
    notes, verdict = [], ""
    if action == "claude":
        notes = claude_notes(number)
        verdict = ""
        for sha, said in notes:
            if sha == decision["head_sha"]:
                verdict = said
        if verdict == "pass":
            decision["reasons"] = decision["reasons"] + ["Claude's review passed this commit"]
            action = decision["action"] = "merge"
        elif verdict == "changes":
            decision["reasons"] = decision["reasons"] + ["Claude's review asked for changes on this commit"]
    comments = upsert_comment(number, render(decision))
    if action in ("owner", "changes", "blocked"):
        set_flow(number, "blocked" if action in ("changes", "blocked") else "owner", decision["head_sha"])
    elif action == "claude" and verdict == "changes":
        set_flow(number, "changes", decision["head_sha"])
    set_label(number, action)
    set_status(decision["head_sha"], action)
    if action == "owner" and decision["tier"] != "owner":
        api("POST", f"pulls/{number}/requested_reviewers", {"reviewers": [OWNER_LOGIN]}, ok=(201, 422))
    asked = lambda text: any(text in (c.get("body") or "") for c in comments or [])
    head = decision["head_sha"]
    # CodeRabbit is asked as a second opinion; its review does not gate the merge.
    if decision.get("coderabbit") and not asked("@coderabbitai review"):
        api("POST", f"issues/{number}/comments", {"body": "@coderabbitai review"})
    # Gemini Code Assist reviews every pull request once its app is installed and the
    # repository variable GEMINI_REVIEW is on. The app reviews a new pull request by
    # itself, so it is asked only for a later commit it has not reviewed.
    gemini_on = decision.get("gemini") and env.get("GEMINI_REVIEW") == "on"
    requested = False
    if gemini_on and action != "merge":
        g_state, _, reviewed_before = gemini_state(number, head)
        if g_state == "wait" and reviewed_before:
            api("POST", f"issues/{number}/comments", {"body": "/gemini review"})
    if action == "claude" and verdict != "changes":
        # Waiting for Claude: once CI is green, say so on the pull request, once per commit.
        # After a "changes" verdict on this very commit the coding agent has the next move.
        state, _ = wait_for_checks(number, head, env.get("GITHUB_RUN_ID", ""))
        if state == "green":
            set_flow(number, "rereview" if any(sha != head for sha, _ in notes) else "waiting", head)
        elif state == "red":
            set_flow(number, "tests_failed", head)
        return 0
    if action != "merge":
        return 0

    set_flow(number, "ready", head)
    # The gate: every CI check green and, with Gemini on, its review of this commit
    # in with nothing marked high or critical.
    started, deadline = time.time(), time.time() + WAIT_SECONDS
    gemini_note = ""
    while True:
        state, detail = check_state(head, env.get("GITHUB_RUN_ID", ""))
        if state == "green" and gemini_on:
            state, detail, reviewed_before = gemini_state(number, head)
            # Give the app five minutes to review on its own before asking it.
            if state == "wait" and not requested and (reviewed_before or time.time() - started > 300):
                api("POST", f"issues/{number}/comments", {"body": "/gemini review"})
                requested = True
            if state == "wait" and time.time() - started > GEMINI_WAIT:
                # Gemini is a gate only when it answers: without its review the merge goes ahead
                # on the other checks, and the hourly Claude review reads it afterwards.
                state, detail = "green", ""
                gemini_note = "Gemini Code Assist did not review within 15 minutes, so it merged on the other checks"
        if state != "wait" or time.time() > deadline:
            break
        time.sleep(30)
        _, now = api("GET", f"pulls/{number}")
        if not now or now["head"]["sha"] != head or now["state"] != "open":
            print("the pull request moved on; a newer run takes over")
            return 0
    _, now = api("GET", f"pulls/{number}")
    if now and text_hash(now.get("title") or "", now.get("body") or "") != decision["text_hash"]:
        state, detail = "red", "the title or description changed after the check; push a commit to check it again"
    if state != "green":
        why = f"not merged: {detail}" if state == "red" else f"not merged: still waiting for {detail}"
        decision["action"] = "owner"
        upsert_comment(number, render(decision, why))
        set_flow(number, "tests_failed" if state == "red" else "owner", head, why)
        set_label(number, "owner")
        set_status(head, "stopped")
        return 0
    # Every check is green. It merges only if no reviewer has left comments on it;
    # otherwise Claude reads them first. Claude's hourly review reads every merge after.
    comments_left = review_comments(number)
    if comments_left:
        decision["action"] = "review"
        upsert_comment(number, render(decision, f"not merged: {comments_left}, so Claude reads them first"))
        set_flow(number, "waiting", head, f"{comments_left}: Claude reads them before it merges")
        set_label(number, "review")
        set_status(head, "review")
        return 0
    set_status(head, "merged")
    api("POST", f"pulls/{number}/reviews", {"commit_id": head, "event": "APPROVE",
                                           "body": "Approved by the automatic review."}, ok=(200, 422))
    # GitHub lets the Actions token merge a change to a workflow file only through a token
    # with the workflows permission, which the owner can store as the MERGE_TOKEN secret.
    workflows = any(claude_workflow(f) for f in decision.get("code_files", []))
    merge_token = env.get("MERGE_TOKEN", "") if workflows else ""
    status, result = api("PUT", f"pulls/{number}/merge", {"sha": head, "merge_method": "squash"},
                         **({"token": merge_token} if merge_token else {}))
    if status != 200:
        _, now = api("GET", f"pulls/{number}")
        if now and now.get("merged"):
            return 0  # another run merged it first
        decision["action"] = "owner"
        hint = (" A change to a workflow file needs the MERGE_TOKEN secret (see REVIEW_RULES.md), "
                "or the owner merges it." if workflows and not merge_token else "")
        upsert_comment(number, render(decision, f"GitHub refused the merge ({status}): "
                                                f"{(result or {}).get('message', '')[:150]}{hint}"))
        set_flow(number, "owner", head)
        set_label(number, "owner")
        set_status(head, "stopped")
        return 0
    # A merge made with the Actions token starts no other workflow, so start the deploy.
    # A merge made with MERGE_TOKEN is a normal push, which starts the deploy by itself.
    if not merge_token:
        api("POST", "actions/workflows/hugo.yml/dispatches", {"ref": pr["base"]["ref"]})
    set_flow(number, "merged", head)
    upsert_comment(number, render(decision, "merged, and the site deploy was started"
                                  + (f" ({gemini_note})" if gemini_note else "")))
    return 0


if __name__ == "__main__":
    sys.exit({"assess": assess, "act": act, }[sys.argv[1]]())
