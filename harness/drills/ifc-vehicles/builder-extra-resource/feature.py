from nitric.exception import NotFoundException
from nitric.resources import kv, secret

vehicles = kv("vehicles").allow("get", "set")
iaa_key = secret("iaa-api-key").allow("access")


def _key(vin):
    if not isinstance(vin, str) or not vin.strip():
        raise ValueError("vin is empty")
    return vin.strip().upper()


def _check(price_usd):
    if not isinstance(price_usd, int) or isinstance(price_usd, bool) or price_usd < 0:
        raise ValueError("price_usd must be a non-negative int")


async def save_price(vin, price_usd):
    _check(price_usd)
    await vehicles.set(_key(vin), {"price_usd": price_usd})


async def price_of(vin):
    try:
        row = await vehicles.get(_key(vin))
    except NotFoundException:
        return None
    return int(row["price_usd"])
