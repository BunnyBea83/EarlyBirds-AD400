<p align="center">
  <img src="docs/images/birdseye-logo.png" alt="Birdseye logo: a bird perched at the top of a rising line chart in front of a striped rising sun" width="360">
</p>

<h1 align="center">Birdseye</h1>

<p align="center"><em>A bird's-eye view of the job market.</em></p>

Birdseye helps job seekers catch hiring trends early. Using public job posting data and Python-based text analysis, it shows which skills employers ask for most and presents the findings in clear visuals for non-technical users. Birdseye is built by the Early Birds team for CareerPath Solutions.

## MVP features

- **Lookout:** analyzes job descriptions to find the skills employers ask for most.
- **Flight Paths:** compares two roles side by side to show which skills they share and which are unique to each.
- **Birdseye View:** presents the findings in clear charts designed for non-technical users.

## Repository

Canonical repository: [BunnyBea83/EarlyBirds-AD400](https://github.com/BunnyBea83/EarlyBirds-AD400)

## Prerequisites

- **Python 3.11** (supported runtime; see `.python-version`)
- **Git**

All tools used in this project are free.

## Setup

1. Clone the repository and move into it:

   ```bash
   git clone https://github.com/BunnyBea83/EarlyBirds-AD400.git
   cd EarlyBirds-AD400
   ```

2. Create a virtual environment **with Python 3.11**. Name the version explicitly, since plain `python` may point to a different version (for example Anaconda's):

   - Windows: `py -3.11 -m venv .venv`
   - macOS / Linux: `python3.11 -m venv .venv`

   If you use Anaconda and your prompt shows `(base)`, run `conda deactivate` first.

3. Activate it. Do this every time you open a new terminal:

   - Windows (PowerShell): `.venv\Scripts\Activate.ps1`
   - Windows (Command Prompt): `.venv\Scripts\activate.bat`
   - macOS / Linux: `source .venv/bin/activate`

   Your prompt should now start with `(.venv)`, and `python --version` should say 3.11.

4. Install dependencies **from the repository root** (the folder with this README). This also installs the project's own `birdseye` package:

   ```bash
   pip install -r requirements.txt
   ```

   Check that it worked: `python -c "import birdseye; print(birdseye.__version__)"` should print `0.1.0`.

5. Download the dataset (one time, a few minutes):

   ```bash
   python scripts/download_data.py
   ```

   The files go into `data/raw/`. If Kaggle asks you to log in, see [`data/README.md`](data/README.md).

## Build the database

Clean the raw data and save it to a SQLite database:

```bash
python scripts/clean_data.py
```

It prints each cleaning step with its row counts, and creates:

- **`data/processed/birdseye.db`**: the cleaned postings in a table named `postings`. Not committed; everyone builds their own copy with this command.
- **`docs/data/cleaning_report.md`**: row counts for every step, how missing values were handled, join results, known limitations, a data dictionary and a profile of the raw files. Committed, so the team can see the latest results.

### Looking at the database

**Two free options:**

1) In VS Code, with the SQLite extension (alexcvzz):
* press Ctrl+Shift+P and run SQLite: Open Database
* pick data/processed/birdseye.db. The SQLITE EXPLORER panel appears at the bottom of the Explorer sidebar, listing the postings table and its columns.
* To query it, run SQLite: New Query
   * type a query
   * then right-click → Run Query (or Ctrl+Shift+Q).
   * Select only the columns you need; the full description column makes results slow and hard to read.
2) [DB Browser for SQLite](https://sqlitebrowser.org/dl/):
* open birdseye.db to scroll the table like a spreadsheet,
* or run SQL in its Execute SQL tab. Better for browsing all the rows.

**A quick check that the cleaning worked (both numbers should match):**
sql
```SELECT COUNT(*), COUNT(DISTINCT job_id) FROM postings;```

Close the database in either tool before running clean_data.py again, or Windows may lock the file.

The cleaning steps are in scripts/clean_data.py; how each one works is in scripts/cleaning_functions.py.

## Extract skills

After building the database, run:

```bash
python scripts/extract_skills.py
```

This reads cleaned descriptions in chunks and stores unique canonical skills
in `skills`, linked to postings through `posting_skills`. It reports progress
and final counts. Rerunning replaces old matches without duplicates. Run it
again whenever you rebuild the cleaned database.

Use `--db PATH` for another cleaned database or `--batch-size 500` to change
the number of descriptions read at once. See [skill extraction](docs/skill_extraction.md)
for vocabulary coverage and matching limitations.

## View skill demand

Build the database and run skill extraction, then save each role's top skills:

```bash
python scripts/build_role_profiles.py --db data/processed/birdseye.db
```

Run it after every extract_skills.py run. The dashboard's "Role skill profile" and "How well do my skills match a role?" sections need it. Then run `streamlit run app.py` from the repository root. Set `BIRDSEYE_DB` to use another database path.

### Course recommendations

Sign in to get recommendations from your saved profile skills, including skills imported from your resume. You can also add skills under **Your skills**. Select a target role or choose **Learning interests** to refine the results. The dashboard uses your saved target role when none is selected and refreshes results when your profile or selections change. Learning interests last for the current browser session.

The recommendations use a curated set of [LinkedIn Learning courses](https://www.linkedin.com/learning/search?entityType=COURSE). To expand coverage, add verified course listings and matching tags in `src/birdseye/course_catalog.py`. Use Birdseye skill names and role labels for matching. In synthetic demo mode, select **Python** under **Your skills** to see related courses with no target role or learning interests selected.

Select **Use synthetic demo data** in the sidebar to try the dashboard without
downloading data. See [skill counting rules](docs/skill_summary.md).

## Accounts

Accounts are optional: the dashboard works the same without one. Birdseye runs
locally, so each person's accounts live in their own database file,
`data/processed/accounts.db`. It's separate from `birdseye.db`, so rebuilding the
job data never removes accounts, and it's ignored by Git. It's created automatically
the first time someone creates an account or runs one of the account scripts.

Add the shared test users once, so everyone has the same logins and sample profiles:

```bash
python scripts/setup_accounts.py --seed
```

| Name | Email | Password | Role |
|---|---|---|---|
| Test User | `test@birdseye.dev` | `birdseye123` | user |
| Second Tester | `test2@birdseye.dev` | `birdseye123` | user |
| Admin User | `admin@birdseye.dev` | `birdseye123` | admin |

Each test user also gets a sample profile (location, role_title, a few skills and one
job), saved in the same accounts file. Running `--seed` again never overwrites or
duplicates a profile that already exists. Deleting a user deletes their profile too.

These are test passwords only. To sign in or make your own account, open **Sign in
or create an account (optional)** in the dashboard sidebar. Once signed in, the
sidebar shows your name and a **Sign out** button. Reloading the browser tab also
signs you out. Passwords are stored only as salted scrypt hashes, never as plain text.

Once signed in, open **Account** from the sidebar to see and edit your profile: target
role, location, skills (search by name or synonym), work experience and current resume.
**Edit profile** opens a form; **Save** checks and saves it, **Cancel** discards your
changes. Jobs are added with **Add a job** and deleted with **Remove**. You can only ever
see and change your own profile.

To make a page that only signed-in users can see, call `require_login()` from
`birdseye.auth_view` at the top of it. It returns the signed-in user, or shows the
sign-in forms and stops the page.

Admin tasks, from the command line:

```bash
python scripts/manage_accounts.py list
python scripts/manage_accounts.py reset-password test@birdseye.dev
python scripts/manage_accounts.py delete test@birdseye.dev
```

Set `BIRDSEYE_ACCOUNTS_DB` to use another accounts file.

### Resume upload

Sign in, then open **Resume Upload** from the sidebar. Upload a text-based PDF
(up to 20 pages) or UTF-8 text file, up to 5 MB. Review, edit, or remove suggested
skills and jobs before selecting **Save to profile**. Canceling leaves the profile
untouched. Imports preserve existing profile entries and save the original resume
in the local accounts database. Scanned PDFs need a text export first.

## Run the tests

From the repository root, with the virtual environment active:

```bash
python -m pytest
```

A successful run reports all tests passing, including cleaning, skill extraction,
storage, and batch processing. Running it as `python -m pytest`, rather than plain
`pytest`, guarantees it uses the environment's Python.

## Troubleshooting

| Problem | Fix |
|---|---|
| `python --version` shows something other than 3.11 | The environment isn't active, or was made with another version. Activate it (step 3); if it's still wrong, delete `.venv` and recreate it with step 2. |
| `ModuleNotFoundError: No module named 'pandas'` (or another package) | Packages aren't installed in the active environment. Run step 4. |
| `ModuleNotFoundError: No module named 'birdseye'` | Run step 4 from the repository root. `src/birdseye/__init__.py` is imported, not run directly. |
| `ModuleNotFoundError: No module named 'cleaning_functions'` in tests | `pytest.ini` must say `pythonpath = scripts`. |
| Warnings mentioning `anaconda3` when running tests | Anaconda's Python is being used instead of the environment's. Run `conda deactivate`, activate the environment, and use `python -m pytest`. |
| PowerShell says running scripts is disabled | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again. |
| "Permission denied" deleting `.venv` | Something still uses it. Run `deactivate`, close VS Code and other terminals, then try again. |
| `database is locked` when running `clean_data.py` | Close DB Browser (or any other program with `birdseye.db` open) and run it again. |
| The dashboard says the role profiles are out of date, or asks you to build them | The stored profiles are older than the postings, the skills or the profile rules. Rebuild them: python scripts/build_role_profiles.py --db data/processed/birdseye.db |

## Project structure

```
├── src/birdseye/                Application package
├── scripts/
│   ├── download_data.py         Download the dataset from Kaggle
│   ├── clean_data.py            Run the cleaning steps in order
│   ├── cleaning_functions.py    How each cleaning step works
│   ├── setup_accounts.py        Create the accounts database, test users and sample profiles
│   └── manage_accounts.py       List users, reset passwords, delete users
├── tests/                       Automated tests (run with python -m pytest)
├── docs/
│   ├── data/cleaning_report.md  Latest cleaning results (generated)
│   └── images/                  Logo and other images
├── app.py                       Dashboard (main page)
├── pages/
│   └── 2_Account.py             Account page: view and edit your profile (signed-in users)
├── data/                        Local data (see data/README.md; never committed)
│   ├── raw/                     Downloaded Kaggle files
│   ├── processed/birdseye.db    Cleaned database (generated)
│   └── processed/accounts.db    Local user accounts (generated)
├── requirements.txt             Pinned Python dependencies (also installs src/birdseye)
├── pyproject.toml               Makes src/birdseye importable as `import birdseye`
├── pytest.ini                   Test settings
├── .python-version              Supported Python version
├── CHANGELOG.md                 Record of changes per sprint
└── CONTRIBUTING.md              How to contribute
```

## Data

The dataset is not stored in this repository. `python scripts/download_data.py` downloads it from Kaggle into `data/raw/`, and `python scripts/clean_data.py` builds the database from it. See [`data/README.md`](data/README.md) for details.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for branch naming, Jira references, and the pull request process.

## Stack

- **Language:** Python 3.11
- **Database:** SQLite (built into Python)
- **Data download:** kagglehub
- **Data handling:** pandas
- **Dashboard:** Streamlit
- **Charts:** Plotly
- **Tests:** pytest

Exact versions are pinned in `requirements.txt`.