from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from agents.orchestrator.workflow import LineageOrchestrator, LineageWorkflowRequest


DEFAULT_PROJECT = "anz-cloud-migration"
DEFAULT_LOCATION = "us-central1"
DEFAULT_DATASET = "gold_layer"
DEFAULT_TABLE = "revenue"
DEFAULT_MODEL = "gemini-2.5-pro"
OUTPUT_MD = "Attestation_Pack.md"
DEFAULT_OUTPUT_PDF = "Attestation_Pack_opt1.pdf"


@dataclass
class PipelineResult:
    markdown_path: str
    pdf_path: str


orchestrator = LineageOrchestrator()


def generate_artifacts(
    *,
    project_id: str,
    location: str,
    dataset: str,
    table: str,
    model: str,
    lineage_file: str | None,
    save_lineage: str | None,
    output_md: str,
    output_pdf: str,
    report_template: str = "audit_attestation",
) -> PipelineResult:
    from attestation import run_from_file, run_pipeline
    from op_1 import convert

    if lineage_file:
        md_path, _ = run_from_file(
            lineage_file,
            project_id=project_id,
            location=location,
            model_name=model,
            output_md=output_md,
            output_pdf=output_pdf,
            make_pdf=False,
            report_template=report_template,
        )
    else:
        md_path, _ = run_pipeline(
            project_id=project_id,
            dataset=dataset,
            table=table,
            location=location,
            model_name=model,
            output_md=output_md,
            output_pdf=output_pdf,
            make_pdf=False,
            save_lineage=save_lineage,
            report_template=report_template,
        )

    convert(md_path, output_pdf)
    return PipelineResult(
        markdown_path=str(Path(md_path).resolve()),
        pdf_path=str(Path(output_pdf).resolve()),
    )


def root():
    return {
        "status": "ok",
        "message": "Lineage agent is running.",
    }


def health():
    return {"status": "healthy"}


def report_templates():
    from shared.tools.report_templates import report_template_options

    return {"templates": report_template_options()}


def datasets(project_id: str = DEFAULT_PROJECT):
    from shared.tools.table_discovery import discover_datasets

    return {"project_id": project_id, "datasets": discover_datasets(project_id=project_id)}


def tables(project_id: str = DEFAULT_PROJECT, dataset: str = DEFAULT_DATASET):
    from shared.tools.table_discovery import discover_tables

    return {
        "project_id": project_id,
        "dataset": dataset,
        "tables": discover_tables(project_id=project_id, dataset=dataset),
    }


def generate(
    project_id: str = DEFAULT_PROJECT,
    location: str = DEFAULT_LOCATION,
    dataset: str = DEFAULT_DATASET,
    table: str = DEFAULT_TABLE,
    model: str = DEFAULT_MODEL,
    lineage_file: str | None = None,
    save_lineage: str | None = None,
    output_md: str = OUTPUT_MD,
    output_pdf: str = DEFAULT_OUTPUT_PDF,
    report_template: str = "audit_attestation",
):
    result = generate_artifacts(
        project_id=project_id,
        location=location,
        dataset=dataset,
        table=table,
        model=model,
        lineage_file=lineage_file,
        save_lineage=save_lineage,
        output_md=output_md,
        output_pdf=output_pdf,
        report_template=report_template,
    )
    return asdict(result)


def run_agentic_workflow(payload: dict[str, Any]):
    request = LineageWorkflowRequest.from_payload(payload)
    result = orchestrator.run(request)
    response = asdict(result)
    response["state"] = result.state.value
    return response


class LineageRequestHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw else {}

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
        try:
            if parsed.path == "/":
                self._send_json(200, root())
            elif parsed.path == "/health":
                self._send_json(200, health())
            elif parsed.path == "/report-templates":
                self._send_json(200, report_templates())
            elif parsed.path == "/datasets":
                self._send_json(200, datasets(query.get("project_id", DEFAULT_PROJECT)))
            elif parsed.path == "/tables":
                self._send_json(200, tables(
                    query.get("project_id", DEFAULT_PROJECT),
                    query.get("dataset", DEFAULT_DATASET),
                ))
            else:
                self._send_json(404, {"error": "not found"})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            body = self._read_json_body()
            query = {key: values[-1] for key, values in parse_qs(parsed.query).items()}

            if parsed.path == "/run":
                self._send_json(200, run_agentic_workflow({**query, **body}))
                return

            if parsed.path == "/generate":
                payload = {**query, **body}
                result = generate(
                    project_id=payload.get("project_id", DEFAULT_PROJECT),
                    location=payload.get("location", DEFAULT_LOCATION),
                    dataset=payload.get("dataset", DEFAULT_DATASET),
                    table=payload.get("table", DEFAULT_TABLE),
                    model=payload.get("model", DEFAULT_MODEL),
                    lineage_file=payload.get("lineage_file"),
                    save_lineage=payload.get("save_lineage"),
                    output_md=payload.get("output_md", OUTPUT_MD),
                    output_pdf=payload.get("output_pdf", DEFAULT_OUTPUT_PDF),
                    report_template=payload.get("report_template", "audit_attestation"),
                )
                self._send_json(200, result)
                return

            self._send_json(404, {"error": "not found"})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})


def serve(host: str, port: int) -> None:
    server = HTTPServer((host, port), LineageRequestHandler)
    print(f"Lineage agent listening on http://{host}:{port}")
    server.serve_forever()


def _parse_table_arg(entry: str, default_dataset: str) -> tuple[str, str]:
    """Split 'dataset.table' or fall back to default_dataset."""
    if "." in entry:
        dataset, table = entry.split(".", 1)
        return dataset, table
    return default_dataset, entry


def main():
    parser = argparse.ArgumentParser(
        description="Generate the attestation markdown and final PDF in one run."
    )
    parser.add_argument("--project-id", default=DEFAULT_PROJECT)
    parser.add_argument("--location", default=DEFAULT_LOCATION)
    parser.add_argument("--llm-location", default=None)
    parser.add_argument("--dataset", default=DEFAULT_DATASET)
    parser.add_argument("--table", nargs="+", default=[DEFAULT_TABLE])
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--alternate-models", default="")
    parser.add_argument("--lineage-file", default=None)
    parser.add_argument("--fallback-lineage-file", default=None)
    parser.add_argument("--save-lineage", default=None)
    parser.add_argument("--output-md", default=OUTPUT_MD)
    parser.add_argument("--output-pdf", default=DEFAULT_OUTPUT_PDF)
    parser.add_argument("--report-template", default="audit_attestation",
                        help="Report template: executive_summary, technical_lineage, risk_compliance, audit_attestation, or change_impact.")
    parser.add_argument("--agentic", action="store_true", help="Run through the custom orchestrator.")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--max-chunk-chars", type=int, default=45000)
    parser.add_argument("--no-pdf", action="store_true")
    parser.add_argument("--no-partial", action="store_true")
    parser.add_argument("--debug-log-path", default=None)
    parser.add_argument("--no-debug-log-payloads", action="store_true")
    parser.add_argument("--domain-context-file", default=None,
                        help="Path to a markdown/text file with business domain context to inject into the LLM prompt.")
    parser.add_argument("--hitl", action="store_true",
                        help="Enable Human-in-the-Loop checkpoints (pauses for human review after ingestion and analysis).")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    args = parser.parse_args()

    if args.serve:
        serve(args.host, args.port)
        return

    if args.agentic:
        tables = args.table
        for entry in tables:
            dataset, table = _parse_table_arg(entry, args.dataset)
            if len(tables) > 1:
                stem = Path(args.output_pdf).stem
                suffix = Path(args.output_pdf).suffix
                output_pdf = str(Path(args.output_pdf).parent / f"{stem}_{table}{suffix}")
                stem_md = Path(args.output_md).stem
                suffix_md = Path(args.output_md).suffix
                output_md = str(Path(args.output_md).parent / f"{stem_md}_{table}{suffix_md}")
            else:
                output_pdf = args.output_pdf
                output_md = args.output_md

            if len(tables) > 1:
                print(f"\n=== Generating report for {dataset}.{table} ===")

            request = LineageWorkflowRequest(
                project_id=args.project_id,
                location=args.location,
                llm_location=args.llm_location,
                dataset=dataset,
                table=table,
                model=args.model,
                alternate_models=[
                    model.strip() for model in args.alternate_models.split(",") if model.strip()
                ],
                lineage_file=args.lineage_file,
                fallback_lineage_file=args.fallback_lineage_file,
                save_lineage=args.save_lineage,
                output_md=output_md,
                output_pdf=output_pdf,
                run_id=args.run_id or uuid4().hex,
                max_retries=args.max_retries,
                max_chunk_chars=args.max_chunk_chars,
                generate_pdf=not args.no_pdf,
                allow_partial=not args.no_partial,
                debug_log_path=args.debug_log_path,
                capture_llm_payloads=not args.no_debug_log_payloads,
                domain_context_file=args.domain_context_file,
                report_template=args.report_template,
                enable_hitl=args.hitl,
            )
            result = orchestrator.run(request)
            print(f"Run ID -> {result.run_id}")
            print(f"State  -> {result.state.value}")
            if result.markdown_path:
                print(f"Markdown saved -> {result.markdown_path}")
            if result.pdf_path:
                print(f"Final PDF saved -> {result.pdf_path}")
            if result.debug_log_path:
                print(f"Debug log saved -> {result.debug_log_path}")
            if result.warnings:
                print("Warnings:")
                for warning in result.warnings:
                    print(f"- {warning}")
            if result.error:
                print(f"Error -> {result.error}")
        return

    tables = args.table
    for entry in tables:
        dataset, table = _parse_table_arg(entry, args.dataset)
        if len(tables) > 1:
            stem = Path(args.output_pdf).stem
            suffix = Path(args.output_pdf).suffix
            output_pdf = str(Path(args.output_pdf).parent / f"{stem}_{table}{suffix}")
            stem_md = Path(args.output_md).stem
            suffix_md = Path(args.output_md).suffix
            output_md = str(Path(args.output_md).parent / f"{stem_md}_{table}{suffix_md}")
        else:
            output_pdf = args.output_pdf
            output_md = args.output_md

        if len(tables) > 1:
            print(f"\n=== Generating report for {dataset}.{table} ===")

        result = generate_artifacts(
            project_id=args.project_id,
            location=args.location,
            dataset=dataset,
            table=table,
            model=args.model,
            lineage_file=args.lineage_file,
            save_lineage=args.save_lineage,
            output_md=output_md,
            output_pdf=output_pdf,
            report_template=args.report_template,
        )

        print(f"Markdown saved -> {result.markdown_path}")
        print(f"Final PDF saved -> {result.pdf_path}")


if __name__ == "__main__":
    main()


