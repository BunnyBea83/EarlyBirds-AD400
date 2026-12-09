"""The Account page: viewing and editing your own profile. Skipped if Streamlit's test runner is unavailable."""

from contextlib import closing
from datetime import date

import pytest

from birdseye import accounts, profiles
from birdseye.auth_view import USER_KEY


def _account_app():
    """A tiny app with just the Account page."""
    from birdseye.account_page import render_account_page

    render_account_page()


# Entry script for the Account page tests. It runs from a file next to a pages/ folder,
# like the real app, so st.page_link can find the Resume Upload page.
_ACCOUNT_SCRIPT = """
from birdseye.account_page import render_account_page

render_account_page()
"""


def _account_app_test(tmp_path, monkeypatch):
    """The Account page as an AppTest, with a pages/1_Resume_Upload.py next to it like in the repo."""
    from streamlit.testing.v1 import AppTest

    from birdseye import account_page
    from birdseye.account_page import RESUME_PAGE

    app_dir = tmp_path / "app"
    # The page checks for the upload page under _REPO_ROOT; point it at this folder
    monkeypatch.setattr(account_page, "_REPO_ROOT", app_dir)
    (app_dir / RESUME_PAGE).parent.mkdir(parents=True)
    # An empty file is enough: Streamlit only needs the page to exist to link to it
    (app_dir / RESUME_PAGE).write_text("")
    (app_dir / "account.py").write_text(_ACCOUNT_SCRIPT)
    return AppTest.from_file(str(app_dir / "account.py"))


@pytest.fixture
def accounts_db(tmp_path, monkeypatch):
    """Point the app at a temporary accounts file and use fast hashing."""
    db_path = tmp_path / "accounts.db"
    monkeypatch.setenv("BIRDSEYE_ACCOUNTS_DB", str(db_path))
    monkeypatch.setattr(accounts, "SCRYPT_N", 2**10)
    return db_path


@pytest.fixture
def john(accounts_db):
    """John Snow, with a profile: Seattle, Data Analyst, two skills and one current job."""
    with closing(accounts.connect(accounts_db)) as conn:
        user = accounts.create_user(conn, "John", "Snow", "john@example.com", "password1")
        profiles.save_details(conn, user.user_id, location="Seattle, WA", target_role="Data Analyst")
        profiles.set_skills(conn, user.user_id, ["Python", "SQL"])
        profiles.add_experience(conn, user.user_id, title="Analyst", company="Acme", start_date="2024-06")
    return user


@pytest.fixture
def app(john, tmp_path, monkeypatch):
    """The Account page, run with John signed in."""
    pytest.importorskip("streamlit.testing.v1")
    app = _account_app_test(tmp_path, monkeypatch)
    # Sign John in the way the sign-in form does: (user ID, session token) in session state
    app.session_state[USER_KEY] = (john.user_id, "test-session-token")
    return app.run()


def _profile(accounts_db, user_id):
    """The profile as saved in the accounts file."""
    with closing(accounts.connect(accounts_db)) as conn:
        return profiles.get_profile(conn, user_id)


def _button(app, label):
    """The first button with this label."""
    return [b for b in app.button if b.label == label][0]


def _markdown(app):
    """All plain text on the page."""
    return [m.value for m in app.markdown]

# ---------------------------------------------------------------
#     Viewing
# ---------------------------------------------------------------

def test_signed_out_visitors_are_asked_to_sign_in(accounts_db):
    """Without a signed-in user, the page shows the sign-in forms and none of the account."""
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_function(_account_app).run()
    assert [i.value for i in app.info] == ["Sign in to see this page."]
    assert [t.value for t in app.title] == []


def test_page_shows_the_profile(app):
    """Name, email, target role, location, skills, jobs and resume are all shown."""
    assert not app.exception
    text = _markdown(app)
    assert "**Name:** John Snow" in text
    assert "**Email:** john@example.com" in text
    assert "**Target role:** Data Analyst" in text
    assert "**Location:** Seattle, WA" in text
    assert "**Skills:** Python, SQL" in text
    assert "**Analyst**, Acme" in text
    assert "Jun 2024 – present" in [c.value for c in app.caption]


def test_no_resume_and_upload_link(app):
    """Without a resume, the page says so, and Upload resume links to the Resume Upload page."""
    assert "No resume uploaded" in [c.value for c in app.caption]
    links = [(link.label, link.proto.page) for link in app.get("page_link")]
    assert links == [("Upload resume", "Resume_Upload")]


def test_upload_button_is_disabled_without_the_upload_page(app, monkeypatch, tmp_path):
    """If the Resume Upload page isn't there, Upload resume is a disabled button instead of a broken link."""
    from birdseye import account_page

    # Look for the page in an empty folder, so it seems missing
    monkeypatch.setattr(account_page, "_REPO_ROOT", tmp_path / "no-pages")
    app = app.run()
    assert not app.exception
    assert _button(app, "Upload resume").disabled
    assert app.get("page_link") == []


def test_current_resume_is_shown(john, accounts_db, app):
    """A current resume's name and upload date are shown."""
    with closing(accounts.connect(accounts_db)) as conn, conn:
        conn.execute(
            "INSERT INTO resumes(user_id, file_name, file_type, size_bytes, storage_path, uploaded_at, is_current)"
            " VALUES (?, 'john_resume.pdf', 'pdf', 20480, 'x', '2026-11-28T10:00:00Z', 1)",
            (john.user_id,),
        )
    app = app.run()
    assert "**john_resume.pdf** · uploaded 2026-11-28 · 20 KB" in _markdown(app)


def test_page_only_shows_the_signed_in_users_profile(john, accounts_db, app):
    """Another user's profile never appears, whoever else has an account."""
    with closing(accounts.connect(accounts_db)) as conn:
        jane = accounts.create_user(conn, "Jane", "Doe", "jane@example.com", "password2")
        profiles.save_details(conn, jane.user_id, location="Portland, OR", target_role="Registered Nurse")
    app = app.run()
    text = _markdown(app)
    assert "**Location:** Seattle, WA" in text
    assert not any("Portland" in line or "Registered Nurse" in line for line in text)

# ---------------------------------------------------------------
#     Editing the profile
# ---------------------------------------------------------------

def test_edit_and_save(app, john, accounts_db):
    """Edit profile, change everything, Save: the changes are saved and shown."""
    app = _button(app, "Edit profile").click().run()
    # Name and email stay visible while editing
    assert "**Name:** John Snow" in _markdown(app)
    assert "**Email:** john@example.com" in _markdown(app)
    # The form starts filled in with what's saved
    assert app.text_input(key="edit-location").value == "Seattle, WA"
    assert app.selectbox(key="edit-target-role").value == "Data Analyst"

    app.text_input(key="edit-location").input("Portland, OR")
    app.selectbox(key="edit-target-role").select("Data Engineer")
    app.multiselect(key="edit-skills").set_value(["SQL", "Docker"])
    app = _button(app, "Save").click().run()

    assert [s.value for s in app.success] == ["Profile saved."]
    saved = _profile(accounts_db, john.user_id)
    assert (saved.location, saved.target_role, saved.skills) == ("Portland, OR", "Data Engineer", ["Docker", "SQL"])
    # Back to the summary, showing the new values
    assert "**Target role:** Data Engineer" in _markdown(app)


def test_cancel_throws_changes_away(app, john, accounts_db):
    """Edit, change things, Cancel: nothing is saved."""
    app = _button(app, "Edit profile").click().run()
    app.text_input(key="edit-location").input("Somewhere else")
    app.selectbox(key="edit-target-role").select("Not set")
    app = _button(app, "Cancel").click().run()

    assert [s.value for s in app.success] == ["No changes saved."]
    saved = _profile(accounts_db, john.user_id)
    assert (saved.location, saved.target_role) == ("Seattle, WA", "Data Analyst")


def test_edit_form_reopens_with_saved_values_after_cancel(app):
    """After a cancelled edit, opening the form again shows the saved values, not the discarded ones."""
    app = _button(app, "Edit profile").click().run()
    app.text_input(key="edit-location").input("Somewhere else")
    app = _button(app, "Cancel").click().run()
    app = _button(app, "Edit profile").click().run()
    assert app.text_input(key="edit-location").value == "Seattle, WA"


def test_location_box_blocks_text_over_the_limit(app, john, accounts_db):
    """The Location box won't take more than the length limit, so an overlong location is never saved.

    (In a browser the box stops accepting typing at the limit. profiles.save_details also
    checks the length, for code that saves without the page.)
    """
    app = _button(app, "Edit profile").click().run()
    app.text_input(key="edit-location").input("x" * (profiles.MAX_TEXT_LENGTH + 50))
    app = _button(app, "Save").click().run()
    assert _profile(accounts_db, john.user_id).location == "Seattle, WA"


def test_failed_save_leaves_the_whole_profile_unchanged(app, john, accounts_db):
    """A saved skill over the length limit (e.g. imported from a resume before the limit) fails the save,
    and the location and target role typed in the same form are not saved either."""
    too_long = "y" * (profiles.MAX_TEXT_LENGTH + 20)
    # Put the old, overlong skill straight into the table, the way an earlier import could have
    with closing(accounts.connect(accounts_db)) as conn, conn:
        conn.execute(
            "INSERT INTO profile_skills(user_id, skill, source, added_at) VALUES (?, ?, 'resume', '2026-01-01T00:00:00Z')",
            (john.user_id, too_long),
        )
    app = app.run()

    app = _button(app, "Edit profile").click().run()
    app.text_input(key="edit-location").input("Portland, OR")
    app.selectbox(key="edit-target-role").select("Data Engineer")
    app = _button(app, "Save").click().run()

    # The error is shown and the form stays open
    assert [e.value for e in app.error] == [f"Skill must be {profiles.MAX_TEXT_LENGTH} characters or fewer."]
    assert app.text_input(key="edit-location").value == "Portland, OR"
    # Nothing was saved: location, role and skills are exactly as before
    saved = _profile(accounts_db, john.user_id)
    assert (saved.location, saved.target_role) == ("Seattle, WA", "Data Analyst")
    assert sorted(saved.skills, key=str.casefold) == sorted(["Python", "SQL", too_long], key=str.casefold)


# ---------------------------------------------------------------
#     Work experience
# ---------------------------------------------------------------

def test_add_a_job(app, john, accounts_db):
    """Adding a job saves it, shows a message, and empties the form."""
    app.text_input(key="job-title-0").input("Data Engineer")
    app.text_input(key="job-company-0").input("Contoso")
    app.date_input(key="job-start-0").set_value(date(2022, 3, 15))
    app.date_input(key="job-end-0").set_value(date(2024, 5, 1))
    app = _button(app, "Add job").click().run()

    assert [s.value for s in app.success] == ["Added Data Engineer, Contoso."]
    jobs = [(j.title, j.start_date, j.end_date) for j in _profile(accounts_db, john.user_id).experience]
    assert ("Data Engineer", "2022-03", "2024-05") in jobs
    # A fresh, empty form
    assert app.text_input(key="job-title-1").value == ""


def test_current_job_has_no_end_month(app, john, accounts_db):
    """Ticking "I currently work here" saves the job with no end month."""
    app.text_input(key="job-title-0").input("Lead")
    app.text_input(key="job-company-0").input("Fabrikam")
    app.date_input(key="job-end-0").set_value(date(2024, 5, 1))
    app.checkbox(key="job-current-0").check()
    app = _button(app, "Add job").click().run()

    lead = [j for j in _profile(accounts_db, john.user_id).experience if j.title == "Lead"][0]
    assert lead.end_date is None


def test_job_without_a_title_is_rejected(app, john, accounts_db):
    """A job with no title shows an error, keeps what was typed, and saves nothing."""
    app.text_input(key="job-company-0").input("Contoso")
    app = _button(app, "Add job").click().run()

    assert [e.value for e in app.error] == ["Job title is required."]
    assert app.text_input(key="job-company-0").value == "Contoso"
    assert len(_profile(accounts_db, john.user_id).experience) == 1


def test_remove_a_job(app, john, accounts_db):
    """Remove deletes the job and says so."""
    app = _button(app, "Remove").click().run()
    assert [s.value for s in app.success] == ["Removed Analyst, Acme."]
    assert _profile(accounts_db, john.user_id).experience == []
    assert "No jobs added yet." in [c.value for c in app.caption]
# ---------------------------------------------------------------
#     Manage account page
# ---------------------------------------------------------------

def _manage_app():
    """A tiny app with just the Manage account page."""
    from birdseye.account_page import render_manage_account_page

    render_manage_account_page()


@pytest.fixture
def manage_app(john):
    """The Manage account page, run with John signed in."""
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_function(_manage_app)
    app.session_state[USER_KEY] = (john.user_id, "test-session-token")
    return app.run()


def test_manage_page_layout(manage_app):
    """Manage account has Login & recovery (email, password) and Delete account sections."""
    app = manage_app
    assert not app.exception
    assert [t.value for t in app.title] == ["Manage account"]
    assert [h.value for h in app.header] == ["Login & recovery", "Delete account"]
    assert [e.label for e in app.expander] == ["Change email", "Change password", "Delete account"]


def test_manage_page_needs_sign_in(accounts_db):
    """Signed out, Manage account asks to sign in and shows none of the settings."""
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_function(_manage_app).run()
    assert [i.value for i in app.info] == ["Sign in to see this page."]
    assert [t.value for t in app.title] == []


def test_profile_page_has_no_account_settings(app):
    """The settings live on Manage account, not on Your profile."""
    assert [t.value for t in app.title] == ["Your profile"]
    assert "Delete account" not in [e.label for e in app.expander]


# ---------------------------------------------------------------
#     Manage account page: change email, change password, delete
# ---------------------------------------------------------------

def test_change_email_on_the_page(manage_app, john, accounts_db):
    """Changing email with the right password saves it, shows it, and empties the form."""
    app = manage_app
    app.text_input(key="new-email-0").input("john.snow@example.com")
    app.text_input(key="email-password-0").input("password1")
    app = _button(app, "Change email").click().run()

    assert [s.value for s in app.success] == ["Email changed to john.snow@example.com."]
    assert "Current email: john.snow@example.com" in [c.value for c in app.caption]
    # Fresh, empty form (the password isn't left in the box)
    assert app.text_input(key="email-password-1").value == ""


def test_change_email_with_wrong_password_on_the_page(manage_app, john, accounts_db):
    """A wrong current password shows an error and keeps the email unchanged."""
    app = manage_app
    app.text_input(key="new-email-0").input("john.snow@example.com")
    app.text_input(key="email-password-0").input("wrongpass9")
    app = _button(app, "Change email").click().run()

    assert [e.value for e in app.error] == [accounts.WRONG_PASSWORD]
    with closing(accounts.connect(accounts_db)) as conn:
        assert accounts.get_user(conn, john.user_id).email == "john@example.com"


def test_change_password_on_the_page(manage_app, john, accounts_db):
    """Changing the password with the right current one lets the new one sign in."""
    app = manage_app
    app.text_input(key="current-password-0").input("password1")
    app.text_input(key="new-password-0").input("newpassword2")
    app.text_input(key="confirm-password-0").input("newpassword2")
    app = _button(app, "Change password").click().run()

    assert [s.value for s in app.success] == ["Password changed."]
    with closing(accounts.connect(accounts_db)) as conn:
        assert accounts.authenticate(conn, "john@example.com", "newpassword2").user_id == john.user_id


def test_change_password_mismatch_on_the_page(manage_app, john, accounts_db):
    """Different new passwords in the two boxes show an error and change nothing."""
    app = manage_app
    app.text_input(key="current-password-0").input("password1")
    app.text_input(key="new-password-0").input("newpassword2")
    app.text_input(key="confirm-password-0").input("newpassword3")
    app = _button(app, "Change password").click().run()

    assert [e.value for e in app.error] == ["New passwords don't match."]
    with closing(accounts.connect(accounts_db)) as conn:
        assert accounts.authenticate(conn, "john@example.com", "password1").user_id == john.user_id


def test_delete_needs_the_confirmation_tick(manage_app, john, accounts_db):
    """Without the tick, nothing is deleted, even with the right password."""
    app = manage_app
    app.text_input(key="delete-password-0").input("password1")
    app = _button(app, "Delete my account").click().run()

    assert [e.value for e in app.error] == ["Tick the box to confirm you want to delete your account."]
    with closing(accounts.connect(accounts_db)) as conn:
        assert accounts.get_user(conn, john.user_id) is not None


def test_delete_with_wrong_password_on_the_page(manage_app, john, accounts_db):
    """With the tick but a wrong password, nothing is deleted."""
    app = manage_app
    app.text_input(key="delete-password-0").input("wrongpass9")
    app.checkbox(key="delete-confirm-0").check()
    app = _button(app, "Delete my account").click().run()

    assert [e.value for e in app.error] == [accounts.WRONG_PASSWORD]
    with closing(accounts.connect(accounts_db)) as conn:
        assert accounts.get_user(conn, john.user_id) is not None


def test_delete_account_on_the_page(manage_app, john, accounts_db):
    """With the tick and the password, the account and profile are deleted and the user is signed out."""
    app = manage_app
    app.text_input(key="delete-password-0").input("password1")
    app.checkbox(key="delete-confirm-0").check()
    app = _button(app, "Delete my account").click().run()

    # Signed out: the page now asks to sign in
    assert USER_KEY not in app.session_state
    assert [i.value for i in app.info] == ["Sign in to see this page."]
    # Nothing left in the accounts file
    with closing(accounts.connect(accounts_db)) as conn:
        assert accounts.get_user(conn, john.user_id) is None
        assert not profiles.has_profile(conn, john.user_id)