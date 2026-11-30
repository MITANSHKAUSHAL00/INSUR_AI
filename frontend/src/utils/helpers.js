// Utility helpers

export function formatCurrency(amount) {
  if (amount == null || isNaN(amount)) return '₹0';
  return '₹' + Number(amount).toLocaleString('en-IN', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  });
}

export function formatDate(dateStr) {
  if (!dateStr) return '—';
  try {
    const d = new Date(dateStr);
    return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
  } catch { return dateStr; }
}

export function formatDateTime(dateStr) {
  if (!dateStr) return '—';
  try {
    const d = new Date(dateStr);
    return d.toLocaleString('en-IN', {
      day: '2-digit', month: 'short', year: 'numeric',
      hour: '2-digit', minute: '2-digit'
    });
  } catch { return dateStr; }
}

export function formatFileSize(bytes) {
  if (!bytes) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

export function getStatusLabel(status) {
  const map = {
    pending: 'Pending',
    analyzed: 'Analyzed',
    approved: 'Approved',
    rejected: 'Rejected',
    flagged: 'Flagged',
    under_review: 'Under Review',
    escalated: 'Escalated',
    pending_info: 'Pending Info',
  };
  return map[status] || status;
}

export function getInsuranceEmoji(type) {
  const map = { Health: '🏥', Motor: '🚗', Travel: '✈️', Property: '🏠' };
  return map[type] || '📋';
}

export function getDecisionIcon(decision) {
  const map = { approve: '✅', reject: '❌', review: '⚠️', escalate: '📤', request_more_info: 'ℹ️' };
  return map[decision] || '📋';
}

export function getRiskColor(level) {
  const map = { low: 'success', medium: 'warning', high: 'danger' };
  return map[level] || 'unknown';
}

export function getReasonType(reason) {
  if (reason.startsWith('✅')) return 'positive';
  if (reason.startsWith('❌')) return 'negative';
  if (reason.startsWith('⚠️')) return 'neutral';
  return 'info';
}
