def tree_rows(paths: list[str], open_folders: list[str]) -> list[list[str]]:
    if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
        raise ValueError("paths must be a list of strings")
    if not isinstance(open_folders, list) or not all(
        isinstance(path, str) for path in open_folders
    ):
        raise ValueError("open_folders must be a list of strings")

    root = ({}, [])
    seen = set()
    for path in paths:
        segments = path.split("/")
        if "\\" in path or ":" in path or any(
            segment in ("", ".", "..") for segment in segments
        ):
            raise ValueError("invalid file path")
        folded = path.casefold()
        if folded in seen:
            raise ValueError("duplicate file path")
        seen.add(folded)

        folders, files = root
        for segment in segments[:-1]:
            child = folders.get(segment)
            if child is None:
                child = ({}, [])
                folders[segment] = child
            folders, files = child
        files.append(segments[-1])

    def entries(directory):
        folders, files = directory
        remaining = len(folders) + len(files)
        for name in sorted(folders):
            remaining -= 1
            yield name, folders[name], remaining == 0
        for name in sorted(files):
            remaining -= 1
            yield name, None, remaining == 0

    opened = set(open_folders)
    rows = []
    stack = [(iter(entries(root)), "", "")]
    while stack:
        siblings, parent, prefix = stack[-1]
        entry = next(siblings, None)
        if entry is None:
            stack.pop()
            continue

        name, child, last = entry
        node = parent + name
        if child is None:
            rows.append([prefix + "+-- " + name, node])
        elif node in opened:
            rows.append([prefix + "+-- [-] " + name + "/", node])
            child_prefix = prefix + ("    " if last else "|   ")
            stack.append((iter(entries(child)), node + "/", child_prefix))
        else:
            rows.append([prefix + "+-- [+] " + name + "/", node])
    return rows


def format_dict(value: dict, width: int) -> list[str]:
    if not isinstance(value, dict):
        raise ValueError("value must be a dictionary")
    if not isinstance(width, int) or isinstance(width, bool) or width < 20:
        raise ValueError("width must be an integer of at least 20")

    lines = []
    indent_cap = width - 10

    def write(text, prefix, continuation):
        for part in text.split("\n"):
            start = 0
            while len(part) - start > width - len(prefix):
                end = start + width - len(prefix)
                space = part.rfind(" ", start, end + 1)
                if space > start:
                    end = space
                lines.append((prefix + part[start:end]).rstrip(" "))
                start = end
                while start < len(part) and part[start] == " ":
                    start += 1
                prefix = continuation
                if start == len(part):
                    break
            else:
                lines.append((prefix + part[start:]).rstrip(" "))
            prefix = continuation

    def scalar(item):
        if isinstance(item, str):
            return item
        if item is True:
            return "true"
        if item is False:
            return "false"
        if item is None:
            return "null"
        if isinstance(item, (int, float)):
            return str(item)
        if isinstance(item, dict):
            return "{}"
        if isinstance(item, list):
            return "[]"
        raise ValueError("unsupported value type")

    def frame(container, indent):
        if isinstance(container, dict):
            longest = 0
            for key in container:
                if not isinstance(key, str):
                    raise ValueError("dictionary keys must be strings")
                longest = max(longest, len(key))
            return container, iter(container.items()), indent, indent + longest + 2
        return container, enumerate(container), indent, None

    stack = [frame(value, 0)]
    active = {id(value)}
    while stack:
        container, items, indent, value_column = stack[-1]
        entry = next(items, None)
        if entry is None:
            active.remove(id(container))
            stack.pop()
            continue

        key, item = entry
        margin = " " * indent
        child_indent = min(indent + 2, indent_cap)
        nested = isinstance(item, (dict, list)) and bool(item)

        if nested:
            write("-" if value_column is None else key, margin, margin)
            if id(item) in active:
                raise ValueError("cyclic containers are not supported")
            stack.append(frame(item, child_indent))
            active.add(id(item))
        elif value_column is None:
            write(scalar(item), margin + "- ", " " * (indent + 2))
        elif value_column > indent_cap or "\n" in key:
            write(key, margin, margin)
            child_margin = " " * child_indent
            write(scalar(item), child_margin, child_margin)
        else:
            prefix = margin + key.ljust(value_column - indent)
            write(scalar(item), prefix, " " * value_column)

    return lines
