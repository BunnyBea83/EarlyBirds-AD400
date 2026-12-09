"""Streamlit Account page: view and edit the signed-in user's profile.

Only signed-in users can see it (require_login). The user ID always comes from the
session, never from the URL or a form, so users can only see and change their own profile.
The profile logic itself (checks and saving) is in profiles.py.
"""

from contextlib import closing
from datetime import date, datetime
from pathlib import Path

import streamlit as st

from birdseye import accounts, profiles
from birdseye.accounts import User
from birdseye.auth_view import require_login
from birdseye.profiles import ProfileError
from birdseye.skills_catalog import SKILLS

# Session state keys
EDITING_KEY = "account_editing"
NOTICE_KEY = "account_page_notice"
JOB_FORM_KEY = "account_job_form_version"

# Resume upload page (TA4-12). The Upload resume button links to it once it exists.
RESUME_PAGE = "pages/1_Resume_Upload.py"
_REPO_ROOT = Path(__file__).resolve().parents[2]

# Shown in the target role dropdown when no role is chosen
NO_ROLE = "Not set"

# ---------------------------------------------------------------
#     Page
# ---------------------------------------------------------------

def render_account_page() -> None:
    """Draw the whole Account page for the signed-in user."""
    # Show the sign-in forms and stop here if nobody is signed in
    user = require_login()

    # Load this user's profile (the ID comes from the session, never the page)
    with closing(accounts.connect()) as conn:
        profile = profiles.get_profile(conn, user.user_id)
        resume = profiles.get_current_resume(conn, user.user_id)

    st.title("Your account")

    # Show a message saved before the last rerun, then remove it so it appears once.
    notice = st.session_state.pop(NOTICE_KEY, None)
    if notice:
        st.success(notice)

    st.divider()
    if st.session_state.get(EDITING_KEY):
        render_edit_form(user, profile)
    else:
        render_profile_summary(user, profile)

    st.divider()
    render_experience(user.user_id, profile)

    st.divider()
    render_resume(resume)

# ---------------------------------------------------------------
#     Profile: details and skills
# ---------------------------------------------------------------

def render_profile_summary(user: User, profile: profiles.Profile) -> None:
    """Name, email, target role, location and skills, with an Edit profile button."""
    st.header("Profile")
    st.markdown(f"**Name:** {user.first_name} {user.last_name}")
    st.markdown(f"**Email:** {user.email}")
    st.markdown(f"**Target role:** {profile.target_role or 'Not set'}")
    st.markdown(f"**Location:** {profile.location or 'Not set'}")
    st.markdown("**Skills:** " + (", ".join(profile.skills) if profile.skills else "None added yet"))
    st.button("Edit profile", key="edit-profile", on_click=_start_editing)


def render_edit_form(user: User, profile: profiles.Profile) -> None:
    """Edit form for location, target role and skills. Save checks and saves; Cancel discards."""
    user_id = user.user_id
    st.header("Edit profile")
    # Name and email are shown for reference; changing email comes with account settings
    st.markdown(f"**Name:** {user.first_name} {user.last_name}")
    st.markdown(f"**Email:** {user.email}")
    with st.form("edit-profile-form"):
        location = st.text_input(
            "Location", value=profile.location, max_chars=profiles.MAX_TEXT_LENGTH,
            placeholder="e.g. Seattle, WA", key="edit-location",
        )
        # Dropdown of the standard roles, so the value always matches a real role
        role_options = [NO_ROLE, *profiles.TARGET_ROLES]
        target_role = st.selectbox(
            "Target role", role_options,
            index=role_options.index(profile.target_role) if profile.target_role in role_options else 0,
            key="edit-target-role",
        )
        # Pick skills from the catalog (searchable by synonyms); saved skills stay selectable too
        skills = st.multiselect(
            "Skills", _skill_options(profile.skills), default=profile.skills,
            format_func=_skill_label, placeholder="Type to search skills", key="edit-skills",
        )
        save_col, cancel_col = st.columns(2)
        saved = save_col.form_submit_button("Save", type="primary")
        cancelled = cancel_col.form_submit_button("Cancel")

    # Cancel: leave without saving anything
    if cancelled:
        _stop_editing("No changes saved.")
        st.rerun()

    if saved:
        try:
            with closing(accounts.connect()) as conn:
                # Details and skills are checked first and saved in one transaction,
                # so a bad skill leaves the saved location and role unchanged too
                profiles.save_profile(
                    conn, user_id, location=location,
                    target_role="" if target_role == NO_ROLE else target_role, skills=skills,
                )
        except ProfileError as error:
            # Bad input: nothing was saved; show why and stay in the form
            st.error(str(error))
            return
        _stop_editing("Profile saved.")
        st.rerun()

# ---------------------------------------------------------------
#     Work experience
# ---------------------------------------------------------------

def render_experience(user_id: int, profile: profiles.Profile) -> None:
    """List of jobs, each with a Remove button, and a form to add a job."""
    st.header("Work experience")
    if not profile.experience:
        st.caption("No jobs added yet.")

    # One row per job, current jobs first
    for job in profile.experience:
        text_col, button_col = st.columns([4, 1])
        text_col.markdown(f"**{job.title}**, {job.company}")
        dates = f"{_format_month(job.start_date) or 'Start not given'} – {_format_month(job.end_date) or 'present'}"
        text_col.caption(dates + (" · from resume" if job.source == "resume" else ""))
        if button_col.button("Remove", key=f"remove-job-{job.experience_id}"):
            # The user ID from the session makes sure only their own job can be removed
            with closing(accounts.connect()) as conn:
                profiles.remove_experience(conn, user_id, job.experience_id)
            st.session_state[NOTICE_KEY] = f"Removed {job.title}, {job.company}."
            st.rerun()

    with st.expander("Add a job"):
        render_add_job_form(user_id)


def render_add_job_form(user_id: int) -> None:
    """Form for a new job: title, company, start and end month (or current job)."""
    # A new version number after each added job gives a fresh, empty form
    version = st.session_state.get(JOB_FORM_KEY, 0)
    with st.form(f"add-job-{version}"):
        title = st.text_input("Job title", max_chars=profiles.MAX_TEXT_LENGTH, key=f"job-title-{version}")
        company = st.text_input("Company", max_chars=profiles.MAX_TEXT_LENGTH, key=f"job-company-{version}")
        start_col, end_col = st.columns(2)
        # Only the month and year are saved, the day is ignored, add_experience checks for proper start and end date setup
        # Date inputs limit the user to not pick future dates
        start = start_col.date_input(
            "Start month", value=None, min_value=date(1950, 1, 1), max_value=date.today(), key=f"job-start-{version}"
        )
        end = end_col.date_input(
            "End month", value=None, min_value=date(1950, 1, 1), max_value=date.today(), key=f"job-end-{version}"
        )
        current = st.checkbox("I currently work here", key=f"job-current-{version}")
        added = st.form_submit_button("Add job")

    if not added:
        return
    try:
        with closing(accounts.connect()) as conn:
            profiles.add_experience(
                conn, user_id, title=title, company=company,
                start_date=_to_month(start), end_date=None if current else _to_month(end),
            )
    except ProfileError as error:
        # Missing title or company, or end before start: keep what they typed so they can fix it
        st.error(str(error))
        return
    st.session_state[NOTICE_KEY] = f"Added {title.strip()}, {company.strip()}."
    st.session_state[JOB_FORM_KEY] = version + 1
    st.rerun()

# ---------------------------------------------------------------
#     Resume
# ---------------------------------------------------------------

def render_resume(resume: profiles.Resume | None) -> None:
    """The current resume's details, or "No resume uploaded", and an Upload resume button."""
    st.header("Resume")
    if resume is None:
        st.caption("No resume uploaded")
    else:
        uploaded = resume.uploaded_at[:10]
        st.markdown(f"**{resume.file_name}** · uploaded {uploaded} · {max(1, resume.size_bytes // 1024)} KB")

    # Link to the resume upload page once it exists (TA4-12); until then the button is disabled
    if (_REPO_ROOT / RESUME_PAGE).exists():
        st.page_link(RESUME_PAGE, label="Upload resume", icon=":material/upload_file:")
    else:
        st.button("Upload resume", disabled=True, help="Resume upload is coming soon.", key="upload-resume")

# ---------------------------------------------------------------
#     Helpers
# ---------------------------------------------------------------

def _start_editing() -> None:
    """Open the edit form with fresh fields filled from the saved profile."""
    st.session_state[EDITING_KEY] = True
    # Forget any values left from a previous edit, so the form shows what's saved
    for key in ("edit-location", "edit-target-role", "edit-skills"):
        st.session_state.pop(key, None)


def _stop_editing(message: str) -> None:
    """Close the edit form and show a message after the rerun."""
    st.session_state[EDITING_KEY] = False
    st.session_state[NOTICE_KEY] = message


# Catalog skill names and their synonyms, used to label and search the skills picker
_SYNONYMS = {skill.name: skill.aliases for skill in SKILLS}


def _skill_options(saved: list[str]) -> list[str]:
    """Every catalog skill plus any saved skill not in the catalog (e.g. from a resume), A to Z."""
    names = {name.casefold(): name for name in _SYNONYMS}
    for skill in saved:
        names.setdefault(skill.casefold(), skill)
    return sorted(names.values(), key=str.casefold)


def _skill_label(name: str) -> str:
    """Skill name with its synonyms, so typing a synonym finds it, e.g. "Microsoft Excel (excel, ms excel)"."""
    synonyms = _SYNONYMS.get(name, ())
    return f"{name} ({', '.join(synonyms)})" if synonyms else name


def _to_month(value: date | None) -> str | None:
    """A picked date as "YYYY-MM", or None if nothing was picked."""
    return value.strftime("%Y-%m") if value else None


def _format_month(value: str | None) -> str | None:
    """ "2024-06" as "Jun 2024", or None."""
    return datetime.strptime(value, "%Y-%m").strftime("%b %Y") if value else None