"""
HITL (Human-in-the-Loop) UI Components
======================================

This module provides the Streamlit UI components for human review and approval
of workflow checkpoints.

Features:
- Checkpoint review dashboard
- Approve/Reject/Edit actions
- Side-by-side comparison view
- Checkpoint history
- Real-time status updates
"""

import json
import streamlit as st
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
from shared.tools.checkpoint_manager import CheckpointManager, CheckpointDecision


class HITLDashboard:
    """Main dashboard for HITL checkpoint review."""
    
    def __init__(self, checkpoint_dir: str = "checkpoints"):
        self.checkpoint_manager = CheckpointManager(checkpoint_dir)
        self.checkpoint_dir = Path(checkpoint_dir)
    
    def render(self):
        """Render the main HITL dashboard."""
        st.markdown("## 🔍 Human-in-the-Loop Review Dashboard")
        st.markdown("Review and approve workflow checkpoints")
        
        # Get all pending checkpoints
        pending = self._get_pending_checkpoints()
        completed = self._get_completed_checkpoints()
        
        # Summary metrics
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Pending Reviews", len(pending))
        with col2:
            st.metric("Completed Today", len([c for c in completed if self._is_today(c)]))
        with col3:
            avg_time = self._calculate_avg_review_time(completed)
            st.metric("Avg Review Time", avg_time)
        
        st.divider()
        
        # Tabs for pending and completed
        tab1, tab2 = st.tabs(["⏳ Pending Reviews", "✅ Completed Reviews"])
        
        with tab1:
            self._render_pending_checkpoints(pending)
        
        with tab2:
            self._render_completed_checkpoints(completed)
    
    def _render_pending_checkpoints(self, pending: List[Dict]):
        """Render pending checkpoints that need review."""
        if not pending:
            st.info("🎉 No pending reviews! All checkpoints have been processed.")
            return
        
        st.markdown(f"### {len(pending)} Checkpoint(s) Awaiting Review")
        
        for checkpoint in pending:
            self._render_checkpoint_card(checkpoint)
    
    def _render_checkpoint_card(self, checkpoint: Dict):
        """Render a single checkpoint review card."""
        checkpoint_id = checkpoint["checkpoint_id"]
        checkpoint_name = checkpoint["checkpoint_name"]
        run_id = checkpoint["run_id"]
        created_at = checkpoint["created_at"]
        data = checkpoint["data"]
        
        # Determine checkpoint type and customize display
        if checkpoint_name == "post_ingestion":
            icon = "📊"
            title = "Post-Ingestion Review"
            description = "Review lineage data fetched from BigQuery"
        elif checkpoint_name == "post_analysis":
            icon = "🤖"
            title = "Post-Analysis Review"
            description = "Review AI-generated analysis and recommendations"
        elif checkpoint_name == "pre_report":
            icon = "📄"
            title = "Pre-Report Review"
            description = "Final review before generating attestation pack"
        else:
            icon = "🔍"
            title = checkpoint_name.replace("_", " ").title()
            description = "Review checkpoint data"
        
        with st.expander(f"{icon} {title} - {run_id[:8]}", expanded=True):
            st.markdown(f"**{description}**")
            st.caption(f"Created: {self._format_timestamp(created_at)} | Checkpoint ID: {checkpoint_id}")
            
            # Display data based on checkpoint type
            if checkpoint_name == "post_ingestion":
                self._render_ingestion_review(data, checkpoint_id, run_id)
            elif checkpoint_name == "post_analysis":
                self._render_analysis_review(data, checkpoint_id, run_id)
            elif checkpoint_name == "pre_report":
                self._render_report_review(data, checkpoint_id, run_id)
            else:
                self._render_generic_review(data, checkpoint_id, run_id)
    
    def _render_ingestion_review(self, data: Dict, checkpoint_id: str, run_id: str):
        """Render post-ingestion checkpoint review."""
        st.markdown("#### 📊 Lineage Data Summary")
        
        col1, col2, col3 = st.columns(3)
        
        table_name = data.get("table", "Unknown")
        lineage_count = len(data.get("lineage", []))
        column_count = len(data.get("columns", []))
        
        with col1:
            st.metric("Table", table_name if isinstance(table_name, str) else "Complex")
        with col2:
            st.metric("Lineage Edges", lineage_count)
        with col3:
            st.metric("Columns", column_count)
        
        # Show sample lineage edges
        if data.get("lineage"):
            st.markdown("**Sample Lineage Edges:**")
            sample_edges = data["lineage"][:5]
            for i, edge in enumerate(sample_edges, 1):
                if isinstance(edge, dict):
                    source = edge.get("source", "?")
                    target = edge.get("target", "?")
                    st.text(f"{i}. {source} → {target}")
        
        # Show metadata
        if data.get("metadata"):
            with st.expander("📋 Metadata", expanded=False):
                st.json(data["metadata"])
        
        # Action buttons
        self._render_action_buttons(checkpoint_id, run_id, data)
    
    def _render_analysis_review(self, data: Dict, checkpoint_id: str, run_id: str):
        """Render post-analysis checkpoint review."""
        st.markdown("#### 🤖 AI Analysis Summary")
        
        # Summary section
        summary = data.get("summary", {})
        if summary:
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total Nodes", summary.get("total_nodes", 0))
            with col2:
                st.metric("Total Edges", summary.get("total_edges", 0))
            with col3:
                st.metric("Pipeline Stages", summary.get("pipeline_stages", 0))
            with col4:
                health = summary.get("overall_health", "Unknown")
                st.metric("Health", health)
        
        # Risk assessment
        risks = data.get("risk_assessment", [])
        if risks:
            st.markdown(f"**⚠️ Risk Assessment ({len(risks)} risks identified):**")
            for risk in risks[:3]:  # Show top 3
                severity = risk.get("severity", "UNKNOWN")
                risk_type = risk.get("risk_type", "Unknown")
                rationale = risk.get("rationale", "No rationale provided")
                
                severity_color = {
                    "CRITICAL": "🔴",
                    "HIGH": "🟠",
                    "MEDIUM": "🟡",
                    "LOW": "🟢"
                }.get(severity, "⚪")
                
                st.markdown(f"{severity_color} **{severity}** - {risk_type}")
                st.caption(rationale)
        
        # Recommendations
        recommendations = data.get("recommendations", [])
        if recommendations:
            with st.expander(f"💡 Recommendations ({len(recommendations)})", expanded=False):
                for rec in recommendations[:5]:
                    title = rec.get("title", "No title")
                    priority = rec.get("priority", "P3")
                    st.markdown(f"**{priority}**: {title}")
        
        # Full analysis
        with st.expander("📄 Full Analysis (JSON)", expanded=False):
            st.json(data)
        
        # Action buttons
        self._render_action_buttons(checkpoint_id, run_id, data)
    
    def _render_report_review(self, data: Dict, checkpoint_id: str, run_id: str):
        """Render pre-report checkpoint review."""
        st.markdown("#### 📄 Final Report Preview")
        
        st.info("This is the final checkpoint before generating the attestation pack.")
        
        # Show key sections
        if data.get("summary"):
            st.markdown("**Summary:**")
            summary = data["summary"]
            st.write(f"- Health: {summary.get('overall_health', 'Unknown')}")
            st.write(f"- Total Nodes: {summary.get('total_nodes', 0)}")
            st.write(f"- Total Edges: {summary.get('total_edges', 0)}")
        
        # Show risks count
        risks = data.get("risk_assessment", [])
        if risks:
            st.markdown(f"**Risks:** {len(risks)} identified")
        
        # Show recommendations count
        recommendations = data.get("recommendations", [])
        if recommendations:
            st.markdown(f"**Recommendations:** {len(recommendations)} provided")
        
        # Full data
        with st.expander("📄 Complete Analysis Data", expanded=False):
            st.json(data)
        
        # Action buttons
        self._render_action_buttons(checkpoint_id, run_id, data)
    
    def _render_generic_review(self, data: Dict, checkpoint_id: str, run_id: str):
        """Render generic checkpoint review."""
        st.json(data)
        self._render_action_buttons(checkpoint_id, run_id, data)
    
    def _render_action_buttons(self, checkpoint_id: str, run_id: str, data: Dict):
        """Render approve/reject/edit action buttons."""
        st.divider()
        st.markdown("#### 🎯 Actions")
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            if st.button("✅ Approve", key=f"approve_{checkpoint_id}", type="primary", width="stretch"):
                self._handle_approve(checkpoint_id, run_id)
        
        with col2:
            if st.button("❌ Reject", key=f"reject_{checkpoint_id}", width="stretch"):
                self._handle_reject(checkpoint_id, run_id)
        
        with col3:
            if st.button("✏️ Edit", key=f"edit_{checkpoint_id}", width="stretch"):
                self._handle_edit(checkpoint_id, run_id, data)
        
        with col4:
            if st.button("🛡️ Add Guardrail", key=f"guardrail_{checkpoint_id}", width="stretch"):
                self._handle_add_guardrail(checkpoint_id, run_id)
    
    def _handle_approve(self, checkpoint_id: str, run_id: str):
        """Handle approve action."""
        justification = st.text_area(
            "Approval Justification (optional)",
            key=f"approve_just_{checkpoint_id}",
            placeholder="Why are you approving this checkpoint?"
        )

        if st.button("Confirm Approval", key=f"confirm_approve_{checkpoint_id}"):
            decision = CheckpointDecision(
                action="APPROVE",
                user_email=st.session_state.get("user_email", "user@company.com"),
                timestamp=datetime.now().isoformat(),
                justification=justification or "Approved by reviewer",
            )
            self.checkpoint_manager.save_decision(checkpoint_id, decision)
            st.success(f"✅ Checkpoint {checkpoint_id[:8]} approved!")
            st.rerun()

    def _handle_reject(self, checkpoint_id: str, run_id: str):
        """Handle reject action."""
        justification = st.text_area(
            "Rejection Reason (required)",
            key=f"reject_just_{checkpoint_id}",
            placeholder="Why are you rejecting this checkpoint?"
        )

        if st.button("Confirm Rejection", key=f"confirm_reject_{checkpoint_id}"):
            if not justification:
                st.error("Please provide a reason for rejection")
                return
            decision = CheckpointDecision(
                action="REJECT",
                user_email=st.session_state.get("user_email", "user@company.com"),
                timestamp=datetime.now().isoformat(),
                justification=justification,
            )
            self.checkpoint_manager.save_decision(checkpoint_id, decision)
            st.error(f"❌ Checkpoint {checkpoint_id[:8]} rejected!")
            st.rerun()

    def _handle_edit(self, checkpoint_id: str, run_id: str, data: Dict):
        """Handle edit action."""
        st.markdown("#### ✏️ Edit Checkpoint Data")
        st.info("Edit the data below and click 'Save Edits' to approve with modifications")

        edited_data = st.text_area(
            "Edit JSON Data",
            value=json.dumps(data, indent=2),
            height=300,
            key=f"edit_data_{checkpoint_id}"
        )

        justification = st.text_input(
            "Edit Justification",
            key=f"edit_just_{checkpoint_id}",
            placeholder="Describe what you changed and why"
        )

        if st.button("Save Edits & Approve", key=f"confirm_edit_{checkpoint_id}"):
            try:
                edited_json = json.loads(edited_data)
                decision = CheckpointDecision(
                    action="EDIT",
                    user_email=st.session_state.get("user_email", "user@company.com"),
                    timestamp=datetime.now().isoformat(),
                    justification=justification or "Data edited by reviewer",
                    edits=edited_json,
                )
                self.checkpoint_manager.save_decision(checkpoint_id, decision)
                st.success(f"✏️ Checkpoint {checkpoint_id[:8]} edited and approved!")
                st.rerun()
            except json.JSONDecodeError as e:
                st.error(f"Invalid JSON: {e}")

    def _handle_add_guardrail(self, checkpoint_id: str, run_id: str):
        """Handle add guardrail action."""
        st.markdown("#### 🛡️ Add New Guardrail Rule")

        rule_name = st.text_input("Rule Name", key=f"gr_name_{checkpoint_id}")
        rule_condition = st.text_input(
            "Condition (Python expression)",
            key=f"gr_cond_{checkpoint_id}",
            placeholder="e.g., table_num_rows < 100"
        )
        rule_severity = st.selectbox(
            "Severity",
            ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
            key=f"gr_sev_{checkpoint_id}"
        )
        rule_action = st.selectbox(
            "Action",
            ["WARN", "REQUIRE_APPROVAL", "BLOCK"],
            key=f"gr_act_{checkpoint_id}"
        )
        rule_message = st.text_input(
            "Message",
            key=f"gr_msg_{checkpoint_id}",
            placeholder="e.g., Table {table_name} has only {table_num_rows} rows"
        )

        if st.button("Create Guardrail & Approve", key=f"confirm_gr_{checkpoint_id}"):
            if not all([rule_name, rule_condition, rule_message]):
                st.error("Please fill in all required fields")
                return

            new_guardrail = {
                "name": rule_name,
                "condition": rule_condition,
                "severity": rule_severity,
                "action": rule_action,
                "message": rule_message
            }
            decision = CheckpointDecision(
                action="ADD_GUARDRAIL",
                user_email=st.session_state.get("user_email", "user@company.com"),
                timestamp=datetime.now().isoformat(),
                justification=f"Added new guardrail: {rule_name}",
                new_guardrail=new_guardrail,
            )
            self.checkpoint_manager.save_decision(checkpoint_id, decision)
            st.success(f"🛡️ Guardrail created and checkpoint approved!")
            st.rerun()
    
    def _render_completed_checkpoints(self, completed: List[Dict]):
        """Render completed checkpoints history."""
        if not completed:
            st.info("No completed reviews yet.")
            return
        
        st.markdown(f"### {len(completed)} Completed Review(s)")
        
        for checkpoint in completed:
            checkpoint_id = checkpoint["checkpoint_id"]
            decision = checkpoint.get("decision", {})
            action = decision.get("action", "UNKNOWN")
            user = decision.get("user_email", "Unknown")
            timestamp = decision.get("timestamp", "")
            justification = decision.get("justification", "No justification provided")
            
            action_icon = {
                "APPROVE": "✅",
                "REJECT": "❌",
                "EDIT": "✏️",
                "ADD_GUARDRAIL": "🛡️"
            }.get(action, "❓")
            
            with st.expander(f"{action_icon} {action} - {checkpoint_id[:8]}", expanded=False):
                st.write(f"**User:** {user}")
                st.write(f"**Time:** {self._format_timestamp(timestamp)}")
                st.write(f"**Justification:** {justification}")
                
                if decision.get("edits"):
                    with st.expander("View Edits"):
                        st.json(decision["edits"])
                
                if decision.get("new_guardrail"):
                    with st.expander("View Guardrail"):
                        st.json(decision["new_guardrail"])
    
    def _get_pending_checkpoints(self) -> List[Dict]:
        """Get all pending checkpoints."""
        pending = []
        if not self.checkpoint_dir.exists():
            return pending

        for checkpoint_file in self.checkpoint_dir.glob("*.json"):
            try:
                data = json.loads(checkpoint_file.read_text())
                if data.get("status") == "PENDING":
                    pending.append(data)
            except Exception:
                continue

        pending.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return pending

    def _get_completed_checkpoints(self) -> List[Dict]:
        """Get all completed checkpoints."""
        completed = []
        if not self.checkpoint_dir.exists():
            return completed

        for checkpoint_file in self.checkpoint_dir.glob("*.json"):
            try:
                data = json.loads(checkpoint_file.read_text())
                if data.get("status") == "RESOLVED":
                    completed.append(data)
            except Exception:
                continue

        completed.sort(
            key=lambda x: x.get("decision", {}).get("timestamp", ""),
            reverse=True
        )
        return completed
    
    def _is_today(self, checkpoint: Dict) -> bool:
        """Check if checkpoint was completed today."""
        timestamp = checkpoint.get("decision", {}).get("timestamp", "")
        if not timestamp:
            return False
        try:
            dt = datetime.fromisoformat(timestamp)
            return dt.date() == datetime.now().date()
        except Exception:
            return False
    
    def _calculate_avg_review_time(self, completed: List[Dict]) -> str:
        """Calculate average review time."""
        if not completed:
            return "—"
        
        total_seconds = 0
        count = 0
        
        for checkpoint in completed:
            created = checkpoint.get("created_at", "")
            decided = checkpoint.get("decision", {}).get("timestamp", "")
            
            if created and decided:
                try:
                    created_dt = datetime.fromisoformat(created)
                    decided_dt = datetime.fromisoformat(decided)
                    diff = (decided_dt - created_dt).total_seconds()
                    if diff > 0:
                        total_seconds += diff
                        count += 1
                except Exception:
                    continue
        
        if count == 0:
            return "—"
        
        avg_seconds = total_seconds / count
        if avg_seconds < 60:
            return f"{int(avg_seconds)}s"
        elif avg_seconds < 3600:
            return f"{int(avg_seconds / 60)}m"
        else:
            return f"{int(avg_seconds / 3600)}h"
    
    def _format_timestamp(self, timestamp: str) -> str:
        """Format ISO timestamp for display."""
        if not timestamp:
            return "Unknown"
        try:
            dt = datetime.fromisoformat(timestamp)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return timestamp


def render_checkpoint_status_indicator():
    """Render a status indicator showing if any checkpoints are pending."""
    checkpoint_dir = Path("checkpoints")
    if not checkpoint_dir.exists():
        return

    pending_count = 0
    for checkpoint_file in checkpoint_dir.glob("*.json"):
        try:
            data = json.loads(checkpoint_file.read_text())
            if data.get("status") == "PENDING":
                pending_count += 1
        except Exception:
            continue

    if pending_count > 0:
        st.warning(f"⏳ {pending_count} checkpoint(s) awaiting review in the Checkpoints tab")


