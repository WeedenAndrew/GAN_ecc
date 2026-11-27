from .amount import Amount
from .price import price


def cart_total(amount: Amount) -> Amount:
    return price(amount)


def checkout(amount: Amount) -> Amount:
    return cart_total(amount)
