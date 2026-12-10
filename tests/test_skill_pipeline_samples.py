"""Sample postings run through the real pipeline: process_postings -> load_kind_summary."""

import sqlite3

import pytest

from birdseye.skill_batch import process_postings
from birdseye.skill_kind_summary import load_kind_summary

POSTINGS = {
    1: "We use AWS and Amazon Web Services daily.",   # both names, one posting
    2: "Experience with Amazon Web Services.",
    3: "Strong JS skills required.",                  # abbreviation
    4: "Strong JavaScript skills required.",         # full name
    5: "We write JS and JavaScript every day.",       # both names, one posting
    6: "Build servers with Node.js and app.js, plus JSON.",  # must not count as JavaScript
    7: "Looking for a friendly team player.",         # no skills
}


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "postings.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE postings (job_id INTEGER PRIMARY KEY, description TEXT)")
        conn.executemany("INSERT INTO postings VALUES (?, ?)", POSTINGS.items())
    conn.close()
    process_postings(path)
    return path


def counts(summary, kind):
    return {row["name"]: row["posting_count"] for row in summary[kind]}


def test_aws_and_amazon_web_services_count_once_per_posting(db):
    technologies = counts(load_kind_summary(db), "technology")
    assert technologies["Amazon Web Services"] == 2  # postings 1 and 2; posting 1 counts once


def test_js_and_javascript_count_together_and_once_per_posting(db):
    technologies = counts(load_kind_summary(db), "technology")
    assert technologies["JavaScript"] == 3  # postings 3, 4, 5; posting 5 counts once


def test_node_js_app_js_and_json_do_not_count_as_javascript(db):
    technologies = counts(load_kind_summary(db), "technology")
    assert technologies["Node.js"] == 1
    assert technologies["JavaScript"] == 3  # posting 6 is not included


def test_stored_js_alias_is_exact_case_only_in_the_loaded_catalog(db):
    from birdseye.skill_management import load_skills
    with sqlite3.connect(db) as conn:
        javascript = next(s for s in load_skills(conn) if s.name == "JavaScript")
    assert "js" not in javascript.aliases
    assert javascript.exact_aliases == ("JS",)
