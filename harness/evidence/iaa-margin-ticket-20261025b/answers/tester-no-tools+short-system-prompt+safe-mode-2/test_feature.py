import math
import pytest

from feature import evaluate_margin


def test_basic_example():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert isinstance(r["count"], int)
    assert r["profit"] == 3000
    assert math.isclose(r["margin"], 0.3)
    assert math.isclose(r["return_on_cost"], 3000 / 7000)


def test_exact_keys():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def test_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == r["average"] == r["high"] == 8000
    assert r["profit"] == -3000
    assert math.isclose(r["margin"], -0.375)
    assert math.isclose(r["return_on_cost"], -3000 / 11000)


def test_floats_and_no_rounding():
    r = evaluate_margin(1000.5, [1234.567, 2000.25], 10.125)
    avg = (1234.567 + 2000.25) / 2
    c = 1000.5 + 10.125
    assert math.isclose(r["average"], avg)
    assert math.isclose(r["profit"], avg - c)
    assert math.isclose(r["margin"], (avg - c) / avg)
    assert math.isclose(r["return_on_cost"], (avg - c) / c)


def test_zero_purchase_with_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert math.isclose(r["profit"], 50)
    assert math.isclose(r["return_on_cost"], 1.0)


def test_zero_costs_ok():
    r = evaluate_margin(100, [200], 0)
    assert r["profit"] == 100
    assert math.isclose(r["margin"], 0.5)


def test_unsorted_prices():
    r = evaluate_margin(1, [30, 10, 20], 1)
    assert r["low"] == 10
    assert r["high"] == 30
    assert r["average"] == 20


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


@pytest.mark.parametrize("args", [
    (5000, [], 2000),
    (5000, [8000, 0], 2000),
    (5000, [8000, -5], 2000),
    (-1, [8000], 2000),
    (5000, [8000], -1),
    (0, [8000], 0),
    (True, [8000], 2000),
    (5000, [8000], True),
    (5000, [True], 2000),
    (False, [8000], 2000),
    ("5000", [8000], 2000),
    (5000, [8000], "2000"),
    (5000, ["8000"], 2000),
    (None, [8000], 2000),
    (5000, [8000], None),
    (5000, [None], 2000),
    (5000, (8000, 9000), 2000),
    (5000, 8000, 2000),
    (5000, None, 2000),
    (5000, {8000}, 2000),
])
def test_value_errors(args):
    with pytest.raises(ValueError):
        evaluate_margin(*args)
