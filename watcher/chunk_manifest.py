import hashlib as _hashlib
import json as _json


def _validate_value(value: object) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise ValueError("Object keys must be strings")
            _validate_value(child)
    elif isinstance(value, list):
        for child in value:
            _validate_value(child)
    elif not isinstance(value, (str, int, float)):
        raise ValueError("Values must be non-null JSON values")


def _canonical_json(obj: object) -> str:
    return _json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )


def split_keys(items: dict[str, object], max_bytes: int) -> list[list[str]]:
    if not isinstance(items, dict):
        raise ValueError("items must be a dict")
    if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or max_bytes <= 0:
        raise ValueError("max_bytes must be a positive integer")
    if any(not isinstance(key, str) for key in items):
        raise ValueError("Object keys must be strings")

    groups: list[list[str]] = []
    group_size = 0
    for key in sorted(items):
        value = items[key]
        try:
            _validate_value(value)
            item_size = len(_canonical_json({key: value}).encode("utf-8"))
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError("Item is not representable as canonical JSON") from exc

        if item_size > max_bytes:
            raise ValueError("An item exceeds max_bytes on its own")

        # Adding an item replaces its two outer braces with one comma.
        if not groups or group_size + item_size - 1 > max_bytes:
            groups.append([key])
            group_size = item_size
        else:
            groups[-1].append(key)
            group_size += item_size - 1

    return groups


def pack(items: dict[str, object], max_bytes: int) -> tuple[dict, dict[str, str]]:
    digests: list[str] = []
    chunks: dict[str, str] = {}
    for group in split_keys(items, max_bytes):
        text = _canonical_json({key: items[key] for key in group})
        digest = _hashlib.sha256(text.encode("utf-8")).hexdigest()
        digests.append(digest)
        chunks[digest] = text
    return {"format": 1, "chunks": digests}, chunks


def _reject_constant(constant: str) -> None:
    raise ValueError(f"Invalid JSON constant: {constant}")


def unpack(manifest: dict, chunks: dict[str, str]) -> dict[str, object]:
    if not isinstance(manifest, dict) or manifest.get("format") != 1:
        raise ValueError("Invalid manifest format")
    digests = manifest.get("chunks")
    if not isinstance(digests, list) or any(
        not isinstance(digest, str) for digest in digests
    ):
        raise ValueError("Manifest chunks must be a list of strings")
    if not isinstance(chunks, dict):
        raise ValueError("chunks must be a dict")

    items: dict[str, object] = {}
    for digest in digests:
        if digest not in chunks:
            raise ValueError("A listed chunk is missing")
        text = chunks[digest]
        if not isinstance(text, str):
            raise ValueError("Chunk text must be a string")
        try:
            data = text.encode("utf-8")
        except UnicodeError as exc:
            raise ValueError("Chunk text is not valid UTF-8") from exc
        if _hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Chunk digest does not match its text")

        try:
            chunk_items = _json.loads(text, parse_constant=_reject_constant)
        except (ValueError, RecursionError) as exc:
            raise ValueError("Chunk text is not a JSON object") from exc
        if not isinstance(chunk_items, dict):
            raise ValueError("Chunk text is not a JSON object")
        if any(key in items for key in chunk_items):
            raise ValueError("A key appears in more than one listed chunk")
        items.update(chunk_items)
    return items
