"""Rank tagged courses against a learning profile."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Course:
    title: str
    provider: str
    url: str
    skills: tuple[str, ...]
    interests: tuple[str, ...]
    career_goals: tuple[str, ...]


@dataclass(frozen=True)
class Recommendation:
    course: Course
    reasons: tuple[str, ...]
    relevance: int


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def rank_courses(
    courses: Iterable[Course],
    *,
    skills: Iterable[str],
    interests: Iterable[str],
    career_goal: str | None,
    role_skills: Iterable[str],
) -> list[Recommendation]:
    """Rank by distinct matches across skill gaps, interests, and the target role."""
    owned = {_normalize(skill) for skill in skills}
    gaps = {_normalize(skill) for skill in role_skills} - owned
    interests = {_normalize(interest) for interest in interests}
    goal = _normalize(career_goal) if career_goal else ""
    catalog = [(course, {_normalize(skill): skill for skill in course.skills},
                {_normalize(role) for role in course.career_goals}) for course in courses]
    related_roles = set()
    if not goal:
        for _, taught, roles in catalog:
            if taught.keys() & owned:
                related_roles.update(roles)
    results = []
    for course, taught, roles in catalog:
        if taught and taught.keys() <= owned:
            continue

        interest_tags = {_normalize(interest): interest for interest in course.interests}
        missing = [taught[key] for key in sorted(taught.keys() & gaps)]
        shared_interests = [interest_tags[key] for key in sorted(interest_tags.keys() & interests)]
        targets_goal = bool(goal and goal in roles)
        builds_on_skills = bool(roles & related_roles)
        relevance = len(missing) + len(shared_interests) + int(targets_goal) + int(builds_on_skills)
        if relevance == 0:
            continue

        reasons = []
        if missing:
            reasons.append(f"Build skills for {career_goal}: {', '.join(missing)}.")
        if shared_interests:
            reasons.append(f"Matches your interests: {', '.join(shared_interests)}.")
        if targets_goal:
            reasons.append(f"Supports your goal of becoming a {career_goal}.")
        if builds_on_skills:
            reasons.append("Teaches skills used in roles related to your current skills.")
        results.append(Recommendation(course, tuple(reasons), relevance))

    return sorted(results, key=lambda result: (
        -result.relevance, result.course.title.casefold(), result.course.provider.casefold(), result.course.url
    ))
