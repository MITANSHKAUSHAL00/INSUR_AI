import { useState, useEffect, useCallback } from 'react';
import { Sidebar } from './components/Sidebar';
import { Dashboard } from './components/Dashboard';
import { ClaimsList } from './components/ClaimsList';
import { NewClaimForm } from './components/NewClaimForm';
import { ClaimDetail } from './components/ClaimDetail';
import { PoliciesView } from './components/PoliciesView';
import { MlModelDashboard } from './components/MlModelDashboard';
import { MultiAgentEngine } from './components/MultiAgentEngine';
import { DatabaseView } from './components/DatabaseView';
import { ToastContainer, toast } from './components/ui/UIComponents';
import { api, operatorKeyStorage } from './services/api';

const VALID_PAGES = [
  'dashboard',
  'new-claim',
  'claims',
  'policies',
  'ml-model',
  'agents',
  'database',
];

export default function App() {
  const [currentPage, setCurrentPage] = useState('dashboard');
  const [selectedClaimId, setSelectedClaimId] = useState(null);
  const [preselectedPolicy, setPreselectedPolicy] = useState('');
  const [claimCount, setClaimCount] = useState(0);
  const [healthInfo, setHealthInfo] = useState(null);

  // Minimal inline Operator Access Key dialog for hosted administrative actions only
  const [showKeyModal, setShowKeyModal] = useState(false);
  const [keyInput, setKeyInput] = useState('');

  const refreshClaimCount = useCallback(async () => {
    try {
      const res = await api.getClaims();
      setClaimCount(res.data?.total || 0);
    } catch { /* silent */ }
  }, []);

  const parseRouteFromHash = useCallback(() => {
    const hash = window.location.hash.replace(/^#\/?/, '').trim();
    if (!hash) return { page: 'dashboard', claimId: null };

    const parts = hash.split('/');
    const root = parts[0];
    const param = parts[1];

    if ((root === 'claims' || root === 'claim-detail') && param) {
      return { page: 'claim-detail', claimId: Number(param) };
    }
    if (VALID_PAGES.includes(root)) {
      return { page: root, claimId: param ? Number(param) : null };
    }
    return { page: 'dashboard', claimId: null };
  }, []);

  useEffect(() => {
    const onOpKeyRequired = () => {
      setShowKeyModal(true);
    };
    window.addEventListener('insurai:operator-key-required', onOpKeyRequired);
    return () => window.removeEventListener('insurai:operator-key-required', onOpKeyRequired);
  }, []);

  useEffect(() => {
    const handleHashChange = () => {
      const { page, claimId } = parseRouteFromHash();
      setCurrentPage(page);
      if (claimId != null) setSelectedClaimId(claimId);
    };

    const initial = parseRouteFromHash();
    setCurrentPage(initial.page);
    if (initial.claimId != null) setSelectedClaimId(initial.claimId);

    window.addEventListener('hashchange', handleHashChange);
    window.addEventListener('popstate', handleHashChange);
    refreshClaimCount();
    api.health().then(r => setHealthInfo(r.data || null)).catch(() => {});

    return () => {
      window.removeEventListener('hashchange', handleHashChange);
      window.removeEventListener('popstate', handleHashChange);
    };
  }, [parseRouteFromHash, refreshClaimCount]);

  const navigate = (page, param = null) => {
    setCurrentPage(page);
    if (page === 'new-claim' && typeof param === 'string') {
      setPreselectedPolicy(param);
    } else if (param != null && typeof param === 'number') {
      setSelectedClaimId(param);
    }

    if (page === 'claim-detail' && param != null) {
      window.location.hash = `#/claims/${param}`;
    } else if (page === 'agents' && param != null) {
      window.location.hash = `#/agents/${param}`;
    } else {
      window.location.hash = `#/${page}`;
    }

    if (page === 'claims' || page === 'dashboard') {
      refreshClaimCount();
    }
  };

  const handleSaveOperatorKey = (e) => {
    e.preventDefault();
    operatorKeyStorage.set(keyInput);
    setShowKeyModal(false);
    setKeyInput('');
    toast('Operator key saved in browser session. Retry your action.', 'success');
  };

  const renderPage = () => {
    switch (currentPage) {
      case 'dashboard':
        return <Dashboard onNavigate={navigate} />;
      case 'new-claim':
        return (
          <NewClaimForm
            initialPolicyNumber={preselectedPolicy}
            onNavigate={navigate}
            onSubmitted={refreshClaimCount}
          />
        );
      case 'claims':
        return <ClaimsList onNavigate={navigate} />;
      case 'policies':
        return <PoliciesView onNavigate={navigate} />;
      case 'ml-model':
        return <MlModelDashboard />;
      case 'agents':
        return <MultiAgentEngine initialClaimId={selectedClaimId} onNavigate={navigate} />;
      case 'database':
        return <DatabaseView onNavigate={navigate} />;
      case 'claim-detail':
        return <ClaimDetail claimId={selectedClaimId} onNavigate={navigate} />;
      default:
        return <Dashboard onNavigate={navigate} />;
    }
  };

  return (
    <div className="app-layout">
      <Sidebar
        currentPage={currentPage}
        onNavigate={navigate}
        claimCount={claimCount}
      />
      <main className="main-content">
        {healthInfo?.ephemeral_storage && (
          <div style={{
            padding: '8px 20px',
            background: 'rgba(245, 158, 11, 0.14)',
            borderBottom: '1px solid rgba(245, 158, 11, 0.35)',
            color: 'var(--text-secondary)',
            fontSize: 12,
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 12,
            flexWrap: 'wrap',
          }}>
            <span>
              ⚠️ <strong>Hosted Temporary Demo (`/tmp` Storage):</strong> Claim edits, uploaded documents, and approvals live in ephemeral serverless storage and may reset across cold starts.
            </span>
            {healthInfo.operator_key_required && (
              <button
                type="button"
                className="btn btn-secondary btn-xs"
                onClick={() => setShowKeyModal(true)}
              >
                {operatorKeyStorage.get() ? '🔑 Operator Unlocked' : '🔒 Unlock Operator Actions'}
              </button>
            )}
          </div>
        )}
        {renderPage()}
      </main>

      {showKeyModal && (
        <div className="modal-backdrop" onClick={() => setShowKeyModal(false)}>
          <div className="modal-content" style={{ maxWidth: 420, width: '92%' }} onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h3>🔐 Operator Access Key</h3>
              <button className="modal-close" onClick={() => setShowKeyModal(false)}>✕</button>
            </div>
            <p style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 12 }}>
              In hosted cloud mode, administrative operations (policy editing, claim approval/settlement, and SQLite table inspection) require your configured <code>INSURAI_OPERATOR_KEY</code>.
            </p>
            <form onSubmit={handleSaveOperatorKey}>
              <div className="form-group">
                <label className="form-label">Operator Key</label>
                <input
                  type="password"
                  className="form-input"
                  value={keyInput}
                  onChange={e => setKeyInput(e.target.value)}
                  placeholder="Enter INSURAI_OPERATOR_KEY"
                  required
                />
              </div>
              <div className="modal-footer flex justify-end gap-2" style={{ marginTop: 14 }}>
                <button type="button" className="btn btn-ghost" onClick={() => setShowKeyModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Unlock Session</button>
              </div>
            </form>
          </div>
        </div>
      )}

      <ToastContainer />
    </div>
  );
}
