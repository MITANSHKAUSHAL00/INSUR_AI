import { useState, useEffect } from 'react';
import { api } from '../services/api';
import { toast } from './ui/UIComponents';

export function Sidebar({ currentPage, onNavigate, claimCount }) {
  const [sys, setSys] = useState({
    mlReady: false,
    mlAlgo: '',
    agentCount: 7,
    ocrReady: false,
    geminiLabel: 'Checking...',
    geminiConnected: false,
  });
  const [testing, setTesting] = useState(false);

  const fetchStatus = () => {
    api.health().then(res => {
      const d = res.data || {};
      setSys({
        mlReady: Boolean(d.ml_ready),
        mlAlgo: d.ml_status?.algorithm || 'MultinomialNB',
        agentCount: d.agent_count ?? 7,
        ocrReady: Boolean(d.ocr_status?.ocr_ready),
        geminiLabel: d.gemini_status_label || (d.gemini_available ? 'Optional AI Ready' : 'Offline Local Mode'),
        geminiConnected: d.gemini_status === 'connected',
      });
    }).catch(() => {
      setSys(prev => ({ ...prev, geminiLabel: 'Backend Offline' }));
    });
  };

  useEffect(() => { fetchStatus(); }, []);

  const handleTestGemini = async () => {
    if (testing) return;
    setTesting(true);
    try {
      const res = await api.testGemini();
      const d = res.data || {};
      setSys(prev => ({
        ...prev,
        geminiLabel: d.status_label || (res.success ? 'Connected' : 'Disabled'),
        geminiConnected: Boolean(res.success),
      }));
      toast(
        res.success ? 'Optional Gemini API connected (core workflow remains local)' : 'Gemini disabled/unavailable — local workflow unaffected',
        res.success ? 'success' : 'info'
      );
    } catch (e) {
      toast(`Gemini check: ${e.message}`, 'warning');
    } finally {
      setTesting(false);
    }
  };

  const navMain = [
    { id: 'dashboard', icon: '📊', label: 'Dashboard' },
    { id: 'new-claim', icon: '➕', label: 'New Claim' },
    { id: 'claims', icon: '📋', label: 'All Claims', badge: claimCount },
    { id: 'policies', icon: '📜', label: 'Policies' },
  ];

  const navTech = [
    { id: 'ml-model', icon: '🧠', label: 'AI Model', pill: sys.mlReady ? 'TRAINED' : 'MISSING', ok: sys.mlReady },
    { id: 'agents', icon: '🤖', label: 'Multi-Agent System', pill: `${sys.agentCount} AGENTS`, ok: true },
    { id: 'database', icon: '🗄️', label: 'Database', pill: 'SQLITE', ok: true },
  ];

  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <div className="logo-badge">
          <div className="logo-icon">🛡️</div>
          <div className="logo-text">
            <h1>InsurAI</h1>
            <span>Localhost Demo Mode</span>
          </div>
        </div>
      </div>

      <nav className="sidebar-nav">
        <div className="nav-section-label">Workspace</div>
        {navMain.map(item => (
          <div
            key={item.id}
            id={`nav-${item.id}`}
            className={`nav-item ${currentPage === item.id ? 'active' : ''}`}
            onClick={() => onNavigate(item.id)}
          >
            <span className="nav-icon">{item.icon}</span>
            <span>{item.label}</span>
            {item.badge != null && item.badge > 0 && (
              <span className="nav-badge">{item.badge}</span>
            )}
          </div>
        ))}

        <div className="nav-section-label" style={{ marginTop: 18 }}>AI & System</div>
        {navTech.map(item => (
          <div
            key={item.id}
            id={`nav-${item.id}`}
            className={`nav-item ${currentPage === item.id ? 'active' : ''}`}
            onClick={() => onNavigate(item.id)}
          >
            <span className="nav-icon">{item.icon}</span>
            <span>{item.label}</span>
            <span style={{
              marginLeft: 'auto',
              fontSize: 10,
              color: item.ok ? 'var(--success)' : 'var(--danger)',
              background: item.ok ? 'var(--success-bg)' : 'var(--danger-bg)',
              padding: '2px 6px',
              borderRadius: 4,
              fontWeight: 600,
            }}>
              {item.pill}
            </span>
          </div>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="ai-mode-badge" style={{ flexDirection: 'column', alignItems: 'stretch', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <div className="ai-mode-dot" style={{ backgroundColor: sys.mlReady ? 'var(--success)' : 'var(--danger)' }} />
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-primary)' }}>
                {sys.mlReady ? 'Local ML Ready' : 'ML Artifacts Missing'}
              </div>
              <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                {sys.mlAlgo} · Decimal/Paise Math
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 10, color: 'var(--text-muted)' }}>
            <span>{sys.ocrReady ? '🟢 PDF + OCR' : '🟡 Text PDF Ready'}</span>
            <button
              type="button"
              className="btn btn-ghost btn-xs"
              style={{ fontSize: 10, padding: '2px 6px' }}
              onClick={handleTestGemini}
              disabled={testing}
              title={sys.geminiLabel}
            >
              {testing ? '...' : sys.geminiConnected ? '✨ Gemini On' : '🔌 Offline Safe'}
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
}
