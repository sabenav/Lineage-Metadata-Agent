"""
Tests for P2 Issue 5: graph traversal and DAG chain construction.

Root cause: the LLM was constructing dependency chains from the raw edge list,
which caused branching DAGs to be flattened into incorrect linear paths.

Fix: graph_utils.py provides server-side BFS traversal. The correct DAG for the
fixture has 3 branches (one per raw/trusted layer pair) all converging on
claims_summary, then claims_summary fanning out to 2 dashboards.
"""

import sys
import os
import unittest
from copy import deepcopy

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.tools.graph_utils import (
    build_adjacency,
    find_all_paths,
    compute_blast_radius,
    compute_dag_analysis,
)
from tests.fixtures import LINEAGE_DATA, LINEAGE_EDGES


class TestBuildAdjacency(unittest.TestCase):

    def setUp(self):
        self.downstream, self.upstream = build_adjacency(LINEAGE_EDGES)

    def test_downstream_keys_are_source_nodes(self):
        sources = {e["source"] for e in LINEAGE_EDGES}
        self.assertEqual(set(self.downstream.keys()), sources)

    def test_upstream_keys_are_target_nodes(self):
        targets = {e["target"] for e in LINEAGE_EDGES}
        self.assertEqual(set(self.upstream.keys()), targets)

    def test_claims_trusted_downstream_is_claims_summary(self):
        claims_trusted = "bigquery:anz-cloud-migration.trusted_layer.claims_trusted"
        claims_summary = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        self.assertIn(claims_summary, self.downstream[claims_trusted])

    def test_claims_summary_has_three_upstream_sources(self):
        claims_summary = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        self.assertEqual(len(self.upstream[claims_summary]), 3)

    def test_claims_summary_fans_out_to_two_dashboards(self):
        claims_summary = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        self.assertEqual(len(self.downstream[claims_summary]), 2)

    def test_empty_edges_returns_empty_adjacency(self):
        ds, us = build_adjacency([])
        self.assertEqual(ds, {})
        self.assertEqual(us, {})

    def test_invalid_edge_entries_skipped(self):
        edges = [{"source": "a", "target": "b"}, "not_a_dict", {"source": "", "target": "c"}]
        ds, us = build_adjacency(edges)
        self.assertIn("b", ds.get("a", []))
        self.assertNotIn("c", us)

    def test_no_duplicate_children(self):
        """Each child appears at most once in a downstream list."""
        edges = [
            {"source": "A", "target": "B"},
            {"source": "A", "target": "B"},  # duplicate
        ]
        ds, _ = build_adjacency(edges)
        self.assertEqual(ds["A"].count("B"), 1)


class TestFindAllPaths(unittest.TestCase):

    def setUp(self):
        self.downstream, self.upstream = build_adjacency(LINEAGE_EDGES)

    def test_find_all_paths_returns_list(self):
        paths = find_all_paths(self.downstream, self.upstream)
        self.assertIsInstance(paths, list)

    def test_there_are_exactly_six_paths(self):
        """
        DAG structure:
        3 raw nodes  →  3 trusted nodes  →  claims_summary  →  2 dashboards
        Each raw node has exactly one path to each dashboard (via its trusted sibling
        and then claims_summary). 3 raw × 2 dashboards = 6 paths.
        """
        paths = find_all_paths(self.downstream, self.upstream)
        self.assertEqual(len(paths), 6)

    def test_all_paths_end_at_dashboard_nodes(self):
        paths = find_all_paths(self.downstream, self.upstream)
        leaf_suffix = ("policy_performance_dashboard", "customer_risk_dashboard")
        for path in paths:
            self.assertTrue(
                any(path[-1].endswith(s) for s in leaf_suffix),
                f"Path does not end at a dashboard: {path[-1]}",
            )

    def test_paths_to_target_claims_summary(self):
        target = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        paths = find_all_paths(self.downstream, self.upstream, target=target)
        # 3 paths: one per raw→trusted→summary branch
        self.assertEqual(len(paths), 3)
        for path in paths:
            self.assertEqual(path[-1], target)

    def test_paths_are_cycle_free(self):
        paths = find_all_paths(self.downstream, self.upstream)
        for path in paths:
            self.assertEqual(len(path), len(set(path)), f"Cycle detected in path: {path}")

    def test_empty_graph(self):
        paths = find_all_paths({}, {})
        self.assertEqual(paths, [])

    def test_single_edge_graph(self):
        ds = {"A": ["B"]}
        us = {"B": ["A"]}
        paths = find_all_paths(ds, us)
        self.assertEqual(paths, [["A", "B"]])


class TestComputeBlastRadius(unittest.TestCase):

    def setUp(self):
        self.downstream, _ = build_adjacency(LINEAGE_EDGES)

    def test_blast_radius_claims_raw(self):
        """claims_raw affects 4 downstream nodes."""
        node = "bigquery:anz-cloud-migration.landing_layer.claims_raw"
        affected = compute_blast_radius(node, self.downstream)
        # trusted, summary, policy_dashboard, customer_dashboard
        self.assertEqual(len(affected), 4)

    def test_blast_radius_claims_summary(self):
        """claims_summary affects only its 2 direct children."""
        node = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        affected = compute_blast_radius(node, self.downstream)
        self.assertEqual(len(affected), 2)

    def test_blast_radius_leaf_node_is_empty(self):
        """Leaf nodes (dashboards) have no downstream dependents."""
        node = "bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard"
        affected = compute_blast_radius(node, self.downstream)
        self.assertEqual(affected, [])

    def test_blast_radius_returns_sorted_list(self):
        node = "bigquery:anz-cloud-migration.landing_layer.claims_raw"
        affected = compute_blast_radius(node, self.downstream)
        self.assertEqual(affected, sorted(affected))


class TestComputeDagAnalysis(unittest.TestCase):

    def setUp(self):
        self.result = compute_dag_analysis(deepcopy(LINEAGE_DATA))

    def test_required_keys_present(self):
        required = {
            "all_paths", "critical_chains", "fan_out_nodes", "fan_in_nodes",
            "blast_radius", "root_nodes", "leaf_nodes", "total_paths",
            "is_dag", "node_count", "edge_count",
        }
        for key in required:
            self.assertIn(key, self.result, f"Missing key: {key}")

    def test_node_count(self):
        self.assertEqual(self.result["node_count"], 9)

    def test_edge_count(self):
        self.assertEqual(self.result["edge_count"], 8)

    def test_total_paths(self):
        self.assertEqual(self.result["total_paths"], 6)

    def test_root_nodes_are_raw_layer_tables(self):
        roots = self.result["root_nodes"]
        self.assertEqual(len(roots), 3)
        for r in roots:
            self.assertIn("landing_layer", r, f"Expected landing_layer in root: {r}")

    def test_leaf_nodes_are_dashboards(self):
        leaves = self.result["leaf_nodes"]
        self.assertEqual(len(leaves), 2)
        for leaf in leaves:
            self.assertIn("analytics_layer", leaf)

    def test_claims_summary_is_fan_in_node(self):
        fan_in_nodes = [n["node"] for n in self.result["fan_in_nodes"]]
        claims_summary = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        self.assertIn(claims_summary, fan_in_nodes)

    def test_claims_summary_fan_in_count(self):
        claims_summary = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        entry = next(
            n for n in self.result["fan_in_nodes"]
            if n["node"] == claims_summary
        )
        self.assertEqual(entry["upstream_count"], 3)

    def test_claims_summary_is_fan_out_node(self):
        fan_out_nodes = [n["node"] for n in self.result["fan_out_nodes"]]
        claims_summary = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        self.assertIn(claims_summary, fan_out_nodes)

    def test_claims_summary_fan_out_count(self):
        claims_summary = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
        entry = next(
            n for n in self.result["fan_out_nodes"]
            if n["node"] == claims_summary
        )
        self.assertEqual(entry["downstream_count"], 2)

    def test_blast_radius_populated(self):
        self.assertGreater(len(self.result["blast_radius"]), 0)

    def test_blast_radius_claims_raw(self):
        node = "bigquery:anz-cloud-migration.landing_layer.claims_raw"
        self.assertIn(node, self.result["blast_radius"])
        self.assertEqual(len(self.result["blast_radius"][node]), 4)

    def test_empty_lineage_does_not_raise(self):
        empty_data = {"table": "bigquery:a.b.c", "lineage": []}
        result = compute_dag_analysis(empty_data)
        self.assertEqual(result["total_paths"], 0)
        self.assertEqual(result["node_count"], 0)


if __name__ == "__main__":
    unittest.main()


