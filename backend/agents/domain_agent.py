"""
Agent 4: Domain Analysis Agent.
Executes configurable line-of-business underwriting rules across
Health, Motor, Travel, and Property claims.
"""

import logging
from engines.domain_rules import evaluate_domain_rules

logger = logging.getLogger(__name__)


class DomainAgent:
    """Evaluates structured line-of-business underwriting rules."""

    def __init__(self):
        self.agent_name = "Domain Analysis"
        self.purpose = (
            "Evaluates line-of-business underwriting plausibility using configurable "
            "demonstration policy rules for Health, Motor, Travel, and Property."
        )

    def analyze(self, claim_data: dict, classification_result: dict, policy_result: dict, document_result: dict) -> dict:
        logger.info(f"[DomainAgent] Running domain rules for claim {claim_data.get('claim_number', '?')}")
        return evaluate_domain_rules(
            claim_data=claim_data,
            classification_result=classification_result or {},
            policy_result=policy_result or {},
            document_result=document_result or {},
        )
