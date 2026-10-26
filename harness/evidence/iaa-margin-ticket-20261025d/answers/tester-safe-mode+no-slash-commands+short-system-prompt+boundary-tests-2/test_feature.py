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


def test_unsorted_and_floats_not_rounded():
    r = evaluate_margin(1.5, [3.3, 1.1, 2.2], 0.25)
    avg = (3.3 + 1.1 + 2.2) / 3
    assert r["low"] == 1.1
    assert r["high"] == 3.3
    assert r["average"] == pytest.approx(avg)
    assert r["profit"] == pytest.approx(avg - 1.75)
    assert r["margin"] == pytest.approx((avg - 1.75) / avg)
    assert r["return_on_cost"] == pytest.approx((avg - 1.75) / 1.75)


def test_zero_purchase_nonzero_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_nonzero_purchase_zero_costs_ok():
    r = evaluate_margin(50, [100], 0)
    assert r["profit"] == 50
    assert r["margin"] == pytest.approx(0.5)


def test_tiny_positive_price_ok():
    r = evaluate_margin(1, [1e-9], 0)
    assert r["low"] == 1e-9


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


def test_empty_prices():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_zero_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_negative_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -1], 2000)


def test_only_zero_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0], 2000)


def test_negative_purchase():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 2000)


def test_negative_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1)


def test_negative_tiny_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1e-9)


def test_zero_total_cost():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_zero_total_cost_floats():
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000], 0.0)


def test_bool_purchase():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


def test_bool_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], True)


def test_bool_false_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], False)


def test_bool_in_prices():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, True], 2000)


@pytest.mark.parametrize("bad", ["5000", None, [1], {}, 1j])
def test_non_number_purchase(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["2000", None, [1], 1j])
def test_non_number_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", ["8000", None, [8000], 1j])
def test_non_number_price_element(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [(8000, 10000), "8000", None, 8000, {8000}, {1: 8000}])
def test_prices_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_generator_prices_rejected():
    with pytest.raises(ValueError):
        evaluate_margin(5000, (p for p in [8000]), 2000)
