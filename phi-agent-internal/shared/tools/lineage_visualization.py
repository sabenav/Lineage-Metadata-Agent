from __future__ import annotations

"""Utilities for Streamlit lineage graph visualization.

The functions in this module are intentionally dependency-light: the graph is
laid out and rendered as SVG/HTML so the Streamlit app can visualize lineage
without issuing additional lineage API calls or requiring a heavy client-side
component.
"""

import base64
import html
import importlib
import math
import re
from collections import deque
from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from urllib.parse import quote

from shared.tools.graph_utils import build_adjacency, compute_dag_analysis

RISK_COLORS = {
    "selected": "#2563eb",
    "high": "#dc2626",
    "medium": "#f97316",
    "healthy": "#16a34a",
    "neutral": "#64748b",
}

SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


def canonicalize_node(node: str | None) -> str:
    """Normalize BigQuery node identifiers for lookup comparisons."""
    if not node:
        return ""
    value = str(node).strip()
    if value.startswith("bigquery:"):
        value = value[len("bigquery:") :]
    return value.strip("` ")


def display_name(node: str) -> str:
    """Return the table part of a BigQuery FQN for graph node labels."""
    clean = canonicalize_node(node)
    return clean.split(".")[-1] if clean else node


def dataset_name(node: str) -> str:
    parts = canonicalize_node(node).split(".")
    return parts[-2] if len(parts) >= 2 else ""


def project_name(node: str) -> str:
    parts = canonicalize_node(node).split(".")
    return parts[0] if len(parts) >= 3 else ""


def build_visualization_payload(lineage_data: dict[str, Any], analysis: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a reusable visualization payload from already-fetched workflow data."""
    analysis = analysis or {}
    edges = [
        {"source": edge.get("source"), "target": edge.get("target")}
        for edge in lineage_data.get("lineage", [])
        if isinstance(edge, dict) and edge.get("source") and edge.get("target")
    ]
    nodes = sorted({n for edge in edges for n in (edge["source"], edge["target"])})
    selected = lineage_data.get("table") or (nodes[0] if nodes else "")
    if selected and selected not in nodes:
        nodes.append(selected)
        nodes.sort()

    return {
        "table": selected,
        "lineage": edges,
        "metadata": lineage_data.get("metadata", {}),
        "columns": lineage_data.get("columns", []),
        "lineage_tables_metadata": lineage_data.get("lineage_tables_metadata", {}),
        "analysis": analysis,
        "dag_analysis": compute_dag_analysis({"lineage": edges, "table": selected}) if edges else {},
        "nodes": nodes,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def _node_metadata(payload: dict[str, Any], node: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    canonical = canonicalize_node(node)
    ltm = payload.get("lineage_tables_metadata", {}) or {}
    candidates = [node, canonical, f"bigquery:{canonical}"]
    for key in candidates + list(ltm.keys()):
        if canonicalize_node(key) == canonical and isinstance(ltm.get(key), dict):
            entry = ltm[key]
            return entry.get("metadata", {}) or {}, entry.get("columns", []) or []

    selected = payload.get("table") or ""
    if canonicalize_node(selected) == canonical:
        return payload.get("metadata", {}) or {}, payload.get("columns", []) or []
    return {}, []


def collect_risk_overlay(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Collect risk, fan-in/fan-out, critical-chain, and stale-node annotations."""
    overlay: dict[str, dict[str, Any]] = {}

    def item(node: str) -> dict[str, Any]:
        key = canonicalize_node(node)
        return overlay.setdefault(key, {"severity": "", "reasons": [], "risk_ids": [], "critical_path": False})

    analysis = payload.get("analysis", {}) or {}
    for risk in analysis.get("risk_assessment", []) or []:
        if not isinstance(risk, dict):
            continue
        sev = str(risk.get("severity", "")).upper()
        affected = risk.get("affected_nodes") or risk.get("nodes") or []
        if isinstance(affected, str):
            affected = [affected]
        for node in affected:
            if not node:
                continue
            obj = item(str(node))
            if SEVERITY_RANK.get(sev, 0) > SEVERITY_RANK.get(obj.get("severity", ""), 0):
                obj["severity"] = sev
            rid = risk.get("risk_id") or risk.get("id") or "Risk"
            obj["risk_ids"].append(str(rid))
            obj["reasons"].append(f"{rid}: {risk.get('risk_type', 'Risk')} — {risk.get('rationale', '')}".strip())

    dep = analysis.get("dependency_analysis", {}) or {}
    for chain in dep.get("critical_chains", []) or []:
        nodes = chain.get("nodes") if isinstance(chain, dict) else []
        for node in nodes or []:
            obj = item(str(node))
            obj["critical_path"] = True
            obj["reasons"].append(f"Critical chain: {chain.get('chain_id', 'dependency path')}")

    dag = payload.get("dag_analysis", {}) or {}
    for chain in dag.get("critical_chains", [])[:3]:
        for node in chain.get("path", []) or []:
            obj = item(str(node))
            obj["critical_path"] = True
            obj["reasons"].append(f"Longest dependency chain ({chain.get('hops', 0)} hops)")

    for entry in (dep.get("highest_fanout_nodes", []) or []) + (dag.get("fan_out_nodes", []) or []):
        node = entry.get("node") if isinstance(entry, dict) else None
        if node:
            item(str(node))["reasons"].append(f"High fan-out: {entry.get('downstream_count', 0)} downstream tables")
    for entry in (dep.get("highest_fanin_nodes", []) or []) + (dag.get("fan_in_nodes", []) or []):
        node = entry.get("node") if isinstance(entry, dict) else None
        if node:
            item(str(node))["reasons"].append(f"High fan-in: {entry.get('upstream_count', 0)} upstream tables")

    # Stale heuristic from metadata descriptions/timestamps when generated analysis did not flag it explicitly.
    now = datetime.now(timezone.utc)
    for node in payload.get("nodes", []) or []:
        metadata, _ = _node_metadata(payload, node)
        modified = metadata.get("modified") or metadata.get("last_modified") or metadata.get("last_modified_time")
        if modified:
            parsed = _parse_datetime(str(modified))
            if parsed and (now - parsed).days >= 7:
                obj = item(node)
                obj["severity"] = obj.get("severity") or "MEDIUM"
                obj["reasons"].append(f"Stale metadata: last modified {modified}")

    return overlay


def _parse_datetime(value: str) -> datetime | None:
    try:
        normalized = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def filter_graph(
    payload: dict[str, Any],
    *,
    focus_node: str,
    hop_depth: int | None,
    direction: str,
    search: str = "",
    risky_only: bool = False,
    collapsed: set[str] | None = None,
) -> dict[str, Any]:
    """Return nodes/edges matching direction, hop depth, search, risk, and collapse controls."""
    edges = payload.get("lineage", []) or []
    downstream, upstream = build_adjacency(edges)
    focus = focus_node or payload.get("table") or ""
    collapsed = collapsed or set()

    included = {focus} if focus else set()
    if direction in ("Upstream only", "Full lineage"):
        included |= _walk(focus, upstream, hop_depth, collapsed)
    if direction in ("Downstream only", "Full lineage"):
        included |= _walk(focus, downstream, hop_depth, collapsed)

    if not included:
        included = set(payload.get("nodes", []) or [])

    if search:
        query = search.lower().strip()
        matching = {n for n in payload.get("nodes", []) or [] if query in n.lower() or query in dataset_name(n).lower()}
        keep = set(matching)
        for node in matching:
            keep |= _walk(node, upstream, 1, set()) | _walk(node, downstream, 1, set())
        included &= keep if keep else set()

    overlay = collect_risk_overlay(payload)
    if risky_only:
        included = {n for n in included if canonicalize_node(n) in overlay}
        if focus and canonicalize_node(focus) in overlay:
            included.add(focus)

    visible_edges = [e for e in edges if e.get("source") in included and e.get("target") in included]
    return {"nodes": sorted(included), "edges": visible_edges, "overlay": overlay}


def _walk(start: str, adjacency: dict[str, list[str]], hop_depth: int | None, collapsed: set[str]) -> set[str]:
    if not start:
        return set()
    limit = math.inf if hop_depth is None else max(0, hop_depth)
    found: set[str] = set()
    queue: deque[tuple[str, int]] = deque([(start, 0)])
    while queue:
        node, depth = queue.popleft()
        if depth >= limit or node in collapsed:
            continue
        for child in adjacency.get(node, []):
            if child not in found:
                found.add(child)
                queue.append((child, depth + 1))
    return found


def node_detail(payload: dict[str, Any], node: str) -> dict[str, Any]:
    metadata, columns = _node_metadata(payload, node)
    edges = payload.get("lineage", []) or []
    downstream, upstream = build_adjacency(edges)
    overlay = collect_risk_overlay(payload).get(canonicalize_node(node), {})
    return {
        "node": node,
        "table_name": metadata.get("table_name") or display_name(node),
        "dataset": metadata.get("dataset") or dataset_name(node),
        "project": metadata.get("project") or project_name(node),
        "description": metadata.get("description") or "—",
        "row_count": metadata.get("num_rows") or metadata.get("row_count") or metadata.get("rows") or "—",
        "last_modified": metadata.get("modified") or metadata.get("last_modified") or metadata.get("last_modified_time") or "—",
        "schema": columns,
        "risk": overlay,
        "upstream_count": len(upstream.get(node, [])),
        "downstream_count": len(downstream.get(node, [])),
        "upstream": upstream.get(node, []),
        "downstream": downstream.get(node, []),
    }


def render_graph_html(payload: dict[str, Any], graph: dict[str, Any], *, focus_node: str, height: int = 620) -> str:
    svg = render_graph_svg(payload, graph, focus_node=focus_node, width=1200, height=height)
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"""
    <div style="border:1px solid #e2e8f0;border-radius:12px;overflow:hidden;background:#f8fafc;">
      <div style="padding:8px 12px;font:12px Inter,Arial;color:#64748b;background:white;border-bottom:1px solid #e2e8f0;">
        Click a node to focus it. Scroll to zoom using the browser; exports preserve labels and colors.
      </div>
      <div style="overflow:auto;height:{height}px;">
        <img alt="Lineage graph" src="data:image/svg+xml;base64,{encoded}" style="min-width:1200px;width:100%;height:auto;display:block;" />
      </div>
    </div>
    """


def render_graph_svg(payload: dict[str, Any], graph: dict[str, Any], *, focus_node: str, width: int = 1200, height: int = 700) -> str:
    nodes = graph.get("nodes", []) or []
    edges = graph.get("edges", []) or []
    overlay = graph.get("overlay", {}) or {}
    positions = _layout(nodes, edges, focus_node, width, height)
    node_set = set(nodes)

    edge_svg = []
    for edge in edges:
        source, target = edge.get("source"), edge.get("target")
        if source not in node_set or target not in node_set:
            continue
        x1, y1 = positions[source]
        x2, y2 = positions[target]
        edge_svg.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#94a3b8" stroke-width="2" marker-end="url(#arrow)" opacity="0.8" />'
        )

    node_svg = []
    for node in nodes:
        x, y = positions[node]
        risk = overlay.get(canonicalize_node(node), {})
        color = _node_color(node, focus_node, risk)
        label = html.escape(display_name(node))
        ds = html.escape(dataset_name(node))
        title = html.escape("\n".join([node] + risk.get("reasons", [])[:4]))
        radius = 34 if node == focus_node else 28
        stroke = "#0f172a" if risk.get("critical_path") else "#ffffff"
        href = f"?lineage_node={quote(node)}"
        node_svg.append(
            f'<a href="{href}" target="_top"><g role="button" style="cursor:pointer">'
            f'<title>{title}</title>'
            f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}" stroke="{stroke}" stroke-width="3" />'
            f'<text x="{x}" y="{y + radius + 18}" text-anchor="middle" font-family="Inter,Arial" font-size="13" font-weight="700" fill="#0f172a">{label}</text>'
            f'<text x="{x}" y="{y + radius + 34}" text-anchor="middle" font-family="Inter,Arial" font-size="11" fill="#64748b">{ds}</text>'
            f'</g></a>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
    <defs>
      <marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth">
        <path d="M0,0 L0,6 L9,3 z" fill="#64748b" />
      </marker>
      <filter id="shadow" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0f172a" flood-opacity="0.16"/></filter>
    </defs>
    <rect width="100%" height="100%" fill="#f8fafc" />
    <g>{''.join(edge_svg)}</g>
    <g filter="url(#shadow)">{''.join(node_svg)}</g>
    </svg>'''


def _layout(nodes: list[str], edges: list[dict[str, Any]], focus_node: str, width: int, height: int) -> dict[str, tuple[int, int]]:
    if not nodes:
        return {}
    downstream, upstream = build_adjacency(edges)
    depths: dict[str, int] = {focus_node: 0} if focus_node in nodes else {nodes[0]: 0}
    queue = deque(depths.keys())
    while queue:
        node = queue.popleft()
        for parent in upstream.get(node, []):
            if parent in nodes and parent not in depths:
                depths[parent] = depths[node] - 1
                queue.append(parent)
        for child in downstream.get(node, []):
            if child in nodes and child not in depths:
                depths[child] = depths[node] + 1
                queue.append(child)
    for node in nodes:
        depths.setdefault(node, 0)

    ordered_depths = sorted(set(depths.values()))
    x_slots = {depth: i for i, depth in enumerate(ordered_depths)}
    col_count = max(1, len(ordered_depths))
    by_depth: dict[int, list[str]] = {depth: [] for depth in ordered_depths}
    for node in nodes:
        by_depth[depths[node]].append(node)

    positions: dict[str, tuple[int, int]] = {}
    for depth, group in by_depth.items():
        group.sort(key=display_name)
        x = int((x_slots[depth] + 1) * width / (col_count + 1))
        for idx, node in enumerate(group):
            y = int((idx + 1) * height / (len(group) + 1))
            positions[node] = (x, y)
    return positions


def _node_color(node: str, focus_node: str, risk: dict[str, Any]) -> str:
    if node == focus_node:
        return RISK_COLORS["selected"]
    severity = str(risk.get("severity", "")).upper()
    if severity in {"HIGH", "CRITICAL"}:
        return RISK_COLORS["high"]
    if severity == "MEDIUM" or risk.get("critical_path") or risk.get("reasons"):
        return RISK_COLORS["medium"]
    return RISK_COLORS["healthy"]


def svg_to_png(svg: str) -> bytes:
    """Convert SVG to PNG when cairosvg is installed; otherwise return SVG bytes."""
    cairosvg_spec = importlib.util.find_spec("cairosvg")
    if cairosvg_spec:
        cairosvg = importlib.import_module("cairosvg")
        return cairosvg.svg2png(bytestring=svg.encode("utf-8"))
    return svg.encode("utf-8")


def svg_to_pdf(svg: str) -> bytes:
    """Convert SVG to a simple PDF preserving the diagram as an embedded image/text fallback."""
    cairosvg_spec = importlib.util.find_spec("cairosvg")
    if cairosvg_spec:
        cairosvg = importlib.import_module("cairosvg")
        return cairosvg.svg2pdf(bytestring=svg.encode("utf-8"))

    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=landscape(letter))
    text = c.beginText(36, 560)
    text.setFont("Helvetica", 10)
    text.textLine("Lineage Visualization export")
    clean = re.sub(r"<[^>]+>", " ", svg)
    clean = html.unescape(re.sub(r"\s+", " ", clean))
    for line in [clean[i : i + 110] for i in range(0, min(len(clean), 4000), 110)]:
        text.textLine(line)
    c.drawText(text)
    c.showPage()
    c.save()
    return buffer.getvalue()


