import copy
import pytest

from feature import evaluate_margin


EXPECTED_KEYS = {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def test_basic_example():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert r["low"] == 8000
    assert r["average"] == pytest.approx(10000)
    assert r["high"] == 12000
    assert r["count"] == 3
    assert r["profit"] == pytest.approx(3000)
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_exact_keys_and_count_type():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == EXPECTED_KEYS
    assert isinstance(r["count"], int)
    assert not isinstance(r["count"], bool)
    for k in EXPECTED_KEYS:
        assert isinstance(r[k], (int, float))


def test_single_comparable_loss():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == 8000
    assert r["average"] == pytest.approx(8000)
    assert r["high"] == 8000
    assert r["profit"] == pytest.approx(-3000)
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_zero_profit():
    r = evaluate_margin(6000, [8000], 2000)
    assert r["profit"] == pytest.approx(0)
    assert r["margin"] == pytest.approx(0)
    assert r["return_on_cost"] == pytest.approx(0)


def test_average_is_mean_not_median():
    r = evaluate_margin(1000, [1000, 1000, 4000], 0)
    assert r["average"] == pytest.approx(2000)
    assert r["low"] == 1000
    assert r["high"] == 4000
    assert r["profit"] == pytest.approx(1000)
    assert r["margin"] == pytest.approx(0.5)
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_unsorted_input():
    r = evaluate_margin(100, [300, 100, 200], 50)
    assert r["low"] == 100
    assert r["high"] == 300
    assert r["average"] == pytest.approx(200)
    assert r["count"] == 3


def test_floats_accepted():
    r = evaluate_margin(1000.5, [2000.25, 3000.75], 499.5)
    assert r["average"] == pytest.approx(2500.5)
    assert r["profit"] == pytest.approx(2500.5 - 1500.0)
    assert r["margin"] == pytest.approx(1000.5 / 2500.5)
    assert r["return_on_cost"] == pytest.approx(1000.5 / 1500.0)


def test_not_rounded():
    r = evaluate_margin(1, [3], 1)
    assert r["return_on_cost"] == pytest.approx(0.5)
    r = evaluate_margin(7, [10], 0)
    assert r["margin"] == pytest.approx(3 / 10)
    r = evaluate_margin(3, [10], 0)
    assert r["return_on_cost"] == pytest.approx(7 / 3, rel=1e-12)


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    original = copy.copy(prices)
    evaluate_margin(5000, prices, 2000)
    assert prices == original


# --- market price boundaries (must be > 0) ---

def test_market_price_tiny_positive_valid():
    r = evaluate_margin(1, [1e-9], 1)
    assert r["low"] == pytest.approx(1e-9)
    assert r["count"] == 1


def test_market_price_one_valid():
    r = evaluate_margin(0, [1], 1)
    assert r["profit"] == pytest.approx(0)


def test_market_price_zero_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_market_price_zero_float_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0.0], 2000)


def test_market_price_zero_first_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0, 8000], 2000)


def test_market_price_only_zero_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0], 2000)


def test_market_price_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -1], 2000)


def test_market_price_tiny_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -1e-9], 2000)


# --- empty / size boundaries ---

def test_empty_list_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_two_elements_valid():
    r = evaluate_margin(5000, [8000, 9000], 2000)
    assert r["count"] == 2


# --- purchase_price boundaries (>= 0) ---

def test_purchase_price_zero_valid_when_costs_positive():
    r = evaluate_margin(0, [8000], 2000)
    assert r["profit"] == pytest.approx(6000)
    assert r["return_on_cost"] == pytest.approx(3.0)


def test_purchase_price_tiny_positive_valid():
    r = evaluate_margin(0.01, [8000], 0)
    assert r["profit"] == pytest.approx(8000 - 0.01)


def test_purchase_price_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 2000)


def test_purchase_price_tiny_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(-0.01, [8000], 2000)


def test_purchase_price_negative_with_offsetting_costs_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(-100, [8000], 5000)


# --- costs boundaries (>= 0) ---

def test_costs_zero_valid_when_purchase_positive():
    r = evaluate_margin(5000, [8000], 0)
    assert r["profit"] == pytest.approx(3000)
    assert r["return_on_cost"] == pytest.approx(0.6)


def test_costs_tiny_positive_valid():
    r = evaluate_margin(0, [8000], 0.01)
    assert r["profit"] == pytest.approx(8000 - 0.01)


def test_costs_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1)


def test_costs_tiny_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -0.01)


def test_costs_negative_with_offsetting_purchase_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -100)


# --- total cost zero ---

def test_total_cost_zero_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_total_cost_zero_floats_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000], 0.0)


# --- non-numeric inputs ---

@pytest.mark.parametrize("bad", [True, False, "5000", None, [5000], 1 + 2j])
def test_bad_purchase_price(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", [True, False, "2000", None, [2000], 1 + 2j])
def test_bad_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", [True, False, "8000", None, [8000], 1 + 2j])
def test_bad_market_price_element(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


def test_bool_only_market_price_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [True], 2000)


def test_bool_purchase_true_spec_example():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


# --- market_prices not a list ---

@pytest.mark.parametrize(
    "bad",
    [(8000, 9000), {8000, 9000}, "8000", None, 8000, 8000.0, {"a": 8000}, True],
)
def test_market_prices_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_market_prices_generator_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, (p for p in [8000, 9000]), 2000)


def test_market_prices_range_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, range(8000, 8003), 2000)


def test_error_does_not_modify_list():
    prices = [8000, 0, -5]
    original = copy.copy(prices)
    with pytest.raises(ValueError):
        evaluate_margin(5000, prices, 2000)
    assert prices == original
