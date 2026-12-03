"""Posting comparison results on the page (TA4-84). Skipped when Streamlit's test runner is unavailable."""

import sqlite3
from contextlib import closing

import pytest

from birdseye.skill_storage import initialize_storage, save_posting_skills
from birdseye.skills_catalog import SKILLS

_CANONICAL = {" ".join(term.casefold().split()): skill.name for skill in SKILLS for term in (skill.name, *skill.aliases)}


def canonical_name(term):
    """The catalog's canonical name for a name or alias, as extraction stores it."""
    return _CANONICAL.get(" ".join(term.casefold().split()))

SAMPLE = [
    (1, "Data Analyst", "Acme Corp", ["SQL", "Python", "Tableau", "AWS"]),
    (2, "Senior Data Analyst", "Beta Health", ["Python", "SQL", "MS Excel"]),
    (3, "Data Scientist", None, ["Python", "Machine Learning", "Amazon Web Services"]),
    (4, "Office Assistant", "Zeta Labs", []),
    (5, "Receptionist", "Eta Co", ["Communication Skills"]),
    (6, "Data Analyst II", "Acme Corp", ["SQL", "Python", "Tableau", "AWS"]),
]


def _comparison_app(database, selected):
    import sqlite3
    from contextlib import closing

    from birdseye.posting_comparison_view import render_posting_comparison

    with closing(sqlite3.connect(database)) as conn:
        render_posting_comparison(conn, selected)


@pytest.fixture
def make_app(tmp_path):
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    path = tmp_path / "postings.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("""CREATE TABLE postings(job_id INTEGER, title TEXT, company_name TEXT,
                        location TEXT, listed_time TEXT, description TEXT)""")
        conn.executemany("INSERT INTO postings VALUES (?, ?, ?, 'Austin, TX', '2024-04-17', 'd')",
                         [(job_id, title, company) for job_id, title, company, _ in SAMPLE])
        conn.commit()
        initialize_storage(conn)
        for job_id, _, _, mentions in SAMPLE:
            save_posting_skills(conn, job_id, {canonical_name(term) for term in mentions})
        conn.commit()
    return lambda selected: AppTest.from_function(_comparison_app, args=(str(path), selected)).run()


def markdown(app):
    return [item.value for item in app.markdown]


def test_fewer_than_two_postings_asks_for_more(make_app):
    for selected in ([], [1]):
        app = make_app(selected)
        assert not app.exception
        assert [info.value for info in app.info] == ["Select 2 to 5 postings above to compare their skills."]
        assert len(app.dataframe) == 0


def test_each_posting_shows_its_title_company_and_skills(make_app):
    app = make_app([1, 2, 3])
    assert not app.exception
    text = markdown(app)
    assert {"**Posting 1**", "**Posting 2**", "**Posting 3**"} <= set(text)
    assert {"Data Analyst", "Senior Data Analyst", "Data Scientist"} <= set(text)
    captions = [caption.value for caption in app.caption]
    assert "Acme Corp" in captions and "Beta Health" in captions and "Company not listed" in captions
    assert "- Amazon Web Services\n- Python\n- SQL\n- Tableau" in text  # "AWS" shown as its standard name


def test_shared_and_unique_skills_are_in_separate_tables(make_app):
    app = make_app([1, 2, 3])
    shared, unique = (frame.value for frame in app.dataframe)
    assert shared["Skill"].tolist() == ["Python", "Amazon Web Services", "SQL"]
    assert shared["Found in"].tolist() == ["3 of 3", "2 of 3", "2 of 3"]
    assert unique["Skill"].tolist() == ["Tableau", "Microsoft Excel", "Machine Learning"]
    assert unique["Found in"].tolist() == ["Only Posting 1", "Only Posting 2", "Only Posting 3"]
    assert "**Skills in two or more postings (3)**" in markdown(app)
    assert "**Skills in only one posting (3)**" in markdown(app)


def test_a_posting_without_skills_is_flagged_and_left_out(make_app):
    app = make_app([1, 2, 4])
    assert [info.value for info in app.info] == ["No skill information is available for this posting."]
    assert any("Left out of the comparison because no skill information is available: Posting 3."
               in caption.value for caption in app.caption)
    shared = app.dataframe[0].value
    assert shared["Skill"].tolist() == ["Python", "SQL"]


def test_two_postings_where_only_one_has_skills_explain_why_there_is_no_comparison(make_app):
    app = make_app([1, 4])
    assert any("At least 2 of the selected postings need skill information" in info.value for info in app.info)
    assert len(app.dataframe) == 0


def test_postings_with_nothing_in_common_say_so(make_app):
    app = make_app([3, 5])
    assert [info.value for info in app.info] == ["No skills are shared by two or more of these postings."]
    assert len(app.dataframe) == 1  # only the "only one posting" table
    assert app.dataframe[0].value["Found in"].tolist() == ["Only Posting 1"] * 3 + ["Only Posting 2"]


def test_postings_with_identical_skills_have_nothing_unique(make_app):
    app = make_app([1, 6])
    assert [info.value for info in app.info] == ["Every skill appears in at least two of these postings."]
    assert len(app.dataframe) == 1
    assert app.dataframe[0].value["Found in"].tolist() == ["2 of 2"] * 4


def test_changing_the_selection_changes_the_comparison(make_app):
    first = make_app([1, 2, 3]).dataframe[0].value["Skill"].tolist()
    after_removing = make_app([1, 2]).dataframe[0].value["Skill"].tolist()
    assert first == ["Python", "Amazon Web Services", "SQL"]
    assert after_removing == ["Python", "SQL"]
