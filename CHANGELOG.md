# Changelog

All notable changes to Birdseye are recorded in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). Each sprint ends with a release.

<!--
HOW TO ADD AN ENTRY (every PR that changes behavior, data or setup)

1. Add one line under the right heading in [Unreleased] below.
2. Start with the Jira key, then say what changed for the reader, not how you coded it.
   Good: - TA4-54: Top skills summary can be filtered by role.
   Avoid: - Refactored filter function in summary.py.
3. Add the PR number at the end, like (#12).
4. Only use the headings you need; leave the others empty.

Headings:
  Added       new features or charts
  Changed     changes to existing behavior
  Fixed       bug fixes
  Removed     features taken out
  Data        dataset, cleaning or skill extraction changes
  Infrastructure  repo, tooling, environment or CI changes

Skip the changelog for typo fixes, formatting or comment-only PRs.
-->
## [Unreleased]

### Added

- TA4-9: Personalized LinkedIn Learning course recommendations based on skills, interests, and target role. (#28)
- TA4-81: Optional account creation (first and last name, email and password) from the dashboard sidebar. Accounts are stored locally with hashed passwords, with shared test users (`scripts/setup_accounts.py --seed`) and command-line admin tasks (`scripts/manage_accounts.py`).
- TA4-81: Optional account creation (first and last name, email and password) from the dashboard sidebar. Accounts are stored locally with hashed passwords, with shared test users (`scripts/setup_accounts.py --seed`) and command-line admin tasks (`scripts/manage_accounts.py`).(#24)
- TA4-82: Sign in and sign out from the dashboard sidebar. Signing in is optional; the dashboard works the same without it. Creating an account signs you in, and pages can require a signed-in user with `require_login()`.(#25)
- TA4-97: Accounts can store a profile: location, role_title, skills, work experience and resume records, all removed when the account is deleted. `scripts/setup_accounts.py --seed` gives each test user a sample profile.(#26)
- TA4-98: Account page for signed-in users: see your profile, edit your target role, location and skills (Save or Cancel), add and remove jobs, and see your current resume.(#28)
- TA4-12: Upload a PDF or text resume, review extracted skills and jobs, and save them to your profile.
- TA4-83/TA4-84: Search postings by title and company, pick two to five, and see each posting's title, company and skills, with the skills shared by two or more postings and the skills found in only one.
- TA4-14: "Most requested skills, tools and technologies": three tabs list each item with the number of postings that mention it, counted once per posting and sorted highest first, with a message in any tab that has no data.
- TA4-81: Optional account creation (first and last name, email and password) from the dashboard sidebar. Accounts are stored locally with hashed passwords, with shared test users (`scripts/setup_accounts.py --seed`) and command-line admin tasks (`scripts/manage_accounts.py`).
- TA4-101: Jobs on the Your profile page can be edited (Edit, then Save job or Cancel), not just added and removed.

### Changed

### Fixed

### Removed

### Data

### Infrastructure


<!--
AT SPRINT END (PM)

1. Copy the [Unreleased] section below this comment.
2. Rename it to: ## [0.X.0] - Sprint name - YYYY-MM-DD
3. Delete any empty headings in the copied section.
4. Leave a fresh, empty [Unreleased] section at the top.
-->

## [0.1.0] - Soar 1 - 2026-11-19

### Added

- TA4-48/TA4-50: Added “How well do my skills match a role?”: pick a role and your skills to see how many of the role’s top skills you have (“7 out of 20”), with the skills you have and the ones you’re missing listed by demand.
- TA4-41: Added a skill picker: alphabetical, duplicate-free skill list with live, synonym-aware search multi-select with per-skill removal.
- TA4-52: The dashboard now has a role dropdown: choose one role from the full list, and picking another replaces it.
- TA4-54: The dashboard now shows the 15 most requested skills across all postings, with each skill’s share of postings, and lets you filter the list by role.
- TA4-59: Compare two roles side by side: pick any two roles to see which of their top skills they share and which are unique to each, with each skill’s share of postings and a plain-language summary.
- TA4-46: Verify raw-to-cleaned-to-skills processing, catalog consolidation, record errors, reruns, and database rebuilds with isolated functional tests.
- TA4-37: Process cleaned postings in chunks with record validation, warning logs, stored catalog matching, and structured outcomes.
- TA4-44: Add reviewed skill/alias management and confirmed consolidation that preserves posting associations.
- TA4-40: Extract canonical skill mentions with case, whitespace, alias, and punctuation support.
- TA4-67: Compare demand for the top 20 skills across roles in a heatmap. (#12)
- TA4-66: Show the top requested skills by role as horizontal bars. (#11)
- TA4-65: Report ranked skills and category totals by role. (#10)
- TA4-64: Map job titles to standard roles for skill comparisons. (#9)
- TA4-45: Cleaning report with step-by-step row counts, missing-value choices, known limitations and a data dictionary (`docs/data/cleaning_report.md`). (#2)

### Changed

- TA4-48/TA4-50: Role profiles now leave out skills that fewer than 1% of a role’s postings mention.

### Fixed

- TA4-37: Show specific extraction error hints for missing or locked databases without suggesting a rebuild for unrelated failures. (#7)
- TA4-42: Normalize capitalization and whitespace when saving canonical skill links. (#5)
- TA4-44: Preserve a skill's category when renaming unless a replacement or explicit None is provided. (#6)

### Removed


### Data

- TA4-42: Save one canonical skill link per posting and replace previous matches atomically on reruns.
- TA4-38: Add the canonical skills catalog, optional categories, normalized aliases, and posting relationships in SQLite.
- TA4-39: Raw postings, company and industry files load into a SQLite database (`data/processed/birdseye.db`) with `python scripts/clean_data.py`. (#2)
- TA4-47: Duplicate job IDs, postings with no title or description, and repeated postings (same company, title, description and location) are removed. (#2)
- TA4-43: Dates are YYYY-MM-DD, salaries have yearly versions, work types and experience levels use one spelling, locations read "City, ST", and ZIP and FIPS codes keep leading zeros. (#2)
- TA4-49: Each posting includes its company details and industries, with no postings duplicated. (#2)
- TA4-41: User can add their own skills in one (non-persistent) session.

### Infrastructure

- TA4-74: Repository set up with README, contribution guide, changelog, pinned dependencies and a smoke test. (#1)
- TA4-74: One-command dataset download with `python scripts/download_data.py`. (#1)
- TA4-74: The `birdseye` package can be imported anywhere after `pip install -r requirements.txt`. (#1)
- TA4-24: Tests for the cleaning rules; README and data README explain building and viewing the database. (#2)