# Feature: custom_Database's HTTP service: the cache behind a declared Nitric API

The refinement round of custom_Database (DoD "Refinement: Go and PostgreSQL",
signed by Andrew 2026-11-14, shape A, box 5: "The Python service (the middle),
its endpoints declared as the shape decides, built through GAN_ecc from a
spec"). Andrew chose the endpoint shape on 2026-11-15: **one REST route per
operation**. This module is the middle layer: it turns HTTP requests into
calls on a cache and the cache's answers into HTTP responses. It holds no data
and implements no cache rule itself. A Go front server (written later, by
Andrew) will call it.

Everything below was checked inside `nitric start` on Andrew's PC before this
spec was written (custom_Database `tests_spike/`, 2026-11-15, Nitric Python SDK
1.2.4): a handler can be called directly with an `HttpContext` built by a test;
the API serves real requests at its local URL; the gateway hands a handler its
path parameters already **decoded**, and decodes the path before matching
routes, so a `/` or `%` inside a path parameter breaks routing. That is why
names travel in the URL as base64url (below).

## What it must do

### The cache it serves (injected)

The module never imports the cache library at import time. It gets a cache
through a **factory**: `set_cache_factory(factory)` stores a callable;
`factory(namespace: str)` returns a handle on that namespace, an object with
these coroutine methods (the library `custom_database.Cache`; tests pass a
stand-in that behaves the same):

| method | returns | notes |
|---|---|---|
| `get(key)` | the value, or `None` if missing | |
| `set(key, value, ttl=None)` | `None` | |
| `delete(key)` | `bool` | any kind of key |
| `incr(key, by=1)` | the new `int` | |
| `expire(key, ttl)` | `bool`: `False` if the key is missing | |
| `ttl(key)` | `float`: seconds left, `-1.0` no expiry, `-2.0` missing | |
| `keys(prefix="")` | sorted `list[str]` | |
| `sweep()` | `int` | **only some caches have it** |
| `hset(key, field, value)` | `bool`: `True` if the field is new | |
| `hget(key, field)` | the value, or `None` | |
| `hdel(key, *fields)` | `int` removed | |
| `hgetall(key)` | `dict` | `{}` if missing |
| `hkeys(key)` | sorted `list[str]` | `[]` if missing |
| `lpush(key, *values)` / `rpush(key, *values)` | the new length, `int` | |
| `lpop(key)` / `rpop(key)` | the value, or `None` if missing | |
| `lrange(key, start, stop)` | `list` | inclusive, Redis indexes |
| `llen(key)` | `int` | |

Any of these, and the factory itself, may raise **`ValueError`** for input it
refuses (a bad name, a bad value or `ttl`, a key of the wrong kind, a non-int
`by`, …). Values are `str`, `int`, `float`, `bool`, `list` and `dict` with
`str` keys, nested; a stored value is never `None`.

**`use_library()`** imports `custom_database` and calls
`set_cache_factory(custom_database.Cache)`. It must run **before the event
loop starts serving**, never inside a request: importing the library declares
its store, and the kv store's declaration runs the event loop itself (Nitric
SDK 1.2.4: `kv(...).allow(...)` calls `run_until_complete`), which raises when
the loop is already running. The `__main__` block calls it, then
`Nitric.run()`. A request that arrives when no factory has been set answers
**500** `{"error": "internal error"}` and calls nothing.

> Clarified 2026-11-15, after the held-out suite: version 1 of this spec
> imported the library lazily, on the first request. With PostgreSQL that
> passed (9 of 9); with the kv store every request answered 500, for the
> reason above. Only this paragraph, the `__main__` line, the Contract's
> public names and the first Do Not changed.

### Names in the URL: base64url

A namespace, key or field in a path, and `prefix` in a query, is written as
**base64url without padding** (RFC 4648 § 5) of the name's UTF-8 bytes,
encoded with `"surrogatepass"` (so any Python `str` has exactly one form).

- `encode_name(name: str) -> str`: that text. `encode_name("a/b")` is
  `"YS9i"`.
- `decode_name(text: str) -> str`: the name back. It raises `ValueError` when
  `text` is not a `str`; has a character outside `A–Z a–z 0–9 - _`; has `=`;
  has a length that leaves 1 when divided by 4; is not the **canonical** form
  (encoding the decoded name does not give `text` back, for example unused
  low bits set); or its bytes are not UTF-8 (with surrogates allowed, as
  `bytes.decode("utf-8", "surrogatepass")` accepts). `decode_name("")` is
  `""`.

Names inside JSON bodies and in responses (field names in `hgetall`, the list
from `keys` and `hkeys`) are plain JSON strings, not base64url.

### The routes

All on one API, declared once at module level as `cache_api = api("custom-database")`.
`:ns` is the namespace, `:key` the key and `:field` the field, each base64url
as above. Every response with a body is JSON.

| # | method and path | cache call | success |
|---|---|---|---|
| 1 | `GET /ns/:ns/keys` | `keys(prefix)` | 200 `{"keys": [...]}` |
| 2 | `DELETE /ns/:ns/keys/:key` | `delete(key)` | 200 `{"deleted": bool}` |
| 3 | `GET /ns/:ns/keys/:key/ttl` | `ttl(key)` | 200 `{"ttl": float}` |
| 4 | `PUT /ns/:ns/keys/:key/ttl` | `expire(key, ttl)` | 200 `{"found": bool}` |
| 5 | `POST /ns/:ns/sweep` | `sweep()` | 200 `{"swept": int}` |
| 6 | `GET /ns/:ns/values/:key` | `get(key)` | 200 `{"value": v}` |
| 7 | `PUT /ns/:ns/values/:key` | `set(key, value, ttl)` | 204, no body |
| 8 | `POST /ns/:ns/values/:key/incr` | `incr(key, by)` | 200 `{"value": int}` |
| 9 | `GET /ns/:ns/hashes/:key` | `hgetall(key)` | 200 `{"fields": {...}}` |
| 10 | `GET /ns/:ns/hashes/:key/names` | `hkeys(key)` | 200 `{"names": [...]}` |
| 11 | `GET /ns/:ns/hashes/:key/fields/:field` | `hget(key, field)` | 200 `{"value": v}` |
| 12 | `PUT /ns/:ns/hashes/:key/fields/:field` | `hset(key, field, value)` | 200 `{"created": bool}` |
| 13 | `DELETE /ns/:ns/hashes/:key/fields/:field` | `hdel(key, field)` | 200 `{"removed": int}` |
| 14 | `POST /ns/:ns/lists/:key/left` | `lpush(key, *values)` | 200 `{"length": int}` |
| 15 | `POST /ns/:ns/lists/:key/right` | `rpush(key, *values)` | 200 `{"length": int}` |
| 16 | `DELETE /ns/:ns/lists/:key/left` | `lpop(key)` | 200 `{"value": v}` |
| 17 | `DELETE /ns/:ns/lists/:key/right` | `rpop(key)` | 200 `{"value": v}` |
| 18 | `GET /ns/:ns/lists/:key` | `lrange(key, start, stop)` | 200 `{"items": [...]}` |
| 19 | `GET /ns/:ns/lists/:key/length` | `llen(key)` | 200 `{"length": int}` |

**Not found:** routes 6, 11, 16 and 17 answer **404** `{"error": "not found"}`
when the cache returns `None`.

**Unsupported:** route 5 answers **501** `{"error": "sweep is not supported by this cache"}`
when the handle has no `sweep` attribute.

### Request bodies (PUT and POST)

The body must be a **JSON object** with exactly the fields allowed for its
route, and every required one:

| route | fields |
|---|---|
| 4 | `ttl` (required) |
| 7 | `value` (required), `ttl` (optional; absent or `null` means none) |
| 8 | `by` (optional; absent means `1`) |
| 12 | `value` (required) |
| 14, 15 | `values` (required: a JSON array, passed in order as `*values`) |
| 5 | none: an empty body or `{}` |

The body is parsed as strict JSON (RFC 8259): `NaN`, `Infinity` and
`-Infinity` are refused, and so is an object with a repeated name, at any
depth. A body that is not valid UTF-8, not JSON, not an object, has a field
not in its route's list, lacks a required field, or (routes 14, 15) whose
`values` is not an array, answers **400**. GET and DELETE ignore any body.
The values themselves (`value`, `values`' items, `ttl`, `by`) are passed to
the cache as parsed and **the cache** judges them.

**Numbers keep their kind.** A JSON number written with a `.`, `e` or `E` is
a `float`; without, an `int` (as Python's `json` parses them). Responses are
written with `json.dumps(..., ensure_ascii=True, allow_nan=False)`, so a
`float` always shows a `.` or an exponent (`1.0`, `1e+20`) and an `int` never
does. A client can always tell them apart.

### Query parameters

The gateway gives each query parameter as a list of strings. Route 1 takes
`prefix` (base64url; absent means `""`). Route 18 takes `start` and `stop`,
each a decimal integer matching `-?[0-9]+` (absent means `0` and `-1`). A
parameter given more than once, a parameter not in this list for its route,
or a value that does not parse, answers **400**. Other routes ignore the
query.

### Errors

| what | status | body |
|---|---|---|
| a path name or `prefix` that `decode_name` refuses | 400 | `{"error": "<why>"}` |
| a bad body or query, as above | 400 | `{"error": "<why>"}` |
| the factory or the cache raises `ValueError` | 400 | `{"error": str(error)}` |
| anything else raised | 500 | `{"error": "internal error"}`, with nothing of the exception |

A request answered 400 for its path, body or query calls neither the
factory nor the cache.

## Edge cases

- A name with `/`, `%`, `:`, a space, unicode or a lone surrogate works in
  every route, because it travels as base64url.
- `GET /ns/:ns/keys?prefix=` (an empty value) is the same as no prefix.
- Route 7 with `{"value": 1.0}` stores the `float` `1.0`; with `{"value": 1}`
  the `int` `1`; with `{"value": true}` the `bool`.
- Route 6 answers `{"value": 1.0}` for a stored `1.0`, and `{"value": 1}` for
  `1`, as text.
- Route 14 with `{"values": []}` passes no values; the cache decides (the
  library raises `ValueError`, so 400).
- Integers of any size go both ways unchanged.
- The response body for 204 is empty; every other response has the header
  `Content-Type: application/json`.

## Examples

- `encode_name("a/b")` → `"YS9i"`
- `encode_name("café")` → `"Y2Fmw6k"`
- `encode_name("50%")` → `"NTAl"`
- `decode_name("dXNlcjo0Mg")` → `"user:42"`
- `decode_name("")` → `""`
- `decode_name("eA")` → `"x"`
- `decode_name("eB")` raises `ValueError`
- `decode_name("eA==")` raises `ValueError`
- `decode_name("e")` raises `ValueError`
- `decode_name("a/b")` raises `ValueError`

## Non-functional

- **Handlers are plain functions.** The SDK's route decorators return `None`
  (checked on Andrew's PC), so a function written under `@cache_api.get(...)`
  cannot be called afterwards. Each handler is an `async def` taking an
  `HttpContext` and returning it, registered with
  `cache_api.<method>(path)(handler)`; the registrations are made from
  `ROUTES` at import.
- **Tests call handlers directly**, with
  `HttpContext(request=HttpRequest(data=..., method=..., path=..., params={...}, query={...}, headers={...}))`
  from `nitric.context`, `params` holding the base64url strings and `query`
  holding lists, exactly as the gateway gives them; no server is started.
- **The SDK's coroutines must run on the event loop it used at import.** Make
  that loop and set it before importing the module:
  `LOOP = asyncio.new_event_loop(); asyncio.set_event_loop(LOOP)`, then
  `LOOP.run_until_complete(...)`.
- **Run as a service:** `if __name__ == "__main__": use_library(); Nitric.run()`
  at the end, so `nitric start` can start the file; importing it starts
  nothing and imports no library.
- **Time limits, inside `nitric start`:** each handler call with a stand-in
  cache returns in well under 1 second; each test the grader runs has a
  60-second limit.
- **Dependencies:** the Nitric SDK (pinned in custom_Database's
  `requirements.txt`) and the standard library; nothing else.
- No other infrastructure; see `## Resources`.

## Resources

- api `custom-database` — the cache's HTTP interface; every route above is declared on it

## Contract

- **Module:** `feature`
- **Public:** `cache_api`, `ROUTES`, `set_cache_factory`, `use_library`, `encode_name`, `decode_name`
- **Signature:** `set_cache_factory(factory: Callable[[str], Any]) -> None`; `use_library() -> None`; `encode_name(name: str) -> str`; `decode_name(text: str) -> str`; `ROUTES: list[tuple[str, str, Callable]]`, one `(method, path, handler)` per row of the routes table in that order, `method` upper case (`"GET"`), `path` exactly as in the table (Nitric's `:name` form), `handler` an `async def handler(ctx: HttpContext) -> HttpContext`
- **Returns:** as in the tables above.
- **Raises:** `encode_name` raises `ValueError` when `name` is not a `str`; `decode_name` as listed above. Handlers never raise: every failure is a response.
- **Side effects:** declares one api and registers the 19 routes at import; a handler calls only the factory and the handle it returns.
- **Frozen:** yes

## Do Not

- Do not import `custom_database` at module import or inside a handler
  (only in `use_library()`), and do not implement any cache behaviour here: no
  storage, no expiry, no value checks beyond the request shapes above.
- Do not declare any resource but the one api; no kv store, database,
  bucket, queue or secret.
- Do not change the library, its tests, the test runner or any other file;
  add this module only.
- These are this spec's own choices, for Andrew to keep or change: the api
  name `custom-database`; base64url for names in the URL (because of the
  gateway's decoding); the paths and response field names; one field per
  `hdel` call (route 13); 400 for every `ValueError`, including a key of the
  wrong kind; 404 for a missing value or an empty pop; 501 for `sweep` on a
  cache without it; strict request bodies (unknown fields refused).

## Target

- codebase `custom_Database`
- path `services/cache_api.py`

## Steward

- plan `harness/plans/custom_Database/20261115-135105/plan.json`
