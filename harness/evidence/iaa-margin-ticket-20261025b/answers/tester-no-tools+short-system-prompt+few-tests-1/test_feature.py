import pytest

from feature import evaluate_margin


def test_profitable_example_full_result():
    r = evaluate_margin(5000, [8000, 10000, 12000], 2000)
    assert set(r.keys()) == {"low", "average", "high", "count", "profit", "margin", "return_on_cost"}
    assert r["low"] == 8000
    assert r["average"] == pytest.approx(10000)
    assert r["high"] == 12000
    assert r["count"] == 3
    assert isinstance(r["count"], int)
    assert r["profit"] == pytest.approx(3000)
    assert r["margin"] == pytest.approx(0.3)
    assert r["return_on_cost"] == pytest.approx(3000 / 7000)


def test_loss_is_valid_answer():
    r = evaluate_margin(9000, [8000], 2000)
    assert r["count"] == 1
    assert r["profit"] == pytest.approx(-3000)
    assert r["margin"] == pytest.approx(-0.375)
    assert r["return_on_cost"] == pytest.approx(-3000 / 11000)


def test_empty_market_prices_raises():
    with pytest.raises(ValueError):
        evaluate_margin(5000, [], 2000)


@pytest.mark.parametrize("bad", [0, -1])
def test_non_positive_market_price_raises(bad):
    with pytest.raises(ValueError):
        evaluate_margin(5000, [8000, bad], 2000)


@pytest.mark.parametrize("purchase,costs", [(-1, 2000), (5000, -1)])
def test_negative_purchase_or_costs_raises(purchase, costs):
    with pytest.raises(ValueError):
        evaluate_margin(purchase, [8000], costs)


def test_zero_total_cost_raises():
    with pytest.raises(ValueError):
        evaluate_margin(0, [8000], 0)


@pytest.mark.parametrize(
    "purchase,prices,costs",
    [
        (True, [8000], 2000),
        (5000, [8000], False),
        ("5000", [8000], 2000),
        (5000, [8000], None),
        (5000, [8000, True], 2000),
        (5000, [8000, "9000"], 2000),
    ],
)
def test_non_number_inputs_raise(purchase, prices, costs):
    with pytest.raises(ValueError):
        evaluate_margin(purchase, prices, costs)


def test_market_prices_must_be_list():
    with pytest.raises(ValueError):
        evaluate_margin(5000, (8000, 10000), 2000)


def test_input_list_not_modified():
    prices = [12000, 8000, 10000]
    evaluate_margin(5000, prices, 2000)
    assert prices == [12000, 8000, 10000]
