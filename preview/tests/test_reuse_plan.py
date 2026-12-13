"""Which pages of a deck keep the picture they had, and which are drawn."""

from __future__ import annotations

from pptx_live_preview.pages import plan_reuse


def _always(_picture: str) -> bool:
    return True


def test_a_page_with_a_key_the_deck_had_keeps_that_picture_and_the_others_are_drawn() -> None:
    plan = plan_reuse(["b", "x", "a"], ["a", "b", "c"], ["pa", "pb", "pc"], _always)
    assert dict(plan.kept) == {0: "pb", 2: "pa"} and plan.drawn == (1,)


def test_a_page_with_no_key_is_always_drawn() -> None:
    plan = plan_reuse([None, "a"], [None, "a"], ["p0", "pa"], _always)
    assert dict(plan.kept) == {1: "pa"} and plan.drawn == (0,)


def test_a_picture_the_store_no_longer_has_is_drawn_again() -> None:
    plan = plan_reuse(["a", "b"], ["a", "b"], ["pa", "pb"], lambda picture: picture != "pb")
    assert dict(plan.kept) == {0: "pa"} and plan.drawn == (1,)


def test_two_pages_with_one_key_keep_one_picture() -> None:
    plan = plan_reuse(["a", "a"], ["a"], ["pa"], _always)
    assert dict(plan.kept) == {0: "pa", 1: "pa"} and plan.drawn == ()


def test_a_deck_whose_keys_and_pictures_are_not_of_one_length_keeps_nothing() -> None:
    plan = plan_reuse(["a", "b"], ["a"], ["pa", "pb"], _always)
    assert dict(plan.kept) == {} and plan.drawn == (0, 1)


def test_a_deck_that_was_never_drawn_with_keys_keeps_nothing() -> None:
    plan = plan_reuse(["a", "b"], [], [], _always)
    assert dict(plan.kept) == {} and plan.drawn == (0, 1)
