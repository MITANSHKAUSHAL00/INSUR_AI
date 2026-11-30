import { useState, useEffect } from 'react';
import { api } from '../services/api';
import { formatCurrency, formatDate } from '../utils/helpers';
import { StatusBadge, RiskBadge, InsuranceBadge, Spinner, EmptyState } from './ui/UIComponents';

export function ClaimsList({ onNavigate }) {
  const [claims, setClaims] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState('all');
  const [typeFilter, setTypeFilter] = useState('all');
  const [search, setSearch] = useState('');

  const loadClaims = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getClaims();
      setClaims(res.data?.claims || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadClaims(); }, []);

  const filtered = claims.filter(c => {
    const statusMatch = filter === 'all' || c.status === filter;
    const typeMatch = typeFilter === 'all' || c.insurance_type === typeFilter;
    const q = search.toLowerCase();
    const searchMatch = !search
      || c.customer_name?.toLowerCase().includes(q)
      || c.claim_number?.toLowerCase().includes(q)
      || c.policy_number?.toLowerCase().includes(q);
    return statusMatch && typeMatch && searchMatch;
  });

  return (
    <div>
      <div className="top-header">
        <div className="page-title-area">
          <h2>All Claims</h2>
          <p>{claims.length} claims stored in SQLite</p>
        </div>
        <div className="header-actions">
          <button className="btn btn-secondary btn-sm" onClick={loadClaims}>🔄 Refresh</button>
          <button className="btn btn-primary btn-sm" onClick={() => onNavigate('new-claim')}>
            ➕ New Claim
          </button>
        </div>
      </div>

      <div className="page-container">
        <div className="card" style={{ marginBottom: 20, padding: '16px 20px' }}>
          <div className="flex gap-3" style={{ flexWrap: 'wrap', alignItems: 'center' }}>
            <input
              className="form-input"
              style={{ maxWidth: 260, padding: '8px 12px', fontSize: 13 }}
              placeholder="🔍 Search by customer, claim #, policy..."
              value={search}
              onChange={e => setSearch(e.target.value)}
            />

            <select
              className="form-select"
              style={{ maxWidth: 170, padding: '8px 32px 8px 12px', fontSize: 13 }}
              value={filter}
              onChange={e => setFilter(e.target.value)}
            >
              <option value="all">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="analyzed">Analyzed</option>
              <option value="under_review">Under Review</option>
              <option value="flagged">Flagged</option>
              <option value="pending_info">More Info Needed</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="escalated">Escalated</option>
            </select>

            <select
              className="form-select"
              style={{ maxWidth: 160, padding: '8px 32px 8px 12px', fontSize: 13 }}
              value={typeFilter}
              onChange={e => setTypeFilter(e.target.value)}
            >
              <option value="all">All Types</option>
              <option value="Health">🏥 Health</option>
              <option value="Motor">🚗 Motor</option>
              <option value="Travel">✈️ Travel</option>
              <option value="Property">🏠 Property</option>
            </select>

            <span style={{ color: 'var(--text-muted)', fontSize: 13, marginLeft: 'auto' }}>
              {filtered.length} result{filtered.length !== 1 ? 's' : ''}
            </span>
          </div>
        </div>

        <div className="card" style={{ padding: 0 }}>
          {loading ? (
            <Spinner label="Loading claims..." />
          ) : error ? (
            <div className="loading-overlay">
              <div>❌ {error}</div>
              <button className="btn btn-primary btn-sm" onClick={loadClaims}>Retry</button>
            </div>
          ) : filtered.length === 0 ? (
            <div style={{ padding: 28 }}>
              <EmptyState
                icon="📋"
                title="No claims matching filter"
                subtitle={search || filter !== 'all' ? 'Try adjusting your search or status filter.' : 'No claims have been filed yet.'}
                action={!search && filter === 'all' && (
                  <button className="btn btn-primary btn-sm" onClick={() => onNavigate('new-claim')}>
                    ➕ New Claim
                  </button>
                )}
              />
            </div>
          ) : (
            <div className="table-container">
              <table className="claims-table">
                <thead>
                  <tr>
                    <th>Claim #</th>
                    <th>Customer & Policy</th>
                    <th>Type & Category</th>
                    <th>Incident Date</th>
                    <th>Claimed</th>
                    <th>Est. / Approved Payout</th>
                    <th>Risk</th>
                    <th>Status</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map(c => (
                    <tr key={c.id} style={{ cursor: 'pointer' }} onClick={() => onNavigate('claim-detail', c.id)}>
                      <td style={{ fontFamily: 'JetBrains Mono', fontSize: 12, fontWeight: 700 }}>{c.claim_number}</td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{c.customer_name}</div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono' }}>
                          {c.policy_number || '—'}
                        </div>
                      </td>
                      <td>
                        <InsuranceBadge type={c.insurance_type} />
                        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>{c.claim_category}</div>
                      </td>
                      <td style={{ fontSize: 12 }}>{formatDate(c.incident_date)}</td>
                      <td style={{ fontWeight: 600 }}>{formatCurrency(c.claimed_amount)}</td>
                      <td style={{ fontWeight: 700, color: c.is_outdated ? 'var(--warning)' : 'var(--success)' }}>
                        {c.is_outdated ? 'Re-analyze' : formatCurrency(c.approved_payout ?? c.estimated_payout ?? 0)}
                      </td>
                      <td><RiskBadge level={c.risk_level || 'low'} /></td>
                      <td><StatusBadge status={c.status} /></td>
                      <td>
                        <button type="button" className="btn btn-secondary btn-xs">Open →</button>
                      </td>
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
