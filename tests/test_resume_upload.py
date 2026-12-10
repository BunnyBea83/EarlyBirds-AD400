"""Exercise resume extraction and the protected review/save flow."""

from contextlib import closing
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from streamlit.testing.v1 import AppTest

from birdseye import accounts, profiles
from birdseye.resume_extraction import MAX_RESUME_BYTES, ResumeError, extract_resume

RESUME = b"Skills\nPython, SQL\nWork Experience\nData Analyst at Example Co\nJan 2020 - Present\n"


def test_resume_validation():
    with pytest.raises(ResumeError, match="PDF or UTF-8"):
        extract_resume("resume.docx", RESUME)
    with pytest.raises(ResumeError, match="5 MB"):
        extract_resume("resume.txt", b"x" * (MAX_RESUME_BYTES + 1))
    with pytest.raises(ResumeError, match="not a readable PDF"):
        extract_resume("resume.pdf", RESUME)
    with pytest.raises(ResumeError, match="Could not read"):
        extract_resume("resume.txt", b"\xff")


def test_save_resume_rejects_too_long_text(tmp_path, monkeypatch):
    """Resume import uses the same 100-character limit as the account page."""
    from birdseye.resume_extraction import ResumeJob
    from birdseye.resume_import import save_resume

    db = tmp_path / "accounts.db"
    monkeypatch.setenv("BIRDSEYE_ACCOUNTS_DB", str(db))
    monkeypatch.setattr(accounts, "SCRYPT_N", 2**10)
    draft = extract_resume("resume.txt", RESUME)
    long_text = "x" * (profiles.MAX_TEXT_LENGTH + 1)
    with closing(accounts.connect(db)) as conn:
        user = accounts.create_user(conn, "Jane", "Example", "jane@example.com", "password1")
        with pytest.raises(ResumeError, match="Skill must be 100"):
            save_resume(conn, user, draft, [long_text], [])
        with pytest.raises(ResumeError, match="Job title must be 100"):
            save_resume(conn, user, draft, [], [ResumeJob(long_text, "Example Co", None, None)])
        with pytest.raises(ResumeError, match="Company must be 100"):
            save_resume(conn, user, draft, [], [ResumeJob("Analyst", long_text, None, None)])
        # Nothing was saved
        assert profiles.get_profile(conn, user.user_id).skills == []
        assert profiles.get_current_resume(conn, user.user_id) is None


def test_extract_text_pdf():
    pdf = PdfWriter()
    page = pdf.add_blank_page(width=612, height=792)
    name = NameObject
    page[name("/Resources")] = DictionaryObject({
        name("/Font"): DictionaryObject({
            name("/F1"): DictionaryObject({
                name("/Type"): name("/Font"), name("/Subtype"): name("/Type1"),
                name("/BaseFont"): name("/Helvetica"),
            })
        })
    })
    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 12 Tf 14 TL 20 740 Td (Skills) Tj T* (Python, SQL) Tj T* "
        b"(Work Experience) Tj T* (Data Analyst at Example Co) Tj T* (Jan 2020 - Present) Tj ET"
    )
    page.replace_contents(stream)
    output = BytesIO()
    pdf.write(output)

    draft = extract_resume("resume.pdf", output.getvalue())
    assert draft.skills == ("Python", "SQL")
    assert [(job.title, job.company, job.start_date) for job in draft.jobs] == [
        ("Data Analyst", "Example Co", "2020-01")
    ]


def test_resume_review_cancel_and_save(tmp_path, monkeypatch):
    db = tmp_path / "accounts.db"
    monkeypatch.setenv("BIRDSEYE_ACCOUNTS_DB", str(db))
    monkeypatch.setattr(accounts, "SCRYPT_N", 2**10)
    with closing(accounts.connect(db)) as conn:
        user = accounts.create_user(conn, "Jane", "Example", "jane@example.com", "password1")
        other = accounts.create_user(conn, "John", "Example", "john@example.com", "password2")
        profiles.add_skill(conn, user.user_id, "Structured Query Language")
        profiles.add_experience(
            conn, user.user_id, title="Data Analyst", company="Example Co", start_date="2020-01"
        )

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").switch_page("pages/1_Resume_Upload.py").run()
    assert not app.file_uploader
    assert [item.value for item in app.info] == ["Sign in to see this page."]
    app.text_input(key="page-sign-in-email").input(user.email)
    app.text_input(key="page-sign-in-password").input("password1")
    _click(app, "Sign in")

    _upload(app)
    _click(app, "Cancel")
    with closing(accounts.connect(db)) as conn:
        assert conn.execute("SELECT count(*) FROM resumes").fetchone()[0] == 0
        assert profiles.get_profile(conn, user.user_id).skills == ["Structured Query Language"]

    _upload(app)
    jobs_editor = app.data_editor[1]
    app.session_state[jobs_editor.key] = {
        "edited_rows": {},
        "added_rows": [
            {
                "Title": "Developer",
                "Company": "Example Co",
                "Start date": "2018-06-23",
                "End date": "2019-08-15",
            },
            {"Title": "Engineer", "Company": "Example Co", "Start date": "2021-04-12"},
        ],
        "deleted_rows": [],
    }
    _click(app, "Save to profile")
    assert [message.value for message in app.success] == ["Resume saved. Added 1 skills and 2 jobs."]

    _upload(app)
    _click(app, "Save to profile")
    with closing(accounts.connect(db)) as conn:
        profile = profiles.get_profile(conn, user.user_id)
        assert profile.skills == ["Python", "Structured Query Language"]
        assert {
            (job.title, job.start_date, job.end_date, job.source) for job in profile.experience
        } == {
            ("Data Analyst", "2020-01", None, "manual"),
            ("Developer", "2018-06", "2019-08", "resume"),
            ("Engineer", "2021-04", None, "resume"),
        }
        assert not profiles.get_profile(conn, other.user_id).skills
        assert conn.execute("SELECT user_id, is_current FROM resumes").fetchall() == [(user.user_id, 1)]
        assert conn.execute("SELECT content FROM resume_contents").fetchall() == [(RESUME,)]
        accounts.delete_user(conn, user.user_id)
        assert conn.execute("SELECT count(*) FROM resume_contents").fetchone()[0] == 0


def _upload(app):
    app.file_uploader[0].upload("resume.txt", RESUME, "text/plain").run()
    _click(app, "Extract skills and experience")
    assert app.subheader[0].value == "Review extracted information"


def _click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception
