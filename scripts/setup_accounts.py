"""Create the local accounts database and, optionally, add the shared test users.

    python scripts/setup_accounts.py           create data/processed/accounts.db
    python scripts/setup_accounts.py --seed    also add the test users and their sample profiles below

The app creates the tables itself on first run, so this is mainly for --seed.
These passwords are for local testing only. Never use a real password here.
"""

import argparse
import sys
from contextlib import closing
from pathlib import Path

from birdseye import accounts, profiles

# Shared test logins, also listed in the README.
TEST_USERS = [
    # (first name, last name, email, password, role)
    ("Test", "User", "test@birdseye.dev", "birdseye123", "user"),
    ("Second", "Tester", "test2@birdseye.dev", "birdseye123", "user"),
    ("Admin", "User", "admin@birdseye.dev", "birdseye123", "admin"),
]

# Sample profile for each test user, keyed by email.
# Skill names match the skills catalog and target roles match the standard roles (roles.py),
# so they line up with the skill picker and role dropdowns.
TEST_PROFILES = {
    "test@birdseye.dev": {
        "location": "Seattle, WA",
        "target_role": "Data Analyst",
        "skills": ["Python", "SQL", "Microsoft Excel", "Tableau"],
        # (title, company, start "YYYY-MM", end "YYYY-MM" or None for current)
        "experience": [("Junior Data Analyst", "Northwind Traders", "2024-06", None)],
    },
    "test2@birdseye.dev": {
        "location": "Portland, OR",
        "target_role": "Data Engineer",
        "skills": ["JavaScript", "React", "SQL", "Git", "Docker"],
        "experience": [("Front-End Developer", "Contoso Ltd", "2022-01", "2025-08")],
    },
    "admin@birdseye.dev": {
        "location": "Vancouver, WA",
        "target_role": "Project Manager",
        "skills": ["Project Management", "Communication", "Power BI"],
        "experience": [("Operations Coordinator", "Fabrikam Inc", "2021-03", None)],
    },
}


def main() -> int:
    """Create the accounts database, and add the test users if --seed is given."""
    # Read the command-line options (--help shows the first line of this file's docstring).
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # No --db means the same file the app uses.
    parser.add_argument("--db", type=Path, default=None,
                        help="accounts database (default: BIRDSEYE_ACCOUNTS_DB or data/processed/accounts.db)")
    parser.add_argument("--seed", action="store_true", help="add the shared test users")
    args = parser.parse_args()

    # Open the database, creating the file and users table if they're missing.
    with closing(accounts.connect(args.db)) as conn:
        print(f"Accounts database ready at {args.db or accounts.accounts_db_path()}")

        # Add each test user, unless it already exists.
        if args.seed:
            for first_name, last_name, email, password, role in TEST_USERS:
                # Skip existing users, so running --seed twice is safe.
                user = accounts.get_user_by_email(conn, email)
                if user:
                    print(f"  {email} already exists, skipped")
                else:
                    user = accounts.create_user(conn, first_name, last_name, email, password, role=role)
                    print(f"  added {email} ({role})")
                # Give the user a sample profile, unless they already have one.
                seed_profile(conn, user.user_id, email)
            print(f"Test password for all test users: {TEST_USERS[0][3]}")
    # 0 means success
    return 0


def seed_profile(conn, user_id: int, email: str) -> None:
    """Add the sample profile for a test user, unless they already have profile details, skills or experience."""
    # Leave existing profiles alone, so edits made in the app aren't overwritten.
    if profiles.has_profile(conn, user_id):
        print("    profile already exists, skipped")
        return
    sample = TEST_PROFILES[email]
    # Location and target role
    profiles.save_details(conn, user_id, location=sample["location"], target_role=sample["target_role"])
    # Skills
    for skill in sample["skills"]:
        profiles.add_skill(conn, user_id, skill)
    # Work experience
    for title, company, start_date, end_date in sample["experience"]:
        profiles.add_experience(conn, user_id, title=title, company=company, start_date=start_date, end_date=end_date)
    print(f"    added sample profile ({len(sample['skills'])} skills)")


# Run main() only when the file is run as a script, not when it's imported (e.g. by the tests).
if __name__ == "__main__":
    sys.exit(main())