// API service — uses relative same-origin /api paths in production & Vite dev proxy locally
const BASE_URL = '/api';

const OP_KEY_STORAGE = 'insurai_operator_key';

export const operatorKeyStorage = {
  get: () => {
    try {
      return sessionStorage.getItem(OP_KEY_STORAGE) || '';
    } catch {
      return '';
    }
  },
  set: (key) => {
    try {
      if (key) sessionStorage.setItem(OP_KEY_STORAGE, key.trim());
      else sessionStorage.removeItem(OP_KEY_STORAGE);
    } catch { /* ignore */ }
  },
  clear: () => {
    try {
      sessionStorage.removeItem(OP_KEY_STORAGE);
    } catch { /* ignore */ }
  },
};

async function request(method, path, body = null, isFormData = false) {
  const headers = isFormData ? {} : { 'Content-Type': 'application/json' };
  const opKey = operatorKeyStorage.get();
  if (opKey) {
    headers['X-Operator-Key'] = opKey;
  }

  const opts = { method, headers };
  if (body) {
    opts.body = isFormData ? body : JSON.stringify(body);
  }
  const res = await fetch(`${BASE_URL}${path}`, opts);
  let data = {};
  try {
    data = await res.json();
  } catch {
    data = { error: `HTTP ${res.status}` };
  }
  if (!res.ok) {
    if (res.status === 401 && data.code === 'operator_key_required') {
      window.dispatchEvent(new CustomEvent('insurai:operator-key-required', { detail: data }));
    }
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.details = data.details;
    err.code = data.code;
    err.statusCode = res.status;
    throw err;
  }
  return data;
}

export const api = {
  // System, OCR, ML & Optional Gemini
  health: () => request('GET', '/health'),
  getOcrStatus: () => request('GET', '/ocr/status'),
  getTaxonomy: () => request('GET', '/taxonomy'),
  getAgents: () => request('GET', '/agents'),
  getGeminiStatus: () => request('GET', '/gemini/status'),
  testGemini: () => request('POST', '/gemini/test'),

  // Local Supervised ML endpoints
  getMlStatus: () => request('GET', '/ml/status'),
  getMlMetrics: () => request('GET', '/ml/metrics'),
  predictMl: (description, insurance_type = '') =>
    request('POST', '/ml/predict', { description, insurance_type }),
  confusionMatrixUrl: () => `${BASE_URL}/ml/confusion-matrix`,

  // Document Extraction
  extractDocuments: (formData) => request('POST', '/documents/extract', formData, true),

  // Dashboard & Claims
  getDashboardStats: () => request('GET', '/dashboard/stats'),
  getClaims: () => request('GET', '/claims'),
  getClaim: (id) => request('GET', `/claims/${id}`),
  previewPayout: (payload) => request('POST', '/claims/preview-payout', payload),
  createClaim: (payload, isFormData = false) =>
    request('POST', '/claims', payload, isFormData),
  analyzeClaim: (id) => request('POST', `/claims/${id}/analyze`),
  reviewClaim: (id, decision, notes, officer_name = 'Demo Operator', approved_payout = null) =>
    request('POST', `/claims/${id}/review`, { decision, notes, officer_name, approved_payout }),
  submitReview: (id, payload) => request('POST', `/claims/${id}/review`, payload),
  verifyDocument: (claimId, docId, status = 'verified_by_officer') =>
    request('POST', `/claims/${claimId}/documents/${docId}/verify`, { status }),
  settleClaim: (id, payload) => request('POST', `/claims/${id}/settle`, payload),
  reverseSettlement: (id, payload) => request('POST', `/claims/${id}/reverse-settlement`, payload),
  updateClaim: (id, updates) => request('PUT', `/claims/${id}`, updates),
  uploadClaimDocuments: (id, formData) => request('POST', `/claims/${id}/documents`, formData, true),
  deleteClaimDocument: (id, docId) => request('DELETE', `/claims/${id}/documents/${docId}`),
  reopenClaim: (id, reason) => request('POST', `/claims/${id}/reopen`, { reason }),
  getClaimAudits: (id) => request('GET', `/claims/${id}/audits`),
  getClaimHistory: (id) => request('GET', `/claims/${id}/history`),

  // Policies
  getPolicies: () => request('GET', '/policies'),
  getPolicy: (policyNumber) => request('GET', `/policies/${policyNumber}`),
  createPolicy: (policyData) => request('POST', '/policies', policyData),
  updatePolicy: (policyNumber, policyData) => request('PUT', `/policies/${policyNumber}`, policyData),
  parsePolicyPdf: (formData) => request('POST', '/policies/parse-pdf', formData, true),

  // Database Inspector
  getDatabaseInfo: () => request('GET', '/database/info'),
  getTableData: (tableName, limit = 50, offset = 0) =>
    request('GET', `/database/table/${tableName}?limit=${limit}&offset=${offset}`),
};
