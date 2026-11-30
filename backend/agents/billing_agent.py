"""
Agent 5: Billing & Financial Calculation Agent.
Uses the centralized Decimal/paise financial engine exclusively.
Never trusts user-entered estimated_payout.
"""

import logging
from engines.financial_engine import calculate_claim_payout

logger = logging.getLogger(__name__)


class BillingAgent:
    """Calculates deterministic claim payouts and itemized ledgers via financial_engine."""

    def analyze(self, claim_data: dict, policy_result: dict = None) -> dict:
        insurance_type = claim_data.get('insurance_type', '')
        claim_category = claim_data.get('claim_category', '')
        logger.info(f"[BillingAgent] Computing deterministic payout for {insurance_type}/{claim_category}")
        return calculate_claim_payout(claim_data=claim_data, policy_result=policy_result or {})
