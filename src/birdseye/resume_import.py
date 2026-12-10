"""Save a reviewed resume using the shared profile tables."""

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone

from birdseye.accounts import User
from birdseye.profiles import MAX_TEXT_LENGTH
from birdseye.resume_extraction import ResumeDraft, ResumeError, ResumeJob
from birdseye.skills_catalog import SKILLS


@dataclass(frozen=True)
class ImportResult:
    skills_added: int
    jobs_added: int


def _normalize(value: str) -> str:
    return " ".join(value.split()).casefold()


_SKILL_KEYS = {
    _normalize(term): _normalize(skill.name)
    for skill in SKILLS
    for term in (skill.name, *skill.aliases)
}


def _skill_key(skill: str) -> str:
    key = _normalize(skill)
    return _SKILL_KEYS.get(key, key)


def _job_key(title: str, company: str, start_date: str | None) -> tuple[str, str, str | None]:
    return _normalize(title), _normalize(company), start_date


def _check_length(value: str, label: str) -> None:
    """Same length limit as editing the profile on the account page."""
    if len(value) > MAX_TEXT_LENGTH:
        raise ResumeError(f"{label} must be {MAX_TEXT_LENGTH} characters or fewer: {value[:30]}...")


def _jobs_for_save(jobs: list[ResumeJob]) -> list[ResumeJob]:
    cleaned = []
    for job in jobs:
        title, company = job.title.strip(), job.company.strip()
        if not title or not company:
            raise ResumeError("Each job needs a title and company. Remove any rows you do not want to keep.")
        _check_length(title, "Job title")
        _check_length(company, "Company")
        for month in (job.start_date, job.end_date):
            if month:
                try:
                    if date.fromisoformat(f"{month}-01").isoformat()[:7] != month:
                        raise ValueError
                except ValueError as error:
                    raise ResumeError("Use YYYY-MM for job dates, or leave them blank.") from error
        if job.start_date and job.end_date and job.end_date < job.start_date:
            raise ResumeError("A job's end date must be on or after its start date.")
        cleaned.append(ResumeJob(title, company, job.start_date or None, job.end_date or None))
    return cleaned


def save_resume(
    conn: sqlite3.Connection,
    user: User,
    draft: ResumeDraft,
    skills: list[str],
    jobs: list[ResumeJob],
) -> ImportResult:
    """Append confirmed items, preserving existing profile data and prior resumes."""
    jobs = _jobs_for_save(jobs)
    # Check every skill before saving anything, so one bad entry means nothing changes
    skills = [" ".join(skill.split()) for skill in skills]
    for skill in skills:
        _check_length(skill, "Skill")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    user_id = user.user_id
    with conn:
        # Compare and insert under the same write lock to deduplicate concurrent imports
        # and ensure the signed-in account still owns the profile.
        conn.execute("BEGIN IMMEDIATE")
        owner = conn.execute(
            "SELECT 1 FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if owner is None:
            raise ResumeError("Your session has expired. Sign in and upload your resume again.")

        skill_keys = {
            _skill_key(row[0])
            for row in conn.execute("SELECT skill FROM profile_skills WHERE user_id = ?", (user_id,))
        }
        skills_added = 0
        for skill in skills:
            skill = skill.strip()
            key = _skill_key(skill)
            if not skill or key in skill_keys:
                continue
            conn.execute(
                "INSERT INTO profile_skills (user_id, skill, source, added_at) VALUES (?, ?, 'resume', ?)",
                (user_id, skill, now),
            )
            skill_keys.add(key)
            skills_added += 1

        job_keys = {
            _job_key(*row)
            for row in conn.execute(
                "SELECT title, company, start_date FROM profile_experience WHERE user_id = ?", (user_id,)
            )
        }
        jobs_added = 0
        for job in jobs:
            key = _job_key(job.title, job.company, job.start_date)
            # When a start date is missing on either copy, preserve the existing job.
            if any(
                existing[:2] == key[:2] and (not existing[2] or not key[2] or existing[2] == key[2])
                for existing in job_keys
            ):
                continue
            conn.execute(
                "INSERT INTO profile_experience (user_id, title, company, start_date, end_date, source, added_at)"
                " VALUES (?, ?, ?, ?, ?, 'resume', ?)",
                (user_id, job.title, job.company, job.start_date, job.end_date, now),
            )
            job_keys.add(key)
            jobs_added += 1

        existing_resume = conn.execute(
            "SELECT r.resume_id FROM resumes r JOIN resume_contents c USING (resume_id)"
            " WHERE r.user_id = ? AND c.content = ?",
            (user_id, draft.content),
        ).fetchone()
        conn.execute("UPDATE resumes SET is_current = 0 WHERE user_id = ? AND is_current = 1", (user_id,))
        if existing_resume:
            conn.execute("UPDATE resumes SET is_current = 1 WHERE resume_id = ?", existing_resume)
        else:
            resume_id = conn.execute(
                "INSERT INTO resumes (user_id, file_name, file_type, size_bytes, storage_path, uploaded_at, is_current)"
                " VALUES (?, ?, ?, ?, 'sqlite:resume_contents', ?, 1)",
                (user_id, draft.name, draft.media_type, len(draft.content), now),
            ).lastrowid
            conn.execute("INSERT INTO resume_contents VALUES (?, ?)", (resume_id, draft.content))
    return ImportResult(skills_added, jobs_added)
