import { useState, useEffect } from 'react';
import { api, authStorage } from '../services/api';
import { toast } from './ui/UIComponents';

export function LoginView({ onAuthenticated }) {
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [demoAccounts, setDemoAccounts] = useState([]);
  const [securityNotice, setSecurityNotice] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    api.getDemoAccounts()
      .then(res => {
        setDemoAccounts(res.data?.accounts || []);
        setSecurityNotice(res.data?.security_notice || '');
      })
      .catch(() => {
        setDemoAccounts([
          { username: 'customer', role: 'customer', full_name: 'Demo Customer [DEMO]', hint: 'All 4 demo policies assigned' },
          { username: 'ananya', role: 'customer', full_name: 'Ananya Deshmukh [DEMO]', hint: 'Health policyholder' },
          { username: 'officer', role: 'officer', full_name: 'Senior Claims Officer [DEMO]', hint: 'Policy setup, review & settlement' },
        ]);
      });
  }, []);

  const handleQuickFill = (acc) => {
    setMode('login');
    setUsername(acc.username);
    setPassword(acc.role === 'officer' ? 'Officer@2026' : 'Customer@2026');
    setError('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      let res;
      if (mode === 'login') {
        res = await api.login(username.trim(), password);
      } else {
        res = await api.register({
          username: username.trim(),
          full_name: fullName.trim(),
          email: email.trim(),
          password,
        });
      }
      const { token, user } = res.data || {};
      authStorage.setSession(token, user);
      toast(`Welcome, ${user.full_name}`, 'success');
      onAuthenticated(user);
    } catch (err) {
      setError(err.message || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      padding: 24,
      background: 'var(--bg-primary)',
    }}>
      <div style={{
        width: '100%',
        maxWidth: 940,
        display: 'grid',
        gridTemplateColumns: '1.05fr 0.95fr',
        gap: 24,
        alignItems: 'stretch',
      }}>
        {/* Left: Product Overview & Quick Demo Sign-In */}
        <div className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', padding: 28 }}>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 18 }}>
              <div className="logo-icon" style={{ width: 44, height: 44, fontSize: 22 }}>🛡️</div>
              <div>
                <h1 style={{ fontSize: 22, fontWeight: 800, margin: 0 }}>InsurAI Claims Portal</h1>
                <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                  Automated Insurance Claims, Document Reading & Officer Underwriting
                </div>
              </div>
            </div>

            <div style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.6, marginBottom: 20 }}>
              Submit claims in 3 guided steps with automatic bill reading and reimbursement estimation, or sign in as an Insurance Officer to manage policies, verify bills, and settle claims atomically.
            </div>

            <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: 10 }}>
              Educational Demo Accounts (Click to Fill)
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {demoAccounts.map(acc => (
                <button
                  key={acc.username}
                  type="button"
                  onClick={() => handleQuickFill(acc)}
                  style={{
                    textAlign: 'left',
                    padding: '12px 14px',
                    borderRadius: 'var(--radius-sm)',
                    border: '1px solid var(--border-color)',
                    background: username === acc.username ? 'rgba(99, 102, 241, 0.12)' : 'var(--bg-elevated)',
                    cursor: 'pointer',
                    color: 'var(--text-primary)',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 10,
                  }}
                >
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 700 }}>
                      {acc.role === 'officer' ? '🏛️' : '👤'} {acc.full_name}
                    </div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>
                      {acc.hint} · User: <code>{acc.username}</code>
                    </div>
                  </div>
                  <span className={`badge ${acc.role === 'officer' ? 'badge-warning' : 'badge-info'}`}>
                    {acc.role.toUpperCase()}
                  </span>
                </button>
              ))}
            </div>
          </div>

          <div style={{
            marginTop: 20,
            padding: 12,
            borderRadius: 'var(--radius-sm)',
            background: 'var(--bg-elevated)',
            fontSize: 11,
            color: 'var(--text-muted)',
            lineHeight: 1.5,
          }}>
            🔒 {securityNotice || 'Passwords are stored as salted hashes in SQLite. Role permissions are strictly enforced on every backend route.'}
          </div>
        </div>

        {/* Right: Sign-In / Registration Card */}
        <div className="card" style={{ padding: 28 }}>
          <div style={{ display: 'flex', gap: 8, marginBottom: 22 }}>
            <button
              type="button"
              className={`btn btn-sm ${mode === 'login' ? 'btn-primary' : 'btn-secondary'}`}
              style={{ flex: 1 }}
              onClick={() => { setMode('login'); setError(''); }}
            >
              Sign In
            </button>
            <button
              type="button"
              className={`btn btn-sm ${mode === 'register' ? 'btn-primary' : 'btn-secondary'}`}
              style={{ flex: 1 }}
              onClick={() => { setMode('register'); setError(''); }}
            >
              New Customer Account
            </button>
          </div>

          <h2 style={{ fontSize: 18, fontWeight: 700, marginBottom: 6 }}>
            {mode === 'login' ? 'Sign In to Portal' : 'Create Customer Account'}
          </h2>
          <p style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 18 }}>
            {mode === 'login'
              ? 'Enter your credentials or select one of the demo accounts on the left.'
              : 'Self-registration creates a Customer portal account. Officer accounts are restricted.'}
          </p>

          {error && (
            <div className="alert error" style={{ marginBottom: 14, padding: '10px 12px', fontSize: 12 }}>
              ❌ {error}
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            {mode === 'register' && (
              <>
                <div className="form-group">
                  <label className="form-label">Full Name *</label>
                  <input
                    className="form-input"
                    value={fullName}
                    onChange={e => setFullName(e.target.value)}
                    placeholder="e.g. Meera Kulkarni"
                    required
                  />
                </div>
                <div className="form-group">
                  <label className="form-label">Email Address</label>
                  <input
                    className="form-input"
                    type="email"
                    value={email}
                    onChange={e => setEmail(e.target.value)}
                    placeholder="meera@example.com"
                  />
                </div>
              </>
            )}

            <div className="form-group">
              <label className="form-label">Username *</label>
              <input
                className="form-input"
                value={username}
                onChange={e => setUsername(e.target.value)}
                placeholder="customer or officer"
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label">Password *</label>
              <input
                className="form-input"
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                required
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={loading} style={{ marginTop: 6 }}>
              {loading ? 'Signing in...' : mode === 'login' ? 'Sign In →' : 'Create Account →'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
