def can_split(ranks: list[str], hands: int = 1, split_aces: bool = False) -> bool:
    if not isinstance(ranks, list):
        raise ValueError("ranks must be a list")
    if len(ranks) < 2:
        raise ValueError("ranks must contain at least two cards")
    valid_ranks = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
    if any(not isinstance(rank, str) or rank not in valid_ranks for rank in ranks):
        raise ValueError("invalid rank")
    if not isinstance(hands, int) or isinstance(hands, bool) or not 1 <= hands <= 4:
        raise ValueError("hands must be an integer from 1 to 4")
    if not isinstance(split_aces, bool):
        raise ValueError("split_aces must be a bool")
    if split_aces and hands == 1:
        raise ValueError("split_aces requires more than one hand")
    return len(ranks) == 2 and ranks[0] == ranks[1] and hands < 4 and not split_aces


def split_result(bet: int, outcome: str) -> int:
    if not isinstance(bet, int) or isinstance(bet, bool) or bet <= 0:
        raise ValueError("bet must be a positive integer")
    if not isinstance(outcome, str) or outcome not in ("win", "push", "lose"):
        raise ValueError("outcome must be win, push, or lose")
    if outcome == "win":
        return bet
    if outcome == "push":
        return 0
    return -bet
