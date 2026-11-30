"""
Agents Package for Multi-Agent Insurance Claim Assistant.
Each agent is a separate class with a single analyze() entry point.
"""

from .classification_agent import ClassificationAgent
from .document_agent import DocumentAgent
from .policy_agent import PolicyAgent
from .domain_agent import DomainAgent
from .billing_agent import BillingAgent
from .anomaly_agent import AnomalyAgent
from .assessment_agent import AssessmentAgent

__all__ = [
    'ClassificationAgent',
    'DocumentAgent',
    'PolicyAgent',
    'DomainAgent',
    'BillingAgent',
    'AnomalyAgent',
    'AssessmentAgent',
]
