"""
Tests for P1 Issue 3: timestamp generation prevention.

Root cause: The PROMPT_TEMPLATE had "analysis_timestamp": "" in the required schema,
actively encouraging the LLM to generate a timestamp (which it hallucinated as
2024-05-21T10:00:00Z). The workflow's override only replaced metadata.analysis_timestamp,
leaving other date strings intact.

Fixes:
  - PROMPT_TEMPLATE: analysis_timestamp placeholder changed to "SYSTEM_WILL_INJECT"
  - PROMPT_TEMPLATE: CRITICAL TIMESTAMP RULE section added
  - workflow._sanitize_analysis_timestamps(): redacts ISO datetime strings from all
    string-valued fields in the analysis (except metadata.analysis_timestamp)
"""

import sys
import os
import json
import re
import unittest
from copy import deepcopy

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Must install GCP mocks BEFORE importing attestation or workflow
import tests._gcp_mocks  # noqa: F401

import attestation
from agents.orchestrator.workflow import _sanitize_analysis_timestamps
from tests.fixtures import LINEAGE_DATA, RUN_START_UTC, MINIMAL_VALID_ANALYSIS_JSON


# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_analysis(extra: dict | None = None) -> dict:
    base = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
    if extra:
        base.update(extra)
    return base


# ── Tests for PROMPT_TEMPLATE ─────────────────────────────────────────────────

class TestPromptTemplateTimestampPolicy(unittest.TestCase):
    """PROMPT_TEMPLATE must discourage LLM timestamp generation."""

    def test_analysis_timestamp_schema_value_is_system_will_inject(self):
        """The JSON schema example must use the SYSTEM_WILL_INJECT sentinel, not an empty string."""
        self.assertIn(
            '"analysis_timestamp": "SYSTEM_WILL_INJECT"',
            attestation.PROMPT_TEMPLATE,
            "PROMPT_TEMPLATE must use SYSTEM_WILL_INJECT sentinel, not empty string.",
        )

    def test_critical_timestamp_rule_present(self):
        """PROMPT_TEMPLATE must contain an explicit ban on timestamp generation."""
        self.assertIn(
            "Do NOT generate any date or time values",
            attestation.PROMPT_TEMPLATE,
        )

    def test_prompt_template_contains_timestamp_rule_section(self):
        self.assertIn("CRITICAL TIMESTAMP RULE", attestation.PROMPT_TEMPLATE)

    def test_analysis_timestamp_empty_string_not_in_schema(self):
        """The old "analysis_timestamp": "" pattern must be gone."""
        self.assertNotIn(
            '"analysis_timestamp": ""',
            attestation.PROMPT_TEMPLATE,
        )


# ── Tests for _sanitize_analysis_timestamps ───────────────────────────────────

class TestSanitizeAnalysisTimestamps(unittest.TestCase):
    """_sanitize_analysis_timestamps() redacts ISO datetime strings from analysis text."""

    def test_metadata_timestamp_is_set_to_canonical(self):
        analysis = _load_analysis()
        analysis["metadata"]["analysis_timestamp"] = "2024-05-21T10:00:00Z"
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        self.assertEqual(
            analysis["metadata"]["analysis_timestamp"],
            RUN_START_UTC,
            "metadata.analysis_timestamp must be overridden with canonical run start.",
        )

    def test_hallucinated_date_in_rationale_is_redacted(self):
        analysis = _load_analysis()
        analysis["risk_assessment"][0]["rationale"] = (
            "Table was last updated on 2024-05-21T10:00:00Z which is outdated."
        )
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        rationale = analysis["risk_assessment"][0]["rationale"]
        self.assertNotIn(
            "2024-05-21T10:00:00Z",
            rationale,
            "Hallucinated datetime must be redacted from risk rationale.",
        )

    def test_hallucinated_date_in_description_is_redacted(self):
        analysis = _load_analysis()
        analysis["anomalies"][0]["description"] = (
            "Modified at 2024-01-15 08:30:00+00:00, which is stale."
        )
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        desc = analysis["anomalies"][0]["description"]
        self.assertNotIn("2024-01-15 08:30:00+00:00", desc)

    def test_canonical_timestamp_is_preserved_after_sanitisation(self):
        analysis = _load_analysis()
        # Even if analysis_timestamp was already correct, it survives sanitization
        analysis["metadata"]["analysis_timestamp"] = RUN_START_UTC
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        self.assertEqual(analysis["metadata"]["analysis_timestamp"], RUN_START_UTC)

    def test_non_timestamp_strings_not_corrupted(self):
        analysis = _load_analysis()
        analysis["summary"]["overall_health"] = "Healthy"
        analysis["recommendations"][0]["title"] = "Add freshness monitoring"
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        self.assertEqual(analysis["summary"]["overall_health"], "Healthy")
        self.assertEqual(analysis["recommendations"][0]["title"], "Add freshness monitoring")

    def test_all_required_keys_still_present_after_sanitisation(self):
        analysis = _load_analysis()
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        required = [
            "summary", "key_components", "dependency_analysis",
            "risk_assessment", "optimization_opportunities",
            "anomalies", "impact_analysis", "recommendations", "metadata",
        ]
        for key in required:
            self.assertIn(key, analysis, f"Key {key!r} was lost during sanitisation.")

    def test_nested_date_in_recommendations_redacted(self):
        analysis = _load_analysis()
        analysis["recommendations"][0]["description"] = (
            "Schedule refresh before 2025-03-01T00:00:00Z each month."
        )
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        desc = analysis["recommendations"][0]["description"]
        self.assertNotIn("2025-03-01T00:00:00Z", desc)

    def test_date_only_string_not_redacted(self):
        """Bare date strings (YYYY-MM-DD without time component) must NOT be redacted."""
        analysis = _load_analysis()
        analysis["recommendations"][0]["description"] = (
            "Effective from 2026-01-01 onwards."
        )
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        desc = analysis["recommendations"][0]["description"]
        # "2026-01-01" alone (no T or space+time) should remain
        self.assertIn("2026-01-01", desc)

    def test_sanitise_operates_in_place(self):
        analysis = _load_analysis()
        original_id = id(analysis)
        _sanitize_analysis_timestamps(analysis, RUN_START_UTC)
        self.assertEqual(id(analysis), original_id)


if __name__ == "__main__":
    unittest.main()


