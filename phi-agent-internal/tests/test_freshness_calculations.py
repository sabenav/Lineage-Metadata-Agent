"""
Tests for P2 Issue 6: freshness / staleness pre-computation.

Root cause: the LLM prompt requested freshness analysis but only provided raw
ISO timestamps. The LLM has no reliable access to the current time, so it either
skipped freshness analysis or generated hallucinated relative values.

Fix: freshness_calculator.compute_freshness_metrics() is called server-side with
run_start_utc and the results are injected into the prompt as precomputed_freshness.
"""

import sys
import os
import unittest
from copy import deepcopy
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.tools.freshness_calculator import (
    compute_freshness_metrics,
    parse_timestamp,
    _layer_threshold,
)
from tests.fixtures import LINEAGE_DATA, RUN_START_UTC


class TestParseTimestamp(unittest.TestCase):
    """parse_timestamp() handles all BigQuery timestamp formats."""

    def test_space_separated_with_microseconds(self):
        ts = parse_timestamp("2026-05-07 12:06:57.452000+00:00")
        self.assertIsNotNone(ts)
        self.assertEqual(ts.year, 2026)
        self.assertEqual(ts.month, 5)
        self.assertEqual(ts.day, 7)

    def test_space_separated_without_microseconds(self):
        ts = parse_timestamp("2026-05-14 00:05:00+00:00")
        self.assertIsNotNone(ts)
        self.assertEqual(ts.hour, 0)
        self.assertEqual(ts.minute, 5)

    def test_iso_with_t_separator(self):
        ts = parse_timestamp("2026-05-14T06:22:44+00:00")
        self.assertIsNotNone(ts)

    def test_iso_with_z_suffix(self):
        ts = parse_timestamp("2026-05-14T06:22:44Z")
        self.assertIsNotNone(ts)

    def test_none_input(self):
        self.assertIsNone(parse_timestamp(None))

    def test_empty_string(self):
        self.assertIsNone(parse_timestamp(""))

    def test_invalid_string(self):
        self.assertIsNone(parse_timestamp("not-a-date"))


class TestLayerThreshold(unittest.TestCase):
    """_layer_threshold() returns correct SLA per dataset layer."""

    def test_landing_layer_threshold(self):
        self.assertEqual(_layer_threshold("project.landing_layer.table"), 25.0)

    def test_trusted_layer_threshold(self):
        self.assertEqual(_layer_threshold("project.trusted_layer.table"), 26.0)

    def test_analytics_layer_threshold(self):
        self.assertEqual(_layer_threshold("project.analytics_layer.table"), 48.0)

    def test_unknown_layer_uses_default(self):
        self.assertEqual(_layer_threshold("project.unknown_layer.table"), 48.0)


class TestComputeFreshnessMetrics(unittest.TestCase):
    """compute_freshness_metrics() produces correct staleness analysis."""

    def setUp(self):
        self.result = compute_freshness_metrics(deepcopy(LINEAGE_DATA), RUN_START_UTC)

    # ── Structure ─────────────────────────────────────────────────────────────

    def test_required_top_level_keys(self):
        required = {
            "computed_at", "reference_time", "tables",
            "stale_tables", "fresh_tables", "freshest_table",
            "stalest_table", "stale_count", "total_count",
        }
        for key in required:
            self.assertIn(key, self.result, f"Missing key: {key}")

    def test_all_nine_tables_computed(self):
        self.assertEqual(self.result["total_count"], 9)

    def test_each_table_entry_has_required_fields(self):
        for table_key, entry in self.result["tables"].items():
            with self.subTest(table=table_key):
                self.assertIn("staleness_label", entry)
                self.assertIn("freshness_grade", entry)
                self.assertIn("stale_threshold_hours", entry)
                self.assertIn("is_stale", entry)

    # ── Staleness detection ───────────────────────────────────────────────────

    def test_claims_summary_is_stale(self):
        """
        claims_summary was last modified on 2026-05-11 09:49:52.
        Run started on 2026-05-14 06:22:44.
        Delta ≈ 68.5 hours > 48h threshold for analytics_layer → stale.
        """
        key = "anz-cloud-migration.analytics_layer.claims_summary"
        entry = self.result["tables"][key]
        self.assertTrue(entry["is_stale"])
        self.assertEqual(entry["staleness_label"], "stale")

    def test_claims_summary_hours_since_update_is_positive(self):
        key = "anz-cloud-migration.analytics_layer.claims_summary"
        entry = self.result["tables"][key]
        self.assertIsNotNone(entry["hours_since_update"])
        self.assertGreater(entry["hours_since_update"], 0)

    def test_trusted_tables_are_fresh(self):
        """
        Trusted tables were modified on 2026-05-14 ~00:03–00:08,
        run started 06:22 same day → ~6 hours ago → within 26h threshold → fresh.
        """
        fresh_tables = [
            "anz-cloud-migration.trusted_layer.claims_trusted",
            "anz-cloud-migration.trusted_layer.policies_trusted",
            "anz-cloud-migration.trusted_layer.policyholders_trusted",
        ]
        for key in fresh_tables:
            with self.subTest(table=key):
                entry = self.result["tables"][key]
                self.assertFalse(entry["is_stale"], f"{key} should be fresh")
                self.assertEqual(entry["staleness_label"], "fresh")

    def test_stale_tables_list_includes_analytics_tables(self):
        """Analytics tables (modified 2026-05-11) are stale at run time 2026-05-14."""
        stale = self.result["stale_tables"]
        self.assertIn("anz-cloud-migration.analytics_layer.claims_summary", stale)

    def test_stale_count_is_positive(self):
        self.assertGreater(self.result["stale_count"], 0)

    def test_freshest_and_stalest_populated(self):
        self.assertIsNotNone(self.result["freshest_table"])
        self.assertIsNotNone(self.result["stalest_table"])

    def test_freshest_is_trusted_layer_table(self):
        """Trusted tables were updated most recently (hours before run)."""
        freshest = self.result["freshest_table"]
        self.assertIn("trusted_layer", freshest)

    def test_stalest_is_analytics_layer_table(self):
        """Analytics tables were updated 3+ days before the run."""
        stalest = self.result["stalest_table"]
        self.assertIn("analytics_layer", stalest)

    # ── Layer-specific thresholds ─────────────────────────────────────────────

    def test_landing_layer_uses_25h_threshold(self):
        key = "anz-cloud-migration.landing_layer.claims_raw"
        entry = self.result["tables"][key]
        self.assertEqual(entry["stale_threshold_hours"], 25.0)

    def test_analytics_layer_uses_48h_threshold(self):
        key = "anz-cloud-migration.analytics_layer.claims_summary"
        entry = self.result["tables"][key]
        self.assertEqual(entry["stale_threshold_hours"], 48.0)

    # ── Reference time ────────────────────────────────────────────────────────

    def test_reference_time_matches_run_start(self):
        ref = self.result["reference_time"]
        # Allow either format
        self.assertTrue(
            ref.startswith("2026-05-14"),
            f"reference_time should be 2026-05-14..., got {ref!r}",
        )

    def test_explicit_reference_time_datetime_object(self):
        ref_dt = datetime(2026, 5, 14, 6, 22, 44, tzinfo=timezone.utc)
        result = compute_freshness_metrics(deepcopy(LINEAGE_DATA), ref_dt)
        self.assertEqual(result["total_count"], 9)

    # ── Error entries ─────────────────────────────────────────────────────────

    def test_error_entry_produces_unknown_label(self):
        data = deepcopy(LINEAGE_DATA)
        data["lineage_tables_metadata"]["anz-cloud-migration.failing_layer.bad_table"] = {
            "error": "BigQuery fetch failed: permission denied"
        }
        result = compute_freshness_metrics(data, RUN_START_UTC)
        entry = result["tables"]["anz-cloud-migration.failing_layer.bad_table"]
        self.assertEqual(entry["staleness_label"], "unknown")
        self.assertIsNone(entry["is_stale"])
        self.assertIn("error", entry)

    def test_empty_ltm_returns_empty_result(self):
        data = {"lineage": [], "lineage_tables_metadata": {}}
        result = compute_freshness_metrics(data, RUN_START_UTC)
        self.assertEqual(result["total_count"], 0)
        self.assertEqual(result["stale_tables"], [])


if __name__ == "__main__":
    unittest.main()


