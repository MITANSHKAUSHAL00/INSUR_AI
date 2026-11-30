"""
Tests for Local Supervised ML Classifier, ClassificationAgent, and 7-Agent Controller.
"""

import json
from pathlib import Path
from ml.predict import predict_claim, get_ml_status, get_ml_metrics
from agents.classification_agent import ClassificationAgent
from controller import ClaimController


def test_ml_artifacts_and_metrics_exist():
    st = get_ml_status()
    assert st['ml_ready'] is True
    assert st['type_model_available'] is True
    assert st['category_model_available'] is True
    metrics = get_ml_metrics()
    assert metrics is not None
    assert metrics['dataset']['unique_samples_after_dedup'] >= 2000
    assert 0.5 <= metrics['insurance_type_model']['test_accuracy'] <= 1.0


def test_ml_predict_all_four_types():
    samples = [
        ("Emergency appendectomy surgery and 5-day inpatient hospitalization at Apollo.", "Health"),
        ("Rear-end collision damaged bumper, tailgate, and cracked windshield on highway.", "Motor"),
        ("International flight cancelled by airline due to crew strike; hotel forfeited.", "Travel"),
        ("Kitchen gas leak sparked fire destroying cabinets and electrical wiring.", "Property"),
    ]
    for desc, expected_type in samples:
        pred = predict_claim(desc)
        assert pred['available'] is True
        assert pred['predicted_insurance_type'] == expected_type
        assert 0.0 < pred['type_score'] <= 1.0
        assert 'not the probability that the claim is valid' in pred['score_disclaimer'].lower()


def test_classification_agent_flags_mismatch_and_short_ambiguity():
    agent = ClassificationAgent()
    # Mismatch: Health submitted for obvious Motor crash
    r_mis = agent.analyze({
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'description': 'Car bumper and radiator crushed in highway rear-end collision; vehicle towed to garage.',
    })
    assert r_mis['predicted_insurance_type'] == 'Motor'
    assert r_mis['type_agreement'] is False
    assert r_mis['requires_human_confirmation'] is True
    assert len(r_mis['mismatch_flags']) >= 1

    # Short ambiguous description -> requests human confirmation
    r_short = agent.analyze({
        'insurance_type': 'Health',
        'claim_category': 'Outpatient',
        'description': 'bill receipt',
    })
    assert r_short['ambiguous'] is True
    assert r_short['requires_human_confirmation'] is True


def test_controller_runs_all_7_agents_and_blocks_approval_on_failure(isolated_db, monkeypatch):
    ctrl = ClaimController()
    cid = isolated_db.create_claim({
        'customer_name': 'Ananya Deshmukh',
        'insurance_type': 'Health',
        'claim_category': 'Hospitalization',
        'policy_number': 'POL-HEALTH-DEMO-2026',
        'incident_date': '2026-06-15',
        'claimed_amount': 100000.0,
        'description': 'Emergency inpatient hospitalization for appendectomy surgery.',
    })
    isolated_db.save_document(cid, 'Hospital Bill', 'bill.pdf', 'bill.pdf', 2048, 'hospital bill discharge summary invoice 100000')

    res = ctrl.run_analysis(cid)
    assert res['success'] is True
    assert res['analysis_complete'] is True
    assert len(res['agents_run']) == 7
    assert res['agents_skipped'] == []
    assert res['estimated_payout'] == 85500.0

    # Now simulate essential agent failure (e.g. PolicyAgent raises RuntimeError)
    def boom(*args, **kwargs):
        raise RuntimeError("Simulated DB connection failure")

    monkeypatch.setattr(ctrl.policy_agent, 'analyze', boom)
    res_fail = ctrl.run_analysis(cid)
    assert res_fail['analysis_complete'] is False
    assert 'policy' in res_fail['agents_failed']
    assert res_fail['recommendation']['decision'] != 'approve'
    c_after = isolated_db.get_claim_by_id(cid)
    assert c_after['is_outdated'] is True
    assert c_after['analysis_complete'] is False
