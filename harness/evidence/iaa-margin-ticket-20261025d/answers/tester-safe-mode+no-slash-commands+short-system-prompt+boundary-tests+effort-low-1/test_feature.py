import math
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
    assert math.isclose(r["margin"], 0.3)
    assert math.isclose(r["return_on_cost"], 3000 / 7000)


def test_loss():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == r["average"] == r["high"] == 8000
    assert r["profit"] == -3000
    assert math.isclose(r["margin"], -0.375)
    assert math.isclose(r["return_on_cost"], -3000 / 11000)


def test_break_even():
    r = evaluate_margin(6000, [8000], 2000)
    assert r["profit"] == 0
    assert r["margin"] == 0
    assert r["return_on_cost"] == 0


def test_zero_purchase_positive_costs():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert math.isclose(r["return_on_cost"], 1.0)


def test_zero_costs_positive_purchase():
    r = evaluate_margin(100, [200], 0)
    assert r["profit"] == 100
    assert math.isclose(r["margin"], 0.5)
    assert math.isclose(r["return_on_cost"], 1.0)


def test_float_inputs_not_rounded():
    r = evaluate_margin(0.1, [0.3, 0.6], 0.2)
    assert math.isclose(r["average"], 0.45)
    assert math.isclose(r["profit"], 0.45 - 0.3)


def test_tiny_positive_price_ok():
    r = evaluate_margin(1, [0.0001], 1)
    assert r["count"] == 1


def test_empty():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


@pytest.mark.parametrize("bad", [0, -1, -0.0001, 0.0])
def test_nonpositive_market(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)
    with pytest.raises(ValueError):
        evaluate_margin(5000, [bad], 2000)


@pytest.mark.parametrize("args", [
    (-1, [8000], 2000),
    (-0.01, [8000], 2000),
    (5000, [8000], -1),
    (5000, [8000], -0.01),
])
def test_negative_inputs(args):
    with pytest.raises(ValueError):
        evaluate_margin(*args)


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


@pytest.mark.parametrize("mp", [(8000, 9000), {8000}, "8000", 8000, None, {"a": 1}])
def test_not_list(mp):
    with pytest.raises(ValueError):
        evaluate_margin(5000, mp, 2000)


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


def test_unsorted_low_high():
    r = evaluate_margin(1, [12000, 8000, 10000], 1)
    assert r["low"] == 8000
    assert r["high"] == 12000
