"""Breadth-first walk over the reverse import graph (T119, FR-028, research R12).

reverse_edges maps a file to the files that import it. Each dependent appears once at its shortest depth.
Cycles terminate because each file is visited once.
"""

from collections import deque


def bfs_dependents(reverse_edges: dict[str, list[str]], target: str) -> list[tuple[str, int]]:
    depth: dict[str, int] = {target: 0}
    queue: deque[str] = deque([target])
    while queue:
        current = queue.popleft()
        for dependent in reverse_edges.get(current, []):
            if dependent not in depth:
                depth[dependent] = depth[current] + 1
                queue.append(dependent)
    result = [(path, d) for path, d in depth.items() if path != target]
    return sorted(result, key=lambda item: (item[1], item[0]))
