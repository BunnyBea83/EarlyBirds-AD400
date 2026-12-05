"""Search job postings by title and company (TA4-83).

Reads the cleaned `postings` table only. Matching ignores letter case and matches part
of a word, so "analyst" finds "Senior Data Analyst". The text is searched as typed:
characters such as % and _ have no special meaning.
"""

import sqlite3
from collections.abc import Iterable

SEARCH_LIMIT = 25
COMPANY_NOT_LISTED = "Company not listed"

_COLUMNS = "job_id, title, company_name, location, listed_time"


def _fold(value) -> str:
    """Lower-case text for matching, handling accents and empty values."""
    return str(value).casefold() if value else ""


def _row(row) -> dict:
    job_id, title, company, location, listed = row
    return {"job_id": job_id, "title": title, "company": company or None,
            "location": location or None, "listed": listed or None}


def company_label(company: str | None) -> str:
    """The company name for display, or a plain note for postings without one."""
    return company or COMPANY_NOT_LISTED


def search_postings(conn: sqlite3.Connection, title: str = "", company: str = "",
                    limit: int = SEARCH_LIMIT) -> dict:
    """Find postings whose title contains `title` and whose company contains `company`.

    Either box may be empty; with both empty nothing is searched (there are over 100,000
    postings) and no matches are returned. Returns {"matches": rows, "total": count of all
    matches}, with at most `limit` rows, sorted by title, then company, then job_id. Each row
    has job_id, title, company (None if the posting has none), location and listed.
    """
    title, company = _fold(" ".join(title.split())), _fold(" ".join(company.split()))
    if not title and not company:
        return {"matches": [], "total": 0}
    conn.create_function("birdseye_fold", 1, _fold, deterministic=True)
    conditions, params = [], []
    if title:
        conditions.append("instr(birdseye_fold(title), ?) > 0")
        params.append(title)
    if company:
        conditions.append("instr(birdseye_fold(company_name), ?) > 0")
        params.append(company)
    where = " AND ".join(conditions)
    total = conn.execute(f"SELECT COUNT(*) FROM postings WHERE {where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM postings WHERE {where} "
        "ORDER BY title COLLATE NOCASE, company_name COLLATE NOCASE, job_id LIMIT ?",
        [*params, limit],
    ).fetchall()
    return {"matches": [_row(row) for row in rows], "total": total}


def load_postings(conn: sqlite3.Connection, job_ids: Iterable[int]) -> list[dict]:
    """The postings with these ids, in the order given. Unknown ids are skipped."""
    found = {}
    for job_id in dict.fromkeys(job_ids):
        row = conn.execute(f"SELECT {_COLUMNS} FROM postings WHERE job_id = ?", (job_id,)).fetchone()
        if row:
            found[job_id] = _row(row)
    return list(found.values())
