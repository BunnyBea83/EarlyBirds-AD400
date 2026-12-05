"""The comparison results: one card per posting, then shared and unique skills (TA4-84)."""

import sqlite3

import streamlit as st

from birdseye.posting_comparison import build_comparison, shared_rows, unique_rows
from birdseye.posting_search import company_label
from birdseye.posting_selection import MAX_POSTINGS, MIN_POSTINGS, can_compare

NO_SKILLS = "No skill information is available for this posting."


def render_posting_comparison(conn: sqlite3.Connection, selected: list[int]) -> None:
    """Show each selected posting's title, company and skills, then what they share.

    Raises MissingSkillTables when skill extraction has not been run on the database.
    Each rerun builds the comparison from the current selection, so removing or replacing
    a posting updates it straight away.
    """
    st.subheader("Comparison")
    if not can_compare(selected):
        st.info(f"Select {MIN_POSTINGS} to {MAX_POSTINGS} postings above to compare their skills.")
        return
    result = build_comparison(conn, selected)

    for column, posting in zip(st.columns(len(result["postings"])), result["postings"]):
        with column:
            st.markdown(f"**{posting['label']}**")
            st.markdown(f"{posting['title']}")
            st.caption(company_label(posting["company"]))
            if posting["skills"]:
                st.markdown("\n".join(f"- {skill}" for skill in posting["skills"]))
            else:
                st.info(NO_SKILLS)

    if result["without_skills"]:
        st.caption("Left out of the comparison because no skill information is available: "
                   + ", ".join(result["without_skills"]) + ".")
    if not result["can_compare"]:
        st.info(f"At least {MIN_POSTINGS} of the selected postings need skill information to be compared.")
        return

    st.markdown(f"**Skills in two or more postings ({len(result['shared'])})**")
    if result["shared"]:
        st.dataframe(shared_rows(result), hide_index=True)
    else:
        st.info("No skills are shared by two or more of these postings.")
    st.markdown(f"**Skills in only one posting ({len(result['unique'])})**")
    if result["unique"]:
        st.dataframe(unique_rows(result), hide_index=True)
    else:
        st.info("Every skill appears in at least two of these postings.")
    st.caption("Skill names are the standard names, so different spellings of the same skill count as one.")
