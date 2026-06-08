# Attestation Pack Generator

An agentic pipeline that fetches GCP data lineage, runs AI analysis via Gemini on Vertex AI, and produces structured **Attestation Pack** reports as Markdown and PDF.

---

## Overview

The agent connects to GCP Data Lineage and BigQuery, feeds the lineage graph and table metadata to a Gemini model, and generates a comprehensive report covering:

- Pipeline topology and key components
- Dependency chains (fan-in / fan-out)
- Risk assessment with severity ratings
- Optimization opportunities
- Anomaly detection
- Blast-radius impact analysis
- Prioritized recommendations (P1/P2/P3)

Reports are saved as `.md` and `.pdf` files and can optionally be uploaded to a GCS bucket.

---

## Architecture

```
app.py (Streamlit UI)
    ├── shared/tools/lineage_visualization.py  ← SVG graph, drill-down, risk overlays, exports
    └── agents/orchestrator/workflow.py        ← LineageOrchestrator
            ├── shared/tools/table_selector_agent.py
            ├── shared/tools/data_agent.py           ← GCP lineage fetch / JSON load
            ├── shared/tools/preprocessing_agent.py  ← lineage graph preprocessing
            ├── shared/tools/llm_agent.py             ← Vertex AI / Gemini call
            ├── shared/tools/validation_agent.py      ← schema + LLM validation
            └── shared/tools/report_agent.py          ← Markdown + PDF generation

main.py   ← CLI entry point + HTTP server
```

**Workflow states** (in order):

```
RECEIVED → VALIDATING_REQUEST → SELECTING_TABLE → INGESTING_LINEAGE
→ VALIDATING_LINEAGE → PREPROCESSING_LINEAGE → VALIDATING_PREPROCESSING
→ ANALYZING_WITH_LLM → VALIDATING_OUTPUT → GENERATING_REPORT
→ VALIDATING_REPORT → COMPLETED (or COMPLETED_WITH_WARNINGS / FAILED)
```

Each step has a fallback strategy and retry logic. If LLM analysis fails after all retries and alternate models, a deterministic partial analysis is generated (when `allow_partial` is enabled).

---

## Lineage Visualization Tab

The Streamlit UI includes a **Lineage Visualization** tab next to **Checkpoints**. It becomes useful after a workflow run has successfully ingested lineage from GCP or loaded a saved lineage JSON file. The tab does **not** issue additional lineage API calls; it reuses the lineage payload and generated analysis stored on `LineageWorkflowResult` and in Streamlit session state.

Architecture and integration points:

- `agents/orchestrator/workflow.py` returns the raw `lineage_data` and generated `analysis` with each completed `LineageWorkflowResult`.
- `app.py` converts those results into reusable visualization payloads and keeps them under `st.session_state.lineage_viz_payloads`, including saved historical runs.
- `shared/tools/lineage_visualization.py` builds adjacency maps, hop-limited upstream/downstream views, risk overlays, node drill-down data, and SVG/PNG/PDF export payloads.

Features:

- Interactive SVG lineage canvas with directional arrows and click-to-focus links.
- Hop controls for 1-hop, 2-hop, or full-lineage exploration.
- Upstream-only, downstream-only, full-lineage, risky-node, search, and branch-collapse filters.
- Metadata drill-down sourced from `metadata`, `columns`, and `lineage_tables_metadata`.
- Risk coloring from generated `risk_assessment`, critical chains, high fan-in/fan-out nodes, stale metadata, and longest dependency paths.
- Download buttons for PNG, SVG, and PDF diagrams. `cairosvg` is used when available for high-fidelity PNG/PDF conversion, with a lightweight fallback for constrained environments.

---

## Prerequisites

- Python 3.11+
- GCP project with:
  - **Data Lineage API** enabled
  - **Vertex AI API** enabled
  - **BigQuery** access
- GCP Application Default Credentials configured:
  ```bash
  gcloud auth application-default login
  ```

---

## Installation

```bash
pip install -r requirements.txt
```

---

## Usage

### Streamlit UI

```bash
streamlit run app.py
```

Configure GCP project, region, Gemini model, and target tables in the sidebar. Choose between a live GCP fetch or uploading a saved lineage JSON file. Output can be saved locally or pushed to a GCS bucket.

---

### CLI

**Live GCP fetch:**

```bash
python main.py \
  --project-id your-project \
  --dataset gold_layer \
  --table revenue \
  --location us-central1 \
  --model gemini-2.5-pro \
  --output-md Attestation_Pack.md \
  --output-pdf Attestation_Pack.pdf
```

**From a saved lineage JSON:**

```bash
python main.py --lineage-file lineage_snapshot.json --project-id your-project
```

**Agentic mode** (uses the full orchestrator with validation and retries):

```bash
python main.py --agentic --project-id your-project --dataset gold_layer --table revenue
```

**Multiple tables in one run:**

```bash
python main.py --agentic --project-id your-project \
  --table gold_layer.revenue gold_layer.transactions
```

**HTTP server mode:**

```bash
python main.py --serve --port 8080
```

| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Health check |
| `/health` | GET | Liveness probe |
| `/generate` | POST | Simple pipeline (no orchestrator) |
| `/run` | POST | Agentic workflow via orchestrator |

Example request to `/run`:

```json
{
  "project_id": "your-project",
  "dataset": "gold_layer",
  "table": "revenue",
  "location": "us-central1",
  "model": "gemini-2.5-pro"
}
```

---

### Key CLI flags

| Flag | Default | Description |
|---|---|---|
| `--project-id` | `anz-cloud-migration` | GCP project ID |
| `--location` | `us-central1` | Region for Data Lineage and BigQuery |
| `--llm-location` | same as `--location` | Vertex AI region (must support Gemini) |
| `--dataset` | `gold_layer` | BigQuery dataset |
| `--table` | `revenue` | Table name(s); use `dataset.table` format for multi-table |
| `--model` | `gemini-2.5-pro` | Primary Gemini model |
| `--validation-model` | same as `--model` | Model used for LLM validation steps |
| `--alternate-models` | — | Comma-separated fallback models |
| `--lineage-file` | — | Path to a pre-saved lineage JSON |
| `--fallback-lineage-file` | — | Used if live GCP fetch fails |
| `--save-lineage` | — | Save fetched lineage JSON for re-use |
| `--output-md` | `Attestation_Pack.md` | Markdown output path |
| `--output-pdf` | `Attestation_Pack_opt1.pdf` | PDF output path |
| `--max-retries` | `2` | LLM retry attempts per model |
| `--max-chunk-chars` | `45000` | Max chars per lineage chunk sent to LLM |
| `--no-pdf` | — | Skip PDF generation |
| `--no-llm-validation` | — | Disable intermediate LLM validation |
| `--no-partial` | — | Fail instead of generating a fallback partial report |
| `--debug-log-path` | — | Path for JSONL debug log |
| `--agentic` | — | Run via the full orchestrator |
| `--serve` | — | Start HTTP server |

---

## Docker

```bash
docker build -t attestation-agent .
docker run -p 8080:8080 \
  -v ~/.config/gcloud:/root/.config/gcloud \
  attestation-agent
```

The container starts in HTTP server mode on port 8080.

---

## Output

Each run produces:

- **`Attestation_Pack.md`** — full lineage analysis report in Markdown
- **`Attestation_Pack.pdf`** — PDF version of the report
- **`workflow_debug_<run_id>.jsonl`** *(optional)* — step-by-step debug log including LLM prompts and responses

---

## Environment Variables

| Variable | Description |
|---|---|
| `PORT` | HTTP server port (default `8080`) |
| `VERTEX_PROJECT_ID` | Fallback project ID for the CLI |

---

## Dependencies

| Package | Purpose |
|---|---|
| `google-cloud-aiplatform` | Vertex AI SDK |
| `google-api-python-client` | GCP Data Lineage REST API |
| `google-cloud-storage` | GCS upload |
| `vertexai` | Gemini integration |
| `streamlit` | Web UI |
| `cairosvg` | Lineage visualization PNG/PDF export conversion |
| `md2pdf` / `reportlab` | PDF generation |
| `requests` | Vertex AI REST calls |
