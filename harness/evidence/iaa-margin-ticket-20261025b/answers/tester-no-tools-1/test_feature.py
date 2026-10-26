import math

import pytest

from feature import evaluate_margin


EXPECTED_KEYS = {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def test_basic_example():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert r["profit"] == 3000
    assert math.isclose(r["margin"], 0.3)
    assert math.isclose(r["return_on_cost"], 3000 / 7000)


def test_exact_keys():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == EXPECTED_KEYS


def test_count_is_int():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert isinstance(r["count"], int)
    assert not isinstance(r["count"], bool)


def test_values_are_numbers():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    for k in EXPECTED_KEYS:
        assert isinstance(r[k], (int, float))
        assert not isinstance(r[k], bool)


def test_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == 8000
    assert r["average"] == 8000
    assert r["high"] == 8000
    assert r["profit"] == -3000
    assert math.isclose(r["margin"], -0.375)
    assert math.isclose(r["return_on_cost"], -3000 / 11000)


def test_average_is_mean_not_midrange():
    r = evaluate_margin(1000, [1000, 1000, 4000], 0)
    assert math.isclose(r["average"], 2000)
    assert r["low"] == 1000
    assert r["high"] == 4000
    assert math.isclose(r["profit"], 1000)
    assert math.isclose(r["margin"], 0.5)
    assert math.isclose(r["return_on_cost"], 1.0)


def test_unsorted_prices():
    r = evaluate_margin(5000, [12000, 8000, 10000], 2000)
    assert r["low"] == 8000
    assert r["high"] == 12000
    assert r["average"] == 10000


def test_floats_not_rounded():
    r = evaluate_margin(0.1, [0.3, 0.4, 0.8], 0.2)
    avg = (0.3 + 0.4 + 0.8) / 3
    profit = avg - (0.1 + 0.2)
    assert math.isclose(r["average"], avg, rel_tol=1e-12)
    assert math.isclose(r["profit"], profit, rel_tol=1e-9)
    assert math.isclose(r["margin"], profit / avg, rel_tol=1e-9)
    assert math.isclose(r["return_on_cost"], profit / (0.1 + 0.2), rel_tol=1e-9)


def test_zero_purchase_with_positive_costs_ok():
    r = evaluate_margin(0, [1000], 500)
    assert math.isclose(r["profit"], 500)
    assert math.isclose(r["return_on_cost"], 1.0)


def test_zero_costs_with_positive_purchase_ok():
    r = evaluate_margin(500, [1000], 0)
    assert math.isclose(r["profit"], 500)
    assert math.isclose(r["margin"], 0.5)


def test_break_even():
    r = evaluate_margin(800, [1000], 200)
    assert r["profit"] == 0
    assert r["margin"] == 0
    assert r["return_on_cost"] == 0


def test_does_not_modify_input():
    prices = [12000, 8000, 10000]
    copy = list(prices)
    evaluate_margin(5000, prices, 2000)
    assert prices == copy


def test_empty_list():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_zero_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_negative_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -100], 2000)


def test_negative_purchase_price():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 2000)


def test_negative_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1)


def test_zero_total_cost():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_zero_total_cost_floats():
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000.0], 0.0)


def test_bool_purchase_price():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


def test_bool_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], True)


def test_bool_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [True], 2000)


@pytest.mark.parametrize("bad", ["5000", None, [1], {"a": 1}, 1 + 2j])
def test_non_numeric_purchase_price(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["2000", None, [1], {"a": 1}, 1 + 2j])
def test_non_numeric_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", ["8000", None, [8000], 1 + 2j])
def test_non_numeric_market_price_element(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [(8000, 10000), {8000, 10000}, "8000", 8000, None, {"a": 8000}])
def test_market_prices_not_a_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)
