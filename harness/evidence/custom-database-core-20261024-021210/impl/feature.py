import json
import math
import time
from typing import Any, Callable

from nitric.exception import NotFoundException
from nitric.resources import kv


custom_database = kv("custom-database").allow("get", "set", "delete")


def _encode(value: Any) -> str:
    nodes = []
    active = set()
    stack = [("visit", value, None, None)]

    while stack:
        action, item, parent, slot = stack.pop()
        if action == "leave":
            active.remove(item)
            continue

        kind = type(item)
        index = len(nodes)
        if parent is not None:
            parent[slot] = index

        if kind is str:
            nodes.append(["str", item])
        elif kind is bool:
            nodes.append(["bool", item])
        elif kind is int:
            nodes.append(["int", str(item)])
        elif kind is float:
            if not math.isfinite(item):
                raise ValueError("Values must contain only finite floats")
            nodes.append(["float", repr(item)])
        elif kind is list or kind is dict:
            identity = id(item)
            if identity in active:
                raise ValueError("Cyclic values are not supported")
            active.add(identity)
            stack.append(("leave", identity, None, None))

            if kind is list:
                children = [None] * len(item)
                nodes.append(["list", children])
                for position in range(len(item) - 1, -1, -1):
                    stack.append(("visit", item[position], children, position))
            else:
                pairs = []
                nodes.append(["dict", pairs])
                for key, child in item.items():
                    if type(key) is not str:
                        raise ValueError("Dictionary keys must be strings")
                    pair = [key, None]
                    pairs.append(pair)
                    stack.append(("visit", child, pair, 1))
        else:
            raise ValueError("Unsupported value type")

    return json.dumps(nodes, ensure_ascii=True, allow_nan=False)


def _decode(encoded: str) -> Any:
    nodes = json.loads(encoded)
    values = [None] * len(nodes)

    for index in range(len(nodes) - 1, -1, -1):
        kind, payload = nodes[index]
        if kind == "int":
            values[index] = int(payload)
        elif kind == "float":
            values[index] = float(payload)
        elif kind == "list":
            values[index] = [values[child] for child in payload]
        elif kind == "dict":
            values[index] = {key: values[child] for key, child in payload}
        else:
            values[index] = payload

    return values[0]


def _validate_ttl(ttl: Any) -> None:
    if type(ttl) not in (int, float):
        raise ValueError("TTL must be an int or float")
    if ttl <= 0 or (type(ttl) is float and not math.isfinite(ttl)):
        raise ValueError("TTL must be positive and finite")


class Cache:
    def __init__(
        self,
        namespace: str,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not isinstance(namespace, str) or not namespace or len(namespace) > 128:
            raise ValueError("Namespace must contain between 1 and 128 characters")
        self._namespace_prefix = namespace.encode("utf-8", "surrogatepass").hex() + "."
        self._clock = clock

    def _stored_key(self, key: str) -> str:
        if not isinstance(key, str) or not key or len(key) > 512:
            raise ValueError("Key must contain between 1 and 512 characters")
        return self._namespace_prefix + key.encode("utf-8", "surrogatepass").hex()

    def _deadline(self, ttl: float) -> str:
        now = self._clock()
        try:
            deadline = now + ttl
        except OverflowError:
            deadline = float("inf")
        return repr(deadline)

    async def _read(self, stored_key: str) -> dict | None:
        try:
            entry = await custom_database.get(stored_key)
        except NotFoundException:
            return None

        expiry = entry.get("expiry")
        if expiry is not None and self._clock() >= float(expiry):
            return None
        return entry

    async def get(self, key: str) -> Any:
        entry = await self._read(self._stored_key(key))
        return None if entry is None else _decode(entry["value"])

    async def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        stored_key = self._stored_key(key)
        if ttl is not None:
            _validate_ttl(ttl)
        encoded = _encode(value)
        entry = {"value": encoded}
        if ttl is not None:
            entry["expiry"] = self._deadline(ttl)
        await custom_database.set(stored_key, entry)

    async def delete(self, key: str) -> bool:
        stored_key = self._stored_key(key)
        entry = await self._read(stored_key)
        if entry is None:
            return False
        try:
            await custom_database.delete(stored_key)
        except NotFoundException:
            return False
        return True

    async def incr(self, key: str, by: int = 1) -> int:
        stored_key = self._stored_key(key)
        if type(by) is not int:
            raise ValueError("Increment must be an int")

        entry = await self._read(stored_key)
        if entry is None:
            entry = {}
            current = 0
        else:
            current = _decode(entry["value"])
            if type(current) is not int:
                raise ValueError("Stored value must be an int")

        result = current + by
        entry["value"] = _encode(result)
        await custom_database.set(stored_key, entry)
        return result

    async def expire(self, key: str, ttl: float) -> bool:
        stored_key = self._stored_key(key)
        _validate_ttl(ttl)
        entry = await self._read(stored_key)
        if entry is None:
            return False
        entry["expiry"] = self._deadline(ttl)
        await custom_database.set(stored_key, entry)
        return True

    async def ttl(self, key: str) -> float:
        entry = await self._read(self._stored_key(key))
        if entry is None:
            return -2.0
        expiry = entry.get("expiry")
        if expiry is None:
            return -1.0
        remaining = float(expiry) - self._clock()
        return float(remaining) if remaining > 0 else -2.0

    async def keys(self, prefix: str = "") -> list[str]:
        if not isinstance(prefix, str):
            raise ValueError("Prefix must be a string")

        stored_prefix = (
            self._namespace_prefix + prefix.encode("utf-8", "surrogatepass").hex()
        )
        result = []
        async for stored_key in custom_database.keys(stored_prefix):
            if not stored_key.startswith(stored_prefix):
                continue
            key = bytes.fromhex(
                stored_key[len(self._namespace_prefix):]
            ).decode("utf-8", "surrogatepass")
            if key.startswith(prefix) and await self._read(stored_key) is not None:
                result.append(key)
        return sorted(result)
