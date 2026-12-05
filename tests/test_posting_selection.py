"""Posting selection rules (TA4-83)."""

import pytest

from birdseye.posting_selection import (
    MAX_POSTINGS, MIN_POSTINGS, add_posting, can_compare, is_full, remove_posting,
)


def test_limits_are_two_to_five():
    assert (MIN_POSTINGS, MAX_POSTINGS) == (2, 5)


def test_postings_are_added_in_order():
    selected, message = add_posting([], 10)
    selected, message = add_posting(selected, 20)
    assert (selected, message) == ([10, 20], None)


def test_a_posting_cannot_be_selected_twice():
    selected, message = add_posting([10, 20], 10)
    assert selected == [10, 20]
    assert message == "That posting is already selected."


def test_a_sixth_posting_is_refused_with_a_message():
    five = [1, 2, 3, 4, 5]
    selected, message = add_posting(five, 6)
    assert selected == five
    assert message == "You can compare up to 5 postings. Remove one to add another."


def test_the_fifth_posting_is_accepted():
    selected, message = add_posting([1, 2, 3, 4], 5)
    assert selected == [1, 2, 3, 4, 5] and message is None


def test_a_duplicate_is_reported_as_a_duplicate_even_when_full():
    assert add_posting([1, 2, 3, 4, 5], 3)[1] == "That posting is already selected."


def test_removing_a_posting_keeps_the_others_in_order_and_makes_room():
    remaining = remove_posting([1, 2, 3, 4, 5], 3)
    assert remaining == [1, 2, 4, 5]
    assert add_posting(remaining, 9) == ([1, 2, 4, 5, 9], None)  # replace = remove, then add


def test_removing_a_posting_that_is_not_selected_changes_nothing():
    assert remove_posting([1, 2], 99) == [1, 2]


def test_the_functions_do_not_change_the_list_they_are_given():
    original = [1, 2]
    add_posting(original, 3)
    remove_posting(original, 1)
    add_posting(original, 1)
    assert original == [1, 2]


@pytest.mark.parametrize("count, comparable, full", [
    (0, False, False), (1, False, False), (2, True, False), (4, True, False), (5, True, True),
])
def test_how_many_postings_are_needed_to_compare(count, comparable, full):
    selected = list(range(count))
    assert can_compare(selected) is comparable
    assert is_full(selected) is full
