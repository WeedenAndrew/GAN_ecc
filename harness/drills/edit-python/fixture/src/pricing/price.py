from .amount import Amount


def double_value(value: int) -> int:
    return value * 2


def price(amount: Amount) -> Amount:
    return Amount(double_value(amount.value))


def unrelated() -> int:
    return 99
