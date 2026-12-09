"""Tests for the profile tables: details, skills, experience, resumes and cascading deletes."""

import sqlite3

import pytest

from birdseye import accounts, profiles


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    """Use a low scrypt cost so creating users in these tests is fast."""
    monkeypatch.setattr(accounts, "SCRYPT_N", 2**10)


@pytest.fixture
def conn():
    """A fresh in-memory accounts database (users and profile tables) for each test."""
    connection = accounts.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def user(conn):
    """A user with no profile yet."""
    return accounts.create_user(conn, "John", "Snow", "john@example.com", "password1")


def count(conn, table, user_id):
    """How many rows a user has in a table."""
    return conn.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (user_id,)).fetchone()[0]

# ---------------------------------------------------------------
#     Tables
# ---------------------------------------------------------------

def test_connect_creates_the_profile_tables(conn):
    """connect() creates all four profile tables next to users."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"users", "user_profiles", "profile_skills", "profile_experience", "resumes"} <= tables


def test_creating_tables_again_keeps_profiles(conn, user):
    """Running the setup again doesn't remove saved profile data."""
    profiles.add_skill(conn, user.user_id, "Python")
    # Run the table setup a second time
    accounts.initialize_accounts(conn)
    assert profiles.get_profile(conn, user.user_id).skills == ["Python"]


def test_profile_rows_need_a_real_user(conn):
    """Profile rows can't point at a user that doesn't exist."""
    with pytest.raises(sqlite3.IntegrityError):
        profiles.add_skill(conn, 999, "Python")

# ---------------------------------------------------------------
#     Reading and saving
# ---------------------------------------------------------------

def test_new_user_has_an_empty_profile(conn, user):
    """A user who hasn't filled anything in gets an empty profile, not an error."""
    profile = profiles.get_profile(conn, user.user_id)
    assert (profile.location, profile.target_role, profile.skills, profile.experience) == ("", "", [], [])
    assert not profiles.has_profile(conn, user.user_id)


def test_save_details_creates_then_updates(conn, user):
    """Saving details twice updates the same row instead of adding another."""
    profiles.save_details(conn, user.user_id, location=" Seattle, WA ", target_role="Data Analyst")
    profiles.save_details(conn, user.user_id, location="Portland, OR", target_role="Data Engineer")
    # Latest values are kept, trimmed, in a single row
    profile = profiles.get_profile(conn, user.user_id)
    assert (profile.location, profile.target_role) == ("Portland, OR", "Data Engineer")
    assert count(conn, "user_profiles", user.user_id) == 1
    assert profiles.has_profile(conn, user.user_id)


def test_skills_are_not_duplicated(conn, user):
    """The same skill can't be added twice, whatever its capitalization."""
    assert profiles.add_skill(conn, user.user_id, "Python") is True
    # Same skill again, in lowercase
    assert profiles.add_skill(conn, user.user_id, "python") is False
    assert profiles.get_profile(conn, user.user_id).skills == ["Python"]


def test_skills_are_listed_alphabetically(conn, user):
    """Skills come back A to Z, ignoring capitalization."""
    for skill in ["SQL", "pandas", "Docker"]:
        profiles.add_skill(conn, user.user_id, skill)
    assert profiles.get_profile(conn, user.user_id).skills == ["Docker", "pandas", "SQL"]


def test_experience_lists_current_jobs_first(conn, user):
    """Current jobs (no end date) come first, then older jobs, newest first."""
    profiles.add_experience(conn, user.user_id, title="Intern", company="A", start_date="2020-01", end_date="2020-06")
    profiles.add_experience(conn, user.user_id, title="Analyst", company="B", start_date="2021-01", end_date="2023-12")
    profiles.add_experience(conn, user.user_id, title="Senior Analyst", company="C", start_date="2024-01")
    titles = [job.title for job in profiles.get_profile(conn, user.user_id).experience]
    assert titles == ["Senior Analyst", "Analyst", "Intern"]


def test_source_must_be_manual_or_resume(conn, user):
    """Skills and experience must say where they came from."""
    # "resume" is allowed
    profiles.add_skill(conn, user.user_id, "SQL", source="resume")
    # Anything else is rejected
    with pytest.raises(ValueError):
        profiles.add_skill(conn, user.user_id, "Python", source="voice")
    with pytest.raises(ValueError):
        profiles.add_experience(conn, user.user_id, title="Analyst", company="Acme", source="guess")

# ---------------------------------------------------------------
#     Resumes
# ---------------------------------------------------------------

def add_resume(conn, user_id, name, *, current):
    """Insert a resume row directly (the upload feature comes in TA4-12)."""
    with conn:
        conn.execute(
            "INSERT INTO resumes(user_id, file_name, file_type, size_bytes, storage_path, uploaded_at, is_current)"
            " VALUES (?, ?, 'pdf', 1000, ?, '2026-11-28T00:00:00Z', ?)",
            (user_id, name, f"uploads/{name}", int(current)),
        )


def test_only_one_current_resume_per_user(conn, user):
    """A user can keep old resumes, but only one can be marked current."""
    add_resume(conn, user.user_id, "old.pdf", current=False)
    add_resume(conn, user.user_id, "new.pdf", current=True)
    # A second current resume is rejected
    with pytest.raises(sqlite3.IntegrityError):
        add_resume(conn, user.user_id, "newer.pdf", current=True)

# ---------------------------------------------------------------
#     Deleting a user
# ---------------------------------------------------------------

def test_deleting_a_user_deletes_their_profile(conn, user):
    """Deleting a user removes their rows from every profile table, and leaves other users alone."""
    other = accounts.create_user(conn, "Jane", "Doe", "jane@example.com", "password2")
    for person in (user, other):
        profiles.save_details(conn, person.user_id, location="Seattle, WA", target_role="Data Analyst")
        profiles.add_skill(conn, person.user_id, "Python")
        profiles.add_experience(conn, person.user_id, title="Analyst", company="Acme")
        add_resume(conn, person.user_id, "resume.pdf", current=True)

    accounts.delete_user(conn, user.user_id)

    # John's rows are gone from all four tables
    tables = ("user_profiles", "profile_skills", "profile_experience", "resumes")
    assert [count(conn, table, user.user_id) for table in tables] == [0, 0, 0, 0]
    # Jane's are untouched
    assert [count(conn, table, other.user_id) for table in tables] == [1, 1, 1, 1]
# ---------------------------------------------------------------
#     Input checks
# ---------------------------------------------------------------

def test_target_role_must_be_a_standard_role(conn, user):
    """Target role is one of the standard roles, or empty."""
    profiles.save_details(conn, user.user_id, location="", target_role="")
    with pytest.raises(profiles.ProfileError, match="target role"):
        profiles.save_details(conn, user.user_id, location="", target_role="Astronaut")


def test_text_fields_have_a_length_limit(conn, user):
    """Location, skills, titles and companies can't be longer than the limit."""
    too_long = "a" * (profiles.MAX_TEXT_LENGTH + 1)
    with pytest.raises(profiles.ProfileError, match="characters or fewer"):
        profiles.save_details(conn, user.user_id, location=too_long, target_role="")
    with pytest.raises(profiles.ProfileError, match="characters or fewer"):
        profiles.add_skill(conn, user.user_id, too_long)
    with pytest.raises(profiles.ProfileError, match="characters or fewer"):
        profiles.add_experience(conn, user.user_id, title=too_long, company="Acme")


# Run once for each bad job: missing title, missing company, bad month, end before start
@pytest.mark.parametrize("job, message", [
    ({"title": " ", "company": "Acme"}, "Job title is required"),
    ({"title": "Analyst", "company": ""}, "Company is required"),
    ({"title": "Analyst", "company": "Acme", "start_date": "2024-13"}, "Start month must be a month"),
    ({"title": "Analyst", "company": "Acme", "start_date": "2024-06", "end_date": "2023-01"}, "can't be before"),
])
def test_bad_jobs_are_rejected(conn, user, job, message):
    """Jobs need a title and company, real months, and an end that isn't before the start."""
    with pytest.raises(profiles.ProfileError, match=message):
        profiles.add_experience(conn, user.user_id, **job)
    assert profiles.get_profile(conn, user.user_id).experience == []

# ---------------------------------------------------------------
#     Editing skills and jobs
# ---------------------------------------------------------------

def test_set_skills_adds_removes_and_keeps_sources(conn, user):
    """set_skills makes the list exact, keeps where existing skills came from, and ignores repeats."""
    profiles.add_skill(conn, user.user_id, "Python", source="resume")
    profiles.add_skill(conn, user.user_id, "Excel")

    # Keep Python (any capitalization), drop Excel, add SQL twice
    profiles.set_skills(conn, user.user_id, ["python", "SQL", "sql"])

    rows = dict(conn.execute("SELECT skill, source FROM profile_skills WHERE user_id = ?", (user.user_id,)))
    assert rows == {"Python": "resume", "SQL": "manual"}


def test_set_skills_changes_nothing_if_one_skill_is_bad(conn, user):
    """A bad skill in the list means none of the list is saved."""
    profiles.add_skill(conn, user.user_id, "Python")
    with pytest.raises(profiles.ProfileError):
        profiles.set_skills(conn, user.user_id, ["SQL", "x" * 200])
    assert profiles.get_profile(conn, user.user_id).skills == ["Python"]


def test_save_profile_saves_details_and_skills(conn, user):
    """save_profile saves location, target role and skills together."""
    profiles.save_profile(conn, user.user_id, location=" Seattle, WA ", target_role="Data Analyst", skills=["SQL", "Python"])
    profile = profiles.get_profile(conn, user.user_id)
    assert (profile.location, profile.target_role, profile.skills) == ("Seattle, WA", "Data Analyst", ["Python", "SQL"])


@pytest.mark.parametrize("change", [
    {"skills": ["SQL", "x" * 200]},
    {"location": "x" * 200},
    {"target_role": "Astronaut"},
])
def test_save_profile_changes_nothing_if_any_part_is_bad(conn, user, change):
    """One bad value (a skill, the location or the role) means none of the profile is changed."""
    profiles.save_profile(conn, user.user_id, location="Seattle, WA", target_role="Data Analyst", skills=["Python"])
    new = {"location": "Portland, OR", "target_role": "Data Engineer", "skills": ["Docker"], **change}
    with pytest.raises(profiles.ProfileError):
        profiles.save_profile(conn, user.user_id, **new)
    profile = profiles.get_profile(conn, user.user_id)
    assert (profile.location, profile.target_role, profile.skills) == ("Seattle, WA", "Data Analyst", ["Python"])


def test_save_profile_rolls_back_if_a_write_fails(conn, user, monkeypatch):
    """If the skills write fails after the details write, the details write is undone too."""
    profiles.save_profile(conn, user.user_id, location="Seattle, WA", target_role="Data Analyst", skills=["Python"])

    def broken_write(*args):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(profiles, "_write_skills", broken_write)
    with pytest.raises(sqlite3.OperationalError):
        profiles.save_profile(conn, user.user_id, location="Portland, OR", target_role="Data Engineer", skills=["SQL"])
    profile = profiles.get_profile(conn, user.user_id)
    assert (profile.location, profile.target_role) == ("Seattle, WA", "Data Analyst")


def test_update_experience_changes_only_your_own_job(conn, user):
    """update_experience checks like add_experience, keeps the source, and only touches the owner's job."""
    job_id = profiles.add_experience(conn, user.user_id, title="Analyst", company="Acme", start_date="2022-01", source="resume")
    assert profiles.update_experience(
        conn, user.user_id, job_id, title=" Lead ", company="Acme", start_date="2022-01", end_date="2024-03"
    )
    [job] = profiles.get_profile(conn, user.user_id).experience
    assert (job.title, job.end_date, job.source) == ("Lead", "2024-03", "resume")

    with pytest.raises(profiles.ProfileError, match="can't be before"):
        profiles.update_experience(conn, user.user_id, job_id, title="Lead", company="Acme",
                                   start_date="2022-01", end_date="2021-12")
    # Someone else's user ID changes nothing
    assert not profiles.update_experience(conn, user.user_id + 1, job_id, title="X", company="Y")
    assert profiles.get_profile(conn, user.user_id).experience[0].title == "Lead"


def test_users_can_only_remove_their_own_jobs(conn, user):
    """remove_experience only removes a job that belongs to the given user."""
    other = accounts.create_user(conn, "Jane", "Doe", "jane@example.com", "password2")
    janes_job = profiles.add_experience(conn, other.user_id, title="Nurse", company="Hospital")

    # John can't remove Jane's job
    assert profiles.remove_experience(conn, user.user_id, janes_job) is False
    assert len(profiles.get_profile(conn, other.user_id).experience) == 1

    # Jane can
    assert profiles.remove_experience(conn, other.user_id, janes_job) is True
    assert profiles.get_profile(conn, other.user_id).experience == []


def test_current_resume(conn, user):
    """get_current_resume returns the current resume's details, or None."""
    assert profiles.get_current_resume(conn, user.user_id) is None
    add_resume(conn, user.user_id, "old.pdf", current=False)
    add_resume(conn, user.user_id, "new.pdf", current=True)
    assert profiles.get_current_resume(conn, user.user_id).file_name == "new.pdf"