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
import { ToastContainer } from './components/ui/UIComponents';
import { api } from './services/api';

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
        {renderPage()}
      </main>
      <ToastContainer />
    </div>
  );
}
