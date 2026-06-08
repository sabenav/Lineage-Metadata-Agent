"""
Tests for P1 Issue 1 (prompt path): verifying that lineage_tables_metadata and
pre-computed enrichments are correctly serialised into the LLM prompt.

After the preprocessing fix, the full lineage data (including ltm) reaches
build_prompt(). These tests verify that build_prompt() serialises it correctly
and that the resulting prompt string contains the expected metadata.
"""

import sys
import os
import json
import unittest
from copy import deepcopy

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Must install GCP mocks BEFORE importing attestation (which imports lineage.py → googleapiclient)
import tests._gcp_mocks  # noqa: F401

from attestation import build_prompt, PROMPT_TEMPLATE, _extract_valid_nodes
from shared.tools.graph_utils import compute_dag_analysis
from shared.tools.freshness_calculator import compute_freshness_metrics
from tests.fixtures import LINEAGE_DATA, LINEAGE_TABLES_METADATA, ALL_NODE_FQNS, RUN_START_UTC


class TestBuildPromptMetadataInclusion(unittest.TestCase):
    """build_prompt() must serialise lineage_tables_metadata into the prompt."""

    def setUp(self):
        self.lineage_data = deepcopy(LINEAGE_DATA)

    def test_lineage_tables_metadata_key_in_prompt(self):
        prompt = build_prompt(self.lineage_data)
        self.assertIn(
            "lineage_tables_metadata",
            prompt,
            "The prompt must contain the lineage_tables_metadata key.",
        )

    def test_all_nine_table_keys_in_prompt(self):
        """All 9 table keys from lineage_tables_metadata must appear in the prompt."""
        prompt = build_prompt(self.lineage_data)
        for table_key in LINEAGE_TABLES_METADATA:
            with self.subTest(table=table_key):
                self.assertIn(
                    table_key,
                    prompt,
                    f"Table {table_key!r} must appear in the prompt.",
                )

    def test_table_descriptions_in_prompt(self):
        """Representative table descriptions must appear in the serialised prompt."""
        prompt = build_prompt(self.lineage_data)
        # Check a description from the fixture
        self.assertIn("insurance claims", prompt.lower())

    def test_prompt_without_ltm_missing_secondary_table_descriptions(self):
        """When ltm is absent, descriptions of non-primary tables are not in the prompt.

        claims_raw description ('Raw insurance claims submitted by customers')
        exists only in lineage_tables_metadata, not in the top-level metadata field.
        """
        data = deepcopy(LINEAGE_DATA)
        del data["lineage_tables_metadata"]
        prompt = build_prompt(data)
        # This specific description is only in lineage_tables_metadata (not top-level metadata)
        self.assertNotIn("Raw insurance claims submitted by customers", prompt)

    def test_valid_node_count_includes_ltm_tables(self):
        """_extract_valid_nodes() must return 9 nodes (1 per ltm entry + edges)."""
        nodes = _extract_valid_nodes(self.lineage_data)
        # All 9 tables should be present (deduplicated)
        self.assertGreaterEqual(len(nodes), 9)

    def test_all_node_fqns_in_valid_nodes_block(self):
        """Every expected FQN must appear in the VALID NODES section of the prompt."""
        prompt = build_prompt(self.lineage_data)
        for fqn in ALL_NODE_FQNS:
            with self.subTest(fqn=fqn):
                self.assertIn(fqn, prompt, f"FQN {fqn!r} missing from prompt.")


class TestBuildPromptPrecomputedEnrichments(unittest.TestCase):
    """build_prompt() must inject precomputed_dag_analysis and precomputed_freshness."""

    def setUp(self):
        data = deepcopy(LINEAGE_DATA)
        data["precomputed_dag_analysis"] = compute_dag_analysis(data)
        data["precomputed_freshness"] = compute_freshness_metrics(data, RUN_START_UTC)
        self.enriched_data = data

    def test_precomputed_dag_in_prompt(self):
        prompt = build_prompt(self.enriched_data)
        self.assertIn("precomputed_dag_analysis", prompt)

    def test_precomputed_freshness_in_prompt(self):
        prompt = build_prompt(self.enriched_data)
        self.assertIn("precomputed_freshness", prompt)

    def test_critical_chains_in_prompt(self):
        """The critical_chains section from DAG analysis must appear in the prompt."""
        prompt = build_prompt(self.enriched_data)
        self.assertIn("critical_chains", prompt)

    def test_stale_tables_in_prompt(self):
        """The stale_tables list must appear in the prompt."""
        prompt = build_prompt(self.enriched_data)
        self.assertIn("stale_tables", prompt)

    def test_dag_not_available_message_when_enrichment_absent(self):
        """When precomputed_dag_analysis is missing, a 'not available' placeholder appears."""
        data = deepcopy(LINEAGE_DATA)
        # No precomputed_dag_analysis key
        prompt = build_prompt(data)
        self.assertIn("not available", prompt.lower())

    def test_freshness_not_available_message_when_enrichment_absent(self):
        data = deepcopy(LINEAGE_DATA)
        prompt = build_prompt(data)
        self.assertIn("not available", prompt.lower())


class TestBuildPromptPlaceholders(unittest.TestCase):
    """PROMPT_TEMPLATE must contain all required placeholder tokens."""

    def test_lineage_data_placeholder(self):
        self.assertIn("<<<LINEAGE_DATA>>>", PROMPT_TEMPLATE)

    def test_valid_nodes_placeholder(self):
        self.assertIn("<<<VALID_NODES>>>", PROMPT_TEMPLATE)

    def test_precomputed_dag_placeholder(self):
        self.assertIn("<<<PRECOMPUTED_DAG>>>", PROMPT_TEMPLATE)

    def test_precomputed_freshness_placeholder(self):
        self.assertIn("<<<PRECOMPUTED_FRESHNESS>>>", PROMPT_TEMPLATE)

    def test_domain_context_placeholder(self):
        self.assertIn("<<<DOMAIN_CONTEXT>>>", PROMPT_TEMPLATE)

    def test_build_prompt_raises_on_missing_lineage_placeholder(self):
        with self.assertRaises(ValueError):
            build_prompt(deepcopy(LINEAGE_DATA), prompt_template="no placeholder here")

    def test_build_prompt_replaces_all_placeholders(self):
        """After build_prompt(), no <<< >>> placeholders should remain."""
        data = deepcopy(LINEAGE_DATA)
        data["precomputed_dag_analysis"] = {"note": "test"}
        data["precomputed_freshness"] = {"note": "test"}
        prompt = build_prompt(data)
        import re
        remaining = re.findall(r"<<<[A-Z_]+>>>", prompt)
        self.assertEqual(
            remaining, [],
            f"Unresolved placeholders remain in prompt: {remaining}",
        )


class TestBuildPromptAggregationGuidance(unittest.TestCase):
    """PROMPT_TEMPLATE must contain aggregation-aware anomaly guidance (P2 Issue 4)."""

    def test_aggregation_exception_present(self):
        self.assertIn("AGGREGATION AWARENESS", PROMPT_TEMPLATE)

    def test_aggregation_keywords_mentioned(self):
        self.assertIn("summary", PROMPT_TEMPLATE.lower())
        self.assertIn("aggregat", PROMPT_TEMPLATE.lower())

    def test_cardinality_guidance_present(self):
        self.assertIn("cardinality", PROMPT_TEMPLATE.lower())


class TestBuildPromptRiskEvidenceRequirements(unittest.TestCase):
    """PROMPT_TEMPLATE must contain risk evidence requirements (P3 Issue 8)."""

    def test_confidence_field_in_schema(self):
        self.assertIn('"confidence"', PROMPT_TEMPLATE)

    def test_evidence_type_field_in_schema(self):
        self.assertIn('"evidence_type"', PROMPT_TEMPLATE)

    def test_risk_evidence_requirements_section_present(self):
        self.assertIn("RISK EVIDENCE REQUIREMENTS", PROMPT_TEMPLATE)


class TestBuildPromptColumnQuality(unittest.TestCase):
    """PROMPT_TEMPLATE must request column-level quality analysis (P3 Issue 7)."""

    def test_column_level_quality_section_present(self):
        self.assertIn("COLUMN-LEVEL QUALITY ANALYSIS", PROMPT_TEMPLATE)

    def test_validation_rules_in_anomaly_schema(self):
        self.assertIn('"validation_rules"', PROMPT_TEMPLATE)


if __name__ == "__main__":
    unittest.main()


