"""Compare the skills of two to five selected postings (TA4-84).

Skill names are the catalog's canonical names as stored in posting_skills, so equivalent
names ("AWS", "Amazon Web Services") are already one skill. A skill is shared if it appears in
two or more of the compared postings; otherwise it appears in only one. A posting with no
skill information is shown but left out of the comparison, because it would make every other
posting's skills look unique.
"""

import sqlite3
from collections.abc import Iterable, Mapping

from birdseye.posting_search import load_postings
from birdseye.skill_summary import MissingSkillTables

CHECK = "✓"


def posting_label(position: int) -> str:
    """The name used for the posting in the position-th place (1 to 5) of the selection."""
    return f"Posting {position}"


def load_posting_skills(conn: sqlite3.Connection, job_ids: Iterable[int]) -> dict[int, list[str]]:
    """Canonical skill names for each posting, alphabetical. A posting with none maps to []."""
    tables = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if not {"skills", "posting_skills"} <= tables:
        raise MissingSkillTables("Run skill extraction on the selected database before comparing postings.")
    result: dict[int, list[str]] = {}
    for job_id in dict.fromkeys(job_ids):
        names = [name for (name,) in conn.execute(
            "SELECT s.name FROM posting_skills AS ps JOIN skills AS s ON s.skill_id = ps.skill_id "
            "WHERE ps.job_id = ?", (job_id,))]
        result[job_id] = sorted(set(names), key=lambda name: (name.casefold(), name))
    return result


def compare_postings(postings: list[dict], skills_by_job: Mapping[int, list[str]]) -> dict:
    """Group the skills of the given postings (in selection order) into shared and unique.

    Returns:
      postings        each posting dict plus "label" ("Posting 1"...) and "skills"
      without_skills  labels of postings with no skill information (left out of the comparison)
      compared        how many postings were compared
      can_compare     True when at least two postings have skills
      shared          skills in two or more compared postings: {skill, count, labels, in_all},
                      most postings first, then alphabetical
      unique          skills in only one compared posting: {skill, label}, grouped by posting
                      in selection order, then alphabetical
    """
    described = []
    for position, posting in enumerate(postings, 1):
        skills = sorted(set(skills_by_job.get(posting["job_id"], [])), key=lambda name: (name.casefold(), name))
        described.append({**posting, "label": posting_label(position), "skills": skills})
    usable = [posting for posting in described if posting["skills"]]
    can_compare = len(usable) >= 2

    holders: dict[str, list[str]] = {}
    for posting in usable:
        for skill in posting["skills"]:
            holders.setdefault(skill, []).append(posting["label"])
    shared, unique = [], []
    if can_compare:
        shared = sorted(
            ({"skill": skill, "count": len(labels), "labels": labels, "in_all": len(labels) == len(usable)}
             for skill, labels in holders.items() if len(labels) >= 2),
            key=lambda row: (-row["count"], row["skill"].casefold(), row["skill"]),
        )
        order = {posting["label"]: index for index, posting in enumerate(usable)}
        unique = sorted(
            ({"skill": skill, "label": labels[0]} for skill, labels in holders.items() if len(labels) == 1),
            key=lambda row: (order[row["label"]], row["skill"].casefold(), row["skill"]),
        )
    return {
        "postings": described,
        "without_skills": [posting["label"] for posting in described if not posting["skills"]],
        "compared": len(usable),
        "can_compare": can_compare,
        "shared": shared,
        "unique": unique,
    }


def build_comparison(conn: sqlite3.Connection, job_ids: list[int]) -> dict:
    """Load the selected postings and their skills from the database and compare them."""
    postings = load_postings(conn, job_ids)
    return compare_postings(postings, load_posting_skills(conn, [p["job_id"] for p in postings]))


def shared_rows(result: Mapping) -> list[dict]:
    """Table rows for shared skills: Skill, one column per posting (a check mark), Found in."""
    labels = [posting["label"] for posting in result["postings"]]
    return [
        {"Skill": row["skill"], **{label: CHECK if label in row["labels"] else "" for label in labels},
         "Found in": f"{row['count']} of {result['compared']}"}
        for row in result["shared"]
    ]


def unique_rows(result: Mapping) -> list[dict]:
    """Table rows for skills in only one posting: Skill, one column per posting, Found in."""
    labels = [posting["label"] for posting in result["postings"]]
    return [
        {"Skill": row["skill"], **{label: CHECK if label == row["label"] else "" for label in labels},
         "Found in": f"Only {row['label']}"}
        for row in result["unique"]
    ]
