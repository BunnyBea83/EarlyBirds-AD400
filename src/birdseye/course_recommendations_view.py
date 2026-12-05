"""Streamlit course recommendations and learning interests."""

import streamlit as st

from birdseye.course_catalog import COURSES
from birdseye.course_recommendations import rank_courses


def render_course_recommendations(
    skills: set[str], career_goal: str | None, role_profile: list[dict] | None
) -> None:
    """Recompute results on every dashboard rerun from the current profile."""
    st.header("Course recommendations")
    interest_input = st.text_input(
        "Learning interests", key="learning-interests", placeholder="Analytics, research",
        help="Separate interests with commas."
    )
    interests = [interest.strip() for interest in interest_input.split(",") if interest.strip()]
    missing = []
    if not skills:
        missing.append('Add a skill under "Your skills"')
    if not interests:
        missing.append("Enter a learning interest above")
    if not career_goal:
        missing.append('Choose a target role under "Role skill profile"')
    if missing:
        st.info("Complete your learning profile to get recommendations. " + ". ".join(missing) + ".")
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
