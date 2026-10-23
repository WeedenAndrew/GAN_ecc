import copy
import math

import pytest

from feature import evaluate_margin


EXPECTED_KEYS = {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# ---------------------------------------------------------------------------
# Spec examples
# ---------------------------------------------------------------------------

def test_spec_example_profitable():
    result = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert result["low"] == pytest.approx(8000)
    assert result["average"] == pytest.approx(10000)
    assert result["high"] == pytest.approx(12000)
    assert result["count"] == 3
    assert result["profit"] == pytest.approx(3000)
    assert result["margin"] == pytest.approx(0.3)
    assert result["return_on_cost"] == pytest.approx(3000 / 7000)


def test_spec_example_single_comparable_loss():
    result = evaluate_margin(9000, [8000], 2000)
    assert result["low"] == pytest.approx(8000)
    assert result["average"] == pytest.approx(8000)
    assert result["high"] == pytest.approx(8000)
    assert result["count"] == 1
    assert result["profit"] == pytest.approx(-3000)
    assert result["margin"] == pytest.approx(-0.375)
    assert result["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_spec_example_empty_market_prices_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_spec_example_zero_market_price_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_spec_example_zero_total_cost_raises():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_spec_example_bool_purchase_price_raises():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


# ---------------------------------------------------------------------------
# Return shape
# ---------------------------------------------------------------------------

def test_returns_dict_with_exactly_expected_keys():
    result = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert isinstance(result, dict)
    assert set(result.keys()) == EXPECTED_KEYS


def test_count_is_int_not_bool():
    result = evaluate_margin(9000, [8000], 2000)
    assert type(result["count"]) is int


def test_other_values_are_numbers():
    result = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    for key in EXPECTED_KEYS - {"count"}:
        assert _is_number(result[key]), key


# ---------------------------------------------------------------------------
# Market range
# ---------------------------------------------------------------------------

def test_range_with_unsorted_prices():
    result = evaluate_margin(1000, [12000, 8000, 10000, 9000], 500)
    assert result["low"] == pytest.approx(8000)
    assert result["high"] == pytest.approx(12000)
    assert result["average"] == pytest.approx(39000 / 4)
    assert result["count"] == 4


def test_average_is_arithmetic_mean_not_median():
    result = evaluate_margin(1000, [1000, 1000, 10000], 0)
    assert result["average"] == pytest.approx(4000)


def test_duplicate_prices_are_counted():
    result = evaluate_margin(1000, [5000, 5000, 5000], 0)
    assert result["count"] == 3
    assert result["low"] == pytest.approx(5000)
    assert result["high"] == pytest.approx(5000)
    assert result["average"] == pytest.approx(5000)


def test_float_market_prices():
    result = evaluate_margin(1000.5, [2000.25, 3000.75], 499.5)
    assert result["low"] == pytest.approx(2000.25)
    assert result["high"] == pytest.approx(3000.75)
    assert result["average"] == pytest.approx(2500.5)
    assert result["profit"] == pytest.approx(2500.5 - 1500.0)


# ---------------------------------------------------------------------------
# Profit / margin / return on cost arithmetic
# ---------------------------------------------------------------------------

def test_revenue_uses_average_not_low_or_high():
    result = evaluate_margin(4000, [6000, 14000], 1000)
    # R = 10000, C = 5000
    assert result["profit"] == pytest.approx(5000)
    assert result["margin"] == pytest.approx(0.5)
    assert result["return_on_cost"] == pytest.approx(1.0)


def test_break_even_gives_zero_profit():
    result = evaluate_margin(7000, [10000], 3000)
    assert result["profit"] == pytest.approx(0)
    assert result["margin"] == pytest.approx(0)
    assert result["return_on_cost"] == pytest.approx(0)


def test_zero_purchase_price_with_positive_costs_is_valid():
    result = evaluate_margin(0, [10000], 2000)
    assert result["profit"] == pytest.approx(8000)
    assert result["margin"] == pytest.approx(0.8)
    assert result["return_on_cost"] == pytest.approx(4.0)


def test_zero_costs_with_positive_purchase_price_is_valid():
    result = evaluate_margin(5000, [10000], 0)
    assert result["profit"] == pytest.approx(5000)
    assert result["margin"] == pytest.approx(0.5)
    assert result["return_on_cost"] == pytest.approx(1.0)


def test_large_loss_margin_below_minus_one():
    result = evaluate_margin(20000, [5000], 5000)
    # R = 5000, C = 25000, profit = -20000
    assert result["profit"] == pytest.approx(-20000)
    assert result["margin"] == pytest.approx(-4.0)
    assert result["return_on_cost"] == pytest.approx(-0.8)


def test_values_are_not_rounded():
    result = evaluate_margin(1000, [3000], 1000)
    # R = 3000, C = 2000, profit = 1000
    assert result["margin"] == pytest.approx(1 / 3, rel=1e-12)
    assert result["margin"] != round(result["margin"], 2)
    assert result["return_on_cost"] == pytest.approx(0.5)


def test_non_rounded_average():
    result = evaluate_margin(0, [1, 2, 2], 1)
    assert result["average"] == pytest.approx(5 / 3, rel=1e-12)
    assert result["profit"] == pytest.approx(5 / 3 - 1, rel=1e-12)


def test_small_positive_market_price_is_valid():
    result = evaluate_margin(0, [0.01], 0.01)
    assert result["profit"] == pytest.approx(0)


def test_results_are_finite():
    result = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    for key in EXPECTED_KEYS:
        assert math.isfinite(result[key]), key


# ---------------------------------------------------------------------------
# Errors: market prices
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("prices", [
    [0],
    [-1],
    [8000, -5000],
    [-0.01],
    [0.0, 8000],
])
def test_non_positive_market_price_raises(prices):
    with pytest.raises(ValueError):
        evaluate_margin(5000, prices, 2000)


@pytest.mark.parametrize("prices", [
    (8000, 10000),
    {8000, 10000},
    "8000",
    8000,
    None,
    {"a": 8000},
])
def test_market_prices_not_a_list_raises(prices):
    with pytest.raises(ValueError):
        evaluate_margin(5000, prices, 2000)


@pytest.mark.parametrize("prices", [
    [8000, "10000"],
    [None],
    [True],
    [8000, False],
    [[8000]],
    [8000, 1 + 2j],
])
def test_non_number_market_price_raises(prices):
    with pytest.raises(ValueError):
        evaluate_margin(5000, prices, 2000)


# ---------------------------------------------------------------------------
# Errors: purchase price and costs
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("purchase_price", [-1, -0.01, -5000])
def test_negative_purchase_price_raises(purchase_price):
    with pytest.raises(ValueError):
        evaluate_margin(purchase_price, [8000], 2000)


@pytest.mark.parametrize("costs", [-1, -0.01, -2000])
def test_negative_costs_raises(costs):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], costs)


def test_zero_total_cost_with_floats_raises():
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000.0], 0.0)


@pytest.mark.parametrize("purchase_price", [True, False, "5000", None, [5000], 1 + 0j])
def test_non_number_purchase_price_raises(purchase_price):
    with pytest.raises(ValueError):
        evaluate_margin(purchase_price, [8000], 2000)


@pytest.mark.parametrize("costs", [True, False, "2000", None, [2000], 1 + 0j])
def test_non_number_costs_raises(costs):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], costs)


def test_bool_costs_true_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], True)


# ---------------------------------------------------------------------------
# Accepted number types
# ---------------------------------------------------------------------------

def test_int_and_float_mixed_inputs_accepted():
    result = evaluate_margin(5000.0, [8000, 10000.0, 12000], 2000)
    assert result["average"] == pytest.approx(10000)
    assert result["profit"] == pytest.approx(3000)


def test_all_float_inputs_match_int_inputs():
    a = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    b = evaluate_margin(5000.0, [8000.0, 10000.0, 12000.0], 2000.0)
    for key in EXPECTED_KEYS:
        assert a[key] == pytest.approx(b[key]), key


# ---------------------------------------------------------------------------
# Non-functional: input not modified, deterministic
# ---------------------------------------------------------------------------

def test_does_not_modify_market_prices_list():
    prices = [12000, 8000, 10000]
    snapshot = copy.deepcopy(prices)
    evaluate_margin(5000, prices, 2000)
    assert prices == snapshot
    assert len(prices) == 3


def test_does_not_modify_list_on_error():
    prices = [8000, 0, 12000]
    snapshot = list(prices)
    with pytest.raises(ValueError):
        evaluate_margin(5000, prices, 2000)
    assert prices == snapshot


def test_repeated_calls_give_same_result():
    prices = [8000, 10000, 12000]
    first = evaluate_margin(5000, prices, 2000)
    second = evaluate_margin(5000, prices, 2000)
    assert first == second


def test_result_is_independent_dict_each_call():
    first = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    first["profit"] = -1
    second = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert second["profit"] == pytest.approx(3000)
