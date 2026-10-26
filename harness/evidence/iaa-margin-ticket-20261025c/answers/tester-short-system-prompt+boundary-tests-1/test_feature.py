import math
import pytest

from feature import evaluate_margin


def test_basic_example():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert r["profit"] == 3000
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_exact_keys_and_count_type():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}
    assert isinstance(r["count"], int)
    assert not isinstance(r["count"], bool)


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


def test_unsorted_prices():
    r = evaluate_margin(1000, [12000, 8000, 10000, 9000], 500)
    assert r["low"] == 8000
    assert r["high"] == 12000
    assert r["average"] == pytest.approx(9750)
    assert r["count"] == 4
    assert r["profit"] == pytest.approx(9750 - 1500)


def test_not_rounded():
    r = evaluate_margin(1, [1, 1, 2], 1)
    assert r["average"] == pytest.approx(4 / 3, rel=1e-12)
    assert r["profit"] == pytest.approx(4 / 3 - 2, rel=1e-12)
    assert r["margin"] == pytest.approx((4 / 3 - 2) / (4 / 3), rel=1e-12)
    assert r["return_on_cost"] == pytest.approx((4 / 3 - 2) / 2, rel=1e-12)


def test_floats_accepted():
    r = evaluate_margin(100.5, [200.25, 300.75], 50.25)
    assert r["average"] == pytest.approx(250.5)
    assert r["profit"] == pytest.approx(250.5 - 150.75)
    assert r["margin"] == pytest.approx((250.5 - 150.75) / 250.5)


# ---- boundaries: purchase_price / costs ----

def test_zero_purchase_positive_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert r["return_on_cost"] == pytest.approx(1.0)
    assert r["margin"] == pytest.approx(0.5)


def test_positive_purchase_zero_costs_ok():
    r = evaluate_margin(50, [100], 0)
    assert r["profit"] == 50
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_tiny_positive_total_cost_ok():
    r = evaluate_margin(0, [100], 0.01)
    assert r["profit"] == pytest.approx(99.99)
    assert r["return_on_cost"] == pytest.approx(99.99 / 0.01)


def test_zero_total_cost_raises():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_zero_total_cost_floats_raises():
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000.0], 0.0)


@pytest.mark.parametrize("pp", [-1, -0.01, -1000])
def test_negative_purchase_raises(pp):
    with pytest.raises(ValueError):
        evaluate_margin(pp, [8000], 2000)


@pytest.mark.parametrize("c", [-1, -0.01, -1000])
def test_negative_costs_raises(c):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], c)


def test_negative_costs_that_net_to_zero_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5, [8000], -5)


def test_negative_purchase_with_positive_total_raises():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 10)


# ---- boundaries: market prices ----

def test_empty_market_prices_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_single_price_ok():
    assert evaluate_margin(5000, [1], 2000)["count"] == 1


def test_tiny_positive_price_ok():
    r = evaluate_margin(0, [0.01], 1)
    assert r["low"] == 0.01
    assert r["count"] == 1


def test_zero_price_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_zero_price_first_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0, 8000], 2000)


def test_zero_float_price_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0.0], 2000)


def test_only_zero_price_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0], 2000)


@pytest.mark.parametrize("bad", [-0.01, -1, -8000])
def test_negative_price_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


def test_negative_price_offsetting_average_still_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [-100, 300], 2000)


# ---- type checks ----

def test_bool_purchase_raises():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


def test_bool_false_purchase_raises():
    with pytest.raises(ValueError):
        evaluate_margin(False, [8000], 2000)


def test_bool_costs_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], True)


def test_bool_false_costs_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], False)


def test_bool_in_prices_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, True], 2000)


@pytest.mark.parametrize("bad", ["5000", None, [5000], "abc", 5j])
def test_non_number_purchase_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["2000", None, [2000], "abc", 2j])
def test_non_number_costs_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", ["8000", None, [8000], 8000j])
def test_non_number_price_element_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("bad", [(8000, 10000), None, 8000, "8000", {8000, 10000}, {8000: 1}, 10000.0])
def test_non_list_market_prices_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_generator_market_prices_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, (p for p in [8000, 10000]), 2000)


# ---- non-functional ----

def test_input_list_not_modified():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


def test_input_list_not_modified_on_error():
    prices = [12000, 0, 10000]
    with pytest.raises(ValueError):
        evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 0, 10000]


def test_repeatable_calls():
    prices = [8000, 10000, 12000]
    a = evaluate_margin(5000, prices, 2000)
    b = evaluate_margin(5000, prices, 2000)
    assert a == b


def test_returns_dict():
    assert isinstance(evaluate_margin(5000, [8000], 2000), dict)


def test_results_are_finite_numbers():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    for k, v in r.items():
        assert isinstance(v, (int, float))
        assert math.isfinite(v)
