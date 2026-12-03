"""Skill, tool and technology mapping checks (TA4-75)."""

import pytest

from birdseye.skill_kinds import KIND_LABELS, KINDS, SKILL_KINDS, canonical_name, kind_of
from birdseye.skills_catalog import SKILLS


def test_every_catalog_skill_has_exactly_one_kind():
    missing = [skill.name for skill in SKILLS if skill.name not in SKILL_KINDS]
    assert missing == [], f"Choose skill, tool or technology for: {missing}"  # decide when adding a skill
    assert all(SKILL_KINDS[skill.name] in KINDS for skill in SKILLS)


def test_only_canonical_catalog_names_are_listed():
    catalog = {skill.name for skill in SKILLS}
    assert set(SKILL_KINDS) - catalog == set()  # no aliases, typos or removed skills
    assert len(SKILL_KINDS) == len(catalog)


def test_the_agreed_split():
    by_kind = {kind: sorted(name for name, value in SKILL_KINDS.items() if value == kind) for kind in KINDS}
    assert by_kind["skill"] == ["Communication", "Data Analysis", "Machine Learning", "Project Management"]
    assert by_kind["tool"] == ["Docker", "Git", "Kubernetes", "Microsoft Excel", "Power BI", "Tableau"]
    assert len(by_kind["technology"]) == 30
    assert "Python" in by_kind["technology"] and "Amazon Web Services" in by_kind["technology"]
    assert sum(len(names) for names in by_kind.values()) == len(SKILLS) == 40


def test_each_kind_has_a_tab_label():
    assert [KIND_LABELS[kind] for kind in KINDS] == ["Skills", "Tools", "Technologies"]


@pytest.mark.parametrize("name, kind", [
    ("Python", "technology"), ("Tableau", "tool"), ("Communication", "skill"),
])
def test_kind_of_looks_up_a_canonical_name(name, kind):
    assert kind_of(name) == kind


def test_a_name_that_is_not_sorted_has_no_kind():
    assert kind_of("Underwater Basket Weaving") is None
    assert kind_of("AWS") is None  # only canonical names are mapped; aliases resolve first


@pytest.mark.parametrize("term, canonical", [
    ("AWS", "Amazon Web Services"), ("aws", "Amazon Web Services"), ("  MS   Excel ", "Microsoft Excel"),
    ("Postgres", "PostgreSQL"), ("Google Cloud", "Google Cloud Platform"), ("K8s", "Kubernetes"),
    ("Python", "Python"), ("sklearn", "scikit-learn"),
])
def test_equivalent_names_resolve_to_the_canonical_skill_using_the_catalog_aliases(term, canonical):
    assert canonical_name(term) == canonical
    assert kind_of(canonical) is not None


def test_ambiguous_short_names_are_deliberately_not_aliases():
    for term in ("JS", "R", "Go", "Excel"):
        assert canonical_name(term) is None, term


def test_every_catalog_alias_resolves_to_a_mapped_skill():
    for skill in SKILLS:
        for alias in skill.aliases:
            assert canonical_name(alias) == skill.name
            assert kind_of(canonical_name(alias)) is not None
