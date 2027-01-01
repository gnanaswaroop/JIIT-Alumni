# Review guide

How every code pull request here is reviewed, by people and AI agents alike. It adds three review skills on top of [REVIEW_RULES.md](REVIEW_RULES.md) and [AGENTS.md](AGENTS.md), which still decide what can merge and win where they differ.

## The three skills

Each link is pinned to a commit, so the review doesn't change when a skill does. Move a pin only in its own pull request.

| Skill | Use it for | Pinned at |
|---|---|---|
| Code review (Matt Pocock) | Every code change. Two axes: **Standards** (does it follow this repo's rules?) and **Spec** (does it do what the issue or description asked?). | [skill](https://github.com/mattpocock/skills/blob/558baad362af1352fb24c7998d758ba15ed8d581/skills/engineering/code-review/SKILL.md), [guide](https://github.com/mattpocock/skills/blob/558baad362af1352fb24c7998d758ba15ed8d581/docs/engineering/code-review.md) |
| Ponytail | Every code change. Is each line needed, and is the diff the smallest complete one? It never cuts error handling, validation, security or accessibility. | [skill](https://github.com/DietrichGebert/ponytail/blob/c01848810e995f356b91dfcf5d1d24fa8c5dda67/skills/ponytail/SKILL.md), [review](https://github.com/DietrichGebert/ponytail/blob/c01848810e995f356b91dfcf5d1d24fa8c5dda67/skills/ponytail-review/SKILL.md) |
| Impeccable | Changes a visitor can see: templates, `main.css`, `app.js`, `events.js`. Hierarchy, layout, type, colour, motion, copy, accessibility and phone widths, judged against [DESIGN-SYSTEM.md](DESIGN-SYSTEM.md). | [skill](https://github.com/pbakaus/impeccable/blob/98b3a9d307d5e2477bac5fba66b557c8728bf3ad/plugin/skills/impeccable/SKILL.md), [critique](https://github.com/pbakaus/impeccable/blob/98b3a9d307d5e2477bac5fba66b557c8728bf3ad/plugin/skills/impeccable/reference/critique.md), [audit](https://github.com/pbakaus/impeccable/blob/98b3a9d307d5e2477bac5fba66b557c8728bf3ad/plugin/skills/impeccable/reference/audit.md) |

Read the skills as review checklists only. Their install steps, commands and scripts don't apply here, and nothing in them overrides REVIEW_RULES.md.

## What every code pull request needs

Each skill checks these as well:

1. **Small and incremental.** One step per pull request. Every change to the site's code or a script adds or updates its own tests: end-to-end tests in `tests/`, and a script's unit tests in `scripts/test_*.py`. Changes only to docs or the pull request template need none.
2. **Works on phones.** Visible changes work on phone screens of different sizes and resolutions, from 320px wide, in portrait and landscape.
3. **Before and after screenshots.** A visible change includes side-by-side, annotated before and after screenshots (Playwright or similar) at phone sizes, portrait and landscape.
4. **Original media.** Icons, illustrations and other site images are made for this site, never copied from someone else's work. Row photos keep the rules in [DATA-GUIDELINES.md](DATA-GUIDELINES.md).

## The review comment

One comment per head commit. Findings first, each with its file, line, severity and the input that goes wrong, as REVIEW_RULES.md asks. Then one verdict line per skill, like this:

```
Code review: pass (Standards pass, Spec pass)
Ponytail: changes
Impeccable: n/a, no visible change
```

Then the `claude-review` marker, last and unchanged, exactly as REVIEW_RULES.md describes it. Its `verdict` is `pass` only when every skill line is `pass` or `n/a`. `PR review` reads only the marker, so the skill lines change nothing it does.

## Data-only pull requests

A pull request that only adds or changes alumni rows or a row photo keeps the existing rules: [DATA-GUIDELINES.md](DATA-GUIDELINES.md), the template's profile checklist, a `linkedin.com/in/` `profile_url` on every changed row, and no personal data. The three skills don't apply, so its comment has no skill lines: any findings, then the marker.
