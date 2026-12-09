"""Manage account page: change your email or password, or delete your account (signed-in users only)."""

import streamlit as st

from birdseye.account_page import render_manage_account_page
from birdseye.auth_view import render_account_sidebar

st.set_page_config(page_title="Manage Account · Birdseye", layout="wide")

# Profile menu in the sidebar (Your profile / Manage account). No sign-in forms there:
# when signed out, this page shows them itself (require_login)
render_account_sidebar(show_sign_in=False, profile_menu=True)
render_manage_account_page()