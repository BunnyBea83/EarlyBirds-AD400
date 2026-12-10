"""Skill, tool and technology tabs on the page (TA4-77). Skipped when Streamlit's test runner is unavailable."""

import pytest

SUMMARY = {
    "total_postings": 4,
    "skill": [{"name": "Communication", "posting_count": 1}],
    "tool": [{"name": "Tableau", "posting_count": 2}, {"name": "Microsoft Excel", "posting_count": 1}],
    "technology": [{"name": "Python", "posting_count": 3}, {"name": "SQL", "posting_count": 1}],
    "unmapped": [],
}
EMPTY = {"total_postings": 0, "skill": [], "tool": [], "technology": [], "unmapped": []}


def _summary_app(summary):
    from birdseye.skill_kind_view import render_kind_summary

    render_kind_summary(summary)


@pytest.fixture
def make_app():
    pytest.importorskip("streamlit.testing.v1")
    from streamlit.testing.v1 import AppTest

    return lambda summary: AppTest.from_function(_summary_app, args=(summary,)).run()


def test_there_are_three_tabs_in_order(make_app):
    app = make_app(SUMMARY)
    assert not app.exception
    assert [tab.label for tab in app.tabs] == ["Skills", "Tools", "Technologies"]


def test_each_tab_lists_names_and_posting_counts_highest_first(make_app):
    app = make_app(SUMMARY)
    frames = [frame.value for frame in app.dataframe]
    assert [list(frame.columns) for frame in frames] == [["Name", "Postings"]] * 3
    assert frames[0].values.tolist() == [["Communication", 1]]
    assert frames[1].values.tolist() == [["Tableau", 2], ["Microsoft Excel", 1]]
    assert frames[2].values.tolist() == [["Python", 3], ["SQL", 1]]
    assert len(app.info) == 0


def test_no_data_shows_a_message_in_each_tab(make_app):
    app = make_app(EMPTY)
    assert not app.exception
    assert [info.value for info in app.info] == [
        "No skills were found in the job postings yet.",
        "No tools were found in the job postings yet.",
        "No technologies were found in the job postings yet.",
    ]
    assert len(app.dataframe) == 0


def test_only_the_tab_without_data_shows_a_message(make_app):
    app = make_app({**SUMMARY, "skill": []})
    assert [info.value for info in app.info] == ["No skills were found in the job postings yet."]
    assert len(app.dataframe) == 2


def test_items_without_a_tab_are_mentioned(make_app):
    app = make_app({**SUMMARY, "unmapped": ["Underwater Basket Weaving"]})
    assert any("Underwater Basket Weaving" in caption.value for caption in app.caption)
