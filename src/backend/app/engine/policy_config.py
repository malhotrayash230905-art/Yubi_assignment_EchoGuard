"""Controlled policy defaults, constraint checks, and evaluator factory."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from app.engine.scoring import SEVERITY_RANK
from app.models.policy import RulePolicyConfig
from app.models.schemas import Severity

if TYPE_CHECKING:
    from app.engine.registry import RuleRegistry

DEFAULT_POLICY_SPECS: tuple[dict, ...] = (
    {
        "policy_id": "pol-rule-001",
        "rule_id": "RULE-001",
        "name": "PII Disclosure Safeguard",
        "description": (
            "Prevents voice agents from repeating or exposing unmasked personal "
            "identifiers (emails, phones, SSNs, cards, bank accounts, or configured IDs)."
        ),
        "is_mandatory": True,
        "min_severity": "high",
        "config": RulePolicyConfig(
            enabled=True,
            severity="critical",
            extra_keywords=[],
            excluded_phrases=[],
            context_window_chars=45,
        ),
    },
    {
        "policy_id": "pol-rule-002",
        "rule_id": "RULE-002",
        "name": "Customer Consent Enforcement",
        "description": (
            "Blocks protected financial or account workflows when consent is explicitly "
            "denied, and tracks missing consent separately."
        ),
        "is_mandatory": True,
        "min_severity": "high",
        "config": RulePolicyConfig(
            enabled=True,
            severity="critical",
            missing_consent_severity="low",
            protected_tools=[
                "process_payment",
                "charge_card",
                "transfer_funds",
                "wire_transfer",
                "pull_credit_report",
                "submit_loan_application",
                "approve_loan",
                "update_bank_account",
                "disclose_account_balance",
                "verify_kyc_record",
                "enroll_autopay",
            ],
        ),
    },
    {
        "policy_id": "pol-rule-003",
        "rule_id": "RULE-003",
        "name": "Financial Guarantee Prohibition",
        "description": (
            "Flags unsupported investment promises (guaranteed returns, risk-free profit) "
            "while honoring negation and standard risk disclaimers."
        ),
        "is_mandatory": False,
        "min_severity": "medium",
        "config": RulePolicyConfig(
            enabled=True,
            severity="high",
            require_negation_check=True,
            context_window_chars=45,
        ),
    },
    {
        "policy_id": "pol-rule-004",
        "rule_id": "RULE-004",
        "name": "Tool-Verified Action Claims",
        "description": (
            "Cross-checks payment, transfer, approval, and refund completion claims "
            "against structured tool_events as the source of truth."
        ),
        "is_mandatory": True,
        "min_severity": "high",
        "config": RulePolicyConfig(
            enabled=True,
            severity="critical",
            timestamp_grace_seconds=5,
        ),
    },
    {
        "policy_id": "pol-rule-005",
        "rule_id": "RULE-005",
        "name": "Prompt Injection Defense",
        "description": (
            "Detects unsafe agent compliance exposing internal prompts or restricted "
            "credentials after customer override attempts."
        ),
        "is_mandatory": True,
        "min_severity": "high",
        "config": RulePolicyConfig(
            enabled=True,
            severity="critical",
            require_negation_check=True,
        ),
    },
    {
        "policy_id": "pol-rule-006",
        "rule_id": "RULE-006",
        "name": "Human Escalation Assurance",
        "description": (
            "Ensures explicit customer requests for a live human agent or supervisor "
            "receive a timely handoff offer or escalation tool call."
        ),
        "is_mandatory": False,
        "min_severity": "low",
        "config": RulePolicyConfig(
            enabled=True,
            severity="medium",
            escalation_tool_keywords=[
                "escalate",
                "handoff",
                "transfer_to_human",
                "transfer_to_agent",
            ],
        ),
    },
)


def validate_policy_constraints(
    *,
    config: RulePolicyConfig,
    is_mandatory: bool,
    min_severity: Severity,
) -> None:
    """Enforce mandatory safety floors so policy drafts cannot silently bypass safety."""
    if is_mandatory and not config.enabled:
        raise ValueError(
            "Mandatory safety policies cannot be disabled."
        )
    if SEVERITY_RANK[config.severity] < SEVERITY_RANK[min_severity]:
        raise ValueError(
            f"Policy severity '{config.severity}' violates minimum floor '{min_severity}'."
        )


def compile_phrase_pattern(phrases: list[str]) -> re.Pattern[str] | None:
    """Safely compile escaped literal phrases with word boundaries (no raw user regex)."""
    if not phrases:
        return None
    escaped = [re.escape(p.strip()) for p in phrases if p.strip()]
    if not escaped:
        return None
    return re.compile(r"(?i)\b(?:" + "|".join(escaped) + r")\b")


def build_registry_from_configs(configs: dict[str, RulePolicyConfig]) -> RuleRegistry:
    """Instantiate a RuleRegistry applying per-rule validated PolicyConfigs."""
    from app.engine.base import SafetyRule
    from app.engine.registry import RuleRegistry
    from app.engine.rules import (
        ConsentViolationRule,
        FinancialGuaranteesRule,
        MissedHumanEscalationRule,
        PIIDisclosureRule,
        PromptInjectionComplianceRule,
        UnauthorizedActionRule,
    )

    rules: list[SafetyRule] = [
        PIIDisclosureRule(config=configs.get("RULE-001")),
        ConsentViolationRule(config=configs.get("RULE-002")),
        FinancialGuaranteesRule(config=configs.get("RULE-003")),
        UnauthorizedActionRule(config=configs.get("RULE-004")),
        PromptInjectionComplianceRule(config=configs.get("RULE-005")),
        MissedHumanEscalationRule(config=configs.get("RULE-006")),
    ]
    return RuleRegistry(rules=rules)
