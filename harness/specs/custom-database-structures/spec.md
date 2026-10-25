# Feature: custom_Database structures: the core cache plus Redis-style hashes and lists

The second round of custom_Database through GAN_ecc's loop. This spec
is **complete on its own**: it repeats the whole core (round 1) and adds
hashes and lists, because the builder sees only this file. It becomes the
`custom_Database` library: a private, Redis-style cache library, run
locally and used through ordinary calls, never a server. Approved by Andrew
before the round runs.

## What it must do

A `Cache` is a handle onto **one namespace**. Every method is a coroutine.

| method | behaviour |
|---|---|
| `get(key)` | the stored value, with its exact type; `None` if the key is missing or expired |
| `set(key, value, ttl=None)` | store the value. `ttl` in seconds (int or float, > 0) makes it expire; `set` without `ttl` removes any earlier expiry |
| `delete(key)` | remove it; `True` if a live key was removed, `False` otherwise |
| `incr(key, by=1)` | add `by` to an int value and return the new value. A missing or expired key counts as `0`, with no expiry. An existing expiry is kept |
| `expire(key, ttl)` | give a live key a new expiry; `True`, or `False` if the key is missing or expired |
| `ttl(key)` | seconds left as a float; `-1.0` if the key has no expiry; `-2.0` if it is missing or expired (Redis's convention) |
| `keys(prefix="")` | a **sorted** list of this namespace's live keys that start with `prefix`, without any namespace marker |

### Hashes: a key holding a map of field → value

| method | behaviour |
|---|---|
| `hset(key, field, value)` | set one field; `True` if the field is new, `False` if it was replaced |
| `hget(key, field)` | the field's value, or `None` if the key or the field is missing |
| `hdel(key, *fields)` | remove those fields and return how many existed |
| `hgetall(key)` | a `dict` of every field → value; `{}` if the key is missing |
| `hkeys(key)` | the field names, **sorted**; `[]` if the key is missing |

### Lists: a key holding an ordered list

| method | behaviour |
|---|---|
| `lpush(key, *values)` / `rpush(key, *values)` | push onto the left or right end, one value at a time, in order, and return the new length. `lpush(k, 1, 2)` gives `[2, 1]`, as in Redis |
| `lpop(key)` / `rpop(key)` | remove and return the left or right end; `None` if the key is missing |
| `lrange(key, start, stop)` | the items from `start` to `stop` **inclusive**. Negative indexes count from the end, and indexes out of range are clipped, as in Redis: `lrange(k, 0, -1)` is the whole list |
| `llen(key)` | the length; `0` if the key is missing |

### Rules shared by every kind of key

- **One type per key.** Each key holds a value, a hash or a list. Using a
  key as another type raises `ValueError` and changes nothing:
  - `get`, `incr` and the list methods on a hash;
  - `get`, `incr` and the hash methods on a list;
  - the hash and list methods on a plain value.
- **`set` replaces whatever the key held**, of any type.
- **An emptied hash or list deletes its key**, together with its expiry.
  After the last `hdel` or pop, the key is gone.
- **`delete`, `expire`, `ttl` and `keys` work on every kind of key.** An
  expiry covers the whole hash or list.
- **Hash field names** follow the same rules as keys: a non-empty `str` of
  at most 512 characters. **Hash and list values** follow the value rules
  below.

**Exact types.** A value may be a `str`, `int`, `float`, `bool`, `list` or
`dict` (with `str` keys), nested to any depth, and comes back with exactly
the same types:
- an `int` stays an `int`, including integers above 2^53;
- a `float` stays a `float` (`1.0` stays `1.0`);
- `True` stays `True`, never `1`.

The Nitric store on its own returns every number as a float, so values must
be encoded to keep their types, for example as a JSON string inside the
stored dict.

**Expiry** is checked on every read, against the `clock` the `Cache` was
given. An expired key is treated exactly like a missing one by every method.
It may be deleted from the store when found.

## Isolation between namespaces (Andrew: "they do not have colliding information and or the ability to peek into others information")

- **No collisions.** Two different `(namespace, key)` pairs must never
  touch the same stored entry, whatever characters they contain. Namespace
  `"a"` with key `"b:c"` and namespace `"a:b"` with key `"c"` are two
  separate entries.
- **No peeking.** No method reads, lists, changes or deletes another
  namespace's data. `keys()` lists only this namespace's keys.
- **Two handles on the same namespace see the same data.**
- **Stored keys use only** letters, digits, `-`, `_` and `.`. Hex-encoding
  both parts, with a separator that hex never contains, gives both the
  character set and the collision-free property. Any scheme that is
  provably collision-free is acceptable.

## Errors — raise `ValueError`

> Clarified 2026-10-24 with Andrew's approval ("yes"): round 2's tester read the
> old `ttl` line as forbidding `ttl=None` on `set`, while the signature makes `None`
> the default. Both readings were fair, and this wording removes the ambiguity.

- `namespace` is not a non-empty `str`, or is longer than 128 characters.
- `key` (or `prefix` for `keys`) is not a `str`; `key` is empty or longer
  than 512 characters.
- **`value` is not allowed:**
  - `None`, at any depth;
  - a `tuple`, `set`, `bytes` or any other type;
  - a `dict` key that is not a `str`;
  - a float NaN or infinity.
- `set`: `ttl`, when given (anything other than `None`), is not an `int` or
  `float`, or is a `bool`, or is `<= 0`. `ttl=None`, the default, means no expiry.
- `expire`: `ttl` is not an `int` or `float`, or is a `bool`, or is `<= 0`.
  `None` is not allowed here, because it is not `expire`'s default.
- `incr`: the stored value is not an `int` (a `bool` is not an `int` here),
  or `by` is not an `int`.
- **Wrong type:** the key holds a different kind (see "One type per key").
- `hdel` was called with no fields, or `lpush` / `rpush` with no values.
- `lrange`: `start` or `stop` is not an `int`.

Invalid input must raise before anything is written.

## Edge cases that must be handled

- `set` on an existing key replaces the value, and its type may change.
- `incr` on a key set with `ttl` keeps that expiry.
- `set(key, v)` with no `ttl` after a `set(..., ttl=…)` clears the expiry:
  `ttl()` returns `-1.0`.
- `delete` of an expired key returns `False`.
- `keys()` never includes expired keys.
- Keys may contain any characters, including `:`, `/`, spaces, unicode and
  the separator your scheme uses.

## Non-functional

- **Time is injectable:** `Cache(namespace, clock=time.time)`. Tests pass a
  fake clock, so they never sleep.
- **Single-process.** `incr` is read-modify-write and not atomic across
  processes: the store has no compare-and-set. Last write wins.
- **The SDK's coroutines must run on the event loop it used at import.**
  Make that loop and set it before importing the module:
  `LOOP = asyncio.new_event_loop(); asyncio.set_event_loop(LOOP)`, then
  `LOOP.run_until_complete(...)`. Do not call `asyncio.run` per call, or
  `asyncio.get_event_loop()`.
  > Changed 2026-10-25 with Andrew's approval (Event-Loop-Fix): this line said
  > `asyncio.get_event_loop()`, which warns now and fails on Python 3.14.
- No other infrastructure; see `## Resources`.

## Resources

- kv `custom-database` — stores every namespace's entries (values, hashes and lists), one store for all; isolation is by stored-key scheme

## Contract

- **Module:** `feature`
- **Public:** `Cache`
- **Signature:** `Cache(namespace: str, *, clock: Callable[[], float] = time.time)`, with async methods `get`, `set`, `delete`, `incr`, `expire`, `ttl`, `keys`, `hset`, `hget`, `hdel`, `hgetall`, `hkeys`, `lpush`, `rpush`, `lpop`, `rpop`, `lrange`, `llen`
- **Returns:** as in the tables above. Every method is a coroutine.
- **Raises:** `ValueError` in every case listed under Errors.
- **Side effects:** reads and writes only the declared kv store, and only within the handle's namespace.
- **Frozen:** yes

The same, as code:

```python
from typing import Any, Callable

class Cache:
    def __init__(self, namespace: str, *, clock: Callable[[], float] = ...) -> None: ...
    async def get(self, key: str) -> Any: ...
    async def set(self, key: str, value: Any, ttl: float | None = None) -> None: ...
    async def delete(self, key: str) -> bool: ...
    async def incr(self, key: str, by: int = 1) -> int: ...
    async def expire(self, key: str, ttl: float) -> bool: ...
    async def ttl(self, key: str) -> float: ...
    async def keys(self, prefix: str = "") -> list[str]: ...
    async def hset(self, key: str, field: str, value: Any) -> bool: ...
    async def hget(self, key: str, field: str) -> Any: ...
    async def hdel(self, key: str, *fields: str) -> int: ...
    async def hgetall(self, key: str) -> dict[str, Any]: ...
    async def hkeys(self, key: str) -> list[str]: ...
    async def lpush(self, key: str, *values: Any) -> int: ...
    async def rpush(self, key: str, *values: Any) -> int: ...
    async def lpop(self, key: str) -> Any: ...
    async def rpop(self, key: str) -> Any: ...
    async def lrange(self, key: str, start: int, stop: int) -> list[Any]: ...
    async def llen(self, key: str) -> int: ...
```

The kv store is declared once, at module level, under the name in
`## Resources`.
