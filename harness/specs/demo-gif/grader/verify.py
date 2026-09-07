#!/usr/bin/env python3
"""Mechanical checks on the demo GIF. Tooling decides; no model has a vote.

Standard library only — a grader that needs `pip install` is a grader that does
not get run.

Parses the GIF stream directly rather than trusting a library, because the
checks that matter (is it actually animated, how long does it run) are exactly
the ones a naive header read gets wrong.

    python verify.py ../../../../auto_Interner/docs/media/demo.gif

Exit codes mirror classify.py:  0 pass · 1 behaviour · 2 contract
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

MIN_WIDTH, MAX_WIDTH = 600, 1600
MAX_BYTES = 10 * 1024 * 1024
MIN_SECONDS, MAX_SECONDS = 5.0, 60.0


class ContractFailure(Exception):
    """Could not be assessed at all. Nothing was judged."""


def parse_gif(data: bytes) -> tuple[int, int, int, float]:
    """Return (width, height, frame_count, duration_seconds).

    Walks the block structure. Frames are Image Descriptors (0x2C); delays live
    in Graphic Control Extensions (0x21 0xF9), in hundredths of a second.
    """
    if len(data) < 13 or data[:6] not in (b"GIF87a", b"GIF89a"):
        raise ContractFailure("not a GIF (bad magic number)")

    width, height, packed = struct.unpack("<HHB", data[6:11])
    i = 13
    if packed & 0x80:  # global colour table present
        i += 3 * (2 ** ((packed & 0x07) + 1))

    frames = 0
    delay_units = 0

    def skip_sub_blocks(pos: int) -> int:
        while pos < len(data) and data[pos]:
            pos += data[pos] + 1
        return pos + 1

    while i < len(data):
        block = data[i]
        if block == 0x3B:  # trailer
            break
        if block == 0x21:  # extension
            label = data[i + 1]
            if label == 0xF9 and i + 6 < len(data):  # graphic control
                delay_units += struct.unpack("<H", data[i + 4 : i + 6])[0]
            i = skip_sub_blocks(i + 2)
        elif block == 0x2C:  # image descriptor -> one frame
            frames += 1
            local = data[i + 9]
            i += 10
            if local & 0x80:
                i += 3 * (2 ** ((local & 0x07) + 1))
            i += 1  # LZW minimum code size
            i = skip_sub_blocks(i)
        else:
            raise ContractFailure(f"unexpected block 0x{block:02X} at byte {i}")

    return width, height, frames, delay_units / 100.0


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: verify.py <path-to-gif>", file=sys.stderr)
        return 2

    path = Path(argv[1])
    results: list[tuple[str, bool, str]] = []

    # M1 / M2 are CONTRACT — without them nothing else can be judged.
    if not path.is_file():
        print(f"  M1  CONTRACT  no file at {path}")
        print("\nCONTRACT — the artifact is not there. Nothing was assessed.")
        return 2
    results.append(("M1", True, f"exists ({path.name})"))

    data = path.read_bytes()
    try:
        width, height, frames, seconds = parse_gif(data)
    except ContractFailure as exc:
        print(f"  M2  CONTRACT  {exc}")
        print("\nCONTRACT — not a readable GIF. Nothing was assessed.")
        return 2
    results.append(("M2", True, f"valid GIF, {width}x{height}"))

    size_mb = len(data) / 1024 / 1024
    results += [
        ("M3", frames > 1, f"{frames} frames"),
        ("M4", width >= MIN_WIDTH, f"width {width}px (min {MIN_WIDTH})"),
        ("M5", len(data) <= MAX_BYTES, f"{size_mb:.1f} MB (max 10.0)"),
        ("M6", MIN_SECONDS <= seconds <= MAX_SECONDS,
         f"{seconds:.1f}s (want {MIN_SECONDS:.0f}-{MAX_SECONDS:.0f})"),
        ("M7", width <= MAX_WIDTH, f"width {width}px (max {MAX_WIDTH})"),
    ]

    for cid, ok, detail in results:
        print(f"  {cid}  {'pass    ' if ok else 'BEHAVIOUR'}  {detail}")

    failed = [c for c, ok, _ in results if not ok]
    print()
    if failed:
        print(f"BEHAVIOUR — {len(failed)} check(s) failed: {', '.join(failed)}")
        print("Report the IDs to the builder. Do not fix it yourself.")
        return 1

    print("All mechanical checks pass. H1-H7 still need a human watching it once.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
