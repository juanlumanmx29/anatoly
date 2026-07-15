"""Detección de ciclos de dependencia (DEADLOCK).

`find_cycles`: DFS sobre el grafo dirigido de dependencias {nodo: set(deps)}. Devuelve
cada ciclo como lista de nodos terminando en el nodo inicial repetido ([A, B, A]),
deduplicado por rotación canónica.
"""

from __future__ import annotations


def find_cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {n: WHITE for n in graph}
    raw_cycles: list[list[str]] = []

    def dfs(node: str, stack: list[str]) -> None:
        color[node] = GRAY
        stack.append(node)
        for nxt in sorted(graph.get(node, ())):
            if nxt not in graph:
                continue
            if color[nxt] == GRAY:
                idx = stack.index(nxt)
                raw_cycles.append(stack[idx:] + [nxt])
            elif color[nxt] == WHITE:
                dfs(nxt, stack)
        stack.pop()
        color[node] = BLACK

    for n in sorted(graph):
        if color[n] == WHITE:
            dfs(n, [])

    seen = set()
    cycles: list[list[str]] = []
    for cyc in raw_cycles:
        nodes = cyc[:-1]
        min_i = nodes.index(min(nodes))
        canonical = tuple(nodes[min_i:] + nodes[:min_i])
        if canonical not in seen:
            seen.add(canonical)
            cycles.append(list(canonical) + [canonical[0]])
    return cycles
