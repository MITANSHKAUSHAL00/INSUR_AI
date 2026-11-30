import { useState, useEffect } from 'react';
import { api } from '../services/api';
import { Spinner, toast } from './ui/UIComponents';

export function MlModelDashboard() {
  const [status, setStatus] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Live unseen prediction tester
  const [testText, setTestText] = useState('');
  const [submittedType, setSubmittedType] = useState('');
  const [predicting, setPredicting] = useState(false);
  const [prediction, setPrediction] = useState(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [stRes, mRes] = await Promise.all([
        api.getMlStatus(),
        api.getMlMetrics().catch(() => null),
      ]);
      setStatus(stRes.data);
      setMetrics(mRes?.data || null);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handlePredict = async (e) => {
    e.preventDefault();
    if (!testText.trim()) {
      toast('Enter a claim description to classify.', 'warning');
      return;
    }
    setPredicting(true);
    try {
      const res = await api.predictMl(testText.trim(), submittedType);
      setPrediction(res.data);
    } catch (e) {
      toast(`Prediction error: ${e.message}`, 'error');
    } finally {
      setPredicting(false);
    }
  };

  if (loading) return <Spinner label="Loading local ML model metrics..." />;

  const ds = metrics?.dataset || {};
  const it = metrics?.insurance_type_model || {};
  const perTypeCat = metrics?.category_models_by_type || {};

  const samplePrompts = [
    "Patient admitted to ICU for emergency appendectomy surgery and 4-day inpatient ward stay.",
    "Front windscreen cracked by flying gravel stone on NH-48 expressway.",
    "International flight delayed by 11 hours in Frankfurt; paid for overnight transit hotel and meals.",
    "Kitchen LPG gas leak caused fire damaging modular cabinets and house electrical wiring.",
    "Emergency surgery in Singapore hospital during overseas vacation.",
  ];

  return (
    <div>
      <div className="top-header">
        <div className="page-title-area">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <h2>Supervised Local ML Classifier</h2>
            <span className={`badge ${status?.ml_ready ? 'badge-low' : 'badge-high'}`}>
              {status?.ml_ready ? '🟢 LOCAL ML READY (NO GEMINI REQUIRED)' : '🔴 MODEL ARTIFACTS MISSING'}
            </span>
          </div>
          <p>Scikit-learn TF-IDF models trained locally with leak-free grouped Train / Validation / Test splits</p>
        </div>
        <div className="header-actions">
          <button className="btn btn-secondary btn-sm" onClick={loadData}>🔄 Refresh Metrics</button>
        </div>
      </div>

      <div className="page-container">
        {error && (
          <div className="alert danger" style={{ marginBottom: 20 }}>
            <span className="alert-icon">⚠️</span>
            <div className="alert-content">{error}</div>
          </div>
        )}

        {/* Top KPI Cards */}
        <div className="stats-grid" style={{ marginBottom: 24 }}>
          <div className="stat-card highlight">
            <div className="stat-header">
              <span className="stat-label">Selected Algorithm</span>
              <div className="stat-icon blue">🧠</div>
            </div>
            <div className="stat-value" style={{ fontSize: 18 }}>{it.selected_model || status?.algorithm || '—'}</div>
            <div className="stat-sub">Model {status?.model_version || '—'}</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Untouched Test Accuracy</span>
              <div className="stat-icon green">🎯</div>
            </div>
            <div className="stat-value" style={{ color: 'var(--success)' }}>
              {it.test_accuracy != null ? `${(it.test_accuracy * 100).toFixed(2)}%` : '—'}
            </div>
            <div className="stat-sub">n = {it.test_samples || ds.test_samples || 0} unseen test samples</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Test Macro F1-Score</span>
              <div className="stat-icon purple">📊</div>
            </div>
            <div className="stat-value" style={{ color: 'var(--primary-light)' }}>
              {it.test_f1_macro != null ? `${(it.test_f1_macro * 100).toFixed(2)}%` : '—'}
            </div>
            <div className="stat-sub">
              Weighted F1: {it.test_f1_weighted != null ? `${(it.test_f1_weighted * 100).toFixed(2)}%` : '—'}
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Synthetic Dataset Size</span>
              <div className="stat-icon yellow">📚</div>
            </div>
            <div className="stat-value">{ds.unique_samples_after_dedup || 0}</div>
            <div className="stat-sub">
              Train {ds.train_samples || 0} · Val {ds.validation_samples || 0} · Test {ds.test_samples || 0}
            </div>
          </div>
        </div>

        {/* Live Unseen Prediction Tester */}
        <div className="card" style={{ marginBottom: 24 }}>
          <div className="card-header">
            <div className="card-title">⚡ Live Local ML Prediction Tester (Offline / Zero Gemini)</div>
            <span className="badge badge-info">Runs locally via joblib</span>
          </div>

          <form onSubmit={handlePredict}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 220px auto', gap: 12, marginBottom: 12 }}>
              <input
                id="ml-live-description"
                className="form-input"
                placeholder="Type any unseen claim description to classify with local ML..."
                value={testText}
                onChange={e => setTestText(e.target.value)}
              />
              <select
                className="form-select"
                value={submittedType}
                onChange={e => setSubmittedType(e.target.value)}
              >
                <option value="">Optional: Submitted Type</option>
                <option value="Health">Health</option>
                <option value="Motor">Motor</option>
                <option value="Travel">Travel</option>
                <option value="Property">Property</option>
              </select>
              <button id="ml-predict-btn" type="submit" className="btn btn-primary" disabled={predicting}>
                {predicting ? 'Predicting...' : '🔍 Classify Claim'}
              </button>
            </div>
          </form>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: prediction ? 16 : 0 }}>
            <span style={{ fontSize: 11, color: 'var(--text-muted)', alignSelf: 'center' }}>Try example:</span>
            {samplePrompts.map((p, idx) => (
              <button
                key={idx}
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ fontSize: 11, padding: '4px 8px', border: '1px solid var(--border-light)' }}
                onClick={() => setTestText(p)}
              >
                Example {idx + 1}
              </button>
            ))}
          </div>

          {prediction && (
            <div style={{
              background: 'var(--bg-elevated)',
              border: '1px solid var(--border-hover)',
              borderRadius: 'var(--radius-sm)',
              padding: 16,
            }}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 16, marginBottom: 12 }}>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Predicted Insurance Type</div>
                  <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--primary-light)' }}>
                    {prediction.predicted_insurance_type} ({(prediction.type_score * 100).toFixed(1)}%)
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Predicted Category</div>
                  <div style={{ fontSize: 20, fontWeight: 800, color: 'var(--success)' }}>
                    {prediction.predicted_category} ({(prediction.category_score * 100).toFixed(1)}%)
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Ambiguity / Confirmation</div>
                  <div style={{ fontSize: 13, fontWeight: 700, color: prediction.requires_human_confirmation ? 'var(--warning)' : 'var(--success)', marginTop: 4 }}>
                    {prediction.requires_human_confirmation
                      ? `⚠️ Human confirmation recommended (${prediction.ambiguity_reason})`
                      : '✅ High-margin prediction'}
                  </div>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, fontSize: 12 }}>
                <div>
                  <div style={{ fontWeight: 600, color: 'var(--text-secondary)', marginBottom: 6 }}>Type Probabilities</div>
                  {(prediction.type_alternatives || []).map(a => (
                    <div key={a.insurance_type} className="flex justify-between" style={{ marginBottom: 4 }}>
                      <span>{a.insurance_type}</span>
                      <span style={{ fontFamily: 'JetBrains Mono' }}>{(a.score * 100).toFixed(2)}%</span>
                    </div>
                  ))}
                </div>
                <div>
                  <div style={{ fontWeight: 600, color: 'var(--text-secondary)', marginBottom: 6 }}>Top Category Probabilities</div>
                  {(prediction.category_alternatives || []).map(a => (
                    <div key={a.category} className="flex justify-between" style={{ marginBottom: 4 }}>
                      <span>{a.category}</span>
                      <span style={{ fontFamily: 'JetBrains Mono' }}>{(a.score * 100).toFixed(2)}%</span>
                    </div>
                  ))}
                </div>
              </div>

              <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 10, fontStyle: 'italic' }}>
                ℹ️ {prediction.score_disclaimer}
              </div>
            </div>
          )}
        </div>

        {/* Metrics & Confusion Matrix */}
        {metrics && (
          <div style={{ display: 'grid', gridTemplateColumns: '1.1fr 0.9fr', gap: 20, marginBottom: 24 }}>
            <div className="card">
              <div className="card-header">
                <div className="card-title">📈 Confusion Matrix & Validation Model Comparison</div>
              </div>
              <img
                src={api.confusionMatrixUrl()}
                alt="InsurAI Confusion Matrix and Model Comparison"
                style={{ width: '100%', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-light)' }}
              />
              <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 10 }}>
                <strong>Split Method:</strong> {ds.split_method} ({ds.unique_scenario_groups} scenario families).<br />
                <strong>Dataset Provenance:</strong> {ds.source}. Clearly labelled synthetic university demonstration corpus (not real insurer records).
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <div className="card-title">📋 Per-Class Test Metrics & Comparison</div>
              </div>

              <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--text-secondary)', marginBottom: 8 }}>
                Validation Set Comparison (Selection Only)
              </div>
              <table className="claims-table" style={{ fontSize: 12, marginBottom: 16 }}>
                <thead>
                  <tr>
                    <th>Candidate Model</th>
                    <th>Val Accuracy</th>
                    <th>Val Macro F1</th>
                  </tr>
                </thead>
                <tbody>
                  {(it.validation_comparison || []).map(row => (
                    <tr key={row.candidate}>
                      <td>{row.candidate} {row.candidate === it.selected_model ? '⭐' : ''}</td>
                      <td>{(row.val_accuracy * 100).toFixed(2)}%</td>
                      <td>{(row.val_f1_macro * 100).toFixed(2)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--text-secondary)', marginBottom: 8 }}>
                Untouched Test Set — Per Insurance Type
              </div>
              <table className="claims-table" style={{ fontSize: 12, marginBottom: 16 }}>
                <thead>
                  <tr>
                    <th>Class</th>
                    <th>Precision</th>
                    <th>Recall</th>
                    <th>F1</th>
                    <th>Support</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(it.per_class || {}).map(([cls, m]) => (
                    <tr key={cls}>
                      <td><strong>{cls}</strong></td>
                      <td>{(m.precision * 100).toFixed(1)}%</td>
                      <td>{(m.recall * 100).toFixed(1)}%</td>
                      <td>{(m.f1_score * 100).toFixed(1)}%</td>
                      <td>{m.support}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--text-secondary)', marginBottom: 8 }}>
                Within-Type Category Classifiers (Untouched Test)
              </div>
              <table className="claims-table" style={{ fontSize: 12 }}>
                <thead>
                  <tr>
                    <th>Insurance Type</th>
                    <th>Selected Model</th>
                    <th>Test Acc</th>
                    <th>Macro F1</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(perTypeCat).map(([t, m]) => (
                    <tr key={t}>
                      <td><strong>{t}</strong></td>
                      <td>{m.selected_model}</td>
                      <td>{(m.test_accuracy * 100).toFixed(2)}%</td>
                      <td>{(m.test_f1_macro * 100).toFixed(2)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
