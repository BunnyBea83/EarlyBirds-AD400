"""Upload, review, and save a resume for the signed-in user."""

import sqlite3
from contextlib import closing
from datetime import date

import pandas as pd
import pyarrow as pa
import streamlit as st

from birdseye import accounts
from birdseye.auth_view import USER_KEY, current_user, render_account_sidebar, require_login
from birdseye.resume_extraction import FORMATS, MAX_UPLOAD_MB, ResumeError, ResumeJob, extract_resume
from birdseye.resume_import import save_resume


def reset_upload() -> None:
    st.session_state.pop("resume_draft", None)
    st.session_state["resume_upload_version"] = st.session_state.get("resume_upload_version", 0) + 1


def month_to_date(month: str | None) -> date | None:
    return date.fromisoformat(f"{month}-01") if month else None


def date_to_month(value: date | None) -> str | None:
    return value.isoformat()[:7] if pd.notna(value) else None


st.set_page_config(page_title="Upload Resume · Birdseye", layout="wide")
# Same sidebar as the other pages, so there are links back to the dashboard and profile.
# Signed-out users get the sign-in forms in the page instead (require_login below).
render_account_sidebar(show_sign_in=False)
st.title("Resume upload")
user = current_user()
owner = st.session_state.get(USER_KEY) if user else None
if owner != st.session_state.get("resume_owner"):
    reset_upload()
    st.session_state.pop("resume_notice", None)
    st.session_state["resume_owner"] = owner
if user is None:
    require_login()

notice = st.session_state.pop("resume_notice", None)
if notice:
    st.success(notice)

version = st.session_state.get("resume_upload_version", 0)
draft = st.session_state.get("resume_draft")
if draft is None:
    upload = st.file_uploader(
        "Resume", type=list(FORMATS), max_upload_size=MAX_UPLOAD_MB, key=f"resume_file_{version}",
        help=f"Upload a text-based PDF or UTF-8 text file up to {MAX_UPLOAD_MB} MB.",
    )
    if st.button("Extract skills and experience", disabled=upload is None):
        try:
            st.session_state["resume_draft"] = extract_resume(upload.name, upload.getvalue())
        except ResumeError as error:
            st.error(str(error))
        else:
            st.rerun()
    st.stop()

st.subheader("Review extracted information")
st.text(draft.name)
st.write("Edit or remove any suggestions before saving. Existing profile entries are kept.")
if not draft.skills and not draft.jobs:
    st.info("No skills or jobs were detected. You can add them below.")

with st.form("confirm_resume"):
    st.write("Skills")
    skills = st.data_editor(
        pd.DataFrame({"Skill": list(draft.skills)}, dtype="string"),
        num_rows="dynamic", hide_index=True, key=f"resume_skills_{version}",
    )
    st.write("Work experience")
    st.caption("Open a date cell to use the calendar. Only the month and year are saved. Leave the end date blank for a current job.")
    date_dtype = pd.ArrowDtype(pa.date32())
    jobs = st.data_editor(
        pd.DataFrame({
            "Title": pd.Series([job.title for job in draft.jobs], dtype="string"),
            "Company": pd.Series([job.company for job in draft.jobs], dtype="string"),
            "Start date": pd.Series([month_to_date(job.start_date) for job in draft.jobs], dtype=date_dtype),
            "End date": pd.Series([month_to_date(job.end_date) for job in draft.jobs], dtype=date_dtype),
        }),
        num_rows="dynamic", hide_index=True, key=f"resume_job_dates_{version}",
        column_config={
            "Start date": st.column_config.DateColumn(format="MMM YYYY"),
            "End date": st.column_config.DateColumn(format="MMM YYYY"),
        },
    )
    save = st.form_submit_button("Save to profile", type="primary")
    cancel = st.form_submit_button("Cancel")
if cancel:
    reset_upload()
    st.rerun()
if save:
    try:
        with closing(accounts.connect()) as conn:
            result = save_resume(
                conn, user, draft, skills["Skill"].dropna().tolist(),
                [
                    ResumeJob(title, company, date_to_month(start), date_to_month(end))
                    for title, company, start, end in jobs.fillna({"Title": "", "Company": ""})
                    .itertuples(index=False, name=None)
                ],
            )
    except ResumeError as error:
        st.error(str(error))
    except sqlite3.Error:
        st.error("Could not save the resume. Your profile was not changed. Try again.")
    else:
        reset_upload()
        st.session_state["resume_notice"] = (
            f"Resume saved. Added {result.skills_added} skills and {result.jobs_added} jobs."
        )
        st.rerun()
