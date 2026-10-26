import pytest
from feature import evaluate_margin


def test_basic():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert isinstance(r["count"], int)
    assert r["profit"] == 3000
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_loss():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["profit"] == -3000
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)
    assert r["low"] == r["high"] == r["average"] == 8000


def test_break_even():
    r = evaluate_margin(8000, [8000], 0)
    assert r["profit"] == 0
    assert r["margin"] == 0
    assert r["return_on_cost"] == 0


def test_zero_purchase_nonzero_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert r["margin"] == pytest.approx(0.5)
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_zero_costs_nonzero_purchase_ok():
    r = evaluate_margin(100, [200], 0)
    assert r["profit"] == 100


def test_floats_not_rounded():
    r = evaluate_margin(0.1, [0.3, 0.4], 0.2)
    assert r["average"] == pytest.approx(0.35)
    assert r["profit"] == pytest.approx(0.05)


def test_small_positive_price_ok():
    r = evaluate_margin(1, [0.0001], 1)
    assert r["low"] == 0.0001


def test_empty():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


@pytest.mark.parametrize("bad", [0, -1, -0.0001, 0.0])
def test_nonpositive_market_price(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)
    with pytest.raises(ValueError):
        evaluate_margin(5000, [bad], 2000)


@pytest.mark.parametrize("bad", [-1, -0.01])
def test_negative_purchase(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", [-1, -0.01])
def test_negative_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


def test_zero_total_cost():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000], 0.0)


@pytest.mark.parametrize("args", [
    (True, [8000], 2000),
    (False, [8000], 2000),
    (5000, [8000], True),
    (5000, [8000], False),
    (5000, [True], 2000),
    (5000, [8000, True], 2000),
    ("5000", [8000], 2000),
    (5000, ["8000"], 2000),
    (5000, [8000], "2000"),
    (None, [8000], 2000),
    (5000, [8000], None),
    (5000, [None], 2000),
])
def test_non_numbers(args):
    with pytest.raises(ValueError):
        evaluate_margin(*args)


@pytest.mark.parametrize("bad", [(8000,), (8000, 9000), "8000", {8000}, None, 8000, {"a": 8000}])
def test_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_does_not_mutate():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


def test_unsorted_input():
    r = evaluate_margin(5000, [12000, 8000, 10000], 2000)
    assert r["low"] == 8000
    assert r["high"] == 12000
