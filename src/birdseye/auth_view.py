"""Streamlit sign-in, sign-up and sign-out in the dashboard sidebar.

Accounts are optional: the skills dashboard works the same for everyone.
require_login() is only for pages that belong to one user, such as an account page.
The account logic itself is in accounts.py.

Who is signed in is kept in st.session_state, which lives on the server for one
browser tab and can't be changed by the user. Reloading the tab signs the user out.
"""

from contextlib import closing
from pathlib import Path
from secrets import token_hex

import streamlit as st
from streamlit.errors import StreamlitAPIException

from birdseye import accounts
from birdseye.accounts import AccountError, User

# Session state key holding the account ID and a nonce for the current login.
USER_KEY = "signed_in_user_id"
# Session state key for a message to show after the page reruns.
NOTICE_KEY = "account_notice"

# Sidebar links to each page: (file, label, icon). A page's link only shows once its file exists.
PAGE_LINKS = [
    ("app.py", "Birdseye Dashboard", ":material/dashboard:"),
    ("pages/1_Resume_Upload.py", "Upload Resume", ":material/upload_file:"),
    ("pages/2_Account.py", "View Profile", ":material/person:"),
]
# Sidebar links on the profile pages (Your profile and Manage account), under an "Account" heading
PROFILE_LINKS = [
    ("pages/2_Account.py", "Your profile", ":material/badge:"),
    ("pages/3_Manage_Account.py", "Manage Account", ":material/manage_accounts:"),
]
_REPO_ROOT = Path(__file__).resolve().parents[2]

# Show Streamlit's "Press Enter to submit form" hint below a field, once typing pauses this long.
HINT_DELAY_MS = 800

# CSS moves the hint from inside the box (where it covers the text) to just below it, hidden.
# The script shows it after a pause in typing and hides it again when typing resumes.
# The window flag stops the listener being added again every time the page reruns.
_ENTER_HINT_HTML = f"""
<style id="birdseye-enter-hint">
  /* This block draws nothing, so remove its empty slot (and the gap after it) from the layout */
  [data-testid='stElementContainer']:has(#birdseye-enter-hint) {{ display: none; }}
  [data-testid='stForm'] [data-testid='InputInstructions'] {{
    top: 2px; bottom: auto; opacity: 0; transition: opacity 0.2s;
  }}
  [data-testid='stForm'] [data-typing-paused] [data-testid='InputInstructions'] {{ opacity: 1; }}
</style>
<script>
  if (!window.birdseyeEnterHint) {{
    window.birdseyeEnterHint = true;
    const timers = new WeakMap();
    document.addEventListener("input", (event) => {{
      const field = event.target.closest?.("[data-testid='stForm'] [data-testid='stTextInput']");
      if (!field) return;
      field.removeAttribute("data-typing-paused");
      clearTimeout(timers.get(field));
      timers.set(field, setTimeout(() => field.setAttribute("data-typing-paused", ""), {HINT_DELAY_MS}));
    }}, true);
  }}
</script>
"""
# ---------------------------------------------------------------
#     Who is signed in
# ---------------------------------------------------------------

def current_user() -> User | None:
    """The signed-in user, or None. Signs out a user whose account has been deleted."""
    session = st.session_state.get(USER_KEY)
    # Nobody signed in
    if not isinstance(session, tuple) or len(session) != 2:
        st.session_state.pop(USER_KEY, None)
        return None
    # Load the user fresh from the database
    with closing(accounts.connect()) as conn:
        user = accounts.get_user(conn, session[0])
    # Account was deleted since signing in: sign them out
    if user is None:
        st.session_state.pop(USER_KEY, None)
        return None
    return user


def sign_out() -> None:
    """Forget the signed-in user."""
    st.session_state.pop(USER_KEY, None)
    st.session_state[NOTICE_KEY] = "You're signed out."


def require_login() -> User:
    """Return the signed-in user, or show the sign-in forms and stop the page.

    Call at the top of a page that needs a signed-in user. Never use it on the dashboard.
    """
    user = current_user()
    if user is None:
        st.info("Sign in to see this page.")
        render_account_forms(key="page")
        # Don't draw the rest of the page
        st.stop()
    return user

# ---------------------------------------------------------------
#     Sidebar
# ---------------------------------------------------------------

def render_account_sidebar(*, show_sign_in: bool = True, profile_menu: bool = False) -> User | None:
    """Show who is signed in with a Sign out button, or the optional sign-in forms.

    Pass show_sign_in=False on pages that use require_login(): they already show the
    sign-in forms in the page, so the sidebar leaves them out instead of showing them twice.
    Pass profile_menu=True on the profile pages to show the Your profile / Manage account menu.
    """
    user = current_user()
    with st.sidebar:
        # Links to each page, with friendly names
        render_page_links(profile_menu=profile_menu)

        # Show a message saved before the last rerun, then remove it so it appears once.
        notice = st.session_state.pop(NOTICE_KEY, None)
        if notice:
            st.success(notice)

        if user is not None:
            # Signed in: show their name and a Sign out button
            st.caption(f"Signed in as **{user.first_name} {user.last_name}** ({user.email})")
            st.button("Sign out", key="sign-out", on_click=sign_out)
            # Separate the account section from the dashboard options below it.
            st.divider()
        elif show_sign_in:
            # Signed out: the forms sit in an expander that starts closed, so it's easy to ignore.
            with st.expander("Sign in or create an account (optional)"):
                render_account_forms(key="sidebar")
            st.divider()
    return user


def render_page_links(*, profile_menu: bool = False) -> None:
    """Sidebar links to each page that exists (replaces Streamlit's automatic page list).

    On the profile pages (profile_menu=True): a link back to the dashboard, then an
    "Account" heading with Your profile and Manage account. Everywhere else: PAGE_LINKS.
    """
    if profile_menu:
        if not _page_link("app.py", "Birdseye Dashboard", ":material/arrow_back:"):
            return
        st.markdown("**Account**")
        links = PROFILE_LINKS
    else:
        links = PAGE_LINKS
    for path, label, icon in links:
        if not _page_link(path, label, icon):
            return
    st.divider()


def _page_link(path: str, label: str, icon: str) -> bool:
    """Show a link to a page if its file exists. Returns False when there are no pages to link to."""
    if not (_REPO_ROOT / path).exists():
        return True
    try:
        st.page_link(path, label=label, icon=icon)
    except StreamlitAPIException:
        # Not running as the full app (e.g. in tests), so there are no pages to link to
        return False
    return True

    
def render_account_forms(*, key: str) -> None:
    """Sign in and Create account tabs. `key` keeps widget names unique where the forms appear twice."""
    # Show the "Press Enter to submit form" hint below each field after a pause in typing.
    # Pressing Enter submits either way. The script is our own fixed text, so it's safe to run.
    st.html(_ENTER_HINT_HTML, unsafe_allow_javascript=True)
    sign_in_tab, sign_up_tab = st.tabs(["Sign in", "Create account"])
    with sign_in_tab:
        render_sign_in_form(key=key)
    with sign_up_tab:
        render_sign_up_form(key=key)

# ---------------------------------------------------------------
#     Forms
# ---------------------------------------------------------------

def render_sign_in_form(*, key: str) -> None:
    """Sign-in form: email and password."""
    fields = [f"{key}-sign-in-{name}" for name in ("email", "password")]
    _empty_if_done(f"{key}-sign-in", fields)

    # Draw the form; typed values are kept if there's an error.
    with st.form(f"{key}-sign-in", clear_on_submit=False):
        email = st.text_input("Email", key=fields[0])
        # Typing is hidden
        password = st.text_input("Password", type="password", key=fields[1])
        submitted = st.form_submit_button("Sign in")

    # Nothing else to do until the button is clicked.
    if not submitted:
        return

    # Check the email and password. authenticate gives the same error for either being wrong.
    try:
        with closing(accounts.connect()) as conn:
            user = accounts.authenticate(conn, email, password)
    except AccountError as error:
        st.error(str(error))
        return

    _sign_in(user, f"Welcome back, {user.first_name}!", form=f"{key}-sign-in")


def render_sign_up_form(*, key: str) -> None:
    """Create-account form. Signs the new user in straight away."""
    fields = [f"{key}-sign-up-{name}" for name in ("first", "last", "email", "password", "confirm")]
    _empty_if_done(f"{key}-sign-up", fields)

    # Draw the form. Fields are sent together when the button is clicked, and
    # clear_on_submit=False keeps what the user typed if there's an error.
    with st.form(f"{key}-sign-up", clear_on_submit=False):
        first_name = st.text_input("First name", key=fields[0])
        last_name = st.text_input("Last name", key=fields[1])
        email = st.text_input("Email", key=fields[2])
        # Typing is hidden
        password = st.text_input("Password", type="password", key=fields[3])
        confirm = st.text_input("Confirm password", type="password", key=fields[4])
        # Show the password rules under the fields
        st.caption(accounts.PASSWORD_RULES)
        submitted = st.form_submit_button("Create account")

    # Nothing else to do until the button is clicked.
    if not submitted:
        return

    # Check the two password boxes match (only the form has a confirm box, so it's checked here).
    if password != confirm:
        st.error("Passwords don't match.")
        return

    # Save the account. create_user checks the names, email and password rules.
    try:
        # closing() closes the connection even on an error
        with closing(accounts.connect()) as conn:
            user = accounts.create_user(conn, first_name, last_name, email, password)
    except AccountError as error:
        # Missing name, bad email, weak password or email already taken: show the reason.
        st.error(str(error))
        return

    _sign_in(user, f"Account created for {user.first_name} {user.last_name} ({user.email}).", form=f"{key}-sign-up")

# ---------------------------------------------------------------
#     Helpers
# ---------------------------------------------------------------

def _sign_in(user: User, message: str, *, form: str) -> None:
    """Remember the user, empty the form and redraw the page with a message."""
    st.session_state[USER_KEY] = (user.user_id, token_hex(16))
    # Save the message to show after the rerun (anything shown now would disappear).
    st.session_state[NOTICE_KEY] = message
    # Mark the form to be emptied the next time it's drawn (see _empty_if_done).
    st.session_state[f"{form}-done"] = True
    # Redraw the page from the top so the sidebar shows the signed-in user.
    st.rerun()


def _empty_if_done(form: str, fields: list[str]) -> None:
    """After a successful submit, empty the form's fields before they're drawn (they can't be changed after)."""
    if st.session_state.pop(f"{form}-done", False):
        for field in fields:
            st.session_state[field] = ""