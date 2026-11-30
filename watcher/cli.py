"""Local terminal controls for the watcher and Overseer."""

import argparse
import json
import os
import re
import subprocess

from mcp_server import call
from universal import H, LANES, NAME_OK, OVERSEER_MODELS, REPO, bash


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Show queued jobs and latest observed usage limits")
    commands.add_parser("schedules", help="Show saved handoff schedules")
    save = commands.add_parser("schedule", help="Create or update a staged job's schedule")
    save.add_argument("job")
    save.add_argument("run_at", help="ISO 8601 with a UTC offset")
    save.add_argument("description")
    save.add_argument("--paused", action="store_true")
    hold = commands.add_parser("hold", help="Record or clear a lane hold")
    hold.add_argument("lane", choices=LANES)
    timing = hold.add_mutually_exclusive_group(required=True)
    timing.add_argument("--until", help="ISO 8601 with a UTC offset")
    timing.add_argument("--minutes", type=float, help="0 clears the hold")
    commands.add_parser("cards", help="Show Inbox fingerprints and Needs you line numbers")
    stage = commands.add_parser("stage-overseer", help="Stage a single Inbox card")
    stage.add_argument("job")
    stage.add_argument("fingerprint")
    stage.add_argument("--model", choices=OVERSEER_MODELS, help="Pin the lead in the signed job")
    answer = commands.add_parser("answer", help="Answer one Overseer question")
    answer.add_argument("line", type=int)
    answer.add_argument("words", nargs="+")
    grill = commands.add_parser("grill", help="Start an interactive Grill-Me interview in Claude Code")
    grill.add_argument("idea", nargs="?", default="")
    grill.add_argument("--model", choices=OVERSEER_MODELS)
    args = parser.parse_args()

    if args.command in ("cards", "answer"):
        flags = ["--list-cards"] if args.command == "cards" else ["answer", str(args.line), *args.words]
        return subprocess.call([bash(), "overseer/run.sh", *flags], cwd=REPO)
    if args.command == "stage-overseer":
        if not NAME_OK.fullmatch(args.job) or args.job in (".", ".."):
            parser.error("invalid job folder name")
        if not re.fullmatch(r"[0-9a-f]{64}", args.fingerprint):
            parser.error("use the fingerprint from the cards command")
        folder = H / args.job
        try:
            folder.mkdir()
            content = args.fingerprint + "\n"
            if args.model:
                content += args.model + "\n"
            (folder / "OVERSEER-CARD").write_text(content, encoding="ascii")
        except OSError as exc:
            parser.exit(1, f"could not stage {args.job}: {exc}\n")
        print(f"Staged {args.job}. Save its schedule to get the approval hash.")
        return 0
    if args.command == "grill":
        env = dict(os.environ, OVERSEER_MODEL=args.model) if args.model else None
        return subprocess.call([bash(), "overseer/run.sh", "--grill", args.idea], cwd=REPO, env=env)

    tool = {"status": "watcher_status", "schedules": "list_schedules", "schedule": "save_schedule",
            "hold": "set_wait"}[args.command]
    payload = {k: v for k, v in vars(args).items() if k != "command"}
    response = call(tool, payload)
    try:
        result = json.loads(response)
    except ValueError:
        print(response)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok", tool == "watcher_status") else 1


if __name__ == "__main__":
    raise SystemExit(main())
