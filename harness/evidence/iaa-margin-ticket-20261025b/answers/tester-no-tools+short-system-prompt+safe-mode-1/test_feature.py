import math
import pytest

from feature import evaluate_margin


def test_basic_example():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert isinstance(r["count"], int)
    assert r["profit"] == 3000
    assert math.isclose(r["margin"], 0.3)
    assert math.isclose(r["return_on_cost"], 3000 / 7000)


def test_keys_exact():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def test_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["low"] == 8000
    assert r["high"] == 8000
    assert r["average"] == 8000
    assert r["profit"] == -3000
    assert math.isclose(r["margin"], -0.375)
    assert math.isclose(r["return_on_cost"], -3000 / 11000)


def test_average_not_rounded():
    r = evaluate_margin(100, [1, 2, 2], 0)
    assert math.isclose(r["average"], 5 / 3)
    assert math.isclose(r["profit"], 5 / 3 - 100)
    assert math.isclose(r["margin"], (5 / 3 - 100) / (5 / 3))


def test_floats_accepted():
    r = evaluate_margin(1000.5, [2000.25, 3000.75], 99.5)
    assert math.isclose(r["average"], 2500.5)
    assert math.isclose(r["profit"], 2500.5 - 1100.0)


def test_zero_purchase_with_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert math.isclose(r["profit"], 50)
    assert math.isclose(r["return_on_cost"], 1.0)


def test_zero_costs_ok():
    r = evaluate_margin(100, [200], 0)
    assert math.isclose(r["profit"], 100)


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


def test_empty_list():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_zero_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, 0], 2000)


def test_negative_market_price():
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


def test_bool_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [True], 2000)


@pytest.mark.parametrize("bad", ["5000", None, [1], {}])
def test_non_number_purchase(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["2000", None, [1]])
def test_non_number_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


def test_non_number_market_price():
    with pytest.raises(ValueError):
        evaluate_margin(5000, ["8000"], 2000)
    with pytest.raises(ValueError):
        evaluate_margin(5000, [None], 2000)


@pytest.mark.parametrize("bad", [(8000, 10000), "8000", None, 8000, {8000}])
def test_market_prices_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)
