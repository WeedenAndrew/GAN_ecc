"""Manually append completed PICKUP sections to the Overseer archive."""

import argparse
from pathlib import Path
import sys


PICKUP = Path(__file__).resolve().parent / "herdr-overseer" / "PICKUP.md"


def make_cold():
    """The cold store (gan-lookup-cold; its local spool if the cache is down)."""
    watcher = Path(__file__).resolve().parent
    sys.path.insert(0, str(watcher.parent.parent / "custom_Database" / "tools"))
    sys.path.insert(0, str(watcher))
    import cache_helper
    import lookup_cache
    return lookup_cache.ColdStore(lookup_cache.HttpStore(cache_helper, lookup_cache.COLD_NAMESPACE))


def cold_save(sections: list[tuple[str, str]], cold=None) -> list[dict]:
    """Rotated sections are context too: cold-save each one, keyed by its sha. Never fails a rotation."""
    saved = []
    try:
        cold = cold or make_cold()
        for heading, text in sections:
            saved.append(cold.save("pickup_rotate", {"heading": heading}, text))
    except Exception as error:  # the archive file already holds the text
        print(f"cold save skipped: {type(error).__name__}: {error}", file=sys.stderr)
    return saved


def rotate(pickup: Path, *, dry_run: bool, sections: list | None = None) -> list[str]:
    with pickup.open(encoding="utf-8", newline="") as source:
        lines = source.readlines()

    starts = [index for index, line in enumerate(lines) if line.startswith("## ")]
    starts.append(len(lines))
    kept = lines[:starts[0]]
    moved = []
    headings = []
    for start, end in zip(starts, starts[1:]):
        section = lines[start:end]
        if any(line.rstrip("\r\n") == "Status: done" for line in section[1:]):
            headings.append(section[0].rstrip("\r\n"))
            moved.extend(section)
            if sections is not None:
                sections.append((headings[-1], "".join(section)))
        else:
            kept.extend(section)

    if moved and not dry_run:
        archive = pickup.with_name("PICKUP-archive.md")
        _save_rotation(pickup, archive, lines, kept, moved)
    return headings


def _save_rotation(pickup: Path, archive: Path, original: list[str],
                   kept: list[str], moved: list[str]) -> None:
    # Exclusive staging prevents two rotations from updating the same files.
    draft = pickup.with_name(f".{pickup.name}.rotate.tmp")
    output = draft.open("xb")
    committed = False
    try:
        with output:
            output.write("".join(kept).encode("utf-8"))
        if pickup.read_bytes() != "".join(original).encode("utf-8"):
            raise OSError(f"{pickup.name} changed during rotation. Run again.")

        archive_existed = archive.exists()
        try:
            with archive.open("a+b", buffering=0) as destination:
                size = destination.seek(0, 2)
                try:
                    addition = "".join(moved).encode("utf-8")
                    if size:
                        destination.seek(-1, 2)
                        if destination.read(1) not in (b"\r", b"\n"):
                            addition = b"\n" + addition
                    if destination.write(addition) != len(addition):
                        raise OSError(f"Incomplete write to {archive.name}")
                    draft.replace(pickup)
                    committed = True
                except OSError:
                    destination.truncate(size)
                    raise
        except OSError:
            if not committed and not archive_existed:
                archive.unlink(missing_ok=True)
            raise
    finally:
        if not committed:
            draft.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print headings without changing files.")
    args = parser.parse_args(argv)
    sections: list[tuple[str, str]] = []
    try:
        headings = rotate(PICKUP, dry_run=args.dry_run, sections=sections)
    except OSError as error:
        parser.exit(1, f"PICKUP rotation failed: {error}\n")
    if sections and not args.dry_run:
        cold_save(sections)
    if headings:
        print("Would archive:" if args.dry_run else "Archived:")
        print(*headings, sep="\n")
    else:
        print("No completed PICKUP sections.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
