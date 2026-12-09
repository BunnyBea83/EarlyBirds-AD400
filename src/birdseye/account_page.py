"""Streamlit profile pages: Your profile (view and edit) and Manage account (email, password, delete).

Only signed-in users can see it (require_login). The user ID always comes from the
session, never from the URL or a form, so users can only see and change their own profile.
The profile logic itself (checks and saving) is in profiles.py.
"""

from contextlib import closing
from datetime import date, datetime
from pathlib import Path

import streamlit as st

from birdseye import accounts, auth_view, profiles
from birdseye.accounts import AccountError, User
from birdseye.auth_view import require_login
from birdseye.profiles import ProfileError
from birdseye.skills_catalog import SKILLS

# Session state keys
EDITING_KEY = "account_editing"
NOTICE_KEY = "account_page_notice"
JOB_FORM_KEY = "account_job_form_version"
# ID of the job whose edit form is open, if any
EDIT_JOB_KEY = "account_editing_job"
# Version number for the account settings forms; a new number after a change gives empty forms
SETTINGS_FORM_KEY = "account_settings_form_version"

# Resume upload page (TA4-12). The Upload resume button links to it once it exists.
RESUME_PAGE = "pages/1_Resume_Upload.py"
_REPO_ROOT = Path(__file__).resolve().parents[2]

# Shown in the target role dropdown when no role is chosen
NO_ROLE = "Not set"

# Job dates: shown and typed month first, and the oldest year that can be picked
DATE_FORMAT = "MM/DD/YYYY"
DATE_HINT = "month / day / year"
EARLIEST_YEAR = 1950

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

    st.title("Your profile")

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
    """List of jobs, each with Edit and Remove buttons, and a form to add a job."""
    st.header("Work experience")
    if not profile.experience:
        st.caption("No jobs added yet.")

    editing_id = st.session_state.get(EDIT_JOB_KEY)
    # One row per job, current jobs first
    for job in profile.experience:
        # The job being edited shows its form in place of its row
        if job.experience_id == editing_id:
            render_edit_job_form(user_id, job)
            continue
        text_col, button_col = st.columns([3, 1], vertical_alignment="center")
        text_col.markdown(f"**{job.title}**, {job.company}")
        dates = f"{_format_month(job.start_date) or 'Start not given'} – {_format_month(job.end_date) or 'present'}"
        text_col.caption(dates + (" · from resume" if job.source == "resume" else ""))
        # Edit and Remove side by side at the right, close together
        buttons = button_col.container(horizontal=True, horizontal_alignment="right", gap="xsmall")
        buttons.button(
            "Edit", key=f"edit-job-{job.experience_id}", on_click=_start_editing_job, args=(job.experience_id,)
        )
        if buttons.button("Remove", key=f"remove-job-{job.experience_id}"):
            # The user ID from the session makes sure only their own job can be removed
            with closing(accounts.connect()) as conn:
                profiles.remove_experience(conn, user_id, job.experience_id)
            st.session_state.pop(EDIT_JOB_KEY, None)
            st.session_state[NOTICE_KEY] = f"Removed {job.title}, {job.company}."
            st.rerun()

    with st.expander("Add a job"):
        render_add_job_form(user_id)


def render_add_job_form(user_id: int) -> None:
    """Form for a new job: title, company, start and end month (or current job)."""
    # A new version number after each added job gives a fresh, empty form
    version = st.session_state.get(JOB_FORM_KEY, 0)
    with st.form(f"add-job-{version}"):
        fields = _job_fields(f"job-{{}}-{version}")
        added = st.form_submit_button("Add job")

    if not added:
        return
    try:
        title, company, start_date, end_date = _checked_job_fields(*fields)
        with closing(accounts.connect()) as conn:
            profiles.add_experience(
                conn, user_id, title=title, company=company, start_date=start_date, end_date=end_date,
            )
    except ProfileError as error:
        # Missing title or company, or end before start: keep what they typed so they can fix it
        st.error(str(error))
        return
    st.session_state[NOTICE_KEY] = f"Added {title.strip()}, {company.strip()}."
    st.session_state[JOB_FORM_KEY] = version + 1
    st.rerun()


def render_edit_job_form(user_id: int, job: profiles.Experience) -> None:
    """Edit form for one job, filled from what's saved. Save checks and saves; Cancel discards."""
    with st.form(f"edit-job-{job.experience_id}"):
        st.markdown(f"**Edit {job.title}, {job.company}**")
        fields = _job_fields(f"edit-job-{{}}-{job.experience_id}", job)
        save_col, cancel_col = st.columns(2)
        saved = save_col.form_submit_button("Save job", type="primary")
        cancelled = cancel_col.form_submit_button("Cancel")

    if cancelled:
        st.session_state.pop(EDIT_JOB_KEY, None)
        st.rerun()
    if not saved:
        return
    try:
        # A current job starts with "I currently work here" ticked. Picking an end date for it
        # means the job has ended, even if the box is left ticked.
        title, company, start_date, end_date = _checked_job_fields(*fields, end_date_wins=_is_current(job))
        with closing(accounts.connect()) as conn:
            # The user ID from the session makes sure only their own job can be changed
            found = profiles.update_experience(
                conn, user_id, job.experience_id,
                title=title, company=company, start_date=start_date, end_date=end_date,
            )
    except ProfileError as error:
        # Bad input: nothing was saved; show why and stay in the form
        st.error(str(error))
        return
    st.session_state.pop(EDIT_JOB_KEY, None)
    st.session_state[NOTICE_KEY] = (
        f"Saved {title.strip()}, {company.strip()}." if found else "That job no longer exists."
    )
    st.rerun()


def _job_fields(key: str, job: profiles.Experience | None = None) -> tuple:
    """Title, company, start, end and current-job inputs, filled from `job` if given.

    `key` has a {} where each field's name goes, e.g. "job-{}-0" gives "job-title-0".
    Returns (title, company, start date, end date, current).
    """
    title = st.text_input(
        "Job title", value=job.title if job else "", max_chars=profiles.MAX_TEXT_LENGTH, key=key.format("title")
    )
    company = st.text_input(
        "Company", value=job.company if job else "", max_chars=profiles.MAX_TEXT_LENGTH, key=key.format("company")
    )
    start_col, end_col = st.columns(2)
    # Calendar pickers in month/day/year order. Only the month and year are saved.
    # Future dates can't be picked.
    start = start_col.date_input(
        "Start date", value=_from_month(job.start_date) if job else None, format=DATE_FORMAT,
        min_value=date(EARLIEST_YEAR, 1, 1), max_value=date.today(), key=key.format("start"),
    )
    end = end_col.date_input(
        "End date", value=_from_month(job.end_date) if job else None, format=DATE_FORMAT,
        min_value=date(EARLIEST_YEAR, 1, 1), max_value=date.today(), key=key.format("end"),
    )
    current = st.checkbox(
        "I currently work here", value=bool(job and _is_current(job)), key=key.format("current"),
    )
    return title, company, start, end, current


def _checked_job_fields(
    title: str,
    company: str,
    start: date | None,
    end: date | None,
    current: bool,
    *,
    end_date_wins: bool = False,
) -> tuple[str, str, str | None, str | None]:
    """Title, company and "YYYY-MM" months from the job inputs. Raise ProfileError for missing or bad dates.

    A start date is required, and an end date unless "I currently work here" is ticked.
    Streamlit gives None for a date it can't read (e.g. one typed in the wrong order),
    so requiring the dates means a date that didn't take shows an error instead of
    saving the job without it.

    When both an end date and "I currently work here" are given, the tick wins and the end
    date is dropped, unless end_date_wins is True (editing a current job, where the box
    starts ticked, so a picked end date is the change the user made).

    Checks the full picked dates: only months are saved, so profiles.py can't see that
    June 20 to June 5 of the same year is backwards.
    """
    # Same order as the form: title and company first (profiles.py checks them fully)
    for value, label in ((title, "Job title"), (company, "Company")):
        if not (value or "").strip():
            raise ProfileError(f"{label} is required.")
    if current and not (end_date_wins and end):
        end = None
        current_job = True
    else:
        current_job = current and end is None
    if start is None:
        raise ProfileError(f"Pick a start date ({DATE_HINT}).")
    if end is None and not current_job:
        raise ProfileError(f"Pick an end date ({DATE_HINT}), or tick \"I currently work here\".")
    if end and end < start:
        raise ProfileError("End date can't be before the start date.")
    return title, company, _to_month(start), _to_month(end)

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
#     Manage account page: email, password, delete
# ---------------------------------------------------------------

def render_manage_account_page() -> None:
    """The Manage account page: change email or password, or delete the account."""
    # Show the sign-in forms and stop here if nobody is signed in
    user = require_login()

    st.title("Manage account")

    # Show a message saved before the last rerun, then remove it so it appears once.
    notice = st.session_state.pop(NOTICE_KEY, None)
    if notice:
        st.success(notice)

    # A new version number after a successful change gives fresh, empty forms (no passwords left behind)
    version = st.session_state.get(SETTINGS_FORM_KEY, 0)

    # Sign-in details: each row opens its form
    st.header("Login & recovery")
    st.caption("Change the email and password you sign in with. Each change asks for your current password.")
    # Each section has a fixed key, so it stays open when a message above it appears or disappears
    with st.expander("Change email", key="manage-change-email"):
        render_change_email_form(user, version)
    with st.expander("Change password", key="manage-change-password"):
        render_change_password_form(user, version)

    # Kept apart from the everyday settings, so it isn't clicked by mistake
    st.header("Delete account")
    st.caption("Permanently remove your account and everything saved with it.")
    with st.expander("Delete account", key="manage-delete-account"):
        render_delete_account_form(user, version)


def render_change_email_form(user: User, version: int) -> None:
    """New email and current password. The new email can't already be used by another account."""
    with st.form(f"change-email-{version}"):
        st.caption(f"Current email: {user.email}")
        new_email = st.text_input("New email", key=f"new-email-{version}")
        password = st.text_input("Current password", type="password", key=f"email-password-{version}")
        submitted = st.form_submit_button("Change email")
    if not submitted:
        return
    try:
        with closing(accounts.connect()) as conn:
            updated = accounts.change_email(conn, user.user_id, password, new_email)
    except AccountError as error:
        # Wrong password, bad email or email taken: keep what they typed so they can fix it
        st.error(str(error))
        return
    _settings_done(f"Email changed to {updated.email}.")


def render_change_password_form(user: User, version: int) -> None:
    """Current password, then the new password twice. The new one follows the sign-up rules."""
    with st.form(f"change-password-{version}"):
        current = st.text_input("Current password", type="password", key=f"current-password-{version}")
        new = st.text_input("New password", type="password", key=f"new-password-{version}")
        confirm = st.text_input("Confirm new password", type="password", key=f"confirm-password-{version}")
        st.caption(accounts.PASSWORD_RULES)
        submitted = st.form_submit_button("Change password")
    if not submitted:
        return
    # Only the form has a confirm box, so it's checked here
    if new != confirm:
        st.error("New passwords don't match.")
        return
    try:
        with closing(accounts.connect()) as conn:
            accounts.change_password(conn, user.user_id, current, new)
    except AccountError as error:
        st.error(str(error))
        return
    _settings_done("Password changed.")


def render_delete_account_form(user: User, version: int) -> None:
    """Permanently delete the account after a confirmation tick and the password, then sign out."""
    st.warning(
        "This permanently deletes your account, profile, skills, work experience and resumes. "
        "It can't be undone."
    )
    with st.form(f"delete-account-{version}"):
        password = st.text_input("Password", type="password", key=f"delete-password-{version}")
        confirmed = st.checkbox("I understand my account will be deleted permanently", key=f"delete-confirm-{version}")
        submitted = st.form_submit_button("Delete my account", type="primary")
    if not submitted:
        return
    # Both the tick and the password are needed, so it can't happen by one stray click
    if not confirmed:
        st.error("Tick the box to confirm you want to delete your account.")
        return
    try:
        with closing(accounts.connect()) as conn:
            accounts.delete_account(conn, user.user_id, password)
    except AccountError as error:
        st.error(str(error))
        return
    # Sign out and say why; the sidebar shows the message after the rerun
    st.session_state.pop(auth_view.USER_KEY, None)
    st.session_state[auth_view.NOTICE_KEY] = "Your account has been deleted."
    st.rerun()

# ---------------------------------------------------------------
#     Helpers
# ---------------------------------------------------------------

def _settings_done(message: str) -> None:
    """After a successful change: show a message, empty the settings forms and redraw the page."""
    st.session_state[NOTICE_KEY] = message
    st.session_state[SETTINGS_FORM_KEY] = st.session_state.get(SETTINGS_FORM_KEY, 0) + 1
    st.rerun()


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


def _is_current(job: profiles.Experience) -> bool:
    """A saved job with a start but no end month is a current job."""
    return bool(job.start_date and not job.end_date)


def _start_editing_job(experience_id: int) -> None:
    """Open the edit form for one job (only one at a time)."""
    st.session_state[EDIT_JOB_KEY] = experience_id


def _from_month(value: str | None) -> date | None:
    """ "2024-06" as June 1, 2024, or None."""
    return datetime.strptime(value, "%Y-%m").date() if value else None


def _to_month(value: date | None) -> str | None:
    """A picked date as "YYYY-MM", or None if nothing was picked."""
    return value.strftime("%Y-%m") if value else None


def _format_month(value: str | None) -> str | None:
    """ "2024-06" as "Jun 2024", or None."""
    return datetime.strptime(value, "%Y-%m").strftime("%b %Y") if value else None