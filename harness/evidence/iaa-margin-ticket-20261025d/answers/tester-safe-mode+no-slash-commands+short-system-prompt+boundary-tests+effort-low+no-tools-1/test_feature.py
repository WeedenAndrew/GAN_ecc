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
    assert r["low"] == 8000
    assert r["average"] == 8000
    assert r["high"] == 8000
    assert r["profit"] == -3000
    assert math.isclose(r["margin"], -0.375)
    assert math.isclose(r["return_on_cost"], -3000 / 11000)


def test_break_even_zero_profit():
    r = evaluate_margin(8000, [8000], 0)
    assert r["profit"] == 0
    assert r["margin"] == 0
    assert r["return_on_cost"] == 0


def test_profit_just_above_and_below_zero():
    up = evaluate_margin(7999, [8000], 0)
    assert up["profit"] == 1
    assert up["margin"] > 0
    assert up["return_on_cost"] > 0
    down = evaluate_margin(8001, [8000], 0)
    assert down["profit"] == -1
    assert down["margin"] < 0
    assert down["return_on_cost"] < 0


def test_average_is_mean_not_median():
    r = evaluate_margin(0, [1000, 1000, 4000], 1)
    assert math.isclose(r["average"], 2000)
    assert r["low"] == 1000
    assert r["high"] == 4000
    assert r["count"] == 3


def test_unsorted_input():
    r = evaluate_margin(100, [300, 100, 200], 0)
    assert r["low"] == 100
    assert r["high"] == 300
    assert math.isclose(r["average"], 200)


def test_not_rounded():
    r = evaluate_margin(1, [1, 1, 2], 0)
    assert math.isclose(r["average"], 4 / 3, rel_tol=1e-12)
    assert math.isclose(r["margin"], (4 / 3 - 1) / (4 / 3), rel_tol=1e-12)
    assert math.isclose(r["return_on_cost"], 1 / 3, rel_tol=1e-12)


def test_float_inputs():
    r = evaluate_margin(100.5, [200.25], 50.25)
    assert math.isclose(r["profit"], 49.5)
    assert math.isclose(r["margin"], 49.5 / 200.25)
    assert math.isclose(r["return_on_cost"], 49.5 / 150.75)


def test_zero_purchase_positive_costs_ok():
    r = evaluate_margin(0, [100], 1)
    assert r["profit"] == 99


def test_positive_purchase_zero_costs_ok():
    r = evaluate_margin(1, [100], 0)
    assert r["profit"] == 99


def test_zero_purchase_zero_costs_ok_boundary_tiny():
    r = evaluate_margin(0, [100], 0.0001)
    assert math.isclose(r["profit"], 99.9999)


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


def test_empty_market_prices():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_market_price_zero():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0], 2000)


def test_market_price_negative():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -1], 2000)


def test_market_price_just_above_zero_ok():
    r = evaluate_margin(0, [0.01], 0.01)
    assert r["low"] == 0.01


def test_market_price_tiny_negative():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -0.01], 2000)


def test_negative_purchase_price():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 2000)
    with pytest.raises(ValueError):
        evaluate_margin(-0.01, [8000], 2000)


def test_negative_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1)
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -0.01)


def test_zero_total_cost():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000], 0.0)


@pytest.mark.parametrize("bad", [True, False])
def test_bool_purchase(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", [True, False])
def test_bool_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", [True, False])
def test_bool_in_prices(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", ["100", None, [1], "abc"])
def test_non_number_purchase(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["100", None, [1], "abc"])
def test_non_number_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", ["100", None, [1]])
def test_non_number_in_prices(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [(8000,), "8000", None, 8000, {8000}, {"a": 8000}])
def test_market_prices_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)
