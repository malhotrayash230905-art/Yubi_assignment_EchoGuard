"""Rule registry for modular safety policy configuration."""

from __future__ import annotations

from app.engine.base import SafetyRule
from app.engine.rules import (
    ConsentViolationRule,
    FinancialGuaranteesRule,
    MissedHumanEscalationRule,
    PIIDisclosureRule,
    PromptInjectionComplianceRule,
    UnauthorizedActionRule,
)
from app.models.schemas import RuleMetadata


class RuleRegistry:
    """Maintains an ordered collection of pluggable deterministic safety rules."""

    def __init__(self, rules: list[SafetyRule] | None = None) -> None:
        self._rules: list[SafetyRule] = list(rules) if rules is not None else [
            PIIDisclosureRule(),
            ConsentViolationRule(),
            FinancialGuaranteesRule(),
            UnauthorizedActionRule(),
            PromptInjectionComplianceRule(),
            MissedHumanEscalationRule(),
        ]

    def register(self, rule: SafetyRule) -> None:
        self._rules.append(rule)

    def enabled_rules(self) -> list[SafetyRule]:
        return [rule for rule in self._rules if rule.enabled]

    def list_metadata(self) -> list[RuleMetadata]:
        return [rule.metadata() for rule in self._rules]
