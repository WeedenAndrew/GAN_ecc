import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import PureWindowsPath


__all__ = [
    "normalize_text", "request_key", "claim", "heartbeat",
    "release", "record", "decide",
]


def normalize_text(text: str) -> str:
    lines = [
        line.rstrip(" \t")
        for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ]
    start = 0
    end = len(lines)
    while start < end and lines[start] == "":
        start += 1
    while end > start and lines[end - 1] == "":
        end -= 1
    return "\n".join(lines[start:end])


def _path_text(path):
    path = path.replace("\\", "/")
    if (
        len(path) >= 3
        and path[0] == "/"
        and path[1] in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
        and path[2] == "/"
    ):
        path = path[1].upper() + ":" + path[2:]
    return path


def _resolved_path(path, base):
    path = _path_text(path)
    if PureWindowsPath(path).is_absolute() or path.startswith("/"):
        return path.rstrip("/")
    if PureWindowsPath(base).is_absolute():
        combined = base.rstrip("/") + "/" + path
        anchor = PureWindowsPath(combined).anchor.replace("\\", "/")
        parts = []
        for part in combined[len(anchor):].split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(part)
        return (anchor + "/".join(parts)).rstrip("/")
    return os.path.abspath(os.path.join(base, path)).replace("\\", "/").rstrip("/")


def request_key(question_path: str) -> str:
    question = _resolved_path(os.fspath(question_path), os.getcwd())
    with open(question, "r", encoding="utf-8", newline="") as stream:
        text = normalize_text(stream.read())
    base = question.rsplit("/", 1)[0]
    if not base:
        base = "/"
    elif len(base) == 2 and base[1] == ":":
        base += "/"
    digest = hashlib.sha256()
    digest.update((text + "\n").encode("utf-8"))
    lines = text.split("\n")
    for line in lines:
        if not line.startswith("file:"):
            continue
        path = _resolved_path(line[5:].strip(), base)
        if os.path.isfile(path):
            source_hash = hashlib.sha256()
            with open(path, "rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    source_hash.update(chunk)
            value = source_hash.hexdigest()
        else:
            value = "missing"
        digest.update(("file " + path + " " + value + "\n").encode("utf-8"))
    for line in lines:
        if not line.startswith("dir:"):
            continue
        path = _resolved_path(line[4:].strip(), base)
        digest.update(("dir " + path + "\n").encode("utf-8"))
        if not os.path.isdir(path):
            digest.update(b"missing\n")
            continue
        with os.scandir(path) as entries:
            ordered = sorted(entries, key=lambda entry: entry.name)
        for entry in ordered:
            value = "dir" if entry.is_dir() else str(entry.stat().st_size)
            digest.update((entry.name + " " + value + "\n").encode("utf-8"))
    return digest.hexdigest()


def _key(key):
    if (
        not isinstance(key, str)
        or len(key) != 64
        or any(char not in "0123456789abcdef" for char in key)
    ):
        raise ValueError("key must be 64 lowercase hexadecimal characters")


def _nonempty(value, name):
    if not isinstance(value, str) or not value:
        raise ValueError(name + " must be a non-empty string")


def _utc(now):
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("now must be a timezone-aware datetime")
    if now.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime")
    return now.astimezone(timezone.utc)


def _stamp(now):
    return _utc(now).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _positive(value, name):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not value > 0
    ):
        raise ValueError(name + " must be a positive number")


def _append(registry_path, key, owner, now, event, fields):
    _key(key)
    _nonempty(owner, "owner")
    row = {
        "event": event,
        "key": key,
        "owner": owner,
        "time": _stamp(now),
    }
    row.update(fields)
    line = json.dumps(row, ensure_ascii=True, allow_nan=False) + "\n"
    with open(registry_path, "a", encoding="utf-8", newline="\n") as stream:
        stream.write(line)
        stream.flush()
    return row


def _read(registry_path):
    try:
        with open(registry_path, "rb") as stream:
            lines = stream.readlines()
    except FileNotFoundError:
        return []
    rows = []
    for index, line in enumerate(lines):
        try:
            row = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeError) as error:
            if index == len(lines) - 1:
                break
            raise ValueError("invalid registry JSON") from error
        if not isinstance(row, dict) or not all(
            name in row for name in ("event", "key", "time")
        ):
            raise ValueError("registry row lacks required fields")
        if row["event"] not in (
            "claimed", "heartbeat", "released", "dropped", "served"
        ):
            raise ValueError("unknown registry event")
        try:
            value = row["time"]
            if not isinstance(value, str):
                raise ValueError("invalid registry time")
            instant = datetime.fromisoformat(
                value[:-1] + "+00:00" if value.endswith("Z") else value
            )
            instant = _utc(instant)
        except (ValueError, TypeError, OverflowError) as error:
            raise ValueError("invalid registry time") from error
        rows.append((row, instant))
    return rows


def _scan(rows, key, now, stale_after):
    claims = []
    active = {}
    latest_claim = {}
    latest_map = None
    for index, (row, instant) in enumerate(rows):
        if row["key"] != key:
            continue
        owner = row.get("owner")
        if not isinstance(owner, str):
            raise ValueError("registry owner must be a string")
        event = row["event"]
        if event == "claimed":
            state = {
                "row": row,
                "index": index,
                "last": instant,
                "ended": False,
            }
            claims.append(state)
            active.setdefault(owner, []).append(state)
            latest_claim[owner] = state
        elif event == "heartbeat":
            for state in active.get(owner, ()):
                if instant > state["last"]:
                    state["last"] = instant
        elif event == "released":
            for state in active.pop(owner, ()):
                state["ended"] = True
            if row.get("outcome") == "map":
                latest_map = (row, instant, latest_claim.get(owner))
    first_live = next(
        (
            state for state in claims
            if not state["ended"]
            and (now - state["last"]).total_seconds() <= stale_after
        ),
        None,
    )
    return first_live, latest_map


def claim(
    registry_path: str,
    key: str,
    owner: str,
    run_folder: str,
    now: datetime,
) -> bool:
    _nonempty(run_folder, "run_folder")
    instant = _utc(now)
    own = _append(
        registry_path, key, owner, now, "claimed", {"run_folder": run_folder}
    )
    first, _ = _scan(_read(registry_path), key, instant, 120)
    if (
        first is not None
        and first["row"].get("owner") == owner
        and first["row"]["time"] == own["time"]
    ):
        return True
    release(registry_path, key, owner, now, "lost")
    return False


def heartbeat(
    registry_path: str, key: str, owner: str, now: datetime
) -> None:
    _append(registry_path, key, owner, now, "heartbeat", {})


def release(
    registry_path: str,
    key: str,
    owner: str,
    now: datetime,
    outcome: str,
    map_path: str | None = None,
    map_sha256: str | None = None,
) -> None:
    if outcome not in ("map", "failed", "interrupted", "lost"):
        raise ValueError("unknown outcome")
    fields = {"outcome": outcome}
    if outcome == "map":
        _nonempty(map_path, "map_path")
        _nonempty(map_sha256, "map_sha256")
        fields.update(map_path=map_path, map_sha256=map_sha256)
    elif map_path is not None or map_sha256 is not None:
        raise ValueError("map fields are only permitted for outcome map")
    _append(registry_path, key, owner, now, "released", fields)


def record(
    registry_path: str,
    key: str,
    owner: str,
    now: datetime,
    event: str,
    **fields,
) -> None:
    if event not in ("dropped", "served"):
        raise ValueError("unknown event")
    for name, value in fields.items():
        if name in ("event", "key", "owner", "time"):
            raise ValueError("extra fields cannot replace required fields")
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError("extra fields must be JSON strings or numbers")
        if isinstance(value, float) and (
            value != value or value in (float("inf"), float("-inf"))
        ):
            raise ValueError("extra fields must be finite JSON numbers")
    _append(registry_path, key, owner, now, event, fields)


def decide(
    registry_path: str,
    key: str,
    now: datetime,
    max_age: float = 604800,
    stale_after: float = 120,
    fresh: bool = False,
) -> dict:
    _key(key)
    instant = _utc(now)
    _positive(max_age, "max_age")
    _positive(stale_after, "stale_after")
    first, latest_map = _scan(
        _read(registry_path), key, instant, stale_after
    )
    if first is not None:
        row = first["row"]
        return {
            "action": "drop",
            "run_folder": row.get("run_folder"),
            "owner": row["owner"],
        }
    if not fresh and latest_map is not None:
        row, finished, source = latest_map
        if source is not None and (instant - finished).total_seconds() <= max_age:
            return {
                "action": "serve",
                "run_folder": source["row"].get("run_folder"),
                "map_path": row.get("map_path"),
                "map_sha256": row.get("map_sha256"),
                "finished": row["time"],
            }
    return {"action": "run"}
