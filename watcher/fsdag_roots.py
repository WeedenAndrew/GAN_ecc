"""The dependency map's allowed project folders and shared path exclusions."""

from argparse import ArgumentParser
from fnmatch import fnmatchcase
import os
from pathlib import Path
import re
import tomllib
from urllib.parse import unquote


# Andrew 2026-12-03: "I want it to be able to host the map at whatever codebase or structure I point it at"
CONFIG = tomllib.loads(Path(__file__).with_suffix(".toml").read_text(encoding="utf-8"))
ROOTS = CONFIG["roots"]
DEFAULT = "gan_ecc"
PROJECTS = Path(__file__).resolve().parents[2]
PATTERNS = tuple(pattern.casefold() for pattern in CONFIG["exclude"]["patterns"])
PRIVATE_DIRS = {name.casefold() for name in CONFIG["exclude"]["directories"]}


def folder_name(root_id):
    if not isinstance(root_id, str) or root_id not in ROOTS:
        raise ValueError("unknown dependency map root ID")
    return ROOTS[root_id]


def resolve(root_id):
    name = folder_name(root_id)
    listed = PROJECTS / name
    if listed.parent != PROJECTS or listed.name != name:
        raise ValueError(f"dependency map root {root_id} is not the listed folder")
    try:
        real = listed.resolve(strict=True)
    except FileNotFoundError as error:
        raise ValueError(f"dependency map root {root_id} is missing") from error
    if (not listed.is_dir() or listed.is_symlink() or listed.is_junction()
            or os.path.normcase(real) != os.path.normcase(listed)):
        raise ValueError(f"dependency map root {root_id} is not the listed folder")
    return Path(os.path.normcase(real))


def excluded(path, directory=False):
    # Decode link destinations in the callers, never on-disk names here.
    parts = [part.strip().rstrip(". ").casefold()
             for part in re.split(r"[/\\]", str(path))]
    return (not PRIVATE_DIRS.isdisjoint(parts if directory else parts[:-1])
            or any(fnmatchcase(part, pattern) for part in parts for pattern in PATTERNS))


def private_reference(raw):
    # References can carry URL escapes, a script anchor, a fragment or an ADS.
    value = unquote(raw).split("#", 1)[0]
    return any(excluded(part, directory=True) for part in re.split(r"[?:=&]", value))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root_id")
    args = parser.parse_args()
    try:
        print(resolve(args.root_id))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
