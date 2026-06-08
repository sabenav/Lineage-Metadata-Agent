"""
Simple test to verify guardrails are working correctly.
"""
import sys
from pathlib import Path

# Add parent directory to path
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from shared.tools.guardrail_engine import GuardrailEngine

print("=" * 70)
print("GUARDRAIL ENGINE TEST")
print("=" * 70)

# Initialize engine
engine = GuardrailEngine("guardrails/rules.yaml")

print(f"\n✅ Loaded {len(engine.rules)} rules from guardrails/rules.yaml")
print(f"   - Enabled: {engine.get_enabled_count()}")
print(f"   - Disabled: {engine.get_disabled_count()}")

print("\n📋 Rules loaded:")
for i, rule in enumerate(engine.rules, 1):
    print(f"   {i}. {rule.name}")
    print(f"      ID: {rule.id}")
    print(f"      Condition: {rule.condition}")
    print(f"      Action: {rule.action}")
    print(f"      Enabled: {rule.enabled}")
    print()

# Test with data that should trigger violations
print("=" * 70)
print("TEST 1: Data that SHOULD trigger violations")
print("=" * 70)

test_context_1 = {
    "table_name": "claims_summary",
    "table_num_rows": 50,  # Less than 100
    "table_environment": "production",
    "lineage_edge_count": 3,  # Less than 5
}

print(f"\nTest context:")
for key, value in test_context_1.items():
    print(f"   {key}: {value}")

violations_1 = engine.evaluate(test_context_1)

print(f"\n🔍 Violations found: {len(violations_1)}")
for v in violations_1:
    print(f"\n   ⚠️  {v.rule_name}")
    print(f"      Rule ID: {v.rule_id}")
    print(f"      Severity: {v.severity}")
    print(f"      Action: {v.action}")
    print(f"      Message: {v.message}")

# Test with data that should NOT trigger violations
print("\n" + "=" * 70)
print("TEST 2: Data that should NOT trigger violations")
print("=" * 70)

test_context_2 = {
    "table_name": "claims_summary",
    "table_num_rows": 150,  # More than 100
    "table_environment": "production",
    "lineage_edge_count": 8,  # More than 5
}

print(f"\nTest context:")
for key, value in test_context_2.items():
    print(f"   {key}: {value}")

violations_2 = engine.evaluate(test_context_2)

print(f"\n🔍 Violations found: {len(violations_2)}")
if violations_2:
    for v in violations_2:
        print(f"\n   ⚠️  {v.rule_name}")
        print(f"      Message: {v.message}")
else:
    print("   ✅ No violations - all rules passed!")

# Test with actual lineage data structure
print("\n" + "=" * 70)
print("TEST 3: Simulated lineage_data structure")
print("=" * 70)

# This simulates what the workflow actually passes
lineage_data = {
    "table": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
    "lineage": [
        {"source": "table_a", "target": "claims_summary"},
        {"source": "table_b", "target": "claims_summary"},
        {"source": "claims_summary", "target": "table_c"},
    ],
    "columns": ["col1", "col2", "col3"],
    "metadata": {
        "num_rows": 75,  # Should trigger violation
        "environment": "production"
    }
}

print(f"\nLineage data structure:")
print(f"   table: {lineage_data['table']}")
print(f"   lineage edges: {len(lineage_data['lineage'])}")
print(f"   columns: {len(lineage_data['columns'])}")
print(f"   metadata: {lineage_data['metadata']}")

# Build context like the workflow does
from agents.orchestrator.workflow import LineageOrchestrator

orchestrator = LineageOrchestrator()
context_3 = orchestrator._build_guardrail_context(lineage_data)

print(f"\n📊 Built context from lineage_data:")
for key, value in context_3.items():
    if not isinstance(value, (dict, list)):
        print(f"   {key}: {value}")

violations_3 = engine.evaluate(context_3)

print(f"\n🔍 Violations found: {len(violations_3)}")
for v in violations_3:
    print(f"\n   ⚠️  {v.rule_name}")
    print(f"      Message: {v.message}")

print("\n" + "=" * 70)
print("TEST COMPLETE")
print("=" * 70)

if violations_1:
    print("\n✅ Guardrails are working correctly!")
    print(f"   - Test 1 found {len(violations_1)} violations (expected)")
    print(f"   - Test 2 found {len(violations_2)} violations (expected 0)")
    print(f"   - Test 3 found {len(violations_3)} violations")
else:
    print("\n⚠️  WARNING: No violations found in Test 1!")
    print("   This suggests the rules are not matching the context.")
    print("   Check that your rules.yaml conditions match the context keys.")


