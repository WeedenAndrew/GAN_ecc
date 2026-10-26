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


def test_break_even_zero_profit():
    r = evaluate_margin(5000, [7000], 2000)
    assert r["profit"] == 0
    assert r["margin"] == 0
    assert r["return_on_cost"] == 0


def test_unsorted_prices():
    r = evaluate_margin(0, [12000, 8000, 10000], 1000)
    assert r["low"] == 8000
    assert r["high"] == 12000
    assert r["average"] == pytest.approx(10000)


def test_not_rounded():
    r = evaluate_margin(1, [1, 1, 2], 0)
    avg = 4 / 3
    assert r["average"] == pytest.approx(avg, rel=1e-12)
    assert r["profit"] == pytest.approx(avg - 1, rel=1e-12)
    assert r["margin"] == pytest.approx((avg - 1) / avg, rel=1e-12)


def test_floats_accepted():
    r = evaluate_margin(100.5, [200.25, 300.75], 10.0)
    assert r["average"] == pytest.approx(250.5)
    assert r["profit"] == pytest.approx(250.5 - 110.5)


# Zero boundaries for purchase_price and costs (valid at 0, invalid below)
def test_purchase_zero_costs_positive_ok():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_costs_zero_purchase_positive_ok():
    r = evaluate_margin(50, [100], 0)
    assert r["profit"] == 50
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_both_zero_raises():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_both_zero_floats_raises():
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000], 0.0)


@pytest.mark.parametrize("p,c", [(-1, 2000), (-0.01, 2000), (5000, -1), (5000, -0.01), (-1, -1)])
def test_negative_raises(p, c):
    with pytest.raises(ValueError):
        evaluate_margin(p, [8000], c)


def test_tiny_positive_costs_ok():
    r = evaluate_margin(0, [100], 0.01)
    assert r["profit"] == pytest.approx(99.99)


def test_negative_costs_offset_zero_total_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5, [100], -5)


# Market price boundaries
def test_empty_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


@pytest.mark.parametrize("bad", [0, 0.0, -1, -0.01])
def test_nonpositive_price_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [0, -1])
def test_nonpositive_price_first_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [bad, 8000], 2000)


def test_smallest_positive_price_ok():
    r = evaluate_margin(0, [0.01], 1)
    assert r["low"] == 0.01
    assert r["count"] == 1


def test_one_and_two_comparables():
    assert evaluate_margin(1, [5], 1)["count"] == 1
    assert evaluate_margin(1, [5, 7], 1)["count"] == 2


# Type checks
@pytest.mark.parametrize("bad", [True, False, "5000", None, [1], 5j])
def test_bad_purchase_type(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", [True, False, "2000", None, [1], 5j])
def test_bad_costs_type(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", [True, False, "8000", None, 5j])
def test_bad_market_element_type(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [(8000,), {8000}, "8000", 8000, None, {"a": 1}, iter([8000])])
def test_market_prices_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_bool_costs_true_raises_even_when_valid_looking():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], True)


def test_true_purchase_raises():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


def test_nan_inf_not_trusted():
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            evaluate_margin(5000, [8000, bad], 2000)


# Non-functional
def test_input_list_not_modified():
    prices = [12000, 8000, 10000]
    copy = list(prices)
    evaluate_margin(5000, prices, 2000)
    assert prices == copy


def test_result_values_numeric():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    for k in KEYS:
        assert isinstance(r[k], (int, float))
        assert not isinstance(r[k], bool)
