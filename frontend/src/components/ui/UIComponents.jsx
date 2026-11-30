import { useEffect, useState } from 'react';

let _addToast = null;

export function ToastContainer() {
  const [toasts, setToasts] = useState([]);

  useEffect(() => {
    _addToast = (toastItem) => {
      const id = Date.now() + Math.random();
      setToasts(prev => [...prev, { ...toastItem, id }]);
      setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 4500);
    };
    return () => { _addToast = null; };
  }, []);

  return (
    <div className="toast-container">
      {toasts.map(t => (
        <div key={t.id} className={`toast ${t.type || ''}`}>
          <span style={{ fontSize: '18px' }}>
            {t.type === 'success' ? '✅' : t.type === 'error' ? '❌' : t.type === 'warning' ? '⚠️' : 'ℹ️'}
          </span>
          <span>{t.message}</span>
        </div>
      ))}
    </div>
  );
}

export function toast(message, type = 'info') {
  if (_addToast) _addToast({ message, type });
}

export function StatusBadge({ status }) {
  const statusLabel = {
    pending: 'Pending',
    analyzed: 'Analyzed',
    approved: 'Approved',
    rejected: 'Rejected',
    flagged: 'Flagged',
    under_review: 'Under Review',
    escalated: 'Escalated',
    pending_info: 'Pending Info',
    reopened: 'Reopened',
    settled: 'Settled',
  };

  return (
    <span className={`badge badge-${status}`}>
      {statusLabel[status] || status}
    </span>
  );
}

export function RiskBadge({ level }) {
  const icons = { low: '🟢', medium: '🟡', high: '🔴', unknown: '⚪' };
  return (
    <span className={`badge badge-${level || 'unknown'}`}>
      {icons[level] || '⚪'} {(level || 'unknown').toUpperCase()}
    </span>
  );
}

export function InsuranceBadge({ type }) {
  const icons = { Health: '🏥', Motor: '🚗', Travel: '✈️', Property: '🏠' };
  return (
    <span className={`badge badge-${type?.toLowerCase()}`}>
      {icons[type] || '📋'} {type}
    </span>
  );
}

export function CoverageBadge({ outcome }) {
  const styles = {
    'COVERED': { bg: 'var(--success-bg)', color: 'var(--success)' },
    'PARTIALLY COVERED': { bg: 'var(--warning-bg)', color: 'var(--warning)' },
    'NOT COVERED': { bg: 'var(--danger-bg)', color: 'var(--danger)' },
    'NEEDS MORE INFORMATION': { bg: 'var(--info-bg)', color: 'var(--info)' },
  };
  const st = styles[outcome] || styles['NEEDS MORE INFORMATION'];
  return (
    <span className="badge" style={{ background: st.bg, color: st.color, border: `1px solid ${st.color}44`, fontWeight: 700 }}>
      {outcome || 'NEEDS MORE INFORMATION'}
    </span>
  );
}

export function Spinner({ size = 24, label = '' }) {
  return (
    <div className="loading-overlay">
      <div className="spinner" style={{ width: size, height: size }} />
      {label && <span>{label}</span>}
    </div>
  );
}

export function EmptyState({ icon, title, subtitle, action }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">{icon}</div>
      <div className="empty-title">{title}</div>
      {subtitle && <div className="empty-subtitle">{subtitle}</div>}
      {action}
    </div>
  );
}

export function ConfidenceBar({ value }) {
  const pct = Math.round((value || 0) * 100);
  const color = pct >= 70 ? 'var(--success)' : pct >= 45 ? 'var(--warning)' : 'var(--danger)';
  return (
    <div>
      <div className="flex justify-between" style={{ marginBottom: 4 }}>
        <span className="text-xs text-muted">Score</span>
        <span className="text-xs font-bold" style={{ color }}>{pct}%</span>
      </div>
      <div className="progress-bar">
        <div className="progress-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
    </div>
  );
}

export function SectionHeader({ icon, title, subtitle, action }) {
  return (
    <div className="section-header">
      <div className="section-title">
        {icon && <div className="section-title-icon">{icon}</div>}
        <div>
          <div>{title}</div>
          {subtitle && <div className="text-sm text-muted" style={{ fontWeight: 400, marginTop: 2 }}>{subtitle}</div>}
        </div>
      </div>
      {action}
    </div>
  );
}

export function Alert({ type, title, children, icon }) {
  const icons = { success: '✅', warning: '⚠️', danger: '❌', info: 'ℹ️' };
  return (
    <div className={`alert ${type}`}>
      <span className="alert-icon">{icon || icons[type]}</span>
      <div className="alert-content">
        {title && <div className="alert-title">{title}</div>}
        <div>{children}</div>
      </div>
    </div>
  );
}
