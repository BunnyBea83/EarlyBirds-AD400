"""Posting search and selection on the page (TA4-83). Skipped when Streamlit's test runner is unavailable."""

import sqlite3
from contextlib import closing

import pytest

POSTINGS = [
    (1, "Data Analyst", "Acme Corp"), (2, "Senior Data Analyst", "Beta Health"),
    (3, "Registered Nurse", "Beta Health"), (4, "Data Scientist", None),
    (5, "Marketing Manager", "Acme Corp"), (6, "Sales Analyst", "Zeta Labs"),
    (7, "Financial Analyst", "Eta Bank"),
]


def _picker_app(database):
    import sqlite3
    from contextlib import closing

    from birdseye.posting_picker_view import render_posting_picker

    with closing(sqlite3.connect(database)) as conn:
        st_selected = render_posting_picker(conn)
    import streamlit as st

    st.session_state["test-returned"] = st_selected


@pytest.fixture
def make_app(tmp_path):
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    path = tmp_path / "postings.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("""CREATE TABLE postings(job_id INTEGER, title TEXT, company_name TEXT,
                        location TEXT, listed_time TEXT, description TEXT)""")
        conn.executemany("INSERT INTO postings VALUES (?, ?, ?, 'Austin, TX', '2024-04-17', 'd')", POSTINGS)
        conn.commit()
    return lambda: AppTest.from_function(_picker_app, args=(str(path),)).run()


def search(app, title="", company=""):
    app.text_input(key="compare-title").set_value(title)
    app.text_input(key="compare-company").set_value(company)
    return app.run()


def button(app, key):
    return next(item for item in app.button if item.key == key)


def test_the_page_starts_with_a_prompt_and_nothing_selected(make_app):
    app = make_app()
    assert not app.exception
    assert [header.value for header in app.header] == ["Compare job postings"]
    assert "Selected postings (0 of 5)" in [sub.value for sub in app.subheader]
    assert app.session_state["test-returned"] == []
    assert not [item for item in app.button]


def test_searching_lists_matches_with_add_buttons(make_app):
    app = search(make_app(), "analyst")
    assert sorted(item.key for item in app.button) == ["add-1", "add-2", "add-6", "add-7"]
    assert any("4 matching postings" in caption.value for caption in app.caption)


def test_a_search_with_no_matches_says_so(make_app):
    app = search(make_app(), "astronaut")
    assert [info.value for info in app.info] == ["No postings match that search. Try fewer or different words."]


def test_adding_a_posting_selects_it_and_shows_it_in_the_list(make_app):
    app = search(make_app(), "nurse")
    button(app, "add-3").click()
    app.run()
    assert app.session_state["test-returned"] == [3]
    assert "Selected postings (1 of 5)" in [sub.value for sub in app.subheader]
    assert button(app, "remove-3")
    assert button(app, "add-3").disabled and button(app, "add-3").label == "Added"  # no duplicate possible


def test_a_posting_without_a_company_says_so(make_app):
    app = search(make_app(), "scientist")
    assert any("Company not listed" in markdown.value for markdown in app.markdown)


def test_at_most_five_postings_can_be_selected(make_app):
    app = search(make_app(), "a")  # titles containing an "a": postings 1, 2, 4, 5, 6 and 7
    assert sorted(item.key for item in app.button) == [f"add-{n}" for n in (1, 2, 4, 5, 6, 7)]
    for job_id in (1, 2, 4, 5, 6):
        button(app, f"add-{job_id}").click()
        app.run()
    assert app.session_state["test-returned"] == [1, 2, 4, 5, 6]
    assert any("Remove one to add another" in caption.value for caption in app.caption)
    assert button(app, "add-7").disabled


def test_removing_a_posting_makes_room_to_replace_it(make_app):
    app = search(make_app(), "a")
    for job_id in (1, 2, 4, 5, 6):
        button(app, f"add-{job_id}").click()
        app.run()
    button(app, "remove-4").click()
    app.run()
    assert app.session_state["test-returned"] == [1, 2, 5, 6]
    button(app, "add-7").click()
    app.run()
    assert app.session_state["test-returned"] == [1, 2, 5, 6, 7]


def test_one_selected_posting_asks_for_another(make_app):
    app = search(make_app(), "nurse")
    button(app, "add-3").click()
    app.run()
    assert any("Add at least 2 postings" in caption.value for caption in app.caption)