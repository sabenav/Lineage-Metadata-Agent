from __future__ import annotations

"""Report generation tool functions."""

from pathlib import Path
from typing import Any

def generate_reports(
    analysis: dict[str, Any],
    lineage_data: dict[str, Any],
    *,
    output_md: str,
    output_pdf: str,
    generate_pdf: bool = True,
    report_template: str = "audit_attestation",
) -> dict[str, str | None]:
    from attestation import generate_markdown

    md_content = generate_markdown(analysis, lineage_raw=lineage_data, report_template=report_template)
    Path(output_md).write_text(md_content, encoding="utf-8")

    pdf_path = None
    if generate_pdf:
        from op_1 import convert

        # Preserve the existing Markdown -> PDF logic exactly as used by main.py.
        convert(output_md, output_pdf)
        pdf_path = str(Path(output_pdf).resolve())

    return {
        "markdown_path": str(Path(output_md).resolve()),
        "pdf_path": pdf_path,
    }


