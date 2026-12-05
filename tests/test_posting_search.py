"""Posting search checks (TA4-83)."""

import sqlite3

import pytest

from birdseye.posting_search import (
    COMPANY_NOT_LISTED, SEARCH_LIMIT, company_label, load_postings, search_postings,
)

POSTINGS = [
    (1, "Data Analyst", "Acme Corp", "Princeton, NJ", "2024-04-17"),
    (2, "Senior Data Analyst", "Beta Health", "Austin, TX", "2024-04-10"),
    (3, "Registered Nurse", "Beta Health", "Austin, TX", "2024-04-11"),
    (4, "Data Scientist", None, "Remote", "2024-04-12"),
    (5, "Data Analyst", "Zeta Labs", None, None),
    (6, "100% Remote Analyst", "Under_score Inc", "Reno, NV", "2024-04-13"),
    (7, "Ingénieur Données", "Société Générale", "Paris", "2024-04-14"),
]


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.execute("""CREATE TABLE postings(job_id INTEGER, title TEXT, company_name TEXT,
                          location TEXT, listed_time TEXT, description TEXT)""")
    connection.executemany("INSERT INTO postings VALUES (?, ?, ?, ?, ?, 'long description')", POSTINGS)
    yield connection
    connection.close()


def ids(result):
    return [row["job_id"] for row in result["matches"]]


def test_title_search_ignores_case_and_matches_part_of_a_word(conn):
    assert ids(search_postings(conn, "ANALYST")) == [6, 1, 5, 2]  # by title (digits first), then company
    assert ids(search_postings(conn, "scien")) == [4]


def test_company_search_matches_part_of_the_name(conn):
    assert ids(search_postings(conn, company="beta")) == [3, 2]


def test_both_boxes_must_match_when_both_are_filled(conn):
    assert ids(search_postings(conn, "data analyst", "beta")) == [2]
    assert ids(search_postings(conn, "nurse", "acme")) == []


def test_empty_or_blank_boxes_search_nothing(conn):
    assert search_postings(conn) == {"matches": [], "total": 0}
    assert search_postings(conn, "   ", "  ") == {"matches": [], "total": 0}


def test_extra_spaces_are_ignored(conn):
    assert ids(search_postings(conn, "  data    analyst ")) == [1, 5, 2]


def test_wildcard_characters_are_plain_text(conn):
    assert ids(search_postings(conn, "100%")) == [6]
    assert ids(search_postings(conn, "%")) == [6]  # not "match everything"
    assert ids(search_postings(conn, company="_")) == [6]  # only the underscore in Under_score
    assert ids(search_postings(conn, "a_a")) == []


def test_accented_letters_match_regardless_of_case(conn):
    assert ids(search_postings(conn, "INGÉNIEUR")) == [7]
    assert ids(search_postings(conn, company="société")) == [7]


def test_a_posting_without_a_company_is_found_by_title_but_not_by_company(conn):
    assert 4 in ids(search_postings(conn, "scientist"))
    assert ids(search_postings(conn, "scientist", "a")) == []
    assert search_postings(conn, "scientist")["matches"][0]["company"] is None


def test_rows_carry_the_details_needed_to_tell_postings_apart(conn):
    first = search_postings(conn, "registered")["matches"][0]
    assert first == {"job_id": 3, "title": "Registered Nurse", "company": "Beta Health",
                     "location": "Austin, TX", "listed": "2024-04-11"}
    missing = search_postings(conn, "analyst", "zeta")["matches"][0]
    assert (missing["location"], missing["listed"]) == (None, None)


def test_only_the_first_matches_are_returned_but_the_total_counts_all(conn):
    conn.executemany("INSERT INTO postings VALUES (?, 'Cashier', 'Shop', 'X', '2024-01-01', 'd')",
                     [(100 + n,) for n in range(40)])
    result = search_postings(conn, "cashier")
    assert len(result["matches"]) == SEARCH_LIMIT == 25
    assert result["total"] == 40
    assert len(search_postings(conn, "cashier", limit=5)["matches"]) == 5


def test_no_matches_gives_an_empty_result(conn):
    assert search_postings(conn, "astronaut") == {"matches": [], "total": 0}


def test_company_label_for_postings_without_a_company():
    assert company_label(None) == COMPANY_NOT_LISTED == "Company not listed"
    assert company_label("Acme Corp") == "Acme Corp"


def test_load_postings_keeps_the_order_given_and_skips_unknown_ids(conn):
    rows = load_postings(conn, [3, 999, 1, 3])
    assert [row["job_id"] for row in rows] == [3, 1]
    assert load_postings(conn, []) == []
