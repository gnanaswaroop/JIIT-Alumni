Before:

(What a visitor or the owner sees now.)

After:

(What they see once this is merged.)

**How:** (A short note on what changed.)

**Tests:** (The tests added or updated, and how you ran them. Write "data only" for a profile pull request.)

For a code pull request (see [REVIEW.md](https://github.com/gnanaswaroop/JIIT-Alumni/blob/main/REVIEW.md)). Delete it for a profile pull request.
- [ ] One small, incremental step; if it changes what the site or a script does, end-to-end tests, and unit tests where the code has them, added or updated and passing in CI
- [ ] Visible change: works on phone sizes in portrait and landscape, with side-by-side, annotated before and after screenshots attached
- [ ] Icons and images are original, not copied from someone else's work
- [ ] Review comment ends with a pass, changes or n/a verdict per skill, above the `claude-review` marker

---

Keep the part below for a profile pull request, one person only, and delete it for a code pull request. Tick each item the row now has, and write "missing" after any the person's LinkedIn profile doesn't show. See DATA-GUIDELINES.md.

**Profile:** (name and row id)

Required for Verified:
- [ ] LinkedIn profile (`profile_url`, a linkedin.com/in/ address for this person)
- [ ] Branch (`branch_code`, `branch_source`)
- [ ] Up-to-date career: a current role, or a confirmed job history whose last job has ended

Complete profile:
- [ ] Photo from this exact profile, metadata removed (`photo_url`, `static/photos/<id>.jpg`)
- [ ] Career history extracted from the profile (`timeline` work entries, `career_status` confirmed)
- [ ] Other education (`timeline` education entries)
- [ ] Location: city, region and country, with a city-centre pin
- [ ] Other names, if any (`also_known_as`)
- [ ] Sources for anything not on the profile

Checks:
- [ ] Only this person's row changed, with targeted edits
- [ ] `scripts/stamp_updated.py` run, and its stamps committed for this row only
- [ ] No phone, address, personal email, date of birth or other personal data
