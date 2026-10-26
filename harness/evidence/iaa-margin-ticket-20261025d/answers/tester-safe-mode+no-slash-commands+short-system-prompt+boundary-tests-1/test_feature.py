import math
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
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == r["average"] == r["high"] == 8000
    assert r["profit"] == -3000
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_break_even():
    r = evaluate_margin(8000, [8000], 0)
    assert r["profit"] == 0
    assert r["margin"] == 0
    assert r["return_on_cost"] == 0


def test_zero_purchase_positive_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert r["margin"] == pytest.approx(0.5)
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_zero_costs_positive_purchase_ok():
    r = evaluate_margin(100, [200], 0)
    assert r["profit"] == 100
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_smallest_positive_price_ok():
    r = evaluate_margin(1, [0.01], 0)
    assert r["low"] == 0.01
    assert r["profit"] == pytest.approx(-0.99)


def test_floats_and_not_rounded():
    r = evaluate_margin(1.5, [1, 2], 0.25)
    assert r["average"] == 1.5
    assert r["profit"] == pytest.approx(1.5 - 1.75)
    assert r["margin"] == pytest.approx(-0.25 / 1.5)
    assert r["return_on_cost"] == pytest.approx(-0.25 / 1.75)


def test_unsorted_prices():
    r = evaluate_margin(0, [12, 8, 10], 1)
    assert r["low"] == 8
    assert r["high"] == 12
    assert r["average"] == pytest.approx(10)


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


@pytest.mark.parametrize("prices", [[], [8000, 0], [0], [-1], [8000, -0.01], [5, -5]])
def test_bad_market_prices_values(prices):
    with pytest.raises(ValueError):
        evaluate_margin(5000, prices, 2000)


@pytest.mark.parametrize("pp,costs", [(-1, 0), (-0.01, 100), (100, -1), (100, -0.01), (-5, -5)])
def test_negative_inputs(pp, costs):
    with pytest.raises(ValueError):
        evaluate_margin(pp, [8000], costs)


def test_zero_total_cost():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000], 0.0)


@pytest.mark.parametrize("bad", [True, False, "5", None, [1], 1 + 2j])
def test_non_number_purchase(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", [True, False, "5", None, [1]])
def test_non_number_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", [True, "8000", None, [8000], False])
def test_non_number_in_prices(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [(8000,), {8000}, "8000", None, 8000, {1: 2}])
def test_prices_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_bool_purchase_with_zero_costs_still_errors():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 0)
