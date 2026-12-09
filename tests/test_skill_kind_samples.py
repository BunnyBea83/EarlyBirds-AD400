"""The three summaries checked against hand-counted sample postings (TA4-78).

Each posting lists the skill names exactly as a posting might write them. They are first
resolved to canonical names with the catalog's aliases, as extraction does, then stored.
The expected counts below were worked out by hand from this table:

  1 Data Analyst   SQL, Python, MS Excel, Tableau, Communication Skills
  2 Data Analyst   Postgres, PostgreSQL, python, ms excel, JS      (JS is not an alias: ignored)
  3 Data Analyst   AWS, Amazon Web Services, Docker, K8s, Python, Data Analysis
  4 Data Analyst   Communication, Project Management, Tableau
  5 Data Analyst   (no skills)
  6 Data Scientist sklearn, scikit-learn, Machine Learning, Git, python
"""

import sqlite3
from contextlib import closing

import pytest

from birdseye.skill_kind_summary import load_kind_summary
from birdseye.skill_kinds import canonical_name
from birdseye.skill_storage import initialize_storage, save_posting_skills

SAMPLE_POSTINGS = [
    (1, "Data Analyst", ["SQL", "Python", "MS Excel", "Tableau", "Communication Skills"]),
    (2, "Data Analyst", ["Postgres", "PostgreSQL", "python", "ms excel", "JS"]),
    (3, "Data Analyst", ["AWS", "Amazon Web Services", "Docker", "K8s", "Python", "Data Analysis"]),
    (4, "Data Analyst", ["Communication", "Project Management", "Tableau"]),
    (5, "Data Analyst", []),
    (6, "Data Scientist", ["sklearn", "scikit-learn", "Machine Learning", "Git", "python"]),
]


@pytest.fixture
def summary(tmp_path):
    path = tmp_path / "samples.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("CREATE TABLE postings(job_id INTEGER, title TEXT, description TEXT)")
        conn.executemany("INSERT INTO postings(job_id, title) VALUES (?, ?)",
                         [(job_id, title) for job_id, title, _ in SAMPLE_POSTINGS])
        conn.commit()
        initialize_storage(conn)
        for job_id, _, mentions in SAMPLE_POSTINGS:
            resolved = {canonical_name(term) for term in mentions} - {None}
            save_posting_skills(conn, job_id, resolved)
        conn.commit()
    return load_kind_summary(path)


def pairs(rows):
    return [(row["name"], row["posting_count"]) for row in rows]


def test_technologies_are_counted_once_per_posting_and_sorted(summary):
    assert pairs(summary["technology"]) == [
        ("Python", 4),  # postings 1, 2, 3, 6
        ("Amazon Web Services", 1),  # posting 3 wrote both AWS and Amazon Web Services: one mention
        ("PostgreSQL", 1),  # posting 2 wrote both Postgres and PostgreSQL: one mention
        ("scikit-learn", 1),  # posting 6 wrote both sklearn and scikit-learn
        ("SQL", 1),
    ]


def test_tools_are_counted_and_equivalent_names_combined(summary):
    assert pairs(summary["tool"]) == [
        ("Microsoft Excel", 2),  # "MS Excel" in posting 1, "ms excel" in posting 2
        ("Tableau", 2),  # postings 1 and 4
        ("Docker", 1), ("Git", 1), ("Kubernetes", 1),  # "K8s" in posting 3
    ]


def test_skills_are_counted_and_equivalent_names_combined(summary):
    assert pairs(summary["skill"]) == [
        ("Communication", 2),  # "Communication Skills" in posting 1, "Communication" in posting 4
        ("Data Analysis", 1), ("Machine Learning", 1), ("Project Management", 1),
    ]


def test_nothing_appears_under_two_tabs_and_nothing_is_left_out(summary):
    listed = [row["name"] for kind in ("skill", "tool", "technology") for row in summary[kind]]
    assert len(listed) == len(set(listed)) == 14
    assert summary["unmapped"] == []


def test_the_excluded_short_name_js_is_not_counted_as_anything(summary):
    listed = {row["name"] for kind in ("skill", "tool", "technology") for row in summary[kind]}
    assert "JS" not in listed and "JavaScript" not in listed


def test_a_posting_without_skills_still_counts_in_the_total(summary):
    assert summary["total_postings"] == 6
