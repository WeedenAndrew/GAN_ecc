# Feature: custom_Database on PostgreSQL: the same cache, stored in a declared SQL database

The refinement round of custom_Database (DoD "Refinement: Go and PostgreSQL",
signed by Andrew 2026-11-14, shape A, box 2). It builds a **second backend**
for the same library: the same `Cache` with the same calls and the same
behaviour as the kv-store version, stored in one PostgreSQL database that
Nitric declares and runs. The kv store stays the default; choosing between
the two is a later step, not this spec. This spec is **complete on its own**:
the behaviour sections are the structures round's, word for word where
nothing changed, because the builder sees only this file.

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
| `sweep()` | **new:** delete every expired key of this namespace (with its fields or items) and return how many keys were deleted |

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
- **`delete`, `expire`, `ttl`, `keys` and `sweep` work on every kind of
  key.** An expiry covers the whole hash or list.
- **Hash field names** follow the same rules as keys: a non-empty `str` of
  at most 512 characters. **Hash and list values** follow the value rules
  below.

**Exact types.** A value may be a `str`, `int`, `float`, `bool`, `list` or
`dict` (with `str` keys), nested to any depth, and comes back with exactly
the same types:
- an `int` stays an `int`, including integers above 2^53;
- a `float` stays a `float` (`1.0` stays `1.0`);
- `True` stays `True`, never `1`.

**Sorted means code-point order**, as Python's `sorted` orders `str`.

**Expiry** is checked on every read, against the `clock` the `Cache` was
given. An expired key is treated exactly like a missing one by every method.
It may be deleted when found. A key **is expired when `clock() >=` its
expiry time** (the kv backend's rule): at exactly its expiry time it is gone.

> Clarified 2026-11-14, after the first run stalled on `keys` (one check
> survived two builder rounds; the second reading of it timed out): the
> expiry boundary above, the exact `keys` rule below, and the concurrency and
> time limits under Non-functional. Nothing else changed.

**`keys(prefix)` returns exactly** `sorted(k for k in live keys if k.startswith(prefix))`,
compared as Python compares `str` (code points). `prefix=""` returns every
live key. A prefix that no key starts with returns `[]`. A key equal to the
prefix is included.

## Storage in PostgreSQL

The database is declared once, at module level, with Nitric's `sql()` under
the name in `## Resources`. Its connection string comes from the SDK
(`connection_string()`); the module talks to PostgreSQL through **asyncpg**,
with one connection pool, made on first use.

- **The tables** (created by the module itself on first use, idempotently,
  under a transaction-level advisory lock so two processes starting together
  do not collide):
  - `entries(namespace bytea, key bytea, kind text, value text, expires_at double precision)`,
    primary key `(namespace, key)`; `kind` is `value`, `hash` or `list`;
    `value` holds the encoded value for `kind = value`, and is null
    otherwise; `expires_at` is the clock time at which the key expires, or
    null for none;
  - `hash_fields(namespace bytea, key bytea, field bytea, value text)`,
    primary key `(namespace, key, field)`;
  - `list_items(namespace bytea, key bytea, pos bigint, value text)`,
    primary key `(namespace, key, pos)`; `lpush` takes the lowest `pos`
    minus one, `rpush` the highest plus one;
  - both child tables reference `entries(namespace, key)` with
    `ON DELETE CASCADE`;
  - a partial index on `entries(namespace, expires_at)` where `expires_at`
    is not null.
- **Names as bytes.** Namespace, key and field are stored as their UTF-8
  bytes (`str.encode("utf-8", "surrogatepass")`), so any `str` is stored,
  and byte order equals code-point order: `keys` and `hkeys` sort in SQL.
- **`keys(prefix)` is an index range scan** on the primary key: namespace
  equal, and key from the prefix's bytes up to, not including, the prefix's
  successor (the bytes with trailing `0xFF`s removed and the last byte
  raised by one; no upper bound when nothing is left).
- **Values are encoded as text**, keeping their types: a JSON list of nodes,
  where node 0 is the value and each node is `["str", s]`, `["bool", b]`,
  `["int", "<decimal digits>"]`, `["float", "<repr(f)>"]`,
  `["list", [child indexes]]` or `["dict", [[key, child index], ...]]`,
  written with `json.dumps(..., ensure_ascii=True, allow_nan=False)`.
- **Every method that reads and then writes runs in one transaction** that
  locks the key's `entries` row (`SELECT ... FOR UPDATE`, inserting the row
  first where the method may create it), so processes sharing a namespace
  never lose an update: **`incr` is atomic across processes**.

## Isolation between namespaces (Andrew: "they do not have colliding information and or the ability to peek into others information")

- **No collisions.** Two different `(namespace, key)` pairs never touch the
  same row: they differ in the primary key. Namespace `"a"` with key `"b:c"`
  and namespace `"a:b"` with key `"c"` are two separate entries.
- **No peeking.** Every statement filters on the handle's own namespace. No
  method reads, lists, changes or deletes another namespace's data. `keys()`
  and `sweep()` touch only this namespace.
- **Two handles on the same namespace see the same data**, also from two
  processes.

## Errors — raise `ValueError`

- `namespace` is not a non-empty `str`, or is longer than 128 characters.
- `key` (or `prefix` for `keys`) is not a `str`; `key` is empty or longer
  than 512 characters.
- **`value` is not allowed:**
  - `None`, at any depth;
  - a `tuple`, `set`, `bytes` or any other type;
  - a `dict` key that is not a `str`;
  - a float NaN or infinity.
- `set`: `ttl`, when given (anything other than `None`), is not an `int` or
  `float`, or is a `bool`, or is `<= 0`. `ttl=None`, the default, means no
  expiry.
- `expire`: `ttl` is not an `int` or `float`, or is a `bool`, or is `<= 0`.
  `None` is not allowed here, because it is not `expire`'s default.
- `incr`: the stored value is not an `int` (a `bool` is not an `int` here),
  or `by` is not an `int`.
- **Wrong type:** the key holds a different kind (see "One type per key").
- `hdel` was called with no fields, or `lpush` / `rpush` with no values.
- `lrange`: `start` or `stop` is not an `int`.

Invalid input must raise before anything is written, and before any
connection is opened.

## Edge cases that must be handled

- `set` on an existing key replaces the value, and its type may change
  (a hash or list key's fields or items are removed with it).
- `incr` on a key set with `ttl` keeps that expiry.
- `set(key, v)` with no `ttl` after a `set(..., ttl=…)` clears the expiry:
  `ttl()` returns `-1.0`.
- `delete` of an expired key returns `False`.
- `keys()` never includes expired keys; `sweep()` returns `0` when nothing
  has expired.
- Keys may contain any characters, including `:`, `/`, spaces, unicode, a
  lone surrogate, and bytes that sort high (`"￿"`).
- Several processes running `incr` on one key at once end with exactly the
  sum of every `by`.

## Examples

- `Cache("")` raises `ValueError`
- `Cache(5)` raises `ValueError`

## Non-functional

- **Time is injectable:** `Cache(namespace, clock=time.time)`. Tests pass a
  fake clock, so they never sleep. Expiry uses this clock only, never the
  database's own time.
- **Multi-process safe** as described in "Storage in PostgreSQL".
- **Concurrent calls on one handle are allowed** (for example under
  `asyncio.gather`): each method takes one connection from the pool, holds it
  only for its own statements or transaction, and returns it before the
  method returns, so calls never wait on each other except on a locked row.
- **Time limits, inside `nitric start`:** each method returns in well under
  1 second on a namespace of up to 1,000 keys; `keys` and `sweep` use one
  statement each (no per-key round trips); each test the grader runs has a
  60-second limit.
- **The SDK's coroutines must run on the event loop it used at import.**
  Make that loop and set it before importing the module:
  `LOOP = asyncio.new_event_loop(); asyncio.set_event_loop(LOOP)`, then
  `LOOP.run_until_complete(...)`. Do not call `asyncio.run` per call, or
  `asyncio.get_event_loop()`. The asyncpg pool belongs to that loop.
- **Dependencies:** the Nitric SDK and asyncpg, both already pinned in
  custom_Database's `requirements.txt`; nothing else.
- No other infrastructure; see `## Resources`.

## Resources

- database `custom-database-sql` — stores every namespace's entries, fields and list items in three tables; isolation is by the namespace column

## Contract

- **Module:** `feature`
- **Public:** `Cache`
- **Signature:** `Cache(namespace: str, *, clock: Callable[[], float] = time.time)`, with async methods `get`, `set`, `delete`, `incr`, `expire`, `ttl`, `keys`, `sweep`, `hset`, `hget`, `hdel`, `hgetall`, `hkeys`, `lpush`, `rpush`, `lpop`, `rpop`, `lrange`, `llen`
- **Returns:** as in the tables above. Every method is a coroutine.
- **Raises:** `ValueError` in every case listed under Errors.
- **Side effects:** reads and writes only the declared database, and only rows of the handle's namespace.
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
    async def sweep(self) -> int: ...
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

## Do Not

- Do not change the kv backend (`custom_database/_cache.py`), the
  package's `__init__.py`, the acceptance suite or the test runner. Choosing
  the backend (an environment variable read by `__init__.py`) is a later,
  separate step.
- Do not use the database's clock (`now()`) for expiry; do not add a
  server, an API or any other resource.
- These are this spec's own choices, for Andrew to keep or change: the
  database name `custom-database-sql`; asyncpg (the DoD names no driver);
  tables made by the module rather than by migration files (GAN_ecc's loop
  writes one module, not a migrations folder); names stored as bytes;
  `sweep()` as the way expired keys are evicted.

## Target

- codebase `custom_Database`
- path `custom_database/_pg.py`

## Steward

- plan `harness/plans/custom_Database/20261114-193818/plan.json`
