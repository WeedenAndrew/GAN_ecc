from heapq import heapify as _heapify, heappop as _heappop, heappush as _heappush


def _file_graph(files, edges):
    if not isinstance(files, list):
        raise ValueError("files must be a list")
    if not isinstance(edges, list):
        raise ValueError("edges must be a list")

    outgoing = {}
    incoming = {}
    folded_paths = set()
    for path in files:
        if not isinstance(path, str):
            raise ValueError("file paths must be strings")
        if "\\" in path or ":" in path or any(
            segment in ("", ".", "..") for segment in path.split("/")
        ):
            raise ValueError("invalid file path")
        folded = path.casefold()
        if folded in folded_paths:
            raise ValueError("duplicate file path ignoring case")
        folded_paths.add(folded)
        outgoing[path] = set()
        incoming[path] = set()

    for edge in edges:
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            raise ValueError("each edge must be a list or tuple of two paths")
        source, target = edge
        if not isinstance(source, str) or not isinstance(target, str):
            raise ValueError("edge endpoints must be strings")
        if source not in outgoing or target not in outgoing:
            raise ValueError("edge endpoint is not in files")
        outgoing[source].add(target)
        incoming[target].add(source)

    return outgoing, incoming


def _strongly_connected_groups(outgoing, incoming):
    # Iterative Kosaraju: record finish order, then traverse reversed edges.
    seen = set()
    finished = []
    for start in outgoing:
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, iter(outgoing[start]))]
        while stack:
            path, neighbors = stack[-1]
            neighbor = next(neighbors, None)
            if neighbor is None:
                finished.append(path)
                stack.pop()
            elif neighbor not in seen:
                seen.add(neighbor)
                stack.append((neighbor, iter(outgoing[neighbor])))

    groups = []
    group_of = {}
    for start in reversed(finished):
        if start in group_of:
            continue
        group_id = len(groups)
        group_of[start] = group_id
        members = []
        pending = [start]
        while pending:
            path = pending.pop()
            members.append(path)
            for neighbor in incoming[path]:
                if neighbor not in group_of:
                    group_of[neighbor] = group_id
                    pending.append(neighbor)
        members.sort()
        groups.append(members)

    return groups, group_of


def _ordered_graph(files, edges):
    outgoing, incoming = _file_graph(files, edges)
    groups, group_of = _strongly_connected_groups(outgoing, incoming)

    dependencies = [set() for _ in groups]
    dependents = [set() for _ in groups]
    for source, targets in outgoing.items():
        source_group = group_of[source]
        for target in targets:
            target_group = group_of[target]
            if source_group != target_group:
                dependencies[source_group].add(target_group)
                dependents[target_group].add(source_group)

    remaining = [len(targets) for targets in dependencies]
    ready = [
        (group[0], group_id)
        for group_id, group in enumerate(groups)
        if remaining[group_id] == 0
    ]
    _heapify(ready)
    order = []
    while ready:
        _, group_id = _heappop(ready)
        order.append(group_id)
        for dependent in dependents[group_id]:
            remaining[dependent] -= 1
            if remaining[dependent] == 0:
                _heappush(ready, (groups[dependent][0], dependent))

    return groups, order, dependencies, dependents


def dependency_order(files: list[str], edges: list[list[str]]) -> list[list[str]]:
    groups, order, _, _ = _ordered_graph(files, edges)
    return [groups[group_id] for group_id in order]


def folder_views(files: list[str], edges: list[list[str]]) -> dict:
    groups, order, dependencies, dependents = _ordered_graph(files, edges)
    component_of = [-1] * len(groups)
    components = []
    folders = {}

    for index, group_id in enumerate(order):
        component = component_of[group_id]
        if component == -1:
            component = len(components)
            components.append([])
            component_of[group_id] = component
            pending = [group_id]
            while pending:
                current = pending.pop()
                for neighbors in (dependencies[current], dependents[current]):
                    for neighbor in neighbors:
                        if component_of[neighbor] == -1:
                            component_of[neighbor] = component
                            pending.append(neighbor)

        components[component].append(index)
        for path in groups[group_id]:
            folder = path.rpartition("/")[0]
            folders.setdefault(folder, {})[path] = component

    return {
        "groups": [groups[group_id] for group_id in order],
        "components": components,
        "folders": folders,
    }
