"""Sign in, sign up and sign out in the sidebar, and protected pages. Skipped if Streamlit's test runner is unavailable."""

import pytest

from birdseye import accounts
from contextlib import closing


def _sidebar_app():
    """A tiny app with just the sidebar and some stand-in dashboard content."""
    import streamlit as st

    from birdseye.auth_view import render_account_sidebar

    render_account_sidebar()
    st.write("Dashboard content")


def _protected_app():
    """A tiny page that only signed-in users can see."""
    import streamlit as st

    from birdseye.auth_view import require_login

    user = require_login()
    st.write(f"Private page for {user.email}")


@pytest.fixture
def accounts_db(tmp_path, monkeypatch):
    """Point the app at a temporary accounts file and use fast hashing."""
    # Pick a temporary file
    db_path = tmp_path / "accounts.db"
    # Point application at temp file
    monkeypatch.setenv("BIRDSEYE_ACCOUNTS_DB", str(db_path))
    # Hash the password quickly
    monkeypatch.setattr(accounts, "SCRYPT_N", 2**10)
    # Hands path to any test calling this function
    return db_path


@pytest.fixture
def existing_user(accounts_db):
    """An account that already exists: Jane Doe, jane@example.com, password1."""
    with closing(accounts.connect(accounts_db)) as conn:
        return accounts.create_user(conn, "Jane", "Doe", "jane@example.com", "password1")


@pytest.fixture
def app_test():
    """Streamlit's test runner (no browser needed)."""
    # skip these tests if the runner isn't installed
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    return AppTest


@pytest.fixture
def app(app_test, accounts_db):
    """The tiny sidebar app, run once."""
    return app_test.from_function(_sidebar_app).run()


def _create(app, email, password, confirm=None, first="John", last="Snow"):
    """Fill in the Create account form and click Create account."""
    app.text_input(key="sidebar-sign-up-first").input(first)
    app.text_input(key="sidebar-sign-up-last").input(last)
    app.text_input(key="sidebar-sign-up-email").input(email)
    app.text_input(key="sidebar-sign-up-password").input(password)
    app.text_input(key="sidebar-sign-up-confirm").input(password if confirm is None else confirm)
    # Click the form's button, then rerun the app to see the result.
    return [b for b in app.button if b.label == "Create account"][0].click().run()


def _sign_in(app, email, password, key="sidebar"):
    """Fill in the Sign in form and click Sign in."""
    app.text_input(key=f"{key}-sign-in-email").input(email)
    app.text_input(key=f"{key}-sign-in-password").input(password)
    # Click the form's button, then rerun the app to see the result.
    return [b for b in app.button if b.label == "Sign in"][0].click().run()


def _signed_in_as(app):
    """The sidebar's "Signed in as" text, or None if nobody is signed in."""
    captions = [c.value for c in app.sidebar.caption if c.value.startswith("Signed in as")]
    return captions[0] if captions else None


def _emails(db_path):
    """Emails saved in the accounts file."""
    with closing(accounts.connect(db_path)) as conn:
        return [u.email for u in accounts.list_users(conn)]

# ---------------------------------------------------------------
#     Signed out
# ---------------------------------------------------------------

def test_signing_in_is_optional(app):
    """The forms start collapsed and the dashboard shows without signing in."""
    # Check page loaded without crashing
    assert not app.exception
    # Confirm the forms are in one closed section
    assert [e.label for e in app.sidebar.expander] == ["Sign in or create an account (optional)"]
    # Verify dashboard shows without signing in
    assert any(m.value == "Dashboard content" for m in app.markdown)
    # Nobody is signed in
    assert _signed_in_as(app) is None

# ---------------------------------------------------------------
#     Creating an account
# ---------------------------------------------------------------

def test_create_account_saves_user_and_signs_in(app, accounts_db):
    """A valid form saves the account, signs the user in and shows a message."""
    # Fill in submission form
    app = _create(app, " John@Example.com ", "password2")
    # Check nothing crashed
    assert not app.exception
    # Check the user sees the right message
    assert [s.value for s in app.success] == ["Account created for John Snow (john@example.com)."]
    # Check if the account was saved
    assert _emails(accounts_db) == ["john@example.com"]
    # Check the new user is signed in
    assert "John Snow" in _signed_in_as(app)


def test_create_account_form_is_empty_after_sign_out(app):
    """After signing up and then out, the Create account form is empty."""
    # Sign up (which signs in), then sign out
    app = _create(app, "john@example.com", "password2")
    app = app.button(key="sign-out").click().run()
    # The form is emptied after a successful sign-up.
    assert app.text_input(key="sidebar-sign-up-email").value == ""
    assert app.text_input(key="sidebar-sign-up-first").value == ""
    assert app.text_input(key="sidebar-sign-up-password").value == ""


def test_mismatched_passwords_create_nothing(app, accounts_db):
    """Different passwords in the two boxes show an error and save nothing."""
    # Fill in the form with a different password
    app = _create(app, "john@example.com", "password2", confirm="password3")
    # Check the page shows an error box
    assert [e.value for e in app.error] == ["Passwords don't match."]
    # Check nothing was saved
    assert _emails(accounts_db) == []


def test_weak_password_shows_the_rules(app, accounts_db):
    """A weak password shows the password rules and saves nothing."""
    # Submit the form with with no number and short password
    app = _create(app, "john@example.com", "short")
    # Check password rules are displayed
    assert "rules" in app.error[0].value
    # Check nothing was saved
    assert _emails(accounts_db) == []


def test_duplicate_email_is_rejected(existing_user, app, accounts_db):
    """Signing up with an email that's already used is rejected."""
    # Same email as the existing account, different capitalization
    app = _create(app, "JANE@example.com", "password3")
    # Check for already exists error, pointing to sign in
    assert "already exists. Sign in instead." in app.error[0].value
    # Check only the existing account is saved, and nobody is signed in
    assert _emails(accounts_db) == ["jane@example.com"]
    assert _signed_in_as(app) is None


def test_missing_name_creates_nothing(app, accounts_db):
    """A missing first name shows an error and saves nothing."""
    # Create form with no name
    app = _create(app, "john@example.com", "password2", first="")
    # Check no name display error
    assert [e.value for e in app.error] == ["First name is required."]
    # Check nothing was saved
    assert _emails(accounts_db) == []

# ---------------------------------------------------------------
#     Signing in and out
# ---------------------------------------------------------------

def test_sign_in_shows_the_user_and_records_the_time(existing_user, app, accounts_db):
    """Signing in shows a welcome, the user's name and a Sign out button, and records the sign-in."""
    # Sign in with any capitalization of the email
    app = _sign_in(app, "Jane@Example.com", "password1")
    # Check nothing crashed and the welcome shows
    assert not app.exception
    assert [s.value for s in app.success] == ["Welcome back, Jane!"]
    # Check the sidebar shows who is signed in, with a Sign out button
    assert _signed_in_as(app) == "Signed in as **Jane Doe** (jane@example.com)"
    assert [b.label for b in app.button if b.key == "sign-out"] == ["Sign out"]
    # Check the forms are gone and the dashboard still shows
    assert app.sidebar.expander == []
    assert any(m.value == "Dashboard content" for m in app.markdown)
    # Check the sign-in time was saved
    with closing(accounts.connect(accounts_db)) as conn:
        assert accounts.get_user(conn, existing_user.user_id).last_login_at is not None


def test_wrong_password_and_unknown_email_show_the_same_error(existing_user, app):
    """A failed sign-in never reveals whether the email has an account."""
    # Wrong password for a real account
    app = _sign_in(app, "jane@example.com", "wrongpass9")
    wrong_password = [e.value for e in app.error]
    # Email with no account
    app = _sign_in(app, "nobody@example.com", "password1")
    unknown_email = [e.value for e in app.error]
    # Both show the same message, and nobody is signed in
    assert wrong_password == unknown_email == [accounts.SIGN_IN_FAILED]
    assert _signed_in_as(app) is None


def test_failed_sign_in_keeps_the_email(existing_user, app):
    """After a failed sign-in, the typed email stays so it can be corrected."""
    app = _sign_in(app, "jane@example.com", "wrongpass9")
    assert app.text_input(key="sidebar-sign-in-email").value == "jane@example.com"


def test_sign_out_brings_back_empty_forms(existing_user, app):
    """Signing out shows a message and the forms again, with the sign-in fields empty."""
    # Sign in, then click Sign out
    app = _sign_in(app, "jane@example.com", "password1")
    app = app.button(key="sign-out").click().run()
    # Check the message, and that nobody is signed in
    assert [s.value for s in app.success] == ["You're signed out."]
    assert _signed_in_as(app) is None
    # Check the forms are back, with the email and password emptied
    assert [e.label for e in app.sidebar.expander] == ["Sign in or create an account (optional)"]
    assert app.text_input(key="sidebar-sign-in-email").value == ""
    assert app.text_input(key="sidebar-sign-in-password").value == ""


@pytest.mark.parametrize("replace_account", [False, True])
def test_deleted_account_is_signed_out(existing_user, app, accounts_db, replace_account):
    """If a signed-in user's account is deleted, they're signed out on the next page load."""
    app = _sign_in(app, "jane@example.com", "password1")
    # Delete the account behind the app's back (as the admin script would)
    with closing(accounts.connect(accounts_db)) as conn:
        accounts.delete_user(conn, existing_user.user_id)
        if replace_account:
            replacement = accounts.create_user(conn, "New", "User", "new@example.com", "password2")
            assert replacement.user_id == existing_user.user_id
    # Next page load: nobody is signed in
    app = app.run()
    assert not app.exception
    assert _signed_in_as(app) is None


def test_deleted_account_tab_never_becomes_a_new_account(existing_user, app, accounts_db):
    """A tab signed in to a deleted account isn't signed in to an account created afterwards."""
    app = _sign_in(app, "jane@example.com", "password1")
    # Delete Jane, then create a new account (which could have reused her ID)
    with closing(accounts.connect(accounts_db)) as conn:
        accounts.delete_user(conn, existing_user.user_id)
        accounts.create_user(conn, "Sam", "Lee", "sam@example.com", "password3")
    # Jane's tab on its next page load: signed out, not signed in as Sam
    app = app.run()
    assert _signed_in_as(app) is None

# ---------------------------------------------------------------
#     Protected pages
# ---------------------------------------------------------------

def test_protected_page_asks_to_sign_in(app_test, accounts_db):
    """A protected page shows the sign-in forms instead of its content."""
    app = app_test.from_function(_protected_app).run()
    assert [i.value for i in app.info] == ["Sign in to see this page."]
    assert not any("Private page" in m.value for m in app.markdown)


def test_protected_page_shows_after_sign_in(existing_user, app_test):
    """After signing in on a protected page, its content shows."""
    app = app_test.from_function(_protected_app).run()
    # The page's own forms use the "page" key
    app = _sign_in(app, "jane@example.com", "password1", key="page")
    assert any(m.value == "Private page for jane@example.com" for m in app.markdown)