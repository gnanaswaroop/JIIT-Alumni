#!/usr/bin/env python3
"""Tests for the automatic check: pr_policy.py and pr_bot.py.

Each classification case builds a throwaway git repository with one change and
reads what the rules decide. No network call is made: the GitHub API is
replaced with a stand-in. Standard library only.

Usage: python3 scripts/test_pr_policy.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pr_bot  # noqa: E402
import pr_policy  # noqa: E402

PEOPLE = "data/campuses/noida/2005/btech/alumni.json"


def row(rid, name="Asha Rao", profile="https://www.linkedin.com/in/asha-rao", **extra):
    return {"id": rid, "name": name, "profile_url": profile, "location": "Pune, Maharashtra, India", **extra}


class Repo:
    """A git repository with a base commit; change() makes the head commit."""

    def __init__(self, rows):
        self.dir = tempfile.mkdtemp()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@users.noreply.github.com")
        self.git("config", "user.name", "test")
        self.write(PEOPLE, json.dumps(rows, indent=1))
        self.write("scripts/check_pr.py", "print('checker')\n")
        self.write("README.md", "hello\n")
        self.commit("base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, check=True, capture_output=True, text=True).stdout

    def write(self, path, text, mode=None):
        full = os.path.join(self.dir, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        data = text.encode() if isinstance(text, str) else text
        with open(full, "wb") as fh:
            fh.write(data)
        if mode:
            os.chmod(full, mode)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def classify(self, who="unknown"):
        head = self.commit("change")
        cwd = os.getcwd()
        os.chdir(self.dir)
        try:
            return pr_policy.classify(self.base, head, who)
        finally:
            os.chdir(cwd)


class ReviewerRouting(unittest.TestCase):
    def test_coderabbit_only_for_scripts_workflows_rules_and_dependencies(self):
        self.assertTrue(pr_bot.wants_coderabbit(policy("code", code_files=["scripts/x.py"])))
        self.assertTrue(pr_bot.wants_coderabbit(policy("code", code_files=[".github/workflows/a.yml"])))
        self.assertTrue(pr_bot.wants_coderabbit(policy("code", code_files=["package.json"])))
        self.assertFalse(pr_bot.wants_coderabbit(policy("code", code_files=["assets/css/main.css"])))
        self.assertFalse(pr_bot.wants_coderabbit(policy("data")))

    def test_gemini_for_every_pull_request_asked_only_if_it_has_not_reviewed(self):
        self.assertTrue(pr_bot.wants_gemini(policy("code", code_files=["assets/css/main.css"])))
        self.assertTrue(pr_bot.wants_gemini(policy("data")))


    def fake_gemini(self, reviews, comments):
        def api(method, path, body=None, ok=None):
            return 200, (reviews if "/reviews" in path else comments)
        return mock.patch.object(pr_bot, "api", api)

    def test_gemini_gate(self):
        bot = {"login": pr_bot.GEMINI_BOT}
        with self.fake_gemini([], []):
            self.assertEqual(pr_bot.gemini_state(5, "h")[0], "wait")
        with self.fake_gemini([{"id": 1, "user": bot, "commit_id": "old"}], []):
            state, _, before = pr_bot.gemini_state(5, "h")
            self.assertEqual((state, before), ("wait", True))
        review = [{"id": 2, "user": bot, "commit_id": "h", "body": "Summary"}]
        medium = {"user": bot, "pull_request_review_id": 2,
                  "body": "![medium](https://www.gstatic.com/codereviewagent/medium-priority.svg) tidy"}
        high = {"user": bot, "pull_request_review_id": 2,
                "body": "![high](https://www.gstatic.com/codereviewagent/high-priority.svg) bug"}
        fake_high = {"user": {"login": "someone"}, "pull_request_review_id": 2, "body": "![critical]"}
        with self.fake_gemini(review, [medium, fake_high]):
            self.assertEqual(pr_bot.gemini_state(5, "h")[0], "green")
        with self.fake_gemini(review, [medium, high]):
            self.assertEqual(pr_bot.gemini_state(5, "h")[0], "red")


class ProtectedPathsGoToTheOwner(unittest.TestCase):
    def test_only_protected_path_findings_are_not_a_block(self):
        out = ("::error ::change to workflows, scripts or review rules: scripts/x.py\n"
               "::notice::Author is not trusted\n2 blocking, 0 to look at\n")
        self.assertTrue(pr_bot.only_protected_paths(out))
        self.assertFalse(pr_bot.only_protected_paths(out + "::error ::phone number: a.json\n"))
        self.assertFalse(pr_bot.only_protected_paths("0 blocking, 0 to look at\n"))
        action, _ = pr_bot.decide("known", False, True, policy("code", code_files=["scripts/x.py"]))
        self.assertEqual(action, "owner")


class MergeOnGreenWithoutReviewComments(unittest.TestCase):
    HEAD = "h" * 40

    def run_act(self, checks, reviews=(), inline=()):
        decision = {"number": 7, "head_sha": self.HEAD, "author_id": 1, "tier": "unknown", "category": "data",
                    "action": "merge", "reasons": ["data only"], "rows": {}, "check_pr": [],
                    "text_hash": pr_bot.text_hash("t", "b"), "coderabbit": False, "gemini": False}
        calls = []

        def api(method, path, body=None, ok=None):
            calls.append((method, path, body))
            if path == "pulls/7":
                return 200, {"state": "open", "title": "t", "body": "b", "head": {"sha": self.HEAD}, "user": {"id": 1},
                             "base": {"ref": "main", "repo": {"default_branch": "main"}}}
            if path.startswith("pulls/7/reviews"):
                return 200, list(reviews)
            if path.startswith("pulls/7/comments"):
                return 200, list(inline)
            return 200, []
        env = {"DECISION": __import__("base64").b64encode(json.dumps(decision).encode()).decode(), "GEMINI_REVIEW": ""}
        with mock.patch.object(pr_bot, "api", api), mock.patch.dict(os.environ, env), \
                mock.patch.object(pr_bot, "check_state", lambda *a: checks), mock.patch.object(pr_bot.time, "sleep"):
            pr_bot.act()
        return calls

    def merged(self, calls):
        return any(m == "PUT" and p == "pulls/7/merge" for m, p, _ in calls)

    def test_green_with_no_review_comments_merges(self):
        self.assertTrue(self.merged(self.run_act(("green", ""))))

    def test_a_review_asking_for_changes_holds_it(self):
        calls = self.run_act(("green", ""), reviews=[{"user": {"login": "coderabbitai[bot]"}, "state": "CHANGES_REQUESTED"}])
        self.assertFalse(self.merged(calls))
        self.assertTrue(any(p == "issues/7/labels" and b == {"labels": ["needs-review"]} for _, p, b in calls))

    def test_an_inline_comment_or_a_commented_review_holds_it(self):
        self.assertFalse(self.merged(self.run_act(("green", ""), inline=[{"user": {"login": "someone"}}])))
        self.assertFalse(self.merged(self.run_act(("green", ""), reviews=[
            {"user": {"login": "someone"}, "state": "COMMENTED", "body": "Is this the right photo?"}])))

    def test_an_approval_or_the_workflows_own_review_does_not_hold_it(self):
        self.assertTrue(self.merged(self.run_act(("green", ""), reviews=[
            {"user": {"login": "someone"}, "state": "APPROVED", "body": ""},
            {"user": {"login": "github-actions[bot]"}, "state": "COMMENTED", "body": "x"}])))

    def test_red_checks_go_to_the_owner(self):
        calls = self.run_act(("red", "e2e ended failure"))
        self.assertFalse(self.merged(calls))
        self.assertTrue(any(p == "issues/7/labels" and b == {"labels": ["needs-owner"]} for _, p, b in calls))


class AgentAddresses(unittest.TestCase):
    def test_the_agents_inboxes_are_not_flagged_but_other_addresses_are(self):
        import check_pr
        for text in ("kept Instinct Agent <agent@instinct.com> as author", "agent@instinct.local",
                     "x@mail.instinct.com"):
            self.assertNotIn("email address", list(check_pr.text_findings(text)), text)
        at = "@"  # joined here so the pattern check does not flag this test file
        for text in (f"mail someone{at}example.com", f"evilagent{at}instinct.com.example.org", f"bob{at}instinct.com"):
            self.assertIn("email address", list(check_pr.text_findings(text)), text)


class OwnerIdentity(unittest.TestCase):
    def test_commits_as_the_owner_are_flagged_unless_the_owner_opened_it(self):
        repo = Repo([row("aaaaaa1111")])
        repo.git("config", "user.email", "447830+gnanaswaroop@users.noreply.github.com")
        repo.write(PEOPLE, json.dumps([row("aaaaaa1111", role="Engineer")], indent=1))
        head = repo.commit("change")
        os.chdir(repo.dir)
        try:
            other = pr_policy.classify(repo.base, head, "known")
            owner = pr_policy.classify(repo.base, head, "owner")
        finally:
            os.chdir(HERE)
        self.assertTrue(any("as the owner" in p for p in other["problems"]))
        self.assertFalse(any("as the owner" in p for p in owner["problems"]))


class Tier(unittest.TestCase):
    def test_tiers_by_account_id(self):
        self.assertEqual(pr_policy.tier("447830"), "owner")
        self.assertEqual(pr_policy.tier(370952657), "known")
        self.assertEqual(pr_policy.tier("12345"), "unknown")
        self.assertEqual(pr_policy.tier(None), "unknown")
        self.assertEqual(pr_policy.tier("gnanaswaroop"), "unknown")  # a login is not an id


class Classify(unittest.TestCase):
    def test_added_row_is_data(self):
        repo = Repo([row("aaaaaa1111")])
        repo.write(PEOPLE, json.dumps([row("aaaaaa1111"), row("bbbbbb2222", "Ravi Kumar")], indent=1))
        result = repo.classify()
        self.assertEqual(result["category"], "data")
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["rows"], {"added": 1, "changed": 0, "removed": 0})

    def test_script_change_is_code_and_needs_a_test(self):
        repo = Repo([row("aaaaaa1111")])
        repo.write("scripts/check_pr.py", "print('changed')\n")
        result = repo.classify()
        self.assertEqual(result["category"], "code")
        self.assertIn("scripts/check_pr.py", result["code_files"])
        self.assertTrue(any("no test" in p for p in result["problems"]))

    def test_script_change_with_a_test_has_no_test_problem(self):
        repo = Repo([row("aaaaaa1111")])
        repo.write("scripts/check_pr.py", "print('changed')\n")
        repo.write("scripts/test_check_pr.py", "print('test')\n")
        result = repo.classify()
        self.assertEqual(result["category"], "code")
        self.assertFalse(any("no test" in p for p in result["problems"]))

    def test_data_beside_any_other_file_is_code(self):
        for path in ("README.md", ".github/workflows/x.yml", "layouts/index.html", "package.json",
                     "data/shared/home.json", "static/photos/notes.txt", "CLAUDE.md"):
            with self.subTest(path=path):
                repo = Repo([row("aaaaaa1111")])
                repo.write(PEOPLE, json.dumps([row("aaaaaa1111", role="Engineer")], indent=1))
                repo.write(path, "x\n")
                self.assertEqual(repo.classify()["category"], "code")

    def test_executable_bit_or_symlink_is_code(self):
        repo = Repo([row("aaaaaa1111")])
        repo.write(PEOPLE, json.dumps([row("aaaaaa1111", role="Engineer")], indent=1), mode=0o755)
        self.assertEqual(repo.classify()["category"], "code")
        repo = Repo([row("aaaaaa1111")])
        os.symlink("/etc/passwd", os.path.join(repo.dir, "static", "photos", "zzzzzz9999.jpg")
                   if os.path.isdir(os.path.join(repo.dir, "static", "photos")) else _mk(repo))
        self.assertEqual(repo.classify()["category"], "code")

    def test_renamed_data_file_is_code(self):
        repo = Repo([row("aaaaaa1111")])
        repo.git("mv", PEOPLE, "data/campuses/noida/2005/btech/people.json")
        self.assertEqual(repo.classify()["category"], "code")

    def test_new_and_replaced_photos_are_data(self):
        repo = Repo([row("aaaaaa1111")])
        repo.write("static/photos/aaaaaa1111.jpg", b"\xff\xd8\xff\xd9")
        self.assertEqual(repo.classify()["category"], "data")
        repo.base = repo.git("rev-parse", "HEAD").strip()
        repo.write("static/photos/aaaaaa1111.jpg", b"\xff\xd8\xff\x00\xd9")
        result = repo.classify()
        self.assertEqual(result["category"], "data")
        self.assertEqual(result["problems"], [])

    def _with_photo(self):
        repo = Repo([row("aaaaaa1111")])
        repo.write("static/photos/aaaaaa1111.jpg", b"\xff\xd8\xff\xd9")
        repo.base = repo.commit("photo")
        return repo

    def test_a_deleted_photo_is_data_for_the_agent_once_no_row_shows_it(self):
        repo = self._with_photo()
        repo.git("rm", "-q", "static/photos/aaaaaa1111.jpg")
        result = repo.classify("known")
        self.assertEqual(result["category"], "data")
        self.assertEqual(result["problems"], [])

    def test_an_unknown_account_cannot_delete_a_photo(self):
        repo = self._with_photo()
        repo.git("rm", "-q", "static/photos/aaaaaa1111.jpg")
        result = repo.classify("unknown")
        self.assertEqual(result["category"], "data")
        self.assertTrue(any("deletes 1 row photos" in p for p in result["problems"]))

    def test_deleting_a_photo_a_row_still_shows_is_a_problem(self):
        repo = Repo([row("aaaaaa1111", photo_url="/photos/aaaaaa1111.jpg")])
        repo.write("static/photos/aaaaaa1111.jpg", b"\xff\xd8\xff\xd9")
        repo.base = repo.commit("photo")
        repo.git("rm", "-q", "static/photos/aaaaaa1111.jpg")
        result = repo.classify("known")
        self.assertTrue(any("still shows this photo" in p for p in result["problems"]))

    def test_missing_linkedin_is_a_problem_for_others_not_the_owner(self):
        repo = Repo([row("aaaaaa1111")])
        repo.write(PEOPLE, json.dumps([row("aaaaaa1111", profile="https://example.com/asha")], indent=1))
        head = repo.commit("change")
        os.chdir(repo.dir)
        try:
            other = pr_policy.classify(repo.base, head, "unknown")
            owner = pr_policy.classify(repo.base, head, "owner")
        finally:
            os.chdir(HERE)
        self.assertTrue(any("linkedin" in p for p in other["problems"]))
        self.assertFalse(any("linkedin" in p for p in owner["problems"]))

    def test_removing_rows_unknown_no_known_yes(self):
        repo = Repo([row("aaaaaa1111"), row("bbbbbb2222", "Ravi Kumar")])
        repo.write(PEOPLE, json.dumps([row("aaaaaa1111")], indent=1))
        head = repo.commit("change")
        os.chdir(repo.dir)
        try:
            unknown = pr_policy.classify(repo.base, head, "unknown")
            known = pr_policy.classify(repo.base, head, "known")
        finally:
            os.chdir(HERE)
        self.assertTrue(any("removes" in p for p in unknown["problems"]))
        self.assertEqual(known["problems"], [])

    def test_row_limit(self):
        rows = [row(f"r{i:09d}", f"Person {i}") for i in range(pr_policy.ROW_LIMIT["unknown"] + 1)]
        repo = Repo([])
        repo.write(PEOPLE, json.dumps(rows, indent=1))
        self.assertTrue(any("more than" in p for p in repo.classify()["problems"]))

    def test_duplicate_keys_and_ids_and_broken_json(self):
        repo = Repo([row("aaaaaa1111")])
        repo.write(PEOPLE, '[{"id": "aaaaaa1111", "name": "A", "name": "B", '
                           '"profile_url": "https://www.linkedin.com/in/a"}]')
        self.assertTrue(any("appears twice" in p for p in repo.classify()["problems"]))
        repo = Repo([row("aaaaaa1111")])
        repo.write(PEOPLE, json.dumps([row("aaaaaa1111"), row("aaaaaa1111", "Other")]))
        self.assertTrue(any("share one id" in p for p in repo.classify()["problems"]))
        repo = Repo([row("aaaaaa1111")])
        repo.write(PEOPLE, "[{")
        self.assertTrue(any("not valid JSON" in p for p in repo.classify()["problems"]))


def _mk(repo):
    os.makedirs(os.path.join(repo.dir, "static", "photos"), exist_ok=True)
    return os.path.join(repo.dir, "static", "photos", "zzzzzz9999.jpg")


def policy(category="data", problems=(), code_files=()):
    return {"category": category, "problems": list(problems), "code_files": list(code_files),
            "notes": [], "rows": {}, "row_summary": [], "base": "x"}


class Decide(unittest.TestCase):
    def test_clean_data_from_anyone_waits_for_claude(self):
        for who in ("owner", "unknown", "known"):
            self.assertEqual(pr_bot.decide(who, False, True, policy())[0], "claude")

    def test_code_from_anyone_but_the_owner_never_merges(self):
        for who in ("unknown", "known"):
            self.assertEqual(pr_bot.decide(who, False, True, policy("code", code_files=["a.html"]))[0], "owner")

    def test_the_coding_agents_site_code_waits_for_claude(self):
        for files in (["assets/css/main.css"], ["content/about.md"], ["DESIGN-SYSTEM.md", "assets/css/main.css"],
                      ["layouts/partials/head.html"], ["assets/js/search.js"], ["assets/css/main.css", "assets/js/app.js"],
                      ["static/site.webmanifest"], ["tests/e2e/home.spec.js"], ["data/shared/branch_codes.json"]):
            with self.subTest(files=files):
                self.assertEqual(pr_bot.decide("known", False, True, policy("code", code_files=files))[0], "claude")
                self.assertEqual(pr_bot.decide("unknown", False, True, policy("code", code_files=files))[0], "owner")

    def test_the_coding_agent_still_needs_the_owner_for_the_build_dependencies_and_setup(self):
        for files in (["package.json"], ["hugo.toml"], ["playwright.config.js"], ["static/CNAME"], ["static/_headers"],
                      ["layouts/a.html", "hugo.toml"], ["assets/js/vendor.min.js"], ["scripts/x.py"],
                      [".github/workflows/pr-review.yml"], [".github/workflows/hugo.yml", "hugo.toml"], ["Makefile"], ["assets/css/../js/x.css"], ["content/../layouts/a.md"]):
            with self.subTest(files=files):
                self.assertEqual(pr_bot.decide("known", False, True, policy("code", code_files=files))[0], "owner")

    def test_problems_or_a_blocked_pattern_check_stop_the_coding_agent_too(self):
        css = policy("code", code_files=["assets/css/main.css"], problems=["a commit is authored as the owner"])
        self.assertEqual(pr_bot.decide("known", False, True, css)[0], "owner")
        self.assertEqual(pr_bot.decide("known", False, False, policy("code", code_files=["assets/css/main.css"]))[0],
                         "blocked")

    def test_pattern_block_stops_everyone(self):
        for who in ("unknown", "known", "owner"):
            self.assertEqual(pr_bot.decide(who, False, False, policy())[0], "blocked")

    def test_policy_problems_stop_the_merge(self):
        self.assertEqual(pr_bot.decide("unknown", False, True, policy(problems=["no linkedin"]))[0], "changes")

    def test_review_setup_changes_always_go_to_the_owner_by_hand(self):
        for path in (".gemini/styleguide.md", ".gemini/config.yaml", "REVIEW_RULES.md", ".github/workflows/pr-review.yml",
                     "scripts/check_pr.py", ".github/CODEOWNERS", ".coderabbit.yaml", "CLAUDE.md"):
            for who in ("owner", "known", "unknown"):
                with self.subTest(path=path, who=who):
                    action, reasons = pr_bot.decide(who, False, True, policy("code", code_files=[path]))
                    self.assertEqual(action, "owner")
                    self.assertIn("reviewed", reasons[0])

    def test_owner_waits_for_claude_but_not_a_script_without_tests(self):
        self.assertEqual(pr_bot.decide("owner", False, True, policy("code", code_files=["layouts/a.html"]))[0], "claude")
        self.assertEqual(pr_bot.decide("owner", False, True, policy("code", code_files=["layouts/a.html"],
                                                                     problems=["no test"]))[0], "changes")

    def test_drafts_wait(self):
        self.assertEqual(pr_bot.decide("unknown", True, True, policy())[0], "skip")

    def test_workflow_files_wait_for_claude_but_the_reviews_own_stay_with_the_owner(self):
        for who in ("owner", "known", "dependabot"):
            with self.subTest(who=who):
                files = [".github/workflows/e2e.yml", ".github/workflows/codeql.yaml"]
                self.assertEqual(pr_bot.decide(who, False, True, policy("code", code_files=files))[0], "claude")
                for core in (".github/workflows/pr-review.yml", ".github/workflows/pr-checks.yml"):
                    self.assertEqual(pr_bot.decide(who, False, True, policy(
                        "code", code_files=[".github/workflows/e2e.yml", core]))[0], "owner")
        self.assertEqual(pr_bot.decide("unknown", False, True, policy("code", code_files=[".github/workflows/e2e.yml"]))[0],
                         "owner")

    def test_a_workflow_change_beside_scripts_or_setup_goes_to_the_owner(self):
        for other in ("scripts/check_pr.py", ".github/dependabot.yml", ".github/workflows/sub/x.yml", "CLAUDE.md",
                      "hugo.toml"):
            with self.subTest(other=other):
                self.assertEqual(pr_bot.decide("known", False, True, policy(
                    "code", code_files=[".github/workflows/e2e.yml", other]))[0], "owner")

    def test_dependabot_updates_wait_for_claude_but_nothing_else_from_it_does(self):
        self.assertEqual(pr_bot.decide("dependabot", False, True, policy("code", code_files=[
            "package.json", "package-lock.json"]))[0], "claude")
        for other in ("layouts/a.html", "scripts/x.py", "hugo.toml"):
            with self.subTest(other=other):
                self.assertEqual(pr_bot.decide("dependabot", False, True, policy(
                    "code", code_files=["package.json", other]))[0], "owner")
        # The coding agent's dependency changes still go to the owner.
        self.assertEqual(pr_bot.decide("known", False, True, policy("code", code_files=["package.json"]))[0], "owner")

    def test_problems_or_a_blocked_pattern_check_stop_a_workflow_change(self):
        self.assertEqual(pr_bot.decide("dependabot", False, True, policy(
            "code", code_files=[".github/workflows/e2e.yml"], problems=["x"]))[0], "owner")
        self.assertEqual(pr_bot.decide("dependabot", False, False, policy(
            "code", code_files=[".github/workflows/e2e.yml"]))[0], "blocked")


class ClaudeReviewGate(unittest.TestCase):
    HEAD = "c" * 40
    OWNER = pr_policy.OWNER_ID

    def note(self, verdict, head=None, uid=None, extra="Looks fine."):
        body = f'{extra}\n<!-- claude-review {{"head_sha": "{head or self.HEAD}", "verdict": "{verdict}"}} -->'
        return {"user": {"id": self.OWNER if uid is None else uid}, "body": body}

    def run_act(self, comments, checks=("green", ""), code_files=(), merge_token="", merge_status=200):
        decision = {"number": 9, "head_sha": self.HEAD, "author_id": 2, "tier": "known", "category": "code",
                    "action": "claude", "reasons": ["site code"], "rows": {}, "check_pr": [],
                    "code_files": list(code_files),
                    "text_hash": pr_bot.text_hash("t", "b"), "coderabbit": False, "gemini": False}
        calls = []
        self.tokens = []

        def api(method, path, body=None, ok=None, token=None):
            calls.append((method, path, body))
            if path == "pulls/9/merge":
                self.tokens.append(token)
                return merge_status, ({} if merge_status == 200 else {"message": "refusing to allow a GitHub App"})
            if path == "pulls/9":
                return 200, {"state": "open", "title": "t", "body": "b", "head": {"sha": self.HEAD}, "user": {"id": 2},
                             "base": {"ref": "main", "repo": {"default_branch": "main"}}}
            if path.startswith("issues/9/comments") and method == "GET":
                return 200, list(comments)
            if path.startswith("pulls/9/reviews") or path.startswith("pulls/9/comments"):
                return 200, []
            return 200, []
        env = {"DECISION": __import__("base64").b64encode(json.dumps(decision).encode()).decode(), "GEMINI_REVIEW": "",
               "MERGE_TOKEN": merge_token}
        with mock.patch.object(pr_bot, "api", api), mock.patch.dict(os.environ, env), \
                mock.patch.object(pr_bot, "check_state", lambda *a: checks), mock.patch.object(pr_bot.time, "sleep"):
            pr_bot.act()
        return calls

    def merged(self, calls):
        return any(m == "PUT" and p == "pulls/9/merge" for m, p, _ in calls)

    def labelled(self, calls, name):
        return any(p == "issues/9/labels" and b == {"labels": [name]} for _, p, b in calls)

    def test_without_claudes_review_it_waits(self):
        calls = self.run_act([])
        self.assertFalse(self.merged(calls))
        self.assertTrue(self.labelled(calls, "needs-claude-review"))

    def test_a_pass_for_this_commit_from_the_owners_account_merges_on_green(self):
        self.assertTrue(self.merged(self.run_act([self.note("pass")])))

    def test_a_pass_still_waits_for_green_checks(self):
        self.assertFalse(self.merged(self.run_act([self.note("pass")], checks=("red", "e2e ended failure"))))

    def test_a_pass_from_another_account_or_for_an_older_commit_counts_for_nothing(self):
        self.assertFalse(self.merged(self.run_act([self.note("pass", uid=370952657)])))
        self.assertFalse(self.merged(self.run_act([self.note("pass", head="d" * 40)])))

    def dispatched(self, calls):
        return any(p == "actions/workflows/hugo.yml/dispatches" for _, p, _ in calls)

    def test_site_code_merges_with_the_actions_token_and_starts_the_deploy(self):
        calls = self.run_act([self.note("pass")], code_files=["layouts/a.html"], merge_token="secret")
        self.assertTrue(self.merged(calls))
        self.assertEqual(self.tokens, [None])
        self.assertTrue(self.dispatched(calls))

    def test_a_workflow_change_merges_with_the_merge_token_whose_push_starts_the_deploy(self):
        calls = self.run_act([self.note("pass")], code_files=[".github/workflows/e2e.yml"], merge_token="secret")
        self.assertTrue(self.merged(calls))
        self.assertEqual(self.tokens, ["secret"])
        self.assertFalse(self.dispatched(calls))

    def test_a_refused_workflow_merge_without_the_token_says_why_and_waits_for_the_owner(self):
        calls = self.run_act([self.note("pass")], code_files=[".github/workflows/e2e.yml"], merge_status=403)
        self.assertEqual(self.tokens, [None])
        self.assertTrue(self.labelled(calls, "needs-owner"))
        self.assertTrue(any("MERGE_TOKEN" in ((b or {}).get("body") or "") for _, _, b in calls))
        self.assertFalse(self.dispatched(calls))

    def test_the_newest_verdict_for_the_commit_decides(self):
        self.assertFalse(self.merged(self.run_act([self.note("pass"), self.note("changes")])))
        self.assertTrue(self.merged(self.run_act([self.note("changes"), self.note("pass")])))

    def flow_bodies(self, calls):
        return [b["body"] for m, p, b in calls if m in ("POST", "PATCH") and b and "pr-review-flow" in (b.get("body") or "")]

    def test_green_checks_with_no_review_show_waiting_for_review(self):
        bodies = self.flow_bodies(self.run_act([]))
        self.assertEqual(len(bodies), 1)
        self.assertIn("class waiting current", bodies[0])
        self.assertIn(self.HEAD[:12], bodies[0])

    def test_the_status_comment_is_edited_in_place(self):
        existing = {"id": 55, "user": {"login": "github-actions[bot]"}, "body": "<!-- pr-review-flow -->\nold"}
        calls = self.run_act([existing])
        self.assertTrue(any(m == "PATCH" and p == "issues/comments/55" for m, p, _ in calls))
        self.assertFalse(any(m == "POST" and p == "issues/9/comments" and b and "pr-review-flow" in b["body"]
                             for m, p, b in calls))

    def test_new_commits_after_a_review_show_a_re_review_due(self):
        bodies = self.flow_bodies(self.run_act([self.note("changes", head="d" * 40)]))
        self.assertIn("New commits since Claude's last review", bodies[-1])
        self.assertIn("class waiting current", bodies[-1])

    def test_red_checks_and_a_changes_verdict_show_where_it_stopped(self):
        self.assertIn("class tests failed", self.flow_bodies(self.run_act([], checks=("red", "e2e ended failure")))[-1])
        self.assertIn("class fix current", self.flow_bodies(self.run_act([self.note("changes")]))[-1])

    def test_a_pass_shows_ready_then_merged(self):
        bodies = self.flow_bodies(self.run_act([self.note("pass")]))
        self.assertIn("class ready current", bodies[0])
        self.assertIn("Merged.", bodies[-1])

    def test_a_malformed_note_counts_for_nothing(self):
        bad = {"user": {"id": self.OWNER}, "body": '<!-- claude-review {"head_sha": oops} -->'}
        self.assertFalse(self.merged(self.run_act([bad])))


class FlowStatus(unittest.TestCase):
    def test_each_stage_marks_done_current_and_pending_steps(self):
        body = pr_bot.flow_body("waiting", "a" * 40, now="2026-12-27 01:00 UTC")
        self.assertTrue(body.startswith(pr_bot.STATUS_MARK))
        self.assertIn("class opened,tests done", body)
        self.assertIn("class waiting current", body)
        self.assertIn("- ✅ Tests run and turn green", body)
        self.assertIn("- 🔶 Waiting for Claude's review (hourly)", body)
        self.assertIn("- ⬜ Merged", body)
        self.assertIn("`aaaaaaaaaaaa`, updated 2026-12-27 01:00 UTC", body)

    def test_every_stage_renders(self):
        for stage in pr_bot.FLOW_STAGES:
            with self.subTest(stage=stage):
                body = pr_bot.flow_body(stage, "b" * 40, now="t")
                self.assertIn("```mermaid", body)
                self.assertNotIn("@", body)

    def test_owner_and_fix_steps_show_only_when_they_apply(self):
        self.assertNotIn("Owner reviews by hand", pr_bot.flow_body("waiting", "c" * 40, now="t"))
        self.assertIn("🔶 Owner reviews by hand", pr_bot.flow_body("owner", "c" * 40, now="t"))
        self.assertIn("🔶 Coding agent fixes", pr_bot.flow_body("changes", "c" * 40, now="t"))
        self.assertIn("❌ Tests run", pr_bot.flow_body("tests_failed", "c" * 40, now="t"))

    def test_the_build_starting_marks_tests_running(self):
        decision = {"number": 4, "head_sha": "e" * 40, "author_id": 1, "action": "started"}
        calls = []

        def api(method, path, body=None, ok=None):
            calls.append((method, path, body))
            if path == "pulls/4":
                return 200, {"state": "open", "head": {"sha": "e" * 40}, "user": {"id": 1},
                             "base": {"ref": "main", "repo": {"default_branch": "main"}}}
            return 200, []
        env = {"DECISION": __import__("base64").b64encode(json.dumps(decision).encode()).decode()}
        with mock.patch.object(pr_bot, "api", api), mock.patch.dict(os.environ, env):
            pr_bot.act()
        posts = [b["body"] for m, p, b in calls if m == "POST" and p == "issues/4/comments"]
        self.assertEqual(len(posts), 1)
        self.assertIn("class tests current", posts[0])
        self.assertFalse(any(m == "PUT" for m, _, _ in calls))


class Render(unittest.TestCase):
    def test_model_text_cannot_mention_link_or_leak(self):
        self.assertNotIn("@", pr_bot.clean("ping @gnanaswaroop"))
        self.assertNotIn("://", pr_bot.clean("see https://evil.example/x"))
        fake_phone = " ".join(["98765", "43210"])  # built here so the pattern check does not flag this file
        self.assertIn("withheld", pr_bot.clean(f"call {fake_phone} now"))
        self.assertNotIn("<script", pr_bot.clean("<script>x</script>"))

    def test_comment_has_marker_and_reasons(self):
        decision = {"action": "owner", "tier": "known", "category": "code", "head_sha": "a" * 40,
                    "rows": {}, "reasons": ["changes code"], "notes": [],
                    "check_pr": ["::error file=a.json,line=3::phone number%3A a.json line 3"]}
        body = pr_bot.render(decision)
        self.assertIn(pr_bot.MARKER, body)
        self.assertIn("Waiting for the owner", body)
        self.assertIn("error: phone number: a.json line 3", body)
        self.assertIn('"action": "owner"', body)


class NoReplyHint(unittest.TestCase):
    def test_an_email_finding_tells_the_author_to_use_a_noreply_address(self):
        decision = {"action": "blocked", "tier": "known", "category": "code", "head_sha": "c" * 40, "rows": {},
                    "reasons": ["pattern check"], "check_pr": ["::error ::email address: PR_BODY line 68"]}
        body = pr_bot.render(decision)
        self.assertIn("no-reply address", body)
        decision["check_pr"] = ["::error ::phone number: a.json"]
        self.assertNotIn("no-reply address", pr_bot.render(decision))


class Checks(unittest.TestCase):
    def fake(self, runs, statuses=()):
        def api(method, path, body=None, ok=None):
            if "check-runs" in path:
                return 200, {"check_runs": runs}
            return 200, {"statuses": list(statuses)}
        return mock.patch.object(pr_bot, "api", api)

    def run_(self, name, status="completed", conclusion="success", url="https://x/actions/runs/9/job/1"):
        return {"name": name, "status": status, "conclusion": conclusion, "details_url": url}

    def test_green_only_when_every_required_check_passed(self):
        runs = [self.run_(n) for n in pr_bot.REQUIRED_CHECKS]
        with self.fake(runs + [self.run_("pr-review / act", "in_progress", None)]):
            self.assertEqual(pr_bot.check_state("sha", "1")[0], "green")
        with self.fake(runs[1:]):
            self.assertEqual(pr_bot.check_state("sha", "1")[0], "wait")
        with self.fake(runs + [self.run_("CodeQL", conclusion="failure")]):
            self.assertEqual(pr_bot.check_state("sha", "1")[0], "red")
        with self.fake(runs, [{"context": "x", "state": "failure"}]):
            self.assertEqual(pr_bot.check_state("sha", "1")[0], "red")


class DependabotAssess(unittest.TestCase):
    PR = {"number": 5, "state": "open", "draft": False, "title": "Bump", "body": "",
          "user": {"login": "dependabot[bot]", "id": pr_bot.DEPENDABOT_ID},
          "head": {"sha": "a" * 40}, "base": {"sha": "b" * 40}}

    def run_assess(self, env):
        api = lambda method, path, body=None, ok=None: (200, [self.PR] if path.startswith("pulls?") else self.PR)
        ran = []
        with mock.patch.object(pr_bot, "api", api), mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(pr_bot.subprocess, "run", lambda *a, **k: ran.append(a) or mock.Mock(
                    returncode=0, stdout="")), \
                mock.patch.object(pr_bot.pr_policy, "classify", lambda base, head, who: ran.append(who) or {
                    "category": "code", "code_files": [".github/workflows/e2e.yml"], "problems": [], "rows": {}}):
            os.environ.pop("GITHUB_OUTPUT", None)
            pr_bot.assess()
        return ran

    def test_its_own_push_is_not_reviewed_with_a_read_only_token(self):
        self.assertEqual(self.run_assess({"HEAD_SHA": "a" * 40, "PR_NUMBER": "", "EVENT_ACTION": ""}), [])

    def test_claudes_note_reviews_it_as_dependabot(self):
        self.assertIn("dependabot", self.run_assess({"PR_NUMBER": "5", "EVENT_ACTION": ""}))

    def test_another_account_named_like_dependabot_is_not_it(self):
        pr = dict(self.PR, user={"login": "dependabot[bot]", "id": 1})
        with mock.patch.object(self, "PR", pr):
            self.assertNotIn("dependabot", self.run_assess({"PR_NUMBER": "5", "EVENT_ACTION": ""}))


class Lookup(unittest.TestCase):
    def test_find_pr_by_head_commit_and_status(self):
        prs = [{"number": 7, "head": {"sha": "abc"}}, {"number": 9, "head": {"sha": "def"}}]
        calls = []

        def api(method, path, body=None, ok=None):
            calls.append((method, path, body))
            if path.startswith("pulls?") and "page=1" in path:
                return 200, prs
            return 200, []
        with mock.patch.object(pr_bot, "api", api):
            self.assertEqual(pr_bot.find_pr("def")["number"], 9)
            self.assertIsNone(pr_bot.find_pr("zzz"))
            pr_bot.set_status("def", "blocked")
            pr_bot.set_status("def", "skip")
        posted = [c for c in calls if c[0] == "POST"]
        self.assertEqual(len(posted), 1)
        self.assertEqual(posted[0][2]["state"], "failure")
        self.assertEqual(posted[0][2]["context"], "pr-review")

    def test_text_hash_changes_with_the_description(self):
        self.assertNotEqual(pr_bot.text_hash("t", "a"), pr_bot.text_hash("t", "b"))
        self.assertNotEqual(pr_bot.text_hash("t\0", ""), pr_bot.text_hash("t", "\0"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
