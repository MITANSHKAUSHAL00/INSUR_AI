import { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import { formatCurrency, formatDate } from '../utils/helpers';
import { InsuranceBadge, Spinner, toast } from './ui/UIComponents';

export function PoliciesView({ onNavigate }) {
  const [policies, setPolicies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [editingNumber, setEditingNumber] = useState(null);
  const [saving, setSaving] = useState(false);
  const [parsingPdf, setParsingPdf] = useState(false);
  const pdfRef = useRef(null);

  const [form, setForm] = useState({
    policy_number: '',
    insurance_type: 'Health',
    policy_holder: '',
    effective_date: '2026-01-01',
    expiry_date: '2027-12-31',
    status: 'active',
    coverage_limit: '500000',
    remaining_limit: '500000',
    deductible: '5000',
    co_pay_percent: '10',
    waiting_period_days: '30',
    covered_events: 'Hospitalization, Surgery, Outpatient',
    exclusions: 'cosmetic surgery, self-inflicted injury',
    sub_limits_json: '{}',
    average_clause_enabled: false,
    insured_property_value: '',
  });

  const loadPolicies = async () => {
    setLoading(true);
    try {
      const res = await api.getPolicies();
      setPolicies(res.data?.policies || []);
    } catch (e) {
      toast(`Failed to load policies: ${e.message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadPolicies(); }, []);

  const openCreate = () => {
    setEditingNumber(null);
    setForm({
      policy_number: '',
      insurance_type: 'Health',
      policy_holder: '',
      effective_date: '2026-01-01',
      expiry_date: '2027-12-31',
      status: 'active',
      coverage_limit: '500000',
      remaining_limit: '500000',
      deductible: '5000',
      co_pay_percent: '10',
      waiting_period_days: '30',
      covered_events: 'Hospitalization, Surgery, Outpatient',
      exclusions: 'cosmetic surgery, self-inflicted injury',
      sub_limits_json: '{}',
      average_clause_enabled: false,
      insured_property_value: '',
    });
    setShowModal(true);
  };

  const openEdit = (p) => {
    setEditingNumber(p.policy_number);
    setForm({
      policy_number: p.policy_number,
      insurance_type: p.insurance_type,
      policy_holder: p.policy_holder,
      effective_date: p.effective_date,
      expiry_date: p.expiry_date,
      status: p.status,
      coverage_limit: String(p.coverage_limit),
      remaining_limit: String(p.remaining_limit),
      deductible: String(p.deductible),
      co_pay_percent: String(p.co_pay_percent),
      waiting_period_days: String(p.waiting_period_days || 0),
      covered_events: (p.covered_events || []).join(', '),
      exclusions: (p.exclusions || []).join(', '),
      sub_limits_json: JSON.stringify(p.sub_limits || {}),
      average_clause_enabled: Boolean(p.conditions?.average_clause_enabled),
      insured_property_value: p.conditions?.insured_property_value ? String(p.conditions.insured_property_value) : '',
    });
    setShowModal(true);
  };

  const handleParsePolicyPdf = async (file) => {
    if (!file) return;
    setParsingPdf(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api.parsePolicyPdf(fd);
      const terms = res.data?.proposed_terms || {};
      setEditingNumber(null);
      setForm(prev => ({
        ...prev,
        policy_number: terms.policy_number || prev.policy_number || `POL-PDF-${Math.floor(1000 + Math.random() * 9000)}`,
        insurance_type: terms.insurance_type || prev.insurance_type,
        policy_holder: terms.policy_holder || prev.policy_holder,
        effective_date: terms.effective_date || prev.effective_date,
        expiry_date: terms.expiry_date || prev.expiry_date,
        coverage_limit: terms.coverage_limit != null ? String(terms.coverage_limit) : prev.coverage_limit,
        remaining_limit: terms.coverage_limit != null ? String(terms.coverage_limit) : prev.remaining_limit,
        deductible: terms.deductible != null ? String(terms.deductible) : prev.deductible,
        co_pay_percent: terms.co_pay_percent != null ? String(terms.co_pay_percent) : prev.co_pay_percent,
      }));
      setShowModal(true);
      toast('Extracted draft terms from PDF. Review and save to register.', 'info');
    } catch (e) {
      toast(`Policy PDF read failed: ${e.message}`, 'error');
    } finally {
      setParsingPdf(false);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    let parsedSubLimits = {};
    try {
      parsedSubLimits = form.sub_limits_json.trim() ? JSON.parse(form.sub_limits_json) : {};
    } catch {
      toast('Sublimits must be valid JSON (for example {"room_rent_per_day": 5000}).', 'error');
      return;
    }

    setSaving(true);
    try {
      const payload = {
        policy_number: form.policy_number.trim(),
        insurance_type: form.insurance_type,
        policy_holder: form.policy_holder.trim(),
        effective_date: form.effective_date,
        expiry_date: form.expiry_date,
        status: form.status,
        coverage_limit: Number(form.coverage_limit),
        remaining_limit: Number(form.remaining_limit),
        deductible: Number(form.deductible),
        co_pay_percent: Number(form.co_pay_percent),
        waiting_period_days: Number(form.waiting_period_days || 0),
        covered_events: form.covered_events.split(',').map(s => s.trim()).filter(Boolean),
        exclusions: form.exclusions.split(',').map(s => s.trim()).filter(Boolean),
        sub_limits: parsedSubLimits,
        conditions: {
          average_clause_enabled: form.average_clause_enabled,
          ...(form.insured_property_value ? { insured_property_value: Number(form.insured_property_value) } : {}),
        },
      };
      if (editingNumber) {
        await api.updatePolicy(editingNumber, payload);
        toast(`✅ Policy ${editingNumber} updated (version incremented).`, 'success');
      } else {
        await api.createPolicy(payload);
        toast(`✅ Demonstration policy ${payload.policy_number} created.`, 'success');
      }
      setShowModal(false);
      await loadPolicies();
    } catch (err) {
      toast(`Failed to save policy: ${err.message}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <Spinner label="Loading demonstration policies..." />;

  return (
    <div>
      <div className="top-header">
        <div className="page-title-area">
          <h2>Policies</h2>
          <p>Internally configured demonstration policies stored in SQLite</p>
        </div>
        <div className="header-actions">
          <button className="btn btn-secondary btn-sm" onClick={loadPolicies}>🔄 Refresh</button>
          <input
            ref={pdfRef}
            type="file"
            accept=".pdf"
            style={{ display: 'none' }}
            onChange={e => { handleParsePolicyPdf(e.target.files?.[0]); e.target.value = ''; }}
          />
          <button type="button" className="btn btn-secondary btn-sm" disabled={parsingPdf} onClick={() => pdfRef.current?.click()}>
            {parsingPdf ? 'Reading PDF...' : '📄 Import Policy PDF'}
          </button>
          <button className="btn btn-primary btn-sm" onClick={openCreate}>
            ➕ Create Demo Policy
          </button>
        </div>
      </div>

      <div className="page-container">
        <div className="alert info" style={{ marginBottom: 16, padding: '10px 14px', fontSize: 12 }}>
          ℹ️ <strong>Demonstration Policy Registry:</strong> These are internally configured demonstration policies used by the Policy & Financial Engines during local simulation — they are not verified against external insurance companies.
        </div>

        <div className="card" style={{ padding: 0 }}>
          <div className="table-container">
            <table className="claims-table">
              <thead>
                <tr>
                  <th>Policy #</th>
                  <th>Type</th>
                  <th>Policyholder</th>
                  <th>Term & Validity</th>
                  <th>Sum Insured / Remaining</th>
                  <th>Deductible / Co-Pay</th>
                  <th>Covered Events & Sublimits</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {policies.map(p => {
                  const expired = p.expiry_date && new Date(p.expiry_date) < new Date();
                  return (
                    <tr key={p.policy_number}>
                      <td style={{ fontFamily: 'JetBrains Mono', fontSize: 12 }}>
                        <strong>{p.policy_number}</strong>
                        <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>v{p.version || 1}</div>
                      </td>
                      <td><InsuranceBadge type={p.insurance_type} /></td>
                      <td style={{ fontSize: 13 }}>{p.policy_holder}</td>
                      <td style={{ fontSize: 12 }}>
                        <div>{formatDate(p.effective_date)} → {formatDate(p.expiry_date)}</div>
                        <span className={`badge ${expired ? 'badge-danger' : p.status === 'active' ? 'badge-low' : 'badge-warning'}`} style={{ marginTop: 4 }}>
                          {expired ? 'EXPIRED' : p.status.toUpperCase()}
                        </span>
                      </td>
                      <td style={{ fontSize: 12 }}>
                        <div><strong>{formatCurrency(p.remaining_limit)}</strong> remaining</div>
                        <div style={{ color: 'var(--text-muted)' }}>of {formatCurrency(p.coverage_limit)}</div>
                      </td>
                      <td style={{ fontSize: 12 }}>
                        {formatCurrency(p.deductible)} · {p.co_pay_percent}%
                        {p.waiting_period_days > 0 && (
                          <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{p.waiting_period_days}d wait</div>
                        )}
                      </td>
                      <td style={{ fontSize: 11, maxWidth: 240 }}>
                        <div>{(p.covered_events || []).slice(0, 3).join(', ') || 'All covered events'}</div>
                        {p.sub_limits && Object.keys(p.sub_limits).length > 0 && (
                          <div style={{ color: 'var(--text-muted)', marginTop: 2 }}>
                            Sublimits: {Object.entries(p.sub_limits).map(([k, v]) => `${k}: ₹${v}`).join(', ')}
                          </div>
                        )}
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: 6 }}>
                          <button type="button" className="btn btn-secondary btn-xs" onClick={() => openEdit(p)}>✏️ Edit</button>
                          {onNavigate && (
                            <button type="button" className="btn btn-primary btn-xs" onClick={() => onNavigate('new-claim', p.policy_number)}>
                              Claim
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {showModal && (
        <div className="modal-backdrop" onClick={() => setShowModal(false)}>
          <div className="modal-content" style={{ maxWidth: 660, width: '92%' }} onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h3>{editingNumber ? `✏️ Configure Policy ${editingNumber}` : '➕ Create Demonstration Policy'}</h3>
              <button className="modal-close" onClick={() => setShowModal(false)}>✕</button>
            </div>
            <form onSubmit={handleSave}>
              <div className="form-grid" style={{ maxHeight: '64vh', overflowY: 'auto', paddingRight: 6 }}>
                <div className="form-group">
                  <label className="form-label">Policy Number *</label>
                  <input className="form-input" value={form.policy_number} disabled={Boolean(editingNumber)} onChange={e => setForm(p => ({ ...p, policy_number: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Insurance Type *</label>
                  <select className="form-select" value={form.insurance_type} onChange={e => setForm(p => ({ ...p, insurance_type: e.target.value }))}>
                    <option value="Health">Health</option>
                    <option value="Motor">Motor</option>
                    <option value="Travel">Travel</option>
                    <option value="Property">Property</option>
                  </select>
                </div>
                <div className="form-group full-width">
                  <label className="form-label">Policyholder *</label>
                  <input className="form-input" value={form.policy_holder} onChange={e => setForm(p => ({ ...p, policy_holder: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Effective Date *</label>
                  <input type="date" className="form-input" value={form.effective_date} onChange={e => setForm(p => ({ ...p, effective_date: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Expiry Date *</label>
                  <input type="date" className="form-input" value={form.expiry_date} onChange={e => setForm(p => ({ ...p, expiry_date: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Status</label>
                  <select className="form-select" value={form.status} onChange={e => setForm(p => ({ ...p, status: e.target.value }))}>
                    <option value="active">active</option>
                    <option value="expired">expired</option>
                    <option value="cancelled">cancelled</option>
                    <option value="lapsed">lapsed</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label">Waiting Period (Days)</label>
                  <input type="number" className="form-input" value={form.waiting_period_days} onChange={e => setForm(p => ({ ...p, waiting_period_days: e.target.value }))} />
                </div>
                <div className="form-group">
                  <label className="form-label">Sum Insured / Limit (₹) *</label>
                  <input type="number" className="form-input" value={form.coverage_limit} onChange={e => setForm(p => ({ ...p, coverage_limit: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Remaining Coverage (₹) *</label>
                  <input type="number" className="form-input" value={form.remaining_limit} onChange={e => setForm(p => ({ ...p, remaining_limit: e.target.value }))} required />
                </div>
                <div className="form-group">
                  <label className="form-label">Deductible (₹)</label>
                  <input type="number" className="form-input" value={form.deductible} onChange={e => setForm(p => ({ ...p, deductible: e.target.value }))} />
                </div>
                <div className="form-group">
                  <label className="form-label">Co-payment (%)</label>
                  <input type="number" step="0.1" className="form-input" value={form.co_pay_percent} onChange={e => setForm(p => ({ ...p, co_pay_percent: e.target.value }))} />
                </div>
                <div className="form-group full-width">
                  <label className="form-label">Covered Events (comma-separated)</label>
                  <input className="form-input" value={form.covered_events} onChange={e => setForm(p => ({ ...p, covered_events: e.target.value }))} />
                </div>
                <div className="form-group full-width">
                  <label className="form-label">Exclusions (comma-separated)</label>
                  <input className="form-input" value={form.exclusions} onChange={e => setForm(p => ({ ...p, exclusions: e.target.value }))} />
                </div>
                <div className="form-group full-width">
                  <label className="form-label">Applicable Sublimits (JSON)</label>
                  <input className="form-input" style={{ fontFamily: 'JetBrains Mono', fontSize: 12 }} value={form.sub_limits_json} onChange={e => setForm(p => ({ ...p, sub_limits_json: e.target.value }))} placeholder='{"room_rent_per_day": 5000}' />
                </div>
                {form.insurance_type === 'Property' && (
                  <>
                    <div className="form-group">
                      <label className="form-label">
                        <input type="checkbox" checked={form.average_clause_enabled} onChange={e => setForm(p => ({ ...p, average_clause_enabled: e.target.checked }))} />{' '}
                        Enable Average Clause
                      </label>
                    </div>
                    <div className="form-group">
                      <label className="form-label">Insured Property Value (₹)</label>
                      <input type="number" className="form-input" value={form.insured_property_value} onChange={e => setForm(p => ({ ...p, insured_property_value: e.target.value }))} />
                    </div>
                  </>
                )}
              </div>
              <div className="modal-footer flex justify-end gap-2" style={{ marginTop: 16 }}>
                <button type="button" className="btn btn-ghost" onClick={() => setShowModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? 'Saving...' : '💾 Save Policy'}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
