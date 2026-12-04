"""Compress Nitric history moved aside by cache_helper, preserving every original."""

import argparse
import gzip
from pathlib import Path
import shutil
import stat
import sys
import zlib


HISTORY = Path(__file__).resolve().parents[2] / "_to_delete" / "nitric-history"
ORIGINALS = "_gzipped_originals"
LIMIT_BYTES = 500_000_000
CHUNK_BYTES = 1024 * 1024


def entry_info(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        return None
    return info


def folder_bytes(folder):
    total = 0
    for path in folder.iterdir():
        info = entry_info(path)
        if info is None:
            continue
        if stat.S_ISDIR(info.st_mode):
            total += folder_bytes(path)
        elif stat.S_ISREG(info.st_mode):
            total += info.st_size
    return total


def compress_and_move(source, archive, original):
    if original.exists() or original.is_symlink():
        raise FileExistsError(f"saved original already exists: {original.name}")
    with source.open("rb") as raw:
        try:
            output = archive.open("xb")
        except FileExistsError:
            # A previous attempt may have verified the gzip but hit a locked original.
            info = entry_info(archive)
            if info is None or not stat.S_ISREG(info.st_mode):
                raise ValueError("existing gzip path is not a regular file")
        else:
            with output, gzip.GzipFile(filename="", fileobj=output, mode="wb", mtime=0) as compressed:
                shutil.copyfileobj(raw, compressed, CHUNK_BYTES)
            raw.seek(0)
        with gzip.open(archive, "rb") as compressed:
            while True:
                block = raw.read(CHUNK_BYTES)
                if block != compressed.read(CHUNK_BYTES):
                    raise ValueError("gzip verification found different bytes")
                if not block:
                    break
    # Close the source before renaming it so Windows can move it.
    compressed_size = archive.stat().st_size
    source.rename(original)
    return compressed_size


def tidy(folder, dry_run=False):
    if folder.resolve() != folder.absolute():
        raise ValueError("history folder must not resolve outside its configured path")
    candidates = []
    if folder.exists():
        for path in folder.iterdir():
            if path.suffix.lower() == ".json":
                info = entry_info(path)
                if info is not None and stat.S_ISREG(info.st_mode):
                    candidates.append((info.st_mtime_ns, path.name, info.st_size))
    candidates.sort()
    if candidates:
        print(f"Keeping newest: {candidates[-1][1]}")

    originals = folder / ORIGINALS
    to_process = candidates[:-1]
    if to_process and not dry_run:
        originals.mkdir(exist_ok=True)
        info = entry_info(originals)
        if info is None or not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"{ORIGINALS} must be a local directory")

    count = before = after = skipped = errors = 0
    for _, name, size in to_process:
        archive = folder / (name + ".gz")
        if dry_run:
            print(f"Would gzip {name} to {archive.name} ({size} source bytes), verify it, "
                  f"then move the original to {ORIGINALS}/")
            continue
        try:
            after += compress_and_move(folder / name, archive, originals / name)
        except PermissionError:
            skipped += 1
            print(f"Skipped locked or inaccessible file: {name}")
        except FileNotFoundError:
            skipped += 1
            print(f"Skipped file that moved during cleanup: {name}")
        except (OSError, EOFError, ValueError, zlib.error) as error:
            errors += 1
            print(f"Could not process {name}: {error}")
        else:
            count += 1
            before += size

    total = folder_bytes(folder) if folder.exists() else 0
    if dry_run:
        planned_bytes = sum(size for _, _, size in to_process)
        print(f"Dry run: {len(to_process)} files planned, {planned_bytes} source bytes")
    else:
        print(f"Compressed {count} files: {before} bytes before, {after} gzip bytes after; "
              f"{skipped} skipped, {errors} errors")
    print(f"Folder total (including saved originals): {total} bytes ({total / 1_000_000:.2f} MB)")
    if total > LIMIT_BYTES:
        print("Folder total exceeds 500 MB. Tell Andrew the folder size.")
        return 3
    return 1 if errors else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print the plan without changing any files")
    args = parser.parse_args(argv)
    try:
        return tidy(HISTORY, args.dry_run)
    except (OSError, ValueError) as error:
        print(f"Cache history tidy failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
