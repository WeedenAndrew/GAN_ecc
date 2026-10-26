import math
import pytest

from feature import evaluate_margin


EXPECTED_KEYS = {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def test_example_basic():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert r["low"] == 8000
    assert r["average"] == pytest.approx(10000)
    assert r["high"] == 12000
    assert r["count"] == 3
    assert r["profit"] == pytest.approx(3000)
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_example_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == 8000
    assert r["average"] == pytest.approx(8000)
    assert r["high"] == 8000
    assert r["profit"] == pytest.approx(-3000)
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_exact_keys_and_types():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == EXPECTED_KEYS
    assert isinstance(r["count"], int)
    assert not isinstance(r["count"], bool)
    for k in EXPECTED_KEYS - {"count"}:
        assert isinstance(r[k], (int, float))
        assert not isinstance(r[k], bool)


def test_average_is_mean_not_median():
    r = evaluate_margin(0, [1, 1, 10], 1)
    assert r["average"] == pytest.approx(4.0)
    assert r["low"] == 1
    assert r["high"] == 10
    assert r["count"] == 3


def test_unsorted_input_low_high():
    r = evaluate_margin(100, [300, 100, 200], 0)
    assert r["low"] == 100
    assert r["high"] == 300
    assert r["average"] == pytest.approx(200)


def test_not_rounded():
    r = evaluate_margin(1, [1, 1, 2], 1)
    avg = 4 / 3
    assert r["average"] == pytest.approx(avg, rel=1e-12)
    profit = avg - 2
    assert r["profit"] == pytest.approx(profit, rel=1e-12)
    assert r["margin"] == pytest.approx(profit / avg, rel=1e-12)
    assert r["return_on_cost"] == pytest.approx(profit / 2, rel=1e-12)


def test_zero_profit():
    r = evaluate_margin(8000, [10000], 2000)
    assert r["profit"] == pytest.approx(0)
    assert r["margin"] == pytest.approx(0)
    assert r["return_on_cost"] == pytest.approx(0)


def test_floats_accepted():
    r = evaluate_margin(5000.5, [8000.25, 9999.75], 1999.5)
    avg = (8000.25 + 9999.75) / 2
    c = 5000.5 + 1999.5
    assert r["average"] == pytest.approx(avg)
    assert r["profit"] == pytest.approx(avg - c)
    assert r["margin"] == pytest.approx((avg - c) / avg)
    assert r["return_on_cost"] == pytest.approx((avg - c) / c)


# ---- boundaries: purchase_price / costs zero are valid when C > 0 ----

def test_purchase_zero_costs_positive_valid():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == pytest.approx(50)
    assert r["return_on_cost"] == pytest.approx(1.0)
    assert r["margin"] == pytest.approx(0.5)


def test_costs_zero_purchase_positive_valid():
    r = evaluate_margin(50, [100], 0)
    assert r["profit"] == pytest.approx(50)
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_purchase_zero_costs_zero_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_purchase_zero_float_costs_zero_float_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000], 0.0)


def test_tiny_positive_total_cost_valid():
    r = evaluate_margin(1e-9, [100], 0)
    assert r["return_on_cost"] == pytest.approx((100 - 1e-9) / 1e-9)


@pytest.mark.parametrize("pp", [-1, -0.01, -1e-9])
def test_negative_purchase_invalid(pp):
    with pytest.raises(ValueError):
        evaluate_margin(pp, [8000], 2000)


@pytest.mark.parametrize("c", [-1, -0.01, -1e-9])
def test_negative_costs_invalid(c):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], c)


def test_negative_costs_offsetting_purchase_invalid():
    # C would be positive (4000) but costs negative
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1000)


def test_negative_purchase_offsetting_costs_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(-1000, [8000], 5000)


def test_negative_purchase_total_zero_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(-5, [8000], 5)


# ---- market prices ----

def test_empty_prices_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_zero_price_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_only_zero_price_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0], 2000)


def test_zero_float_price_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0.0, 8000], 2000)


@pytest.mark.parametrize("bad", [-1, -0.01, -1e-9])
def test_negative_price_invalid(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


def test_negative_price_first_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [-5, 8000, 9000], 2000)


def test_negative_price_offset_by_mean_still_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [-1, 100000], 2000)


@pytest.mark.parametrize("small", [0.01, 1e-9, 1])
def test_smallest_positive_price_valid(small):
    r = evaluate_margin(0, [small], 1)
    assert r["low"] == small
    assert r["high"] == small
    assert r["count"] == 1
    assert r["profit"] == pytest.approx(small - 1)


def test_two_identical_prices():
    r = evaluate_margin(10, [50, 50], 10)
    assert r["low"] == 50
    assert r["high"] == 50
    assert r["average"] == pytest.approx(50)
    assert r["count"] == 2


# ---- non-numbers ----

@pytest.mark.parametrize("bad", [True, False, "5000", None, [5000], 5000j])
def test_bad_purchase_type(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", [True, False, "2000", None, [2000], 2000j])
def test_bad_costs_type(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", [True, False, "8000", None, [8000], 8000j])
def test_bad_price_element_type(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


def test_bool_true_purchase_spec_example():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


def test_bool_costs_false_invalid_even_though_zero():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], False)


def test_bool_purchase_false_invalid_even_though_zero():
    with pytest.raises(ValueError):
        evaluate_margin(False, [8000], 100)


def test_bool_only_price_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [True], 2000)


# ---- market_prices must be a list ----

@pytest.mark.parametrize(
    "bad",
    [(8000, 10000), {8000, 10000}, 8000, "8000", None, {"a": 8000}, range(1, 3)],
)
def test_prices_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_prices_generator_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, (p for p in [8000, 9000]), 2000)


# ---- non-functional ----

def test_does_not_modify_input_list():
    prices = [12000, 8000, 10000]
    copy = list(prices)
    evaluate_margin(5000, prices, 2000)
    assert prices == copy


def test_does_not_modify_input_list_on_error():
    prices = [12000, 0, 10000]
    copy = list(prices)
    with pytest.raises(ValueError):
        evaluate_margin(5000, prices, 2000)
    assert prices == copy


def test_result_has_no_nan():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    for v in r.values():
        assert not math.isnan(v)


def test_repeated_calls_independent():
    a = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    b = evaluate_margin(9000, [8000], 2000)
    c = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert a == c
    assert b["count"] == 1
