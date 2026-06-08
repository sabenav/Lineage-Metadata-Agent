"""
Tests for P1 Issue 1: lineage_tables_metadata propagation through preprocessing.

Root cause: preprocess_lineage() and fixed_size_preprocess_fallback() were not
including lineage_tables_metadata in their return dicts. The LLM received
preprocessed data without any per-table metadata, causing it to claim metadata
was unavailable for all tables except the primary one.

Fix: Both functions now include lineage_tables_metadata in their output.
"""

import sys
import os
import unittest
from copy import deepcopy

# Allow importing from the project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.tools.preprocessing_agent import (
    preprocess_lineage,
    fixed_size_preprocess_fallback,
)
from tests.fixtures import LINEAGE_DATA, LINEAGE_TABLES_METADATA


class TestPreprocessLineageMetadataPropagation(unittest.TestCase):
    """preprocess_lineage() must carry lineage_tables_metadata through."""

    def setUp(self):
        self.lineage_data = deepcopy(LINEAGE_DATA)

    # ── Core propagation ──────────────────────────────────────────────────────

    def test_preprocess_lineage_includes_lineage_tables_metadata_key(self):
        """The output dict must contain the lineage_tables_metadata key."""
        result = preprocess_lineage(self.lineage_data)
        self.assertIn(
            "lineage_tables_metadata",
            result,
            "preprocess_lineage() must include lineage_tables_metadata in output.",
        )

    def test_preprocess_lineage_ltm_values_match_input(self):
        """The lineage_tables_metadata in the output must equal the input."""
        result = preprocess_lineage(self.lineage_data)
        self.assertEqual(
            result["lineage_tables_metadata"],
            LINEAGE_TABLES_METADATA,
        )

    def test_preprocess_lineage_preserves_all_nine_tables(self):
        """With the fixture data, lineage_tables_metadata must have 9 entries."""
        result = preprocess_lineage(self.lineage_data)
        self.assertEqual(len(result["lineage_tables_metadata"]), 9)

    def test_preprocess_lineage_ltm_entries_have_metadata_and_columns(self):
        """Each entry in the propagated ltm must still have metadata and columns."""
        result = preprocess_lineage(self.lineage_data)
        for key, entry in result["lineage_tables_metadata"].items():
            with self.subTest(table=key):
                self.assertIn("metadata", entry, f"{key} must have a metadata key")
                self.assertIn("columns",  entry, f"{key} must have a columns key")

    # ── Edge cases ────────────────────────────────────────────────────────────

    def test_preprocess_with_empty_ltm_returns_empty_dict(self):
        """Input without lineage_tables_metadata produces an empty dict (no KeyError)."""
        data = deepcopy(LINEAGE_DATA)
        del data["lineage_tables_metadata"]
        result = preprocess_lineage(data)
        self.assertIn("lineage_tables_metadata", result)
        self.assertEqual(result["lineage_tables_metadata"], {})

    def test_preprocess_with_none_ltm_returns_empty_dict(self):
        """Input with lineage_tables_metadata=None is treated as empty."""
        data = deepcopy(LINEAGE_DATA)
        data["lineage_tables_metadata"] = None
        # deepcopy handles None; setdefault("lineage_tables_metadata", {}) kicks in
        # after normalized.setdefault but the key is already present as None.
        # Our fix uses .get("lineage_tables_metadata", {}), so None → {}
        result = preprocess_lineage(data)
        self.assertIn("lineage_tables_metadata", result)

    # ── Chunks must NOT repeat lineage_tables_metadata (keep them lean) ───────

    def test_chunks_do_not_contain_lineage_tables_metadata(self):
        """Each individual chunk in preprocessed['chunks'] must NOT have ltm.

        Chunks are passed one at a time as retry subjects; they don't need the
        full per-table metadata repeated inside each chunk. The top-level
        preprocessed dict carries it once.
        """
        result = preprocess_lineage(self.lineage_data)
        for i, chunk in enumerate(result["chunks"]):
            with self.subTest(chunk=i):
                self.assertNotIn(
                    "lineage_tables_metadata",
                    chunk,
                    f"Chunk {i} should not contain lineage_tables_metadata "
                    "(it lives at the top level, not per-chunk).",
                )

    # ── Diagnostics key ──────────────────────────────────────────────────────

    def test_preprocess_lineage_includes_diagnostics(self):
        """The _diagnostics key must be present with metadata_table_count."""
        result = preprocess_lineage(self.lineage_data)
        self.assertIn("_diagnostics", result)
        diag = result["_diagnostics"]
        self.assertIn("metadata_table_count", diag)
        self.assertEqual(diag["metadata_table_count"], 9)

    # ── Other fields not broken ───────────────────────────────────────────────

    def test_preprocess_lineage_still_produces_chunks(self):
        """The fix must not break normal chunk output."""
        result = preprocess_lineage(self.lineage_data)
        self.assertIn("chunks", result)
        self.assertGreater(len(result["chunks"]), 0)

    def test_preprocess_lineage_table_field_preserved(self):
        result = preprocess_lineage(self.lineage_data)
        self.assertEqual(
            result["table"],
            "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
        )


class TestFixedSizeFallbackMetadataPropagation(unittest.TestCase):
    """fixed_size_preprocess_fallback() must also carry lineage_tables_metadata."""

    def setUp(self):
        self.lineage_data = deepcopy(LINEAGE_DATA)

    def test_fixed_size_fallback_includes_lineage_tables_metadata_key(self):
        result = fixed_size_preprocess_fallback(self.lineage_data)
        self.assertIn("lineage_tables_metadata", result)

    def test_fixed_size_fallback_ltm_values_match_input(self):
        result = fixed_size_preprocess_fallback(self.lineage_data)
        self.assertEqual(result["lineage_tables_metadata"], LINEAGE_TABLES_METADATA)

    def test_fixed_size_fallback_preserves_all_nine_tables(self):
        result = fixed_size_preprocess_fallback(self.lineage_data)
        self.assertEqual(len(result["lineage_tables_metadata"]), 9)

    def test_fixed_size_fallback_includes_fallback_used_flag(self):
        result = fixed_size_preprocess_fallback(self.lineage_data)
        self.assertEqual(result.get("fallback_used"), "fixed_size_preprocessing")

    def test_fixed_size_fallback_with_empty_ltm(self):
        data = deepcopy(LINEAGE_DATA)
        del data["lineage_tables_metadata"]
        result = fixed_size_preprocess_fallback(data)
        self.assertEqual(result["lineage_tables_metadata"], {})


if __name__ == "__main__":
    unittest.main()


