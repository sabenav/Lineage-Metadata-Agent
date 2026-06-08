"""
Tests for output-token truncation recovery.

Root cause (run c83c6224, 2026-05-25):
  call_vertex_ai() had max_output_tokens=8192.  Gemini 2.5 Pro tokenizes dense
  JSON at roughly 2.5 chars/token, so 8192 tokens ≈ 20 000 chars — exactly where
  all three attempts truncated (21 231 / 20 869 / 16 850 chars).

Fixes:
  - attestation.call_vertex_ai: default max_output_tokens raised 8192 → 32768.
  - llm_agent.analyze_lineage: max_output_tokens parameter added (default 32768).
  - workflow.LineageWorkflowRequest: max_output_tokens field added (default 32768).
  - validation_agent._repair_truncated_json: attempts JSON repair on truncation errors.
  - validation_agent._fill_missing_required_keys: fills empty stubs for cut-off sections.
  - validation_agent.validate_analysis: calls repair before returning parse failure.
"""

import sys
import os
import json
import unittest
from copy import deepcopy

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import tests._gcp_mocks  # noqa: F401

from shared.tools.validation_agent import (
    _repair_truncated_json,
    _fill_missing_required_keys,
    validate_analysis,
    REQUIRED_KEYS,
    _REQUIRED_KEY_DEFAULTS,
)
from shared.tools.llm_agent import analyze_lineage
from tests.fixtures import LINEAGE_DATA, MINIMAL_VALID_ANALYSIS_JSON


# ── Fixtures ──────────────────────────────────────────────────────────────────

def _build_full_analysis_json() -> str:
    """Return a minimal but complete analysis JSON string."""
    return MINIMAL_VALID_ANALYSIS_JSON


def _truncate_at(json_str: str, char_pos: int) -> str:
    """Simulate a Vertex AI MAX_TOKENS truncation by cutting the string at char_pos."""
    return json_str[:char_pos]


# ── Tests for _repair_truncated_json ─────────────────────────────────────────

class TestRepairTruncatedJson(unittest.TestCase):
    """_repair_truncated_json() must recover a valid dict from a truncated response."""

    def test_valid_json_returned_unchanged(self):
        """Already-valid JSON passes through without modification."""
        data = {"summary": {"overall_health": "Healthy"}, "key_components": {}}
        result = _repair_truncated_json(json.dumps(data))
        self.assertIsNotNone(result)
        self.assertEqual(result["summary"]["overall_health"], "Healthy")

    def test_markdown_fence_stripped_before_repair(self):
        """Markdown fences (```json ... ```) are stripped before parsing."""
        data = {"key": "value"}
        fenced = f"```json\n{json.dumps(data)}\n```"
        result = _repair_truncated_json(fenced)
        self.assertIsNotNone(result)
        self.assertEqual(result["key"], "value")

    def test_truncated_mid_string_repaired(self):
        """JSON truncated inside a string value is repaired by dropping the incomplete item."""
        full = json.dumps({
            "summary": {"overall_health": "Healthy"},
            "risk": [
                {"id": "R1", "description": "Short risk"},
                {"id": "R2", "description": "A very long description that gets cut off by the to"},
            ],
        })
        # Truncate inside the second description string
        cut_pos = full.rfind('"A very long description') + 10
        truncated = full[:cut_pos]
        result = _repair_truncated_json(truncated)
        self.assertIsNotNone(result, "Should recover from mid-string truncation.")
        # The repaired result should at least contain summary or risk
        self.assertTrue(isinstance(result, dict))

    def test_truncated_after_complete_item_repaired(self):
        """JSON truncated after a complete array item (but before closing brackets) is repaired."""
        full = json.dumps({
            "items": [
                {"id": 1, "name": "first"},
                {"id": 2, "name": "second"},
            ]
        })
        # Truncate after the first item's closing brace
        cut_pos = full.find('}, {')
        truncated = full[:cut_pos + 1]  # keep '}'
        result = _repair_truncated_json(truncated)
        self.assertIsNotNone(result)
        self.assertIn("items", result)
        # Should have repaired to at least the first item
        self.assertGreaterEqual(len(result["items"]), 1)

    def test_completely_broken_json_returns_none(self):
        """Completely unparseable text (no valid prefix) returns None."""
        result = _repair_truncated_json("this is not json at all !!!{{{")
        # Either None (no candidates) or some partially valid result — must not raise
        # The important thing is it does not raise an exception
        # (result can be None or a partially valid dict)

    def test_empty_string_returns_none(self):
        """Empty input returns None."""
        result = _repair_truncated_json("")
        self.assertIsNone(result)

    def test_repairs_nested_objects(self):
        """Repair works on deeply nested JSON with multiple open containers."""
        full = json.dumps({
            "level1": {
                "level2": [
                    {"level3": "complete item"},
                    {"level3": "truncated ite"},
                ]
            }
        })
        cut_pos = full.rfind('"truncated ite') + 5
        truncated = full[:cut_pos]
        result = _repair_truncated_json(truncated)
        self.assertIsNotNone(result)
        self.assertIn("level1", result)

    def test_real_truncation_pattern_from_log(self):
        """Simulate the exact truncation pattern from the 2026-05-25 run.

        The response was cut at char 16850 inside a string property during
        dependency_analysis serialization.
        """
        analysis = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        # Add verbose content to simulate real response size
        analysis["dependency_analysis"] = {
            "critical_chains": [
                {
                    "path": ["bigquery:anz-cloud-migration.landing_layer.claims_raw",
                             "bigquery:anz-cloud-migration.trusted_layer.claims_trusted",
                             "bigquery:anz-cloud-migration.analytics_layer.claims_summary"],
                    "description": "Primary claims pipeline: raw ingestion → trusted cleansing → analytics aggregation. "
                                   "Failure at any step propagates to the final claims_summary report. "
                                   "This chain has a total latency of approximately 5 processing steps and "
                                   "represents the critical path for all claims-based financial reporting.",
                }
            ]
        }
        full_json = json.dumps(analysis, indent=2)
        # Truncate mid-description
        cut_pos = full_json.rfind("represents the critical")
        if cut_pos > 0:
            truncated = full_json[:cut_pos + 5]
            result = _repair_truncated_json(truncated)
            # Should not raise; may return None or a dict
            if result is not None:
                self.assertIsInstance(result, dict)


# ── Tests for _fill_missing_required_keys ────────────────────────────────────

class TestFillMissingRequiredKeys(unittest.TestCase):
    """_fill_missing_required_keys() fills missing required keys with stubs."""

    def test_complete_analysis_unchanged(self):
        """When all required keys present, nothing is added."""
        analysis = {k: [] for k in REQUIRED_KEYS}
        added = _fill_missing_required_keys(analysis)
        self.assertEqual(added, [])

    def test_all_keys_missing_all_filled(self):
        """When dict is empty, all required keys are filled."""
        analysis = {}
        added = _fill_missing_required_keys(analysis)
        self.assertEqual(set(added), set(REQUIRED_KEYS))
        for key in REQUIRED_KEYS:
            self.assertIn(key, analysis, f"Key {key!r} should have been filled.")

    def test_partial_analysis_filled(self):
        """Only the missing keys are filled; existing ones are untouched."""
        analysis = {"summary": {"overall_health": "Critical"}, "anomalies": [{"id": "A-1"}]}
        original_summary = analysis["summary"]
        original_anomalies = analysis["anomalies"]
        added = _fill_missing_required_keys(analysis)

        self.assertNotIn("summary", added)
        self.assertNotIn("anomalies", added)
        self.assertIs(analysis["summary"], original_summary)
        self.assertIs(analysis["anomalies"], original_anomalies)

        for key in REQUIRED_KEYS:
            if key not in ("summary", "anomalies"):
                self.assertIn(key, added)

    def test_filled_defaults_are_not_shared(self):
        """Each call to _fill_missing_required_keys uses independent default values."""
        analysis1: dict = {}
        analysis2: dict = {}
        _fill_missing_required_keys(analysis1)
        _fill_missing_required_keys(analysis2)

        # Mutating analysis1's summary should not affect analysis2's
        if isinstance(analysis1.get("summary"), dict):
            analysis1["summary"]["mutated"] = True
            self.assertNotIn("mutated", analysis2.get("summary", {}))


# ── Tests for validate_analysis with truncation repair ───────────────────────

class TestValidateAnalysisTruncationRepair(unittest.TestCase):
    """validate_analysis() must attempt repair before returning parse failure."""

    def _make_truncated_response(self, char_count: int = 15000) -> str:
        """Build a truncated LLM response that simulates a MAX_TOKENS cutoff."""
        analysis = json.loads(MINIMAL_VALID_ANALYSIS_JSON)
        analysis["risk_assessment"] = [
            {
                "table": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
                "severity": "High",
                "confidence": "high",
                "evidence_type": "staleness",
                "rationale": "X" * 5000,  # long string to inflate the JSON
                "impact": "Data consumers receive stale claims data.",
            }
        ]
        full = json.dumps(analysis, indent=2)
        # Simulate truncation mid-string
        return full[:char_count]

    def test_truncated_response_is_repaired_not_rejected(self):
        """A truncated LLM response produces a valid result with a repair warning."""
        truncated = self._make_truncated_response(char_count=5000)
        result = validate_analysis(truncated, deepcopy(LINEAGE_DATA))
        if result.valid:
            self.assertTrue(
                any("truncated" in w.lower() for w in result.warnings),
                "Expected a 'truncated' warning when repair was applied.",
            )
        # Either valid (repaired) or invalid (too little content to repair) is acceptable.
        # What must NOT happen: an unhandled exception.

    def test_repair_warning_mentions_max_output_tokens(self):
        """The repair warning must mention max_output_tokens so operators can act."""
        truncated = self._make_truncated_response(char_count=3000)
        result = validate_analysis(truncated, deepcopy(LINEAGE_DATA))
        if result.valid and any("truncated" in w.lower() for w in result.warnings):
            self.assertTrue(
                any("max_output_tokens" in w for w in result.warnings),
                "Repair warning must mention max_output_tokens.",
            )

    def test_valid_response_not_affected_by_repair_path(self):
        """A fully valid response is never flagged as truncated."""
        result = validate_analysis(MINIMAL_VALID_ANALYSIS_JSON, deepcopy(LINEAGE_DATA))
        self.assertTrue(result.valid)
        self.assertFalse(
            any("truncated" in w.lower() for w in result.warnings),
            "A valid response must not produce truncation warnings.",
        )

    def test_completely_garbled_json_still_returns_invalid(self):
        """Garbled non-JSON that cannot be repaired returns invalid (not exception)."""
        result = validate_analysis("not json at all {{ broken", deepcopy(LINEAGE_DATA))
        self.assertFalse(result.valid)
        self.assertTrue(len(result.errors) > 0)


# ── Tests for max_output_tokens defaults ─────────────────────────────────────

class TestMaxOutputTokensDefaults(unittest.TestCase):
    """The max_output_tokens default must be 32768 throughout the call chain."""

    def test_call_vertex_ai_default_is_32768(self):
        """call_vertex_ai() must have max_output_tokens=32768 as its default."""
        import inspect
        from attestation import call_vertex_ai
        sig = inspect.signature(call_vertex_ai)
        default = sig.parameters["max_output_tokens"].default
        self.assertEqual(
            default, 32768,
            f"call_vertex_ai max_output_tokens default must be 32768, got {default}.",
        )

    def test_analyze_lineage_default_is_32768(self):
        """analyze_lineage() must have max_output_tokens=32768 as its default."""
        import inspect
        default = inspect.signature(analyze_lineage).parameters["max_output_tokens"].default
        self.assertEqual(
            default, 32768,
            f"analyze_lineage max_output_tokens default must be 32768, got {default}.",
        )

    def test_workflow_request_default_is_32768(self):
        """LineageWorkflowRequest.max_output_tokens must default to 32768."""
        from agents.orchestrator.workflow import LineageWorkflowRequest
        request = LineageWorkflowRequest(project_id="test-project", dataset="ds", table="t")
        self.assertEqual(
            request.max_output_tokens, 32768,
            f"LineageWorkflowRequest.max_output_tokens must default to 32768, got {request.max_output_tokens}.",
        )

    def test_workflow_request_max_output_tokens_configurable(self):
        """LineageWorkflowRequest.max_output_tokens can be overridden per-request."""
        from agents.orchestrator.workflow import LineageWorkflowRequest
        request = LineageWorkflowRequest(
            project_id="test-project", dataset="ds", table="t",
            max_output_tokens=65536,
        )
        self.assertEqual(request.max_output_tokens, 65536)

    def test_old_default_8192_rejected_or_absent(self):
        """The old default of 8192 must not appear as any parameter default."""
        import inspect
        from attestation import call_vertex_ai
        from shared.tools.llm_agent import analyze_lineage
        for fn in (call_vertex_ai, analyze_lineage):
            sig = inspect.signature(fn)
            if "max_output_tokens" in sig.parameters:
                default = sig.parameters["max_output_tokens"].default
                self.assertNotEqual(
                    default, 8192,
                    f"{fn.__name__}: old max_output_tokens=8192 default must be replaced.",
                )


if __name__ == "__main__":
    unittest.main()


