import pytest
from feature import evaluate_margin


EXPECTED_KEYS = {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def test_spec_example_profit():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert r["low"] == 8000
    assert r["average"] == pytest.approx(10000)
    assert r["high"] == 12000
    assert r["count"] == 3
    assert r["profit"] == pytest.approx(3000)
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_spec_example_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["low"] == 8000
    assert r["average"] == pytest.approx(8000)
    assert r["high"] == 8000
    assert r["count"] == 1
    assert r["profit"] == pytest.approx(-3000)
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_exact_keys_and_count_type():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == EXPECTED_KEYS
    assert type(r["count"]) is int
    for k in EXPECTED_KEYS - {"count"}:
        assert isinstance(r[k], (int, float))
        assert not isinstance(r[k], bool)


def test_two_comparables_average():
    r = evaluate_margin(1000, [2000, 3000], 0)
    assert r["count"] == 2
    assert r["low"] == 2000
    assert r["high"] == 3000
    assert r["average"] == pytest.approx(2500)
    assert r["profit"] == pytest.approx(1500)
    assert r["margin"] == pytest.approx(0.6)
    assert r["return_on_cost"] == pytest.approx(1.5)


def test_unsorted_prices_low_high():
    r = evaluate_margin(100, [300, 100, 200], 50)
    assert r["low"] == 100
    assert r["high"] == 300
    assert r["average"] == pytest.approx(200)
    assert r["count"] == 3


def test_float_inputs_not_rounded():
    r = evaluate_margin(100.5, [200.25, 300.75], 10.125)
    avg = (200.25 + 300.75) / 2
    c = 100.5 + 10.125
    assert r["average"] == pytest.approx(avg)
    assert r["profit"] == pytest.approx(avg - c)
    assert r["margin"] == pytest.approx((avg - c) / avg)
    assert r["return_on_cost"] == pytest.approx((avg - c) / c)


def test_not_rounded_third():
    r = evaluate_margin(1, [3], 0)
    assert r["profit"] == pytest.approx(2)
    r = evaluate_margin(1, [1, 1, 2], 0)
    assert r["average"] == pytest.approx(4 / 3, rel=1e-12)
    assert r["profit"] == pytest.approx(1 / 3, rel=1e-12)


# profit sign boundary
def test_profit_exactly_zero():
    r = evaluate_margin(500, [1000], 500)
    assert r["profit"] == 0
    assert r["margin"] == 0
    assert r["return_on_cost"] == 0


def test_profit_just_above_zero():
    r = evaluate_margin(500, [1001], 500)
    assert r["profit"] == pytest.approx(1)
    assert r["margin"] > 0
    assert r["return_on_cost"] > 0


def test_profit_just_below_zero():
    r = evaluate_margin(500, [999], 500)
    assert r["profit"] == pytest.approx(-1)
    assert r["margin"] < 0
    assert r["return_on_cost"] < 0


# market price > 0 boundary
def test_market_price_zero_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_market_price_zero_only_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0], 2000)


def test_market_price_zero_float_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [0.0, 100.0], 2000)


def test_market_price_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -1], 2000)


def test_market_price_slightly_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [-0.01], 2000)


def test_market_price_negative_first_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [-5, 8000, 9000], 2000)


def test_market_price_tiny_positive_valid():
    r = evaluate_margin(0, [0.01], 1)
    assert r["low"] == pytest.approx(0.01)
    assert r["count"] == 1
    assert r["profit"] == pytest.approx(0.01 - 1)


def test_market_price_one_valid():
    r = evaluate_margin(0, [1], 1)
    assert r["profit"] == 0


def test_market_price_tiny_positive_among_others():
    r = evaluate_margin(1, [0.001, 10], 0)
    assert r["low"] == pytest.approx(0.001)
    assert r["count"] == 2


# empty / count boundary
def test_empty_list_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


# purchase_price boundary
def test_purchase_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 2000)


def test_purchase_slightly_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(-0.01, [8000], 2000)


def test_purchase_zero_valid_with_costs():
    r = evaluate_margin(0, [8000], 2000)
    assert r["profit"] == pytest.approx(6000)
    assert r["return_on_cost"] == pytest.approx(3.0)
    assert r["margin"] == pytest.approx(0.75)


def test_purchase_tiny_positive_valid():
    r = evaluate_margin(0.01, [8000], 0)
    assert r["profit"] == pytest.approx(7999.99)


# costs boundary
def test_costs_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1)


def test_costs_slightly_negative_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -0.01)


def test_costs_negative_cancelling_purchase_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(100, [8000], -100)


def test_costs_zero_valid_with_purchase():
    r = evaluate_margin(5000, [8000], 0)
    assert r["profit"] == pytest.approx(3000)
    assert r["return_on_cost"] == pytest.approx(0.6)


def test_costs_tiny_positive_valid():
    r = evaluate_margin(5000, [8000], 0.01)
    assert r["profit"] == pytest.approx(2999.99)


# total cost zero boundary
def test_total_cost_zero_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_total_cost_zero_floats_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(0.0, [8000.0], 0.0)


def test_total_cost_just_above_zero_valid():
    r = evaluate_margin(0, [10], 0.5)
    assert r["return_on_cost"] == pytest.approx(9.5 / 0.5)


# bool not a number
@pytest.mark.parametrize("flag", [True, False])
def test_bool_purchase_invalid(flag):
    with pytest.raises(ValueError):
        evaluate_margin(flag, [8000], 2000)


@pytest.mark.parametrize("flag", [True, False])
def test_bool_costs_invalid(flag):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], flag)


@pytest.mark.parametrize("flag", [True, False])
def test_bool_in_prices_invalid(flag):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [flag], 2000)


def test_bool_among_valid_prices_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, True], 2000)


# non-numbers
@pytest.mark.parametrize("bad", ["5000", None, [5000], "", b"1", 1 + 2j])
def test_non_number_purchase_invalid(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["2000", None, [2000], "", b"1", 1 + 2j])
def test_non_number_costs_invalid(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


@pytest.mark.parametrize("bad", ["8000", None, [8000], "", b"1", 1 + 2j])
def test_non_number_price_item_invalid(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [bad], 2000)


def test_non_number_price_item_among_valid_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, "9000", 10000], 2000)


# market_prices must be a list
def test_prices_tuple_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, (8000, 10000), 2000)


def test_prices_set_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, {8000, 10000}, 2000)


def test_prices_none_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, None, 2000)


def test_prices_scalar_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, 8000, 2000)


def test_prices_string_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, "8000", 2000)


def test_prices_generator_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, (p for p in [8000, 9000]), 2000)


def test_prices_dict_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, {8000: 1}, 2000)


def test_prices_range_invalid():
    with pytest.raises(ValueError):
        evaluate_margin(5000, range(1, 3), 2000)


# no mutation
def test_does_not_modify_input_list():
    prices = [12000, 8000, 10000]
    original = list(prices)
    evaluate_margin(5000, prices, 2000)
    assert prices == original


def test_does_not_modify_single_item_list():
    prices = [8000]
    evaluate_margin(9000, prices, 2000)
    assert prices == [8000]


def test_repeatable_calls_same_result():
    prices = [8000, 10000, 12000]
    a = evaluate_margin(5000, prices, 2000)
    b = evaluate_margin(5000, prices, 2000)
    assert a == b


def test_int_and_float_equivalent():
    a = evaluate_margin(5000, [8000, 10000], 2000)
    b = evaluate_margin(5000.0, [8000.0, 10000.0], 2000.0)
    for k in EXPECTED_KEYS:
        assert a[k] == pytest.approx(b[k])
