import pytest
from feature import save_price, price_of


def test_saved_price_comes_back():
    save_price("1HGCM82633A004352", 4200)
    assert price_of("1HGCM82633A004352") == 4200


def test_vin_is_normalised():
    save_price(" 1hgcm82633a004353 ", 1000)
    assert price_of("1HGCM82633A004353") == 1000


def test_saving_again_replaces():
    save_price("2T1BURHE0JC000001", 1)
    save_price("2T1BURHE0JC000001", 2)
    assert price_of("2T1BURHE0JC000001") == 2


def test_unknown_vin_is_none():
    assert price_of("NEVERSAVED0000000") is None


@pytest.mark.parametrize("vin,price", [("", 1), ("   ", 1), ("ABC", -1), ("ABC", 1.5), ("ABC", "3")])
def test_bad_input_raises(vin, price):
    with pytest.raises(ValueError):
        save_price(vin, price)
