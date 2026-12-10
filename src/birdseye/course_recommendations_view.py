"""Streamlit course recommendations and learning interests."""

import streamlit as st

from birdseye.course_catalog import COURSES
from birdseye.course_recommendations import rank_courses


def render_course_recommendations(
    skills: set[str], career_goal: str | None, role_profile: list[dict] | None
) -> None:
    """Recompute results on every dashboard rerun from the current profile."""
    st.header("Course recommendations")
    interest_options = sorted({interest for course in COURSES for interest in course.interests})
    interests = st.multiselect(
        "Learning interests", interest_options, key="learning-interests",
        placeholder="Select learning interests (optional)",
    )
    if not (skills or interests or career_goal):
        st.info("Complete your learning profile to get recommendations. Add a skill under "
                '"Your skills", choose a target role, or select a learning interest.')
        return

    recommendations = rank_courses(
        COURSES, skills=skills, interests=interests, career_goal=career_goal,
        role_skills=[row["skill"] for row in role_profile or ()],
    )
    if not recommendations:
        st.info("No courses match your current skills, interests, and target role.")
        st.link_button("Browse LinkedIn Learning", "https://www.linkedin.com/learning/search?entityType=COURSE")
        return

    for recommendation in recommendations:
        course = recommendation.course
        st.text(course.title)
        st.caption(course.provider)
        st.text(" ".join(recommendation.reasons))
        st.link_button("View course", course.url)
