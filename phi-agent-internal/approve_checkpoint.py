"""
approve_checkpoint.py
=====================
CLI helper for HITL checkpoint decisions.

Usage:
    python approve_checkpoint.py list
    python approve_checkpoint.py approve <checkpoint_id> [justification]
    python approve_checkpoint.py reject  <checkpoint_id> "reason"
    python approve_checkpoint.py edit    <checkpoint_id> '{"key": "value"}'

Examples:
    python approve_checkpoint.py list
    python approve_checkpoint.py approve abc123_post_ingestion
    python approve_checkpoint.py reject  abc123_post_ingestion "Too many tables"
    python approve_checkpoint.py edit    abc123_post_analysis '{}'
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from shared.tools.checkpoint_manager import CheckpointManager, CheckpointDecision

CHECKPOINT_DIR = "checkpoints"


def _manager() -> CheckpointManager:
    return CheckpointManager(CHECKPOINT_DIR)


def _user() -> str:
    return os.environ.get("HITL_USER", "cli-user@local")


def cmd_list() -> None:
    manager = _manager()
    pending = manager.get_pending_checkpoints()
    if not pending:
        print("No pending checkpoints.")
        return
    print(f"Pending checkpoints ({len(pending)}):\n")
    for cp in pending:
        print(f"  ID      : {cp['checkpoint_id']}")
        print(f"  Run     : {cp['run_id']}")
        print(f"  Name    : {cp['checkpoint_name']}")
        print(f"  Created : {cp['created_at']}")
        print(f"  File    : {CHECKPOINT_DIR}/{cp['checkpoint_id']}.json")
        print()


def cmd_approve(checkpoint_id: str, justification: str = "") -> None:
    decision = CheckpointDecision(
        action="APPROVE",
        user_email=_user(),
        timestamp=datetime.now(timezone.utc).isoformat(),
        justification=justification or "Approved via CLI",
    )
    _manager().save_decision(checkpoint_id, decision)
    print(f"Approved: {checkpoint_id}")


def cmd_reject(checkpoint_id: str, reason: str = "") -> None:
    decision = CheckpointDecision(
        action="REJECT",
        user_email=_user(),
        timestamp=datetime.now(timezone.utc).isoformat(),
        justification=reason or "Rejected via CLI",
    )
    _manager().save_decision(checkpoint_id, decision)
    print(f"Rejected: {checkpoint_id}")


def cmd_edit(checkpoint_id: str, edits_json: str) -> None:
    try:
        edits = json.loads(edits_json)
    except json.JSONDecodeError as exc:
        print(f"Error: edits must be valid JSON — {exc}")
        sys.exit(1)
    decision = CheckpointDecision(
        action="EDIT",
        user_email=_user(),
        timestamp=datetime.now(timezone.utc).isoformat(),
        justification="Edited via CLI",
        edits=edits,
    )
    _manager().save_decision(checkpoint_id, decision)
    print(f"Edits saved for: {checkpoint_id}")


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)

    command = args[0]

    if command == "list":
        cmd_list()
    elif command == "approve":
        if len(args) < 2:
            print("Usage: approve_checkpoint.py approve <checkpoint_id> [justification]")
            sys.exit(1)
        cmd_approve(args[1], args[2] if len(args) > 2 else "")
    elif command == "reject":
        if len(args) < 2:
            print("Usage: approve_checkpoint.py reject <checkpoint_id> [reason]")
            sys.exit(1)
        cmd_reject(args[1], args[2] if len(args) > 2 else "")
    elif command == "edit":
        if len(args) < 3:
            print('Usage: approve_checkpoint.py edit <checkpoint_id> \'{"key": "value"}\'')
            sys.exit(1)
        cmd_edit(args[1], args[2])
    else:
        print(f"Unknown command: {command}")
        print("Commands: list, approve, reject, edit")
        sys.exit(1)


if __name__ == "__main__":
    main()


