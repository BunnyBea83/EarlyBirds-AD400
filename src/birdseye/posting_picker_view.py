"""Search boxes, results and the list of selected postings (TA4-83).

The selection lives in st.session_state, so it survives clicks and searches in the same
browser tab and is cleared when the page is refreshed.
"""

import sqlite3

import streamlit as st

from birdseye.posting_search import SEARCH_LIMIT, company_label, load_postings, search_postings
from birdseye.posting_selection import (
    MAX_POSTINGS, MIN_POSTINGS, add_posting, is_full, remove_posting,
)

HEADER = "Compare job postings"
SELECTED_KEY = "compare-selected"
MESSAGE_KEY = "compare-message"


def _add(job_id: int) -> None:
    selection, message = add_posting(st.session_state.get(SELECTED_KEY, []), job_id)
    st.session_state[SELECTED_KEY] = selection
    st.session_state[MESSAGE_KEY] = message


def _remove(job_id: int) -> None:
    st.session_state[SELECTED_KEY] = remove_posting(st.session_state.get(SELECTED_KEY, []), job_id)
    st.session_state[MESSAGE_KEY] = None


def _describe(posting: dict) -> str:
    details = [company_label(posting["company"])]
    details += [value for value in (posting["location"], posting["listed"]) if value]
    return f"**{posting['title']}** · " + " · ".join(details)


def render_posting_picker(conn: sqlite3.Connection) -> list[int]:
    """Draw the search boxes and the selection, and return the selected job ids in order."""
    st.header(HEADER)
    st.session_state.setdefault(SELECTED_KEY, [])
    selected = st.session_state[SELECTED_KEY]

    st.subheader(f"Selected postings ({len(selected)} of {MAX_POSTINGS})")
    postings = load_postings(conn, selected)
    # A selected id that no longer exists in the database is dropped from the selection.
    if len(postings) != len(selected):
        selected = st.session_state[SELECTED_KEY] = [posting["job_id"] for posting in postings]
    if not selected:
        st.caption(f"Search below and add {MIN_POSTINGS} to {MAX_POSTINGS} postings to compare.")
    for posting in postings:
        text_column, button_column = st.columns([5, 1])
        text_column.markdown(_describe(posting))
        button_column.button("Remove", key=f"remove-{posting['job_id']}",
                             on_click=_remove, args=(posting["job_id"],))
    if 0 < len(selected) < MIN_POSTINGS:
        st.caption(f"Add at least {MIN_POSTINGS} postings to compare them.")
    message = st.session_state.get(MESSAGE_KEY)
    if message:
        st.warning(message)

    st.subheader("Search postings")
    title_column, company_column = st.columns(2)
    title = title_column.text_input("Job title", key="compare-title")
    company = company_column.text_input("Company", key="compare-company")
    result = search_postings(conn, title, company)
    if not result["matches"]:
        if title.strip() or company.strip():
            st.info("No postings match that search. Try fewer or different words.")
        else:
            st.caption("Type a job title, a company, or both to search.")
        return selected

    if result["total"] > len(result["matches"]):
        st.caption(f"Showing {len(result['matches'])} of {result['total']:,} matches. "
                   f"Narrow your search to see others.")
    else:
        st.caption(f"{result['total']:,} matching postings.")
    full = is_full(selected)
    if full:
        st.caption(f"You have selected {MAX_POSTINGS} postings. Remove one to add another.")
    for posting in result["matches"]:
        text_column, button_column = st.columns([5, 1])
        text_column.markdown(_describe(posting))
        already = posting["job_id"] in selected
        button_column.button("Added" if already else "Add", key=f"add-{posting['job_id']}",
                             disabled=already or full, on_click=_add, args=(posting["job_id"],))
    return selected
