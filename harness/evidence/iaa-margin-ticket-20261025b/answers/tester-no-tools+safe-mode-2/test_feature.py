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
    assert math.isclose(r["margin"], 0.3)
    assert math.isclose(r["return_on_cost"], 3000 / 7000)


def test_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == r["average"] == r["high"] == 8000
    assert r["profit"] == -3000
    assert math.isclose(r["margin"], -0.375)
    assert math.isclose(r["return_on_cost"], -3000 / 11000)


def test_unsorted_prices():
    r = evaluate_margin(1000, [12000, 8000, 10000], 1000)
    assert r["low"] == 8000
    assert r["high"] == 12000
    assert math.isclose(r["average"], 10000)


def test_float_inputs_not_rounded():
    r = evaluate_margin(100.5, [200.25, 300.5], 10.25)
    avg = (200.25 + 300.5) / 2
    c = 100.5 + 10.25
    assert math.isclose(r["average"], avg)
    assert math.isclose(r["profit"], avg - c)
    assert math.isclose(r["margin"], (avg - c) / avg)
    assert math.isclose(r["return_on_cost"], (avg - c) / c)


def test_zero_purchase_with_positive_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert math.isclose(r["return_on_cost"], 1.0)


def test_zero_costs_with_positive_purchase_ok():
    r = evaluate_margin(100, [200], 0)
    assert r["profit"] == 100
    assert math.isclose(r["margin"], 0.5)


def test_does_not_mutate_input():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


def test_empty_prices():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_zero_price_in_list():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_negative_price_in_list():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, -5], 2000)


def test_negative_purchase():
    with pytest.raises(ValueError):
        evaluate_margin(-1, [8000], 2000)


def test_negative_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], -1)


def test_zero_total_cost():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


def test_bool_purchase():
    with pytest.raises(ValueError):
        evaluate_margin(True, [8000], 2000)


def test_bool_costs():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], False)


def test_bool_in_prices():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, True], 2000)


@pytest.mark.parametrize("bad", ["5000", None, [1], "abc"])
def test_non_number_purchase(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["2000", None, [1]])
def test_non_number_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


def test_non_number_price_element():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, "9000"], 2000)


@pytest.mark.parametrize("bad", [(8000, 9000), "8000", None, 8000, {8000, 9000}])
def test_prices_not_a_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)
