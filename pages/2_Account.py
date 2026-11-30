"""Account page: view and edit your profile (signed-in users only)."""

import streamlit as st

from birdseye.account_page import render_account_page
from birdseye.auth_view import render_account_sidebar

st.set_page_config(page_title="View Profile · Birdseye", layout="wide")

# Same sidebar as the dashboard, but without the sign-in forms:
# when signed out, this page shows them itself (require_login)
render_account_sidebar(show_sign_in=False)
render_account_page()