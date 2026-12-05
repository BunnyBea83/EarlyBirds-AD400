"""User profiles: details, skills, work experience and resume records.

These tables live in the accounts database next to users, and every row is
linked to a user. Deleting a user deletes their profile rows too (ON DELETE CASCADE).

Skills are stored by name (e.g. "Python"), not by an ID from birdseye.db, so
they survive rebuilding the job data.
"""

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone

# Where a skill or experience entry came from: typed by the user, or taken from a resume.
SOURCES = ("manual", "resume")


@dataclass(frozen=True)
class Experience:
    """One job in a user's work history."""

    experience_id: int
    title: str
    company: str
    # "YYYY-MM", e.g. "2024-06"
    start_date: str | None
    # None means it's their current job
    end_date: str | None
    # "manual" or "resume"
    source: str


@dataclass(frozen=True)
class Profile:
    """Everything on a user's profile. Empty for a user who hasn't filled it in yet."""

    user_id: int
    location: str = ""
    # The role they're aiming for, e.g. "Data Analyst" (one of the standard roles in roles.py)
    target_role: str = ""
    skills: list[str] = field(default_factory=list)
    experience: list[Experience] = field(default_factory=list)

# ---------------------------------------------------------------
#     Database
# ---------------------------------------------------------------

def initialize_profiles(conn: sqlite3.Connection) -> None:
    """Create the profile tables. Safe to run again. Needs the users table to exist first."""
    # Cascading deletes only work with foreign keys switched on
    conn.execute("PRAGMA foreign_keys = ON")
    # commits on success, undoes everything on an error
    with conn:
        # One row per user: the details shown at the top of the account page
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
                location TEXT NOT NULL DEFAULT '',
                target_role TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            )
        """)
        # One row per skill per user. The primary key stops the same skill being saved twice,
        # and COLLATE NOCASE makes "python" and "Python" count as the same skill.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS profile_skills (
                user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                skill TEXT NOT NULL COLLATE NOCASE,
                source TEXT NOT NULL CHECK (source IN ('manual', 'resume')),
                added_at TEXT NOT NULL,
                PRIMARY KEY (user_id, skill)
            )
        """)
        # One row per job. An empty end_date means it's the current job.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS profile_experience (
                experience_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                start_date TEXT,
                end_date TEXT,
                source TEXT NOT NULL CHECK (source IN ('manual', 'resume')),
                added_at TEXT NOT NULL
            )
        """)
        # One row per uploaded resume file. Filled in by resume upload.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS resumes (
                resume_id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                file_name TEXT NOT NULL,
                file_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                storage_path TEXT NOT NULL,
                uploaded_at TEXT NOT NULL,
                is_current INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0, 1))
            )
        """)
        # Store the original bytes separately from the resume metadata.
        # The resume row owns the bytes, so account deletion cascades to both.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS resume_contents (
                resume_id INTEGER PRIMARY KEY REFERENCES resumes(resume_id) ON DELETE CASCADE,
                content BLOB NOT NULL
            )
        """)
        # A user can have at most one current resume
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS one_current_resume ON resumes(user_id) WHERE is_current = 1"
        )

# ---------------------------------------------------------------
#     Reading
# ---------------------------------------------------------------

def get_profile(conn: sqlite3.Connection, user_id: int) -> Profile:
    """A user's profile, skills (A to Z) and experience (newest first). Empty if nothing is saved yet."""
    # Details row, if there is one
    details = conn.execute(
        "SELECT location, target_role FROM user_profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    location, target_role = details if details else ("", "")

    # Skills, alphabetical
    skills = [
        row[0]
        for row in conn.execute(
            "SELECT skill FROM profile_skills WHERE user_id = ? ORDER BY skill COLLATE NOCASE", (user_id,)
        )
    ]

    # Experience: current jobs first, then by start date, newest first
    experience = [
        Experience(*row)
        for row in conn.execute(
            "SELECT experience_id, title, company, start_date, end_date, source FROM profile_experience"
            " WHERE user_id = ? ORDER BY end_date IS NOT NULL, start_date DESC, experience_id DESC",
            (user_id,),
        )
    ]
    return Profile(user_id, location, target_role, skills, experience)


def has_profile(conn: sqlite3.Connection, user_id: int) -> bool:
    """True if the user has saved any details, skills or experience."""
    # Look for a row for this user in any of the three tables
    return conn.execute(
        """SELECT EXISTS (SELECT 1 FROM user_profiles WHERE user_id = :id)
                  OR EXISTS (SELECT 1 FROM profile_skills WHERE user_id = :id)
                  OR EXISTS (SELECT 1 FROM profile_experience WHERE user_id = :id)""",
        {"id": user_id},
    ).fetchone()[0] == 1

# ---------------------------------------------------------------
#     Saving
# ---------------------------------------------------------------
# Input checks (lengths, required fields) are added with the account page.

def save_details(conn: sqlite3.Connection, user_id: int, *, location: str, target_role: str) -> None:
    """Save a user's location and target role, creating their details row if needed."""
    with conn:
        # Insert, or update the existing row if the user already has one
        conn.execute(
            """INSERT INTO user_profiles(user_id, location, target_role, updated_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                   location = excluded.location, target_role = excluded.target_role, updated_at = excluded.updated_at""",
            (user_id, location.strip(), target_role.strip(), _now()),
        )


def add_skill(conn: sqlite3.Connection, user_id: int, skill: str, *, source: str = "manual") -> bool:
    """Add a skill to a user's profile. Returns False if they already have it (any capitalization)."""
    _check_source(source)
    with conn:
        # INSERT OR IGNORE skips the row if the user already has this skill
        added = conn.execute(
            "INSERT OR IGNORE INTO profile_skills(user_id, skill, source, added_at) VALUES (?, ?, ?, ?)",
            (user_id, skill.strip(), source, _now()),
        ).rowcount
    return added == 1


def add_experience(
    conn: sqlite3.Connection,
    user_id: int,
    *,
    title: str,
    company: str,
    start_date: str | None = None,
    end_date: str | None = None,
    source: str = "manual",
) -> int:
    """Add a job to a user's work history and return its ID. Dates are "YYYY-MM"; no end date means current."""
    _check_source(source)
    with conn:
        cursor = conn.execute(
            "INSERT INTO profile_experience(user_id, title, company, start_date, end_date, source, added_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, title.strip(), company.strip(), start_date, end_date, source, _now()),
        )
    return cursor.lastrowid

# ---------------------------------------------------------------
#     Helpers
# ---------------------------------------------------------------

def _check_source(source: str) -> None:
    """Raise ValueError unless source is "manual" or "resume"."""
    if source not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}, not {source!r}")


def _now() -> str:
    """Current UTC time as fixed-width text, so timestamps sort correctly in SQL."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")