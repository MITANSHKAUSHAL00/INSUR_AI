import { useState, useEffect } from 'react';
import { api } from '../services/api';
import { formatCurrency, formatDate } from '../utils/helpers';
import { StatusBadge, Spinner, EmptyState } from './ui/UIComponents';

export function Dashboard({ onNavigate }) {
  const [stats, setStats] = useState(null);
  const [recentClaims, setRecentClaims] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [statsRes, claimsRes] = await Promise.all([
        api.getDashboardStats(),
        api.getClaims(),
      ]);
      setStats(statsRes.data);
      setRecentClaims((claimsRes.data?.claims || []).slice(0, 6));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadData(); }, []);

  if (loading) return <Spinner label="Loading dashboard..." />;

  if (error) {
    return (
      <div className="loading-overlay">
        <div style={{ fontSize: 44 }}>⚠️</div>
        <div style={{ fontWeight: 600 }}>Cannot connect to Flask backend</div>
        <div style={{ color: 'var(--text-muted)', fontSize: 13 }}>{error}</div>
        <button className="btn btn-primary btn-sm" onClick={loadData}>Retry</button>
      </div>
    );
  }

  const ml = stats?.ml_status || {};
  const bySt = stats?.by_status || {};
  const pendingCount = (stats?.pending_claims ?? bySt.pending ?? 0) + (bySt.analyzed ?? 0) + (bySt.under_review ?? 0) + (bySt.flagged ?? 0) + (bySt.pending_info ?? 0);
  const approvedCount = stats?.approved_claims ?? ((bySt.approved ?? 0) + (bySt.settled ?? 0));
  const rejectedCount = stats?.rejected_claims ?? (bySt.rejected ?? 0);

  return (
    <div>
      <div className="top-header">
        <div className="page-title-area">
          <h2>Dashboard</h2>
          <p>InsurAI Multi-Agent Insurance Claim Assistant — Local Demonstration Workspace</p>
        </div>
        <div className="header-actions">
          <button className="btn btn-secondary btn-sm" onClick={loadData}>🔄 Refresh</button>
          <button className="btn btn-primary btn-sm" onClick={() => onNavigate('new-claim')}>
            ➕ New Claim
          </button>
        </div>
      </div>

      <div className="page-container">
        {/* Core Meaningful KPI Cards */}
        <div className="stats-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', marginBottom: 20 }}>
          <div className="stat-card highlight">
            <div className="stat-header">
              <span className="stat-label">Total Claims</span>
              <div className="stat-icon blue">📋</div>
            </div>
            <div className="stat-value">{stats?.total_claims ?? 0}</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Pending Claims</span>
              <div className="stat-icon yellow">⏳</div>
            </div>
            <div className="stat-value" style={{ color: 'var(--warning)' }}>{pendingCount}</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Approved Claims</span>
              <div className="stat-icon green">✅</div>
            </div>
            <div className="stat-value" style={{ color: 'var(--success)' }}>{approvedCount}</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Rejected Claims</span>
              <div className="stat-icon purple">❌</div>
            </div>
            <div className="stat-value" style={{ color: 'var(--danger)' }}>{rejectedCount}</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Total Claimed</span>
              <div className="stat-icon blue">🧾</div>
            </div>
            <div className="stat-value" style={{ fontSize: 20 }}>{formatCurrency(stats?.total_claimed_amount ?? 0)}</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Total Settled</span>
              <div className="stat-icon green">💸</div>
            </div>
            <div className="stat-value" style={{ fontSize: 20, color: 'var(--success)' }}>
              {formatCurrency(stats?.total_settled_amount ?? 0)}
            </div>
          </div>
        </div>

        {/* Compact Local ML Model Status Strip */}
        <div className="card" style={{
          padding: '14px 20px',
          marginBottom: 20,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: 12,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <span style={{ fontSize: 22 }}>🧠</span>
            <div>
              <div style={{ fontSize: 13, fontWeight: 700 }}>
                Local ML Model Status:{' '}
                <span style={{ color: ml.ml_ready ? 'var(--success)' : 'var(--danger)' }}>
                  {ml.ml_ready ? 'Trained & Ready (Runs Offline Without Gemini)' : 'Model Missing'}
                </span>
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                {ml.algorithm || 'MultinomialNB'}
                {ml.test_accuracy != null && ` · Test Accuracy: ${(ml.test_accuracy * 100).toFixed(1)}%`}
              </div>
            </div>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => onNavigate('ml-model')}>
            View AI Model →
          </button>
        </div>

        {/* Recent Claims */}
        <div className="card" style={{ padding: 0 }}>
          <div className="card-header" style={{ padding: '16px 20px', marginBottom: 0 }}>
            <div className="card-title">Recent Claims</div>
            <button type="button" className="btn btn-secondary btn-xs" onClick={() => onNavigate('claims')}>
              All Claims →
            </button>
          </div>
          {recentClaims.length === 0 ? (
            <div style={{ padding: 28 }}>
              <EmptyState
                icon="📋"
                title="No claims yet"
                subtitle="Submit a new insurance claim to run document extraction and the 7-agent evaluation."
                action={<button className="btn btn-primary btn-sm" onClick={() => onNavigate('new-claim')}>New Claim</button>}
              />
            </div>
          ) : (
            <div className="table-container">
              <table className="claims-table">
                <thead>
                  <tr>
                    <th>Claim #</th>
                    <th>Customer</th>
                    <th>Type & Policy</th>
                    <th>Incident Date</th>
                    <th>Claimed</th>
                    <th>Est. Payout</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {recentClaims.map(c => (
                    <tr key={c.id} style={{ cursor: 'pointer' }} onClick={() => onNavigate('claim-detail', c.id)}>
                      <td style={{ fontFamily: 'JetBrains Mono', fontSize: 12, fontWeight: 700 }}>{c.claim_number}</td>
                      <td style={{ fontWeight: 600 }}>{c.customer_name}</td>
                      <td>
                        <span>{c.insurance_type}</span>
                        <span style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono', marginLeft: 6 }}>
                          {c.policy_number || ''}
                        </span>
                      </td>
                      <td style={{ fontSize: 12 }}>{formatDate(c.incident_date)}</td>
                      <td>{formatCurrency(c.claimed_amount)}</td>
                      <td style={{ fontWeight: 700, color: c.is_outdated ? 'var(--warning)' : 'var(--success)' }}>
                        {c.is_outdated ? 'Re-analyze' : formatCurrency(c.approved_payout ?? c.estimated_payout ?? 0)}
                      </td>
                      <td><StatusBadge status={c.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
