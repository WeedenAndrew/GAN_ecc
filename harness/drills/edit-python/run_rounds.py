"""Fixture-only round launcher: real grading, sealed checkpoints, no Docker."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rounds


def put(run_id, rnd, record):
    # This drill exercises edit rounds, not Nitric availability. Keep the real
    # sealed checkpoint so bypassing storage cannot hide a broken save boundary.
    state = rounds.sealed.unseal(record["sealed"])
    assert state["rnd"] == record["round"] == rnd, "checkpoint round must agree"
    assert state["history"] == record["summary"], "checkpoint summary must agree"
    root = Path(os.environ["GAN_STATE_DIR"])
    root.mkdir(parents=True, exist_ok=True)
    path = root / "checkpoints.json"
    records = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    records.append({"run_id": run_id, **record})
    path.write_text(json.dumps(records), encoding="utf-8")


def refuse_store(*args, **kwargs):
    raise AssertionError("the Python edit fixture must not start Nitric or Docker")


if __name__ == "__main__":
    rounds.STORE.put = put
    rounds.STORE._call = refuse_store
    raise SystemExit(rounds.main(sys.argv[1:]))
