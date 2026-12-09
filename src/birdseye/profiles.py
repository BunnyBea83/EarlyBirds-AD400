"""User profiles: details, skills, work experience and resume records.

These tables live in the accounts database next to users, and every row is
linked to a user. Deleting a user deletes their profile rows too (ON DELETE CASCADE).

Skills are stored by name (e.g. "Python"), not by an ID from birdseye.db, so
they survive rebuilding the job data.
"""

import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone

from birdseye.roles import ROLE_RULES

# Where a skill or experience entry came from: typed by the user, or taken from a resume.
SOURCES = ("manual", "resume")
# Roles a user can aim for: the app's standard roles (see roles.py).
TARGET_ROLES = tuple(ROLE_RULES)
# Longest location, skill, job title or company name allowed.
MAX_TEXT_LENGTH = 100
# A month written as "YYYY-MM", e.g. "2024-06"
_MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class ProfileError(ValueError):
    """A profile change that can't be saved. The message is safe to show users."""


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
class Resume:
    """Details of an uploaded resume file (not the file itself)."""

    resume_id: int
    file_name: str
    file_type: str
    size_bytes: int
    uploaded_at: str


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


def get_current_resume(conn: sqlite3.Connection, user_id: int) -> Resume | None:
    """The user's current resume, or None if they haven't uploaded one."""
    row = conn.execute(
        "SELECT resume_id, file_name, file_type, size_bytes, uploaded_at FROM resumes"
        " WHERE user_id = ? AND is_current = 1",
        (user_id,),
    ).fetchone()
    return Resume(*row) if row else None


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
# Every function checks its input first and raises ProfileError with a message for the user.

def save_profile(
    conn: sqlite3.Connection, user_id: int, *, location: str, target_role: str, skills: list[str]
) -> None:
    """Save location, target role and skills together: either all of it is saved, or none of it.

    Every value is checked before anything is written, and the writes share one transaction,
    so a bad skill can't leave a half-saved profile behind (the location and role stay as they were).
    """
    # Check everything first: a ProfileError here means nothing has been written yet
    location, target_role = _check_details(location, target_role)
    wanted = _check_skills(skills)
    # One transaction for both writes: commits at the end, undoes both on any error
    with conn:
        _write_details(conn, user_id, location, target_role)
        _write_skills(conn, user_id, wanted)


def save_details(conn: sqlite3.Connection, user_id: int, *, location: str, target_role: str) -> None:
    """Save a user's location and target role, creating their details row if needed.

    Location is optional. Target role must be one of TARGET_ROLES, or "" for none.
    To save details and skills from one form, use save_profile so they succeed or fail together.
    """
    location, target_role = _check_details(location, target_role)
    with conn:
        _write_details(conn, user_id, location, target_role)


def add_skill(conn: sqlite3.Connection, user_id: int, skill: str, *, source: str = "manual") -> bool:
    """Add a skill to a user's profile. Returns False if they already have it (any capitalization)."""
    _check_source(source)
    skill = _clean_text(skill, "Skill")
    with conn:
        # INSERT OR IGNORE skips the row if the user already has this skill
        added = conn.execute(
            "INSERT OR IGNORE INTO profile_skills(user_id, skill, source, added_at) VALUES (?, ?, ?, ?)",
            (user_id, skill, source, _now()),
        ).rowcount
    return added == 1


def set_skills(conn: sqlite3.Connection, user_id: int, skills: list[str]) -> None:
    """Make the user's skills exactly this list, as one change.

    Skills they already have keep where they came from (manual or resume); new ones are
    saved as manual; ones not in the list are removed. Repeats (any capitalization) count once.
    """
    # Check every skill first, so a bad one means nothing changes
    wanted = _check_skills(skills)
    with conn:
        _write_skills(conn, user_id, wanted)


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
    title, company, start_date, end_date = _check_job(title, company, start_date, end_date)
    with conn:
        cursor = conn.execute(
            "INSERT INTO profile_experience(user_id, title, company, start_date, end_date, source, added_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, title, company, start_date, end_date, source, _now()),
        )
    return cursor.lastrowid


def update_experience(
    conn: sqlite3.Connection,
    user_id: int,
    experience_id: int,
    *,
    title: str,
    company: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> bool:
    """Change one of the user's jobs, with the same checks as add_experience.

    Returns False if the job doesn't exist or belongs to someone else. The job keeps its source.
    """
    title, company, start_date, end_date = _check_job(title, company, start_date, end_date)
    with conn:
        # Matching user_id too means a user can never change another user's job
        updated = conn.execute(
            "UPDATE profile_experience SET title = ?, company = ?, start_date = ?, end_date = ?"
            " WHERE experience_id = ? AND user_id = ?",
            (title, company, start_date, end_date, experience_id, user_id),
        ).rowcount
    return updated == 1


def remove_experience(conn: sqlite3.Connection, user_id: int, experience_id: int) -> bool:
    """Remove one of the user's jobs. Returns False if it doesn't exist or belongs to someone else."""
    with conn:
        # Matching user_id too means a user can never remove another user's job
        removed = conn.execute(
            "DELETE FROM profile_experience WHERE experience_id = ? AND user_id = ?", (experience_id, user_id)
        ).rowcount
    return removed == 1

# ---------------------------------------------------------------
#     Helpers
# ---------------------------------------------------------------
# The _check_ helpers only check input; the _write_ helpers only write and never commit,
# so the caller's `with conn:` decides what is saved together.

def _check_details(location: str, target_role: str) -> tuple[str, str]:
    """Cleaned location and target role. Raise ProfileError if either is bad."""
    location = _clean_text(location, "Location", required=False)
    target_role = (target_role or "").strip()
    if target_role and target_role not in TARGET_ROLES:
        raise ProfileError("Choose a target role from the list.")
    return location, target_role


def _check_skills(skills: list[str]) -> dict[str, str]:
    """Cleaned skills keyed by their casefolded name, so repeats count once. Raise ProfileError if any is bad."""
    wanted: dict[str, str] = {}
    for skill in skills:
        skill = _clean_text(skill, "Skill")
        wanted.setdefault(skill.casefold(), skill)
    return wanted


def _check_job(
    title: str, company: str, start_date: str | None, end_date: str | None
) -> tuple[str, str, str | None, str | None]:
    """Cleaned title, company, start and end month. Raise ProfileError if any is bad."""
    title = _clean_text(title, "Job title")
    company = _clean_text(company, "Company")
    start_date = _check_month(start_date, "Start month")
    end_date = _check_month(end_date, "End month")
    # Text dates in YYYY-MM form compare correctly
    if start_date and end_date and end_date < start_date:
        raise ProfileError("End month can't be before the start month.")
    return title, company, start_date, end_date


def _write_details(conn: sqlite3.Connection, user_id: int, location: str, target_role: str) -> None:
    """Insert the user's details row, or update it if they already have one. Doesn't commit."""
    conn.execute(
        """INSERT INTO user_profiles(user_id, location, target_role, updated_at) VALUES (?, ?, ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET
               location = excluded.location, target_role = excluded.target_role, updated_at = excluded.updated_at""",
        (user_id, location, target_role, _now()),
    )


def _write_skills(conn: sqlite3.Connection, user_id: int, wanted: dict[str, str]) -> None:
    """Make the user's skills exactly `wanted` (from _check_skills). Doesn't commit."""
    # Remove skills that aren't in the new list
    for (existing,) in conn.execute(
        "SELECT skill FROM profile_skills WHERE user_id = ?", (user_id,)
    ).fetchall():
        if existing.casefold() not in wanted:
            conn.execute("DELETE FROM profile_skills WHERE user_id = ? AND skill = ?", (user_id, existing))
    # Add the new ones (INSERT OR IGNORE skips skills they already have, keeping their source)
    for skill in wanted.values():
        conn.execute(
            "INSERT OR IGNORE INTO profile_skills(user_id, skill, source, added_at) VALUES (?, ?, 'manual', ?)",
            (user_id, skill, _now()),
        )


def _clean_text(value: str, label: str, *, required: bool = True) -> str:
    """Trim and collapse spaces, then check it's present (if required) and not too long."""
    value = " ".join((value or "").split())
    if required and not value:
        raise ProfileError(f"{label} is required.")
    if len(value) > MAX_TEXT_LENGTH:
        raise ProfileError(f"{label} must be {MAX_TEXT_LENGTH} characters or fewer.")
    return value


def _check_month(value: str | None, label: str) -> str | None:
    """Return a "YYYY-MM" month, or None if empty. Raise ProfileError for anything else."""
    if not value:
        return None
    if not _MONTH_PATTERN.match(value):
        raise ProfileError(f"{label} must be a month like 2024-06.")
    return value


def _check_source(source: str) -> None:
    """Raise ValueError unless source is "manual" or "resume"."""
    if source not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}, not {source!r}")


def _now() -> str:
    """Current UTC time as fixed-width text, so timestamps sort correctly in SQL."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")