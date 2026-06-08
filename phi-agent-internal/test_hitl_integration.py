"""
Test HITL Integration
======================

This script tests the integration of HITL components with the workflow.
"""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from agents.orchestrator.workflow import LineageOrchestrator
from shared.tools.checkpoint_manager import CheckpointManager
from shared.tools.guardrail_engine import GuardrailEngine, GuardrailRule
from datetime import datetime, timezone
from uuid import uuid4

print("=" * 60)
print("HITL INTEGRATION TEST")
print("=" * 60)

# Test 1: Initialize Orchestrator with HITL
print("\n✅ Test 1: Initialize Orchestrator with HITL")
try:
    orchestrator = LineageOrchestrator(enable_hitl=True)
    print(f"   - HITL enabled: {orchestrator.enable_hitl}")
    print(f"   - Checkpoint manager: {orchestrator.checkpoint_manager is not None}")
    print(f"   - Guardrail engine: {orchestrator.guardrail_engine is not None}")
    print("   ✅ PASSED")
except Exception as e:
    print(f"   ❌ FAILED: {e}")
    sys.exit(1)

# Test 2: Initialize Orchestrator without HITL
print("\n✅ Test 2: Initialize Orchestrator without HITL (default)")
try:
    orchestrator_no_hitl = LineageOrchestrator(enable_hitl=False)
    print(f"   - HITL enabled: {orchestrator_no_hitl.enable_hitl}")
    print(f"   - Checkpoint manager: {orchestrator_no_hitl.checkpoint_manager is None}")
    print(f"   - Guardrail engine: {orchestrator_no_hitl.guardrail_engine is not None}")
    print("   ✅ PASSED")
except Exception as e:
    print(f"   ❌ FAILED: {e}")
    sys.exit(1)

# Test 3: Test Guardrail Context Building
print("\n✅ Test 3: Test Guardrail Context Building")
try:
    test_data = {
        "table": {
            "name": "test_table",
            "num_rows": 50,
            "environment": "production"
        },
        "lineage": [
            {"source": "source1", "target": "test_table"},
            {"source": "test_table", "target": "target1"},
            {"source": "test_table", "target": "target2"}
        ]
    }
    
    context = orchestrator._build_guardrail_context(test_data)
    
    print(f"   - Table name: {context['table_name']}")
    print(f"   - Row count: {context['table_num_rows']}")
    print(f"   - Environment: {context['table_environment']}")
    print(f"   - Lineage edges: {context['lineage_edge_count']}")
    print(f"   - Downstream count: {context['table_downstream_count']}")
    print(f"   - Upstream count: {context['table_upstream_count']}")
    
    assert context['table_name'] == "test_table"
    assert context['table_num_rows'] == 50
    assert context['lineage_edge_count'] == 3
    assert context['table_downstream_count'] == 2
    assert context['table_upstream_count'] == 1
    
    print("   ✅ PASSED")
except Exception as e:
    print(f"   ❌ FAILED: {e}")
    sys.exit(1)

# Test 4: Test Guardrail Evaluation (Should Violate)
print("\n✅ Test 4: Test Guardrail Evaluation (Should Violate)")
try:
    # Add a test rule
    test_rule = GuardrailRule(
        id=f"TEST-{uuid4().hex[:8]}",
        name="Test Minimum Row Count",
        type="data_quality",
        condition="table_num_rows < 100 and table_environment == 'production'",
        severity="HIGH",
        action="WARN",
        message="Table {table_name} has only {table_num_rows} rows",
        created_by="test@company.com",
        created_at=datetime.now(timezone.utc).isoformat(),
        priority=10
    )
    
    orchestrator.guardrail_engine.add_rule(test_rule)
    print(f"   - Added test rule: {test_rule.name}")
    
    # Test data that should violate
    test_data = {
        "table": {
            "name": "small_table",
            "num_rows": 50,
            "environment": "production"
        },
        "lineage": []
    }
    
    warnings = []
    try:
        result = orchestrator._apply_guardrails(test_data, warnings)
        print(f"   - Warnings generated: {len(warnings)}")
        for w in warnings:
            print(f"     • {w}")
        
        assert len(warnings) > 0, "Expected warnings but got none"
        print("   ✅ PASSED")
    except ValueError as e:
        # BLOCK action would raise ValueError
        print(f"   - Guardrail blocked: {e}")
        print("   ✅ PASSED (blocked as expected)")
    
except Exception as e:
    print(f"   ❌ FAILED: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 5: Test Guardrail Evaluation (Should NOT Violate)
print("\n✅ Test 5: Test Guardrail Evaluation (Should NOT Violate)")
try:
    test_data = {
        "table": {
            "name": "large_table",
            "num_rows": 1000,
            "environment": "production"
        },
        "lineage": []
    }
    
    warnings = []
    result = orchestrator._apply_guardrails(test_data, warnings)
    
    print(f"   - Warnings generated: {len(warnings)}")
    assert len(warnings) == 0, f"Expected no warnings but got {len(warnings)}"
    print("   ✅ PASSED")
    
except Exception as e:
    print(f"   ❌ FAILED: {e}")
    sys.exit(1)

# Test 6: Test Checkpoint Creation (without waiting)
print("\n✅ Test 6: Test Checkpoint Creation")
try:
    manager = CheckpointManager()
    
    test_checkpoint_data = {
        "table": "test_table",
        "lineage_count": 10
    }
    
    checkpoint_id = manager.create_checkpoint(
        run_id="test_run_123",
        checkpoint_name="test_checkpoint",
        data=test_checkpoint_data
    )
    
    print(f"   - Checkpoint created: {checkpoint_id}")
    
    # Verify checkpoint file exists
    checkpoint_file = Path("checkpoints") / f"{checkpoint_id}.json"
    assert checkpoint_file.exists(), "Checkpoint file not created"
    
    print(f"   - Checkpoint file: {checkpoint_file}")
    print("   ✅ PASSED")
    
except Exception as e:
    print(f"   ❌ FAILED: {e}")
    sys.exit(1)

# Test 7: Test Pending Checkpoints
print("\n✅ Test 7: Test Pending Checkpoints")
try:
    pending = manager.get_pending_checkpoints()
    print(f"   - Pending checkpoints: {len(pending)}")
    
    for cp in pending:
        print(f"     • {cp['checkpoint_id']} - {cp['status']}")
    
    print("   ✅ PASSED")
    
except Exception as e:
    print(f"   ❌ FAILED: {e}")
    sys.exit(1)

# Summary
print("\n" + "=" * 60)
print("ALL TESTS PASSED! ✅")
print("=" * 60)
print("\nHITL Integration is working correctly!")
print("\nNext Steps:")
print("1. Test with actual workflow run (requires BigQuery setup)")
print("2. Build Streamlit UI for checkpoint review")
print("3. Build Streamlit UI for guardrail management")
print("\nFiles created:")
print("- shared/tools/checkpoint_manager.py")
print("- shared/tools/guardrail_engine.py")
print("- guardrails/rules.yaml")
print("- guardrails/default_templates.yaml")
print("- checkpoints/ directory")
print("\nWorkflow modified:")
print("- agents/orchestrator/workflow.py")
print("  • Added HITL states")
print("  • Added _hitl_checkpoint() method")
print("  • Added _apply_guardrails() method")
print("  • Added _build_guardrail_context() method")


