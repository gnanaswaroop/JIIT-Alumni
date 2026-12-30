# Data contribution guidelines

How to add or update a person so their profile is complete and can become **Verified**. This is for coding agents and people alike. [DATA-NOTES.md](DATA-NOTES.md) explains every field, and [CONTRIBUTING.md](CONTRIBUTING.md) lists what must never go in. Claude's review checks data pull requests against this page.

## One pull request per profile

- Each pull request adds or updates **one person**. Their row in `alumni.json`, plus their photo if there is one, and nothing else.
- Name the person in the title, like "Update Shweta Ahlawat: career and photo".
- Fill in the profile checklist from the pull request template, marking each item as available or missing.
- A pull request that changes several people, or mixes data with code, gets a "changes" review asking to split it. The one exception is a fix that has to touch many rows at once, like renaming a field, which goes to the owner.

## What makes a profile Verified

`scripts/stamp_updated.py` sets `status` from the row itself, so never set it by hand. A row is **Verified** only when all three of these hold:

| # | Required | Field | Counts when |
|---|---|---|---|
| 1 | LinkedIn profile | `profile_url` | A `https://www.linkedin.com/in/...` address for this person. Not a search, a company page or a profile viewer site |
| 2 | Branch | `branch_code` (with `branch_source`) | Not empty |
| 3 | Up-to-date career | `role` (with `company`, `current`) **or** `timeline` and `career_status` | Either a current role that isn't a placeholder such as "Not stated on the profile", **or** a job history read from their own profile (`career_status` `confirmed`) whose last job has ended with a real date (`YYYY-MM` or `YYYY`), with nothing still `now` |

Anything less is **Not verified**. A LinkedIn link on its own isn't enough. A current job isn't required: a confirmed history whose last job has ended counts.

## Branch codes

`branch_code` is the branch as a code from the campus and year's own set. The words for it, and the page it links to, live in that year's meta; a row does not carry them, so there is one place to change a name and nothing on a row to drift from it.

**The valid codes belong to one campus in one year.** Noida 2005 has `ECE`, `IT` and `CSE`, taken from JIIT's student list 2001-05. Another campus, or another year at the same campus, can have a different set, so nothing in the code assumes these three.

They live where that year's data already lives, in `data/campuses/<campus>/<year>/meta.json`, under `branch_codes`:

- a `source` saying where that year's codes came from;
- `codes`, one entry per code keyed by the code, each with its `label`, its page `slug`, any `previous` names the branch has been shown under, and every `wording` that maps to it.

To add a year, add `branch_codes` to that year's own meta with that year's own list as the source: a label, a page slug, any previous names and the wordings a profile might use for each code. Do not reuse another year's codes and do not type a code by hand: a row's code is taken through this lookup, and a branch that maps to none of them goes back to the owner with the wording the profile shows, rather than being guessed or written onto the row.

**Old addresses still work.** A branch page's address is its code. Every other name the branch has carried, its label, any previous name and every wording, is published as a static redirect page that points at the code's page and carries the query string through, so a link saved under the words the filter used, or under a label the page used before it was renamed, still lands on the branch. The pages are generated from the meta at build time and kept out of the sitemap. A value in `?branch=` that is not a code is translated to its code in the browser and the address is rewritten, keeping the other parameters.

`scripts/test_branch_codes.py` checks it. Every campus and year with data has `branch_codes` in its own meta, and a meta without them fails loudly rather than falling back to anything. Every code has a label, a slug and at least one wording, each wording maps back to its own code, and no two codes answer to the same name, since each name becomes a page address. Every row's code is one of its own campus and year's codes, and no row carries a branch label of its own. A row with no branch at all may leave the code empty. On the 2005 list, a row whose branch maps to none of its campus and year's codes is not added: it stays out and goes to the owner with the wording the profile shows. That is the owner's rule for that batch; extending it to any other batch is the owner's call, and nothing here assumes it. Every code in a set is used by at least one row.

## What makes a profile complete

These don't change the Verified status, but they make the profile complete. Fill in each one that the person's own LinkedIn profile shows, and say in the checklist which are missing.

| Item | Fields | Rule |
|---|---|---|
| Photo | `photo_url`, `photo_source`, `static/photos/<id>.jpg` | Only the image on the profile the row links to, with metadata removed. Otherwise leave `photo_source` at `profile-link` and show initials |
| Career history | `timeline` entries with `kind` `work`, `career_status` | Every job with `co`, `qual`, `from`, `to`, newest first. `confirmed` only when read from their own profile |
| Other education | `timeline` entries with `kind` `education` | Degrees beyond the JIIT B.Tech, with `source` `profile` |
| Location | `location`, `lat`, `lng`, `region_pin` | City, state or region, and country only. The pin is the centre of that city or region, at most four decimals. `region_pin` is `true` for an area |
| Current job | `role`, `company`, `current` | As the profile states it. Leave them empty when the last job has ended |
| Other names | `also_known_as`, `name_note` | Only names the person has publicly used |
| Sources | `sources` | Links backing anything that doesn't come from the profile alone |
| Out of date note | `out_of_date_note` | Only when the headline company is the 2005 placement and not the current job |

## How to work on a profile

1. Start from the person's LinkedIn profile as it reads now. LinkedIn is the source. Use a public copy only for what the profile itself doesn't show, and never a profile viewer site.
2. Make targeted edits to that one row. Don't reformat or reorder the file.
3. Check the identity before adding a photo or a career: a namesake with a similar profile address is the most common mistake.
4. Commit the data change, then run `python3 scripts/stamp_updated.py` and commit what it writes. It stamps only the rows this branch changed against its merge base and leaves every other row untouched, so what it writes is that row. If it exits nonzero it has named what it could not do: a base reference that does not exist, or a row only a merge commit changed, whose stamps are then set by hand.
5. Run `python3 scripts/check_pr.py origin/main HEAD` and `python3 -I scripts/test_stamp_updated.py`.
6. Open the pull request with the template's profile checklist filled in.

## Never

Never add phone numbers, street or postal addresses, personal email addresses, dates of birth, ID numbers, family or health details, or people-finder links. Never guess a month, a day or anyone's gender. The full list is in [CONTRIBUTING.md](CONTRIBUTING.md) and [REVIEW_RULES.md](REVIEW_RULES.md).
