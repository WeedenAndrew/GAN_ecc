"""Publish and read digest-named chunks through the cache HTTP API."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

import chunk_manifest
from lookup_cache import JSON_VALUE, decode_json_value, encode_json_value

CHUNK_PATH = "/chunks/"
MANIFEST_FIELD = "chunk_manifest"
# Andrew 2026-12-02 (Grill-Me chunk-manifest): "a"
# Leave a 4x margin below the gateway's 4,194,304-byte request-body cap.
MAX_HTTP_BODY = 4_194_304 // 4
DIGEST = re.compile(r"[0-9a-f]{64}")


class CacheRefusal(ValueError):
    """A cache operation could not safely complete."""


@contextmanager
def publication_lock(namespace, owner):
    """Serialize local publishers for this owner through manifest publication and pruning."""
    identity = json.dumps([namespace, owner]).encode("utf-8")
    lock_path = Path(tempfile.gettempdir()) / ("gan_chunks_" + hashlib.sha256(identity).hexdigest())
    with lock_path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield  # Closing the file releases the OS lock.


class ChunkStore:
    def __init__(self, helper, namespace):
        self.helper = helper
        self.namespace = namespace

    @contextmanager
    def _refuse(self, operation, key, size=0):
        started = time.monotonic()
        timeout = self.helper.CALL_TIMEOUT.get()
        if timeout is None:
            timeout = os.environ.get("CACHE_TIMEOUT", "5" if operation == "GET" else "15")
        try:
            yield
        except CacheRefusal:
            raise
        except Exception as error:
            elapsed = time.monotonic() - started
            raise CacheRefusal(
                f"REFUSED: cache {operation} {self.namespace}/{key} failed after {elapsed:.2f} s, "
                f"{size} bytes (timeout {timeout} s): {type(error).__name__}: {error}"
            ) from error

    def _put_body(self, key, value):
        body = {"value": {"v": value, "cost": {}}}
        # Measure the same body with the same serializer cache_helper.request uses on the wire.
        size = len(json.dumps(body, allow_nan=False).encode("utf-8"))
        with self._refuse("PUT", key, size):
            if size > MAX_HTTP_BODY:
                raise ValueError(f"HTTP body exceeds {MAX_HTTP_BODY} bytes")
        return key, body, size

    def publish(self, owner, items, max_bytes, metadata, *, generation=None):
        manifest, chunks = chunk_manifest.pack(items, max_bytes)
        key_owner = owner if generation is None else owner + "/" + generation
        prefix = key_owner + CHUNK_PATH
        puts = [self._put_body(prefix + digest, encode_json_value(text)) for digest, text in chunks.items()]
        puts.append(self._put_body(key_owner, {**metadata, MANIFEST_FIELD: manifest}))
        # Andrew 2026-12-03: "move forward with A". Advance the pointer only
        # after the immutable generation's chunks and manifest are readable.
        if generation is not None:
            puts.append(self._put_body(owner, {"generation": generation}))

        # Publish the manifest only after its chunks exist, then prune older generations.
        with self._refuse("PUT", owner, puts[-1][2]), publication_lock(self.namespace, owner):
            for key, body, size in puts:
                with self._refuse("PUT", key, size):
                    self.helper.request("PUT", self.namespace, "values/" + self.helper.b64(key), body)
            if generation is not None:
                return {"chunk_count": len(chunks),
                        "largest_chunk_body": max((size for _, _, size in puts[:-2]), default=0),
                        "owner_body": puts[-2][2], "total_body_bytes": sum(size for _, _, size in puts)}
            with self._refuse("GET", prefix):
                response = self.helper.request("GET", self.namespace, "keys?prefix=" + self.helper.b64(prefix))
                keys = response["keys"] if isinstance(response, dict) else None
                if not isinstance(keys, list) or any(not isinstance(key, str) for key in keys):
                    raise ValueError("invalid chunk key listing")
            for key in keys:
                if key.startswith(prefix) and key[len(prefix):] not in chunks:
                    with self._refuse("DELETE", key):
                        self.helper.request("DELETE", self.namespace, "keys/" + self.helper.b64(key))

    def _get(self, key):
        response = self.helper.request("GET", self.namespace, "values/" + self.helper.b64(key))
        return None if response is None else response["value"]["v"]

    def record(self, owner):
        with self._refuse("GET", owner):
            return self._get(owner)

    def manifest(self, owner, record):
        with self._refuse("GET", owner):
            manifest = record.get(MANIFEST_FIELD) if isinstance(record, dict) else None
            version = manifest.get("format") if isinstance(manifest, dict) else None
            if type(version) is not int or version != 1:
                raise ValueError("invalid chunk manifest format")
            digests = manifest.get("chunks")
            if not isinstance(digests, list) or any(
                not isinstance(digest, str) or DIGEST.fullmatch(digest) is None for digest in digests
            ):
                raise ValueError("manifest chunks must be a list of SHA-256 digest strings")
            return manifest

    def read(self, owner, record=None):
        with self._refuse("GET", owner):
            if record is None:
                record = self._get(owner)
            if record is None:
                return None
            manifest = self.manifest(owner, record)
            chunks = {}
            for digest in manifest["chunks"]:
                key = owner + CHUNK_PATH + digest
                with self._refuse("GET", key):
                    envelope = self._get(key)
                    if envelope is None:
                        raise ValueError("a listed chunk is missing")
                    if not isinstance(envelope, dict) or envelope.keys() != {JSON_VALUE}:
                        raise ValueError("invalid chunk compression envelope")
                    chunks[digest] = decode_json_value(envelope)
            return chunk_manifest.unpack(manifest, chunks)
