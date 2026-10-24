"""The thing under test: one declared Nitric key-value store, used the way
custom_Database will use it. Declaring it connects to the Nitric server at
import time (SERVICE_ADDRESS), so this only imports inside `nitric start`."""
from nitric.resources import kv

spike_cache = kv("spike-cache").allow("get", "set", "delete")


async def put(key: str, value: dict) -> None:
    await spike_cache.set(key, value)


async def fetch(key: str) -> dict:
    return await spike_cache.get(key)


async def drop(key: str) -> None:
    await spike_cache.delete(key)


async def keys_with(prefix: str) -> list[str]:
    return [k async for k in spike_cache.keys(prefix)]
