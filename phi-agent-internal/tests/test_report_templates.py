import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import tests._gcp_mocks  # noqa: F401

from attestation import generate_markdown
from shared.tools.report_templates import report_template_options


MIN_ANALYSIS = {
    "metadata": {
        "analysis_timestamp": "2026-05-20T08:00:00Z",
        "analysis_goals": ["Lineage attestation"],
    },
    "summary": {
        "total_nodes": 2,
        "total_edges": 1,
        "pipeline_stages": 2,
        "overall_health": "Healthy",
        "top_observations": ["Pipeline is traceable."],
    },
    "risk_assessment": [
        {
            "risk_id": "R1",
            "risk_type": "Freshness",
            "affected_nodes": ["project.dataset.table"],
            "severity": "Medium",
            "rationale": "Test risk.",
            "mitigation": "Monitor freshness.",
        }
    ],
    "impact_analysis": [
        {
            "node": "project.dataset.table",
            "criticality": "Medium",
            "downstream_dependents": ["project.dataset.dashboard"],
            "blast_radius": "Dashboard refresh affected.",
            "mitigation": "Coordinate release.",
        }
    ],
    "recommendations": [
        {
            "priority": "P1",
            "title": "Add freshness alert",
            "description": "Notify owners before SLA misses.",
            "effort": "Low",
            "impact": "High",
            "linked_risks": ["R1"],
            "linked_opportunities": [],
        }
    ],
}

LINEAGE_RAW = {
    "table": "bigquery:project.dataset.table",
    "lineage": [{"source": "bigquery:project.dataset.raw", "target": "bigquery:project.dataset.table"}],
}


class TestReportTemplates(unittest.TestCase):
    def test_all_required_templates_are_available(self):
        labels = {option["label"] for option in report_template_options()}
        self.assertIn("Executive Summary", labels)
        self.assertIn("Technical Lineage", labels)
        self.assertIn("Risk & Compliance", labels)
        self.assertIn("Audit Attestation", labels)
        self.assertIn("Change Impact Analysis", labels)

    def test_executive_summary_omits_technical_sections_and_raw_lineage(self):
        markdown = generate_markdown(
            MIN_ANALYSIS,
            lineage_raw=LINEAGE_RAW,
            report_template="executive_summary",
        )
        self.assertIn("# Executive Summary", markdown)
        self.assertIn("## 2. Risk Assessment", markdown)
        self.assertNotIn("Key Components", markdown)
        self.assertNotIn("Appendix — Raw Lineage Data", markdown)

    def test_technical_lineage_includes_raw_lineage_appendix(self):
        markdown = generate_markdown(
            MIN_ANALYSIS,
            lineage_raw=LINEAGE_RAW,
            report_template="technical_lineage",
        )
        self.assertIn("# Technical Lineage", markdown)
        self.assertIn("## Appendix — Raw Lineage Data", markdown)
        self.assertIn("project.dataset.raw", markdown)


if __name__ == "__main__":
    unittest.main()


