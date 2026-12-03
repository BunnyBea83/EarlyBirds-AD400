"""Most requested skills, tools and technologies, counted by posting (TA4-76).

Each item's count is the number of postings that mention it, counted once per posting
(posting_skills has one row per posting and skill, and COUNT(DISTINCT job_id) guards
against repeats). Names are the catalog's canonical names, so "AWS" and "Amazon Web
Services" are one item. Every list is sorted by posting count, highest first, with ties
alphabetical. The counts can be checked with a plain SQL query on posting_skills.
"""

import sqlite3
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

from birdseye.skill_kinds import KINDS, kind_of
from birdseye.skill_summary import MissingSkillTables


def sort_counts(counts: Mapping[str, int]) -> list[dict]:
    """Turn {name: posting count} into rows sorted by count, highest first, ties alphabetical."""
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold(), item[0]))
    return [{"name": name, "posting_count": count} for name, count in ordered]


def split_by_kind(counts: Mapping[str, int]) -> dict:
    """Sort canonical names into the three summaries.

    Returns {"skill": rows, "tool": rows, "technology": rows, "unmapped": names}. A name
    with no kind yet (a skill added to the database but not to skill_kinds) is not shown in
    any summary; it is listed under "unmapped" so the page can say so instead of hiding it.
    """
    grouped: dict[str, dict[str, int]] = {kind: {} for kind in KINDS}
    unmapped = []
    for name, count in counts.items():
        kind = kind_of(name)
        if kind is None:
            unmapped.append(name)
        else:
            grouped[kind][name] = count
    result = {kind: sort_counts(grouped[kind]) for kind in KINDS}
    result["unmapped"] = sorted(unmapped, key=lambda name: (name.casefold(), name))
    return result


def kind_summary(conn: sqlite3.Connection) -> dict:
    """Read posting counts from the database and return the three summaries.

    Adds "total_postings": every row in postings, including postings with no skills.
    Raises MissingSkillTables if skill extraction has not been run.
    """
    tables = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if not {"postings", "skills", "posting_skills"} <= tables:
        raise MissingSkillTables("Run skill extraction on the selected database before opening the dashboard.")
    counts = dict(conn.execute("""
        SELECT s.name, COUNT(DISTINCT ps.job_id)
        FROM posting_skills AS ps
        JOIN postings AS p ON p.job_id = ps.job_id
        JOIN skills AS s ON s.skill_id = ps.skill_id
        GROUP BY s.skill_id
    """))
    summary = split_by_kind(counts)
    summary["total_postings"] = conn.execute("SELECT COUNT(*) FROM postings").fetchone()[0]
    return summary


def load_kind_summary(database) -> dict:
    """Open the database read-only and return kind_summary()."""
    with closing(sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro", uri=True)) as conn:
        return kind_summary(conn)
