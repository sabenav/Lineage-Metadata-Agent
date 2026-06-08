from __future__ import annotations

"""Custom agentic orchestrator for lineage analysis."""

import json
import logging
import re as _re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4

log = logging.getLogger(__name__)

# ── P1 Issue 3: timestamp sanitisation ────────────────────────────────────────
# Pattern matches full ISO 8601 datetime strings (requires a time component to
# avoid false-matching plain date strings that might legitimately appear in
# descriptions or table names).
_DATETIME_PATTERN = _re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"
)
_TS_REPLACEMENT = "[timestamp-omitted:see-metadata.analysis_timestamp]"


def _sanitize_analysis_timestamps(analysis: dict[str, Any], canonical_ts: str) -> None:
    """Walk the analysis dict and redact hallucinated ISO datetime strings from
    all string-valued fields EXCEPT ``metadata.analysis_timestamp``.

    The LLM is instructed not to generate timestamps, but this is a defensive
    post-processing step that ensures any that slip through are neutralised.
    Operates in-place.
    """
    def _walk(value: Any) -> Any:
        if isinstance(value, str):
            return _DATETIME_PATTERN.sub(_TS_REPLACEMENT, value)
        if isinstance(value, dict):
            return {k: _walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [_walk(item) for item in value]
        return value

    # Sanitize the entire analysis …
    sanitized = _walk(analysis)
    analysis.clear()
    analysis.update(sanitized)

    # … then restore the authoritative server timestamp
    analysis.setdefault("metadata", {})["analysis_timestamp"] = canonical_ts

from shared.prompts import __path__ as prompts_path
from shared.tools.data_agent import ingest_lineage
from shared.tools.llm_agent import analyze_lineage, build_analysis_prompt
from shared.tools.preprocessing_agent import fixed_size_preprocess_fallback, preprocess_lineage
from shared.tools.report_agent import generate_reports
from shared.tools.state_store import InMemoryStateStore
from shared.tools.table_selector_agent import select_table
from shared.tools.validation_agent import (
    ValidationResult,
    validate_analysis,
    validate_analysis_dict,
    validate_lineage_data,
    validate_preprocessed_lineage,
    validate_report_outputs,
    validate_request_payload,
)
from shared.tools.checkpoint_manager import CheckpointManager, CheckpointDecision
from shared.tools.guardrail_engine import GuardrailEngine, GuardrailViolation, GuardrailRule


class WorkflowState(str, Enum):
    RECEIVED = "RECEIVED"
    VALIDATING_REQUEST = "VALIDATING_REQUEST"
    SELECTING_TABLE = "SELECTING_TABLE"
    INGESTING_LINEAGE = "INGESTING_LINEAGE"
    VALIDATING_LINEAGE = "VALIDATING_LINEAGE"
    PREPROCESSING_LINEAGE = "PREPROCESSING_LINEAGE"
    VALIDATING_PREPROCESSING = "VALIDATING_PREPROCESSING"
    ANALYZING_WITH_LLM = "ANALYZING_WITH_LLM"
    VALIDATING_OUTPUT = "VALIDATING_OUTPUT"
    GENERATING_FALLBACK_ANALYSIS = "GENERATING_FALLBACK_ANALYSIS"
    GENERATING_REPORT = "GENERATING_REPORT"
    VALIDATING_REPORT = "VALIDATING_REPORT"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_WARNINGS = "COMPLETED_WITH_WARNINGS"
    FAILED = "FAILED"
    AWAITING_HUMAN_REVIEW = "AWAITING_HUMAN_REVIEW"
    HUMAN_APPROVED = "HUMAN_APPROVED"
    HUMAN_REJECTED = "HUMAN_REJECTED"
    GUARDRAIL_VIOLATION_DETECTED = "GUARDRAIL_VIOLATION_DETECTED"


@dataclass
class LineageWorkflowRequest:
    project_id: str
    location: str = "us-central1"
    llm_location: str | None = None
    dataset: str | None = None
    table: str | None = None
    model: str = "gemini-2.5-pro"
    alternate_models: list[str] = field(default_factory=list)
    lineage_file: str | None = None
    fallback_lineage_file: str | None = None
    save_lineage: str | None = None
    output_md: str = "Attestation_Pack.md"
    output_pdf: str = "Attestation_Pack_opt1.pdf"
    run_id: str = field(default_factory=lambda: uuid4().hex)
    max_retries: int = 2
    max_chunk_chars: int = 45000
    # FIX (output-token truncation): raised from 8192 → 32768.
    # At Gemini's ~2.5 chars/token JSON tokenization rate, 8192 tokens ≈ 20K chars —
    # exactly where the 3-attempt run on 2026-05-25 truncated (21231/20869/16850 chars).
    # 32768 tokens ≈ 82K chars of output — sufficient for the most verbose 9-table analysis.
    # Gemini 2.5 Pro max is 65536 tokens; increase further if future runs still truncate.
    max_output_tokens: int = 32768
    generate_pdf: bool = True
    allow_partial: bool = True
    debug_log_path: str | None = None
    capture_llm_payloads: bool = True
    domain_context_file: str | None = None
    domain_context: str = ""
    report_template: str = "audit_attestation"
    # HITL: enable per-request so the global orchestrator singleton handles both modes
    enable_hitl: bool = False

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "LineageWorkflowRequest":
        cleaned = {key: value for key, value in payload.items() if value is not None}
        if isinstance(cleaned.get("alternate_models"), str):
            cleaned["alternate_models"] = [
                model.strip() for model in cleaned["alternate_models"].split(",") if model.strip()
            ]
        request = cls(**cleaned)
        validation = validate_request_payload(request)
        if not validation.valid:
            raise ValueError("; ".join(validation.errors))
        return request


@dataclass
class LineageWorkflowResult:
    run_id: str
    state: WorkflowState
    markdown_path: str | None = None
    pdf_path: str | None = None
    attempts: int = 0
    history: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    debug_log_path: str | None = None
    error: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    lineage_table_count: int = 0
    lineage_data: dict[str, Any] | None = None
    analysis: dict[str, Any] | None = None


class LineageOrchestrator:
    def __init__(
        self,
        state_store: InMemoryStateStore | None = None,
        checkpoint_dir: str = "checkpoints",
        guardrails_file: str = "guardrails/rules.yaml",
    ) -> None:
        """
        Initialize the orchestrator with config only.
        Guardrail engine and checkpoint manager are created lazily per run()
        call so HITL can be toggled per-request without reinstantiating the
        orchestrator singleton.
        """
        self.state_store = state_store or InMemoryStateStore()
        self._checkpoint_dir = checkpoint_dir
        self._guardrails_file = guardrails_file

    def run(self, request: LineageWorkflowRequest) -> LineageWorkflowResult:
        warnings: list[str] = []
        attempts = 0
        _lineage_table_count = 0
        run_start_utc = datetime.now(timezone.utc).isoformat()

        # --- Lazy engine creation: per-run, not per-instance ---
        # Guardrail engine: only if the rules file actually exists on disk.
        guardrail_engine: GuardrailEngine | None = (
            GuardrailEngine(self._guardrails_file)
            if Path(self._guardrails_file).exists()
            else None
        )
        # Checkpoint manager: only if HITL is enabled for this request.
        checkpoint_manager: CheckpointManager | None = (
            CheckpointManager(self._checkpoint_dir)
            if request.enable_hitl
            else None
        )

        self._init_debug_log(request)
        self._record(request, WorkflowState.RECEIVED, "Workflow request received.", workflow_request=asdict(request))

        try:
            self._validate_step(
                request,
                WorkflowState.VALIDATING_REQUEST,
                "request",
                lambda: validate_request_payload(request),
                warnings,
            )

            selected = self._run_agent(
                request,
                WorkflowState.SELECTING_TABLE,
                "Table selector agent",
                lambda: select_table(
                    project_id=request.project_id,
                    dataset=request.dataset,
                    table=request.table,
                    lineage_file=request.lineage_file,
                ),
                fallback=lambda exc: None if request.lineage_file else self._raise(exc),
                warnings=warnings,
            )
            if selected:
                self._record(request, WorkflowState.SELECTING_TABLE, "Table selected.", selected_table=asdict(selected))

            lineage_data = self._run_agent(
                request,
                WorkflowState.INGESTING_LINEAGE,
                "Data ingestion agent",
                lambda: ingest_lineage(
                    project_id=request.project_id,
                    location=request.location,
                    dataset=request.dataset or "",
                    table=request.table or "",
                    lineage_file=request.lineage_file,
                    save_lineage=request.save_lineage,
                ),
                fallback=lambda exc: self._load_fallback_lineage(request, exc),
                warnings=warnings,
            )
            _lineage_nodes: set[str] = set()
            for _le in lineage_data.get("lineage", []):
                if isinstance(_le, dict):
                    for _lk in ("source", "target"):
                        _lv = _le.get(_lk)
                        if isinstance(_lv, str):
                            _lineage_nodes.add(_lv)
            _lineage_table_count = len(_lineage_nodes)
            self._debug(
                request,
                "lineage_ingested",
                table=lineage_data.get("table"),
                lineage_edge_count=len(lineage_data.get("lineage", [])),
                lineage_table_count=_lineage_table_count,
                column_count=len(lineage_data.get("columns", [])),
                lineage_data=lineage_data,
            )

            self._validate_step(
                request,
                WorkflowState.VALIDATING_LINEAGE,
                "lineage_data",
                lambda: validate_lineage_data(lineage_data),
                warnings,
            )

            # ── Guardrails (always runs if rules file exists, lineage data shape) ──
            # Called ONCE here on lineage_data — the correct shape for context extraction.
            # Not called again on analysis output (different shape, different purpose).
            if guardrail_engine:
                lineage_data = self._apply_guardrails(
                    lineage_data, warnings, guardrail_engine, request
                )

            # ── CHECKPOINT 1: Post-Ingestion (only if HITL enabled) ─────────────
            # Human reviews: tables discovered, edge count, metadata completeness.
            # Actions: APPROVE / REJECT / EDIT / ADD_GUARDRAIL
            if request.enable_hitl and checkpoint_manager:
                lineage_data = self._hitl_checkpoint(
                    request, "post_ingestion", lineage_data, warnings, checkpoint_manager, guardrail_engine
                )

            preprocessed = self._run_agent(
                request,
                WorkflowState.PREPROCESSING_LINEAGE,
                "Preprocessing agent",
                lambda: preprocess_lineage(lineage_data, max_chunk_chars=request.max_chunk_chars),
                fallback=lambda exc: fixed_size_preprocess_fallback(
                    lineage_data,
                    max_chunk_chars=request.max_chunk_chars,
                ),
                warnings=warnings,
            )

            self._validate_step(
                request,
                WorkflowState.VALIDATING_PREPROCESSING,
                "preprocessing",
                lambda: validate_preprocessed_lineage(preprocessed),
                warnings,
            )

            # ── P2 Issues 5 & 6: inject pre-computed DAG analysis + freshness metrics ──
            # Must run AFTER preprocessing validation and BEFORE the LLM call so the
            # enrichment data is available in the prompt.
            preprocessed = self._enrich_preprocessed(
                preprocessed, lineage_data, run_start_utc, request, warnings
            )

            analysis, attempts = self._run_analysis_with_recovery(request, preprocessed, lineage_data, warnings)
            self._debug(request, "analysis_selected", analysis=analysis)

            # ── P1 Issue 3: override ALL LLM-generated timestamps ────────────────────
            # Step 1: replace metadata.analysis_timestamp with the authoritative value.
            # Step 2: redact any other ISO datetime strings the LLM may have generated
            #         inside risk rationales, anomaly descriptions, etc.
            _sanitize_analysis_timestamps(analysis, run_start_utc)
            self._debug(
                request,
                "timestamp_injected",
                analysis_timestamp=run_start_utc,
                sanitization_applied=True,
            )

            # ── CHECKPOINT 2: Post-Analysis (only if HITL enabled) ───────────────
            # Human reviews: risk assessments, recommendations, anomalies
            # before the final report is generated.
            # Actions: APPROVE / REJECT / EDIT / ADD_GUARDRAIL
            if request.enable_hitl and checkpoint_manager:
                analysis = self._hitl_checkpoint(
                    request, "post_analysis", analysis, warnings, checkpoint_manager, guardrail_engine
                )

            report_paths = self._run_agent(
                request,
                WorkflowState.GENERATING_REPORT,
                "Report generation agent",
                lambda: generate_reports(
                    analysis,
                    lineage_data,
                    output_md=request.output_md,
                    output_pdf=request.output_pdf,
                    generate_pdf=request.generate_pdf,
                    report_template=request.report_template,
                ),
                fallback=lambda exc: self._generate_markdown_only_report(request, analysis, lineage_data, exc),
                warnings=warnings,
            )

            if report_paths.get("report_fallback_error"):
                warnings.append(
                    "PDF generation failed; Markdown report was preserved instead: "
                    f"{report_paths['report_fallback_error']}"
                )

            final_state = WorkflowState.COMPLETED_WITH_WARNINGS if warnings else WorkflowState.COMPLETED
            self._record(request, final_state, "Workflow completed.", warnings=warnings, **report_paths)
            return LineageWorkflowResult(
                run_id=request.run_id,
                state=final_state,
                markdown_path=report_paths["markdown_path"],
                pdf_path=report_paths["pdf_path"],
                attempts=attempts,
                history=self.state_store.history(request.run_id),
                warnings=warnings,
                debug_log_path=self._debug_log_path(request),
                created_at=run_start_utc,
                lineage_table_count=_lineage_table_count,
                lineage_data=lineage_data,
                analysis=analysis,
            )
        except Exception as exc:
            self._record(request, WorkflowState.FAILED, str(exc), warnings=warnings)
            return LineageWorkflowResult(
                run_id=request.run_id,
                state=WorkflowState.FAILED,
                history=self.state_store.history(request.run_id),
                warnings=warnings,
                debug_log_path=self._debug_log_path(request),
                error=str(exc),
                created_at=run_start_utc,
                lineage_table_count=_lineage_table_count,
            )

    # ──────────────────────────────────────────────────────────────────────────
    # HITL checkpoint
    # ──────────────────────────────────────────────────────────────────────────

    def _hitl_checkpoint(
        self,
        request: LineageWorkflowRequest,
        checkpoint_name: str,
        data: Dict[str, Any],
        warnings: list[str],
        checkpoint_manager: CheckpointManager,
        guardrail_engine: GuardrailEngine | None,
    ) -> Dict[str, Any]:
        """
        Pause the workflow for human review.

        Writes a checkpoint JSON file, then polls (every 2 s) until a human
        saves a decision via approve_checkpoint.py or any other means that
        writes to the file.  Times out after 1 hour and auto-approves.
        """
        self._record(
            request,
            WorkflowState.AWAITING_HUMAN_REVIEW,
            f"Checkpoint '{checkpoint_name}' — waiting for human review.",
        )

        checkpoint_id = checkpoint_manager.create_checkpoint(request.run_id, checkpoint_name, data)
        checkpoint_file = Path(self._checkpoint_dir) / f"{checkpoint_id}.json"

        print(
            f"\n[HITL] Workflow paused at checkpoint: {checkpoint_name}\n"
            f"       Review file : {checkpoint_file.resolve()}\n"
            f"       Approve via : python approve_checkpoint.py approve {checkpoint_id}\n"
            f"       Reject via  : python approve_checkpoint.py reject {checkpoint_id} \"reason\"\n"
        )

        self._debug(request, "checkpoint_created", checkpoint_id=checkpoint_id, checkpoint_name=checkpoint_name)

        try:
            decision = checkpoint_manager.wait_for_decision(checkpoint_id, timeout=3600)
        except TimeoutError:
            warning = f"Checkpoint '{checkpoint_name}' timed out after 1 hour — auto-approving."
            warnings.append(warning)
            self._record(request, WorkflowState.HUMAN_APPROVED, warning)
            return data

        self._debug(
            request,
            "checkpoint_decision_received",
            checkpoint_id=checkpoint_id,
            action=decision.action,
            user=decision.user_email,
        )

        if decision.action == "APPROVE":
            self._record(
                request,
                WorkflowState.HUMAN_APPROVED,
                f"Approved at '{checkpoint_name}'.",
                user=decision.user_email,
                justification=decision.justification,
            )
            return data

        if decision.action == "REJECT":
            self._record(
                request,
                WorkflowState.HUMAN_REJECTED,
                f"Rejected at '{checkpoint_name}'.",
                user=decision.user_email,
                justification=decision.justification,
            )
            raise ValueError(
                f"Workflow rejected by {decision.user_email} at '{checkpoint_name}': "
                f"{decision.justification or 'No reason provided'}"
            )

        if decision.action == "EDIT":
            if decision.edits:
                data.update(decision.edits)
                warnings.append(f"Data modified by {decision.user_email} at '{checkpoint_name}'.")
            self._record(
                request,
                WorkflowState.HUMAN_APPROVED,
                f"Edited at '{checkpoint_name}'.",
                user=decision.user_email,
                edits=decision.edits,
            )
            return data

        if decision.action == "ADD_GUARDRAIL":
            if decision.new_guardrail and guardrail_engine:
                rule = GuardrailRule(**decision.new_guardrail)
                guardrail_engine.add_rule(rule)
                warnings.append(f"New guardrail '{rule.name}' added by {decision.user_email}.")
                # Re-evaluate with new rule — only meaningful on lineage data shape.
                data = self._apply_guardrails(data, warnings, guardrail_engine, request)
            self._record(
                request,
                WorkflowState.HUMAN_APPROVED,
                f"Guardrail added at '{checkpoint_name}'.",
                user=decision.user_email,
                guardrail=decision.new_guardrail,
            )
            return data

        # Unknown action — treat as approval to avoid blocking the workflow.
        warnings.append(f"Unknown checkpoint action '{decision.action}' — treating as approval.")
        return data

    # ──────────────────────────────────────────────────────────────────────────
    # Guardrails
    # ──────────────────────────────────────────────────────────────────────────

    def _apply_guardrails(
        self,
        data: Dict[str, Any],
        warnings: list[str],
        guardrail_engine: GuardrailEngine,
        request: LineageWorkflowRequest | None = None,
    ) -> Dict[str, Any]:
        """
        Evaluate guardrail rules against lineage_data.

        Called ONCE after ingestion with the lineage data dict — the shape
        that _build_guardrail_context expects (table, lineage, metadata keys).
        Returns data unchanged; raises ValueError only for BLOCK violations.
        """
        context = self._build_guardrail_context(data)

        if request:
            self._debug(
                request,
                "guardrail_evaluation_started",
                enabled_rules=guardrail_engine.get_enabled_count(),
                context_keys=list(context.keys()),
                table_name=context.get("table_name"),
                lineage_edge_count=context.get("lineage_edge_count"),
            )

        violations = guardrail_engine.evaluate(context)

        if not violations:
            if request:
                self._debug(request, "guardrail_evaluation_passed", message="No violations.")
            return data

        if request:
            self._debug(
                request,
                "guardrail_violations_detected",
                violation_count=len(violations),
                violations=[
                    {"rule_id": v.rule_id, "rule_name": v.rule_name,
                     "severity": v.severity, "action": v.action, "message": v.message}
                    for v in violations
                ],
            )
            self._record(
                request,
                WorkflowState.GUARDRAIL_VIOLATION_DETECTED,
                f"Detected {len(violations)} guardrail violation(s).",
                violations=[v.message for v in violations],
            )

        conflicts = guardrail_engine.get_conflicting_rules(violations)
        for entity, entity_violations in conflicts:
            conflict_details = ", ".join(f"{v.rule_name} ({v.action})" for v in entity_violations)
            warnings.append(f"Conflicting guardrail rules on '{entity}': {conflict_details}")

        block_violations = [v for v in violations if v.action == "BLOCK"]
        approval_violations = [v for v in violations if v.action == "REQUIRE_APPROVAL"]
        warn_violations = [v for v in violations if v.action == "WARN"]

        if block_violations:
            raise ValueError(
                "Guardrail BLOCKED workflow:\n"
                + "\n".join(f"  - {v.message}" for v in block_violations)
            )

        for v in approval_violations:
            warnings.append(f"Guardrail requires approval [{v.severity}]: {v.message}")

        for v in warn_violations:
            warnings.append(f"Guardrail warning [{v.severity}]: {v.message}")

        return data

    def _build_guardrail_context(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Build a flat context dict from lineage_data for guardrail rule evaluation.

        Expects the lineage_data shape: keys 'table', 'lineage', 'metadata', 'columns'.
        """
        table_raw = data.get("table", {})
        if isinstance(table_raw, str):
            table_name = table_raw
            table_info: Dict[str, Any] = {}
        else:
            table_name = table_raw.get("name", "")
            table_info = table_raw

        lineage: list = data.get("lineage", [])
        lineage_edge_count = len(lineage)

        downstream_targets: set[str] = set()
        upstream_sources: set[str] = set()
        for edge in lineage:
            if isinstance(edge, dict):
                src = edge.get("source")
                tgt = edge.get("target")
                if src == table_name and tgt:
                    downstream_targets.add(tgt)
                if tgt == table_name and src:
                    upstream_sources.add(src)

        metadata: Dict[str, Any] = data.get("metadata", {})
        num_rows = table_info.get("num_rows") or metadata.get("num_rows") or metadata.get("row_count") or 0
        environment = (
            table_info.get("environment")
            or metadata.get("environment")
            or metadata.get("env")
            or "unknown"
        )

        return {
            "table_name": table_name,
            "table_num_rows": num_rows,
            "table_environment": environment,
            "table_contains_pii": table_info.get("contains_pii", metadata.get("contains_pii", False)),
            "table_criticality": table_info.get("criticality", metadata.get("criticality", "MEDIUM")),
            "table_hours_since_update": table_info.get("hours_since_update", metadata.get("hours_since_update", 0)),
            "table_downstream_count": len(downstream_targets),
            "table_upstream_count": len(upstream_sources),
            "table_has_backup": table_info.get("has_backup", metadata.get("has_backup", False)),
            "lineage_edge_count": lineage_edge_count,
            "metadata": metadata,
            "table": table_info,
            "lineage": lineage,
            "data": data,
        }

    # ──────────────────────────────────────────────────────────────────────────
    # LLM analysis with retry/recovery
    # ──────────────────────────────────────────────────────────────────────────

    def _run_analysis_with_recovery(
        self,
        request: LineageWorkflowRequest,
        preprocessed: dict[str, Any],
        lineage_data: dict[str, Any],
        warnings: list[str],
    ) -> tuple[dict[str, Any], int]:
        correction = None
        validation_errors: list[str] = []
        models = [request.model] + [m for m in request.alternate_models if m != request.model]
        attempts = 0

        _domain_context = request.domain_context.strip()
        if not _domain_context and request.domain_context_file:
            try:
                _domain_context = Path(request.domain_context_file).read_text(encoding="utf-8")
            except Exception as _dc_err:
                warnings.append(f"Could not load domain context file '{request.domain_context_file}': {_dc_err}")

        for model_name in models:
            for attempt in range(1, request.max_retries + 2):
                attempts += 1
                self._record(
                    request,
                    WorkflowState.ANALYZING_WITH_LLM,
                    "Calling LLM analysis agent.",
                    model=model_name,
                    attempt=attempt,
                )

                subject = self._analysis_subject(preprocessed, attempt)
                try:
                    built_prompt: str | None = None
                    try:
                        built_prompt = build_analysis_prompt(subject, correction=correction, domain_context=_domain_context)
                    except Exception as prompt_error:
                        self._debug(request, "llm_analysis_prompt_build_error", model=model_name, attempt=attempt, error=str(prompt_error))

                    self._debug(
                        request,
                        "llm_analysis_request",
                        model=model_name,
                        location=request.llm_location or request.location,
                        attempt=attempt,
                        prompt=(built_prompt or "[prompt build failed]") if request.capture_llm_payloads else "[payload capture disabled]",
                    )
                    raw_response = analyze_lineage(
                        subject,
                        project_id=request.project_id,
                        location=request.llm_location or request.location,
                        model_name=model_name,
                        max_output_tokens=request.max_output_tokens,
                        correction=correction,
                        _prebuilt_prompt=built_prompt,
                    )
                    self._debug(
                        request,
                        "llm_analysis_response",
                        model=model_name,
                        location=request.llm_location or request.location,
                        attempt=attempt,
                        response_chars=len(raw_response),
                        response=raw_response if request.capture_llm_payloads else "[payload capture disabled]",
                    )
                except Exception as exc:
                    self._debug(request, "llm_analysis_error", model=model_name, attempt=attempt, error=str(exc))
                    validation_errors = [f"LLM analysis call failed: {exc}"]
                    self._record(request, WorkflowState.ANALYZING_WITH_LLM, "LLM analysis failed; retrying.", model=model_name, attempt=attempt, error=str(exc))
                    correction = self._build_retry_instruction(validation_errors)
                    continue

                validation = validate_analysis(raw_response, lineage_data)
                self._debug(
                    request,
                    "analysis_validation_result",
                    model=model_name,
                    attempt=attempt,
                    valid=validation.valid,
                    errors=validation.errors,
                    warnings=validation.warnings,
                    parsed_analysis=validation.analysis,
                )
                self._record(
                    request,
                    WorkflowState.VALIDATING_OUTPUT,
                    "Validating LLM analysis output.",
                    model=model_name,
                    attempt=attempt,
                    valid=validation.valid,
                    errors=validation.errors,
                    warnings=validation.warnings,
                )
                warnings.extend(validation.warnings)

                if validation.valid and validation.analysis:
                    return validation.analysis, attempts

                validation_errors = validation.errors
                correction = self._build_retry_instruction(validation_errors)

        if request.allow_partial:
            warnings.append("LLM analysis could not be validated; generated deterministic partial analysis.")
            self._record(request, WorkflowState.GENERATING_FALLBACK_ANALYSIS, "Generating partial deterministic analysis.", errors=validation_errors)
            analysis = self._fallback_analysis(lineage_data, validation_errors)
            validation = validate_analysis_dict(analysis, lineage_data)
            if validation.valid:
                return analysis, attempts

        raise ValueError(f"LLM output failed validation after {attempts} attempts: {validation_errors}")

    # ──────────────────────────────────────────────────────────────────────────
    # Internal helpers (unchanged from original)
    # ──────────────────────────────────────────────────────────────────────────

    def _validate_step(
        self,
        request: LineageWorkflowRequest,
        state: WorkflowState,
        step_name: str,
        validator: Callable[[], ValidationResult],
        warnings: list[str],
    ) -> None:
        result = validator()
        self._record(request, state, f"Validated {step_name}.", valid=result.valid, errors=result.errors, warnings=result.warnings)
        warnings.extend(result.warnings)
        if not result.valid:
            raise ValueError(f"{step_name} validation failed: {result.errors}")

    def _run_agent(
        self,
        request: LineageWorkflowRequest,
        state: WorkflowState,
        agent_name: str,
        action: Callable[[], Any],
        fallback: Callable[[Exception], Any],
        warnings: list[str],
    ) -> Any:
        try:
            self._record(request, state, f"Starting {agent_name}.")
            result = action()
            self._record(request, state, f"{agent_name} completed.")
            return result
        except Exception as exc:
            warning = f"{agent_name} failed; attempting fallback: {exc}"
            warnings.append(warning)
            self._record(request, state, warning)
            result = fallback(exc)
            self._record(request, state, f"{agent_name} fallback completed.")
            return result

    def _load_fallback_lineage(self, request: LineageWorkflowRequest, original_error: Exception) -> dict[str, Any]:
        if not request.fallback_lineage_file:
            raise original_error
        from shared.tools.data_agent import load_lineage_from_file
        return load_lineage_from_file(request.fallback_lineage_file)

    def _generate_markdown_only_report(
        self,
        request: LineageWorkflowRequest,
        analysis: dict[str, Any],
        lineage_data: dict[str, Any],
        original_error: Exception,
    ) -> dict[str, str | None]:
        try:
            from attestation import generate_markdown
            content = generate_markdown(analysis, lineage_raw=lineage_data)
            fallback_error = str(original_error)
        except Exception as markdown_error:
            content = self._minimal_markdown_report(analysis, lineage_data, original_error, markdown_error)
            fallback_error = f"{original_error}; minimal Markdown fallback used after: {markdown_error}"

        Path(request.output_md).write_text(content, encoding="utf-8")
        return {
            "markdown_path": str(Path(request.output_md).resolve()),
            "pdf_path": None,
            "report_fallback_error": fallback_error,
        }

    @staticmethod
    def _analysis_subject(preprocessed: dict[str, Any], attempt: int) -> dict[str, Any]:
        chunks = preprocessed.get("chunks", [])
        if attempt <= 1 or len(chunks) <= 1:
            # First attempt — pass the full preprocessed dict (includes lineage_tables_metadata,
            # precomputed_dag_analysis, precomputed_freshness from _enrich_preprocessed).
            return preprocessed
        chunk = chunks[min(attempt - 2, len(chunks) - 1)]
        # FIX P1-ISSUE-1 (retry path): lineage_tables_metadata was previously dropped here.
        # It must be carried forward on every retry so the LLM always has per-table metadata.
        # FIX P2-ISSUES-5-6: also carry precomputed enrichments on retries.
        return {
            "table": preprocessed.get("table"),
            "metadata": preprocessed.get("metadata", {}),
            "columns": preprocessed.get("columns", []),
            # FIXED: was missing on retry attempts — caused metadata loss after first attempt
            "lineage_tables_metadata": preprocessed.get("lineage_tables_metadata", {}),
            # FIXED: preserve enrichments on retries
            "precomputed_dag_analysis": preprocessed.get("precomputed_dag_analysis", {}),
            "precomputed_freshness": preprocessed.get("precomputed_freshness", {}),
            "lineage": chunk.get("lineage", []),
            "chunk_context": {
                "chunk_count": len(chunks),
                "current_chunk": min(attempt - 1, len(chunks)),
                "fallback_reason": "Retrying with smaller lineage chunk.",
            },
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Pre-computed enrichment injection (P2 Issues 5 & 6)
    # ──────────────────────────────────────────────────────────────────────────

    def _enrich_preprocessed(
        self,
        preprocessed: dict[str, Any],
        lineage_data: dict[str, Any],
        run_start_utc: str,
        request: "LineageWorkflowRequest",
        warnings: list[str],
    ) -> dict[str, Any]:
        """Inject pre-computed DAG analysis and freshness metrics into the
        preprocessed dict before the LLM call.

        These enrichments allow the LLM to use correct server-computed values
        rather than constructing DAG chains itself (which it does incorrectly by
        flattening branches into linear paths) or computing freshness from raw
        timestamps (which it cannot do without knowing the current time).

        Failures in either enrichment are non-fatal: a warning is recorded and the
        pipeline continues without that enrichment.

        Args:
            preprocessed:   Output of preprocess_lineage() — mutated in place.
            lineage_data:   Original lineage data (used as source for DAG + freshness).
            run_start_utc:  Workflow start time as ISO string (used as freshness ref).
            request:        Current workflow request (for debug logging).
            warnings:       Mutable warning list to append non-fatal issues.

        Returns:
            The mutated preprocessed dict with new keys added.
        """
        from shared.tools.graph_utils import compute_dag_analysis
        from shared.tools.freshness_calculator import compute_freshness_metrics

        # ── DAG analysis ──────────────────────────────────────────────────────
        try:
            dag = compute_dag_analysis(lineage_data)
            preprocessed["precomputed_dag_analysis"] = dag
            self._debug(
                request,
                "dag_analysis_computed",
                total_paths=dag.get("total_paths"),
                node_count=dag.get("node_count"),
                edge_count=dag.get("edge_count"),
                fan_out_count=len(dag.get("fan_out_nodes", [])),
                fan_in_count=len(dag.get("fan_in_nodes", [])),
                critical_chain_count=len(dag.get("critical_chains", [])),
            )
        except Exception as exc:
            msg = f"DAG pre-computation failed (non-fatal): {exc}"
            warnings.append(msg)
            log.warning(msg)
            self._debug(request, "dag_analysis_error", error=str(exc))

        # ── Freshness metrics ─────────────────────────────────────────────────
        try:
            freshness = compute_freshness_metrics(lineage_data, run_start_utc)
            preprocessed["precomputed_freshness"] = freshness
            self._debug(
                request,
                "freshness_computed",
                reference_time=freshness.get("reference_time"),
                stale_count=freshness.get("stale_count"),
                total_count=freshness.get("total_count"),
                stale_tables=freshness.get("stale_tables"),
                stalest_table=freshness.get("stalest_table"),
            )
        except Exception as exc:
            msg = f"Freshness pre-computation failed (non-fatal): {exc}"
            warnings.append(msg)
            log.warning(msg)
            self._debug(request, "freshness_error", error=str(exc))

        return preprocessed

    @staticmethod
    def _fallback_analysis(lineage_data: dict[str, Any], errors: list[str]) -> dict[str, Any]:
        table = lineage_data.get("table", "")
        lineage = lineage_data.get("lineage", [])
        nodes = sorted(
            {
                node
                for edge in lineage
                if isinstance(edge, dict)
                for node in (edge.get("source"), edge.get("target"))
                if isinstance(node, str)
            }
        )
        if table and table not in nodes:
            nodes.append(table)

        downstream: dict[str, list[str]] = {}
        upstream: dict[str, list[str]] = {}
        for edge in lineage:
            if not isinstance(edge, dict):
                continue
            source = edge.get("source")
            target = edge.get("target")
            if isinstance(source, str) and isinstance(target, str):
                downstream.setdefault(source, []).append(target)
                upstream.setdefault(target, []).append(source)

        return {
            "summary": {
                "total_nodes": len(nodes),
                "total_edges": len(lineage),
                "pipeline_stages": max(1, len(nodes)),
                "overall_health": "At Risk" if errors else "Healthy",
                "top_observations": [
                    "Generated by deterministic fallback because LLM analysis did not pass validation.",
                    f"Primary table: {table or 'unknown'}",
                ],
            },
            "key_components": {
                "source_systems": [{"name": node, "description": "Detected upstream node.", "type": "lineage_node"} for node in nodes if node not in upstream][:10],
                "transformation_layers": [],
                "output_layers": [{"name": node, "description": "Detected downstream node.", "consumers": downstream.get(node, [])} for node in nodes if node in downstream][:10],
            },
            "dependency_analysis": {
                "critical_chains": [
                    {
                        "chain_id": "CC-FALLBACK-01",
                        "nodes": [edge.get("source"), edge.get("target")],
                        "description": "Representative lineage edge from deterministic fallback.",
                    }
                    for edge in lineage[:1]
                    if isinstance(edge, dict)
                ],
                "highest_fanout_nodes": [
                    {"node": node, "downstream_count": len(targets), "dependents": targets}
                    for node, targets in sorted(downstream.items(), key=lambda item: len(item[1]), reverse=True)[:5]
                ],
                "highest_fanin_nodes": [
                    {"node": node, "upstream_count": len(sources), "sources": sources}
                    for node, sources in sorted(upstream.items(), key=lambda item: len(item[1]), reverse=True)[:5]
                ],
            },
            "risk_assessment": [
                {
                    "risk_id": "R-FALLBACK-01",
                    "risk_type": "Analysis Validation",
                    "affected_nodes": [table] if table else [],
                    "severity": "Medium",
                    "rationale": "LLM output failed validation or execution.",
                    "mitigation": "Review workflow history and rerun with smaller chunks or alternate model.",
                }
            ],
            "optimization_opportunities": [],
            "anomalies": [
                {
                    "anomaly_id": "A-FALLBACK-01",
                    "type": "Partial Analysis",
                    "location": table,
                    "description": LineageOrchestrator._plain_text("; ".join(errors))[:500],
                    "resolution": "Manual review recommended.",
                }
            ],
            "impact_analysis": (
                [
                    {
                        "node": table,
                        "criticality": "Medium",
                        "downstream_dependents": downstream.get(table, []),
                        "blast_radius": "Fallback blast radius based only on explicit lineage edges.",
                        "mitigation": "Validate with full LLM analysis when available.",
                    }
                ]
                if table
                else []
            ),
            "recommendations": [
                {
                    "priority": "P2",
                    "title": "Review partial lineage report",
                    "description": "The workflow completed with deterministic fallback output.",
                    "linked_risks": ["R-FALLBACK-01"],
                    "linked_opportunities": [],
                    "effort": "Low",
                    "impact": "Medium",
                }
            ],
            "metadata": {
                "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
                "analysis_goals": ["Partial fallback lineage analysis"],
                "lineage_tool_source": "Deterministic Orchestrator Fallback",
            },
        }

    @staticmethod
    def _minimal_markdown_report(
        analysis: dict[str, Any],
        lineage_data: dict[str, Any],
        original_error: Exception,
        markdown_error: Exception,
    ) -> str:
        return "\n".join(
            [
                "# Lineage Analysis Report",
                "",
                "> Minimal fallback report generated by orchestrator.",
                "",
                "## Report Generation Warning",
                "",
                f"- Primary report/PDF generation error: `{LineageOrchestrator._plain_text(str(original_error))}`",
                f"- Markdown template fallback error: `{LineageOrchestrator._plain_text(str(markdown_error))}`",
                "",
                "## Summary",
                "",
                f"- Table: `{lineage_data.get('table', 'unknown')}`",
                f"- Overall health: `{analysis.get('summary', {}).get('overall_health', 'Unknown')}`",
                f"- Total lineage edges: `{len(lineage_data.get('lineage', []))}`",
                "",
                "## Notes",
                "",
                "The orchestrator preserved a report artifact even though the normal report agent failed.",
                "",
            ]
        )

    def _record(self, request: LineageWorkflowRequest, state: WorkflowState, message: str, **detail: Any) -> None:
        self.state_store.record(request.run_id, state.value, message, **detail)
        self._debug(request, "state_transition", state=state.value, message=message, detail=detail)

    def _init_debug_log(self, request: LineageWorkflowRequest) -> None:
        path = Path(self._debug_log_path(request))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
        self._debug(request, "debug_log_started", run_id=request.run_id, path=str(path.resolve()))

    @staticmethod
    def _debug_log_path(request: LineageWorkflowRequest) -> str:
        if request.debug_log_path:
            return request.debug_log_path
        return f"workflow_debug_{request.run_id}.jsonl"

    def _debug(self, request: LineageWorkflowRequest, event: str, **payload: Any) -> None:
        path = Path(self._debug_log_path(request))
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": request.run_id,
            "event": event,
            **payload,
        }
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str, ensure_ascii=False) + "\n")

    @staticmethod
    def _plain_text(value: str) -> str:
        return (
            value.replace("<", "[")
            .replace(">", "]")
            .replace("&", "and")
            .replace("\n", " ")
            .replace("\r", " ")
        )

    @staticmethod
    def _build_retry_instruction(errors: list[str]) -> str:
        prompt_file = Path(list(prompts_path)[0]) / "validation_retry_prompt.txt"
        template = prompt_file.read_text(encoding="utf-8")
        return template.format(validation_errors="\n".join(f"- {error}" for error in errors))

    @staticmethod
    def _raise(exc: Exception) -> None:
        raise exc


