#!/usr/bin/env python3
"""Tests for the Verified rule in stamp_updated.py, as DATA-GUIDELINES.md states it.

A row is Verified when it has a LinkedIn profile URL, a branch code, and either a
current role or a confirmed job history whose last job has ended.
Standard library only. Usage: python3 scripts/test_stamp_updated.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import stamp_updated  # noqa: E402


def row(**extra):
    base = {"profile_url": "https://www.linkedin.com/in/asha-rao", "branch_code": "CSE",
            "role": "Engineer", "career_status": "record", "timeline": []}
    base.update(extra)
    return base


def job(frm, to):
    return {"kind": "work", "co": "Acme", "qual": "Engineer", "field": "", "from": frm, "to": to}


class VerifiedRule(unittest.TestCase):
    def status(self, r):
        return stamp_updated.status_for(r)[0]

    def test_link_branch_and_current_role_is_verified(self):
        self.assertEqual(self.status(row()), "verified")

    def test_each_required_field_is_needed(self):
        self.assertEqual(self.status(row(profile_url="")), "unverified")
        self.assertEqual(self.status(row(profile_url="https://www.linkedin.com/company/acme")), "unverified")
        self.assertEqual(self.status(row(branch_code="")), "unverified")
        self.assertEqual(self.status(row(role="")), "unverified")

    def test_a_placeholder_role_does_not_count(self):
        for text in ("Not stated on the profile", "Not shown on profile", "Not named"):
            with self.subTest(text=text):
                self.assertEqual(self.status(row(role=text)), "unverified")

    def test_a_confirmed_history_whose_last_job_ended_counts_without_a_role(self):
        r = row(role="", career_status="confirmed", timeline=[job("2015-01", "2019-06"), job("2019-07", "2024-03")])
        self.assertEqual(self.status(r), "verified")
        self.assertEqual(self.status(row(role="", career_status="confirmed", timeline=[job("2010", "2020")])), "verified")

    def test_a_history_only_counts_when_confirmed_ended_and_dated(self):
        ended = [job("2019-07", "2024-03")]
        self.assertEqual(self.status(row(role="", career_status="record", timeline=ended)), "unverified")
        self.assertEqual(self.status(row(role="", career_status="confirmed", timeline=[job("2019-07", "now")])),
                         "unverified")
        self.assertEqual(self.status(row(role="", career_status="confirmed", timeline=[job("2019-07", "")])),
                         "unverified")
        self.assertEqual(self.status(row(role="", career_status="confirmed", timeline=[])), "unverified")

    def test_education_alone_is_not_a_career(self):
        edu = {"kind": "education", "co": "IIT", "qual": "MS", "field": "", "from": "2005", "to": "2007"}
        self.assertEqual(self.status(row(role="", career_status="confirmed", timeline=[edu])), "unverified")

    def test_the_labels_match_the_status(self):
        self.assertEqual(stamp_updated.status_for(row()), ("verified", "Verified"))
        self.assertEqual(stamp_updated.status_for(row(branch_code="")), ("unverified", "Not verified"))


if __name__ == "__main__":
    unittest.main()
