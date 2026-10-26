import math
import copy
import pytest

from feature import evaluate_margin


KEYS = {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def test_basic_example():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == KEYS
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert isinstance(r["count"], int)
    assert r["profit"] == 3000
    assert math.isclose(r["margin"], 0.3)
    assert math.isclose(r["return_on_cost"], 3000 / 7000)


def test_loss_example():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == 8000
    assert r["high"] == 8000
    assert r["average"] == 8000
    assert r["profit"] == -3000
    assert math.isclose(r["margin"], -0.375)
    assert math.isclose(r["return_on_cost"], -3000 / 11000)


def test_average_is_arithmetic_mean_unrounded():
    r = evaluate_margin(100, [1, 2, 2], 0)
    assert math.isclose(r["average"], 5 / 3)
    assert math.isclose(r["profit"], 5 / 3 - 100)
    assert math.isclose(r["margin"], (5 / 3 - 100) / (5 / 3))
    assert math.isclose(r["return_on_cost"], (5 / 3 - 100) / 100)


def test_unsorted_prices():
    r = evaluate_margin(1000, [12000, 8000, 10000], 0)
    assert r["low"] == 8000
    assert r["high"] == 12000


def test_float_inputs():
    r = evaluate_margin(1000.5, [2000.25, 3000.75], 499.5)
    assert math.isclose(r["average"], 2500.5)
    assert math.isclose(r["profit"], 2500.5 - 1500.0)


def test_zero_purchase_with_positive_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert math.isclose(r["profit"], 50)
    assert math.isclose(r["return_on_cost"], 1.0)


def test_zero_costs_with_positive_purchase_ok():
    r = evaluate_margin(100, [200], 0)
    assert math.isclose(r["profit"], 100)


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    original = copy.deepcopy(prices)
    evaluate_margin(5000, prices, 2000)
    assert prices == original


def test_empty_list_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_zero_market_price_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_negative_market_price_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -5], 2000)


def test_negative_purchase_raises():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 2000)


def test_negative_costs_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1)


def test_zero_total_cost_raises():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_bool_purchase_raises():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


def test_bool_costs_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], False)


def test_bool_market_price_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [True], 2000)


@pytest.mark.parametrize("bad", ["100", None, [1], "abc"])
def test_non_number_purchase_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["100", None, [1]])
def test_non_number_costs_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", ["100", None, [1]])
def test_non_number_market_price_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [(8000, 9000), None, "8000", 8000, {8000, 9000}])
def test_market_prices_not_list_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)
