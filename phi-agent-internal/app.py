"""Attestation Pack Generator — Streamlit frontend."""
from __future__ import annotations

import base64
import json
import os
import re
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue
from uuid import uuid4

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from shared.tools.lineage_visualization import build_visualization_payload

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Attestation Pack Generator",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={"About": "Attestation Pack Generator — Data Lineage Intelligence"},
)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, system-ui, sans-serif;
}
[data-testid="stSidebar"] { border-right: 1px solid rgba(100,116,139,.12); }
footer { visibility: hidden; }

/* Section labels */
.sec-label {
    font-size: 11px; font-weight: 700; text-transform: uppercase;
    letter-spacing: 1px; opacity: .45; margin-bottom: 6px; margin-top: 16px;
}

/* ── Dashboard cards ─────────────────────────────────────────────────────── */
.dash-grid {
    display: grid; grid-template-columns: repeat(6, 1fr);
    gap: 12px; margin: 0 0 24px 0;
}
@media (max-width: 1100px) { .dash-grid { grid-template-columns: repeat(3, 1fr); } }
@media (max-width: 700px)  { .dash-grid { grid-template-columns: repeat(2, 1fr); } }
.dash-card {
    background: rgba(99,102,241,.06); border: 1px solid rgba(99,102,241,.15);
    border-radius: 10px; padding: 14px 18px;
}
.dash-card.success { background: rgba(16,185,129,.06); border-color: rgba(16,185,129,.2); }
.dash-card.danger  { background: rgba(239,68,68,.06);  border-color: rgba(239,68,68,.2); }
.dash-card.neutral { background: rgba(100,116,139,.05); border-color: rgba(100,116,139,.15); }
.dash-card.orange  { background: rgba(245,158,11,.06);  border-color: rgba(245,158,11,.2); }
.dash-num   { font-size: 28px; font-weight: 700; line-height: 1.15; }
.dash-label { font-size: 11px; opacity: .5; font-weight: 600; margin-top: 5px;
              text-transform: uppercase; letter-spacing: .6px; }
.dash-sub   { font-size: 12px; opacity: .45; margin-top: 2px; }

/* ── Status badges ───────────────────────────────────────────────────────── */
.badge {
    display: inline-flex; align-items: center; gap: 4px;
    padding: 3px 10px; border-radius: 99px;
    font-size: 12px; font-weight: 600; letter-spacing: .2px; white-space: nowrap;
}
.badge-success { background: rgba(16,185,129,.12); color: #10b981; border: 1px solid rgba(16,185,129,.25); }
.badge-warning { background: rgba(245,158,11,.12);  color: #f59e0b; border: 1px solid rgba(245,158,11,.25); }
.badge-error   { background: rgba(239,68,68,.12);   color: #ef4444; border: 1px solid rgba(239,68,68,.25); }
.badge-running { background: rgba(99,102,241,.12);  color: #6366f1; border: 1px solid rgba(99,102,241,.25); }
.badge-neutral { background: rgba(100,116,139,.1);  color: #64748b; border: 1px solid rgba(100,116,139,.2); }

/* ── Progress bar ────────────────────────────────────────────────────────── */
.prog-wrap { margin-bottom: 14px; }
.prog-meta { display: flex; justify-content: space-between; font-size: 12px;
             opacity: .6; margin-bottom: 5px; }
.prog-track { height: 6px; border-radius: 99px; background: rgba(100,116,139,.18); overflow: hidden; }
.prog-fill  { height: 100%; border-radius: 99px; transition: width .5s ease; }

/* ── Stage checklist ─────────────────────────────────────────────────────── */
.stage-list { margin-top: 4px; }
.stage-row {
    display: flex; align-items: center; gap: 10px;
    padding: 5px 0; border-bottom: 1px solid rgba(100,116,139,.07);
    transition: opacity .25s;
}
.stage-row:last-child { border-bottom: none; }
.dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.dot-done   { background: #10b981; }
.dot-active { background: #6366f1; animation: blink 1.2s infinite; }
.dot-wait   { background: rgba(100,116,139,.25); }
@keyframes blink {
    0%, 100% { opacity: 1; transform: scale(1.1); }
    50%       { opacity: .4; transform: scale(.85); }
}

/* ── Execution timeline ──────────────────────────────────────────────────── */
.exec-timeline { padding: 4px 0; }
.exec-step {
    display: flex; align-items: flex-start; gap: 10px;
    padding: 5px 0; position: relative;
}
.exec-step:not(:last-child)::after {
    content: ''; position: absolute; left: 7px; top: 22px;
    width: 2px; height: calc(100% - 4px); background: rgba(100,116,139,.12);
}
.exec-icon {
    width: 16px; height: 16px; border-radius: 50%; flex-shrink: 0; margin-top: 1px;
    display: flex; align-items: center; justify-content: center; font-size: 8px; font-weight: 800;
}
.exec-icon.done    { background: #10b981; color: white; }
.exec-icon.active  { background: #6366f1; color: white; animation: blink 1.2s infinite; }
.exec-icon.pending { background: rgba(100,116,139,.18); }
.exec-name { font-size: 12.5px; font-weight: 500; line-height: 1.3; }
.exec-meta { font-size: 11px; opacity: .45; margin-top: 1px; font-family: monospace; }

/* ── Inline message blocks ───────────────────────────────────────────────── */
.inline-warn {
    background: rgba(245,158,11,.08); border-left: 3px solid #f59e0b;
    border-radius: 4px; padding: 8px 12px; font-size: 13px; margin-bottom: 6px;
}
.inline-err {
    background: rgba(239,68,68,.08); border-left: 3px solid #ef4444;
    border-radius: 4px; padding: 8px 12px; font-size: 13px; margin-bottom: 6px;
}
.inline-info {
    background: rgba(99,102,241,.08); border-left: 3px solid #6366f1;
    border-radius: 4px; padding: 8px 12px; font-size: 13px; margin-bottom: 6px;
}
.inline-ok {
    background: rgba(16,185,129,.08); border-left: 3px solid #10b981;
    border-radius: 4px; padding: 8px 12px; font-size: 13px; margin-bottom: 6px;
}

/* ── GCS block ───────────────────────────────────────────────────────────── */
.gcs-block {
    background: rgba(16,185,129,.07); border: 1px solid rgba(16,185,129,.2);
    border-radius: 8px; padding: 10px 14px; margin-top: 8px; font-size: 12.5px;
}
.gcs-row { display: flex; gap: 8px; align-items: center; margin-top: 4px; flex-wrap: wrap; }

/* ── Primary button ──────────────────────────────────────────────────────── */
[data-testid="stButton"] > button[kind="primary"] {
    background: #6366f1 !important; border: none !important;
    border-radius: 8px !important; font-weight: 600 !important;
    letter-spacing: .2px !important; padding: 10px 20px !important;
}
[data-testid="stButton"] > button[kind="primary"]:hover { background: #4f46e5 !important; }

/* ── Report card header decoration ──────────────────────────────────────── */
.rc-header {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 12px; flex-wrap: wrap; gap: 8px;
}
.rc-table { font-size: 15px; font-weight: 600; }
.rc-ts    { font-size: 12px; opacity: .45; }

/* ── Empty state ─────────────────────────────────────────────────────────── */
.empty-state {
    text-align: center; padding: 64px 0; opacity: .35; font-size: 15px;
}
</style>
""", unsafe_allow_html=True)

# ── Workflow stages ────────────────────────────────────────────────────────────
_STAGES = [
    ("RECEIVED",                 "Request received"),
    ("VALIDATING_REQUEST",       "Validating parameters"),
    ("SELECTING_TABLE",          "Locating table in BigQuery"),
    ("INGESTING_LINEAGE",        "Fetching lineage from GCP"),
    ("VALIDATING_LINEAGE",       "Checking lineage integrity"),
    ("PREPROCESSING_LINEAGE",    "Preprocessing lineage graph"),
    ("VALIDATING_PREPROCESSING", "Verifying preprocessed data"),
    ("ANALYZING_WITH_LLM",       "Running AI analysis"),
    ("VALIDATING_OUTPUT",        "Validating analysis output"),
    ("GENERATING_REPORT",        "Building Attestation Pack"),
    ("VALIDATING_REPORT",        "Finalising report"),
]
_STAGE_LABELS = {k: v for k, v in _STAGES}
_STAGE_PROGRESS = {k: (i + 1) / len(_STAGES) for i, (k, _) in enumerate(_STAGES)}
_STAGE_PROGRESS.update(
    COMPLETED=1.0, COMPLETED_WITH_WARNINGS=1.0, FAILED=1.0,
    GENERATING_FALLBACK_ANALYSIS=0.82,
)

# ── Session state defaults ─────────────────────────────────────────────────────
_DEFAULTS: dict = {
    "tables":            [{"dataset": "analytics_layer", "table": "claims_summary"}],
    "multi_report":      False,
    "running":           False,
    "done":              False,
    "run_queues":        {},   # rid -> Queue
    "run_holders":       {},   # rid -> list
    "run_threads":       {},   # rid -> Thread
    "run_states":        {},   # rid -> str (latest state)
    "run_done_states":   {},   # rid -> set (all seen states)
    "run_messages":      {},   # rid -> str (latest message)
    "run_meta":          [],   # list of {run_id, dataset, table, pdf, md, created_at}
    "capture_logs":      False,
    "view_pdf":          {},   # rid -> bool
    "gcs_uris":          {},   # rid -> dict label->uri
    "gcs_errors":        {},   # rid -> dict label->error
    "saved_reports":     [],   # completed across all sessions
    # New in this version
    "execution_log":     {},   # rid -> list of {state, message, ts}
    "run_durations":     {},   # rid -> float seconds
    "run_lineage_counts":{},   # rid -> int (unique lineage nodes)
    "lineage_viz_payloads":{},  # rid -> reusable lineage visualization payload
    "lineage_viz_selected_run":"",
    "lineage_viz_focus":"",
    "lineage_viz_collapsed":[],
    "report_filter":     "",   # search text for Reports tab
    "report_template":   "audit_attestation",
}
for _k, _v in _DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v

# ── Queue polling (top of every rerun) ────────────────────────────────────────
if st.session_state.running:
    for _rid, _q in list(st.session_state.run_queues.items()):
        while True:
            try:
                _msg = _q.get_nowait()
                _s = _msg["state"]
                st.session_state.run_states[_rid]  = _s
                st.session_state.run_done_states.setdefault(_rid, set()).add(_s)
                st.session_state.run_messages[_rid] = _msg["message"]

                # Execution timeline log (deduplicate consecutive identical states)
                _elog = st.session_state.execution_log.setdefault(_rid, [])
                if not _elog or _elog[-1]["state"] != _s:
                    _elog.append({"state": _s, "message": _msg["message"],
                                  "ts": _msg.get("ts", "")})

                if "gcs_uris" in _msg:
                    st.session_state.gcs_uris[_rid]   = _msg["gcs_uris"]
                if "gcs_errors" in _msg:
                    st.session_state.gcs_errors[_rid]  = _msg["gcs_errors"]
                if "run_stats" in _msg:
                    _stats = _msg["run_stats"]
                    st.session_state.run_durations[_rid]    = _stats.get("duration", 0)
                    st.session_state.run_lineage_counts[_rid] = _stats.get("lineage_table_count", 0)
                if "lineage_viz_payload" in _msg:
                    st.session_state.lineage_viz_payloads[_rid] = _msg["lineage_viz_payload"]
                    if not st.session_state.lineage_viz_selected_run:
                        st.session_state.lineage_viz_selected_run = _rid
            except Empty:
                break

    _all_done = all(
        not st.session_state.run_threads[_r].is_alive()
        for _r in st.session_state.run_threads
    )
    if _all_done:
        st.session_state.running = False
        st.session_state.done    = True


# ── Orchestrator with progress hooks ──────────────────────────────────────────
def _build_orchestrator(q: Queue):
    from agents.orchestrator.workflow import LineageOrchestrator

    class _Tracked(LineageOrchestrator):
        def _record(self, request, state, message, **detail):
            super()._record(request, state, message, **detail)
            sv = state.value if hasattr(state, "value") else str(state)
            q.put({"state": sv, "message": message,
                   "ts": datetime.now(timezone.utc).isoformat()})

    return _Tracked()


def _worker(request, q: Queue, holder: list, keep_logs: bool,
            gcs_config: dict | None = None) -> None:
    _start = time.time()
    try:
        orch   = _build_orchestrator(q)
        result = orch.run(request)
        _dur   = time.time() - _start

        if not keep_logs and result.debug_log_path:
            Path(result.debug_log_path).unlink(missing_ok=True)

        # Send runtime stats before GCS so the UI can show duration immediately
        q.put({
            "state": result.state.value,
            "message": "Workflow complete.",
            "ts": datetime.now(timezone.utc).isoformat(),
            "run_stats": {
                "duration": _dur,
                "lineage_table_count": getattr(result, "lineage_table_count", 0),
            },
        })

        if getattr(result, "lineage_data", None):
            try:
                q.put({
                    "state": result.state.value,
                    "message": "Lineage visualization data ready.",
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "lineage_viz_payload": build_visualization_payload(
                        result.lineage_data or {}, getattr(result, "analysis", None) or {}
                    ),
                })
            except Exception as exc:
                q.put({
                    "state": result.state.value,
                    "message": f"Lineage visualization payload could not be prepared: {exc}",
                    "ts": datetime.now(timezone.utc).isoformat(),
                })

        if gcs_config and gcs_config.get("bucket"):
            bucket       = gcs_config["bucket"]
            prefix       = gcs_config.get("prefix", "").rstrip("/")
            gcs_project  = gcs_config.get("project_id") or request.project_id or None
            safe_dataset = re.sub(r"[^a-zA-Z0-9_\-]", "_", request.dataset or "unknown")
            safe_table   = re.sub(r"[^a-zA-Z0-9_\-]", "_", request.table or "unknown")
            folder_name  = f"{safe_dataset}_{safe_table}"
            folder       = f"{prefix}/{folder_name}" if prefix else folder_name

            q.put({"state": result.state.value,
                   "message": f"Uploading artifacts to gs://{bucket}/{folder}/…",
                   "ts": datetime.now(timezone.utc).isoformat()})

            upload_uris: dict[str, str] = {}
            upload_errs: dict[str, str] = {}

            for label, local_path, blob_name, mime in [
                ("logs",     result.debug_log_path,  "logs.txt",        "text/plain"),
                ("markdown", result.markdown_path,   "report.md",       "text/markdown"),
                ("pdf",      result.pdf_path,        "attestation.pdf", "application/pdf"),
            ]:
                if local_path and Path(local_path).exists():
                    blob_path = f"{folder}/{blob_name}"
                    for _attempt in range(3):
                        try:
                            uri = _upload_blob(local_path, bucket, blob_path, mime, project_id=gcs_project)
                            upload_uris[label] = uri
                            break
                        except Exception as exc:
                            if _attempt == 2:
                                upload_errs[label] = str(exc)

            if upload_uris:
                q.put({"state": result.state.value, "message": "GCS upload complete.",
                       "ts": datetime.now(timezone.utc).isoformat(), "gcs_uris": upload_uris})
            if upload_errs:
                q.put({"state": result.state.value, "message": "Some GCS uploads failed.",
                       "ts": datetime.now(timezone.utc).isoformat(), "gcs_errors": upload_errs})

        holder.append(("ok", result))
        q.put({"state": result.state.value, "message": "Done.",
               "ts": datetime.now(timezone.utc).isoformat()})

    except Exception as exc:
        holder.append(("error", str(exc)))
        q.put({"state": "FAILED", "message": str(exc),
               "ts": datetime.now(timezone.utc).isoformat()})


@st.cache_data(ttl=300, show_spinner=False)
def _discover_bigquery_datasets(project_id: str) -> tuple[list[str], str | None]:
    """Return available BigQuery dataset IDs for the selected project."""
    try:
        from shared.tools.table_discovery import discover_datasets

        datasets = discover_datasets(project_id=project_id.strip())
        return [item["dataset_id"] for item in datasets], None
    except Exception as exc:
        return [], str(exc)


@st.cache_data(ttl=300, show_spinner=False)
def _discover_bigquery_tables(project_id: str, dataset: str) -> tuple[list[str], str | None]:
    """Return available table IDs for a BigQuery dataset."""
    try:
        from shared.tools.table_discovery import discover_tables

        tables = discover_tables(project_id=project_id.strip(), dataset=dataset.strip())
        return [item["table_name"] for item in tables], None
    except Exception as exc:
        return [], str(exc)


# ── Rendering helpers ──────────────────────────────────────────────────────────

def _fmt_ts(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return iso or "—"


def _fmt_dur(secs: float) -> str:
    if secs <= 0:
        return "—"
    if secs < 60:
        return f"{secs:.0f}s"
    mins = int(secs // 60)
    s    = int(secs % 60)
    return f"{mins}m {s}s"


def _progress_bar_html(pct: float, label: str, state: str) -> str:
    color = "#ef4444" if state == "FAILED" else "#10b981" if "COMPLETED" in state else "#6366f1"
    w   = int(pct * 100)
    msg = _STAGE_LABELS.get(state, state.replace("_", " ").title())
    return (
        f'<div class="prog-wrap">'
        f'<div class="prog-meta"><span><b>{label}</b></span><span>{msg} — {w}%</span></div>'
        f'<div class="prog-track">'
        f'<div class="prog-fill" style="width:{w}%; background:{color};"></div>'
        f'</div></div>'
    )


def _stages_html(cur: str, done: set) -> str:
    parts = ['<div class="stage-list">']
    for key, lbl in _STAGES:
        if key in done:
            dc, op = "dot-done", "1"
        elif key == cur:
            dc, op = "dot-active", "1"
        else:
            dc, op = "dot-wait", "0.35"
        parts.append(
            f'<div class="stage-row" style="opacity:{op};">'
            f'<div class="dot {dc}"></div>'
            f'<span style="font-size:13px;">{lbl}</span>'
            f'</div>'
        )
    parts.append("</div>")
    return "".join(parts)


def _exec_timeline_html(rid: str, is_running: bool) -> str:
    """Render a vertical execution timeline for the given run."""
    log        = st.session_state.execution_log.get(rid, [])
    done_states = st.session_state.run_done_states.get(rid, set())
    cur_state   = st.session_state.run_states.get(rid, "RECEIVED")

    # Build first-seen timestamp map from the execution log
    state_ts: dict[str, str] = {}
    for entry in log:
        s = entry["state"]
        if s not in state_ts:
            state_ts[s] = entry["ts"]

    parts    = ['<div class="exec-timeline">']
    prev_dt  = None

    for key, lbl in _STAGES:
        is_done   = key in done_states
        is_active = (key == cur_state) and is_running and key not in done_states

        if is_done:
            icon_cls, icon_char = "done",    "✓"
        elif is_active:
            icon_cls, icon_char = "active",  "●"
        else:
            icon_cls, icon_char = "pending", ""

        ts_raw  = state_ts.get(key, "")
        meta    = ""
        if ts_raw:
            try:
                ts_dt = datetime.fromisoformat(ts_raw)
                hms   = ts_dt.strftime("%H:%M:%S")
                if prev_dt and is_done:
                    dur = (ts_dt - prev_dt).total_seconds()
                    meta = f"{hms} UTC · +{dur:.1f}s"
                else:
                    meta = f"{hms} UTC"
                if is_done:
                    prev_dt = ts_dt
            except Exception:
                meta = ts_raw
        elif is_active:
            meta = "Running…"
        else:
            meta = "—"

        opacity = "1" if (is_done or is_active) else "0.3"
        parts.append(
            f'<div class="exec-step" style="opacity:{opacity};">'
            f'<div class="exec-icon {icon_cls}">{icon_char}</div>'
            f'<div>'
            f'<div class="exec-name">{lbl}</div>'
            f'<div class="exec-meta">{meta}</div>'
            f'</div></div>'
        )

    parts.append("</div>")
    return "".join(parts)


def _upload_blob(local_path: str, bucket_name: str, blob_path: str,
                 content_type: str = "application/octet-stream",
                 project_id: str | None = None) -> str:
    from google.cloud import storage as gcs
    client = gcs.Client(project=project_id or None)
    bucket = client.bucket(bucket_name)
    blob   = bucket.blob(blob_path)
    blob.upload_from_filename(local_path, content_type=content_type)
    return f"gs://{bucket_name}/{blob_path}"


def _embed_pdf(path: str) -> None:
    b64 = base64.b64encode(Path(path).read_bytes()).decode()
    st.markdown(
        f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="870"'
        f' style="border:1px solid rgba(100,116,139,.2); border-radius:8px;'
        f' display:block; margin-top:12px;"></iframe>',
        unsafe_allow_html=True,
    )


def _render_gcs_status(gcs_uris: dict, gcs_errs: dict) -> None:
    if gcs_uris:
        rows = "".join(
            f'<div class="gcs-row">'
            f'<span style="font-weight:600; opacity:.7; min-width:64px;">{label}</span>'
            f'<code style="font-size:11px; word-break:break-all;">{uri}</code>'
            f'</div>'
            for label, uri in sorted(gcs_uris.items())
        )
        st.markdown(
            f'<div class="gcs-block">'
            f'<span style="font-weight:700; color:#10b981;">☁ Saved to GCS</span>'
            f'{rows}</div>',
            unsafe_allow_html=True,
        )
    for label, err in sorted(gcs_errs.items()):
        st.markdown(
            f'<div class="inline-warn">GCS upload failed ({label}): {err}</div>',
            unsafe_allow_html=True,
        )


def _report_status(holder: list) -> str:
    """Return 'success', 'warning', 'failed', or 'unknown'."""
    if not holder:
        return "unknown"
    status, val = holder[0]
    if status == "error":
        return "failed"
    sv = getattr(getattr(val, "state", None), "value", "") or ""
    if sv == "COMPLETED":
        return "success"
    if sv == "COMPLETED_WITH_WARNINGS":
        return "warning"
    if sv == "FAILED":
        return "failed"
    return "unknown"


def _compute_dashboard_stats() -> dict:
    all_rpts: list[dict] = list(st.session_state.saved_reports)
    for m in st.session_state.run_meta:
        rid = m["run_id"]
        h   = st.session_state.run_holders.get(rid, [])
        if h:
            all_rpts.append({
                "run_id":   rid,
                "holder":   h,
                "duration": st.session_state.run_durations.get(rid, 0),
                "lineage_table_count": st.session_state.run_lineage_counts.get(rid, 0),
                "created_at": m.get("created_at", ""),
            })

    total    = len(all_rpts)
    running  = 1 if st.session_state.running else 0
    success  = sum(1 for r in all_rpts if _report_status(r["holder"]) in ("success", "warning"))
    failed   = sum(1 for r in all_rpts if _report_status(r["holder"]) == "failed")
    durs     = [r["duration"] for r in all_rpts if r.get("duration", 0) > 0]
    avg_dur  = sum(durs) / len(durs) if durs else 0
    tot_lin  = sum(r.get("lineage_table_count", 0) for r in all_rpts)
    latest   = max((r.get("created_at", "") for r in all_rpts), default="")
    return dict(total=total, running=running, success=success, failed=failed,
                avg_dur=avg_dur, tot_lin=tot_lin, latest=latest)


def _render_dashboard() -> None:
    s = _compute_dashboard_stats()
    if s["total"] == 0 and s["running"] == 0:
        return  # nothing to show yet

    latest_str = _fmt_ts(s["latest"]) if s["latest"] else "—"
    # Build 6 cards as raw HTML (Streamlit metrics don't allow custom colours easily)
    cards = [
        ("dash-card", str(s["total"]),           "Total Reports",    ""),
        ("dash-card success", str(s["success"]),  "Successful",       ""),
        ("dash-card danger",  str(s["failed"]),   "Failed",           ""),
        ("dash-card orange",  str(s["running"]),  "Running",          ""),
        ("dash-card neutral", _fmt_dur(s["avg_dur"]), "Avg Duration", ""),
        ("dash-card neutral", str(s["tot_lin"]),   "Lineage Nodes",   latest_str),
    ]
    html = '<div class="dash-grid">'
    for cls, num, label, sub in cards:
        html += (
            f'<div class="{cls}">'
            f'<div class="dash-num">{num}</div>'
            f'<div class="dash-label">{label}</div>'
            + (f'<div class="dash-sub">{sub}</div>' if sub else '')
            + '</div>'
        )
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


def _render_report_card(
    rid: str,
    label: str,
    created_at: str,
    holder: list,
    gcs_uris: dict,
    gcs_errs: dict,
    *,
    is_running: bool = False,
    cur_state: str = "RECEIVED",
    expand: bool = True,
    duration: float = 0.0,
    lineage_table_count: int = 0,
) -> None:
    if is_running and not holder:
        pct = _STAGE_PROGRESS.get(cur_state, 0.0)
        st.markdown(_progress_bar_html(pct, label, cur_state), unsafe_allow_html=True)
        return

    if not holder:
        return

    status_str, val = holder[0]

    # ── Error (exception in worker thread) ────────────────────────────────────
    if status_str == "error":
        with st.expander(f"✗  {label}  —  Failed", expanded=expand):
            st.markdown(
                f'<div class="rc-header">'
                f'<span class="rc-table">{label}</span>'
                f'<span class="badge badge-error">✗ Failed</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.caption(f"Generated: {_fmt_ts(created_at)}")
            st.markdown(f'<div class="inline-err">{val}</div>', unsafe_allow_html=True)
        return

    result   = val
    sv       = result.state.value
    is_ok    = "COMPLETED" in sv
    is_warn  = "WARNINGS"  in sv
    is_fail  = sv == "FAILED"

    if is_fail:
        icon, badge_txt, badge_cls = "✗", "Failed",   "badge-error"
    elif is_warn:
        icon, badge_txt, badge_cls = "⚠", "Warnings", "badge-warning"
    else:
        icon, badge_txt, badge_cls = "✓", "Completed","badge-success"

    display_ts = getattr(result, "created_at", None) or created_at
    _lc        = getattr(result, "lineage_table_count", lineage_table_count)
    _dur       = duration or st.session_state.run_durations.get(rid, 0)

    with st.expander(f"{icon}  {label}", expanded=expand):
        # Header row
        st.markdown(
            f'<div class="rc-header">'
            f'<span class="rc-table">{label}</span>'
            f'<div style="display:flex; gap:8px; align-items:center;">'
            f'<span class="badge {badge_cls}">{icon} {badge_txt}</span>'
            f'<span class="rc-ts">{_fmt_ts(display_ts)}</span>'
            f'</div></div>',
            unsafe_allow_html=True,
        )

        # Metrics row
        mc1, mc2, mc3, mc4, mc5 = st.columns(5)
        mc1.metric("Status",       badge_txt)
        mc2.metric("Duration",     _fmt_dur(_dur))
        mc3.metric("Lineage Nodes",_lc)
        mc4.metric("Attempts",     result.attempts)
        mc5.metric("Warnings",     len(result.warnings))

        # Warnings
        if result.warnings:
            with st.expander(f"⚠ {len(result.warnings)} warning(s)", expanded=False):
                for w in result.warnings:
                    st.markdown(f'<div class="inline-warn">{w}</div>', unsafe_allow_html=True)

        # Error message
        if result.error:
            st.markdown(f'<div class="inline-err">{result.error}</div>', unsafe_allow_html=True)

        st.divider()

        # Artifacts
        pdf_ok = bool(result.pdf_path and Path(result.pdf_path).exists())
        md_ok  = bool(result.markdown_path and Path(result.markdown_path).exists())
        log_ok = bool(
            st.session_state.capture_logs
            and result.debug_log_path
            and Path(result.debug_log_path).exists()
        )

        if pdf_ok or md_ok or log_ok:
            st.markdown('<p class="sec-label">Artifacts</p>', unsafe_allow_html=True)
            ac1, ac2, ac3, ac4 = st.columns(4)

            if pdf_ok:
                with open(result.pdf_path, "rb") as f:
                    ac1.download_button(
                        "⬇ PDF", data=f.read(),
                        file_name=Path(result.pdf_path).name,
                        mime="application/pdf",
                        key=f"dl_pdf_{rid}", width="stretch",
                    )
            if md_ok:
                with open(result.markdown_path) as f:
                    ac2.download_button(
                        "⬇ Markdown", data=f.read(),
                        file_name=Path(result.markdown_path).name,
                        mime="text/markdown",
                        key=f"dl_md_{rid}", width="stretch",
                    )
            if log_ok:
                log_text = Path(result.debug_log_path).read_text(encoding="utf-8")
                ac3.download_button(
                    "⬇ Logs", data=log_text,
                    file_name=Path(result.debug_log_path).name,
                    mime="text/plain",
                    key=f"dl_log_{rid}", width="stretch",
                )

            # View PDF toggle
            vk = f"view_{rid}"
            if vk not in st.session_state.view_pdf:
                st.session_state.view_pdf[vk] = False
            if pdf_ok:
                if ac4.button(
                    "Hide PDF" if st.session_state.view_pdf.get(vk) else "View PDF",
                    key=f"toggle_{rid}", width="stretch",
                ):
                    st.session_state.view_pdf[vk] = not st.session_state.view_pdf.get(vk, False)
                    st.rerun()
                if st.session_state.view_pdf.get(vk):
                    _embed_pdf(result.pdf_path)

        # GCS status
        _render_gcs_status(gcs_uris, gcs_errs)

        # Markdown preview
        if md_ok:
            with st.expander("Preview Report", expanded=False):
                content = Path(result.markdown_path).read_text(encoding="utf-8")
                preview = content[:6000] + (
                    "\n\n*… (truncated — download the full report above)*"
                    if len(content) > 6000 else ""
                )
                st.markdown(preview)

        # Debug log inline
        if log_ok:
            with st.expander("Debug Log", expanded=False):
                log_text = Path(result.debug_log_path).read_text(encoding="utf-8")
                lines    = [ln for ln in log_text.strip().split("\n") if ln]
                size_kb  = Path(result.debug_log_path).stat().st_size // 1024
                st.caption(f"{len(lines)} events · {size_kb} KB · {Path(result.debug_log_path).name}")
                preview = log_text[:5000] + (
                    "\n\n… [truncated — download for full log]" if len(log_text) > 5000 else ""
                )
                st.code(preview, language="json")


# ── Lineage visualization helpers ─────────────────────────────────────────────
def _lineage_viz_options() -> dict[str, dict]:
    """Return run labels mapped to visualization payloads without extra API calls."""
    options: dict[str, dict] = {}
    for _meta in st.session_state.run_meta:
        _rid = _meta["run_id"]
        _payload = st.session_state.lineage_viz_payloads.get(_rid)
        _holder = st.session_state.run_holders.get(_rid, [])
        if not _payload and _holder and _holder[0][0] == "ok":
            _result = _holder[0][1]
            if getattr(_result, "lineage_data", None):
                _payload = build_visualization_payload(
                    getattr(_result, "lineage_data", {}) or {},
                    getattr(_result, "analysis", {}) or {},
                )
                st.session_state.lineage_viz_payloads[_rid] = _payload
        if _payload:
            options[f"Current · {_meta['dataset']}.{_meta['table']} · {_rid[:8]}"] = {
                "run_id": _rid,
                "payload": _payload,
            }
    for _saved in reversed(st.session_state.saved_reports):
        _payload = _saved.get("lineage_viz_payload")
        _holder = _saved.get("holder", [])
        if not _payload and _holder and _holder[0][0] == "ok":
            _result = _holder[0][1]
            if getattr(_result, "lineage_data", None):
                _payload = build_visualization_payload(
                    getattr(_result, "lineage_data", {}) or {},
                    getattr(_result, "analysis", {}) or {},
                )
                _saved["lineage_viz_payload"] = _payload
        if _payload:
            options[f"Saved · {_saved['dataset']}.{_saved['table']} · {_saved['run_id'][:8]}"] = {
                "run_id": _saved["run_id"],
                "payload": _payload,
            }
    return options


def _render_lineage_visualization_tab() -> None:
    from shared.tools.lineage_visualization import (
        collect_risk_overlay,
        display_name,
        filter_graph,
        node_detail,
        render_graph_html,
        render_graph_svg,
        svg_to_pdf,
        svg_to_png,
    )

    st.header("🕸️ Lineage Visualization")
    st.caption("Explore upstream and downstream dependencies using lineage data already fetched or loaded by the workflow.")

    _options = _lineage_viz_options()
    if not _options:
        st.markdown(
            '<div class="empty-state">No lineage graph is available yet — generate a report or load a lineage JSON file first.</div>',
            unsafe_allow_html=True,
        )
        return

    _labels = list(_options.keys())
    _current_label = next(
        (_lbl for _lbl, _opt in _options.items() if _opt["run_id"] == st.session_state.lineage_viz_selected_run),
        _labels[0],
    )
    _selected_label = st.selectbox("Lineage run", _labels, index=_labels.index(_current_label), key="lineage_viz_run_select")
    _selected = _options[_selected_label]
    st.session_state.lineage_viz_selected_run = _selected["run_id"]
    _payload = _selected["payload"]

    # Honor SVG node clicks routed through Streamlit query params.
    try:
        _clicked = st.query_params.get("lineage_node")
        if _clicked:
            st.session_state.lineage_viz_focus = _clicked
    except Exception:
        pass

    _nodes = _payload.get("nodes", []) or []
    _default_focus = st.session_state.lineage_viz_focus or _payload.get("table") or (_nodes[0] if _nodes else "")
    if _default_focus not in _nodes and _nodes:
        _default_focus = _nodes[0]

    _controls, _canvas = st.columns([1, 2.4], gap="large")
    with _controls:
        st.markdown("#### Controls")
        _search = st.text_input("Search table or dataset", placeholder="claims_summary or analytics_layer", key="lineage_viz_search")
        _focus = st.selectbox(
            "Focus node",
            _nodes,
            index=_nodes.index(_default_focus) if _default_focus in _nodes else 0,
            format_func=lambda n: f"{display_name(n)} — {n}",
            key="lineage_viz_focus_select",
        )
        st.session_state.lineage_viz_focus = _focus
        _hop_label = st.radio("Hop depth", ["Show 1 hop", "Show 2 hops", "Show full lineage"], horizontal=False, key="lineage_viz_hops")
        _hop_depth = {"Show 1 hop": 1, "Show 2 hops": 2, "Show full lineage": None}[_hop_label]
        _direction = st.radio("Lineage filter", ["Full lineage", "Upstream only", "Downstream only"], key="lineage_viz_direction")
        _risky_only = st.checkbox("Risky nodes only", key="lineage_viz_risky_only")

        _collapse_candidates = [n for n in _nodes if n != _focus]
        _collapsed = st.multiselect(
            "Collapse branches at nodes",
            _collapse_candidates,
            default=[n for n in st.session_state.lineage_viz_collapsed if n in _collapse_candidates],
            format_func=display_name,
            key="lineage_viz_collapse_select",
        )
        st.session_state.lineage_viz_collapsed = _collapsed
        if st.button("Focus on selected node", width="stretch", key="lineage_viz_focus_btn"):
            st.session_state.lineage_viz_collapsed = []
            st.rerun()

        st.markdown("#### Legend")
        st.markdown(
            "🔵 Selected table  \n"
            "🔴 High risk / stale  \n"
            "🟠 Medium risk / critical path / fan-in/out  \n"
            "🟢 Healthy"
        )

    _graph = filter_graph(
        _payload,
        focus_node=_focus,
        hop_depth=_hop_depth,
        direction=_direction,
        search=_search,
        risky_only=_risky_only,
        collapsed=set(_collapsed),
    )
    _svg = render_graph_svg(_payload, _graph, focus_node=_focus)

    with _canvas:
        _m1, _m2, _m3, _m4 = st.columns(4)
        _m1.metric("Visible Nodes", len(_graph.get("nodes", [])))
        _m2.metric("Visible Edges", len(_graph.get("edges", [])))
        _m3.metric("All Nodes", len(_payload.get("nodes", [])))
        _m4.metric("Risky Nodes", len(collect_risk_overlay(_payload)))
        components.html(render_graph_html(_payload, _graph, focus_node=_focus), height=700, scrolling=False)

        _e1, _e2, _e3 = st.columns(3)
        _e1.download_button("Export PNG", data=svg_to_png(_svg), file_name="lineage_visualization.png", mime="image/png", width="stretch")
        _e2.download_button("Export SVG", data=_svg.encode("utf-8"), file_name="lineage_visualization.svg", mime="image/svg+xml", width="stretch")
        _e3.download_button("Export PDF", data=svg_to_pdf(_svg), file_name="lineage_visualization.pdf", mime="application/pdf", width="stretch")

    st.divider()
    st.markdown("### Node Details")
    _detail = node_detail(_payload, _focus)
    _d1, _d2, _d3, _d4 = st.columns(4)
    _d1.metric("Project", _detail["project"] or "—")
    _d2.metric("Dataset", _detail["dataset"] or "—")
    _d3.metric("Rows", _detail["row_count"])
    _d4.metric("Last Modified", _detail["last_modified"])
    st.markdown(f"**Table:** `{_detail['table_name']}`")
    st.markdown(f"**Description:** {_detail['description']}")

    _stats_col, _risk_col = st.columns(2)
    with _stats_col:
        st.markdown("#### Lineage Statistics")
        st.write({
            "upstream_count": _detail["upstream_count"],
            "downstream_count": _detail["downstream_count"],
            "upstream": _detail["upstream"],
            "downstream": _detail["downstream"],
        })
    with _risk_col:
        st.markdown("#### Risk Information")
        _risk = _detail.get("risk", {}) or {}
        if _risk:
            st.write({
                "severity": _risk.get("severity") or "Derived",
                "critical_path": bool(_risk.get("critical_path")),
                "risk_ids": _risk.get("risk_ids", []),
                "reasons": _risk.get("reasons", []),
            })
        else:
            st.success("No generated risk flags for this node.")

    st.markdown("#### Schema")
    _schema = _detail.get("schema", []) or []
    if _schema:
        st.dataframe(_schema, width="stretch", hide_index=True)
    else:
        st.info("No schema metadata was available for this node in metadata, columns, or lineage_tables_metadata.")


# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙ Configuration")
    st.divider()

    st.markdown('<p class="sec-label">GCP Project</p>', unsafe_allow_html=True)
    project_id = st.text_input(
        "Project ID", value="anz-cloud-migration",
        placeholder="your-project-id", label_visibility="collapsed",
    )

    st.markdown('<p class="sec-label">Dataset Region</p>', unsafe_allow_html=True)
    _REGIONS = [
        "us-central1", "us-east1", "us-west1", "us-west4",
        "us (multi-region)", "europe-west1", "europe-west2",
        "europe-west4", "europe-west6", "eu (multi-region)",
        "asia-east1", "asia-northeast1", "asia-southeast1",
        "australia-southeast1", "Other (type below)",
    ]
    _region_choice = st.selectbox(
        "Dataset Region", _REGIONS, index=_REGIONS.index("us (multi-region)"),
        help="GCP region where your BigQuery dataset and Data Lineage data live.",
        label_visibility="collapsed",
    )
    if _region_choice == "Other (type below)":
        location = st.text_input(
            "Custom region", value="us-central1",
            placeholder="e.g. northamerica-northeast1",
            label_visibility="collapsed",
        )
    else:
        location = _region_choice.split(" ")[0]

    st.markdown('<p class="sec-label">Model</p>', unsafe_allow_html=True)
    model = st.selectbox(
        "Model", ["gemini-2.5-pro", "gemini-2.0-flash", "gemini-1.5-pro"],
        help="Gemini model used for analysis.",
        label_visibility="collapsed",
    )

    st.markdown('<p class="sec-label">Advanced</p>', unsafe_allow_html=True)
    with st.expander("Show advanced settings"):
        llm_loc_override = st.text_input(
            "LLM region (Vertex AI)", value="us-central1",
            help=(
                "Region for Vertex AI / Gemini calls. Must be where Gemini is available "
                "(e.g. us-central1, europe-west4). Independent of the Dataset Region — "
                "multi-regions like 'us' or 'eu' are NOT valid here."
            ),
        )
        max_retries  = st.slider("Max retries", 1, 5, 2,
                                  help="How many times to retry failed LLM calls")
        allow_partial = st.checkbox("Allow partial analysis", value=True,
                                     help="Return partial result if full analysis fails")
        domain_context = st.text_area(
            "Domain Context (optional)",
            height=130,
            help="Business knowledge injected into the LLM prompt — layer definitions, entity descriptions, data quality standards, SLAs. Leave blank for no extra context.",
            placeholder=(
                "Example:\n"
                "- landing_layer: raw ingestion from source systems (CRM, policy admin)\n"
                "- trusted_layer: cleansed, validated, referential integrity enforced\n"
                "- analytics_layer: business-ready aggregations for dashboards\n"
                "- claims_summary feeds the daily Finance settlement report — P1 priority"
            ),
        )

    st.divider()

    # ── GCP Credentials ────────────────────────────────────────────────────────
    st.markdown('<p class="sec-label">GCP Credentials</p>', unsafe_allow_html=True)

    sa_key_path = st.text_input(
        "Service Account Key (JSON)",
        value=os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", ""),
        placeholder="/path/to/service-account-key.json",
        label_visibility="collapsed",
        help=(
            "Path to a GCP service account JSON key file. "
            "If blank, Application Default Credentials (ADC) are used — "
            "run `gcloud auth application-default login` in your terminal to set those up."
        ),
    )

    if sa_key_path.strip():
        if Path(sa_key_path.strip()).exists():
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = sa_key_path.strip()
            st.markdown(
                '<div class="inline-ok" style="font-size:12px;">✓ Key file found</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="inline-err" style="font-size:12px;">✗ File not found</div>',
                unsafe_allow_html=True,
            )

    if st.button("🔌 Test GCP Connection", width="stretch", key="test_gcp_btn"):
        with st.spinner("Checking credentials…"):
            try:
                import google.auth
                import google.auth.transport.requests
                creds, proj = google.auth.default(
                    scopes=["https://www.googleapis.com/auth/cloud-platform"]
                )
                creds.refresh(google.auth.transport.requests.Request())
                st.success(f"✅ Connected — project: `{proj or 'unknown'}`")
            except Exception as exc:
                err = str(exc)
                st.error(f"❌ Auth failed: {err}")
                st.info(
                    "**To fix:** Open a terminal in this directory and run:\n\n"
                    "```\ngcloud auth application-default login\n```\n\n"
                    "Or paste the path to your service account key JSON above."
                )

    st.divider()
    st.caption("Switch theme: ⋮ menu → Settings → Theme")


# ── Page header ───────────────────────────────────────────────────────────────
st.markdown("# Attestation Pack Generator")
st.caption("Generate data lineage attestation reports powered by GCP Data Lineage and Gemini.")
st.divider()

# ── Dashboard (always visible once any report has been run) ───────────────────
_render_dashboard()

# ── Main tabs ─────────────────────────────────────────────────────────────────
tab_gen, tab_reports, tab_guardrails, tab_checkpoints, tab_lineage_viz = st.tabs([
    "📋 Generate", 
    "📊 Reports", 
    "🛡️ Guardrails", 
    "✅ Checkpoints",
    "🕸️ Lineage Visualization"
])

# ═══════════════════════════════ GENERATE TAB ═════════════════════════════════
with tab_gen:
    col_form, col_prog = st.columns([3, 2], gap="large")

    # ── Left: configuration form ───────────────────────────────────────────────
    with col_form:
        st.markdown('<p class="sec-label">Data Source</p>', unsafe_allow_html=True)
        src_mode = st.radio(
            "Source", ["Live GCP fetch", "Lineage JSON file"],
            horizontal=True, label_visibility="collapsed",
            key="src_mode_radio",
        )

        lineage_file: str | None      = None
        save_lineage_path: str | None = None

        if src_mode == "Lineage JSON file":
            uploaded = st.file_uploader(
                "Upload a previously saved lineage JSON file",
                type=["json"], label_visibility="collapsed",
                key="lineage_file_uploader",
            )
            if uploaded:
                _tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".json", dir=str(ROOT))
                _tmp.write(uploaded.getvalue()); _tmp.close()
                lineage_file = _tmp.name
                st.success(f"Loaded: {uploaded.name}")
        else:
            if st.checkbox("Save fetched lineage JSON for re-use",
                            help="Snapshot the lineage data so you can rerun without hitting GCP",
                            key="save_lineage_checkbox"):
                save_lineage_path = st.text_input(
                    "Snapshot save path", value="lineage_snapshot.json",
                    placeholder="lineage_snapshot.json",
                    key="save_lineage_path_input",
                )

        # Tables
        st.markdown('<p class="sec-label">Tables</p>', unsafe_allow_html=True)
        multi = st.checkbox("Generate multiple reports", value=st.session_state.multi_report,
                            key="multi_report_checkbox")
        st.session_state.multi_report = multi

        tables = st.session_state.tables

        _refresh_col, _hint_col = st.columns([1, 3])
        with _refresh_col:
            if st.button("↻ Refresh lists", key="refresh_bq_lists_btn", help="Reload datasets and tables from BigQuery"):
                _discover_bigquery_datasets.clear()
                _discover_bigquery_tables.clear()
                st.rerun()
        with _hint_col:
            st.caption("Dataset and table dropdowns are searchable — click a dropdown and start typing to filter BigQuery results.")

        if not multi:
            _tc1, _tc2 = st.columns(2)
            selected = {}
            with _tc1:
                _datasets, _dataset_err = _discover_bigquery_datasets(project_id.strip()) if project_id.strip() else ([], None)
                _fallback_dataset = tables[0].get("dataset") or "analytics_layer"
                _dataset_options = _datasets if _datasets else [_fallback_dataset]
                selected["dataset"] = st.selectbox(
                    "Dataset",
                    _dataset_options,
                    index=_dataset_options.index(_fallback_dataset) if _fallback_dataset in _dataset_options else 0,
                    key="single_dataset_select",
                    help="Search by typing in this dropdown. Values are loaded from BigQuery for the selected project.",
                )
                if _dataset_err:
                    st.caption(f"Could not load datasets from BigQuery; showing current value only. {_dataset_err}")
            with _tc2:
                _tables, _table_err = _discover_bigquery_tables(project_id.strip(), selected["dataset"]) if project_id.strip() else ([], None)
                _fallback_table = tables[0].get("table") or "claims_summary"
                _table_options = _tables if _tables else [_fallback_table]
                selected["table"] = st.selectbox(
                    "Table",
                    _table_options,
                    index=_table_options.index(_fallback_table) if _fallback_table in _table_options else 0,
                    key="single_table_select",
                    help="Search by typing in this dropdown. Values are loaded from the selected BigQuery dataset.",
                )
                if _table_err:
                    st.caption(f"Could not load tables from BigQuery; showing current value only. {_table_err}")
            st.session_state.tables = [selected]
        else:
            _updated = []
            for _i, _row in enumerate(tables):
                _a, _b, _c = st.columns([2, 2, 0.5])
                with _a:
                    _datasets, _dataset_err = _discover_bigquery_datasets(project_id.strip()) if project_id.strip() else ([], None)
                    _fallback_ds = _row.get("dataset") or "analytics_layer"
                    _dataset_options = _datasets if _datasets else [_fallback_ds]
                    _ds = st.selectbox(
                        "Dataset" if _i == 0 else f"Dataset {_i+1}",
                        _dataset_options,
                        index=_dataset_options.index(_fallback_ds) if _fallback_ds in _dataset_options else 0,
                        key=f"ds_select_{_i}",
                        help="Search by typing in this dropdown. Values are loaded from BigQuery for the selected project.",
                        label_visibility="visible" if _i == 0 else "collapsed",
                    )
                    if _dataset_err:
                        st.caption(f"Could not load datasets from BigQuery; showing current value only. {_dataset_err}")
                with _b:
                    _tables, _table_err = _discover_bigquery_tables(project_id.strip(), _ds) if project_id.strip() and _ds else ([], None)
                    _fallback_tb = _row.get("table") or "claims_summary"
                    _table_options = _tables if _tables else [_fallback_tb]
                    _tb = st.selectbox(
                        "Table" if _i == 0 else f"Table {_i+1}",
                        _table_options,
                        index=_table_options.index(_fallback_tb) if _fallback_tb in _table_options else 0,
                        key=f"tb_select_{_i}",
                        help="Search by typing in this dropdown. Values are loaded from the selected BigQuery dataset.",
                        label_visibility="visible" if _i == 0 else "collapsed",
                    )
                    if _table_err:
                        st.caption(f"Could not load tables from BigQuery; showing current value only. {_table_err}")
                with _c:
                    if _i > 0 and st.button("✕", key=f"rm_{_i}", help="Remove"):
                        tables.pop(_i); st.rerun()
                _updated.append({"dataset": _ds, "table": _tb})
            st.session_state.tables = _updated
            if st.button("＋ Add another table", key="add_another_table_btn"):
                st.session_state.tables.append({"dataset": "analytics_layer", "table": "claims_summary"}); st.rerun()

        # Output destination
        st.markdown('<p class="sec-label">Output Destination</p>', unsafe_allow_html=True)
        save_dest = st.radio(
            "Output Destination",
            ["Save locally", "Save in GCS bucket"],
            horizontal=True, label_visibility="collapsed",
            key="save_dest_radio",
        )

        if save_dest == "Save locally":
            _oc1, _oc2 = st.columns([3, 2])
            with _oc1:
                out_dir = st.text_input("Directory", value=str(ROOT), placeholder="/path/to/outputs",
                                        key="out_dir_input")
            with _oc2:
                out_prefix = st.text_input("File prefix", value="Attestation_Pack",
                                           key="out_prefix_input")
            gcs_bucket = ""
        else:
            gcs_bucket = st.text_input(
                "Bucket name", value="attestation_packs",
                help="GCS bucket where artifacts will be uploaded. Must already exist.",
                key="gcs_bucket_input",
            )
            st.markdown(
                '<div class="inline-info">'
                'Artifacts will be saved to: <code>gs://&lt;bucket&gt;/&lt;dataset&gt;_&lt;table&gt;/</code>'
                '</div>',
                unsafe_allow_html=True,
            )
            out_dir    = str(ROOT)
            out_prefix = st.text_input("Local file prefix", value="Attestation_Pack",
                                        help="Prefix for the temporary local file before GCS upload.",
                                        key="local_prefix_input")

        # Options
        st.markdown('<p class="sec-label">Options</p>', unsafe_allow_html=True)
        from shared.tools.report_templates import report_template_options

        _template_options = report_template_options()
        _template_ids = [option["id"] for option in _template_options]
        _template_labels = {option["id"]: option["label"] for option in _template_options}
        _template_help = {option["id"]: option for option in _template_options}
        if st.session_state.report_template not in _template_ids:
            st.session_state.report_template = "audit_attestation"
        report_template = st.selectbox(
            "Report format",
            _template_ids,
            index=_template_ids.index(st.session_state.report_template),
            format_func=lambda template_id: _template_labels[template_id],
            key="report_template_select",
            help="Choose the report format based on audience and business need.",
        )
        st.session_state.report_template = report_template
        _template = _template_help[report_template]
        st.caption(f"Audience: {_template['audience']} · {_template['description']}")

        capture_logs = st.checkbox(
            "Save debug logs",
            value=st.session_state.capture_logs,
            key="capture_logs_checkbox",
            help=(
                "Saves a detailed step-by-step JSONL log of the entire workflow. "
                "If unchecked, no log file is created."
            ),
        )
        st.session_state.capture_logs = capture_logs

        log_dir_val: str | None = None
        if capture_logs:
            log_dir_val = st.text_input(
                "Log directory", value=str(ROOT), placeholder="/path/to/logs",
                key="log_dir_input",
                help="Where to save the workflow_debug_*.jsonl file",
            )

        enable_hitl = st.checkbox(
            "Enable Human-in-the-Loop (HITL)",
            value=False,
            key="enable_hitl_checkbox",
            help=(
                "Pause the workflow at two checkpoints — after lineage ingestion and after AI analysis — "
                "so a human can review and approve before proceeding. "
                "Use the Checkpoints tab to approve or reject."
            ),
        )

    # ── Right: live progress panel ─────────────────────────────────────────────
    with col_prog:
        _prog_slot   = st.empty()
        _tl_header   = st.empty()
        _tl_slot     = st.empty()
        _status_slot = st.empty()

        if not st.session_state.running and not st.session_state.done:
            _prog_slot.markdown(
                '<div style="opacity:.3; font-size:13px; padding:40px 0; text-align:center;">'
                'Progress and execution timeline will appear here once generation starts.'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            # Progress bars
            _prog_html = "".join(
                _progress_bar_html(
                    _STAGE_PROGRESS.get(st.session_state.run_states.get(m["run_id"], "RECEIVED"), 0.0),
                    f"{m['dataset']}.{m['table']}",
                    st.session_state.run_states.get(m["run_id"], "RECEIVED"),
                )
                for m in st.session_state.run_meta
            )
            _prog_slot.markdown(_prog_html, unsafe_allow_html=True)

            # Execution timeline (first run)
            if st.session_state.run_meta:
                _first = st.session_state.run_meta[0]["run_id"]
                _tl_header.markdown('<p class="sec-label" style="margin-top:18px;">Execution Log</p>',
                                     unsafe_allow_html=True)
                _tl_slot.markdown(
                    _exec_timeline_html(_first, st.session_state.running),
                    unsafe_allow_html=True,
                )

            # Completion summary
            if st.session_state.done:
                _ok = sum(
                    1 for m in st.session_state.run_meta
                    if (st.session_state.run_holders.get(m["run_id"]) or [("", None)])[0][0] == "ok"
                    and "COMPLETED" in getattr(
                        (st.session_state.run_holders.get(m["run_id"]) or
                         [(None, type("_", (), {"state": type("_", (), {"value": ""})()})())])[0][1],
                        "state", type("_", (), {"value": ""})()
                    ).value
                )
                _first_rid   = st.session_state.run_meta[0]["run_id"] if st.session_state.run_meta else ""
                _dur_display = _fmt_dur(st.session_state.run_durations.get(_first_rid, 0))
                _status_slot.markdown(
                    f'<div class="inline-ok" style="margin-top:12px;">'
                    f'{"✓" if _ok else "⚠"} {_ok} of {len(st.session_state.run_meta)} report(s) complete'
                    f'{f" · {_dur_display}" if _dur_display != "—" else ""}'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    # ── Generate button ────────────────────────────────────────────────────────
    st.divider()
    _btn_label = "Generate Reports" if st.session_state.multi_report else "Generate Report"
    _generate  = st.button(
        _btn_label, type="primary",
        disabled=st.session_state.running,
        width="stretch",
        key="generate_btn",
    )

    if _generate:
        from agents.orchestrator.workflow import LineageWorkflowRequest

        _valid = [
            t for t in st.session_state.tables
            if t.get("dataset", "").strip() and t.get("table", "").strip()
        ]
        if not _valid:
            st.error("Please fill in at least one dataset and table name before generating.")
        else:
            _gcs_config = (
                {"bucket": gcs_bucket.strip(), "prefix": "", "project_id": project_id.strip()}
                if save_dest == "Save in GCS bucket" and gcs_bucket.strip()
                else None
            )

            # Preserve completed runs to saved_reports before reset
            for _prev in st.session_state.run_meta:
                _prev_rid = _prev["run_id"]
                _prev_h   = st.session_state.run_holders.get(_prev_rid, [])
                if _prev_h:
                    st.session_state.saved_reports.append({
                        "run_id":             _prev_rid,
                        "dataset":            _prev["dataset"],
                        "table":              _prev["table"],
                        "created_at":         _prev.get("created_at", ""),
                        "holder":             _prev_h,
                        "gcs_uris":           st.session_state.gcs_uris.get(_prev_rid, {}),
                        "gcs_errors":         st.session_state.gcs_errors.get(_prev_rid, {}),
                        "duration":           st.session_state.run_durations.get(_prev_rid, 0),
                        "lineage_table_count": st.session_state.run_lineage_counts.get(_prev_rid, 0),
                        "report_template":     _prev.get("report_template", "audit_attestation"),
                        "lineage_viz_payload": st.session_state.lineage_viz_payloads.get(_prev_rid),
                    })

            # Reset per-generation state (saved_reports intentionally NOT cleared)
            st.session_state.running          = True
            st.session_state.done             = False
            st.session_state.run_queues       = {}
            st.session_state.run_holders      = {}
            st.session_state.run_threads      = {}
            st.session_state.run_states       = {}
            st.session_state.run_done_states  = {}
            st.session_state.run_messages     = {}
            st.session_state.run_meta         = []
            st.session_state.view_pdf         = {}
            st.session_state.gcs_uris         = {}
            st.session_state.gcs_errors       = {}
            st.session_state.execution_log    = {}
            st.session_state.run_durations    = {}
            st.session_state.run_lineage_counts = {}
            st.session_state.lineage_viz_payloads = {}
            st.session_state.lineage_viz_selected_run = ""
            st.session_state.lineage_viz_focus = ""
            st.session_state.lineage_viz_collapsed = []

            for _entry in _valid:
                _ds   = _entry["dataset"].strip()
                _tb   = _entry["table"].strip()
                _rid  = uuid4().hex
                _stem = f"{out_prefix}_{_tb}" if len(_valid) > 1 else out_prefix
                _out_pdf  = str(Path(out_dir) / f"{_stem}.pdf")
                _out_md   = str(Path(out_dir) / f"{_stem}.md")
                _dbg_path = (
                    str(Path(log_dir_val or ROOT) / f"workflow_debug_{_rid}.jsonl")
                    if capture_logs else None
                )

                _req = LineageWorkflowRequest(
                    project_id=project_id,
                    location=location,
                    llm_location=llm_loc_override.strip() or None,
                    dataset=_ds,
                    table=_tb,
                    model=model,
                    lineage_file=lineage_file,
                    save_lineage=save_lineage_path,
                    output_md=_out_md,
                    output_pdf=_out_pdf,
                    run_id=_rid,
                    max_retries=max_retries,
                    allow_partial=allow_partial,
                    debug_log_path=_dbg_path,
                    capture_llm_payloads=capture_logs,
                    generate_pdf=True,
                    domain_context=domain_context,
                    report_template=report_template,
                    enable_hitl=enable_hitl,
                )

                _q      = Queue()
                _holder: list = []
                _t = threading.Thread(
                    target=_worker,
                    args=(_req, _q, _holder, capture_logs, _gcs_config),
                    daemon=True,
                )

                st.session_state.run_queues[_rid]       = _q
                st.session_state.run_holders[_rid]      = _holder
                st.session_state.run_threads[_rid]      = _t
                st.session_state.run_states[_rid]       = "RECEIVED"
                st.session_state.run_done_states[_rid]  = set()
                st.session_state.run_messages[_rid]     = "Starting…"
                st.session_state.run_meta.append({
                    "run_id":     _rid,
                    "dataset":    _ds,
                    "table":      _tb,
                    "pdf":        _out_pdf,
                    "md":         _out_md,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "report_template": report_template,
                })
                _t.start()

            st.rerun()

    # Completion feedback below the button.
    # IMPORTANT: use st.empty() so this section always occupies exactly ONE stable
    # slot in the widget tree regardless of whether done=True or done=False.
    # Without this, conditional st.error()/st.success() calls below the button
    # shift the widget-tree positions on every other render, causing Streamlit to
    # lose track of the "generate_btn" click event on even-numbered clicks.
    _feedback_slot = st.empty()
    if st.session_state.done:
        with _feedback_slot.container():
            for _m in st.session_state.run_meta:
                _h = st.session_state.run_holders.get(_m["run_id"], [])
                if _h:
                    _s2, _v2 = _h[0]
                    if _s2 == "error":
                        st.error(f"{_m['dataset']}.{_m['table']}: {_v2}")
                    elif "COMPLETED" not in getattr(
                        _v2, "state", type("_", (), {"value": ""})()
                    ).value:
                        st.error(f"{_m['dataset']}.{_m['table']}: {getattr(_v2, 'error', 'Unknown error')}")

            _done_ok = sum(
                1 for _m in st.session_state.run_meta
                if (st.session_state.run_holders.get(_m["run_id"]) or [("x", None)])[0][0] == "ok"
                and "COMPLETED" in getattr(
                    (st.session_state.run_holders.get(_m["run_id"]) or
                     [(None, type("_", (), {"state": type("_", (), {"value": ""})()})())])[0][1],
                    "state", type("_", (), {"value": ""})()
                ).value
            )
            if _done_ok:
                st.success(f"{_done_ok} report(s) ready — open the **Reports** tab to view them.")


# ═══════════════════════════════ REPORTS TAB ══════════════════════════════════
with tab_reports:
    _has_saved  = bool(st.session_state.saved_reports)
    _has_active = bool(st.session_state.run_meta)

    if not _has_saved and not _has_active:
        st.markdown(
            '<div class="empty-state">'
            '📋 No reports yet — head to the Generate tab to get started.'
            '</div>',
            unsafe_allow_html=True,
        )
    else:
        # Search / filter
        _filter = st.text_input(
            "Search reports",
            value=st.session_state.report_filter,
            placeholder="Filter by table name, dataset, or status…",
            label_visibility="visible",
        )
        st.session_state.report_filter = _filter.strip().lower()

        def _matches(dataset: str, table: str, holder: list) -> bool:
            if not st.session_state.report_filter:
                return True
            q = st.session_state.report_filter
            lbl = f"{dataset}.{table}".lower()
            stat = _report_status(holder).lower()
            return q in lbl or q in stat

        # ── Current / in-progress runs ─────────────────────────────────────────
        if _has_active:
            _active_filtered = [
                m for m in st.session_state.run_meta
                if _matches(m["dataset"], m["table"],
                            st.session_state.run_holders.get(m["run_id"], []))
            ]
            if _active_filtered:
                st.markdown('<p class="sec-label">Current Session</p>', unsafe_allow_html=True)
                for _meta in _active_filtered:
                    _rid = _meta["run_id"]
                    _render_report_card(
                        rid        = _rid,
                        label      = f"{_meta['dataset']}.{_meta['table']}",
                        created_at = _meta.get("created_at", ""),
                        holder     = st.session_state.run_holders.get(_rid, []),
                        gcs_uris   = st.session_state.gcs_uris.get(_rid, {}),
                        gcs_errs   = st.session_state.gcs_errors.get(_rid, {}),
                        is_running = st.session_state.running,
                        cur_state  = st.session_state.run_states.get(_rid, "RECEIVED"),
                        expand     = True,
                        duration   = st.session_state.run_durations.get(_rid, 0),
                        lineage_table_count = st.session_state.run_lineage_counts.get(_rid, 0),
                    )

        # ── Historical reports ─────────────────────────────────────────────────
        if _has_saved:
            _saved_filtered = [
                s for s in reversed(st.session_state.saved_reports)
                if _matches(s["dataset"], s["table"], s.get("holder", []))
            ]
            if _saved_filtered:
                st.markdown('<p class="sec-label">Previous Reports</p>', unsafe_allow_html=True)
                for _saved in _saved_filtered:
                    _render_report_card(
                        rid        = _saved["run_id"],
                        label      = f"{_saved['dataset']}.{_saved['table']}",
                        created_at = _saved.get("created_at", ""),
                        holder     = _saved["holder"],
                        gcs_uris   = _saved.get("gcs_uris", {}),
                        gcs_errs   = _saved.get("gcs_errors", {}),
                        expand     = False,
                        duration   = _saved.get("duration", 0),
                        lineage_table_count = _saved.get("lineage_table_count", 0),
                    )

        if st.session_state.report_filter and not (
            (_has_active and any(
                _matches(m["dataset"], m["table"],
                         st.session_state.run_holders.get(m["run_id"], []))
                for m in st.session_state.run_meta
            )) or (_has_saved and any(
                _matches(s["dataset"], s["table"], s.get("holder", []))
                for s in st.session_state.saved_reports
            ))
        ):
            st.markdown(
                '<div class="empty-state">No reports match that filter.</div>',
                unsafe_allow_html=True,
            )


# ═══════════════════════════════ GUARDRAILS TAB ═══════════════════════════════
with tab_guardrails:
    st.header("🛡️ Guardrail Management")
    st.markdown("Manage validation rules that check your lineage data for quality, compliance, and business logic.")
    
    # Import guardrail components
    from shared.tools.guardrail_engine import GuardrailEngine, GuardrailRule
    import yaml
    
    # Initialize engine
    engine = GuardrailEngine()
    
    # Summary metrics
    col1, col2, col3, col4 = st.columns(4)
    total_rules = len(engine.rules)
    enabled_rules = engine.get_enabled_count()
    disabled_rules = engine.get_disabled_count()
    
    col1.metric("Total Rules", total_rules)
    col2.metric("Active", enabled_rules)
    col3.metric("Inactive", disabled_rules)
    col4.metric("📚 Templates", 8)
    
    st.divider()
    
    # Add new guardrail section
    with st.expander("➕ Add New Guardrail", expanded=False):
        st.markdown("Create a custom validation rule for your lineage analysis.")
        
        with st.form("add_guardrail_form"):
            col_a, col_b = st.columns(2)
            
            rule_name = col_a.text_input(
                "Rule Name*",
                placeholder="e.g., Minimum Row Count Check",
                help="A descriptive name for this rule"
            )
            
            rule_type = col_b.selectbox(
                "Type*",
                ["data_quality", "compliance", "business_logic", "risk_assessment"],
                help="Category of this validation rule"
            )
            
            col_c, col_d = st.columns(2)
            
            severity = col_c.selectbox(
                "Severity*",
                ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
                index=1,
                help="How serious is this violation?"
            )
            
            action = col_d.selectbox(
                "Action*",
                ["WARN", "REQUIRE_APPROVAL", "BLOCK"],
                help="What to do when this rule is violated"
            )
            
            condition = st.text_area(
                "Condition (Python expression)*",
                placeholder="table_num_rows < 100 and table_environment == 'production'",
                help="Python expression that returns True when rule is violated. Available variables: table_name, table_num_rows, table_environment, table_contains_pii, table_criticality, table_hours_since_update, table_downstream_count, table_upstream_count, table_has_backup, lineage_edge_count",
                height=100
            )
            
            message = st.text_input(
                "Message*",
                placeholder="Table {table_name} has only {table_num_rows} rows (expected: >100)",
                help="Message shown when rule is violated. Use {variable_name} for dynamic values"
            )
            
            justification = st.text_area(
                "Justification",
                placeholder="Why is this rule needed? (optional)",
                help="Explain the business reason for this rule"
            )
            
            col_e, col_f = st.columns(2)
            
            priority = col_e.number_input(
                "Priority",
                min_value=0,
                max_value=100,
                value=10,
                help="Higher priority rules are evaluated first (0-100)"
            )
            
            user_email = col_f.text_input(
                "Your Email*",
                placeholder="user@company.com",
                help="Who is creating this rule?"
            )
            
            submitted = st.form_submit_button("✅ Add Guardrail", type="primary", width="stretch")
            
            if submitted:
                # Validate required fields
                if not all([rule_name, condition, message, user_email]):
                    st.error("❌ Please fill in all required fields (*)")
                else:
                    try:
                        # Create new rule
                        new_rule = GuardrailRule(
                            id=f"GR-{uuid4().hex[:8]}",
                            name=rule_name,
                            type=rule_type,
                            condition=condition,
                            severity=severity,
                            action=action,
                            message=message,
                            created_by=user_email,
                            created_at=datetime.now(timezone.utc).isoformat(),
                            enabled=True,
                            justification=justification,
                            priority=int(priority)
                        )
                        
                        # Add to engine
                        engine.add_rule(new_rule)
                        st.success(f"✅ Guardrail '{rule_name}' added successfully!")
                        time.sleep(1)
                        st.rerun()
                        
                    except Exception as e:
                        st.error(f"❌ Error adding guardrail: {e}")
    
    # Load from templates section
    with st.expander("📚 Load from Templates", expanded=False):
        st.markdown("Quick-start with pre-built guardrail templates:")
        
        templates_file = Path("guardrails/default_templates.yaml")
        if templates_file.exists():
            templates_data = yaml.safe_load(templates_file.read_text(encoding="utf-8"))
            templates = templates_data.get("templates", [])
            
            if templates:
                for template in templates:
                    with st.container():
                        col_t1, col_t2 = st.columns([5, 1])
                        
                        with col_t1:
                            st.markdown(f"**{template['name']}**")
                            st.caption(f"{template.get('description', '')} | Type: {template['type']} | Severity: {template['severity']} | Action: {template['action']}")
                        
                        with col_t2:
                            if st.button("Load", key=f"load_{template['id']}", width="stretch"):
                                # Create rule from template
                                try:
                                    new_rule = GuardrailRule(
                                        id=f"GR-{uuid4().hex[:8]}",
                                        name=template['name'],
                                        type=template['type'],
                                        condition=template['condition'],
                                        severity=template['severity'],
                                        action=template['action'],
                                        message=template['message'],
                                        created_by="template",
                                        created_at=datetime.now(timezone.utc).isoformat(),
                                        enabled=True,
                                        justification=template.get('description', ''),
                                        priority=10
                                    )
                                    engine.add_rule(new_rule)
                                    st.success(f"✅ Loaded template: {template['name']}")
                                    time.sleep(1)
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"❌ Error loading template: {e}")
                        
                        st.divider()
            else:
                st.info("No templates available")
        else:
            st.warning("Templates file not found")
    
    st.divider()

    # ── Guardrail Evaluation ───────────────────────────────────────────────────
    st.subheader("🧪 Test Guardrails Against Data")
    st.caption("Paste lineage context data and run all enabled rules to see what passes and what triggers.")

    _SAMPLE_CONTEXT = {
        "table_name": "revenue",
        "lineage_edge_count": 0,
        "table_downstream_count": 5,
        "table_upstream_count": 2,
        "table_num_rows": 500,
        "table_environment": "production",
        "table_contains_pii": False,
        "table_has_backup": True,
        "table_criticality": "HIGH",
        "table_hours_since_update": 12,
    }

    if "gr_eval_context" not in st.session_state:
        st.session_state.gr_eval_context = json.dumps(_SAMPLE_CONTEXT, indent=2)
    if "gr_eval_results" not in st.session_state:
        st.session_state.gr_eval_results = None

    ctx_input = st.text_area(
        "Context JSON",
        value=st.session_state.gr_eval_context,
        height=180,
        label_visibility="collapsed",
        help="Variables available in rule conditions: table_name, lineage_edge_count, table_downstream_count, table_upstream_count, table_num_rows, table_environment, table_contains_pii, table_has_backup, table_criticality, table_hours_since_update",
    )

    if st.button("▶ Run Evaluation", type="primary"):
        try:
            ctx = json.loads(ctx_input)
            st.session_state.gr_eval_context = ctx_input
            violations = engine.evaluate(ctx)
            violation_map = {v.rule_id: v for v in violations}
            enabled = [r for r in engine.rules if r.enabled]

            passed      = [r for r in enabled if r.id not in violation_map]
            warns       = [v for v in violations if v.action == "WARN"]
            needs_review= [v for v in violations if v.action == "REQUIRE_APPROVAL"]
            blocked     = [v for v in violations if v.action == "BLOCK"]

            st.session_state.gr_eval_results = {
                "enabled": enabled,
                "violation_map": violation_map,
                "passed": passed,
                "warns": warns,
                "needs_review": needs_review,
                "blocked": blocked,
            }
        except json.JSONDecodeError as exc:
            st.error(f"Invalid JSON: {exc}")
            st.session_state.gr_eval_results = None

    res = st.session_state.gr_eval_results
    if res is not None:
        st.markdown("#### Results")

        ec1, ec2, ec3, ec4 = st.columns(4)
        ec1.metric("✅ Passed",      len(res["passed"]))
        ec2.metric("⚠️ Warnings",    len(res["warns"]))
        ec3.metric("🔍 Needs Review",len(res["needs_review"]))
        ec4.metric("🚫 Blocked",     len(res["blocked"]))

        st.divider()

        _ACTION_ICON = {"WARN": "⚠️", "REQUIRE_APPROVAL": "🔍", "BLOCK": "🚫"}
        _SEV_ICON    = {"LOW": "🟢", "MEDIUM": "🟡", "HIGH": "🟠", "CRITICAL": "🔴"}

        for rule in res["enabled"]:
            if rule.id in res["violation_map"]:
                v    = res["violation_map"][rule.id]
                icon = _ACTION_ICON.get(v.action, "❓")
                sev  = _SEV_ICON.get(v.severity, "⚪")
                st.markdown(
                    f"{icon} {sev} **{rule.name}** &nbsp;—&nbsp; `{v.action}`",
                    unsafe_allow_html=True,
                )
                st.caption(f"↳ {v.message}")
            else:
                st.markdown(f"✅ **{rule.name}** — passed")

        if not res["enabled"]:
            st.info("No enabled rules to evaluate.")

    st.divider()

    _SEV_COLOR = {"LOW": "🟢", "MEDIUM": "🟡", "HIGH": "🟠", "CRITICAL": "🔴"}

    _active_rules   = [r for r in engine.rules if r.enabled]
    _inactive_rules = [r for r in engine.rules if not r.enabled]

    # ── Active rules ───────────────────────────────────────────────────────────
    st.subheader(f"✅ Active Rules ({len(_active_rules)})")

    if not _active_rules:
        st.info("No active rules. Enable a rule from the Inactive / Templates section below, or add a new one above.")
    else:
        _filter_type = st.selectbox(
            "Filter by Type",
            ["All", "data_quality", "compliance", "business_logic", "risk_assessment"],
            key="active_filter_type",
        )
        _shown = _active_rules if _filter_type == "All" else [r for r in _active_rules if r.type == _filter_type]
        st.caption(f"Showing {len(_shown)} of {len(_active_rules)} active rules")

        for rule in _shown:
            _sev = _SEV_COLOR.get(rule.severity, "⚪")
            with st.expander(f"✅ {_sev} {rule.name}", expanded=False):
                col_r1, col_r2, col_r3 = st.columns(3)
                col_r1.markdown(f"**Type:** `{rule.type}`")
                col_r2.markdown(f"**Severity:** `{rule.severity}`")
                col_r3.markdown(f"**Action:** `{rule.action}`")

                st.markdown(f"**Condition:** `{rule.condition}`")
                st.markdown(f"**Message:** {rule.message}")

                if rule.justification:
                    st.markdown(f"**Justification:** {rule.justification}")

                st.caption(f"Created by {rule.created_by} on {_fmt_ts(rule.created_at)} | Priority: {rule.priority} | ID: {rule.id}")
                st.divider()

                col_b1, col_b2, col_b3, _ = st.columns(4)

                if col_b1.button("Disable", key=f"toggle_{rule.id}", width="stretch"):
                    engine.update_rule(rule.id, {"enabled": False})
                    st.success(f"Disabled rule: {rule.name}")
                    time.sleep(0.5)
                    st.rerun()

                if col_b2.button("🗑️ Delete", key=f"delete_{rule.id}", width="stretch"):
                    if st.session_state.get(f"confirm_delete_{rule.id}", False):
                        engine.remove_rule(rule.id)
                        st.success(f"Deleted guardrail: {rule.name}")
                        time.sleep(0.5)
                        st.rerun()
                    else:
                        st.session_state[f"confirm_delete_{rule.id}"] = True
                        st.warning("Click again to confirm deletion")

                if col_b3.button("📊 Priority", key=f"priority_{rule.id}", width="stretch"):
                    st.session_state[f"edit_priority_{rule.id}"] = True

                if st.session_state.get(f"edit_priority_{rule.id}", False):
                    new_priority = st.number_input(
                        "New Priority", min_value=0, max_value=100,
                        value=rule.priority, key=f"priority_input_{rule.id}",
                    )
                    if st.button("Save Priority", key=f"save_priority_{rule.id}"):
                        engine.update_rule(rule.id, {"priority": new_priority})
                        st.session_state[f"edit_priority_{rule.id}"] = False
                        st.success("Priority updated!")
                        time.sleep(0.5)
                        st.rerun()

    # ── Inactive rules / templates ─────────────────────────────────────────────
    if _inactive_rules:
        st.divider()
        with st.expander(f"📋 Inactive Rules / Templates ({len(_inactive_rules)})", expanded=False):
            st.caption("These rules are defined but not enforced. Click **Enable** to activate, or **Delete** to remove.")
            for rule in _inactive_rules:
                _sev = _SEV_COLOR.get(rule.severity, "⚪")
                col_t1, col_t2, col_t3 = st.columns([5, 1, 1])
                with col_t1:
                    st.markdown(f"**{_sev} {rule.name}**")
                    st.caption(
                        f"`{rule.type}` | Severity: `{rule.severity}` | Action: `{rule.action}` "
                        f"| `{rule.condition}`"
                    )
                    if rule.justification:
                        st.caption(f"_{rule.justification}_")
                with col_t2:
                    if st.button("Enable", key=f"enable_tmpl_{rule.id}", width="stretch"):
                        engine.update_rule(rule.id, {"enabled": True})
                        st.rerun()
                with col_t3:
                    if st.button("🗑️", key=f"delete_tmpl_{rule.id}", width="stretch",
                                 help="Delete this rule permanently"):
                        engine.remove_rule(rule.id)
                        st.rerun()
                st.divider()


# ═══════════════════════════════ CHECKPOINTS TAB ══════════════════════════════
with tab_checkpoints:
    from shared.tools.checkpoint_manager import CheckpointManager, CheckpointDecision

    _cp_manager = CheckpointManager()
    _pending    = _cp_manager.get_pending_checkpoints()

    if not _pending:
        st.info("🎉 No pending checkpoints. All workflows are either completed or running without HITL.")
        st.markdown("To enable HITL, check **Enable Human-in-the-Loop (HITL)** in the Generate tab Options section before generating a report.")
    else:
        st.markdown(f"### {len(_pending)} Checkpoint(s) Awaiting Review")

        # ── Single email input (shared across all checkpoints) ─────────────────
        if "cp_reviewer_email" not in st.session_state:
            st.session_state.cp_reviewer_email = ""
        if "cp_staged" not in st.session_state:
            st.session_state.cp_staged = {}

        _col_email, _col_dismiss = st.columns([3, 1])
        with _col_email:
            _reviewer_email = st.text_input(
                "📧 Reviewer Email (applies to all decisions)",
                value=st.session_state.cp_reviewer_email,
                placeholder="you@company.com",
                key="cp_email_input",
            )
            st.session_state.cp_reviewer_email = _reviewer_email
        with _col_dismiss:
            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("🗑️ Dismiss All", width="stretch",
                         help="Mark all pending checkpoints as approved/dismissed (clears the queue)"):
                for _dcp in _pending:
                    try:
                        _cp_manager.save_decision(
                            _dcp["checkpoint_id"],
                            CheckpointDecision(
                                action="APPROVE",
                                user_email=_reviewer_email.strip() or "system",
                                timestamp=datetime.now(timezone.utc).isoformat(),
                                justification="Dismissed — stale checkpoint cleared by reviewer",
                            ),
                        )
                    except Exception:
                        pass
                st.session_state.cp_staged = {}
                st.rerun()
        st.divider()

# ── Per-checkpoint cards ───────────────────────────────────────────────
        for _cp in _pending:
            _cid   = _cp["checkpoint_id"]
            _cname = _cp["checkpoint_name"]
            _rid   = _cp["run_id"]
            _cat   = _cp["created_at"]
            _cdata = _cp["data"]

            _staged = st.session_state.cp_staged.get(_cid, {})
            _is_staged = bool(_staged)
            _card_icon = "✅" if _is_staged else "⏸️"
            _card_label = f"{_card_icon} {_cname.replace('_', ' ').title()}  ·  Run `{_rid[:8]}`  ·  {_fmt_ts(_cat)}"

            with st.expander(_card_label, expanded=not _is_staged):
                # ── Data summary ───────────────────────────────────────────────
                st.markdown("#### 📊 Data Summary")
                if _cname == "post_ingestion":
                    _ti = _cdata.get("table", "N/A")
                    _c1, _c2, _c3 = st.columns(3)
                    _c1.metric("Table", _ti if isinstance(_ti, str) else str(_ti))
                    _c2.metric("Lineage Edges", len(_cdata.get("lineage", [])))
                    _c3.metric("Columns", len(_cdata.get("columns", [])))
                    with st.expander("View sample edges"):
                        st.json(_cdata.get("lineage", [])[:10])
                elif _cname == "post_analysis":
                    _s = _cdata.get("summary", {})
                    _c1, _c2, _c3, _c4 = st.columns(4)
                    _c1.metric("Health",  _s.get("overall_health", "N/A"))
                    _c2.metric("Nodes",   _s.get("total_nodes", 0))
                    _c3.metric("Edges",   _s.get("total_edges", 0))
                    _c4.metric("Risks",   len(_cdata.get("risk_assessment", [])))
                    _risks = _cdata.get("risk_assessment", [])
                    if _risks:
                        st.markdown("**Top Risks:**")
                        for _r in _risks[:3]:
                            _si = {"LOW":"🟢","MEDIUM":"🟡","HIGH":"🟠","CRITICAL":"🔴"}.get(_r.get("severity",""),"⚪")
                            st.caption(f"{_si} {_r.get('risk_id','')}: {_r.get('risk_type','')} — {_r.get('rationale','')}")
                    with st.expander("View full analysis"):
                        st.json(_cdata)

                st.divider()

                # ── Decision (no email — shared above) ────────────────────────
                st.markdown("#### 🎯 Your Decision")

                _action = st.radio(
                    "Action",
                    ["APPROVE", "REJECT", "EDIT", "ADD_GUARDRAIL"],
                    index=["APPROVE","REJECT","EDIT","ADD_GUARDRAIL"].index(_staged.get("action","APPROVE")),
                    horizontal=True,
                    key=f"action_{_cid}",
                )
                _just = st.text_area(
                    "Justification (optional)",
                    value=_staged.get("justification", ""),
                    placeholder="Why are you making this decision?",
                    key=f"just_{_cid}",
                )

                _edits        = None
                _new_guardrail = None

                if _action == "EDIT":
                    st.warning("⚠️ Editing data directly affects workflow results. Use with caution.")
                    _edits_raw = st.text_area(
                        "Edits (JSON)",
                        value=json.dumps(_staged.get("edits") or {}, indent=2),
                        height=150,
                        key=f"edits_{_cid}",
                    )
                    try:
                        _edits = json.loads(_edits_raw)
                    except json.JSONDecodeError:
                        st.error("Invalid JSON")

                elif _action == "ADD_GUARDRAIL":
                    st.info("Define a new guardrail rule based on what you see here.")
                    _gr_name = st.text_input("Rule Name*", key=f"gr_name_{_cid}")
                    _gr_cond = st.text_input("Condition*", placeholder="lineage_edge_count == 0", key=f"gr_cond_{_cid}")
                    _gr_msg  = st.text_input("Message*",   placeholder="Table {table_name} …",    key=f"gr_msg_{_cid}")
                    _grc1, _grc2 = st.columns(2)
                    _gr_sev  = _grc1.selectbox("Severity", ["LOW","MEDIUM","HIGH","CRITICAL"], index=1, key=f"gr_sev_{_cid}")
                    _gr_act  = _grc2.selectbox("Action",   ["WARN","REQUIRE_APPROVAL","BLOCK"],       key=f"gr_act_{_cid}")
                    if _gr_name and _gr_cond and _gr_msg:
                        _new_guardrail = {
                            "id": f"GR-{uuid4().hex[:8]}",
                            "name": _gr_name, "type": "data_quality",
                            "condition": _gr_cond, "severity": _gr_sev,
                            "action": _gr_act, "message": _gr_msg,
                            "created_by": _reviewer_email or "reviewer",
                            "created_at": datetime.now(timezone.utc).isoformat(),
                            "enabled": True,
                            "justification": f"Added during {_cname} review",
                            "priority": 10,
                        }

                _btn_col1, _btn_col2 = st.columns([3, 1])
                with _btn_col2:
                    if st.button("🗑️ Dismiss", key=f"dismiss_{_cid}", width="stretch",
                                 help="Mark this checkpoint as approved/dismissed"):
                        try:
                            _cp_manager.save_decision(
                                _cid,
                                CheckpointDecision(
                                    action="APPROVE",
                                    user_email=_reviewer_email.strip() or "system",
                                    timestamp=datetime.now(timezone.utc).isoformat(),
                                    justification="Dismissed by reviewer",
                                ),
                            )
                            st.session_state.cp_staged.pop(_cid, None)
                        except Exception as _ex:
                            st.error(str(_ex))
                        st.rerun()
                with _btn_col1:
                    if st.button(
                        f"{'✏️ Update' if _is_staged else '📌 Stage'} Decision",
                        key=f"stage_{_cid}",
                        width="stretch",
                    ):
                        st.session_state.cp_staged[_cid] = {
                            "action":        _action,
                            "justification": _just,
                            "edits":         _edits,
                            "new_guardrail": _new_guardrail,
                        }
                        st.rerun()

                if _is_staged:
                    st.markdown(
                        f'<div class="inline-ok" style="font-size:13px;">'
                        f'📌 Staged: <b>{_staged["action"]}</b>'
                        f'{"  ·  " + _staged["justification"] if _staged.get("justification") else ""}'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

        # ── Submit All button ──────────────────────────────────────────────────
        st.divider()
        _staged_ids = list(st.session_state.cp_staged.keys())
        _pending_ids = [c["checkpoint_id"] for c in _pending]
        _unaddressed = [i for i in _pending_ids if i not in _staged_ids]

        if _unaddressed:
            st.warning(f"⏳ {len(_unaddressed)} checkpoint(s) not yet staged — stage all before submitting.")
        else:
            st.success(f"✅ All {len(_pending_ids)} checkpoint(s) staged and ready to submit.")

        _submit_all = st.button(
            f"✅ Submit All {len(_staged_ids)} Decision(s)",
            type="primary",
            disabled=(not _staged_ids or bool(_unaddressed) or not _reviewer_email.strip()),
            width="stretch",
        )
        if not _reviewer_email.strip():
            st.caption("⬆ Enter your reviewer email above to enable submission.")

        if _submit_all:
            _errors = []
            for _cid, _dec in st.session_state.cp_staged.items():
                try:
                    _cp_manager.save_decision(
                        _cid,
                        CheckpointDecision(
                            action=_dec["action"],
                            user_email=_reviewer_email.strip(),
                            timestamp=datetime.now(timezone.utc).isoformat(),
                            justification=_dec.get("justification") or f"{_dec['action']} by reviewer",
                            edits=_dec.get("edits"),
                            new_guardrail=_dec.get("new_guardrail"),
                        ),
                    )
                except Exception as _exc:
                    _errors.append(f"{_cid[:8]}: {_exc}")

            if _errors:
                st.error("Some decisions failed:\n" + "\n".join(_errors))
            else:
                st.session_state.cp_staged = {}
                st.success("All decisions submitted. The workflow(s) will continue.")
                time.sleep(1)
                st.rerun()


# ═════════════════════ LINEAGE VISUALIZATION TAB ══════════════════════════════
with tab_lineage_viz:
    _render_lineage_visualization_tab()


# ── Auto-rerun while generation is in progress ────────────────────────────────
if st.session_state.running:
    time.sleep(0.5)
    st.rerun()


