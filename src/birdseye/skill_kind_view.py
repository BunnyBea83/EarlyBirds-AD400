"""The "Most requested skills, tools and technologies" section: three tabs (TA4-77)."""

import streamlit as st

from birdseye.skill_kinds import KIND_LABELS, KINDS

HEADER = "Most requested skills, tools and technologies"


def empty_message(kind: str) -> str:
    """What a tab says when it has nothing to list."""
    return f"No {KIND_LABELS[kind].lower()} were found in the job postings yet."


def render_kind_summary(summary: dict) -> None:
    """Draw one tab per kind, each a table of names and the number of postings that mention them.

    `summary` is skill_kind_summary.kind_summary(): rows per kind (name, posting_count),
    sorted by count, highest first. A tab with no rows shows its own message.
    """
    st.header(HEADER)
    st.caption(
        f"Based on {summary['total_postings']:,} postings. Each number is how many postings "
        "mention the item, counted once per posting. A posting can mention several items."
    )
    tabs = st.tabs([KIND_LABELS[kind] for kind in KINDS])
    for tab, kind in zip(tabs, KINDS):
        with tab:
            rows = summary[kind]
            if not rows:
                st.info(empty_message(kind))
                continue
            st.dataframe(
                [{"Name": row["name"], "Postings": row["posting_count"]} for row in rows],
                hide_index=True,
            )
    if summary["unmapped"]:
        st.caption(
            f"{len(summary['unmapped'])} skills in the database are not sorted into a tab yet: "
            + ", ".join(summary["unmapped"]) + "."
        )
