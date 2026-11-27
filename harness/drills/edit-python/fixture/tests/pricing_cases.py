from pricing.amount import Amount
from pricing.cart import checkout
from pricing.price import double_value


def test_positive_double():
    assert double_value(3) == 6, "double the input"


def test_positive_checkout():
    assert checkout(Amount(3)).value == 6, "checkout doubles the input"
