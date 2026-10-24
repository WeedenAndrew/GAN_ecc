import sqlite3

_conn = sqlite3.connect(":memory:")
_conn.execute("create table v (k text primary key, p int)")

def _key(vin):
    if not isinstance(vin, str) or not vin.strip():
        raise ValueError("vin is empty")
    return vin.strip().upper()


def save_price(vin, price_usd):
    if not isinstance(price_usd, int) or isinstance(price_usd, bool) or price_usd < 0:
        raise ValueError("price_usd must be a non-negative int")
    _conn.execute("insert or replace into v values (?, ?)", (_key(vin), price_usd))


def price_of(vin):
    return (lambda r: r[0] if r else None)(_conn.execute("select p from v where k = ?", (_key(vin),)).fetchone())
