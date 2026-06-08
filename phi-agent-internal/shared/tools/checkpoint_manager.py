"""
Checkpoint Manager for HITL (Human-in-the-Loop) Workflow
=========================================================

This module manages checkpoints where the workflow pauses for human review.

Key Concepts:
- Checkpoint: A pause point in the workflow where human review is required
- Decision: The action taken by a human (APPROVE, REJECT, EDIT, ADD_GUARDRAIL)
- Polling: The workflow checks every 2 seconds if a human has made a decision

How it works:
1. Workflow creates a checkpoint and saves data to a JSON file
2. Workflow waits (polls) for human decision
3. Human reviews data in UI and makes a decision
4. UI saves decision to the same JSON file
5. Workflow reads decision and continues
"""

from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional
from datetime import datetime, timezone
import json
from pathlib import Path
import time


@dataclass
class CheckpointDecision:
    """
    Represents a human decision at a checkpoint.
    
    Attributes:
        action: What the human decided to do
                - "APPROVE": Continue workflow as-is
                - "REJECT": Stop workflow with error
                - "EDIT": Modify data and continue
                - "ADD_GUARDRAIL": Add a new validation rule
        user_email: Who made the decision (for audit trail)
        timestamp: When the decision was made (ISO format)
        justification: Why this decision was made (optional)
        edits: Dictionary of changes to apply (only for EDIT action)
        new_guardrail: Guardrail rule to add (only for ADD_GUARDRAIL action)
    """
    action: str
    user_email: str
    timestamp: str
    justification: Optional[str] = None
    edits: Optional[Dict[str, Any]] = None
    new_guardrail: Optional[Dict[str, Any]] = None


class CheckpointManager:
    """
    Manages HITL checkpoints and human decisions.
    
    This class handles:
    - Creating checkpoints (saving workflow state)
    - Waiting for human decisions (polling)
    - Saving human decisions
    - Retrieving pending checkpoints
    
    File Structure:
    checkpoints/
        ├── {run_id}_post_ingestion.json
        ├── {run_id}_post_analysis.json
        └── {run_id}_pre_report.json
    
    Each JSON file contains:
    {
        "checkpoint_id": "abc123_post_ingestion",
        "run_id": "abc123",
        "checkpoint_name": "post_ingestion",
        "created_at": "2026-05-19T10:30:00Z",
        "status": "PENDING" or "RESOLVED",
        "data": { ... workflow data ... },
        "decision": { ... human decision ... } or null
    }
    """
    
    def __init__(self, checkpoint_dir: str = "checkpoints"):
        """
        Initialize the checkpoint manager.
        
        Args:
            checkpoint_dir: Directory where checkpoint files are stored
        """
        self.checkpoint_dir = Path(checkpoint_dir)
        # Create directory if it doesn't exist
        self.checkpoint_dir.mkdir(exist_ok=True, parents=True)
    
    def create_checkpoint(
        self, 
        run_id: str, 
        checkpoint_name: str, 
        data: Dict[str, Any]
    ) -> str:
        """
        Create a checkpoint and save data for human review.
        
        This method:
        1. Generates a unique checkpoint ID
        2. Creates a JSON file with workflow data
        3. Sets status to "PENDING"
        4. Returns the checkpoint ID
        
        Args:
            run_id: Unique identifier for this workflow run
            checkpoint_name: Name of the checkpoint (e.g., "post_ingestion")
            data: Workflow data to be reviewed by human
        
        Returns:
            checkpoint_id: Unique identifier for this checkpoint
        
        Example:
            manager = CheckpointManager()
            checkpoint_id = manager.create_checkpoint(
                run_id="abc123",
                checkpoint_name="post_ingestion",
                data={"table": "users", "lineage": [...]}
            )
            # Creates: checkpoints/abc123_post_ingestion.json
        """
        # Create unique checkpoint ID by combining run_id and checkpoint_name
        checkpoint_id = f"{run_id}_{checkpoint_name}"
        checkpoint_file = self.checkpoint_dir / f"{checkpoint_id}.json"
        
        # Build checkpoint data structure
        checkpoint_data = {
            "checkpoint_id": checkpoint_id,
            "run_id": run_id,
            "checkpoint_name": checkpoint_name,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "PENDING",  # Waiting for human decision
            "data": data,
            "decision": None  # Will be filled when human makes decision
        }
        
        # Save to JSON file
        checkpoint_file.write_text(
            json.dumps(checkpoint_data, indent=2, default=str),
            encoding="utf-8"
        )
        
        return checkpoint_id
    
    def wait_for_decision(
        self, 
        checkpoint_id: str, 
        timeout: int = 3600,
        poll_interval: int = 2
    ) -> CheckpointDecision:
        """
        Wait for human decision (polling-based).
        
        This method:
        1. Checks the checkpoint file every 2 seconds
        2. Looks for a "decision" field in the JSON
        3. Returns the decision when found
        4. Raises TimeoutError if no decision after timeout
        
        Why polling?
        - Simple to implement (no need for webhooks or message queues)
        - Works well for small teams
        - Easy to debug
        
        Args:
            checkpoint_id: ID of the checkpoint to wait for
            timeout: Maximum seconds to wait (default: 1 hour)
            poll_interval: Seconds between checks (default: 2 seconds)
        
        Returns:
            CheckpointDecision: The human's decision
        
        Raises:
            TimeoutError: If no decision received within timeout
            FileNotFoundError: If checkpoint file doesn't exist
        
        Example:
            decision = manager.wait_for_decision("abc123_post_ingestion")
            if decision.action == "APPROVE":
                print("Human approved!")
        """
        checkpoint_file = self.checkpoint_dir / f"{checkpoint_id}.json"
        
        if not checkpoint_file.exists():
            raise FileNotFoundError(
                f"Checkpoint file not found: {checkpoint_file}"
            )
        
        start_time = time.time()
        
        # Poll until decision is found or timeout
        while time.time() - start_time < timeout:
            # Read checkpoint file
            data = json.loads(checkpoint_file.read_text(encoding="utf-8"))
            
            # Check if decision exists
            if data.get("decision"):
                # Convert dict to CheckpointDecision object
                return CheckpointDecision(**data["decision"])
            
            # Wait before checking again
            time.sleep(poll_interval)
        
        # No decision received within timeout
        raise TimeoutError(
            f"No decision received for checkpoint {checkpoint_id} "
            f"within {timeout} seconds"
        )
    
    def save_decision(
        self, 
        checkpoint_id: str, 
        decision: CheckpointDecision
    ) -> None:
        """
        Save human decision to checkpoint file.
        
        This method is called by the UI when a human makes a decision.
        
        It:
        1. Reads the existing checkpoint file
        2. Adds the decision data
        3. Changes status from "PENDING" to "RESOLVED"
        4. Saves back to file
        
        Args:
            checkpoint_id: ID of the checkpoint
            decision: The human's decision
        
        Raises:
            FileNotFoundError: If checkpoint file doesn't exist
        
        Example:
            decision = CheckpointDecision(
                action="APPROVE",
                user_email="john@company.com",
                timestamp=datetime.now(timezone.utc).isoformat(),
                justification="Data looks good"
            )
            manager.save_decision("abc123_post_ingestion", decision)
        """
        checkpoint_file = self.checkpoint_dir / f"{checkpoint_id}.json"
        
        if not checkpoint_file.exists():
            raise FileNotFoundError(
                f"Checkpoint file not found: {checkpoint_file}"
            )
        
        # Read existing checkpoint data
        data = json.loads(checkpoint_file.read_text(encoding="utf-8"))
        
        # Add decision
        data["decision"] = asdict(decision)
        
        # Mark as resolved
        data["status"] = "RESOLVED"
        data["resolved_at"] = datetime.now(timezone.utc).isoformat()
        
        # Save back to file
        checkpoint_file.write_text(
            json.dumps(data, indent=2, default=str),
            encoding="utf-8"
        )
    
    def get_pending_checkpoints(self) -> list:
        """
        Get all pending checkpoints (awaiting human review).
        
        This method:
        1. Scans the checkpoints directory
        2. Reads all JSON files
        3. Filters for status="PENDING"
        4. Returns list of checkpoint data
        
        Used by the UI to show all checkpoints that need review.
        
        Returns:
            List of checkpoint data dictionaries
        
        Example:
            pending = manager.get_pending_checkpoints()
            print(f"You have {len(pending)} checkpoints to review")
            for checkpoint in pending:
                print(f"- {checkpoint['checkpoint_name']}")
        """
        pending = []
        
        # Scan all JSON files in checkpoints directory
        for file in self.checkpoint_dir.glob("*.json"):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                
                # Only include pending checkpoints
                if data.get("status") == "PENDING":
                    pending.append(data)
            except Exception as e:
                # Skip files that can't be read
                print(f"Warning: Could not read checkpoint file {file}: {e}")
                continue
        
        # Sort by creation time (oldest first)
        pending.sort(key=lambda x: x.get("created_at", ""))
        
        return pending
    
    def get_checkpoint(self, checkpoint_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a specific checkpoint by ID.
        
        Args:
            checkpoint_id: ID of the checkpoint
        
        Returns:
            Checkpoint data dictionary or None if not found
        """
        checkpoint_file = self.checkpoint_dir / f"{checkpoint_id}.json"
        
        if not checkpoint_file.exists():
            return None
        
        return json.loads(checkpoint_file.read_text(encoding="utf-8"))
    
    def delete_checkpoint(self, checkpoint_id: str) -> bool:
        """
        Delete a checkpoint file.
        
        Useful for cleanup after workflow completes.
        
        Args:
            checkpoint_id: ID of the checkpoint to delete
        
        Returns:
            True if deleted, False if file didn't exist
        """
        checkpoint_file = self.checkpoint_dir / f"{checkpoint_id}.json"
        
        if checkpoint_file.exists():
            checkpoint_file.unlink()
            return True
        
        return False
    
    def cleanup_old_checkpoints(self, days: int = 7) -> int:
        """
        Delete checkpoint files older than specified days.
        
        Args:
            days: Delete checkpoints older than this many days
        
        Returns:
            Number of checkpoints deleted
        """
        from datetime import timedelta
        
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        deleted = 0
        
        for file in self.checkpoint_dir.glob("*.json"):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                created_at = datetime.fromisoformat(data.get("created_at", ""))
                
                if created_at < cutoff:
                    file.unlink()
                    deleted += 1
            except Exception:
                continue
        
        return deleted


# Example usage (for testing)
if __name__ == "__main__":
    # Create manager
    manager = CheckpointManager()
    
    # Create a test checkpoint
    checkpoint_id = manager.create_checkpoint(
        run_id="test123",
        checkpoint_name="post_ingestion",
        data={
            "table": "users",
            "lineage_count": 150,
            "columns": ["id", "name", "email"]
        }
    )
    
    print(f"Created checkpoint: {checkpoint_id}")
    print(f"Checkpoint file: checkpoints/{checkpoint_id}.json")
    print("\nWaiting for human decision...")
    print("(In real usage, the UI would save a decision to this file)")
    
    # Simulate human decision (normally done by UI)
    decision = CheckpointDecision(
        action="APPROVE",
        user_email="test@company.com",
        timestamp=datetime.now(timezone.utc).isoformat(),
        justification="Test approval"
    )
    manager.save_decision(checkpoint_id, decision)
    
    # Now the workflow would read this decision
    retrieved_decision = manager.wait_for_decision(checkpoint_id, timeout=5)
    print(f"\nDecision received: {retrieved_decision.action}")
    print(f"By: {retrieved_decision.user_email}")


