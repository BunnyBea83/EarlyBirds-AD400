"""Posting counts and sorting for the skill, tool and technology summaries (TA4-76)."""

import sqlite3
from contextlib import closing

import pytest

from birdseye.skill_kind_summary import kind_summary, load_kind_summary, sort_counts, split_by_kind
from birdseye.skill_storage import initialize_storage, save_posting_skills
from birdseye.skill_summary import MissingSkillTables


def build_database(path, postings, links):
    """postings is (job_id, title); links is {job_id: [canonical skill names]}."""
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("CREATE TABLE postings(job_id INTEGER, title TEXT, description TEXT)")
        conn.executemany("INSERT INTO postings(job_id, title) VALUES (?, ?)", postings)
        conn.commit()  # initialize_storage refuses to run inside an open transaction
        initialize_storage(conn)
        for job_id, names in links.items():
            save_posting_skills(conn, job_id, names)
        conn.commit()
    return path


def names(rows):
    return [row["name"] for row in rows]


def test_rows_are_sorted_by_posting_count_highest_first_with_alphabetical_ties():
    rows = sort_counts({"git": 2, "Docker": 2, "Tableau": 5, "Power BI": 1})
    assert [(row["name"], row["posting_count"]) for row in rows] == [
        ("Tableau", 5), ("Docker", 2), ("git", 2), ("Power BI", 1)]


def test_names_are_split_into_three_summaries_with_nothing_in_two():
    result = split_by_kind({"Python": 4, "Tableau": 3, "Communication": 2, "SQL": 1, "Git": 1})
    assert names(result["technology"]) == ["Python", "SQL"]
    assert names(result["tool"]) == ["Tableau", "Git"]
    assert names(result["skill"]) == ["Communication"]
    listed = names(result["technology"]) + names(result["tool"]) + names(result["skill"])
    assert len(listed) == len(set(listed)) == 5
    assert result["unmapped"] == []


def test_a_name_with_no_kind_is_reported_not_hidden():
    result = split_by_kind({"Python": 2, "Underwater Basket Weaving": 1})
    assert names(result["technology"]) == ["Python"]
    assert result["unmapped"] == ["Underwater Basket Weaving"]


def test_no_counts_give_three_empty_summaries():
    assert split_by_kind({}) == {"skill": [], "tool": [], "technology": [], "unmapped": []}


@pytest.fixture
def database(tmp_path):
    return build_database(
        tmp_path / "birdseye.db",
        [(1, "Data Analyst"), (2, "Data Analyst"), (3, "Data Scientist"), (4, "Registered Nurse")],
        {1: ["Python", "SQL", "Tableau", "Communication"],
         2: ["Python", "Tableau", "Microsoft Excel"],
         3: ["Python", "Machine Learning", "Amazon Web Services"]},
    )


def test_counts_match_posting_skills_with_plain_sql(database):
    with closing(sqlite3.connect(database)) as conn:
        direct = dict(conn.execute("""
            SELECT s.name, COUNT(*) FROM posting_skills ps JOIN skills s USING(skill_id) GROUP BY s.name
        """))
    summary = load_kind_summary(database)
    shown = {row["name"]: row["posting_count"]
             for kind in ("skill", "tool", "technology") for row in summary[kind]}
    assert shown == direct
    assert (shown["Python"], shown["Tableau"], shown["SQL"]) == (3, 2, 1)


def test_each_summary_is_sorted_by_count_highest_first(database):
    summary = load_kind_summary(database)
    assert [(row["name"], row["posting_count"]) for row in summary["technology"]] == [
        ("Python", 3), ("Amazon Web Services", 1), ("SQL", 1)]
    assert [(row["name"], row["posting_count"]) for row in summary["tool"]] == [
        ("Tableau", 2), ("Microsoft Excel", 1)]
    assert names(summary["skill"]) == ["Communication", "Machine Learning"]


def test_total_postings_counts_postings_without_skills(database):
    assert load_kind_summary(database)["total_postings"] == 4


def test_an_item_is_counted_once_per_posting_even_if_linked_twice(database):
    with closing(sqlite3.connect(database)) as conn:
        skill_id = conn.execute("SELECT skill_id FROM skills WHERE name = 'Python'").fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError):  # the table itself refuses a repeat link
            conn.execute("INSERT INTO posting_skills(job_id, skill_id) VALUES (1, ?)", (skill_id,))
    assert {row["name"]: row["posting_count"] for row in load_kind_summary(database)["technology"]}["Python"] == 3


def test_equivalent_names_are_one_item(tmp_path):
    # Extraction stores "AWS" as Amazon Web Services; saving the same posting twice does not double it.
    path = build_database(tmp_path / "alias.db", [(1, "Data Analyst"), (2, "Data Analyst")],
                          {1: ["Amazon Web Services"], 2: ["Amazon Web Services"]})
    rows = load_kind_summary(path)["technology"]
    assert [(row["name"], row["posting_count"]) for row in rows] == [("Amazon Web Services", 2)]


def test_a_database_with_postings_but_no_skills_has_empty_summaries(tmp_path):
    path = build_database(tmp_path / "empty.db", [(1, "Data Analyst")], {})
    summary = load_kind_summary(path)
    assert (summary["skill"], summary["tool"], summary["technology"]) == ([], [], [])
    assert summary["total_postings"] == 1


def test_a_database_without_skill_tables_says_to_run_extraction(tmp_path):
    path = tmp_path / "raw.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("CREATE TABLE postings(job_id INTEGER, title TEXT)")
        conn.commit()
    with pytest.raises(MissingSkillTables, match="skill extraction"):
        load_kind_summary(path)
