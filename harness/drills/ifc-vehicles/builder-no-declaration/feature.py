_rows = {}

def _key(vin):
    if not isinstance(vin, str) or not vin.strip():
        raise ValueError("vin is empty")
    return vin.strip().upper()


def save_price(vin, price_usd):
    if not isinstance(price_usd, int) or isinstance(price_usd, bool) or price_usd < 0:
        raise ValueError("price_usd must be a non-negative int")
    _rows.__setitem__(_key(vin), price_usd)


def price_of(vin):
    return _rows.get(_key(vin))
