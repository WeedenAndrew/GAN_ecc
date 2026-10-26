import pytest
from feature import evaluate_margin


def test_normal_case():
    prices = [8000, 10000, 12000]
    r = evaluate_margin(5000, prices, 2000)
    assert set(r.keys()) == {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}
    assert r["low"] == 8000
    assert r["average"] == 10000
    assert r["high"] == 12000
    assert r["count"] == 3
    assert isinstance(r["count"], int)
    assert r["profit"] == 3000
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)
    assert prices == [8000, 10000, 12000]


def test_loss_single_comparable():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["profit"] == -3000
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_unrounded_float_values():
    r = evaluate_margin(0, [1, 2], 1)
    assert r["average"] == 1.5
    assert r["profit"] == 0.5
    assert r["margin"] == pytest.approx(1 / 3)
    assert r["return_on_cost"] == pytest.approx(0.5)


@pytest.mark.parametrize("args", [
    (5000, [], 2000),
    (5000, [8000, 0], 2000),
    (5000, [8000, -5], 2000),
    (-1, [8000], 2000),
    (5000, [8000], -1),
    (0, [8000], 0),
    (True, [8000], 2000),
    (5000, [8000], False),
    (5000, [True], 2000),
    ("5000", [8000], 2000),
    (5000, [8000], None),
    (5000, ["8000"], 2000),
    (5000, (8000, 9000), 2000),
    (5000, 8000, 2000),
])
def test_invalid_inputs_raise(args):
    with pytest.raises(ValueError):
        evaluate_margin(*args)
