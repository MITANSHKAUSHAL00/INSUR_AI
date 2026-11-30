import { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { formatCurrency, formatDate, formatFileSize } from '../utils/helpers';
import { toast } from './ui/UIComponents';

const CATEGORIES = {
  Health: ['Hospitalization', 'Surgery', 'Outpatient', 'Dental', 'Vision', 'Prescription'],
  Motor: ['Accident', 'Theft', 'Windscreen Damage', 'Natural Disaster', 'Third-party Liability'],
  Travel: ['Trip Cancellation', 'Baggage Loss', 'Medical Emergency', 'Flight Delay', 'Passport Loss'],
  Property: ['Fire Damage', 'Flood Damage', 'Theft', 'Structural Damage', 'Natural Disaster'],
};

const DOC_TYPES_BY_LINE = {
  Health: ['Hospital Bill / Invoice', 'Discharge Summary', 'Prescription', 'Diagnostic Lab Report', 'Payment Receipt'],
  Motor: ['Repair Estimate / Invoice', 'Driving Licence', 'Vehicle RC', 'Accident Photo', 'Police FIR'],
  Travel: ['Booking Itinerary / Ticket', 'Cancellation Notice', 'Refund Statement', 'Baggage Loss PIR', 'Medical Bill'],
  Property: ['Contractor Repair Estimate', 'Damage Photograph', 'Fire / Police Report', 'Property Valuation', 'Purchase Invoice'],
};

export function NewClaimForm({ initialPolicyNumber = '', onNavigate, onSubmitted }) {
  const [policies, setPolicies] = useState([]);
  const [loadingPolicies, setLoadingPolicies] = useState(true);

  // Core minimal initial form fields
  const [customerName, setCustomerName] = useState('');
  const [insuranceType, setInsuranceType] = useState('Health');
  const [policyNumber, setPolicyNumber] = useState(initialPolicyNumber || '');
  const [incidentDate, setIncidentDate] = useState('2026-06-15');
  const [description, setDescription] = useState('');
  const [files, setFiles] = useState([]); // [{file, docType}]
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef(null);

  // Document extraction & confirmation state
  const [extracting, setExtracting] = useState(false);
  const [extractionRes, setExtractionRes] = useState(null);
  const [originalExtracted, setOriginalExtracted] = useState({});
  const [claimedAmount, setClaimedAmount] = useState('');
  const [claimCategory, setClaimCategory] = useState('Hospitalization');
  const [airlineRefundStatus, setAirlineRefundStatus] = useState('none');
  const [claimDetails, setClaimDetails] = useState({});
  const [showMissingFields, setShowMissingFields] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setLoadingPolicies(true);
    api.getPolicies()
      .then(res => {
        const list = res.data?.policies || [];
        setPolicies(list);
        if (initialPolicyNumber) {
          const match = list.find(p => p.policy_number === initialPolicyNumber);
          if (match) {
            setPolicyNumber(match.policy_number);
            setInsuranceType(match.insurance_type);
            setClaimCategory((CATEGORIES[match.insurance_type] || CATEGORIES.Health)[0]);
            return;
          }
        }
        const firstHealth = list.find(p => p.insurance_type === 'Health' && p.status === 'active') || list[0];
        if (firstHealth) {
          setPolicyNumber(firstHealth.policy_number);
          setInsuranceType(firstHealth.insurance_type);
        }
      })
      .catch(e => toast(`Failed to load policies: ${e.message}`, 'error'))
      .finally(() => setLoadingPolicies(false));
  }, [initialPolicyNumber]);

  const handleInsuranceTypeChange = (nextType) => {
    setInsuranceType(nextType);
    const cats = CATEGORIES[nextType] || CATEGORIES.Health;
    setClaimCategory(cats[0]);
    const matching = policies.find(p => p.insurance_type === nextType && p.status === 'active')
      || policies.find(p => p.insurance_type === nextType);
    if (matching) {
      setPolicyNumber(matching.policy_number);
    }
    setExtractionRes(null);
  };

  const selectedPolicy = policies.find(p => p.policy_number === policyNumber) || null;
  const docTypeOptions = DOC_TYPES_BY_LINE[insuranceType] || DOC_TYPES_BY_LINE.Health;

  const isExpired = selectedPolicy?.expiry_date && new Date(selectedPolicy.expiry_date) < new Date();
  const isWaiting = selectedPolicy && selectedPolicy.waiting_period_days > 0 && selectedPolicy.effective_date && (() => {
    const start = new Date(selectedPolicy.effective_date);
    const waitEnd = new Date(start.getTime() + selectedPolicy.waiting_period_days * 86400000);
    return new Date(incidentDate || Date.now()) < waitEnd;
  })();

  const handleAddFiles = (fileList) => {
    const allowed = ['pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp'];
    const added = [];
    for (const f of Array.from(fileList || [])) {
      const ext = f.name.split('.').pop().toLowerCase();
      if (!allowed.includes(ext)) {
        toast(`Unsupported file "${f.name}". Allowed: PDF, JPG, PNG, GIF, WEBP.`, 'error');
        continue;
      }
      if (f.size > 16 * 1024 * 1024) {
        toast(`"${f.name}" exceeds 16 MB limit.`, 'error');
        continue;
      }
      added.push({ file: f, docType: docTypeOptions[0] });
    }
    if (added.length > 0) {
      setFiles(prev => [...prev, ...added]);
      setExtractionRes(null);
    }
  };

  const handleExtractDocuments = async () => {
    if (files.length === 0) {
      toast('Upload at least one bill, repair estimate, or receipt first.', 'warning');
      return;
    }
    setExtracting(true);
    try {
      const fd = new FormData();
      fd.append('policy_number', policyNumber);
      fd.append('insurance_type', insuranceType);
      fd.append('description', description.trim());
      files.forEach(item => {
        fd.append('documents', item.file);
        fd.append('doc_types', item.docType);
      });

      const res = await api.extractDocuments(fd);
      const data = res.data || {};
      const rec = data.reconciliation || {};
      const extFields = rec.extracted_fields || {};
      const mlPred = data.ml_classification || {};

      const suggestedAmt = rec.suggested_claimed_amount > 0 ? String(rec.suggested_claimed_amount) : '';
      const validCats = CATEGORIES[insuranceType] || CATEGORIES.Health;
      const mlCat = validCats.includes(mlPred.predicted_category) ? mlPred.predicted_category : validCats[0];
      const extractedDate = extFields.incident_date || extFields.admission_date || incidentDate;

      if (!customerName.trim() && extFields.customer_name) {
        setCustomerName(extFields.customer_name);
      }
      if (extFields.incident_date || extFields.admission_date) {
        setIncidentDate(extractedDate);
      }
      setClaimedAmount(suggestedAmt);
      setClaimCategory(mlCat);
      setClaimDetails(rec.claim_details || {});
      setAirlineRefundStatus((rec.refund_amount_extracted || 0) > 0 ? 'confirmed' : 'none');

      setOriginalExtracted({
        customer_name: extFields.customer_name || customerName.trim(),
        incident_date: extractedDate,
        claimed_amount: suggestedAmt,
        claim_category: mlCat,
      });

      // Only open missing-info fields automatically if amount couldn't be extracted or conflicts exist
      if (!suggestedAmt || (rec.conflicts?.length || 0) > 0) {
        setShowMissingFields(true);
      }

      setExtractionRes(data);
      toast(
        suggestedAmt
          ? `Document read cleanly — extracted ₹${Number(suggestedAmt).toLocaleString('en-IN')}. Confirm and submit.`
          : 'Document could not yield an invoice total automatically. Please enter/confirm the claimed amount.',
        suggestedAmt ? 'success' : 'warning'
      );
    } catch (e) {
      toast(`Extraction failed: ${e.message}`, 'error');
    } finally {
      setExtracting(false);
    }
  };

  const updateDetailField = (key, value) => {
    setClaimDetails(prev => ({
      ...prev,
      [key]: value === '' ? undefined : (isNaN(Number(value)) ? value : Number(value)),
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!customerName.trim() || customerName.trim().length < 2) {
      toast('Enter customer name (at least 2 characters).', 'error');
      return;
    }
    if (!incidentDate) {
      toast('Select an incident date.', 'error');
      return;
    }
    if (!description.trim() || description.trim().length < 10) {
      toast('Enter a short incident description (at least 10 characters).', 'error');
      return;
    }

    // If documents were uploaded but not yet extracted, run extraction first so we never rely on filenames
    if (files.length > 0 && !extractionRes) {
      await handleExtractDocuments();
      toast('Review the extracted details above, then click Submit & Analyze Claim.', 'info');
      return;
    }

    const amt = Number(claimedAmount);
    if (!amt || amt <= 0) {
      setShowMissingFields(true);
      toast('Claimed amount could not be auto-extracted (or no bill was attached). Enter the claimed amount below to continue.', 'warning');
      return;
    }

    const corrections = {};
    if (extractionRes) {
      const currMap = {
        customer_name: customerName.trim(),
        incident_date: incidentDate,
        claimed_amount: String(amt),
        claim_category: claimCategory,
      };
      for (const [k, currVal] of Object.entries(currMap)) {
        const origVal = String(originalExtracted[k] ?? '').trim();
        if (origVal !== currVal) {
          corrections[k] = { original: origVal || null, corrected: currVal };
        }
      }
    }

    setSubmitting(true);
    try {
      let res;
      if (files.length > 0) {
        const fd = new FormData();
        fd.append('customer_name', customerName.trim());
        fd.append('insurance_type', insuranceType);
        fd.append('policy_number', policyNumber);
        fd.append('claim_category', claimCategory);
        fd.append('incident_date', incidentDate);
        fd.append('claimed_amount', String(amt));
        fd.append('description', description.trim());
        fd.append('airline_refund_status', airlineRefundStatus);
        fd.append('other_reimbursements', String(claimDetails?.refunds_received || 0));
        fd.append('claim_details', JSON.stringify(claimDetails || {}));
        fd.append('extracted_data', JSON.stringify(extractionRes?.reconciliation || {}));
        fd.append('customer_corrections', JSON.stringify(corrections));
        fd.append('extraction_confirmed', extractionRes ? 'true' : 'false');
        fd.append('auto_analyze', 'true');
        files.forEach(item => {
          fd.append('documents', item.file);
          fd.append('doc_types', item.docType);
        });
        res = await api.createClaim(fd, true);
      } else {
        const payload = {
          customer_name: customerName.trim(),
          insurance_type: insuranceType,
          policy_number: policyNumber,
          claim_category: claimCategory,
          incident_date: incidentDate,
          claimed_amount: amt,
          description: description.trim(),
          airline_refund_status: airlineRefundStatus,
          other_reimbursements: claimDetails?.refunds_received || 0,
          claim_details: claimDetails || {},
          extracted_data: extractionRes?.reconciliation || {},
          customer_corrections: corrections,
          extraction_confirmed: Boolean(extractionRes),
          auto_analyze: true,
        };
        res = await api.createClaim(payload, false);
      }

      const claimId = res.data?.claim_id;
      toast(`✅ Claim ${res.data?.claim_number} submitted & analyzed across all 7 agents!`, 'success');
      if (onSubmitted) onSubmitted();
      onNavigate('claim-detail', claimId);
    } catch (err) {
      toast(err.message || 'Claim submission failed', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const rec = extractionRes?.reconciliation || {};
  const docsRead = extractionRes?.documents || [];
  const mlPred = extractionRes?.ml_classification || {};
  const ocrInfo = extractionRes?.ocr_status || {};
  const needsManualConfirm = docsRead.some(d => !d.file_valid || (d.is_scanned && d.ocr_status !== 'ocr_extracted'));

  return (
    <div>
      <div className="top-header">
        <div className="page-title-area">
          <h2>New Claim</h2>
          <p>Submit an insurance claim — policy terms and documented expenses are retrieved automatically</p>
        </div>
        <div className="header-actions">
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => onNavigate('claims')}>
            ← All Claims
          </button>
        </div>
      </div>

      <div className="page-container">
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          {/* Essential Claim Inputs */}
          <div className="card">
            <div className="card-header">
              <div className="card-title">1. Claim & Policy Information</div>
            </div>

            <div className="form-grid">
              <div className="form-group">
                <label className="form-label">Customer Name *</label>
                <input
                  className="form-input"
                  value={customerName}
                  onChange={e => setCustomerName(e.target.value)}
                  placeholder="e.g. Ananya Deshmukh"
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label">Insurance Type *</label>
                <select className="form-select" value={insuranceType} onChange={e => handleInsuranceTypeChange(e.target.value)}>
                  <option value="Health">🏥 Health</option>
                  <option value="Motor">🚗 Motor</option>
                  <option value="Travel">✈️ Travel</option>
                  <option value="Property">🏠 Property</option>
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">Existing Demonstration Policy *</label>
                <select
                  className="form-select"
                  value={policyNumber}
                  onChange={e => {
                    const pn = e.target.value;
                    setPolicyNumber(pn);
                    const matched = policies.find(p => p.policy_number === pn);
                    if (matched && matched.insurance_type !== insuranceType) {
                      setInsuranceType(matched.insurance_type);
                      setClaimCategory((CATEGORIES[matched.insurance_type] || CATEGORIES.Health)[0]);
                    }
                  }}
                  disabled={loadingPolicies}
                >
                  {policies.map(p => (
                    <option key={p.policy_number} value={p.policy_number}>
                      {p.policy_number} — {p.insurance_type} ({p.policy_holder} · {formatCurrency(p.remaining_limit)} left)
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">Incident Date *</label>
                <input
                  type="date"
                  className="form-input"
                  value={incidentDate}
                  onChange={e => setIncidentDate(e.target.value)}
                  required
                />
              </div>

              <div className="form-group full-width">
                <label className="form-label">Short Incident Description *</label>
                <textarea
                  className="form-textarea"
                  rows={2}
                  value={description}
                  onChange={e => setDescription(e.target.value)}
                  placeholder="Describe what happened (our local ML model predicts category from this description)..."
                  required
                />
              </div>
            </div>

            {/* Auto-Retrieved Authoritative Policy Summary (Read-Only) */}
            {selectedPolicy && (
              <div style={{ marginTop: 14, padding: 14, background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)' }}>
                <div className="flex justify-between items-center" style={{ marginBottom: 8 }}>
                  <span style={{ fontSize: 12, fontWeight: 700 }}>
                    Retrieved Policy Terms ({selectedPolicy.policy_number}) — Read-Only
                  </span>
                  <span className={`badge ${isExpired ? 'badge-danger' : selectedPolicy.status === 'active' ? 'badge-low' : 'badge-warning'}`}>
                    {isExpired ? 'EXPIRED' : selectedPolicy.status.toUpperCase()}
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 10, fontSize: 12 }}>
                  <div><span className="text-muted">Validity:</span> {formatDate(selectedPolicy.effective_date)} → {formatDate(selectedPolicy.expiry_date)}</div>
                  <div><span className="text-muted">Remaining Limit:</span> <strong>{formatCurrency(selectedPolicy.remaining_limit)}</strong></div>
                  <div><span className="text-muted">Deductible:</span> <strong>{formatCurrency(selectedPolicy.deductible)}</strong></div>
                  <div><span className="text-muted">Co-Pay:</span> <strong>{selectedPolicy.co_pay_percent}%</strong></div>
                </div>
                {isExpired && (
                  <div style={{ fontSize: 11, color: 'var(--danger)', marginTop: 6 }}>
                    ⚠️ Policy expired on {formatDate(selectedPolicy.expiry_date)} — Policy Agent will flag outside active term.
                  </div>
                )}
                {isWaiting && (
                  <div style={{ fontSize: 11, color: 'var(--warning)', marginTop: 6 }}>
                    ℹ️ Incident date falls inside the policy's {selectedPolicy.waiting_period_days}-day waiting period.
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Supporting Document Upload & Auto Extraction */}
          <div className="card">
            <div className="card-header">
              <div className="card-title">2. Supporting Documents & Automatic Bill Reading</div>
              {files.length > 0 && (
                <button type="button" className="btn btn-primary btn-sm" onClick={handleExtractDocuments} disabled={extracting}>
                  {extracting ? 'Reading Documents...' : '🔍 Extract Document Details'}
                </button>
              )}
            </div>

            <div
              onDragOver={e => { e.preventDefault(); setDragOver(true); }}
              onDragLeave={() => setDragOver(false)}
              onDrop={e => { e.preventDefault(); setDragOver(false); handleAddFiles(e.dataTransfer.files); }}
              onClick={() => fileInputRef.current?.click()}
              style={{
                border: `2px dashed ${dragOver ? 'var(--primary)' : 'var(--border-color)'}`,
                borderRadius: 'var(--radius-md)',
                padding: '22px 18px',
                textAlign: 'center',
                cursor: 'pointer',
                background: dragOver ? 'rgba(99, 102, 241, 0.08)' : 'var(--bg-elevated)',
              }}
            >
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".pdf,.jpg,.jpeg,.png,.gif,.webp"
                style={{ display: 'none' }}
                onChange={e => handleAddFiles(e.target.files)}
              />
              <div style={{ fontSize: 28, marginBottom: 4 }}>📄</div>
              <div style={{ fontSize: 13, fontWeight: 700 }}>Upload hospital bills, repair invoices, travel receipts, or property estimates</div>
              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 3 }}>
                Reads PDF text via PyMuPDF and scanned images via Tesseract OCR (when installed on OS) · Click "Extract Document Details"
              </div>
            </div>

            {files.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 12 }}>
                {files.map((item, idx) => (
                  <div key={idx} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, padding: '8px 12px', background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)' }}>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 13, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        📎 {item.file.name}
                      </div>
                      <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{formatFileSize(item.file.size)}</div>
                    </div>
                    <select
                      className="form-select"
                      style={{ maxWidth: 210, padding: '5px 8px', fontSize: 12 }}
                      value={item.docType}
                      onChange={e => setFiles(prev => prev.map((it, i) => i === idx ? { ...it, docType: e.target.value } : it))}
                    >
                      {docTypeOptions.map(dt => <option key={dt} value={dt}>{dt}</option>)}
                      <option value="Supporting Document">Supporting Document</option>
                    </select>
                    <button type="button" className="btn btn-ghost btn-xs" style={{ color: 'var(--danger)' }} onClick={() => setFiles(prev => prev.filter((_, i) => i !== idx))}>✕</button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Extraction Confirmation / Missing Fields Section */}
          {(extractionRes || showMissingFields) && (
            <div className="card">
              <div className="card-header">
                <div className="card-title">3. Confirm Extracted Details</div>
                <button type="button" className="btn btn-secondary btn-xs" onClick={() => setShowMissingFields(v => !v)}>
                  {showMissingFields ? 'Hide Additional Fields' : 'Add Missing Details'}
                </button>
              </div>

              {needsManualConfirm && (
                <div className="alert warning" style={{ marginBottom: 12, padding: 10, fontSize: 12 }}>
                  ⚠️ <strong>Manual Confirmation Needed:</strong> A document was scanned/unreadable.{' '}
                  {ocrInfo.installation_instructions || 'Please confirm the claimed amount manually below.'}
                </div>
              )}

              {(rec.conflicts?.length > 0 || rec.warnings?.length > 0) && (
                <div className="alert warning" style={{ marginBottom: 12, padding: 10, fontSize: 12 }}>
                  <strong>Document Reconciliation Notes:</strong>
                  <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
                    {(rec.conflicts || []).map((c, i) => <li key={`c-${i}`}>{c}</li>)}
                    {(rec.warnings || []).map((w, i) => <li key={`w-${i}`}>{w}</li>)}
                  </ul>
                </div>
              )}

              <div className="form-grid">
                <div className="form-group">
                  <label className="form-label">Documented Claim Amount (₹) *</label>
                  <input
                    type="number"
                    min="1"
                    step="0.01"
                    className="form-input"
                    value={claimedAmount}
                    onChange={e => setClaimedAmount(e.target.value)}
                    placeholder="Auto-filled from invoice or enter manually"
                    required
                  />
                  {rec.suggested_claimed_amount > 0 && (
                    <div style={{ fontSize: 11, color: 'var(--success)', marginTop: 3 }}>
                      Extracted from bill totals: {formatCurrency(rec.suggested_claimed_amount)} (deduplicated)
                    </div>
                  )}
                </div>

                <div className="form-group">
                  <label className="form-label">
                    Claim Category{' '}
                    {mlPred.predicted_category && <span style={{ color: 'var(--primary-light)' }}>(ML suggested: {mlPred.predicted_category})</span>}
                  </label>
                  <select className="form-select" value={claimCategory} onChange={e => setClaimCategory(e.target.value)}>
                    {(CATEGORIES[insuranceType] || CATEGORIES.Health).map(cat => (
                      <option key={cat} value={cat}>{cat}</option>
                    ))}
                  </select>
                </div>
              </div>

              {showMissingFields && (
                <div className="form-grid" style={{ marginTop: 12, paddingTop: 12, borderTop: '1px solid var(--border-light)' }}>
                  {insuranceType === 'Health' && (
                    <>
                      <div className="form-group">
                        <label className="form-label">Hospital Stay (Days)</label>
                        <input type="number" min="0" className="form-input" value={claimDetails.hospital_days ?? ''} onChange={e => updateDetailField('hospital_days', e.target.value)} />
                      </div>
                      <div className="form-group">
                        <label className="form-label">Room Charges Total (₹)</label>
                        <input type="number" min="0" className="form-input" value={claimDetails.room_charges ?? ''} onChange={e => updateDetailField('room_charges', e.target.value)} />
                      </div>
                    </>
                  )}
                  {insuranceType === 'Motor' && (
                    <>
                      <div className="form-group">
                        <label className="form-label">Parts Cost (₹)</label>
                        <input type="number" min="0" className="form-input" value={claimDetails.parts_cost ?? ''} onChange={e => updateDetailField('parts_cost', e.target.value)} />
                      </div>
                      <div className="form-group">
                        <label className="form-label">Labour Charges (₹)</label>
                        <input type="number" min="0" className="form-input" value={claimDetails.labour_charges ?? ''} onChange={e => updateDetailField('labour_charges', e.target.value)} />
                      </div>
                    </>
                  )}
                  {insuranceType === 'Travel' && (
                    <>
                      <div className="form-group">
                        <label className="form-label">Refunds Received (₹)</label>
                        <input type="number" min="0" className="form-input" value={claimDetails.refunds_received ?? ''} onChange={e => updateDetailField('refunds_received', e.target.value)} />
                      </div>
                      <div className="form-group">
                        <label className="form-label">Airline Refund Status</label>
                        <select className="form-select" value={airlineRefundStatus} onChange={e => setAirlineRefundStatus(e.target.value)}>
                          <option value="none">No Refund</option>
                          <option value="confirmed">Confirmed Refund</option>
                          <option value="pending">Pending Refund</option>
                        </select>
                      </div>
                    </>
                  )}
                  {insuranceType === 'Property' && (
                    <>
                      <div className="form-group">
                        <label className="form-label">Insured Property Value (₹)</label>
                        <input type="number" min="0" className="form-input" value={claimDetails.insured_property_value ?? ''} onChange={e => updateDetailField('insured_property_value', e.target.value)} />
                      </div>
                      <div className="form-group">
                        <label className="form-label">Actual Market Value (₹)</label>
                        <input type="number" min="0" className="form-input" value={claimDetails.actual_property_value ?? ''} onChange={e => updateDetailField('actual_property_value', e.target.value)} />
                      </div>
                    </>
                  )}
                </div>
              )}

              {docsRead.length > 0 && (
                <div style={{ marginTop: 12, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: 8 }}>
                  {docsRead.map((d, i) => (
                    <div key={i} style={{ padding: 8, background: 'var(--bg-elevated)', borderRadius: 6, fontSize: 11 }}>
                      <strong>📄 {d.filename}</strong> · {d.validation_status} ({d.extraction_method})
                      {d.extracted_fields?.total_bill_amount != null && (
                        <div>Extracted Total: <strong>{formatCurrency(d.extracted_fields.total_bill_amount)}</strong></div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Submit Footer */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            {!extractionRes && !showMissingFields && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowMissingFields(true)}>
                Enter Amount Manually Instead
              </button>
            )}
            <div style={{ marginLeft: 'auto', display: 'flex', gap: 10 }}>
              {files.length > 0 && !extractionRes && (
                <button type="button" className="btn btn-secondary" disabled={extracting} onClick={handleExtractDocuments}>
                  {extracting ? 'Extracting...' : '1. Extract Bill Amounts'}
                </button>
              )}
              <button type="submit" className="btn btn-primary" disabled={submitting || extracting}>
                {submitting ? 'Analyzing Across 7 Agents...' : 'Submit & Analyze Claim →'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
