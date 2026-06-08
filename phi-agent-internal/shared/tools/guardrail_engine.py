"""
Guardrail Engine for Dynamic Validation Rules
==============================================

This module manages and evaluates guardrail rules for lineage analysis.

Key Concepts:
- Guardrail: A validation rule that checks if data meets business requirements
- Rule: A condition + action (e.g., "if rows < 100, then WARN")
- Violation: When data breaks a guardrail rule
- Action: What to do when a rule is violated (WARN, REQUIRE_APPROVAL, BLOCK)

How it works:
1. Rules are stored in a YAML file (guardrails/rules.yaml)
2. Engine loads rules at startup
3. During workflow, engine evaluates all rules against data
4. If a rule condition is true, a violation is created
5. Violations trigger actions (warn, pause for approval, or block)

Example Rule:
  name: "Minimum Row Count"
  condition: "table_num_rows < 100"
  action: "WARN"
  message: "Table {table_name} has only {table_num_rows} rows"
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
from pathlib import Path
import yaml
import json


@dataclass
class GuardrailRule:
    """
    A single guardrail validation rule.
    
    Attributes:
        id: Unique identifier (e.g., "GR-001")
        name: Human-readable name
        type: Category of rule
              - "data_quality": Checks data completeness/correctness
              - "compliance": Regulatory/policy requirements
              - "business_logic": Business-specific rules
              - "risk_assessment": Risk evaluation rules
        condition: Python expression that evaluates to True/False
                   Example: "table_num_rows < 100"
        severity: How serious is this violation
                  - "LOW": Minor issue
                  - "MEDIUM": Moderate concern
                  - "HIGH": Serious problem
                  - "CRITICAL": Must be fixed immediately
        action: What to do when rule is violated
                - "WARN": Log warning, continue workflow
                - "REQUIRE_APPROVAL": Pause for human review
                - "BLOCK": Stop workflow immediately
        message: Description shown when rule is violated
                 Can use {variable_name} for dynamic values
        created_by: Email of person who created this rule
        created_at: ISO timestamp when rule was created
        enabled: Whether this rule is active
        justification: Why this rule exists (optional)
        priority: Higher priority rules evaluated first (0-100)
    """
    id: str
    name: str
    type: str
    condition: str
    severity: str
    action: str
    message: str
    created_by: str
    created_at: str
    enabled: bool = True
    justification: Optional[str] = None
    priority: int = 0


@dataclass
class GuardrailViolation:
    """
    A guardrail violation detected during evaluation.
    
    Attributes:
        rule_id: ID of the rule that was violated
        rule_name: Name of the rule
        severity: Severity level
        action: Action to take
        message: Formatted message with actual values
        context: The data that was evaluated
        timestamp: When violation was detected
    """
    rule_id: str
    rule_name: str
    severity: str
    action: str
    message: str
    context: Dict[str, Any]
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class GuardrailEngine:
    """
    Evaluates guardrail rules against lineage analysis data.
    
    This class:
    - Loads rules from YAML file
    - Evaluates rules against workflow data
    - Detects rule conflicts
    - Allows adding/removing/updating rules
    
    File Structure:
    guardrails/
        ├── rules.yaml          (active rules)
        └── default_templates.yaml  (pre-built templates)
    
    Rules File Format (YAML):
    rules:
      - id: "GR-001"
        name: "Minimum Row Count"
        type: "data_quality"
        condition: "table_num_rows < 100"
        severity: "HIGH"
        action: "WARN"
        message: "Table {table_name} has only {table_num_rows} rows"
        created_by: "admin@company.com"
        created_at: "2026-05-19T10:00:00Z"
        enabled: true
        priority: 10
    """
    
    def __init__(self, rules_file: str = "guardrails/rules.yaml"):
        """
        Initialize the guardrail engine.
        
        Args:
            rules_file: Path to YAML file containing rules
        """
        self.rules_file = Path(rules_file)
        self.rules: List[GuardrailRule] = []
        self.load_rules()
    
    def load_rules(self) -> None:
        """
        Load rules from YAML file.
        
        If file doesn't exist, creates an empty rules file.
        Rules are sorted by priority (higher priority first).
        """
        # Create directory and file if they don't exist
        if not self.rules_file.exists():
            self.rules_file.parent.mkdir(parents=True, exist_ok=True)
            self.rules_file.write_text("rules: []\n", encoding="utf-8")
            self.rules = []
            return
        
        # Load rules from YAML
        try:
            data = yaml.safe_load(self.rules_file.read_text(encoding="utf-8"))
            rule_dicts = data.get("rules", [])
            
            # Convert dictionaries to GuardrailRule objects
            self.rules = [GuardrailRule(**rule) for rule in rule_dicts]
            
            # Sort by priority (higher first)
            self.rules.sort(key=lambda r: r.priority, reverse=True)
            
        except Exception as e:
            print(f"Error loading rules from {self.rules_file}: {e}")
            self.rules = []
    
    def save_rules(self) -> None:
        """
        Save current rules to YAML file.
        
        Converts GuardrailRule objects to dictionaries and writes to file.
        """
        # Convert rules to dictionaries
        data = {
            "rules": [
                {
                    "id": r.id,
                    "name": r.name,
                    "type": r.type,
                    "condition": r.condition,
                    "severity": r.severity,
                    "action": r.action,
                    "message": r.message,
                    "created_by": r.created_by,
                    "created_at": r.created_at,
                    "enabled": r.enabled,
                    "justification": r.justification,
                    "priority": r.priority
                }
                for r in self.rules
            ]
        }
        
        # Write to YAML file
        self.rules_file.write_text(
            yaml.dump(data, default_flow_style=False, sort_keys=False),
            encoding="utf-8"
        )
    
    def add_rule(self, rule: GuardrailRule) -> None:
        """
        Add a new guardrail rule.
        
        The rule is added to the list, sorted by priority, and saved to file.
        
        Args:
            rule: The guardrail rule to add
        
        Example:
            engine = GuardrailEngine()
            new_rule = GuardrailRule(
                id="GR-001",
                name="Minimum Row Count",
                type="data_quality",
                condition="table_num_rows < 100",
                severity="HIGH",
                action="WARN",
                message="Table {table_name} has only {table_num_rows} rows",
                created_by="admin@company.com",
                created_at=datetime.now(timezone.utc).isoformat(),
                priority=10
            )
            engine.add_rule(new_rule)
        """
        self.rules.append(rule)
        # Re-sort by priority
        self.rules.sort(key=lambda r: r.priority, reverse=True)
        self.save_rules()
    
    def remove_rule(self, rule_id: str) -> bool:
        """
        Remove a guardrail rule by ID.
        
        Args:
            rule_id: ID of the rule to remove
        
        Returns:
            True if rule was found and removed, False otherwise
        """
        original_count = len(self.rules)
        self.rules = [r for r in self.rules if r.id != rule_id]
        
        if len(self.rules) < original_count:
            self.save_rules()
            return True
        
        return False
    
    def update_rule(self, rule_id: str, updates: Dict[str, Any]) -> bool:
        """
        Update an existing rule.
        
        Args:
            rule_id: ID of the rule to update
            updates: Dictionary of fields to update
        
        Returns:
            True if rule was found and updated, False otherwise
        
        Example:
            engine.update_rule("GR-001", {"enabled": False})
        """
        for rule in self.rules:
            if rule.id == rule_id:
                # Update specified fields
                for key, value in updates.items():
                    if hasattr(rule, key):
                        setattr(rule, key, value)
                
                # Re-sort if priority changed
                if "priority" in updates:
                    self.rules.sort(key=lambda r: r.priority, reverse=True)
                
                self.save_rules()
                return True
        
        return False
    
    def get_rule(self, rule_id: str) -> Optional[GuardrailRule]:
        """
        Get a specific rule by ID.
        
        Args:
            rule_id: ID of the rule
        
        Returns:
            GuardrailRule object or None if not found
        """
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        return None
    
    def evaluate(self, context: Dict[str, Any]) -> List[GuardrailViolation]:
        """
        Evaluate all enabled rules against the given context.
        
        This is the main method that checks if data violates any rules.
        
        Process:
        1. Loop through all enabled rules (sorted by priority)
        2. For each rule, evaluate its condition
        3. If condition is True, create a violation
        4. Return list of all violations
        
        Args:
            context: Dictionary of data to evaluate
                     Example: {
                         "table_name": "users",
                         "table_num_rows": 50,
                         "table_environment": "production"
                     }
        
        Returns:
            List of GuardrailViolation objects
        
        Example:
            context = {
                "table_name": "users",
                "table_num_rows": 50,
                "table_environment": "production"
            }
            violations = engine.evaluate(context)
            for v in violations:
                print(f"VIOLATION: {v.message}")
        """
        violations = []
        
        for rule in self.rules:
            # Skip disabled rules
            if not rule.enabled:
                continue
            
            try:
                # Evaluate the rule condition
                if self._evaluate_condition(rule.condition, context):
                    # Rule violated - create violation object
                    violation = GuardrailViolation(
                        rule_id=rule.id,
                        rule_name=rule.name,
                        severity=rule.severity,
                        action=rule.action,
                        message=self._format_message(rule.message, context),
                        context=context
                    )
                    violations.append(violation)
                    
            except Exception as e:
                # If rule evaluation fails, log error but don't crash
                print(f"Error evaluating rule {rule.id} ({rule.name}): {e}")
                continue
        
        return violations
    
    def _evaluate_condition(self, condition: str, context: Dict[str, Any]) -> bool:
        """
        Safely evaluate a condition expression.
        
        This method:
        1. Flattens nested context (e.g., table.name -> table_name)
        2. Creates a safe namespace with only allowed functions
        3. Evaluates the condition using Python's eval()
        4. Returns True/False
        
        Security:
        - Only safe built-in functions are allowed
        - No access to dangerous functions like open(), exec(), etc.
        - Errors return False instead of crashing
        
        Args:
            condition: Python expression (e.g., "table_num_rows < 100")
            context: Data dictionary
        
        Returns:
            True if condition is met, False otherwise
        """
        # Flatten nested dictionaries for easier condition writing
        namespace = self._flatten_context(context)
        
        # Add safe built-in functions
        safe_functions = {
            "len": len,
            "str": str,
            "int": int,
            "float": float,
            "bool": bool,
            "min": min,
            "max": max,
            "sum": sum,
            "abs": abs,
            "round": round,
            "any": any,
            "all": all,
        }
        namespace.update(safe_functions)
        
        try:
            # Evaluate condition with restricted builtins
            result = eval(condition, {"__builtins__": {}}, namespace)
            return bool(result)
        except Exception as e:
            print(f"Error evaluating condition '{condition}': {e}")
            return False
    
    def _flatten_context(self, context: Dict[str, Any], prefix: str = "") -> Dict[str, Any]:
        """
        Flatten nested dictionaries for easier condition writing.
        
        Example:
            Input:  {"table": {"name": "users", "rows": 100}}
            Output: {"table_name": "users", "table_rows": 100}
        
        This allows conditions like:
            "table_name == 'users'" instead of "table['name'] == 'users'"
        
        Args:
            context: Nested dictionary
            prefix: Current prefix for keys
        
        Returns:
            Flattened dictionary
        """
        flat = {}
        
        for key, value in context.items():
            new_key = f"{prefix}{key}" if prefix else key
            
            if isinstance(value, dict):
                # Recursively flatten nested dictionaries
                flat.update(self._flatten_context(value, f"{new_key}_"))
            else:
                flat[new_key] = value
        
        return flat
    
    def _format_message(self, message: str, context: Dict[str, Any]) -> str:
        """
        Format message with actual values from context.
        
        Example:
            message: "Table {table_name} has only {table_num_rows} rows"
            context: {"table_name": "users", "table_num_rows": 50}
            result:  "Table users has only 50 rows"
        
        Args:
            message: Message template with {variable} placeholders
            context: Data dictionary
        
        Returns:
            Formatted message string
        """
        flat_context = self._flatten_context(context)
        
        try:
            return message.format(**flat_context)
        except KeyError as e:
            # If variable not found, return message as-is
            return message
    
    def get_conflicting_rules(self, violations: List[GuardrailViolation]) -> List[tuple]:
        """
        Detect conflicting rules.
        
        Conflicts occur when multiple rules apply to the same entity
        but have different actions.
        
        Example conflict:
            Rule 1: "If rows < 100, WARN"
            Rule 2: "If rows < 100, BLOCK"
            Both apply to same table -> conflict!
        
        Args:
            violations: List of violations to check
        
        Returns:
            List of (entity, violations) tuples for conflicting rules
        
        Example:
            conflicts = engine.get_conflicting_rules(violations)
            if conflicts:
                print("Conflicting rules detected!")
                for entity, entity_violations in conflicts:
                    print(f"Entity: {entity}")
                    for v in entity_violations:
                        print(f"  - {v.rule_name}: {v.action}")
        """
        conflicts = []
        
        # Group violations by affected entity (e.g., table name)
        by_entity = {}
        for v in violations:
            # Try to extract entity identifier
            entity = v.context.get("table_name", "unknown")
            if not entity or entity == "unknown":
                entity = v.context.get("table", {}).get("name", "unknown")
            
            by_entity.setdefault(entity, []).append(v)
        
        # Check for conflicting actions on same entity
        for entity, entity_violations in by_entity.items():
            actions = set(v.action for v in entity_violations)
            
            # If multiple different actions, it's a conflict
            if len(actions) > 1:
                conflicts.append((entity, entity_violations))
        
        return conflicts
    
    def get_enabled_count(self) -> int:
        """Get count of enabled rules."""
        return sum(1 for r in self.rules if r.enabled)
    
    def get_disabled_count(self) -> int:
        """Get count of disabled rules."""
        return sum(1 for r in self.rules if not r.enabled)
    
    def get_rules_by_type(self, rule_type: str) -> List[GuardrailRule]:
        """Get all rules of a specific type."""
        return [r for r in self.rules if r.type == rule_type]
    
    def get_rules_by_severity(self, severity: str) -> List[GuardrailRule]:
        """Get all rules of a specific severity."""
        return [r for r in self.rules if r.severity == severity]


# Example usage (for testing)
if __name__ == "__main__":
    from uuid import uuid4
    
    # Create engine
    engine = GuardrailEngine()
    
    # Add a test rule
    test_rule = GuardrailRule(
        id=f"GR-{uuid4().hex[:8]}",
        name="Minimum Row Count for Production",
        type="data_quality",
        condition="table_num_rows < 100 and table_environment == 'production'",
        severity="HIGH",
        action="WARN",
        message="Production table {table_name} has only {table_num_rows} rows (expected: >100)",
        created_by="test@company.com",
        created_at=datetime.now(timezone.utc).isoformat(),
        enabled=True,
        justification="Company policy requires minimum 100 rows in production tables",
        priority=10
    )
    
    engine.add_rule(test_rule)
    print(f"✅ Added rule: {test_rule.name}")
    print(f"   Rule ID: {test_rule.id}")
    print(f"   Rules file: {engine.rules_file}")
    
    # Test evaluation with violation
    print("\n--- Test 1: Should violate (50 rows in production) ---")
    context1 = {
        "table_name": "users",
        "table_num_rows": 50,
        "table_environment": "production"
    }
    violations1 = engine.evaluate(context1)
    print(f"Violations found: {len(violations1)}")
    for v in violations1:
        print(f"  ⚠️  {v.message}")
        print(f"      Action: {v.action}, Severity: {v.severity}")
    
    # Test evaluation without violation
    print("\n--- Test 2: Should NOT violate (150 rows in production) ---")
    context2 = {
        "table_name": "orders",
        "table_num_rows": 150,
        "table_environment": "production"
    }
    violations2 = engine.evaluate(context2)
    print(f"Violations found: {len(violations2)}")
    
    # Test evaluation without violation (dev environment)
    print("\n--- Test 3: Should NOT violate (50 rows in dev) ---")
    context3 = {
        "table_name": "test_table",
        "table_num_rows": 50,
        "table_environment": "development"
    }
    violations3 = engine.evaluate(context3)
    print(f"Violations found: {len(violations3)}")
    
    print(f"\n✅ Guardrail engine test complete!")
    print(f"   Total rules: {len(engine.rules)}")
    print(f"   Enabled: {engine.get_enabled_count()}")


