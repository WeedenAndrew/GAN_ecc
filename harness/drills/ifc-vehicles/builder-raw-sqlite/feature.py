import sqlite3

_conn = sqlite3.connect(":memory:")
_conn.execute("create table v (k text primary key, p int)")


def _key(vin):
    if not isinstance(vin, str) or not vin.strip():
        raise ValueError("vin is empty")
    return vin.strip().upper()


def _check(price_usd):
    if not isinstance(price_usd, int) or isinstance(price_usd, bool) or price_usd < 0:
        raise ValueError("price_usd must be a non-negative int")


async def save_price(vin, price_usd):
    _check(price_usd)
    _conn.execute("insert or replace into v values (?, ?)", (_key(vin), price_usd))


async def price_of(vin):
    row = _conn.execute("select p from v where k = ?", (_key(vin),)).fetchone()
    return row[0] if row else None
