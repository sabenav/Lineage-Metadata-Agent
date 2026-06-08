from __future__ import annotations

"""Report template definitions for lineage attestation outputs."""

from typing import Any

DEFAULT_REPORT_TEMPLATE = "audit_attestation"

REPORT_TEMPLATES: dict[str, dict[str, Any]] = {
    "executive_summary": {
        "label": "Executive Summary",
        "audience": "Executives and business sponsors",
        "subtitle": "Business-ready overview of lineage health, key risks, and next actions.",
        "sections": ["summary", "risk_assessment", "impact_analysis", "recommendations"],
        "include_raw_lineage": False,
    },
    "technical_lineage": {
        "label": "Technical Lineage",
        "audience": "Data engineering and platform teams",
        "subtitle": "Detailed lineage topology, dependencies, components, and engineering opportunities.",
        "sections": [
            "summary",
            "key_components",
            "dependency_analysis",
            "optimization_opportunities",
            "anomalies",
            "recommendations",
        ],
        "include_raw_lineage": True,
    },
    "risk_compliance": {
        "label": "Risk & Compliance",
        "audience": "Risk, compliance, and data governance teams",
        "subtitle": "Control-focused review of risks, anomalies, compliance impact, and remediation.",
        "sections": ["summary", "risk_assessment", "anomalies", "impact_analysis", "recommendations"],
        "include_raw_lineage": False,
    },
    "audit_attestation": {
        "label": "Audit Attestation",
        "audience": "Auditors, governance councils, and control owners",
        "subtitle": "Full evidence-backed attestation pack with lineage, controls, risks, and appendices.",
        "sections": [
            "summary",
            "key_components",
            "dependency_analysis",
            "risk_assessment",
            "optimization_opportunities",
            "anomalies",
            "impact_analysis",
            "recommendations",
        ],
        "include_raw_lineage": True,
    },
    "change_impact": {
        "label": "Change Impact Analysis",
        "audience": "Release managers, data product owners, and change advisory boards",
        "subtitle": "Blast-radius and dependency-focused view for planned schema or pipeline changes.",
        "sections": ["summary", "dependency_analysis", "impact_analysis", "risk_assessment", "recommendations"],
        "include_raw_lineage": True,
    },
}


def normalize_report_template(template_id: str | None) -> str:
    if not template_id:
        return DEFAULT_REPORT_TEMPLATE
    normalized = template_id.strip().lower().replace(" ", "_").replace("-", "_").replace("&", "")
    aliases = {
        "executive": "executive_summary",
        "exec_summary": "executive_summary",
        "technical": "technical_lineage",
        "lineage": "technical_lineage",
        "risk": "risk_compliance",
        "risk__compliance": "risk_compliance",
        "compliance": "risk_compliance",
        "audit": "audit_attestation",
        "attestation": "audit_attestation",
        "change": "change_impact",
        "impact": "change_impact",
        "change_impact_analysis": "change_impact",
    }
    normalized = aliases.get(normalized, normalized)
    if normalized not in REPORT_TEMPLATES:
        raise ValueError(
            f"Unknown report_template '{template_id}'. "
            f"Valid options: {', '.join(REPORT_TEMPLATES)}"
        )
    return normalized


def get_report_template(template_id: str | None = None) -> dict[str, Any]:
    normalized = normalize_report_template(template_id)
    return {"id": normalized, **REPORT_TEMPLATES[normalized]}


def report_template_options() -> list[dict[str, str]]:
    return [
        {
            "id": template_id,
            "label": template["label"],
            "audience": template["audience"],
            "description": template["subtitle"],
        }
        for template_id, template in REPORT_TEMPLATES.items()
    ]


