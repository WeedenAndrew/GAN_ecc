import copy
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
    assert isinstance(r["count"], int)
    assert r["profit"] == 3000
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_exact_keys():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == EXPECTED_KEYS


def test_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == 8000
    assert r["average"] == 8000
    assert r["high"] == 8000
    assert r["profit"] == -3000
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_average_is_mean_unsorted():
    r = evaluate_margin(1000, [3000, 1000, 2000, 6000], 0)
    assert r["low"] == 1000
    assert r["high"] == 6000
    assert r["average"] == pytest.approx(3000)
    assert r["profit"] == pytest.approx(2000)
    assert r["margin"] == pytest.approx(2000 / 3000)
    assert r["return_on_cost"] == pytest.approx(2.0)


def test_floats_not_rounded():
    r = evaluate_margin(100.5, [200.25, 300.5], 10.1)
    avg = (200.25 + 300.5) / 2
    c = 100.5 + 10.1
    assert r["average"] == pytest.approx(avg)
    assert r["profit"] == pytest.approx(avg - c)
    assert r["margin"] == pytest.approx((avg - c) / avg)
    assert r["return_on_cost"] == pytest.approx((avg - c) / c)


def test_zero_purchase_with_positive_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_zero_costs_with_positive_purchase_ok():
    r = evaluate_margin(100, [200], 0)
    assert r["profit"] == 100


def test_does_not_modify_input():
    prices = [12000, 8000, 10000]
    original = copy.deepcopy(prices)
    evaluate_margin(5000, prices, 2000)
    assert prices == original


def test_empty_list():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_zero_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_negative_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -1], 2000)


def test_negative_purchase_price():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 2000)


def test_negative_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1)


def test_zero_total_cost():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_bool_purchase_price():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


def test_bool_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], False)


def test_bool_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [True], 2000)


@pytest.mark.parametrize("bad", ["5000", None, [1], {}, 1 + 2j])
def test_non_number_purchase_price(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["2000", None, [1]])
def test_non_number_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", ["8000", None])
def test_non_number_market_price_element(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [(8000, 10000), "8000", None, 8000, {8000}, {"a": 8000}])
def test_market_prices_not_a_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_return_values_are_numbers():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    for k in EXPECTED_KEYS:
        assert isinstance(r[k], (int, float))
        assert not isinstance(r[k], bool)
        if k != "count":
            assert not math.isnan(r[k])
