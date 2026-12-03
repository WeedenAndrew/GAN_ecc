"""Conservative project declarations and references, without executing source."""
import ast
import os
from pathlib import Path

DECL = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
SKIP = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".tox",
        ".nox", "build", "dist", "tests", "test", ".eggs", "node_modules"}


def source_name(name):
    path = Path(name)
    return (path.suffix == ".py" and path.name not in {"conftest.py", "setup.py"}
            and not path.name.startswith("test_") and not path.name.endswith("_test.py")
            and not any(p in SKIP or p.endswith(".egg-info") for p in path.parts[:-1]))


def source_files(root):
    """Test bodies and installed packages never enter the signature channel."""
    root = Path(root).resolve(strict=True)
    result = []
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.endswith(".egg-info"))
        for name in dirs + names:
            path = Path(folder) / name
            if path.is_symlink() or path.is_junction():
                raise ValueError("Python index refuses links: " + str(path.relative_to(root)))
        for name in sorted(names):
            if source_name((Path(folder) / name).relative_to(root)):
                result.append(Path(folder) / name)
    return sorted(result)


def module_name(name):
    """Return the existing dotted import name, or None for a standalone script."""
    parts = Path(name).with_suffix("").parts
    if len(parts) > 1 and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    # Andrew 2026-12-02: "lets apply 3 universally ..."
    if not parts or not all(p.isidentifier() for p in parts):
        return None
    return ".".join(parts)


def annotation(node, forward=True):
    # A literal annotation can itself contain a secret. Only identifier/type
    # structure survives, including parsed forward references.
    if node is None:
        return ""
    if forward and isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            return annotation(ast.parse(node.value, mode="eval").body, False)
        except SyntaxError:
            return "object"
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = annotation(node.value, False)
        return base + "." + node.attr if base != "object" else "object"
    if isinstance(node, ast.Subscript):
        return annotation(node.value) + "[" + annotation(node.slice, False) + "]"
    if isinstance(node, ast.Tuple):
        return ", ".join(annotation(x, False) for x in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return annotation(node.left, False) + " | " + annotation(node.right, False)
    return "object"


def signature(node):
    if isinstance(node, ast.ClassDef):
        return "type " + node.name + ("(" + ", ".join(annotation(b) for b in node.bases) + ")" if node.bases else "")
    args = node.args
    def arg(a, prefix=""):
        return prefix + a.arg + (": " + annotation(a.annotation) if a.annotation else "")
    values = [arg(a) for a in args.posonlyargs]
    if values:
        values.append("/")
    values += [arg(a) for a in args.args]
    if args.vararg:
        values.append(arg(args.vararg, "*"))
    elif args.kwonlyargs:
        values.append("*")
    values += [arg(a) for a in args.kwonlyargs]
    if args.kwarg:
        values.append(arg(args.kwarg, "**"))
    return ("async " if isinstance(node, ast.AsyncFunctionDef) else "") + "def " + node.name + "(" + ", ".join(values) + ")" + (
        " -> " + annotation(node.returns) if node.returns else "")


class Index:
    def __init__(self, root, trees=None):
        self.root = Path(root).resolve(strict=True)
        self.nodes, self.scopes, self.parents = {}, {}, {}
        self.bindings, self.kinds, self.modules, self.canonical = {}, {}, {}, {}
        self.calls, self.unknown, self.edges = [], [], {}
        self.trees = {}
        paths = source_files(self.root) if trees is None else [self.root / name for name in sorted(trees)]
        source_keys = set()
        for path in paths:
            name = path.relative_to(self.root).as_posix()
            module = module_name(name)
            key = module or name
            if key in source_keys:
                kind = "module" if module is not None else "script"
                raise ValueError(f"ambiguous Python {kind}: {key}")
            source_keys.add(key)
            if module is not None:
                self.modules[module] = name
            self.trees[name] = (trees[name] if trees is not None else
                                ast.parse(path.read_text(encoding="utf-8-sig"), filename=name))
        for name, tree in self.trees.items():
            scope = (name, "")
            self.parents[scope], self.bindings[scope], self.kinds[scope] = None, {}, "module"
            self._walk(tree, scope, module_name(name))
        for key, node in self.nodes.items():
            self.edges[key] = set()
        for name, tree in self.trees.items():
            for node in ast.walk(tree):
                scope = self.scopes[id(node)]
                caller = scope if scope in self.nodes else None
                if isinstance(node, ast.Call):
                    target = self.resolve(node.func, scope)
                    if caller and target in self.nodes:
                        self.link(caller, target)
                        self.calls.append({"file": name, "caller": caller[1],
                                           "callee": target[1], "line": node.lineno,
                                           "target_file": target[0]})
                    else:
                        self.unknown.append({"file": name, "caller": scope[1] or "module",
                                             "callee": "unknown", "line": node.lineno})
                if isinstance(node, DECL):
                    owner = (name, self._symbol(node))
                    annotations = (node.bases if isinstance(node, ast.ClassDef) else
                                   [a.annotation for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs]
                                   + [node.returns]
                                   + [a.annotation for a in (node.args.vararg, node.args.kwarg) if a])
                    for value in annotations:
                        if isinstance(value, ast.Constant) and isinstance(value.value, str):
                            try:
                                value = ast.parse(value.value, mode="eval").body
                            except SyntaxError:
                                continue
                        if value is not None:
                            for ref in ast.walk(value):
                                if isinstance(ref, (ast.Name, ast.Attribute)):
                                    target = self.resolve(ref, scope)
                                    if target in self.nodes:
                                        self.link(owner, target)

    def _symbol(self, node):
        return self.node_symbols[id(node)]

    def _bind(self, scope, name, value):
        # Rebinding and conditional alternatives are ambiguous, never guessed.
        bindings = self.bindings[scope]
        bindings[name] = value if name not in bindings else None

    def _walk(self, node, scope, module):
        if not hasattr(self, "node_symbols"):
            self.node_symbols = {}
        self.scopes[id(node)] = scope
        if isinstance(node, DECL):
            symbol = scope[1] + "." + node.name if scope[1] else node.name
            key = (scope[0], symbol)
            if key in self.nodes:
                raise ValueError("ambiguous declaration: " + str(key))
            self.nodes[key] = node
            self.node_symbols[id(node)] = symbol
            if module is not None:
                self.canonical[module + "." + symbol] = key
            self._bind(scope, node.name, ("decl", key))
            self.parents[key], self.bindings[key] = scope, {}
            self.kinds[key] = "class" if isinstance(node, ast.ClassDef) else "function"
            for parameter in getattr(node, "type_params", []):
                self._bind(key, parameter.name, None)
            # Defaults/decorators/annotations execute in the enclosing scope.
            for field, value in ast.iter_fields(node):
                if field == "body":
                    for child in value:
                        self._walk(child, key, module)
                elif isinstance(value, ast.AST):
                    self._walk(value, scope, module)
                elif isinstance(value, list):
                    for child in value:
                        if isinstance(child, ast.AST):
                            self._walk(child, scope, module)
            if not isinstance(node, ast.ClassDef):
                for arg in node.args.posonlyargs + node.args.args + node.args.kwonlyargs + [
                        a for a in (node.args.vararg, node.args.kwarg) if a]:
                    self._bind(key, arg.arg, None)
            return
        if isinstance(node, ast.Import):
            for alias in node.names:
                self._bind(scope, alias.asname or alias.name.split(".")[0],
                           ("import", alias.name if alias.asname else alias.name.split(".")[0]))
        if isinstance(node, ast.ImportFrom):
            prefix = node.module or ""
            if node.level and module is None:
                # Standalone scripts have no package for a relative import.
                prefix = ""
            elif node.level:
                package = module.split(".")
                if Path(scope[0]).stem != "__init__":
                    package = package[:-1]
                if node.level > len(package):
                    prefix = ""
                else:
                    prefix = ".".join(package[:len(package) - node.level + 1] + ([prefix] if prefix else []))
            for alias in node.names:
                self._bind(scope, alias.asname or alias.name,
                           ("import", prefix + "." + alias.name) if alias.name != "*" else None)
        if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            self._bind(scope, node.name, None)
        if isinstance(node, ast.MatchMapping) and node.rest:
            self._bind(scope, node.rest, None)
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            self._bind(scope, node.id, None)
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            for name in node.names:
                self._bind(scope, name, None)
        # Lambda/comprehension bindings need runtime scope analysis. Mark their
        # calls unknown rather than connecting a shadowed name to project code.
        if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            opaque = (scope[0], scope[1] + ".<dynamic>")
            self.parents[opaque], self.bindings[opaque], self.kinds[opaque] = None, {}, "dynamic"
            for child in ast.iter_child_nodes(node):
                self._walk(child, opaque, module)
            return
        for child in ast.iter_child_nodes(node):
            self._walk(child, scope, module)

    def exported(self, dotted, seen=()):
        if dotted in seen:
            return None
        if dotted in self.canonical:
            key = self.canonical[dotted]
            parent = self.parents[key]
            binding = self.bindings[parent].get(dotted.rsplit(".", 1)[-1])
            return key if binding == ("decl", key) else None
        for module in sorted(self.modules, key=len, reverse=True):
            if dotted.startswith(module + "."):
                rest = dotted[len(module) + 1:]
                first, _, tail = rest.partition(".")
                binding = self.bindings[(self.modules[module], "")].get(first)
                if binding and binding[0] == "import":
                    return self.exported(binding[1] + ("." + tail if tail else ""), (*seen, dotted))
        return None

    def binding(self, name, scope):
        while scope is not None:
            values = self.bindings[scope]
            if "*" in values:
                return None
            if name in values:
                return values[name]
            scope = self.parents[scope]
            if scope is not None and self.kinds[scope] == "class":
                scope = self.parents[scope]
        return None

    def resolve(self, node, scope):
        attrs = []
        while isinstance(node, ast.Attribute):
            attrs.insert(0, node.attr)
            node = node.value
        if not isinstance(node, ast.Name):
            return None
        binding = self.binding(node.id, scope)
        if not binding:
            return None
        kind, value = binding
        if kind == "decl":
            if not attrs:
                return value
            if isinstance(self.nodes[value], ast.ClassDef):
                return (value[0], value[1] + "." + ".".join(attrs)) if (
                    value[0], value[1] + "." + ".".join(attrs)) in self.nodes else None
            return None
        return self.exported(value + ("." + ".".join(attrs) if attrs else ""))

    def link(self, a, b):
        self.edges.setdefault(a, set()).add(b)
        self.edges.setdefault(b, set()).add(a)

    def keys(self, seeds):
        keys = set()
        for seed in seeds:
            name = seed["file"].replace("\\", "/")
            if seed["symbol"] == "*":
                if name not in self.trees:
                    raise ValueError("unresolved Python source file: " + name)
                # New files advertise all declarations, without sending their
                # bodies or module-level values through the seam channel.
                keys.update(k for k in self.nodes if k[0] == name)
            else:
                keys.add((name, seed["symbol"]))
        if not keys <= self.nodes.keys():
            raise ValueError("unresolved Python edit symbol: " + repr(sorted(keys - self.nodes.keys())))
        return keys

    def connected(self, seeds, rings):
        if type(rings) is not int or rings < 0:
            raise ValueError("rings must be a nonnegative integer")
        found = self.keys(seeds)
        for _ in range(rings):
            found |= {b for a in found for b in self.edges[a]}
        return found

    def span(self, key):
        node = self.nodes[key]
        return {"file": key[0], "symbol": key[1],
                "first": min([node.lineno] + [d.lineno for d in node.decorator_list]),
                "last": node.end_lineno}

    def slices(self, seeds, rings=1):
        spans = [self.span(k) for k in sorted(self.connected(seeds, rings))]
        # A class already grants its methods; overlapping advertised replacements
        # would give two incompatible baseline coordinate systems.
        return [s for s in spans if not any(
            p["file"] == s["file"] and p["first"] <= s["first"] and p["last"] >= s["last"] and p != s
            for p in spans)]

    def seams(self, seeds):
        changed = self.keys(seeds)
        return [{"file": k[0], "symbol": k[1], "signature": signature(self.nodes[k]),
                 "changed": k in changed,
                 "calls": [{f: c[f] for f in ("file", "caller", "callee", "line")}
                           for c in self.calls if (c["file"], c["caller"]) == k or
                           (c["target_file"], c["callee"]) == k] +
                          [c for c in self.unknown if (c["file"], c["caller"]) == k]}
                for k in sorted(self.connected(seeds, 1))]

    def records(self):
        return [{**self.span(k), "signature": signature(self.nodes[k]),
                 "module": module_name(k[0]) or k[0]} for k in sorted(self.nodes)]
