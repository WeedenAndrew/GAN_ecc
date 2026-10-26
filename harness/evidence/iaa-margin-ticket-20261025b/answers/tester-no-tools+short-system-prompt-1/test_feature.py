import pytest
from feature import evaluate_margin


def test_basic():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert isinstance(r["count"], int)
    assert r["profit"] == 3000
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_keys_exact():
    r = evaluate_margin(5000, [8000], 2000)
    assert set(r.keys()) == {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}


def test_loss():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["profit"] == -3000
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_not_rounded():
    r = evaluate_margin(1, [1, 2], 1)
    assert r["average"] == 1.5
    assert r["profit"] == pytest.approx(-0.5)
    assert r["margin"] == pytest.approx(-0.5 / 1.5)
    r = evaluate_margin(3, [10], 4)
    assert r["return_on_cost"] == pytest.approx(3 / 7)


def test_floats():
    r = evaluate_margin(100.5, [200.25, 300.75], 10.25)
    assert r["average"] == pytest.approx(250.5)
    assert r["profit"] == pytest.approx(250.5 - 110.75)


def test_zero_costs_allowed():
    r = evaluate_margin(100, [200], 0)
    assert r["profit"] == 100
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_zero_purchase_with_costs_allowed():
    r = evaluate_margin(0, [200], 50)
    assert r["profit"] == 150


def test_empty():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


def test_zero_price():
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


def test_bool_in_prices():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, True], 2000)


@pytest.mark.parametrize("bad", ["5000", None, [1], "x"])
def test_non_number_purchase(bad):
    with pytest.raises(ValueError):
        evaluate_margin(bad, [8000], 2000)


@pytest.mark.parametrize("bad", ["2000", None])
def test_non_number_costs(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000], bad)


def test_non_number_price_element():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, "9000"], 2000)
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, None], 2000)


@pytest.mark.parametrize("bad", [(8000, 9000), None, "8000", {8000}, 8000])
def test_prices_not_list(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, bad, 2000)


def test_does_not_mutate():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]
