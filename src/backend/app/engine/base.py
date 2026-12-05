"""Abstract safety rule interface and structured match output."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.engine.scoring import SEVERITY_WEIGHTS
from app.models.schemas import CallRecordInput, RuleMetadata, Severity

if TYPE_CHECKING:
    from app.models.policy import RulePolicyConfig


@dataclass(frozen=True, slots=True)
class RuleMatch:
    """Raw finding produced by a deterministic safety rule prior to redaction."""

    rule_id: str
    rule_name: str
    severity: Severity
    turn_id: str
    evidence_snippet: str
    explanation: str


class SafetyRule(ABC):
    """Base contract for pluggable deterministic voice-agent safety rules."""

    rule_id: str
    name: str
    description: str
    severity: Severity
    category: str
    enabled: bool = True

    def __init__(self, config: RulePolicyConfig | None = None) -> None:
        self.config = config
        if config is not None:
            self.enabled = config.enabled
            self.severity = config.severity

    def metadata(self) -> RuleMetadata:
        return RuleMetadata(
            rule_id=self.rule_id,
            name=self.name,
            description=self.description,
            severity=self.severity,
            weight=SEVERITY_WEIGHTS[self.severity],
            category=self.category,
            enabled=self.enabled,
        )

    @abstractmethod
    def evaluate(self, call: CallRecordInput) -> list[RuleMatch]:
        """Evaluate a validated call record and return deterministic matches."""
        raise NotImplementedError
