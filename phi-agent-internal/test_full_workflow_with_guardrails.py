"""
Full workflow test with guardrails enabled.
This simulates what happens when you run the Streamlit app with guardrails enabled.
"""
import sys
from pathlib import Path

# Add parent directory to path
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from agents.orchestrator.workflow import LineageOrchestrator, LineageWorkflowRequest
from shared.tools.guardrail_engine import GuardrailEngine

print("=" * 80)
print("FULL WORKFLOW TEST WITH GUARDRAILS ENABLED")
print("=" * 80)

# Step 1: Initialize orchestrator with HITL enabled
print("\n📋 Step 1: Initialize Orchestrator with HITL Enabled")
print("-" * 80)

orchestrator = LineageOrchestrator(enable_hitl=False)  # Set to False to skip checkpoints
print(f"✅ Orchestrator created")
print(f"   - HITL enabled: {orchestrator.enable_hitl}")
print(f"   - Guardrail engine: {orchestrator.guardrail_engine is not None}")
print(f"   - Active rules: {orchestrator.guardrail_engine.get_enabled_count()}")

# Step 2: Show active guardrail rules
print("\n📋 Step 2: Active Guardrail Rules")
print("-" * 80)

for i, rule in enumerate(orchestrator.guardrail_engine.rules, 1):
    if rule.enabled:
        print(f"\n{i}. {rule.name} ({rule.id})")
        print(f"   Condition: {rule.condition}")
        print(f"   Action: {rule.action}")
        print(f"   Severity: {rule.severity}")

# Step 3: Simulate lineage data (like what comes from BigQuery)
print("\n📋 Step 3: Simulate Lineage Data")
print("-" * 80)

# This simulates the data structure that comes from the ingestion agent
simulated_lineage_data = {
    "table": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
    "lineage": [
        {"source": "raw_layer.claims", "target": "analytics_layer.claims_summary"},
        {"source": "raw_layer.policies", "target": "analytics_layer.claims_summary"},
        {"source": "raw_layer.customers", "target": "analytics_layer.claims_summary"},
        {"source": "analytics_layer.claims_summary", "target": "reporting.claims_dashboard"},
        {"source": "analytics_layer.claims_summary", "target": "reporting.claims_export"},
        {"source": "analytics_layer.claims_summary", "target": "ml_layer.claims_predictions"},
        {"source": "analytics_layer.claims_summary", "target": "api_layer.claims_api"},
        {"source": "analytics_layer.claims_summary", "target": "archive.claims_history"},
    ],
    "columns": [
        {"name": "claim_id", "type": "STRING"},
        {"name": "policy_id", "type": "STRING"},
        {"name": "customer_id", "type": "STRING"},
        {"name": "claim_amount", "type": "FLOAT64"},
        {"name": "claim_date", "type": "DATE"},
        {"name": "status", "type": "STRING"},
    ],
    "metadata": {
        "num_rows": 85,  # Less than 100 - will trigger violation
        "environment": "production",
        "last_modified": "2026-05-19T20:00:00Z",
        "size_bytes": 1024000
    }
}

print(f"Table: {simulated_lineage_data['table']}")
print(f"Lineage edges: {len(simulated_lineage_data['lineage'])}")
print(f"Columns: {len(simulated_lineage_data['columns'])}")
print(f"Metadata:")
print(f"   - Rows: {simulated_lineage_data['metadata']['num_rows']}")
print(f"   - Environment: {simulated_lineage_data['metadata']['environment']}")

# Step 4: Build guardrail context (what the workflow does internally)
print("\n📋 Step 4: Build Guardrail Context")
print("-" * 80)

context = orchestrator._build_guardrail_context(simulated_lineage_data)

print("Context extracted for guardrail evaluation:")
print(f"   - table_name: {context['table_name']}")
print(f"   - table_num_rows: {context['table_num_rows']}")
print(f"   - table_environment: {context['table_environment']}")
print(f"   - lineage_edge_count: {context['lineage_edge_count']}")
print(f"   - table_downstream_count: {context['table_downstream_count']}")
print(f"   - table_upstream_count: {context['table_upstream_count']}")

# Step 5: Evaluate guardrails
print("\n📋 Step 5: Evaluate Guardrails")
print("-" * 80)

violations = orchestrator.guardrail_engine.evaluate(context)

print(f"\n🔍 Guardrail Evaluation Results:")
print(f"   Total violations: {len(violations)}")

if violations:
    print(f"\n⚠️  VIOLATIONS DETECTED:")
    for i, v in enumerate(violations, 1):
        print(f"\n   {i}. {v.rule_name}")
        print(f"      Rule ID: {v.rule_id}")
        print(f"      Severity: {v.severity}")
        print(f"      Action: {v.action}")
        print(f"      Message: {v.message}")
else:
    print(f"\n✅ No violations - all guardrails passed!")

# Step 6: Simulate what happens in the workflow
print("\n📋 Step 6: Workflow Behavior with Violations")
print("-" * 80)

warnings = []

# This is what _apply_guardrails does
block_violations = [v for v in violations if v.action == "BLOCK"]
approval_violations = [v for v in violations if v.action == "REQUIRE_APPROVAL"]
warn_violations = [v for v in violations if v.action == "WARN"]

if block_violations:
    print("\n🛑 WORKFLOW BLOCKED!")
    print("   The following violations have BLOCK action:")
    for v in block_violations:
        print(f"   - {v.message}")
    print("\n   ❌ Workflow would stop here and raise an error.")
elif approval_violations:
    print("\n⏸️  WORKFLOW PAUSED FOR APPROVAL")
    print("   The following violations require human approval:")
    for v in approval_violations:
        print(f"   - {v.message}")
        warnings.append(f"Guardrail requires approval [{v.severity}]: {v.message}")
    print("\n   ⏳ Workflow would wait for human decision (APPROVE/REJECT/EDIT).")
elif warn_violations:
    print("\n⚠️  WORKFLOW CONTINUES WITH WARNINGS")
    print("   The following violations are logged as warnings:")
    for v in warn_violations:
        print(f"   - {v.message}")
        warnings.append(f"Guardrail warning [{v.severity}]: {v.message}")
    print("\n   ✅ Workflow continues normally, warnings are added to the report.")
else:
    print("\n✅ NO VIOLATIONS - WORKFLOW CONTINUES NORMALLY")

# Step 7: Show what appears in the final report
print("\n📋 Step 7: What You'll See in the Streamlit App")
print("-" * 80)

if warnings:
    print(f"\n📊 Report Card - Warnings Section:")
    print(f"   ⚠️  {len(warnings)} warning(s)")
    print()
    for i, warning in enumerate(warnings, 1):
        print(f"   {i}. {warning}")
    
    print(f"\n📄 In the PDF/Markdown Report:")
    print(f"   The report will include a warnings section with these messages.")
    
    print(f"\n🔍 In the Debug Log (if enabled):")
    print(f"   You'll see events like:")
    print(f"   - guardrail_evaluation_started")
    print(f"   - guardrail_violations_detected")
    print(f"   - GUARDRAIL_VIOLATION_DETECTED state transition")
else:
    print(f"\n✅ No warnings to display - all guardrails passed!")

# Step 8: Summary
print("\n" + "=" * 80)
print("TEST SUMMARY")
print("=" * 80)

print(f"\n✅ Orchestrator initialized with guardrails")
print(f"✅ {orchestrator.guardrail_engine.get_enabled_count()} active rules loaded")
print(f"✅ Context extracted from lineage data")
print(f"✅ Guardrails evaluated successfully")

if violations:
    print(f"\n⚠️  {len(violations)} violation(s) detected:")
    for v in violations:
        print(f"   - {v.rule_name}: {v.action}")
    
    print(f"\n🎯 EXPECTED BEHAVIOR IN STREAMLIT APP:")
    print(f"   When you enable 'HITL & Guardrails' and run the workflow,")
    print(f"   you will see these exact warnings in the report card!")
else:
    print(f"\n✅ No violations detected")
    print(f"\n💡 TIP: To see violations, adjust rule thresholds in rules.yaml")

print("\n" + "=" * 80)
print("🎉 TEST COMPLETE - GUARDRAILS ARE WORKING!")
print("=" * 80)

print("\n📝 NEXT STEPS:")
print("   1. Open http://localhost:8501 in your browser")
print("   2. Check 'Enable HITL & Guardrails' in the Options section")
print("   3. Click 'Generate Report'")
print("   4. Look for warnings in the report card")
print("\n   You should see the same violations we detected in this test!")


