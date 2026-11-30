import { useState, useEffect } from 'react';
import { api } from '../services/api';
import { formatCurrency, formatDate } from '../utils/helpers';
import { StatusBadge, RiskBadge, Spinner, Alert, toast } from './ui/UIComponents';

const AGENT_ICONS = {
  classification: '🏷️',
  document: '📄',
  policy: '📜',
  domain: '🔬',
  billing: '💰',
  anomaly: '🚨',
  assessment: '⚖️',
};

const AGENT_ORDER = [
  'classification',
  'document',
  'policy',
  'domain',
  'billing',
  'anomaly',
  'assessment',
];

export function MultiAgentEngine({ initialClaimId, onNavigate }) {
  const [agentsMeta, setAgentsMeta] = useState([]);
  const [claims, setClaims] = useState([]);
  const [selectedClaimId, setSelectedClaimId] = useState(initialClaimId || '');
  const [claimDetail, setClaimDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [activeAgentInspect, setActiveAgentInspect] = useState(null);
  const [statusFilter, setStatusFilter] = useState('all');

  // Load registry agents and claims list
  const loadInitialData = async () => {
    setLoading(true);
    try {
      const [agentsRes, claimsRes] = await Promise.all([
        api.getAgents(),
        api.getClaims(),
      ]);
      const agentsList = agentsRes.data?.agents || [];
      setAgentsMeta(agentsList);

      const claimList = claimsRes.data?.claims || [];
      setClaims(claimList);

      // If initialClaimId is passed or we have claims, select one
      const targetId = initialClaimId || (claimList.length > 0 ? claimList[0].id : null);
      if (targetId) {
        setSelectedClaimId(targetId);
        await loadClaimDetail(targetId);
      }
    } catch (e) {
      toast(`Failed to load engine data: ${e.message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  const loadClaimDetail = async (id) => {
    if (!id) {
      setClaimDetail(null);
      return;
    }
    try {
      const res = await api.getClaim(id);
      setClaimDetail(res.data?.claim || null);
    } catch (e) {
      toast(`Failed to load claim #${id}: ${e.message}`, 'error');
    }
  };

  useEffect(() => {
    loadInitialData();
  }, []);

  const handleClaimChange = async (e) => {
    const val = e.target.value;
    setSelectedClaimId(val);
    if (val) {
      await loadClaimDetail(Number(val));
    } else {
      setClaimDetail(null);
    }
  };

  const handleRunAnalysis = async () => {
    if (!selectedClaimId) {
      toast('Please select a claim to analyze', 'warning');
      return;
    }
    setAnalyzing(true);
    toast('🤖 Orchestrating multi-agent workflow...', 'info');
    try {
      const res = await api.analyzeClaim(selectedClaimId);
      toast(`✅ Multi-Agent pipeline completed (${res.data?.new_status?.toUpperCase()})`, 'success');
      await loadClaimDetail(selectedClaimId);
    } catch (e) {
      toast(`❌ Workflow error: ${e.message}`, 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  if (loading) {
    return <Spinner label="Initializing Multi-Agent Engine..." />;
  }

  const agentResults = claimDetail?.agent_results || {};
  const executionSummary = agentResults._execution_summary || {};
  const executionLog = executionSummary.execution_log || {};
  const hasAnalysis = Object.keys(agentResults).length > 0;

  // Build structured display list for all registered agents in execution sequence
  const displayAgents = AGENT_ORDER.map((id, index) => {
    const meta = agentsMeta.find(a => a.id === id) || {
      id,
      name: id.toUpperCase(),
      purpose: 'Registered verification agent',
      processing_method: 'Deterministic Engine',
      inputs_description: 'Claim submission payload',
      outputs_description: 'Validation decisions and status metrics'
    };

    const res = agentResults[id];
    const execEntry = executionLog[id];

    let state = 'ready'; // ready | running | completed | warning | skipped | failed
    let stateLabel = 'Ready (Not Run Yet)';
    let skipReason = '';

    if (analyzing) {
      state = 'running';
      stateLabel = 'Executing...';
    } else if (res) {
      if (res.status === 'skipped' || execEntry?.status === 'skipped') {
        state = 'skipped';
        stateLabel = 'Skipped';
        skipReason = execEntry?.reason || res.output?.reason || 'Agent preconditions not met for this claim type';
      } else if (res.status === 'failed' || execEntry?.status === 'failed') {
        state = 'failed';
        stateLabel = 'Failed';
      } else if (res.status === 'flagged' || res.status === 'warning') {
        state = 'warning';
        stateLabel = res.status === 'flagged' ? 'Flagged' : 'Warning';
      } else {
        state = 'completed';
        stateLabel = 'Passed';
      }
    }

    return {
      step: index + 1,
      id,
      name: meta.name,
      purpose: meta.purpose,
      processing_method: res?.processing_method || meta.processing_method,
      inputs_description: meta.inputs_description,
      outputs_description: meta.outputs_description,
      state,
      stateLabel,
      skipReason,
      result: res,
      execEntry,
      findings: res?.findings || [],
      execution_time_ms: res?.execution_time_ms ?? null,
      executed_at: res?.executed_at || claimDetail?.updated_at || null,
    };
  });

  const filteredAgents = displayAgents.filter(ag => {
    if (statusFilter === 'all') return true;
    if (statusFilter === 'completed') return ag.state === 'completed';
    if (statusFilter === 'warning') return ag.state === 'warning' || ag.state === 'failed';
    if (statusFilter === 'skipped') return ag.state === 'skipped';
    if (statusFilter === 'ready') return ag.state === 'ready';
    return true;
  });

  const executedCount = displayAgents.filter(a => a.state === 'completed' || a.state === 'warning').length;
  const skippedCount = displayAgents.filter(a => a.state === 'skipped').length;
  const failedCount = displayAgents.filter(a => a.state === 'failed').length;

  return (
    <div>
      {/* Top Header */}
      <div className="top-header">
        <div className="page-title-area">
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <h2>Multi-Agent Workflow Engine</h2>
            <span style={{
              background: 'rgba(16,185,129,0.15)',
              color: 'var(--success)',
              border: '1px solid rgba(16,185,129,0.3)',
              padding: '3px 10px',
              borderRadius: 12,
              fontSize: 12,
              fontWeight: 700
            }}>
              {agentsMeta.length} AGENTS REGISTERED
            </span>
          </div>
          <p>Autonomous sequential agent pipeline coordinated by Main Controller with conditional rule branching</p>
        </div>

        <div className="header-actions">
          <button className="btn btn-secondary btn-sm" onClick={() => loadClaimDetail(selectedClaimId)}>
            🔄 Refresh State
          </button>
          {selectedClaimId && (
            <button
              id="view-claim-detail-btn"
              className="btn btn-ghost btn-sm"
              onClick={() => onNavigate('claim-detail', selectedClaimId)}
            >
              Open Claim #{selectedClaimId} →
            </button>
          )}
        </div>
      </div>

      <div className="page-container">
        {/* Controls Card: Claim Selection & Analysis Dispatcher */}
        <div className="card" style={{ marginBottom: 24, padding: 20 }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 20, alignItems: 'center' }}>
            <div>
              <label style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-secondary)', display: 'block', marginBottom: 8 }}>
                🎯 Target Insurance Claim for Multi-Agent Orchestration:
              </label>
              <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                <select
                  id="claim-selector"
                  className="form-select"
                  style={{ minWidth: 340, fontSize: 13 }}
                  value={selectedClaimId || ''}
                  onChange={handleClaimChange}
                  disabled={analyzing}
                >
                  <option value="">-- Choose a claim to inspect or analyze --</option>
                  {claims.map(c => (
                    <option key={c.id} value={c.id}>
                      {c.claim_number} — {c.customer_name} ({c.insurance_type} · {formatCurrency(c.claimed_amount)}) [{c.status}]
                    </option>
                  ))}
                </select>

                {claimDetail && (
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                    <StatusBadge status={claimDetail.status} />
                    <RiskBadge level={claimDetail.risk_level} />
                  </div>
                )}
              </div>
            </div>

            <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
              <button
                id="run-multi-agent-pipeline-btn"
                className={`btn btn-primary ${analyzing ? 'btn-loading' : ''}`}
                onClick={handleRunAnalysis}
                disabled={analyzing || !selectedClaimId}
                style={{ padding: '10px 20px', fontSize: 13, fontWeight: 700 }}
              >
                {analyzing ? '🤖 Orchestrating Agents...' : '⚡ Run Multi-Agent Analysis'}
              </button>
            </div>
          </div>

          {/* Claim Summary Strip */}
          {claimDetail ? (
            <div style={{
              marginTop: 18,
              paddingTop: 16,
              borderTop: '1px solid var(--border-color)',
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
              gap: 16,
              fontSize: 12
            }}>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Claimant:</span>{' '}
                <strong style={{ color: 'var(--text-primary)' }}>{claimDetail.customer_name}</strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Policy:</span>{' '}
                <strong style={{ color: 'var(--text-primary)' }}>{claimDetail.policy_number}</strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Line of Business:</span>{' '}
                <strong style={{ color: 'var(--text-primary)' }}>{claimDetail.insurance_type} ({claimDetail.claim_category})</strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Claimed Amount:</span>{' '}
                <strong style={{ color: 'var(--text-primary)' }}>{formatCurrency(claimDetail.claimed_amount)}</strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Uploaded Docs:</span>{' '}
                <strong style={{ color: 'var(--text-primary)' }}>{claimDetail.documents?.length || 0} file(s)</strong>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Pipeline Execution:</span>{' '}
                <strong style={{ color: hasAnalysis ? 'var(--success)' : 'var(--warning)' }}>
                  {hasAnalysis ? `${executedCount} Executed, ${skippedCount} Skipped, ${failedCount} Failed` : 'Not run yet'}
                </strong>
              </div>
            </div>
          ) : (
            <div style={{ marginTop: 14, color: 'var(--text-muted)', fontSize: 13 }}>
              ℹ️ Select a claim above to run or review the autonomous multi-agent pipeline.
            </div>
          )}
        </div>

        {/* Workflow Diagram & Filter Bar */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--text-secondary)' }}>
              Orchestrated Pipeline (7 Deterministic & AI Agents)
            </span>
          </div>

          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Filter Agent State:</span>
            <select
              className="form-select"
              style={{ padding: '4px 28px 4px 10px', fontSize: 12, width: 140 }}
              value={statusFilter}
              onChange={e => setStatusFilter(e.target.value)}
            >
              <option value="all">All Agents (7)</option>
              <option value="completed">Completed / Passed</option>
              <option value="warning">Flagged / Warning</option>
              <option value="skipped">Skipped</option>
              <option value="ready">Ready / Not Run</option>
            </select>
          </div>
        </div>

        {/* 7 Agent Cards Grid */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {filteredAgents.map(ag => {
            const isClickable = true;
            return (
              <div
                key={ag.id}
                id={`agent-card-${ag.id}`}
                className="card"
                onClick={() => setActiveAgentInspect(ag)}
                style={{
                  cursor: 'pointer',
                  border: ag.state === 'running' ? '1px solid var(--primary)' :
                          ag.state === 'completed' ? '1px solid rgba(16,185,129,0.3)' :
                          ag.state === 'warning' ? '1px solid rgba(245,158,11,0.4)' :
                          ag.state === 'skipped' ? '1px dashed rgba(148,163,184,0.3)' :
                          '1px solid var(--border-color)',
                  background: ag.state === 'running' ? 'rgba(59,130,246,0.05)' :
                              ag.state === 'skipped' ? 'rgba(255,255,255,0.01)' :
                              'var(--bg-card)',
                  transition: 'all 0.15s ease',
                  padding: '18px 20px',
                }}
              >
                <div style={{ display: 'grid', gridTemplateColumns: '44px 1fr auto', gap: 16, alignItems: 'start' }}>
                  {/* Step & Icon */}
                  <div style={{
                    width: 44,
                    height: 44,
                    borderRadius: 10,
                    background: ag.state === 'completed' ? 'rgba(16,185,129,0.15)' :
                                ag.state === 'warning' ? 'rgba(245,158,11,0.15)' :
                                ag.state === 'skipped' ? 'rgba(148,163,184,0.1)' :
                                'var(--bg-elevated)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 22,
                    border: '1px solid var(--border-color)'
                  }}>
                    {AGENT_ICONS[ag.id] || '🤖'}
                  </div>

                  {/* Agent Info & Content */}
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4, flexWrap: 'wrap' }}>
                      <span style={{
                        fontSize: 11,
                        fontFamily: 'JetBrains Mono',
                        color: 'var(--text-muted)',
                        background: 'var(--bg-elevated)',
                        padding: '1px 6px',
                        borderRadius: 4
                      }}>
                        STEP {ag.step}
                      </span>
                      <h3 style={{ fontSize: 16, fontWeight: 700, margin: 0, color: 'var(--text-primary)' }}>
                        {ag.name}
                      </h3>

                      {/* Processing Method Badge */}
                      <span style={{
                        fontSize: 10,
                        fontWeight: 700,
                        padding: '2px 8px',
                        borderRadius: 4,
                        background: ag.processing_method?.includes('AI') ? 'rgba(139,92,246,0.15)' : 'rgba(59,130,246,0.15)',
                        color: ag.processing_method?.includes('AI') ? '#a78bfa' : '#60a5fa',
                        border: '1px solid rgba(255,255,255,0.08)'
                      }}>
                        ⚙️ {ag.processing_method}
                      </span>
                    </div>

                    <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 12 }}>
                      {ag.purpose}
                    </p>

                    {/* Inputs and Outputs Summary */}
                    <div style={{
                      display: 'grid',
                      gridTemplateColumns: '1fr 1fr',
                      gap: 14,
                      background: 'rgba(0,0,0,0.2)',
                      padding: '10px 14px',
                      borderRadius: 'var(--radius-sm)',
                      fontSize: 12,
                      marginBottom: ag.findings.length > 0 || ag.skipReason ? 12 : 0
                    }}>
                      <div>
                        <span style={{ color: 'var(--text-muted)', fontWeight: 600 }}>📥 Inputs:</span>{' '}
                        <span style={{ color: 'var(--text-secondary)' }}>{ag.inputs_description}</span>
                      </div>
                      <div>
                        <span style={{ color: 'var(--text-muted)', fontWeight: 600 }}>📤 Outputs:</span>{' '}
                        <span style={{ color: 'var(--text-secondary)' }}>{ag.outputs_description}</span>
                      </div>
                    </div>

                    {/* Live Findings / Evidence */}
                    {ag.findings.length > 0 && (
                      <div style={{ marginTop: 10 }}>
                        <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', marginBottom: 6, textTransform: 'uppercase' }}>
                          Key Findings & Evidence:
                        </div>
                        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: 'var(--text-primary)', lineHeight: 1.6 }}>
                          {ag.findings.slice(0, 3).map((f, i) => (
                            <li key={i}>{f}</li>
                          ))}
                          {ag.findings.length > 3 && (
                            <li style={{ color: 'var(--primary-light)', listStyle: 'none', fontStyle: 'italic' }}>
                              + {ag.findings.length - 3} more finding(s) — click card to inspect
                            </li>
                          )}
                        </ul>
                      </div>
                    )}

                    {/* Skip Reason Note if Skipped */}
                    {ag.state === 'skipped' && (
                      <div style={{
                        marginTop: 10,
                        padding: '8px 12px',
                        background: 'rgba(148,163,184,0.08)',
                        borderLeft: '3px solid var(--text-muted)',
                        fontSize: 12,
                        color: 'var(--text-secondary)'
                      }}>
                        ⏭️ <strong>Workflow Branching:</strong> {ag.skipReason}
                      </div>
                    )}
                  </div>

                  {/* Status, Latency & Inspect Action */}
                  <div style={{ textAlign: 'right', display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 6 }}>
                    <span style={{
                      padding: '4px 10px',
                      borderRadius: 6,
                      fontSize: 11,
                      fontWeight: 700,
                      textTransform: 'uppercase',
                      background: ag.state === 'completed' ? 'var(--success-bg)' :
                                  ag.state === 'warning' ? 'var(--warning-bg)' :
                                  ag.state === 'skipped' ? 'rgba(148,163,184,0.15)' :
                                  ag.state === 'running' ? 'rgba(59,130,246,0.15)' :
                                  'var(--bg-elevated)',
                      color: ag.state === 'completed' ? 'var(--success)' :
                             ag.state === 'warning' ? 'var(--warning)' :
                             ag.state === 'skipped' ? 'var(--text-muted)' :
                             ag.state === 'running' ? '#60a5fa' :
                             'var(--text-muted)',
                      border: '1px solid rgba(255,255,255,0.08)'
                    }}>
                      {ag.state === 'running' ? '⏳ Executing...' : ag.stateLabel}
                    </span>

                    {ag.result && (
                      <div style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'JetBrains Mono' }}>
                        ⏱️ {ag.execution_time_ms ? `${ag.execution_time_ms}ms` : '<15ms'}
                      </div>
                    )}

                    <span style={{
                      marginTop: 8,
                      fontSize: 11,
                      color: 'var(--primary-light)',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 4
                    }}>
                      🔍 Inspect Details →
                    </span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Modal / Slide-over Drawer for Agent Detailed Inspection */}
        {activeAgentInspect && (
          <div className="modal-backdrop" onClick={() => setActiveAgentInspect(null)}>
            <div
              className="modal-box"
              style={{ maxWidth: 720, maxHeight: '85vh', overflowY: 'auto' }}
              onClick={e => e.stopPropagation()}
            >
              <div className="flex justify-between items-center" style={{ marginBottom: 16, borderBottom: '1px solid var(--border-color)', paddingBottom: 12 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <span style={{ fontSize: 28 }}>{AGENT_ICONS[activeAgentInspect.id] || '🤖'}</span>
                  <div>
                    <h3 style={{ margin: 0, fontSize: 18, color: 'var(--text-primary)' }}>
                      {activeAgentInspect.name}
                    </h3>
                    <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                      Multi-Agent Pipeline Step {activeAgentInspect.step} of 7 · ID: <code style={{ color: 'var(--primary-light)' }}>{activeAgentInspect.id}</code>
                    </div>
                  </div>
                </div>
                <button className="btn btn-ghost btn-sm" onClick={() => setActiveAgentInspect(null)}>✕ Close</button>
              </div>

              {/* Inspector Content */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <div>
                  <h4 style={{ fontSize: 12, textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: 6 }}>Purpose & Domain Mandate</h4>
                  <p style={{ fontSize: 13, color: 'var(--text-secondary)', background: 'var(--bg-elevated)', padding: 12, borderRadius: 'var(--radius-sm)' }}>
                    {activeAgentInspect.purpose}
                  </p>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                  <div style={{ background: 'var(--bg-elevated)', padding: 12, borderRadius: 'var(--radius-sm)' }}>
                    <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', marginBottom: 4 }}>⚙️ PROCESSING METHOD</div>
                    <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-primary)' }}>{activeAgentInspect.processing_method}</div>
                  </div>
                  <div style={{ background: 'var(--bg-elevated)', padding: 12, borderRadius: 'var(--radius-sm)' }}>
                    <div style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', marginBottom: 4 }}>📊 EXECUTION STATUS</div>
                    <div style={{ fontSize: 13, fontWeight: 600, color: activeAgentInspect.state === 'completed' ? 'var(--success)' : 'var(--warning)' }}>
                      {activeAgentInspect.stateLabel}
                    </div>
                  </div>
                </div>

                {/* Findings List */}
                {activeAgentInspect.findings.length > 0 && (
                  <div>
                    <h4 style={{ fontSize: 12, textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: 6 }}>Evaluated Findings & Observations</h4>
                    <div style={{ background: 'var(--bg-elevated)', padding: 14, borderRadius: 'var(--radius-sm)' }}>
                      <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.6 }}>
                        {activeAgentInspect.findings.map((f, i) => (
                          <li key={i} style={{ marginBottom: 4 }}>{f}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}

                {/* Raw Output Payload */}
                <div>
                  <h4 style={{ fontSize: 12, textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: 6 }}>Structured Agent Output (SQLite Persisted)</h4>
                  <pre style={{
                    background: '#0a0d14',
                    border: '1px solid var(--border-color)',
                    padding: 14,
                    borderRadius: 'var(--radius-sm)',
                    fontSize: 11,
                    fontFamily: 'JetBrains Mono',
                    color: '#94a3b8',
                    overflowX: 'auto',
                    maxHeight: 220
                  }}>
                    {activeAgentInspect.result ? JSON.stringify(activeAgentInspect.result, null, 2) : '// Agent has not executed for this claim yet.'}
                  </pre>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
