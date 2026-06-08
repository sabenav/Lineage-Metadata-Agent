from __future__ import annotations

"""Workflow state storage.

The default implementation is in-memory so local and Cloud Run executions do not
need additional infrastructure. A Firestore-backed store can be added later
without changing the orchestrator contract.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class WorkflowEvent:
    state: str
    message: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    detail: dict[str, Any] = field(default_factory=dict)


class InMemoryStateStore:
    def __init__(self) -> None:
        self._runs: dict[str, list[WorkflowEvent]] = {}

    def record(self, run_id: str, state: str, message: str, **detail: Any) -> None:
        self._runs.setdefault(run_id, []).append(
            WorkflowEvent(state=state, message=message, detail=detail)
        )

    def history(self, run_id: str) -> list[dict[str, Any]]:
        return [asdict(event) for event in self._runs.get(run_id, [])]


