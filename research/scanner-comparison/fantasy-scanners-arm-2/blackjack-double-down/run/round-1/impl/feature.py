def can_double(
    ranks: list[str], after_split: bool = False, split_aces: bool = False
) -> bool:
    if not isinstance(ranks, list):
        raise ValueError("ranks must be a list")
    if len(ranks) < 2:
        raise ValueError("ranks must contain at least two cards")
    if not isinstance(after_split, bool) or not isinstance(split_aces, bool):
        raise ValueError("after_split and split_aces must be bools")
    if split_aces and not after_split:
        raise ValueError("split_aces requires after_split")

    valid_ranks = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
    for rank in ranks:
        if not isinstance(rank, str) or rank not in valid_ranks:
            raise ValueError("invalid rank")

    if len(ranks) != 2 or split_aces:
        return False

    if not after_split and "A" in ranks:
        if any(rank in ("10", "J", "Q", "K") for rank in ranks):
            return False

    return True


def doubled_result(bet: int, outcome: str) -> int:
    if not isinstance(bet, int) or isinstance(bet, bool) or bet <= 0:
        raise ValueError("bet must be a positive int")
    if not isinstance(outcome, str) or outcome not in ("win", "push", "lose"):
        raise ValueError("outcome must be 'win', 'push', or 'lose'")

    if outcome == "win":
        return 2 * bet
    if outcome == "lose":
        return -2 * bet
    return 0
