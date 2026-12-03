"""Posting comparison checks (TA4-84), against hand-counted sample postings."""

import sqlite3
from contextlib import closing

import pytest

from birdseye.posting_comparison import (
    build_comparison, compare_postings, load_posting_skills, shared_rows, unique_rows,
)
from birdseye.skill_storage import initialize_storage, save_posting_skills
from birdseye.skills_catalog import SKILLS
from birdseye.skill_summary import MissingSkillTables

_CANONICAL = {" ".join(term.casefold().split()): skill.name for skill in SKILLS for term in (skill.name, *skill.aliases)}


def canonical_name(term):
    """The catalog's canonical name for a name or alias, as extraction stores it."""
    return _CANONICAL.get(" ".join(term.casefold().split()))

# Skills as written; resolved to canonical names with the catalog's aliases, as extraction does.
SAMPLE = [
    (1, "Data Analyst", "Acme Corp", ["SQL", "Python", "Tableau", "AWS"]),
    (2, "Senior Data Analyst", "Beta Health", ["Python", "SQL", "MS Excel"]),
    (3, "Data Scientist", None, ["Python", "Machine Learning", "Amazon Web Services"]),
    (4, "Office Assistant", "Zeta Labs", []),
    (5, "Receptionist", "Eta Co", ["Communication Skills"]),
]


@pytest.fixture
def conn(tmp_path):
    with closing(sqlite3.connect(tmp_path / "samples.db")) as connection:
        connection.execute("""CREATE TABLE postings(job_id INTEGER, title TEXT, company_name TEXT,
                              location TEXT, listed_time TEXT, description TEXT)""")
        connection.executemany("INSERT INTO postings VALUES (?, ?, ?, 'Austin, TX', '2024-04-17', 'd')",
                               [(job_id, title, company) for job_id, title, company, _ in SAMPLE])
        connection.commit()
        initialize_storage(connection)
        for job_id, _, _, mentions in SAMPLE:
            save_posting_skills(connection, job_id, {canonical_name(term) for term in mentions})
        connection.commit()
        yield connection


def skills(rows):
    return [row["skill"] for row in rows]


def test_each_postings_skills_use_canonical_names_alphabetically(conn):
    loaded = load_posting_skills(conn, [1, 2, 4])
    assert loaded[1] == ["Amazon Web Services", "Python", "SQL", "Tableau"]  # "AWS" stored as the canonical name
    assert loaded[2] == ["Microsoft Excel", "Python", "SQL"]  # "MS Excel"
    assert loaded[4] == []


def test_three_postings_group_shared_and_unique_skills(conn):
    result = build_comparison(conn, [1, 2, 3])
    assert result["can_compare"] and result["compared"] == 3 and result["without_skills"] == []
    assert [(row["skill"], row["count"], row["in_all"]) for row in result["shared"]] == [
        ("Python", 3, True),  # postings 1, 2, 3
        ("Amazon Web Services", 2, False),  # 1 and 3: "AWS" and "Amazon Web Services" are one skill
        ("SQL", 2, False),  # 1 and 2
    ]
    assert [(row["skill"], row["label"]) for row in result["unique"]] == [
        ("Tableau", "Posting 1"), ("Microsoft Excel", "Posting 2"), ("Machine Learning", "Posting 3"),
    ]


def test_shared_means_two_or_more_postings_and_nothing_is_in_both_groups(conn):
    result = build_comparison(conn, [1, 2, 3])
    assert not set(skills(result["shared"])) & set(skills(result["unique"]))
    every_skill = {skill for posting in result["postings"] for skill in posting["skills"]}
    assert set(skills(result["shared"])) | set(skills(result["unique"])) == every_skill


def test_postings_carry_title_company_and_skills(conn):
    first = build_comparison(conn, [3, 1])["postings"][0]
    assert (first["label"], first["title"], first["company"]) == ("Posting 1", "Data Scientist", None)
    assert first["skills"] == ["Amazon Web Services", "Machine Learning", "Python"]


def test_selection_order_decides_the_labels_not_the_groups(conn):
    forward = build_comparison(conn, [1, 2, 3])
    backward = build_comparison(conn, [3, 2, 1])
    assert skills(forward["shared"]) == skills(backward["shared"])
    assert [row["label"] for row in backward["unique"]] == ["Posting 1", "Posting 2", "Posting 3"]
    assert skills(backward["unique"]) == ["Machine Learning", "Microsoft Excel", "Tableau"]


def test_a_posting_without_skills_is_shown_but_left_out_of_the_comparison(conn):
    result = build_comparison(conn, [1, 2, 4])
    assert result["without_skills"] == ["Posting 3"]
    assert result["compared"] == 2
    assert skills(result["shared"]) == ["Python", "SQL"]
    assert [(row["skill"], row["label"]) for row in result["unique"]] == [
        ("Amazon Web Services", "Posting 1"), ("Tableau", "Posting 1"), ("Microsoft Excel", "Posting 2")]
    assert [posting["title"] for posting in result["postings"]][2] == "Office Assistant"


def test_fewer_than_two_postings_with_skills_cannot_be_compared(conn):
    result = build_comparison(conn, [1, 4])
    assert result["can_compare"] is False and result["compared"] == 1
    assert result["shared"] == [] and result["unique"] == []
    assert result["without_skills"] == ["Posting 2"]
    assert build_comparison(conn, [4, 5])["can_compare"] is False


def test_postings_with_no_skills_in_common_have_no_shared_skills(conn):
    result = build_comparison(conn, [3, 5])
    assert result["can_compare"] and result["shared"] == []
    assert skills(result["unique"]) == ["Amazon Web Services", "Machine Learning", "Python", "Communication"]


def test_postings_with_the_same_skills_have_nothing_unique():
    postings = [{"job_id": 1, "title": "A"}, {"job_id": 2, "title": "B"}]
    result = compare_postings(postings, {1: ["SQL", "Python"], 2: ["Python", "SQL"]})
    assert skills(result["shared"]) == ["Python", "SQL"] and all(row["in_all"] for row in result["shared"])
    assert result["unique"] == []


def test_five_postings_are_compared_by_how_many_have_each_skill():
    postings = [{"job_id": n, "title": f"P{n}"} for n in range(1, 6)]
    result = compare_postings(postings, {
        1: ["A", "B", "C"], 2: ["A", "B"], 3: ["A"], 4: ["A", "D"], 5: ["E"]})
    assert [(row["skill"], row["count"]) for row in result["shared"]] == [("A", 4), ("B", 2)]
    assert [row["in_all"] for row in result["shared"]] == [False, False]  # not in all five
    assert [(row["skill"], row["label"]) for row in result["unique"]] == [
        ("C", "Posting 1"), ("D", "Posting 4"), ("E", "Posting 5")]


def test_equivalent_spellings_in_the_input_are_not_double_counted():
    postings = [{"job_id": 1, "title": "A"}, {"job_id": 2, "title": "B"}]
    result = compare_postings(postings, {1: ["SQL", "SQL"], 2: ["SQL"]})
    assert [(row["skill"], row["count"]) for row in result["shared"]] == [("SQL", 2)]


def test_table_rows_have_a_column_per_posting_and_a_found_in_column(conn):
    result = build_comparison(conn, [1, 2, 3])
    rows = shared_rows(result)
    assert list(rows[0]) == ["Skill", "Posting 1", "Posting 2", "Posting 3", "Found in"]
    assert rows[0] == {"Skill": "Python", "Posting 1": "✓", "Posting 2": "✓", "Posting 3": "✓",
                       "Found in": "3 of 3"}
    assert rows[2] == {"Skill": "SQL", "Posting 1": "✓", "Posting 2": "✓", "Posting 3": "", "Found in": "2 of 3"}
    only = unique_rows(result)
    assert only[0] == {"Skill": "Tableau", "Posting 1": "✓", "Posting 2": "", "Posting 3": "",
                       "Found in": "Only Posting 1"}


def test_found_in_counts_only_the_compared_postings(conn):
    assert shared_rows(build_comparison(conn, [1, 2, 4]))[0]["Found in"] == "2 of 2"


def test_a_database_without_skill_tables_says_to_run_extraction(tmp_path):
    with closing(sqlite3.connect(tmp_path / "raw.db")) as raw:
        raw.execute("CREATE TABLE postings(job_id INTEGER, title TEXT)")
        with pytest.raises(MissingSkillTables, match="skill extraction"):
            load_posting_skills(raw, [1])


def test_removing_or_replacing_a_posting_updates_the_comparison(conn):
    assert skills(build_comparison(conn, [1, 2, 3])["shared"]) == ["Python", "Amazon Web Services", "SQL"]
    assert skills(build_comparison(conn, [1, 2])["shared"]) == ["Python", "SQL"]  # removed posting 3
    assert skills(build_comparison(conn, [1, 3])["shared"]) == ["Amazon Web Services", "Python"]  # replaced 2 with 3; both are in 2 of 2, so alphabetical
