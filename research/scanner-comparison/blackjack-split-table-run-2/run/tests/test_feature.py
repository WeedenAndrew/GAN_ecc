import itertools
from decimal import Decimal
from fractions import Fraction

import pytest

from feature import can_split, split_result

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
TEN_VALUES = ["10", "J", "Q", "K"]
OUTCOMES = ["win", "push", "lose"]


# Fixed examples from the specification

@pytest.mark.parametrize(
    "args, expected",
    [
        ((["8", "8"],), True),
        ((["10", "10"],), True),
        ((["K", "Q"],), False),
        ((["A", "A"],), True),
        ((["8", "8", "8"],), False),
        ((["8", "8"], 3), True),
        ((["8", "8"], 4), False),
        ((["A", "A"], 2, True), False),
    ],
)
def test_can_split_examples(args, expected):
    assert can_split(*args) is expected


@pytest.mark.parametrize(
    "args",
    [
        (["8"],),
        (["8", "8"], 0),
        (["8", "8"], True),
        (["8", "8"], 1, True),
    ],
)
def test_can_split_error_examples(args):
    with pytest.raises(ValueError):
        can_split(*args)


@pytest.mark.parametrize(
    "bet, outcome, expected",
    [
        (100, "win", 100),
        (100, "push", 0),
        (25, "lose", -25),
        (1, "win", 1),
    ],
)
def test_split_result_examples(bet, outcome, expected):
    result = split_result(bet, outcome)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    "bet, outcome",
    [
        (0, "win"),
        (True, "win"),
        (100, "blackjack"),
        (100, "Win"),
    ],
)
def test_split_result_error_examples(bet, outcome):
    with pytest.raises(ValueError):
        split_result(bet, outcome)


# can_split: matching ranks

@pytest.mark.parametrize("rank", RANKS)
def test_every_matching_pair_splits(rank):
    assert can_split([rank, rank]) is True


@pytest.mark.parametrize("first, second", list(itertools.permutations(RANKS, 2)))
def test_mismatched_pair_does_not_split(first, second):
    assert can_split([first, second]) is False


@pytest.mark.parametrize("first, second", list(itertools.permutations(TEN_VALUES, 2)))
def test_different_ten_value_cards_do_not_split(first, second):
    assert can_split([first, second]) is False


def test_ten_pair_splits_but_ten_jack_does_not():
    assert can_split(["10", "10"]) is True
    assert can_split(["10", "J"]) is False


def test_equal_strings_that_are_distinct_objects_split():
    first = "".join(["1", "0"])
    second = "".join(["1", "0"])
    assert can_split([first, second]) is True


# can_split: card count

@pytest.mark.parametrize("ranks", [[], ["8"], ["A"]])
def test_fewer_than_two_cards_raises(ranks):
    with pytest.raises(ValueError):
        can_split(ranks)


@pytest.mark.parametrize(
    "ranks",
    [
        ["8", "8", "8"],
        ["8", "8", "2"],
        ["2", "8", "8"],
        ["A", "A", "A"],
        ["2", "3", "4"],
        ["8", "8", "8", "8"],
        ["2"] * 11,
    ],
)
def test_three_or_more_cards_does_not_split(ranks):
    assert can_split(ranks) is False


# can_split: hands

@pytest.mark.parametrize("hands", [1, 2, 3])
def test_hands_below_limit_may_split(hands):
    assert can_split(["8", "8"], hands) is True


def test_hands_at_limit_may_not_split():
    assert can_split(["8", "8"], 4) is False


@pytest.mark.parametrize("hands", [-100, -1, 0, 5, 6, 100])
def test_hands_out_of_range_raises(hands):
    with pytest.raises(ValueError):
        can_split(["8", "8"], hands)


@pytest.mark.parametrize(
    "hands",
    [True, False, 1.0, 2.0, 4.0, 2.5, "1", "2", None, Decimal(2), Fraction(2, 1), [2]],
)
def test_hands_not_int_raises(hands):
    with pytest.raises(ValueError):
        can_split(["8", "8"], hands)


@pytest.mark.parametrize("hands", [0, 5, True])
def test_bad_hands_raises_even_when_hand_cannot_split(hands):
    with pytest.raises(ValueError):
        can_split(["K", "Q"], hands)


def test_mismatched_pair_at_hand_limit_does_not_split():
    assert can_split(["K", "Q"], 4) is False


# can_split: split_aces

def test_unsplit_aces_may_split_once():
    assert can_split(["A", "A"], 1, False) is True


@pytest.mark.parametrize("hands", [2, 3, 4])
def test_split_aces_may_not_split_again(hands):
    assert can_split(["A", "A"], hands, True) is False


@pytest.mark.parametrize("hands", [2, 3, 4])
def test_split_aces_true_always_false(hands):
    assert can_split(["8", "8"], hands, True) is False


@pytest.mark.parametrize("hands", [2, 3])
def test_split_aces_false_allows_non_ace_resplit(hands):
    assert can_split(["8", "8"], hands, False) is True


@pytest.mark.parametrize("ranks", [["A", "A"], ["8", "8"], ["K", "Q"]])
def test_split_aces_true_with_one_hand_raises(ranks):
    with pytest.raises(ValueError):
        can_split(ranks, 1, True)


def test_split_aces_true_with_default_hands_raises():
    with pytest.raises(ValueError):
        can_split(["A", "A"], split_aces=True)


@pytest.mark.parametrize("hands", [0, 5])
def test_split_aces_true_with_hands_out_of_range_raises(hands):
    with pytest.raises(ValueError):
        can_split(["A", "A"], hands, True)


@pytest.mark.parametrize(
    "split_aces", [0, 1, None, "True", "False", "", 0.0, 1.0, [], [True]]
)
@pytest.mark.parametrize("hands", [1, 2])
def test_split_aces_not_bool_raises(hands, split_aces):
    with pytest.raises(ValueError):
        can_split(["8", "8"], hands, split_aces)


def test_can_split_keyword_arguments():
    assert can_split(ranks=["8", "8"], hands=2, split_aces=False) is True
    assert can_split(ranks=["A", "A"], hands=2, split_aces=True) is False


# can_split: invalid ranks

@pytest.mark.parametrize(
    "ranks",
    [
        None,
        "88",
        "AA",
        ("8", "8"),
        {"8", "9"},
        {"8": 1, "9": 2},
        8,
        iter(["8", "8"]),
    ],
)
def test_ranks_not_a_list_raises(ranks):
    with pytest.raises(ValueError):
        can_split(ranks)


@pytest.mark.parametrize(
    "bad",
    [
        "a", "j", "q", "k", "0", "1", "11", "T", "", " ", " 8", "8 ", "08",
        "8S", "Ace", "AA", 8, 10, 8.0, None, True, b"8", ["8"], {},
    ],
)
def test_invalid_rank_raises_in_any_position(bad):
    for ranks in (["8", bad], [bad, "8"], [bad, bad]):
        with pytest.raises(ValueError):
            can_split(ranks)


@pytest.mark.parametrize(
    "ranks, hands, split_aces",
    [
        (["8", "8", "x"], 1, False),
        (["x", "x"], 4, False),
        (["a", "a"], 2, True),
    ],
)
def test_invalid_rank_raises_even_when_result_would_be_false(ranks, hands, split_aces):
    with pytest.raises(ValueError):
        can_split(ranks, hands, split_aces)


# can_split: no side effects

@pytest.mark.parametrize(
    "ranks",
    [["8", "8"], ["Q", "K"], ["K", "2"], ["9", "3", "K"], ["A", "A"]],
)
def test_callers_list_is_not_modified(ranks):
    original = list(ranks)
    can_split(ranks)
    can_split(ranks, 4)
    can_split(ranks, 2, True)
    assert ranks == original


@pytest.mark.parametrize("ranks", [["8"], ["Q", "x"], ["K", "9", "a"]])
def test_callers_list_is_not_modified_on_error(ranks):
    original = list(ranks)
    with pytest.raises(ValueError):
        can_split(ranks)
    assert ranks == original


def test_repeated_calls_do_not_depend_on_earlier_calls():
    for _ in range(10):
        assert can_split(["8", "8"]) is True
        assert can_split(["A", "A"], 2, True) is False
        assert can_split(["A", "A"]) is True


# split_result

@pytest.mark.parametrize("bet", [1, 2, 3, 5, 25, 100, 101, 10**30 + 1])
def test_split_result_pays_even_money(bet):
    results = [split_result(bet, outcome) for outcome in OUTCOMES]
    assert results == [bet, 0, -bet]
    assert all(type(result) is int for result in results)


def test_split_result_keyword_arguments():
    assert split_result(bet=10, outcome="lose") == -10


@pytest.mark.parametrize("bet", [0, -1, -2, -100])
@pytest.mark.parametrize("outcome", OUTCOMES)
def test_non_positive_bet_raises(bet, outcome):
    with pytest.raises(ValueError):
        split_result(bet, outcome)


@pytest.mark.parametrize(
    "bet",
    [
        True, False, 1.0, 100.0, 1.5, 0.5, "100", None,
        Decimal(100), Fraction(100, 1), [100],
    ],
)
@pytest.mark.parametrize("outcome", OUTCOMES)
def test_non_int_bet_raises(bet, outcome):
    with pytest.raises(ValueError):
        split_result(bet, outcome)


@pytest.mark.parametrize(
    "outcome",
    [
        "blackjack", "Blackjack", "Win", "WIN", "Push", "PUSH", "Lose", "LOSE",
        "loss", "won", "draw", "", " win", "win ", "double", None, 1, 0, True,
        b"win", ["win"], {},
    ],
)
def test_invalid_outcome_raises(outcome):
    with pytest.raises(ValueError):
        split_result(100, outcome)
