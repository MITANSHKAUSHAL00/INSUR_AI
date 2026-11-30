import { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { formatCurrency, formatDate, formatDateTime, formatFileSize } from '../utils/helpers';
import { StatusBadge, RiskBadge, InsuranceBadge, CoverageBadge, Spinner, toast } from './ui/UIComponents';

const CANONICAL_CATEGORIES = {
  Health: ['Hospitalization', 'Surgery', 'Outpatient', 'Dental', 'Vision', 'Prescription'],
  Motor: ['Accident', 'Theft', 'Windscreen Damage', 'Natural Disaster', 'Third-party Liability'],
  Travel: ['Trip Cancellation', 'Baggage Loss', 'Medical Emergency', 'Flight Delay', 'Passport Loss'],
  Property: ['Fire Damage', 'Flood Damage', 'Theft', 'Structural Damage', 'Natural Disaster'],
};

const AGENT_LABELS = {
  classification: '1. Classification Agent (Local ML)',
  document: '2. Document Verification & OCR Agent',
  policy: '3. Policy Eligibility & Clauses Agent',
  domain: '4. Domain Rules Agent',
  billing: '5. Deterministic Billing Agent (Decimal/Paise)',
  anomaly: '6. Anomaly & Risk Agent',
  assessment: '7. Claim Assessment Agent',
};

export function ClaimDetail({ claimId, onNavigate }) {
  const [claim, setClaim] = useState(null);
  const [loading, setLoading] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState(null);
  const [showLedger, setShowLedger] = useState(false);
  const [showAgents, setShowAgents] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [audits, setAudits] = useState([]);
  const [history, setHistory] = useState([]);

  // Edit Modal
  const [showEditModal, setShowEditModal] = useState(false);
  const [editForm, setEditForm] = useState({});
  const [savingEdit, setSavingEdit] = useState(false);
  const [uploadingDocs, setUploadingDocs] = useState(false);
  const additionalFileInputRef = useRef();

  // Reopen Modal
  const [showReopenModal, setShowReopenModal] = useState(false);
  const [reopenReason, setReopenReason] = useState('');
  const [reopening, setReopening] = useState(false);

  // Demonstration Review & Settlement
  const [reviewDecision, setReviewDecision] = useState('approve');
  const [partialPayout, setPartialPayout] = useState('');
  const [reviewNotes, setReviewNotes] = useState('');
  const [submittingReview, setSubmittingReview] = useState(false);
  const [settlementRef, setSettlementRef] = useState('');
  const [settlementNotes, setSettlementNotes] = useState('');
  const [settling, setSettling] = useState(false);
  const [reversalReason, setReversalReason] = useState('');

  const loadClaim = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getClaim(claimId);
      const c = res.data?.claim;
      setClaim(c);
      if (c) {
        setReviewDecision(c.human_review?.officer_decision || 'approve');
        setReviewNotes(c.human_review?.officer_notes || '');
        if (!partialPayout && c.estimated_payout != null) {
          setPartialPayout(String(c.estimated_payout));
        }
        if (!settlementRef) {
          setSettlementRef(`STL-${c.claim_number}-01`);
        }
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (claimId) loadClaim();
  }, [claimId]);

  useEffect(() => {
    if (claimId && showHistory) {
      Promise.all([
        api.getClaimAudits(claimId).catch(() => ({ data: { audits: [] } })),
        api.getClaimHistory(claimId).catch(() => ({ data: { history: [] } })),
      ]).then(([a, h]) => {
        setAudits(a.data?.audits || []);
        setHistory(h.data?.history || []);
      });
    }
  }, [claimId, showHistory]);

  const handleRunAnalysis = async () => {
    setAnalyzing(true);
    try {
      await api.analyzeClaim(claimId);
      toast('✅ All 7 agents executed and calculation updated.', 'success');
      await loadClaim();
    } catch (e) {
      toast(e.message || 'Analysis failed', 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  const openEditModal = () => {
    if (!claim) return;
    if (['approved', 'rejected', 'settled'].includes(claim.status) && !claim.reopened) {
      toast('Finalized claims require a formal reopen before editing.', 'warning');
      setShowReopenModal(true);
      return;
    }
    setEditForm({
      customer_name: claim.customer_name || '',
      claim_category: claim.claim_category || '',
      incident_date: claim.incident_date || '',
      claimed_amount: claim.claimed_amount ?? '',
      other_reimbursements: claim.other_reimbursements ?? 0,
      airline_refund_status: claim.airline_refund_status || 'none',
      description: claim.description || '',
    });
    setShowEditModal(true);
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    setSavingEdit(true);
    try {
      await api.updateClaim(claimId, {
        ...editForm,
        claimed_amount: Number(editForm.claimed_amount),
        other_reimbursements: Number(editForm.other_reimbursements || 0),
      });
      toast('✅ Claim updated. Click "Analyze Claim" to recalculate payout cleanly.', 'success');
      setShowEditModal(false);
      await loadClaim();
    } catch (e) {
      toast(e.message || 'Update failed', 'error');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleUploadAdditionalFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (files.length === 0) return;
    setUploadingDocs(true);
    try {
      const fd = new FormData();
      files.forEach(f => {
        fd.append('documents', f);
        fd.append('doc_types', 'Supporting Document');
      });
      await api.uploadClaimDocuments(claimId, fd);
      toast(`📎 Uploaded ${files.length} document(s). Re-run Analyze Claim to refresh.`, 'success');
      await loadClaim();
    } catch (e) {
      toast(e.message || 'Upload failed', 'error');
    } finally {
      setUploadingDocs(false);
    }
  };

  const handleDeleteDocument = async (docId, name) => {
    try {
      await api.deleteClaimDocument(claimId, docId);
      toast(`Removed "${name}".`, 'info');
      await loadClaim();
    } catch (e) {
      toast(e.message || 'Delete failed', 'error');
    }
  };

  const handleSubmitReview = async (e) => {
    e.preventDefault();
    setSubmittingReview(true);
    try {
      const payload = {
        decision: reviewDecision,
        notes: reviewNotes,
        officer_name: 'Local Demo Operator',
      };
      if (reviewDecision === 'partial_approve') {
        const val = Number(partialPayout);
        if (!val || val <= 0) {
          toast('Enter a positive approved payout amount for partial approval.', 'error');
          setSubmittingReview(false);
          return;
        }
        payload.approved_payout = val;
      }
      await api.submitReview(claimId, payload);
      toast(`✅ Demonstration decision recorded.`, 'success');
      await loadClaim();
    } catch (e) {
      toast(e.message || 'Review failed', 'error');
    } finally {
      setSubmittingReview(false);
    }
  };

  const handleSettleClaim = async (e) => {
    e.preventDefault();
    if (!settlementRef.trim()) {
      toast('Enter a settlement reference.', 'warning');
      return;
    }
    setSettling(true);
    try {
      const res = await api.settleClaim(claimId, {
        settlement_reference: settlementRef.trim(),
        approved_by: 'Local Demo Operator',
        notes: settlementNotes,
      });
      toast(`✅ Settled ${formatCurrency(res.data?.settled_amount)} · Balance after: ${formatCurrency(res.data?.remaining_limit_after)}`, 'success');
      await loadClaim();
    } catch (e) {
      toast(e.message || 'Settlement failed', 'error');
    } finally {
      setSettling(false);
    }
  };

  const handleReopenClaim = async (e) => {
    e.preventDefault();
    if (!reopenReason.trim() || reopenReason.trim().length < 5) {
      toast('Provide a reason for reopening (at least 5 characters).', 'warning');
      return;
    }
    setReopening(true);
    try {
      await api.reopenClaim(claimId, reopenReason.trim());
      toast('🔄 Claim reopened for re-analysis.', 'success');
      setShowReopenModal(false);
      setReopenReason('');
      await loadClaim();
    } catch (e) {
      toast(e.message || 'Reopen failed', 'error');
    } finally {
      setReopening(false);
    }
  };

  const handleReverseSettlement = async (ref) => {
    if (!reversalReason.trim() || reversalReason.trim().length < 5) {
      toast('Provide a reversal reason (at least 5 characters).', 'warning');
      return;
    }
    try {
      const res = await api.reverseSettlement(claimId, {
        settlement_reference: ref,
        reason: reversalReason.trim(),
      });
      toast(`↩️ Reversed settlement · Balance restored to ${formatCurrency(res.data?.remaining_limit_after)}`, 'success');
      setReversalReason('');
      await loadClaim();
    } catch (e) {
      toast(e.message || 'Reversal failed', 'error');
    }
  };

  if (loading) return <Spinner label="Loading claim result..." />;

  if (error || !claim) {
    return (
      <div className="loading-overlay">
        <div style={{ fontSize: 44 }}>⚠️</div>
        <div style={{ fontWeight: 600 }}>{error || 'Claim not found'}</div>
        <button className="btn btn-primary btn-sm" onClick={() => onNavigate('claims')}>← All Claims</button>
      </div>
    );
  }

  const out = claim.analysis_output || {};
  const clsResult = out.classification_result || {};
  const docResult = out.document_result || {};
  const policyResult = out.policy_result || {};
  const domainResult = out.domain_result || {};
  const billingResult = claim.payout_breakdown || out.billing_result || {};
  const anomalyResult = out.anomaly_result || {};
  const assessmentResult = out.assessment_result || {};

  const isFinalized = ['approved', 'rejected', 'settled'].includes(claim.status) && !claim.reopened;
  const canApprove = !claim.is_outdated && claim.analysis_complete !== false && ['COVERED', 'PARTIALLY COVERED'].includes(claim.coverage_outcome);
  const payableAmount = claim.is_outdated ? 0 : (claim.approved_payout ?? billingResult.estimated_payout ?? claim.estimated_payout ?? 0);
  const unreimbursedAmount = claim.is_outdated
    ? null
    : (billingResult.claimant_responsibility ?? Math.max(0, Number(claim.claimed_amount || 0) - Number(payableAmount || 0)));

  const missingInfoItems = [
    ...(docResult.missing_documents || []).map(d => `Missing document: ${d}`),
    ...(docResult.checklist || [])
      .filter(it => it.status !== 'content_recognized' && it.status !== 'verified_by_officer')
      .map(it => `${it.name} (${it.status})`),
    ...(domainResult.missing_fields || []).map(f => `Missing detail: ${f}`),
  ];

  const agentPayloads = {
    classification: clsResult,
    document: docResult,
    policy: policyResult,
    domain: domainResult,
    billing: billingResult,
    anomaly: anomalyResult,
    assessment: assessmentResult,
  };

  return (
    <div>
      {/* Header */}
      <div className="top-header">
        <div className="page-title-area">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <h2 style={{ fontFamily: 'JetBrains Mono' }}>{claim.claim_number}</h2>
            <InsuranceBadge type={claim.insurance_type} />
            <StatusBadge status={claim.status} />
            {claim.is_outdated && <span className="badge badge-warning">OUTDATED — RE-ANALYZE</span>}
          </div>
          <p>
            Customer: <strong>{claim.customer_name}</strong> · Category: <strong>{clsResult.predicted_category || claim.claim_category}</strong> · Policy:{' '}
            <code>{claim.policy_number || 'None'}</code> · Incident: {formatDate(claim.incident_date)}
          </p>
        </div>

        <div className="header-actions">
          <button className="btn btn-secondary btn-sm" onClick={() => onNavigate('claims')}>← All Claims</button>
          {!isFinalized && (
            <>
              <button className="btn btn-secondary btn-sm" onClick={openEditModal}>✏️ Edit Claim</button>
              <button className="btn btn-primary btn-sm" onClick={handleRunAnalysis} disabled={analyzing}>
                {analyzing ? '⏳ Running 7 Agents...' : '⚡ Analyze Claim'}
              </button>
            </>
          )}
        </div>
      </div>

      <div className="page-container" style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
        {/* 1. Prominent Outcome & Recommended Decision Banner */}
        <div className="card" style={{ padding: '18px 22px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 14 }}>
          <div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 700 }}>
              Recommended Decision
            </div>
            <div style={{ fontSize: 19, fontWeight: 800, marginTop: 4 }}>
              {claim.is_outdated
                ? 'Claim modified — run Analyze Claim to update decision'
                : assessmentResult.decision_label || 'Awaiting 7-agent analysis'}
            </div>
            {!claim.is_outdated && assessmentResult.recommended_action && (
              <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 4 }}>
                {assessmentResult.recommended_action}
              </div>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <CoverageBadge outcome={policyResult.coverage_outcome || claim.coverage_outcome} />
            <RiskBadge level={anomalyResult.risk_level || claim.risk_level} />
          </div>
        </div>

        {/* 2. Core Summary Strip */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 14 }}>
          <div className="card" style={{ padding: 15 }}>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Predicted Type / Category</div>
            <div style={{ fontSize: 15, fontWeight: 700, marginTop: 4 }}>
              {clsResult.predicted_insurance_type || claim.insurance_type} · {clsResult.predicted_category || claim.claim_category}
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{clsResult.agreement_status || 'Local ML'}</div>
          </div>

          <div className="card" style={{ padding: 15 }}>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Extracted / Claimed Bill</div>
            <div style={{ fontSize: 21, fontWeight: 800, marginTop: 4 }}>{formatCurrency(claim.claimed_amount)}</div>
            {claim.total_documented_expenses > 0 && (
              <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                Documented: {formatCurrency(claim.total_documented_expenses)}
              </div>
            )}
          </div>

          <div className="card" style={{ padding: 15 }}>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
              {claim.approved_payout != null ? 'Approved Payable Amount' : 'Estimated Payable Amount'}
            </div>
            <div style={{ fontSize: 22, fontWeight: 800, color: claim.is_outdated ? 'var(--warning)' : 'var(--success)', marginTop: 4 }}>
              {claim.is_outdated ? 'Stale — Re-analyze' : formatCurrency(payableAmount)}
            </div>
          </div>

          <div className="card" style={{ padding: 15 }}>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Unreimbursed Amount</div>
            <div style={{ fontSize: 21, fontWeight: 700, marginTop: 4 }}>
              {unreimbursedAmount == null ? '—' : formatCurrency(unreimbursedAmount)}
            </div>
          </div>

          <div className="card" style={{ padding: 15 }}>
            <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Policy Remaining Balance</div>
            <div style={{ fontSize: 21, fontWeight: 700, marginTop: 4 }}>
              {formatCurrency(claim.policy_record?.remaining_limit ?? policyResult.remaining_limit ?? 0)}
            </div>
          </div>
        </div>

        {/* 3. Simple Mathematical Breakdown + Missing Information */}
        <div style={{ display: 'grid', gridTemplateColumns: '1.15fr 0.85fr', gap: 18 }}>
          <div className="card">
            <div className="card-header">
              <div className="card-title">💰 Payout Calculation Breakdown</div>
              {billingResult.ledger?.length > 0 && !claim.is_outdated && (
                <button type="button" className="btn btn-secondary btn-xs" onClick={() => setShowLedger(v => !v)}>
                  {showLedger ? 'Hide Formula Steps' : 'Show Full Ledger'}
                </button>
              )}
            </div>

            {claim.is_outdated ? (
              <div className="alert warning" style={{ padding: 12, fontSize: 13 }}>
                Claim details changed after the previous analysis. Click <strong>Analyze Claim</strong> above so stale payouts are never shown.
              </div>
            ) : (
              <>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8, fontSize: 13, marginBottom: 12 }}>
                  <div className="flex justify-between">
                    <span className="text-muted">Claimed / Documented Amount</span>
                    <strong>{formatCurrency(claim.claimed_amount)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted">Policy Deductible</span>
                    <strong>− {formatCurrency(claim.policy_record?.deductible ?? policyResult.deductible ?? 0)}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted">Co-Payment</span>
                    <strong>{claim.policy_record?.co_pay_percent ?? policyResult.co_pay_percent ?? 0}%</strong>
                  </div>
                  <div className="flex justify-between" style={{ paddingTop: 8, borderTop: '1px solid var(--border-light)', fontSize: 15 }}>
                    <strong>Estimated Payable Benefit</strong>
                    <strong style={{ color: 'var(--success)' }}>{formatCurrency(billingResult.estimated_payout ?? claim.estimated_payout)}</strong>
                  </div>
                </div>

                {policyResult.explanation && (
                  <div style={{ padding: 10, background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)', fontSize: 12, color: 'var(--text-secondary)' }}>
                    <strong>Policy Rule ({policyResult.rule_clause_used || 'Standard'}):</strong> {policyResult.explanation}
                  </div>
                )}

                {showLedger && billingResult.ledger?.length > 0 && (
                  <table className="claims-table" style={{ fontSize: 12, marginTop: 12 }}>
                    <thead>
                      <tr>
                        <th>Step</th>
                        <th>Item</th>
                        <th>Formula</th>
                        <th>Amount</th>
                        <th>Running</th>
                      </tr>
                    </thead>
                    <tbody>
                      {billingResult.ledger.map(row => (
                        <tr key={row.step}>
                          <td>{row.step}</td>
                          <td><strong>{row.item}</strong></td>
                          <td style={{ fontFamily: 'JetBrains Mono', fontSize: 11 }}>{row.formula}</td>
                          <td style={{ fontFamily: 'JetBrains Mono' }}>{formatCurrency(row.amount)}</td>
                          <td style={{ fontFamily: 'JetBrains Mono' }}>{row.running_total != null ? formatCurrency(row.running_total) : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </>
            )}
          </div>

          <div className="card">
            <div className="card-header">
              <div className="card-title">📌 Missing Information & Key Reasons</div>
            </div>
            {missingInfoItems.length > 0 ? (
              <div className="alert warning" style={{ padding: 10, fontSize: 12, marginBottom: 12 }}>
                <strong>Missing / Needs Attention:</strong>
                <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
                  {missingInfoItems.map((m, i) => <li key={i}>{m}</li>)}
                </ul>
              </div>
            ) : (
              <div style={{ fontSize: 12, color: 'var(--success)', marginBottom: 10 }}>
                ✅ All required supporting details are present.
              </div>
            )}

            {(assessmentResult.reasons || []).length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 5, fontSize: 12 }}>
                {assessmentResult.reasons.map((r, i) => (
                  <div key={i} style={{ padding: '6px 10px', background: 'var(--bg-elevated)', borderRadius: 6 }}>{r}</div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* 4. Documents Section */}
        <div className="card">
          <div className="card-header flex justify-between items-center">
            <div className="card-title">📎 Supporting Documents ({claim.documents?.length || 0})</div>
            {!isFinalized && (
              <div>
                <input
                  ref={additionalFileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,.jpg,.jpeg,.png,.gif,.webp"
                  style={{ display: 'none' }}
                  onChange={e => { handleUploadAdditionalFiles(e.target.files); e.target.value = ''; }}
                />
                <button className="btn btn-secondary btn-sm" onClick={() => additionalFileInputRef.current?.click()} disabled={uploadingDocs}>
                  {uploadingDocs ? 'Uploading...' : '+ Upload Document'}
                </button>
              </div>
            )}
          </div>

          {(claim.documents || []).length === 0 ? (
            <p className="text-muted" style={{ fontSize: 13 }}>No supporting documents uploaded yet.</p>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 10 }}>
              {claim.documents.map(doc => (
                <div key={doc.id} style={{ padding: 10, background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <div style={{ overflow: 'hidden' }}>
                    <div style={{ fontSize: 13, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>📄 {doc.original_filename}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                      {doc.doc_type || 'Supporting Document'} · {formatFileSize(doc.file_size)} · {doc.validation_status}
                    </div>
                  </div>
                  {!isFinalized && (
                    <button type="button" className="btn btn-ghost btn-xs" style={{ color: 'var(--danger)' }} onClick={() => handleDeleteDocument(doc.id, doc.original_filename)}>✕</button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* 5. Local Demonstration Operator Actions */}
        <div className="card">
          <div className="card-header">
            <div className="card-title">🏛️ Local Demonstration Decision & Settlement Actions</div>
            <StatusBadge status={claim.status} />
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 12 }}>
            Simulated local demonstration actions (simulates an insurance officer's decision; not real insurance company authorization). Backend freshness, coverage, and balance safeguards remain strictly enforced.
          </div>

          {claim.human_review && (
            <div style={{ padding: 10, background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)', marginBottom: 12, fontSize: 12 }}>
              <strong>Recorded Decision:</strong> {claim.human_review.officer_decision?.toUpperCase()}
              {claim.approved_payout != null && ` · Approved Payout: ${formatCurrency(claim.approved_payout)}`}
              {claim.human_review.officer_notes && <div style={{ color: 'var(--text-secondary)', marginTop: 2 }}>{claim.human_review.officer_notes}</div>}
            </div>
          )}

          {isFinalized ? (
            <div>
              {claim.status === 'approved' && claim.settlement_status !== 'settled' && (
                <form onSubmit={handleSettleClaim} style={{ marginBottom: 12, padding: 12, border: '1px solid var(--success-border)', borderRadius: 'var(--radius-sm)' }}>
                  <div style={{ fontSize: 13, fontWeight: 700, color: 'var(--success)', marginBottom: 8 }}>
                    💸 Record Atomic Settlement ({formatCurrency(claim.approved_payout ?? claim.estimated_payout)})
                  </div>
                  <div className="form-grid" style={{ marginBottom: 10 }}>
                    <div className="form-group">
                      <label className="form-label">Settlement Reference *</label>
                      <input className="form-input" value={settlementRef} onChange={e => setSettlementRef(e.target.value)} required />
                    </div>
                    <div className="form-group">
                      <label className="form-label">Notes</label>
                      <input className="form-input" value={settlementNotes} onChange={e => setSettlementNotes(e.target.value)} placeholder="Optional settlement note" />
                    </div>
                  </div>
                  <button type="submit" className="btn btn-primary btn-sm" disabled={settling}>
                    {settling ? 'Recording...' : 'Record Settlement'}
                  </button>
                </form>
              )}

              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowReopenModal(true)}>
                🔄 Reopen Claim
              </button>
            </div>
          ) : (
            <form onSubmit={handleSubmitReview}>
              {!canApprove && (
                <div className="alert warning" style={{ padding: 8, fontSize: 12, marginBottom: 10 }}>
                  ⚠️ Approve disabled: claim must have fresh, complete analysis and valid policy coverage ({claim.coverage_outcome}).
                </div>
              )}
              <div className="form-grid" style={{ marginBottom: 10 }}>
                <div className="form-group">
                  <label className="form-label">Demonstration Action</label>
                  <select className="form-select" value={reviewDecision} onChange={e => setReviewDecision(e.target.value)}>
                    <option value="approve" disabled={!canApprove}>✅ Approve ({formatCurrency(billingResult.estimated_payout ?? claim.estimated_payout)})</option>
                    <option value="partial_approve" disabled={!canApprove}>⚖️ Partially Approve Custom Amount</option>
                    <option value="reject">❌ Reject</option>
                    <option value="request_more_info">ℹ️ Request More Information</option>
                    <option value="escalate">📤 Escalate</option>
                  </select>
                </div>

                {reviewDecision === 'partial_approve' && (
                  <div className="form-group">
                    <label className="form-label">Partial Approved Amount (₹) *</label>
                    <input type="number" min="1" step="0.01" className="form-input" value={partialPayout} onChange={e => setPartialPayout(e.target.value)} required />
                  </div>
                )}

                <div className="form-group full-width">
                  <label className="form-label">Decision Notes</label>
                  <textarea className="form-textarea" rows={2} value={reviewNotes} onChange={e => setReviewNotes(e.target.value)} />
                </div>
              </div>
              <button type="submit" className="btn btn-primary btn-sm" disabled={submittingReview}>
                {submittingReview ? 'Saving...' : '💾 Save Demonstration Decision'}
              </button>
            </form>
          )}

          {(claim.settlements || []).length > 0 && (
            <div style={{ marginTop: 12, paddingTop: 10, borderTop: '1px solid var(--border-light)' }}>
              {claim.settlements.map(s => (
                <div key={s.id} style={{ padding: 8, background: 'var(--bg-elevated)', borderRadius: 6, fontSize: 12, marginBottom: 6 }}>
                  <strong>{s.settlement_reference}</strong> · {formatCurrency(s.settled_amount)} · {s.status.toUpperCase()} ({formatDateTime(s.settled_at)})
                  {s.status === 'settled' && claim.reopened && (
                    <div style={{ marginTop: 6, display: 'flex', gap: 6 }}>
                      <input className="form-input" style={{ fontSize: 11, padding: 5 }} placeholder="Reversal reason..." value={reversalReason} onChange={e => setReversalReason(e.target.value)} />
                      <button type="button" className="btn btn-danger btn-xs" onClick={() => handleReverseSettlement(s.settlement_reference)}>Reverse</button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* 6. Expandable Technical Details: 7-Agent Outputs, Risk Indicators & Audit History */}
        <div className="card" style={{ padding: '14px 20px' }}>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between' }}>
            <div style={{ fontSize: 14, fontWeight: 700 }}>Technical Details & Audit Logs</div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button type="button" className="btn btn-secondary btn-xs" onClick={() => setShowAgents(v => !v)}>
                {showAgents ? 'Hide 7-Agent Details' : 'Expand 7-Agent & Risk Details'}
              </button>
              <button type="button" className="btn btn-secondary btn-xs" onClick={() => setShowHistory(v => !v)}>
                {showHistory ? 'Hide Audit History' : 'Expand Audit History'}
              </button>
              <button type="button" className="btn btn-ghost btn-xs" onClick={() => onNavigate('agents', claim.id)}>
                Open in Multi-Agent System →
              </button>
            </div>
          </div>

          {showAgents && (
            <div style={{ marginTop: 14, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 10 }}>
              {Object.entries(AGENT_LABELS).map(([key, label]) => (
                <div key={key} style={{ padding: 10, background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)', fontSize: 11 }}>
                  <div style={{ fontWeight: 700, marginBottom: 4 }}>{label}</div>
                  <pre style={{ margin: 0, whiteSpace: 'pre-wrap', wordBreak: 'break-word', color: 'var(--text-secondary)', maxHeight: 160, overflowY: 'auto' }}>
                    {JSON.stringify(agentPayloads[key] || {}, null, 2)}
                  </pre>
                </div>
              ))}
            </div>
          )}

          {showHistory && (
            <div style={{ marginTop: 14, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
              <div>
                <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 6 }}>Edit & Decision Audit Trail ({audits.length})</div>
                {audits.length === 0 ? (
                  <div className="text-muted" style={{ fontSize: 12 }}>No audit entries recorded yet.</div>
                ) : (
                  audits.map(a => (
                    <div key={a.id} style={{ padding: 8, background: 'var(--bg-elevated)', borderRadius: 6, fontSize: 11, marginBottom: 6 }}>
                      <strong>{a.event_type}</strong> · {formatDateTime(a.created_at)}
                      <div style={{ color: 'var(--text-secondary)' }}>{a.summary}</div>
                    </div>
                  ))
                )}
              </div>
              <div>
                <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 6 }}>Analysis History ({history.length})</div>
                {history.length === 0 ? (
                  <div className="text-muted" style={{ fontSize: 12 }}>No previous analysis snapshots.</div>
                ) : (
                  history.map(h => (
                    <div key={h.id} style={{ padding: 8, background: 'var(--bg-elevated)', borderRadius: 6, fontSize: 11, marginBottom: 6 }}>
                      <strong>Run #{h.id}</strong> ({h.is_stale ? 'Superseded' : 'Latest'}) · Payout: {formatCurrency(h.payout_breakdown?.estimated_payout ?? 0)}
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Edit Modal */}
      {showEditModal && (
        <div className="modal-backdrop" onClick={() => setShowEditModal(false)}>
          <div className="modal-content" style={{ maxWidth: 580, width: '92%' }} onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h3>✏️ Edit Claim Information</h3>
              <button className="modal-close" onClick={() => setShowEditModal(false)}>✕</button>
            </div>
            <form onSubmit={handleSaveEdit}>
              <div className="form-grid">
                <div className="form-group">
                  <label className="form-label">Customer Name *</label>
                  <input className="form-input" value={editForm.customer_name} onChange={e => setEditForm(p => ({ ...p, customer_name: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Claimed Amount (₹) *</label>
                  <input type="number" step="0.01" className="form-input" value={editForm.claimed_amount} onChange={e => setEditForm(p => ({ ...p, claimed_amount: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Incident Date *</label>
                  <input type="date" className="form-input" value={editForm.incident_date} onChange={e => setEditForm(p => ({ ...p, incident_date: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Category</label>
                  <select className="form-select" value={editForm.claim_category} onChange={e => setEditForm(p => ({ ...p, claim_category: e.target.value }))}>
                    {(CANONICAL_CATEGORIES[claim.insurance_type] || CANONICAL_CATEGORIES.Health).map(cat => (
                      <option key={cat} value={cat}>{cat}</option>
                    ))}
                  </select>
                </div>
                <div className="form-group full-width">
                  <label className="form-label">Description *</label>
                  <textarea className="form-textarea" rows={3} value={editForm.description} onChange={e => setEditForm(p => ({ ...p, description: e.target.value }))} required />
                </div>
              </div>
              <div className="modal-footer flex justify-end gap-2" style={{ marginTop: 14 }}>
                <button type="button" className="btn btn-ghost" onClick={() => setShowEditModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={savingEdit}>{savingEdit ? 'Saving...' : 'Save Changes'}</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Reopen Modal */}
      {showReopenModal && (
        <div className="modal-backdrop" onClick={() => setShowReopenModal(false)}>
          <div className="modal-content" style={{ maxWidth: 460, width: '92%' }} onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h3>🔄 Reopen Claim</h3>
              <button className="modal-close" onClick={() => setShowReopenModal(false)}>✕</button>
            </div>
            <form onSubmit={handleReopenClaim}>
              <div className="form-group">
                <label className="form-label">Reason for Reopening *</label>
                <textarea className="form-textarea" rows={3} value={reopenReason} onChange={e => setReopenReason(e.target.value)} required />
              </div>
              <div className="modal-footer flex justify-end gap-2" style={{ marginTop: 14 }}>
                <button type="button" className="btn btn-ghost" onClick={() => setShowReopenModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={reopening}>{reopening ? 'Reopening...' : 'Confirm Reopen'}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
