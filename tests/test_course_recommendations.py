from contextlib import closing
from pathlib import Path

from streamlit.testing.v1 import AppTest

from birdseye import accounts, auth_view, course_recommendations_view, profiles
from birdseye.course_catalog import COURSES
from birdseye.course_recommendations import rank_courses

APP = Path(__file__).resolve().parents[1] / "app.py"
SQL_COURSE = "SQL for Data Analysis"
VISUALIZATION_COURSE = "Data Visualization for Data Analysts and Analytics"


def test_rank_courses_uses_normalized_distinct_matches_and_excludes_known_skills():
    results = rank_courses(
        COURSES,
        skills=["python", " microsoft excel "],
        interests=["Analytics", " analytics ", " Databases "],
        career_goal="Data Analyst",
        role_skills=["SQL", "Data Visualization", "Python", "Microsoft Excel"],
    )

    assert [result.course.title for result in results] == [SQL_COURSE, VISUALIZATION_COURSE]
    assert results[0].relevance == 4
    assert "Build skills for Data Analyst: SQL." in results[0].reasons
    assert "Matches your interests: Analytics, Databases." in results[0].reasons


def test_dashboard_refreshes_recommendations_when_learning_profile_changes(monkeypatch):
    app = AppTest.from_file(str(APP)).run()
    app.sidebar.checkbox[0].check().run()
    assert not app.exception
    assert any("Complete your learning profile" in message.value for message in app.info)

    app.multiselect(key="demo-skills").set_value(["Python"]).run()
    assert SQL_COURSE in [element.value for element in app.text]
    assert "Python Essential Training" not in [element.value for element in app.text]
    assert app.selectbox(key="target-role").value is None
    assert app.multiselect(key="learning-interests").value == []

    app.selectbox(key="target-role").select("Data Analyst")
    app.multiselect(key="learning-interests").set_value(["Analytics", "Databases"]).run()
    assert not app.exception
    titles = [element.value for element in app.text]
    assert titles.index(SQL_COURSE) < titles.index(VISUALIZATION_COURSE)
    assert any("Build skills for Data Analyst: SQL." in value for value in titles)
    assert any(element.value == "LinkedIn Learning" for element in app.caption)
    assert any(
        element.proto.url == "https://www.linkedin.com/learning/sql-for-data-analysis-22645200"
        for element in app.get("link_button")
    )

    app.multiselect(key="demo-skills").set_value(["Python", "Data visualization"]).run()
    assert VISUALIZATION_COURSE not in [element.value for element in app.text]

    app.selectbox(key="target-role").select("Marketing Manager")
    app.multiselect(key="learning-interests").set_value(["Research"]).run()
    assert "Market Research Foundations" in [element.value for element in app.text]
    assert SQL_COURSE not in [element.value for element in app.text]

    monkeypatch.setattr(course_recommendations_view, "COURSES", COURSES[:1])
    app.selectbox(key="target-role").select("Registered Nurse")
    app.run()
    assert not app.exception
    assert any("No courses match" in message.value for message in app.info)



def test_dashboard_recommends_from_saved_skills_on_first_load(monkeypatch, tmp_path):
    monkeypatch.setenv("BIRDSEYE_ACCOUNTS_DB", str(tmp_path / "accounts.db"))
    monkeypatch.setattr(accounts, "SCRYPT_N", 2**10)
    with closing(accounts.connect()) as conn:
        user = accounts.create_user(conn, "Jane", "Doe", "jane@example.com", "password1")
        profiles.add_skill(conn, user.user_id, "Python", source="resume")

    app = AppTest.from_file(str(APP))
    app.session_state[auth_view.USER_KEY] = (user.user_id, user.email)
    app.run()
    app.sidebar.checkbox[0].check().run()

    assert not app.exception
    assert app.multiselect(key="demo-skills").value == []
    assert app.multiselect(key="learning-interests").value == []
    assert SQL_COURSE in [element.value for element in app.text]
    assert "Python Essential Training" not in [element.value for element in app.text]
