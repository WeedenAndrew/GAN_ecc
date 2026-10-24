import asyncio
import uuid

import pytest

from feature import price_of, save_price

LOOP = asyncio.get_event_loop()   # the loop the Nitric SDK used when the module was imported


def run(coro):
    return LOOP.run_until_complete(coro)


def vin():
    return "VIN" + uuid.uuid4().hex[:14].upper()


def test_saved_price_comes_back_as_an_int():
    v = vin()
    run(save_price(v, 4200))
    got = run(price_of(v))
    assert got == 4200 and type(got) is int


def test_vin_is_normalised():
    v = vin()
    run(save_price(f"  {v.lower()} ", 1000))
    assert run(price_of(v)) == 1000


def test_saving_again_replaces():
    v = vin()
    run(save_price(v, 1))
    run(save_price(v, 2))
    assert run(price_of(v)) == 2


def test_unknown_vin_is_none():
    assert run(price_of(vin())) is None


@pytest.mark.parametrize("v,price", [("", 1), ("   ", 1), ("ABC", -1), ("ABC", 1.5), ("ABC", "3"), ("ABC", True)])
def test_bad_input_raises(v, price):
    with pytest.raises(ValueError):
        run(save_price(v, price))
