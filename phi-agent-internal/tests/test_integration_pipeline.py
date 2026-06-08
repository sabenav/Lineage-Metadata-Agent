"""
Integration tests: full pipeline from preprocessing through prompt generation
(without real GCP calls — Vertex AI and BigQuery are mocked).

These tests verify that lineage_tables_metadata, precomputed DAG analysis, and
precomputed freshness all survive the complete pipeline and appear in:
  1. The prompt sent to the LLM
  2. The final analysis output (after timestamp sanitisation)
  3. The validation result (correct warnings for false-positive anomalies)
"""

import sys
import os
import json
import unittest
from copy import deepcopy
from unittest.mock import patch, MagicMock, call

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Must install GCP mocks BEFORE importing attestation or workflow
import tests._gcp_mocks  # noqa: F401

from shared.tools.preprocessing_agent import preprocess_lineage
from shared.tools.graph_utils import compute_dag_analysis
from shared.tools.freshness_calculator import compute_freshness_metrics
from attestation import build_prompt
from shared.tools.llm_agent import build_analysis_prompt
from shared.tools.validation_agent import validate_analysis
from agents.orchestrator.workflow import _sanitize_analysis_timestamps
from tests.fixtures import (
    LINEAGE_DATA,
    MINIMAL_VALID_ANALYSIS_JSON,
    RUN_START_UTC,
    ALL_NODE_FQNS,
)


class TestFullPreprocessToPromptPipeline(unittest.TestCase):
    """Simulate the preprocessing → enrichment → prompt path without GCP."""

    def setUp(self):
        self.raw_lineage = deepcopy(LINEAGE_DATA)

    def _build_enriched_preprocessed(self):
        preprocessed = preprocess_lineage(self.raw_lineage)
        # Simulate _enrich_preprocessed()
        preprocessed["precomputed_dag_analysis"] = compute_dag_analysis(self.raw_lineage)
        preprocessed["precomputed_freshness"] = compute_freshness_metrics(
            self.raw_lineage, RUN_START_UTC
        )
        return preprocessed

    def test_ltm_survives_preprocess_and_reaches_prompt(self):
        preprocessed = self._build_enriched_preprocessed()
        prompt = build_prompt(preprocessed)
        self.assertIn(
            "lineage_tables_metadata",
            prompt,
            "lineage_tables_metadata must appear in the final prompt.",
        )

    def test_all_nine_table_keys_in_final_prompt(self):
        preprocessed = self._build_enriched_preprocessed()
        prompt = build_prompt(preprocessed)
        for table_key in LINEAGE_DATA["lineage_tables_metadata"]:
            with self.subTest(table=table_key):
                self.assertIn(table_key, prompt)

    def test_precomputed_dag_in_final_prompt(self):
        preprocessed = self._build_enriched_preprocessed()
        prompt = build_prompt(preprocessed)
        self.assertIn("critical_chains", prompt)
        self.assertIn("blast_radius", prompt)

    def test_precomputed_freshness_in_final_prompt(self):
        preprocessed = self._build_enriched_preprocessed()
        prompt = build_prompt(preprocessed)
        self.assertIn("stale_tables", prompt)
        self.assertIn("hours_since_update", prompt)

    def test_valid_nodes_block_has_nine_fqns(self):
        preprocessed = self._build_enriched_preprocessed()
        prompt = build_prompt(preprocessed)
        count_present = sum(1 for fqn in ALL_NODE_FQNS if fqn in prompt)
        self.assertEqual(count_present, 9)


class TestRetrySubjectPreservesMetadata(unittest.TestCase):
    """_analysis_subject() must carry ltm on retry attempts."""

    def setUp(self):
        self.raw_lineage = deepcopy(LINEAGE_DATA)
        preprocessed = preprocess_lineage(self.raw_lineage)
        preprocessed["precomputed_dag_analysis"] = compute_dag_analysis(self.raw_lineage)
        preprocessed["precomputed_freshness"] = compute_freshness_metrics(
            self.raw_lineage, RUN_START_UTC
        )
        self.preprocessed = preprocessed

    def test_first_attempt_passes_full_preprocessed(self):
        from agents.orchestrator.workflow import LineageOrchestrator
        subject = LineageOrchestrator._analysis_subject(self.preprocessed, attempt=1)
        self.assertIn("lineage_tables_metadata", subject)

    def test_retry_attempt_preserves_ltm(self):
        from agents.orchestrator.workflow import LineageOrchestrator
        # Retry uses chunk-based subject but must keep ltm
        subject = LineageOrchestrator._analysis_subject(self.preprocessed, attempt=2)
        self.assertIn(
            "lineage_tables_metadata",
            subject,
            "lineage_tables_metadata must be present in retry subject.",
        )

    def test_retry_attempt_preserves_dag_enrichment(self):
        from agents.orchestrator.workflow import LineageOrchestrator
        subject = LineageOrchestrator._analysis_subject(self.preprocessed, attempt=2)
        self.assertIn("precomputed_dag_analysis", subject)

    def test_retry_attempt_preserves_freshness_enrichment(self):
        from agents.orchestrator.workflow import LineageOrchestrator
        subject = LineageOrchestrator._analysis_subject(self.preprocessed, attempt=2)
        self.assertIn("precomputed_freshness", subject)


class TestTimestampSanitisationInPipeline(unittest.TestCase):
    """Timestamps from the LLM are sanitised before the analysis is returned."""

    def test_llm_hallucinated_timestamp_replaced_by_run_start(self):
        analysis = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        # Simulate LLM generating a bad timestamp
        analysis["metadata"]["analysis_timestamp"] = "2024-05-21T10:00:00Z"
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        self.assertEqual(analysis["metadata"]["analysis_timestamp"], RUN_START_UTC)

    def test_llm_date_in_rationale_sanitised(self):
        analysis = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        analysis["risk_assessment"][0]["rationale"] = (
            "Updated at 2024-01-01T00:00:00Z which is stale."
        )
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        self.assertNotIn("2024-01-01T00:00:00Z", analysis["risk_assessment"][0]["rationale"])


class TestValidationWithFalsePositiveAnomaly(unittest.TestCase):
    """Full validation detects false-positive Missing Metadata anomalies."""

    def test_missing_metadata_anomaly_produces_warning_not_error(self):
        """The LLM claims 'Missing Metadata' for claims_raw which HAS full metadata."""
        base = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        base["anomalies"] = [
            {
                "anomaly_id": "A-01",
                "type": "Missing Metadata",
                "location": "bigquery:anz-cloud-migration.landing_layer.claims_raw",
                "description": "No metadata available for this table.",
                "resolution": "Add metadata.",
                "validation_rules": [],
            }
        ]
        result = validate_analysis(json.dumps(base), deepcopy(LINEAGE_DATA))
        # Should be valid (warning, not error)
        self.assertTrue(result.valid, f"Analysis should be valid; errors: {result.errors}")
        # Should have a warning
        self.assertGreater(len(result.warnings), 0)
        # Warning should mention the table name
        self.assertTrue(any("claims_raw" in w for w in result.warnings))

    def test_correct_anomaly_passes_without_warning(self):
        """A real anomaly (not about missing metadata) passes cleanly."""
        base = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        base["anomalies"] = [
            {
                "anomaly_id": "A-01",
                "type": "Schema Inconsistency",
                "location": "bigquery:anz-cloud-migration.trusted_layer.claims_trusted",
                "description": "Column types differ between raw and trusted layer.",
                "resolution": "Align schema.",
                "validation_rules": [],
            }
        ]
        result = validate_analysis(json.dumps(base), deepcopy(LINEAGE_DATA))
        self.assertTrue(result.valid)
        # No contradiction warnings expected
        contradiction_warnings = [
            w for w in result.warnings if "contradicted" in w.lower() or "hallucination" in w.lower()
        ]
        self.assertEqual(contradiction_warnings, [])


class TestBuildAnalysisPromptDiagnostics(unittest.TestCase):
    """build_analysis_prompt() (llm_agent.py) logs correct diagnostics."""

    def test_build_analysis_prompt_with_full_data(self):
        """Should complete without error with full lineage data."""
        data = deepcopy(LINEAGE_DATA)
        data["precomputed_dag_analysis"] = compute_dag_analysis(data)
        data["precomputed_freshness"] = compute_freshness_metrics(data, RUN_START_UTC)

        with patch("attestation.call_vertex_ai") as mock_call:
            mock_call.return_value = MINIMAL_VALID_ANALYSIS_JSON
            # Just verify build_analysis_prompt returns a non-empty string
            prompt = build_analysis_prompt(data)
            self.assertIsInstance(prompt, str)
            self.assertGreater(len(prompt), 100)

    def test_build_analysis_prompt_warns_on_empty_ltm(self):
        """Should emit a warning when ltm is empty."""
        import logging
        data = deepcopy(LINEAGE_DATA)
        del data["lineage_tables_metadata"]

        with self.assertLogs("shared.tools.llm_agent", level="WARNING") as cm:
            with patch("attestation.call_vertex_ai"):
                build_analysis_prompt(data)

        self.assertTrue(
            any("lineage_tables_metadata is EMPTY" in msg for msg in cm.output),
            "Expected warning about empty lineage_tables_metadata.",
        )


if __name__ == "__main__":
    unittest.main()


