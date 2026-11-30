import { useState, useEffect } from 'react';
import { api } from '../services/api';
import { formatCurrency, formatDateTime } from '../utils/helpers';
import { MultiAgentEngine } from './MultiAgentEngine';
import { MlModelDashboard } from './MlModelDashboard';
import { DatabaseView } from './DatabaseView';
import { toast } from './ui/UIComponents';

export function SystemInsights({ currentUser, initialTab = 'agents', initialClaimId = null, onNavigate }) {
  const isOfficer = currentUser?.role === 'officer';
  const [activeTab, setActiveTab] = useState(initialTab);
  const [ocrStatus, setOcrStatus] = useState(null);
  const [geminiStatus, setGeminiStatus] = useState(null);
  const [testingGemini, setTestingGemini] = useState(false);

  // Audit & Analysis lookup
  const [claims, setClaims] = useState([]);
  const [selectedClaimId, setSelectedClaimId] = useState(initialClaimId || '');
  const [audits, setAudits] = useState([]);
  const [history, setHistory] = useState([]);
  const [loadingAudit, setLoadingAudit] = useState(false);

  useEffect(() => {
    setActiveTab(initialTab);
  }, [initialTab]);

  useEffect(() => {
    if (initialClaimId) setSelectedClaimId(String(initialClaimId));
  }, [initialClaimId]);

  useEffect(() => {
    api.getOcrStatus().then(r => setOcrStatus(r.data)).catch(() => {});
    api.getGeminiStatus().then(r => setGeminiStatus(r.data)).catch(() => {});
    api.getClaims()
      .then(r => {
        const list = r.data?.claims || [];
        setClaims(list);
        if (!selectedClaimId && list.length > 0) {
          setSelectedClaimId(String(list[0].id));
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (activeTab === 'history' && selectedClaimId) {
      setLoadingAudit(true);
      Promise.all([
        api.getClaimAudits(selectedClaimId).catch(() => ({ data: { audits: [] } })),
        api.getClaimHistory(selectedClaimId).catch(() => ({ data: { history: [] } })),
      ])
        .then(([aRes, hRes]) => {
          setAudits(aRes.data?.audits || []);
          setHistory(hRes.data?.history || []);
        })
        .finally(() => setLoadingAudit(false));
    }
  }, [activeTab, selectedClaimId]);

  const handleTestGemini = async () => {
    setTestingGemini(true);
    try {
      const res = await api.testGemini();
      setGeminiStatus(res.data || {});
      toast(res.success ? 'Optional Gemini API Connected' : `Gemini Offline: ${res.data?.status_label || 'Disabled'}`, res.success ? 'success' : 'info');
    } catch (e) {
      toast(e.message || 'Gemini test failed', 'warning');
    } finally {
      setTestingGemini(false);
    }
  };

  const tabs = [
    { id: 'agents', label: '🤖 7-Agent Pipeline' },
    { id: 'ml-model', label: '🧠 ML Model & Dataset' },
    { id: 'ocr-api', label: '🔌 OCR & API Status' },
    { id: 'history', label: '📜 Audit & Analysis History' },
    ...(isOfficer ? [{ id: 'database', label: '🗄️ SQLite Inspector' }] : []),
  ];

  return (
    <div>
      <div className="top-header">
        <div className="page-title-area">
          <h2>AI & System Insights</h2>
          <p>Technical diagnostics, local ML metrics, 7-agent execution traces, OCR status, and audit logs</p>
        </div>
        <div className="header-actions" style={{ flexWrap: 'wrap' }}>
          {tabs.map(t => (
            <button
              key={t.id}
              type="button"
              className={`btn btn-sm ${activeTab === t.id ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setActiveTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {activeTab === 'agents' && (
        <MultiAgentEngine initialClaimId={initialClaimId} onNavigate={onNavigate} />
      )}

      {activeTab === 'ml-model' && <MlModelDashboard />}

      {activeTab === 'database' && isOfficer && (
        <DatabaseView onNavigate={onNavigate} />
      )}

      {activeTab === 'ocr-api' && (
        <div className="page-container">
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
            {/* Local PDF & OCR Engine Status */}
            <div className="card">
              <div className="card-header">
                <div className="card-title">📄 Local PDF & Tesseract OCR Engine</div>
                <span className={`badge ${ocrStatus?.ocr_ready ? 'badge-low' : 'badge-warning'}`}>
                  {ocrStatus?.ocr_ready ? 'FULL OCR READY' : 'TEXT-PDF FALLBACK'}
                </span>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10, fontSize: 13 }}>
                <div className="flex justify-between">
                  <span className="text-muted">PyMuPDF (Text PDF Parser)</span>
                  <strong>{ocrStatus?.pymupdf_available ? '✅ Installed' : '❌ Missing'}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">pytesseract Wrapper</span>
                  <strong>{ocrStatus?.pytesseract_installed ? '✅ Installed' : '❌ Missing'}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Tesseract Binary Executable</span>
                  <strong>{ocrStatus?.tesseract_binary_found ? `✅ ${ocrStatus.tesseract_path}` : '⚠️ Not Installed on OS'}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Active Mode</span>
                  <code>{ocrStatus?.fallback_mode || '—'}</code>
                </div>
              </div>
              {ocrStatus?.installation_instructions && (
                <div className="alert warning" style={{ marginTop: 14, fontSize: 12, lineHeight: 1.5 }}>
                  <strong>Scanned PDF / Image OCR Setup:</strong> {ocrStatus.installation_instructions}
                </div>
              )}
            </div>

            {/* Optional Gemini API Status */}
            <div className="card">
              <div className="card-header">
                <div className="card-title">🔌 Gemini Narrative API (Strictly Optional)</div>
                <button type="button" className="btn btn-secondary btn-xs" onClick={handleTestGemini} disabled={testingGemini}>
                  {testingGemini ? 'Testing...' : 'Test Connection'}
                </button>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10, fontSize: 13 }}>
                <div className="flex justify-between">
                  <span className="text-muted">Connection State</span>
                  <strong>{geminiStatus?.status_label || (geminiStatus?.available ? 'Connected' : 'Disabled / Offline')}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Model</span>
                  <code>{geminiStatus?.model || 'gemini-2.5-flash'}</code>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Authority Boundary</span>
                  <strong>Narrative phrasing only — zero financial or approval power</strong>
                </div>
              </div>
              <div style={{ marginTop: 14, padding: 12, background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)', fontSize: 12, color: 'var(--text-secondary)' }}>
                InsurAI executes local TF-IDF claim classification, PyMuPDF/OCR extraction, policy clause verification, and Decimal/Paise reimbursement math 100% independently even when Gemini is completely disabled.
              </div>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'history' && (
        <div className="page-container">
          <div className="card" style={{ marginBottom: 20 }}>
            <div className="flex items-center gap-3" style={{ flexWrap: 'wrap' }}>
              <label className="form-label" style={{ margin: 0 }}>Select Claim to Inspect:</label>
              <select
                className="form-select"
                style={{ maxWidth: 420 }}
                value={selectedClaimId}
                onChange={e => setSelectedClaimId(e.target.value)}
              >
                {claims.map(c => (
                  <option key={c.id} value={c.id}>
                    {c.claim_number} · {c.customer_name} ({c.insurance_type} · {c.status})
                  </option>
                ))}
              </select>
              {selectedClaimId && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => onNavigate('claim-detail', Number(selectedClaimId))}
                >
                  Open Claim Detail →
                </button>
              )}
            </div>
          </div>

          {loadingAudit ? (
            <div className="card">Loading claim audit and analysis snapshots...</div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
              <div className="card">
                <div className="card-header">
                  <div className="card-title">📜 Edit, Correction & Officer Audit Trail</div>
                  <span className="badge badge-info">{audits.length} entries</span>
                </div>
                {audits.length === 0 ? (
                  <p className="text-muted" style={{ fontSize: 13 }}>No edit or officer review audit records for this claim yet.</p>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {audits.map(a => (
                      <div key={a.id} style={{ padding: 12, background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)' }}>
                        <div className="flex justify-between" style={{ fontSize: 12 }}>
                          <strong>{a.event_type}</strong>
                          <span className="text-muted">{formatDateTime(a.created_at)}</span>
                        </div>
                        <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>{a.summary}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="card">
                <div className="card-header">
                  <div className="card-title">📈 Multi-Agent Analysis Snapshots</div>
                  <span className="badge badge-info">{history.length} runs</span>
                </div>
                {history.length === 0 ? (
                  <p className="text-muted" style={{ fontSize: 13 }}>No archived analysis runs yet.</p>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {history.map(h => (
                      <div key={h.id} style={{ padding: 12, background: 'var(--bg-elevated)', borderRadius: 'var(--radius-sm)' }}>
                        <div className="flex justify-between" style={{ fontSize: 12 }}>
                          <strong>Run #{h.id} · Policy v{h.policy_version || 1}</strong>
                          <span className={`badge ${h.is_stale ? 'badge-warning' : 'badge-low'}`}>
                            {h.is_stale ? 'SUPERSEDED' : 'LATEST'}
                          </span>
                        </div>
                        <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 4 }}>
                          Calculated Payout: <strong>{formatCurrency(h.payout_breakdown?.estimated_payout ?? 0)}</strong> · {formatDateTime(h.analyzed_at)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
