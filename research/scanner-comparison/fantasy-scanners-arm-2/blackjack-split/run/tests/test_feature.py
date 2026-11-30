import pytest

from feature import can_split, split_result

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
MISMATCHED = [(a, b) for a in RANKS for b in RANKS if a != b]
BAD_RANKS = [
    "a", "j", "q", "k", "0", "1", "11", "T", "", " 8", "8 ", "AS", "8H",
    "Ace", 8, 10, 8.0, None, True, ["8"],
]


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
        ((["10", "J"],), False),
    ],
)
def test_can_split_examples(args, expected):
    assert can_split(*args) is expected


@pytest.mark.parametrize("rank", RANKS)
def test_every_matching_pair_splits(rank):
    assert can_split([rank, rank]) is True


@pytest.mark.parametrize("first, second", MISMATCHED)
def test_mismatched_ranks_do_not_split(first, second):
    assert can_split([first, second]) is False


@pytest.mark.parametrize(
    "ranks",
    [
        ["8", "8", "8"],
        ["A", "A", "A"],
        ["8", "8", "2"],
        ["2", "8", "8"],
        ["8", "8", "8", "8"],
        ["2"] * 10,
    ],
)
def test_more_than_two_cards_cannot_split(ranks):
    assert can_split(ranks) is False


@pytest.mark.parametrize("hands", [1, 2, 3])
def test_below_hand_limit_may_split(hands):
    assert can_split(["8", "8"], hands) is True


@pytest.mark.parametrize("hands", [1, 2, 3, 4])
def test_mismatch_never_splits_at_any_valid_hand_count(hands):
    assert can_split(["K", "Q"], hands) is False


def test_four_hands_cannot_split():
    assert can_split(["8", "8"], 4) is False


def test_keyword_arguments_and_defaults():
    assert can_split(ranks=["8", "8"], hands=1, split_aces=False) is True
    assert can_split(["8", "8"], hands=4) is False
    assert can_split(["A", "A"], hands=2, split_aces=True) is False
    assert can_split(["A", "A"], split_aces=False) is True


@pytest.mark.parametrize("hands", [2, 3, 4])
@pytest.mark.parametrize("ranks", [["A", "A"], ["A", "K"], ["8", "8"]])
def test_split_aces_cannot_split_again(ranks, hands):
    assert can_split(ranks, hands, True) is False


@pytest.mark.parametrize(
    "ranks",
    [None, "88", "AA", ("8", "8"), {"8", "9"}, {"8": 1, "9": 2}, 8],
)
def test_ranks_not_a_list_raises(ranks):
    with pytest.raises(ValueError):
        can_split(ranks)


def test_ranks_generator_raises():
    with pytest.raises(ValueError):
        can_split(rank for rank in ["8", "8"])


@pytest.mark.parametrize("ranks", [[], ["8"], ["A"]])
def test_fewer_than_two_cards_raises(ranks):
    with pytest.raises(ValueError):
        can_split(ranks)


@pytest.mark.parametrize("bad", BAD_RANKS)
def test_invalid_rank_in_either_position_raises(bad):
    with pytest.raises(ValueError):
        can_split([bad, "8"])
    with pytest.raises(ValueError):
        can_split(["8", bad])


@pytest.mark.parametrize("bad", BAD_RANKS)
def test_matching_invalid_ranks_raise(bad):
    with pytest.raises(ValueError):
        can_split([bad, bad])


@pytest.mark.parametrize("bad", ["a", "1", None])
def test_invalid_third_rank_raises(bad):
    with pytest.raises(ValueError):
        can_split(["8", "8", bad])


@pytest.mark.parametrize(
    "hands",
    [-100, -1, 0, 5, 6, 100, True, False, 1.0, 2.0, 2.5, "2", None],
)
def test_invalid_hands_raises(hands):
    with pytest.raises(ValueError):
        can_split(["8", "8"], hands)


@pytest.mark.parametrize("ranks", [["K", "Q"], ["8", "8", "8"]])
@pytest.mark.parametrize("hands", [0, 5, True])
def test_invalid_hands_raises_even_when_hand_cannot_split(ranks, hands):
    with pytest.raises(ValueError):
        can_split(ranks, hands)


@pytest.mark.parametrize("split_aces", [0, 1, None, "", "True", "False", 1.0, []])
@pytest.mark.parametrize("hands", [1, 2, 4])
def test_non_bool_split_aces_raises(split_aces, hands):
    with pytest.raises(ValueError):
        can_split(["8", "8"], hands, split_aces)


@pytest.mark.parametrize(
    "ranks", [["8", "8"], ["A", "A"], ["K", "Q"], ["8", "8", "8"]]
)
def test_split_aces_with_one_hand_raises(ranks):
    with pytest.raises(ValueError):
        can_split(ranks, 1, True)


def test_split_aces_with_default_hands_raises():
    with pytest.raises(ValueError):
        can_split(["A", "A"], split_aces=True)


@pytest.mark.parametrize(
    "ranks, hands, split_aces",
    [
        (["8", "8"], 1, False),
        (["Q", "K"], 1, False),
        (["K", "Q"], 2, False),
        (["9", "2", "5"], 3, False),
        (["A", "A"], 2, True),
        (["8", "8"], 4, False),
    ],
)
def test_caller_list_not_modified(ranks, hands, split_aces):
    original = list(ranks)
    can_split(ranks, hands, split_aces)
    assert ranks == original


@pytest.mark.parametrize("ranks", [["8"], ["K", "a"], ["Q", "2", "x"]])
def test_caller_list_not_modified_on_error(ranks):
    original = list(ranks)
    with pytest.raises(ValueError):
        can_split(ranks)
    assert ranks == original


def test_can_split_has_no_state_between_calls():
    assert can_split(["8", "8"]) is True
    assert can_split(["A", "A"], 2, True) is False
    with pytest.raises(ValueError):
        can_split(["8", "8"], 5)
    assert can_split(["8", "8"]) is True
    assert can_split(["A", "A"]) is True


@pytest.mark.parametrize(
    "bet, outcome, expected",
    [
        (100, "win", 100),
        (100, "push", 0),
        (25, "lose", -25),
        (1, "win", 1),
        (1, "push", 0),
        (1, "lose", -1),
        (2, "win", 2),
        (3, "win", 3),
        (5, "lose", -5),
        (10**20 + 1, "win", 10**20 + 1),
        (10**20 + 1, "push", 0),
        (10**20 + 1, "lose", -(10**20 + 1)),
    ],
)
def test_split_result_values(bet, outcome, expected):
    result = split_result(bet, outcome)
    assert type(result) is int
    assert result == expected


def test_split_result_keyword_arguments():
    assert split_result(bet=7, outcome="lose") == -7


@pytest.mark.parametrize("outcome", ["win", "push", "lose"])
@pytest.mark.parametrize(
    "bet",
    [0, -1, -100, True, False, 1.0, 100.0, 1.5, 0.5, "100", None],
)
def test_split_result_invalid_bet_raises(bet, outcome):
    with pytest.raises(ValueError):
        split_result(bet, outcome)


@pytest.mark.parametrize(
    "outcome",
    [
        "blackjack", "Win", "WIN", "Push", "PUSH", "Lose", "LOSE", "loss",
        "draw", "tie", "bust", "", " win", "win ", b"win", None, 1, True,
        ["win"],
    ],
)
def test_split_result_invalid_outcome_raises(outcome):
    with pytest.raises(ValueError):
        split_result(100, outcome)
