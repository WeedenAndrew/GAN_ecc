"""Read-only import profile inputs for the planning symbol map."""
import ast
import configparser
from fnmatch import fnmatchcase
import hashlib
import json
from pathlib import Path
import shlex
import tomllib

VERSION = "ordered-launch-2"
PROJECT = "python_launch_profiles.toml"
CONFIGS = ("pytest.ini", ".pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg")


def pytest_options(path):
    if path.suffix == ".toml":
        return tomllib.loads(path.read_text(encoding="utf-8")) \
            .get("tool", {}).get("pytest", {}).get("ini_options")
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(path.read_text(encoding="utf-8-sig"))
    section = {"tox.ini": "pytest", "setup.cfg": "tool:pytest"}.get(path.name, "pytest")
    return dict(parser[section]) if section in parser else ({} if path.name.startswith(
        ("pytest.ini", ".pytest.ini")) else None)


def words(options, key, default=()):
    value = options.get(key, default)
    return shlex.split(value) if isinstance(value, str) else value


def manifest_path(root, manifest, field, name, *, directory=False, either=False):
    relative = Path(name)
    path = root / relative
    if relative.anchor or not path.resolve().is_relative_to(root):
        raise ValueError(f"{manifest.name}: {field} must stay within the project: {name}")
    exists = path.exists() if either else (path.is_dir() if directory else path.is_file())
    if not exists:
        raise ValueError(f"{manifest.name}: {field} has a missing or invalid path: {name}")
    return path


class Inventory:
    def __init__(self, root, paths):
        self.root = root
        self.config = {}
        inputs = {}
        manifest = root / PROJECT
        try:
            raw_manifest = manifest.read_bytes()
        except FileNotFoundError:
            raw_manifest = None
        self.has_manifest = raw_manifest is not None
        data = tomllib.loads(raw_manifest.decode("utf-8")) if self.has_manifest else {}
        self.launches = data.get("launch", [])
        self.suites = data.get("pytest", [{"cwd": "."}])
        inputs[PROJECT] = hashlib.sha256(raw_manifest).hexdigest() if self.has_manifest else None
        physical_root = root.resolve()
        for launch in self.launches:
            if "cwd" in launch:
                manifest_path(physical_root, manifest, "launch.cwd", launch["cwd"], directory=True)
            if "scripts" in launch:
                launch["scripts"] = list(dict.fromkeys(launch["scripts"]))
                for name in launch["scripts"]:
                    manifest_path(physical_root, manifest, "launch.scripts", name)
            for name in launch.get("pythonpath", ()):
                manifest_path(physical_root, manifest, "launch.pythonpath", name, directory=True)
        for suite in data.get("pytest", []):
            manifest_path(physical_root, manifest, "pytest.cwd", suite["cwd"], directory=True)
            for name in suite.get("paths", ()):
                manifest_path(physical_root, manifest, "pytest.paths", name, either=True)
            for name in suite.get("pythonpath", ()):
                manifest_path(physical_root, manifest, "pytest.pythonpath", name, directory=True)
        for name in dict.fromkeys(data.get("evidence", {}).get("files", ())):
            path = manifest_path(physical_root, manifest, "evidence.files", name)
            inputs[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        folders = {Path(".")}
        for path in paths:
            relative = path.relative_to(root)
            folders.update(relative.parents)
            if path.name == "conftest.py":
                inputs[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
            # These source expressions affect import precedence even on a reused parse.
            raw = path.read_bytes()
            if b"sys.path" in raw or b"PYTHONPATH" in raw:
                inputs[relative.as_posix()] = hashlib.sha256(raw).hexdigest()
        for folder in sorted(folders):
            for name in CONFIGS:
                path = root / folder / name
                if path.is_file() and not path.is_symlink() and not path.is_junction():
                    options = pytest_options(path)
                    if options is not None:
                        self.config[folder] = options
                        inputs[(folder / name).as_posix()] = options
                        break
        self.digest = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()

    def indexed(self, paths):
        from .index import source_name
        for path in paths:
            relative = path.relative_to(self.root)
            if source_name(relative) or self.is_test(relative.as_posix()) or path.name == "__init__.py":
                yield path

    def options(self, name, cwd="."):
        # A targeted collection searches up from the selected path. Its rootdir
        # names test modules in importlib mode, and does not make a directory importable.
        for folder in Path(name).parents:
            if folder in self.config:
                return folder, self.config[folder]
        return Path(cwd), {}

    def is_test(self, name):
        path = Path(name)
        if path.name == "conftest.py" or path.match("test_*.py") or path.match("*_test.py"):
            return True
        _, options = self.options(name)
        return any(fnmatchcase(path.name, pattern) for pattern in words(options, "python_files"))


def local_path_updates(root, name, tree):
    """Record only statically known path operations, without storing source literals."""
    values = {"__file__": root / name}

    def value(node):
        if isinstance(node, ast.Name):
            return values.get(node.id)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, str)):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            left, right = value(node.left), value(node.right)
            if isinstance(left, Path) and isinstance(right, str):
                return left / right
        if isinstance(node, ast.Attribute) and node.attr == "parent":
            path = value(node.value)
            if isinstance(path, Path):
                return path.parent
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "parents":
            path, index = value(node.value.value), value(node.slice)
            if isinstance(path, Path) and isinstance(index, int) and 0 <= index < len(path.parents):
                return path.parents[index]
        if isinstance(node, ast.Call) and not node.keywords:
            if isinstance(node.func, ast.Name) and node.func.id in {"Path", "str"} and len(node.args) == 1:
                argument = value(node.args[0])
                # Keep Path provenance through str() so no arbitrary strings become roots.
                if isinstance(argument, Path):
                    return argument
            if isinstance(node.func, ast.Attribute) and node.func.attr in {"resolve", "absolute"} and not node.args:
                return value(node.func.value)
        return None

    def path_list(nodes):
        paths = [value(node) for node in nodes]
        if all(isinstance(path, Path) for path in paths):
            # Outside roots cannot supply a file in the project index.
            return [path.relative_to(root).as_posix() for path in paths if path.is_relative_to(root)]

    def sys_path(node):
        return isinstance(node, ast.Attribute) and node.attr == "path" and (
            isinstance(node.value, ast.Name) and node.value.id == "sys")

    updates = []
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if isinstance(target, ast.Name):
                    values[target.id] = value(statement.value)
                if (isinstance(target, ast.Subscript) and sys_path(target.value)
                        and isinstance(target.slice, ast.Slice) and target.slice.lower is None
                        and value(target.slice.upper) == 0 and target.slice.step is None
                        and isinstance(statement.value, (ast.List, ast.Tuple))):
                    paths = path_list(statement.value.elts)
                    if paths:
                        updates.append([statement.lineno, "prepend", paths])
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            call = statement.value
            if not isinstance(call.func, ast.Attribute) or not sys_path(call.func.value) or call.keywords:
                continue
            if call.func.attr == "insert" and len(call.args) == 2 and value(call.args[0]) == 0:
                paths = path_list(call.args[1:])
                if paths:
                    updates.append([statement.lineno, "prepend", paths])
            if call.func.attr == "append" and len(call.args) == 1:
                paths = path_list(call.args)
                if paths:
                    updates.append([statement.lineno, "append", paths])
    return updates
