"""
Tests for P1 Issue 2: hallucinated "Missing Metadata" anomaly detection.

Root cause: validate_analysis() only checked for invented node FQNs. It did not
validate the *content* of anomalies. The LLM generated "Missing Metadata" anomalies
for tables that have full metadata in lineage_tables_metadata — a factual contradiction.

Also: _collect_lineage_nodes() only scanned lineage edges, missing nodes that appear
only in lineage_tables_metadata (e.g. dashboard tables added as downstream consumers).

Fixes:
  - _collect_lineage_nodes(): now includes lineage_tables_metadata keys
  - _validate_anomaly_content(): new function that cross-checks anomaly types
  - validate_analysis(): now collects and reports anomaly content warnings
"""

import sys
import os
import json
import unittest
from copy import deepcopy

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.tools.validation_agent import (
    validate_analysis,
    validate_analysis_dict,
    _collect_lineage_nodes,
    _validate_anomaly_content,
)
from tests.fixtures import LINEAGE_DATA, MINIMAL_VALID_ANALYSIS_JSON


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_analysis_with_anomaly(anomaly_type: str, location: str) -> str:
    """Build a valid analysis JSON with a single custom anomaly."""
    base = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
    base["anomalies"] = [
        {
            "anomaly_id": "A-01",
            "type": anomaly_type,
            "location": location,
            "description": f"Test anomaly of type {anomaly_type}.",
            "resolution": "Fix it.",
            "validation_rules": [],
        }
    ]
    return json.dumps(base)


# ── Tests for _collect_lineage_nodes ─────────────────────────────────────────

class TestCollectLineageNodes(unittest.TestCase):
    """_collect_lineage_nodes() must return nodes from both edges AND ltm."""

    def test_includes_all_nine_nodes_from_ltm(self):
        nodes = _collect_lineage_nodes(deepcopy(LINEAGE_DATA))
        # 9 tables in lineage_tables_metadata → 9 bigquery: FQNs expected
        ltm_fqns = {
            f"bigquery:{k}" for k in LINEAGE_DATA["lineage_tables_metadata"]
        }
        for fqn in ltm_fqns:
            self.assertIn(fqn, nodes, f"{fqn} must be in collected nodes")

    def test_includes_primary_table(self):
        nodes = _collect_lineage_nodes(deepcopy(LINEAGE_DATA))
        self.assertIn(LINEAGE_DATA["table"], nodes)

    def test_backward_compat_without_ltm(self):
        """Works when lineage_tables_metadata is absent (old lineage data)."""
        data = deepcopy(LINEAGE_DATA)
        del data["lineage_tables_metadata"]
        nodes = _collect_lineage_nodes(data)
        # At minimum the edge nodes should be present
        self.assertGreater(len(nodes), 0)
        # Should not raise
        self.assertIsInstance(nodes, set)

    def test_empty_lineage_data(self):
        nodes = _collect_lineage_nodes({})
        self.assertEqual(nodes, set())

    def test_dashboard_nodes_included_via_ltm(self):
        """Dashboard tables that only appear in ltm (not edges) are included."""
        nodes = _collect_lineage_nodes(deepcopy(LINEAGE_DATA))
        dashboard_fqn = "bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard"
        self.assertIn(dashboard_fqn, nodes)


# ── Tests for _validate_anomaly_content ──────────────────────────────────────

class TestValidateAnomalyContent(unittest.TestCase):
    """_validate_anomaly_content() detects false "Missing Metadata" anomalies."""

    def test_missing_metadata_anomaly_for_known_table_generates_warning(self):
        analysis = json.loads(
            _make_analysis_with_anomaly(
                "Missing Metadata",
                "bigquery:anz-cloud-migration.landing_layer.claims_raw",
            )
        )
        warnings = _validate_anomaly_content(analysis, deepcopy(LINEAGE_DATA))
        self.assertTrue(
            len(warnings) > 0,
            "Expected a warning for 'Missing Metadata' anomaly on a table with known metadata.",
        )

    def test_warning_message_contains_table_name(self):
        analysis = json.loads(
            _make_analysis_with_anomaly(
                "Missing Metadata",
                "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
            )
        )
        warnings = _validate_anomaly_content(analysis, deepcopy(LINEAGE_DATA))
        self.assertTrue(any("claims_summary" in w for w in warnings))

    def test_valid_anomaly_type_does_not_generate_warning(self):
        analysis = json.loads(
            _make_analysis_with_anomaly(
                "Anomalous Row Count",
                "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
            )
        )
        warnings = _validate_anomaly_content(analysis, deepcopy(LINEAGE_DATA))
        self.assertEqual(warnings, [])

    def test_missing_metadata_for_unknown_table_does_not_generate_warning(self):
        """If the table isn't in ltm, we can't contradict the anomaly."""
        analysis = json.loads(
            _make_analysis_with_anomaly(
                "Missing Metadata",
                "bigquery:anz-cloud-migration.unknown_layer.mystery_table",
            )
        )
        warnings = _validate_anomaly_content(analysis, deepcopy(LINEAGE_DATA))
        self.assertEqual(warnings, [])

    def test_variant_type_strings_detected(self):
        """Various forms of "missing metadata" should all trigger warnings."""
        variants = [
            "missing_metadata",
            "Missing_Metadata",
            "no metadata",
            "metadata not available",
            "Undocumented Table",  # not in set, should NOT trigger
        ]
        location = "bigquery:anz-cloud-migration.landing_layer.claims_raw"
        for variant in variants:
            analysis = json.loads(_make_analysis_with_anomaly(variant, location))
            warnings = _validate_anomaly_content(analysis, deepcopy(LINEAGE_DATA))
            # Only the known variants in _MISSING_METADATA_ANOMALY_TYPES should trigger
            normalised = variant.lower().replace("_", " ").strip()
            from shared.tools.validation_agent import _MISSING_METADATA_ANOMALY_TYPES
            if normalised in _MISSING_METADATA_ANOMALY_TYPES:
                self.assertTrue(
                    len(warnings) > 0,
                    f"Expected warning for variant: {variant!r}",
                )

    def test_empty_anomalies_returns_empty_warnings(self):
        analysis = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        analysis["anomalies"] = []
        warnings = _validate_anomaly_content(analysis, deepcopy(LINEAGE_DATA))
        self.assertEqual(warnings, [])

    def test_empty_ltm_skips_check(self):
        """No warnings when lineage_tables_metadata is absent."""
        analysis = json.loads(
            _make_analysis_with_anomaly(
                "Missing Metadata",
                "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
            )
        )
        data = deepcopy(LINEAGE_DATA)
        del data["lineage_tables_metadata"]
        warnings = _validate_anomaly_content(analysis, data)
        self.assertEqual(warnings, [])


# ── Tests for validate_analysis ──────────────────────────────────────────────

class TestValidateAnalysis(unittest.TestCase):
    """validate_analysis() propagates content warnings to ValidationResult."""

    def test_valid_analysis_passes(self):
        result = validate_analysis(MINIMAL_VALID_ANALYSIS_JSON, deepcopy(LINEAGE_DATA))
        self.assertTrue(result.valid)
        self.assertEqual(result.errors, [])

    def test_warnings_populated_for_false_positive_anomaly(self):
        """
        When the LLM claims "Missing Metadata" for claims_raw (which HAS metadata),
        validate_analysis must return a ValidationResult with warnings.
        The analysis should still be considered valid (warnings, not errors).
        """
        json_str = _make_analysis_with_anomaly(
            "Missing Metadata",
            "bigquery:anz-cloud-migration.landing_layer.claims_raw",
        )
        result = validate_analysis(json_str, deepcopy(LINEAGE_DATA))
        self.assertTrue(result.valid, "Analysis should be valid (warnings, not errors)")
        self.assertGreater(
            len(result.warnings), 0,
            "Contradicted 'Missing Metadata' anomaly must produce a warning.",
        )

    def test_invented_node_still_causes_error(self):
        """Node validation (original behaviour) must still work."""
        base = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        base["anomalies"][0]["location"] = "bigquery:invented.dataset.fake_table"
        result = validate_analysis(json.dumps(base), deepcopy(LINEAGE_DATA))
        self.assertFalse(result.valid)
        self.assertTrue(any("not present in lineage" in e for e in result.errors))

    def test_missing_required_key_causes_error(self):
        base = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        del base["anomalies"]
        result = validate_analysis(json.dumps(base), deepcopy(LINEAGE_DATA))
        self.assertFalse(result.valid)

    def test_validate_analysis_dict_mirrors_validate_analysis(self):
        base = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        r1 = validate_analysis(MINIMAL_VALID_ANALYSIS_JSON, deepcopy(LINEAGE_DATA))
        r2 = validate_analysis_dict(base, deepcopy(LINEAGE_DATA))
        self.assertEqual(r1.valid, r2.valid)
        self.assertEqual(r1.errors, r2.errors)


if __name__ == "__main__":
    unittest.main()


