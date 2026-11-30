import inspect
import itertools

import pytest

from feature import can_double, doubled_result

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
TENS = ["10", "J", "Q", "K"]
ALL_PAIRS = list(itertools.product(RANKS, repeat=2))


def is_natural(first, second):
    return (first == "A" and second in TENS) or (second == "A" and first in TENS)


@pytest.mark.parametrize(
    "args, expected",
    [
        ((["5", "6"],), True),
        ((["10", "7"],), True),
        ((["5", "3", "2"],), False),
        ((["A", "K"],), False),
        ((["K", "A"], True), True),
        ((["A", "9"], True, True), False),
    ],
)
def test_can_double_spec_examples(args, expected):
    assert can_double(*args) is expected


@pytest.mark.parametrize(
    "args",
    [
        (["9"],),
        (["a", "9"],),
        (["9", "9"], False, True),
    ],
)
def test_can_double_spec_error_examples(args):
    with pytest.raises(ValueError):
        can_double(*args)


@pytest.mark.parametrize("first, second", ALL_PAIRS)
def test_two_cards_before_split_only_naturals_refused(first, second):
    expected = not is_natural(first, second)
    assert can_double([first, second]) is expected
    assert can_double([first, second], False, False) is expected


@pytest.mark.parametrize("first, second", ALL_PAIRS)
def test_two_cards_after_split_may_double(first, second):
    assert can_double([first, second], True) is True
    assert can_double([first, second], True, False) is True


@pytest.mark.parametrize("first, second", ALL_PAIRS)
def test_split_aces_never_double(first, second):
    assert can_double([first, second], True, True) is False


@pytest.mark.parametrize("ten", TENS)
def test_natural_in_both_orders(ten):
    assert can_double(["A", ten]) is False
    assert can_double([ten, "A"]) is False
    assert can_double(["A", ten], True) is True
    assert can_double([ten, "A"], True) is True


def test_unsplit_pair_of_aces_may_double():
    assert can_double(["A", "A"]) is True


@pytest.mark.parametrize(
    "ranks",
    [
        ["5", "3", "3"],
        ["2", "2", "2"],
        ["A", "K", "2"],
        ["A", "A", "9"],
        ["K", "Q", "J"],
        ["2", "2", "2", "2"],
        ["A"] * 11,
    ],
)
@pytest.mark.parametrize(
    "after_split, split_aces",
    [(False, False), (True, False), (True, True)],
)
def test_three_or_more_cards_cannot_double(ranks, after_split, split_aces):
    assert can_double(ranks, after_split, split_aces) is False


def test_keyword_arguments():
    assert can_double(ranks=["A", "K"], after_split=True) is True
    assert can_double(["A", "K"], after_split=False) is False
    assert can_double(["A", "9"], after_split=True, split_aces=True) is False
    assert can_double(["A", "9"], split_aces=False) is True


def test_can_double_signature():
    params = inspect.signature(can_double).parameters
    assert list(params) == ["ranks", "after_split", "split_aces"]
    assert params["ranks"].default is inspect.Parameter.empty
    assert params["after_split"].default is False
    assert params["split_aces"].default is False


def test_doubled_result_signature():
    params = inspect.signature(doubled_result).parameters
    assert list(params) == ["bet", "outcome"]
    assert all(p.default is inspect.Parameter.empty for p in params.values())


@pytest.mark.parametrize(
    "ranks",
    [
        None,
        ("5", "6"),
        "59",
        "A9",
        "",
        {"5", "6"},
        {"5": 1, "6": 2},
        56,
    ],
)
def test_ranks_must_be_a_list(ranks):
    with pytest.raises(ValueError):
        can_double(ranks)


def test_ranks_generator_refused():
    with pytest.raises(ValueError):
        can_double(rank for rank in ["5", "6"])


@pytest.mark.parametrize("ranks", [[], ["A"], ["9"], ["K"]])
@pytest.mark.parametrize(
    "after_split, split_aces",
    [(False, False), (True, False), (True, True)],
)
def test_fewer_than_two_cards_refused(ranks, after_split, split_aces):
    with pytest.raises(ValueError):
        can_double(ranks, after_split, split_aces)


@pytest.mark.parametrize(
    "bad",
    [
        "a",
        "j",
        "q",
        "k",
        "1",
        "0",
        "11",
        "T",
        "B",
        "",
        " A",
        "A ",
        "10 ",
        "AS",
        "Ace",
        5,
        10,
        2.0,
        None,
        True,
        ["A"],
        {"A": 1},
    ],
)
def test_invalid_rank_refused_in_any_position(bad):
    for ranks in (
        [bad, "9"],
        ["9", bad],
        [bad, "9", "2"],
        ["9", "2", bad],
    ):
        with pytest.raises(ValueError):
            can_double(ranks)


def test_invalid_rank_refused_even_when_split_aces():
    with pytest.raises(ValueError):
        can_double(["A", "x"], True, True)


@pytest.mark.parametrize("flag", [0, 1, None, "True", "False", "", 1.0, 0.0, []])
@pytest.mark.parametrize("ranks", [["5", "6"], ["5", "3", "2"]])
def test_after_split_must_be_bool(ranks, flag):
    with pytest.raises(ValueError):
        can_double(ranks, flag)


@pytest.mark.parametrize("flag", [0, 1, None, "True", "False", "", 1.0, 0.0, []])
@pytest.mark.parametrize("after_split", [False, True])
@pytest.mark.parametrize("ranks", [["5", "6"], ["5", "3", "2"]])
def test_split_aces_must_be_bool(ranks, after_split, flag):
    with pytest.raises(ValueError):
        can_double(ranks, after_split, flag)


@pytest.mark.parametrize(
    "ranks",
    [["9", "9"], ["A", "9"], ["A", "K"], ["5", "3", "2"]],
)
def test_split_aces_without_after_split_refused(ranks):
    with pytest.raises(ValueError):
        can_double(ranks, False, True)
    with pytest.raises(ValueError):
        can_double(ranks, split_aces=True)


@pytest.mark.parametrize(
    "ranks, after_split, split_aces",
    [
        (["6", "5"], False, False),
        (["K", "A"], False, False),
        (["K", "A"], True, False),
        (["A", "9"], True, True),
        (["5", "3", "2"], False, False),
    ],
)
def test_callers_list_not_modified(ranks, after_split, split_aces):
    original = list(ranks)
    passed = list(ranks)
    first = can_double(passed, after_split, split_aces)
    second = can_double(passed, after_split, split_aces)
    assert passed == original
    assert first is second


@pytest.mark.parametrize("ranks", [["9"], ["K", "x"], ["Q", "5", "a"]])
def test_callers_list_not_modified_on_error(ranks):
    original = list(ranks)
    with pytest.raises(ValueError):
        can_double(ranks)
    assert ranks == original


@pytest.mark.parametrize(
    "bet, outcome, expected",
    [
        (100, "win", 200),
        (100, "push", 0),
        (25, "lose", -50),
        (1, "win", 2),
        (1, "push", 0),
        (1, "lose", -2),
        (2, "win", 4),
        (2, "push", 0),
        (2, "lose", -4),
        (3, "win", 6),
        (3, "lose", -6),
        (10**30 + 1, "win", 2 * 10**30 + 2),
        (10**30 + 1, "push", 0),
        (10**30 + 1, "lose", -2 * 10**30 - 2),
    ],
)
def test_doubled_result_values(bet, outcome, expected):
    result = doubled_result(bet, outcome)
    assert type(result) is int
    assert result == expected


def test_doubled_result_keyword_arguments():
    assert doubled_result(bet=7, outcome="win") == 14


@pytest.mark.parametrize("bet", [0, -1, -2, -100, -(10**30)])
@pytest.mark.parametrize("outcome", ["win", "push", "lose"])
def test_non_positive_bet_refused(bet, outcome):
    with pytest.raises(ValueError):
        doubled_result(bet, outcome)


@pytest.mark.parametrize(
    "bet",
    [True, False, 1.0, 100.0, 2.5, 0.5, float("nan"), float("inf"), "100", None, [100], 1j],
)
@pytest.mark.parametrize("outcome", ["win", "push", "lose"])
def test_non_int_bet_refused(bet, outcome):
    with pytest.raises(ValueError):
        doubled_result(bet, outcome)


@pytest.mark.parametrize(
    "outcome",
    [
        "blackjack",
        "Win",
        "WIN",
        "Push",
        "PUSH",
        "Lose",
        "LOSE",
        " win",
        "win ",
        "push\n",
        "loss",
        "lost",
        "won",
        "draw",
        "",
        None,
        1,
        True,
        b"win",
        ["win"],
        {"win": 1},
    ],
)
def test_invalid_outcome_refused(outcome):
    with pytest.raises(ValueError):
        doubled_result(100, outcome)
