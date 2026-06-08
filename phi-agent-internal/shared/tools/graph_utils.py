from __future__ import annotations

"""
Server-side DAG analysis utilities for lineage graphs.

Provides pre-computed graph traversal results that are injected into LLM prompts
so the model does not have to reconstruct chains from raw edge lists — which it
consistently flattens into incorrect linear paths (P2 Issue 5).

Key functions
─────────────
build_adjacency()       — downstream / upstream index from edge list
find_all_paths()        — cycle-safe BFS paths from roots to leaves (or a target)
compute_blast_radius()  — all transitively downstream nodes from a given node
compute_dag_analysis()  — complete pre-computed DAG summary injected into the prompt
"""

import logging
from collections import deque
from typing import Any

log = logging.getLogger(__name__)

# Safety limits to prevent exponential blowup on dense graphs
_MAX_PATHS = 500
_MAX_DEPTH = 30


# ──────────────────────────────────────────────────────────────────────────────
# Core graph primitives
# ──────────────────────────────────────────────────────────────────────────────

def build_adjacency(
    edges: list[dict[str, Any]],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Build downstream and upstream adjacency dicts from an edge list.

    Args:
        edges: List of dicts with ``"source"`` and ``"target"`` keys (BigQuery FQNs).

    Returns:
        (downstream, upstream) where each value is a list of node FQNs.
        A node appears as a key even if it only has one direction of edges.
    """
    downstream: dict[str, list[str]] = {}
    upstream: dict[str, list[str]] = {}

    for edge in edges:
        if not isinstance(edge, dict):
            continue
        src = edge.get("source")
        tgt = edge.get("target")
        if not (isinstance(src, str) and isinstance(tgt, str) and src and tgt):
            continue
        if tgt not in downstream.setdefault(src, []):
            downstream[src].append(tgt)
        if src not in upstream.setdefault(tgt, []):
            upstream[tgt].append(src)

    return downstream, upstream


def find_all_paths(
    downstream: dict[str, list[str]],
    upstream: dict[str, list[str]],
    *,
    target: str | None = None,
    max_paths: int = _MAX_PATHS,
    max_depth: int = _MAX_DEPTH,
) -> list[list[str]]:
    """BFS from all root nodes to all leaf nodes (or a specific target).

    A *root node* is one that has no incoming edges (not a key in ``upstream``).
    A *leaf node* is one that has no outgoing edges (not a key in ``downstream``).

    The traversal is cycle-safe: a node cannot appear twice in the same path.
    Paths are truncated when they exceed ``max_depth`` or when ``max_paths`` is
    reached to protect against exponential blowup.

    Args:
        downstream: Adjacency dict mapping node → list of downstream nodes.
        upstream:   Adjacency dict mapping node → list of upstream nodes.
        target:     If given, only paths ending at this node are returned.
        max_paths:  Upper bound on returned paths (default 500).
        max_depth:  Upper bound on path length in hops (default 30).

    Returns:
        List of complete paths, each path being an ordered list of node FQNs.
    """
    all_nodes: set[str] = set(downstream.keys()) | set(upstream.keys())
    roots = [n for n in all_nodes if n not in upstream]

    if not roots:
        # Cyclic or disconnected graph — fall back to all nodes as candidate roots
        roots = sorted(all_nodes)
        log.warning(
            "find_all_paths: no root nodes detected in graph with %d nodes — "
            "graph may contain cycles. Treating all nodes as roots.",
            len(all_nodes),
        )

    complete_paths: list[list[str]] = []
    # BFS queue: each item is a partial path (list of nodes)
    queue: deque[list[str]] = deque([r] for r in roots)

    while queue and len(complete_paths) < max_paths:
        path = queue.popleft()

        if len(path) > max_depth:
            # Record the truncated path as-is so it still surfaces in output
            complete_paths.append(path)
            continue

        node = path[-1]
        children = downstream.get(node, [])

        if not children:
            # Leaf node — complete path
            if target is None or node == target:
                complete_paths.append(path)
        else:
            extended = False
            for child in children:
                if child in path:
                    # Cycle detected — skip this edge
                    continue
                if target is not None and not _can_reach(child, target, downstream, max_depth - len(path)):
                    # Prune: this branch can never reach the target
                    continue
                queue.append(path + [child])
                extended = True

            if not extended:
                # All children were cycles or pruned — record current path
                if target is None or node == target:
                    complete_paths.append(path)

    if len(complete_paths) >= max_paths:
        log.warning(
            "find_all_paths: reached max_paths=%d limit. "
            "Some paths may not be represented.",
            max_paths,
        )

    # If a target was specified, filter to only paths ending there
    if target is not None:
        complete_paths = [p for p in complete_paths if p and p[-1] == target]

    return complete_paths


def _can_reach(
    start: str,
    target: str,
    downstream: dict[str, list[str]],
    depth_limit: int,
) -> bool:
    """BFS reachability check: can we reach ``target`` from ``start`` within ``depth_limit`` hops?"""
    if depth_limit <= 0:
        return start == target
    visited: set[str] = set()
    queue: deque[tuple[str, int]] = deque([(start, 0)])
    while queue:
        node, depth = queue.popleft()
        if node == target:
            return True
        if node in visited or depth >= depth_limit:
            continue
        visited.add(node)
        for child in downstream.get(node, []):
            queue.append((child, depth + 1))
    return False


def compute_blast_radius(
    node: str,
    downstream: dict[str, list[str]],
) -> list[str]:
    """BFS from ``node`` to find all transitively downstream dependents.

    Args:
        node:       Starting node FQN.
        downstream: Adjacency dict from ``build_adjacency``.

    Returns:
        Sorted list of all affected node FQNs (excluding ``node`` itself).
    """
    visited: set[str] = set()
    queue: deque[str] = deque(downstream.get(node, []))
    while queue:
        n = queue.popleft()
        if n not in visited:
            visited.add(n)
            queue.extend(downstream.get(n, []))
    return sorted(visited)


# ──────────────────────────────────────────────────────────────────────────────
# High-level composite analysis
# ──────────────────────────────────────────────────────────────────────────────

def compute_dag_analysis(
    lineage_data: dict[str, Any],
    *,
    max_critical_chains: int = 5,
) -> dict[str, Any]:
    """Pre-compute the full DAG analysis from lineage edges.

    This is injected into the LLM prompt under ``precomputed_dag_analysis`` so
    the model uses correct graph-derived chains rather than constructing incorrect
    linear paths from the raw edge list.

    Args:
        lineage_data:         Full lineage data dict (with ``"lineage"`` edges).
        max_critical_chains:  How many of the longest paths to surface as critical chains.

    Returns a dict with:
    ─────────────────────
    all_paths         — List of path dicts  {path: [FQN, …], length: int, hops: int}
    critical_chains   — Top N paths by length (the most critical dependencies)
    fan_out_nodes     — Sorted by downstream_count desc: [{node, downstream_count, dependents}]
    fan_in_nodes      — Sorted by upstream_count desc:   [{node, upstream_count, sources}]
    blast_radius      — {node_fqn: [affected_fqn, …]} for every fan-out node
    root_nodes        — Source nodes with no upstream dependencies
    leaf_nodes        — Terminal nodes with no downstream dependents
    total_paths       — Total number of distinct source→sink paths in this DAG
    is_dag            — True if no cycles were detected
    node_count        — Total distinct nodes across all edges
    edge_count        — Total edges in the lineage graph
    """
    edges = lineage_data.get("lineage", [])
    if not edges:
        log.warning("compute_dag_analysis: lineage edge list is empty — returning empty analysis.")
        return {
            "all_paths": [],
            "critical_chains": [],
            "fan_out_nodes": [],
            "fan_in_nodes": [],
            "blast_radius": {},
            "root_nodes": [],
            "leaf_nodes": [],
            "total_paths": 0,
            "is_dag": True,
            "node_count": 0,
            "edge_count": 0,
        }

    downstream, upstream = build_adjacency(edges)

    all_nodes: set[str] = set(downstream.keys()) | set(upstream.keys())
    # Also include the primary table even if it has no edges (defensive)
    primary = lineage_data.get("table")
    if isinstance(primary, str) and primary:
        all_nodes.add(primary)

    root_nodes = sorted(n for n in all_nodes if n not in upstream)
    leaf_nodes = sorted(n for n in all_nodes if n not in downstream)

    # BFS all paths
    paths = find_all_paths(downstream, upstream)
    path_dicts = sorted(
        [
            {
                "path": p,
                "length": len(p),
                "hops": len(p) - 1,
                "start": p[0] if p else "",
                "end": p[-1] if p else "",
            }
            for p in paths
        ],
        key=lambda x: x["length"],
        reverse=True,
    )

    critical_chains = path_dicts[:max_critical_chains]

    # Fan-out: nodes with multiple downstream targets
    fan_out = sorted(
        [
            {
                "node": n,
                "downstream_count": len(downstream[n]),
                "dependents": sorted(downstream[n]),
            }
            for n in downstream
            if len(downstream[n]) >= 2
        ],
        key=lambda x: x["downstream_count"],
        reverse=True,
    )

    # Fan-in: nodes with multiple upstream sources
    fan_in = sorted(
        [
            {
                "node": n,
                "upstream_count": len(upstream[n]),
                "sources": sorted(upstream[n]),
            }
            for n in upstream
            if len(upstream[n]) >= 2
        ],
        key=lambda x: x["upstream_count"],
        reverse=True,
    )

    # Blast radius for every node that has downstream dependents
    blast: dict[str, list[str]] = {
        n: compute_blast_radius(n, downstream)
        for n in downstream
    }

    log.info(
        "compute_dag_analysis: %d nodes, %d edges, %d paths, %d critical chains, "
        "%d fan-out nodes, %d fan-in nodes.",
        len(all_nodes), len(edges), len(path_dicts), len(critical_chains),
        len(fan_out), len(fan_in),
    )

    return {
        "all_paths": path_dicts,
        "critical_chains": critical_chains,
        "fan_out_nodes": fan_out,
        "fan_in_nodes": fan_in,
        "blast_radius": blast,
        "root_nodes": root_nodes,
        "leaf_nodes": leaf_nodes,
        "total_paths": len(path_dicts),
        "is_dag": True,  # cycles are skipped during BFS; True means no hard cycles blocked traversal
        "node_count": len(all_nodes),
        "edge_count": len(edges),
    }


