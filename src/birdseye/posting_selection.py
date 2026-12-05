"""Rules for choosing postings to compare (TA4-83).

The selection is a list of job ids in the order they were added. These functions never
change the list they are given; they return a new one.
"""

MIN_POSTINGS = 2
MAX_POSTINGS = 5


def add_posting(selected: list[int], job_id: int) -> tuple[list[int], str | None]:
    """Add a posting. Returns (new selection, message); the message is None when it worked.

    A posting that is already selected, or a sixth posting, is refused with a message and
    the selection stays as it was.
    """
    if job_id in selected:
        return list(selected), "That posting is already selected."
    if len(selected) >= MAX_POSTINGS:
        return list(selected), (
            f"You can compare up to {MAX_POSTINGS} postings. Remove one to add another."
        )
    return [*selected, job_id], None


def remove_posting(selected: list[int], job_id: int) -> list[int]:
    """Take a posting out of the selection. A posting that isn't selected changes nothing."""
    return [selected_id for selected_id in selected if selected_id != job_id]


def is_full(selected: list[int]) -> bool:
    """True when no more postings can be added."""
    return len(selected) >= MAX_POSTINGS


def can_compare(selected: list[int]) -> bool:
    """True when enough postings are selected for a comparison."""
    return MIN_POSTINGS <= len(selected) <= MAX_POSTINGS
