import pytest
from feature import evaluate_margin


def test_basic():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert isinstance(r["count"], int)
    assert r["profit"] == 3000
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_loss():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["profit"] == -3000
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_float_inputs_not_rounded():
    r = evaluate_margin(1.5, [3.3, 4.4], 0.25)
    assert r["average"] == pytest.approx(3.85)
    assert r["profit"] == pytest.approx(3.85 - 1.75)
    assert r["margin"] == pytest.approx((3.85 - 1.75) / 3.85)


def test_zero_purchase_with_costs_ok():
    r = evaluate_margin(0, [100], 50)
    assert r["profit"] == 50
    assert r["return_on_cost"] == pytest.approx(1.0)


def test_zero_costs_with_purchase_ok():
    r = evaluate_margin(100, [200], 0)
    assert r["profit"] == 100


def test_does_not_modify_list():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]


@pytest.mark.parametrize("args", [
    (5000, [], 2000),
    (5000, [8000, 0], 2000),
    (5000, [8000, -5], 2000),
    (-1, [8000], 2000),
    (5000, [8000], -1),
    (0, [8000], 0),
    (True, [8000], 2000),
    (5000, [8000], True),
    (5000, [True], 2000),
    (5000, [8000, False], 2000),
    ("5000", [8000], 2000),
    (5000, [8000], "2000"),
    (5000, ["8000"], 2000),
    (None, [8000], 2000),
    (5000, [8000], None),
    (5000, [None], 2000),
    (5000, (8000, 10000), 2000),
    (5000, 8000, 2000),
    (5000, None, 2000),
    (5000, {8000}, 2000),
    (5000, "8000", 2000),
])
def test_value_errors(args):
    with pytest.raises(ValueError):
        evaluate_margin(*args)
