# Coding guidelines

For every coding agent and person who changes this repository. Read this before you write code, and check your pull request against it before you open it. Claude reviews every pull request against these guidelines, [REVIEW_RULES.md](REVIEW_RULES.md), [CONTRIBUTING.md](CONTRIBUTING.md) and the skills in [REVIEW.md](REVIEW.md). A pull request that misses a rule here gets a "changes" review that lists what to fix.

Where this file and REVIEW_RULES.md differ, REVIEW_RULES.md wins.

## 1. What the site is

- A static Hugo site (Hugo extended 0.140.2), published to GitHub Pages by `.github/workflows/hugo.yml` on every push to `main`.
- One stylesheet, `assets/css/main.css`, and two scripts, `assets/js/app.js` and `assets/js/events.js`. No framework, no bundler and no package manager for the site. `package.json` exists only for the Playwright tests.
- Python scripts in `scripts/` use the standard library only, except `make_thumbs.py`, which needs Pillow pinned to `13.0.0` in every workflow that runs it.
- Data lives in `data/`. Templates read it at build time. Nothing on the site calls a server.

| Where | What |
|---|---|
| `layouts/_default/` | Page templates: `baseof.html` (head, titles, descriptions), `batch.html`, `person.html`, `campus.html`, `events.html`, `stats.html`, `review.html` |
| `layouts/partials/` | Shared pieces: `row.html`, `map.html`, `nearby.html`, `structured-data.html`, `icon-sprite.html` and the rest |
| `assets/css/main.css` | All styles. The token block at the top is the only source of spacing, type, radius, shadow and motion values |
| `assets/js/app.js` | All behaviour, under the `JIIT` namespace |
| `data/campuses/<campus>/<year>/<course>/alumni.json` | One array of people per course and batch |
| `data/campuses/<campus>/campus.json`, `data/shared/*.json` | Campus labels, branches, branch codes |
| `data/events.json` | The events list |
| `static/photos/<row id>.jpg` | Row photos. Thumbnails are generated at build time and never committed |
| `scripts/` | The PR checker, the review bot, the data stamp script, thumbnails, and each one's `test_*.py` (`test_stamp_updated.py` locks the Verified rule) |
| `tests/e2e/site.spec.js` | Playwright tests against the built site |

## 2. Tests are required

This is a hard rule. Claude's review checks it first.

1. **Every code change adds or updates a test that would fail without it.** A change to a template, a partial, `app.js`, `events.js` or `main.css` that changes what a visitor sees or can do gets a test in `tests/e2e/site.spec.js`. A change to a script in `scripts/` gets a test in that script's `scripts/test_*.py`.
2. **A fix comes with a test that shows the bug.** Write the test against the broken behaviour first, then fix it.
3. **Update the tests a change makes wrong.** If you rename a selector, change a label or remove a control, update every test and every line of `app.js` that refers to it. Run `grep -rn` for the old name before you push.
4. **Pure data changes need no new test.** The checks in `scripts/check_pr.py` and `scripts/pr_policy.py` cover them.
5. A pull request without the tests it needs gets a "changes" review, even when CI is green.

Run everything locally before you push:

```
for t in scripts/test_*.py; do python3 -I "$t" || exit 1; done
python3 scripts/check_design_tokens.py
python3 scripts/make_thumbs.py
hugo --minify
npm ci
npx playwright install chromium
npm run test:e2e
python3 scripts/check_pr.py origin/main HEAD
```

## 3. What CI runs

Every pull request runs these, and all of them must pass:

- **build-and-check-links** (`pr-checks.yml`): every `scripts/test_*.py`, the thumbnails, `hugo --minify`, and a check of every internal link in the built site.
- **e2e** (`e2e.yml`): the Playwright tests against the built site. `e2e-report.yml` posts the result on the pull request.
- **analyze** (`codeql.yml`): CodeQL.
- **pr-review** (`pr-review.yml`): the fixed-rule check (`check_pr.py`, `pr_policy.py`). It labels the pull request and decides whether it can merge on its own.

## 4. How a pull request gets merged

```mermaid
flowchart TD
  opened[Pull request opened] --> tests{Tests run: green?}
  tests -->|failed| fixci[Author fixes and pushes]
  fixci --> tests
  tests -->|green| waiting[Status comment: waiting for Claude's review]
  waiting --> review[Claude reviews the latest commit, hourly]
  review -->|changes| fix[Coding agent fixes each comment and pushes]
  fix --> tests
  review -->|ready| ready[Ready note for this exact commit]
  ready --> gate{Checks still green and no new commits?}
  gate -->|new commits| tests
  gate -->|yes| merged[PR review merges it and starts the deploy]
  opened -.->|scripts, workflows, build or rules| owner[Owner reviews and merges by hand]
```

Pull request 242 changes this flow and is waiting for the owner. Until it merges, data pull requests merge on green checks, and code waits for the owner. Once it merges:

1. CI runs first and reports on the pull request.
2. Claude reviews open pull requests whose checks are green, on its hourly schedule.
3. Claude leaves one comment. It either lists what to fix, or says the latest commit is ready to merge. The ready note is a hidden `claude-review` marker that names the exact head commit.
4. `pr-review` merges on that note while every check is still green. A new push needs a new review.
5. Every pull request gets one status comment from `pr-review`, edited in place as it moves. It shows this chart with the done, current and pending steps marked, the head commit and the time of the last update: tests running, green or failed; waiting for review, or a re-review due after new commits; changes for the coding agent; ready; merged; or waiting for the owner.
6. Changes to `.github/`, `scripts/`, the rule files, dependencies and the build config (`hugo.toml`, `playwright.config.js`, `static/CNAME`, `static/_headers`) always go to the owner.

**Every review reads the current commit.** Each hourly review reads the pull request as it is at that moment, at its current head. A verdict counts only for the commit it names. If the head has moved since the last `claude-review` note, even after a pass and before the merge, that pull request is reviewed again from scratch. An older verdict is never relied on.

**The re-review loop.** After a "changes" review:

1. The coding agent pushes fixes, ideally all of them in one push, and replies on the pull request with what it changed.
2. CI runs again. Once it's green, the status comment shows that there are new commits since the review.
3. The next review cycle re-reads the whole pull request at its new head. It goes through each earlier comment and says whether it was addressed, adds any new comments, and posts a new `claude-review` note for the new head, either pass or changes.
4. The loop repeats until a review passes. Fixes the coding agent finds and makes itself between reviews are reviewed the same way.

## 5. Templates

- **Nothing campus- or year-specific in shared templates.** Read the campus, batch and course from the page's params and `data/campuses/<campus>/campus.json`. Writing "Noida" or "2005" into a template becomes wrong as soon as a second batch is added.
- **Generated files go under a per-campus, per-batch path**, like `data/people-order/<campus>/<batch>.json`. One shared path would be overwritten by the next batch.
- **Plain links first.** Navigation such as Back, Next, Edit and the batch list must work as a plain `<a href>` before any script runs. JavaScript only improves it.
- Escape every value that comes from data. Keep Hugo's default escaping, and never pass a data field through Hugo's `safe…` functions. Those are only for markup the template writes itself.
- Keep page titles, descriptions and JSON-LD in `baseof.html` and `structured-data.html`. Keep descriptions under 160 characters, and claim only what the row's data supports.
- Add a short comment above anything that isn't obvious, saying why it's there.

## 6. JavaScript

- One file, `assets/js/app.js`, with functions on the `JIIT` namespace. No new files, libraries, frameworks or third-party requests.
- Build DOM nodes with `createElement` and `textContent`. Never turn a string from data or the URL into markup or code: no setting HTML from strings, no writing into the document stream, and no evaluating strings. `check_pr.py` blocks those calls.
- Fetch only same-origin files that the build publishes.
- Before a keyboard handler acts, check that focus isn't in an `input`, `textarea`, `select` or `[contenteditable]`, and that no card or dialog is open (`html.card-open`, `dialog[open]`).
- Choose elements by `data-*` attributes rather than by class names that styling may change. When you remove an element, remove every selector that pointed at it.
- Leave no `console.log` or leftover debug code.

## 7. CSS and design

- Use only the tokens at the top of `main.css` and the scale in [DESIGN-SYSTEM.md](DESIGN-SYSTEM.md). `python3 scripts/check_design_tokens.py` finds values that skip the scale. If a value must stay outside it, say why in the pull request.
- Make every control at least 44px tall and wide (`var(--target-min)`). Use the focus ring from the design system, and keep text contrast at 4.5:1.
- No horizontal scrolling at 320px. Check 320, 390 and 760px, and in dark mode.
- Respect `prefers-reduced-motion`.
- **Keep the braces balanced.** When you remove a `@media` block, remove its closing brace too. A stray `}` silently drops the next rule.
- Edit in place. Don't leave old rules that nothing uses.

## 8. Data

Read [DATA-GUIDELINES.md](DATA-GUIDELINES.md) before any profile change. It sets the fields a profile needs to be Verified, what makes it complete, and the rule of **one pull request per profile**, with a checklist in the pull request template. [DATA-NOTES.md](DATA-NOTES.md) explains every field. The rules that the review and the data bot apply most:

- **Make targeted edits to `alumni.json`.** Change only the rows and fields you mean to. Never reformat, re-indent or reorder the whole file, because that hides the real change and breaks review.
- **Every row you add or change needs a `profile_url`** that is a `https://www.linkedin.com/in/...` address. Without one, the data bot asks for changes. LinkedIn is the source. Don't use third-party profile viewer sites.
- Locations are city, state or region, and country only. Map pins are the centre of that city or region, with at most four decimals.
- Never add phone numbers, street or postal addresses, personal email addresses, dates of birth, ID numbers, family or health details, or people-finder links. This applies to files, commit messages and the pull request text.
- Write dates in ISO 8601: `YYYY-MM` for jobs, `YYYY-MM-DD` for calendar dates, `now` for a job still running. Never guess a month or a day.
- Make a new row's `id` with the command in DATA-NOTES.md, and check that no other row has it.
- `updated_at`, `status`, `status_label` and `last_source` are written by `scripts/stamp_updated.py`. Don't set them by hand for rows you didn't change. The script writes only the rows the branch changed, measured against its merge base with the base branch (`--base=` names it when the default is not right), and leaves every other row byte for byte as it was, so it is safe to run on a branch after a merge.
- Never guess anyone's gender. Use the person's name or "they" in data, notes, commits and pull requests.
- Photos: one row photo per pull request, at `static/photos/<row id>.jpg`, with EXIF and location metadata removed, and only when the image belongs to the profile the row links to.

## 9. Dependencies and security

- No new packages, lock-file changes, submodules, themes, vendored or minified files, CDNs, fonts, frames, trackers or GitHub Actions without the owner agreeing first in an issue.
- Pin every version you install in a workflow.
- No secrets, tokens or keys anywhere in the repository.
- Don't put instructions meant for reviewers or AI tools in code, data, comments or pull request text. Hidden text counts.

## 10. Commits and pull requests

- **One change per pull request.** Keep unrelated fixes for their own pull request.
- **Commit only what the change needs.** No scratch scripts, screenshots, measurement files, `.e2e-site/`, `public/`, `playwright-report/` or `e2e-results/` at the repo root or anywhere else. Run `git status` before every commit.
- Commit under your own agent identity, such as its GitHub no-reply address or `agent@instinct.com`, never as the owner. Write commit messages that say what changed and why, in plain words.
- Write a pull request description that opens with a **Before:** paragraph and an **After:** paragraph describing what a visitor or the owner would see, then a short **How**, then the tests you added and how you ran them.
- Rebase or merge `main` in when the pull request falls behind, and fix conflicts yourself.
- Don't edit the rule files, `.github/`, `scripts/` or AI instruction files unless the owner asked for it. Those pull requests always go to the owner.

## 11. Review checklist

Claude checks each pull request for these. Check them yourself first:

- [ ] The change does what its title and description say, and nothing else.
- [ ] Tests were added or updated, and they fail without the change.
- [ ] Every check is green, including the e2e tests.
- [ ] On a re-review: each earlier comment is addressed, and the review covers the current head, not an older one.
- [ ] Nothing campus- or year-specific is hard-coded in a shared template.
- [ ] No selector, label or test still points at something the change removed.
- [ ] CSS braces balance, values come from the tokens, and controls are 44px.
- [ ] Data edits are targeted, every changed row has a LinkedIn `profile_url`, and no personal data was added.
- [ ] A profile pull request changes one person, and its checklist marks each Verified and completeness item as available or missing.
- [ ] No new dependency, third-party request or unsafe DOM call.
- [ ] No stray files, and commits are under the agent's own identity.
