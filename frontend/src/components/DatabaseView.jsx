import { useState, useEffect } from 'react';
import { api } from '../services/api';
import { formatDate, formatDateTime } from '../utils/helpers';
import { Spinner, Alert, toast } from './ui/UIComponents';

export function DatabaseView() {
  const [dbInfo, setDbInfo] = useState(null);
  const [loading, setLoading] = useState(true);
  const [activeTable, setActiveTable] = useState('claims');
  const [tableData, setTableData] = useState(null);
  const [tableLoading, setTableLoading] = useState(false);
  const [search, setSearch] = useState('');

  const loadInfo = async () => {
    setLoading(true);
    try {
      const res = await api.getDatabaseInfo();
      setDbInfo(res.data);
      if (res.data?.tables && !res.data.tables[activeTable]) {
        const first = Object.keys(res.data.tables)[0];
        if (first) setActiveTable(first);
      }
    } catch (e) {
      toast(`Failed to connect to SQLite: ${e.message}`, 'error');
    } finally {
      setLoading(false);
    }
  };

  const loadTableRows = async (tableName) => {
    setTableLoading(true);
    try {
      const res = await api.getTableData(tableName, 50, 0);
      setTableData(res.data);
    } catch (e) {
      toast(`Failed to load records for ${tableName}: ${e.message}`, 'error');
    } finally {
      setTableLoading(false);
    }
  };

  useEffect(() => {
    loadInfo();
  }, []);

  useEffect(() => {
    if (activeTable) {
      loadTableRows(activeTable);
    }
  }, [activeTable]);

  if (loading) return <Spinner label="Inspecting SQLite Database..." />;

  const tables = dbInfo?.tables || {};
  const currentTableMeta = tables[activeTable];
  const columns = currentTableMeta?.columns || [];
  const rows = tableData?.rows || currentTableMeta?.sample || [];

  const filteredRows = rows.filter(r => {
    if (!search) return true;
    const term = search.toLowerCase();
    return Object.values(r).some(val => 
      val != null && String(val).toLowerCase().includes(term)
    );
  });

  return (
    <div>
      {/* Header */}
      <div className="top-header">
        <div className="page-title-area">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <h2>SQLite Database & Audit Logs</h2>
            <span style={{
              background: 'rgba(16,185,129,0.15)',
              color: 'var(--success)',
              border: '1px solid rgba(16,185,129,0.3)',
              padding: '2px 8px',
              borderRadius: 12,
              fontSize: 11,
              fontWeight: 700
            }}>
              {dbInfo?.engine || 'SQLite 3'} · {dbInfo?.journal_mode || 'WAL'}
            </span>
          </div>
          <p>Live schema definitions, parameterized storage inspection, and audit records</p>
        </div>

        <div className="header-actions">
          <button className="btn btn-secondary btn-sm" onClick={() => { loadInfo(); loadTableRows(activeTable); }}>
            🔄 Refresh DB
          </button>
        </div>
      </div>

      <div className="page-container">
        {/* Database Health & Pragmas Overview */}
        <div className="stats-grid" style={{ marginBottom: 24 }}>
          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Connection Status</span>
              <div className="stat-icon green">🗄️</div>
            </div>
            <div className="stat-value" style={{ fontSize: 20, color: 'var(--success)' }}>
              CONNECTED
            </div>
            <div className="stat-sub">SQLite v{dbInfo?.version} ({dbInfo?.journal_mode} mode)</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Database File Size</span>
              <div className="stat-icon blue">💾</div>
            </div>
            <div className="stat-value" style={{ fontSize: 20 }}>
              {dbInfo?.file_size_formatted || '0 KB'}
            </div>
            <div className="stat-sub">insurance_claims.db</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Foreign Key Constraints</span>
              <div className="stat-icon yellow">🔒</div>
            </div>
            <div className="stat-value" style={{ fontSize: 20, color: 'var(--primary-light)' }}>
              {dbInfo?.foreign_keys || 'Enabled'}
            </div>
            <div className="stat-sub">PRAGMA foreign_keys = ON</div>
          </div>

          <div className="stat-card">
            <div className="stat-header">
              <span className="stat-label">Total Stored Records</span>
              <div className="stat-icon purple">📊</div>
            </div>
            <div className="stat-value" style={{ fontSize: 20 }}>
              {dbInfo?.total_rows || 0}
            </div>
            <div className="stat-sub">Across {dbInfo?.total_tables || 5} application tables</div>
          </div>
        </div>

        {/* Database File Path Alert */}
        <div style={{
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
          borderRadius: 'var(--radius-md)',
          padding: '12px 18px',
          marginBottom: 24,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          fontSize: 12
        }}>
          <div>
            <span style={{ color: 'var(--text-muted)' }}>Physical Database Path:</span>{' '}
            <code style={{ color: 'var(--primary-light)', fontFamily: 'JetBrains Mono', fontSize: 11 }}>
              {dbInfo?.db_path}
            </code>
          </div>
          <div style={{ color: 'var(--text-muted)' }}>
            Latest analysis: <strong style={{ color: 'var(--text-primary)' }}>{dbInfo?.latest_activity?.latest_agent_analysis ? formatDateTime(dbInfo.latest_activity.latest_agent_analysis) : 'None recorded'}</strong>
          </div>
        </div>

        {/* Table Selector Tabs */}
        <div className="card" style={{ marginBottom: 20, padding: 0 }}>
          <div style={{
            display: 'flex',
            borderBottom: '1px solid var(--border-color)',
            overflowX: 'auto',
            background: 'var(--bg-elevated)',
            borderTopLeftRadius: 'var(--radius-md)',
            borderTopRightRadius: 'var(--radius-md)'
          }}>
            {Object.entries(tables).map(([tName, tMeta]) => (
              <button
                key={tName}
                onClick={() => setActiveTable(tName)}
                style={{
                  padding: '12px 20px',
                  background: activeTable === tName ? 'var(--bg-card)' : 'transparent',
                  border: 'none',
                  borderBottom: activeTable === tName ? '2px solid var(--primary)' : '2px solid transparent',
                  color: activeTable === tName ? 'var(--text-primary)' : 'var(--text-muted)',
                  fontWeight: activeTable === tName ? 700 : 500,
                  fontSize: 13,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  whiteSpace: 'nowrap'
                }}
              >
                <span>{tName}</span>
                <span style={{
                  fontSize: 11,
                  background: activeTable === tName ? 'var(--primary-bg)' : 'rgba(255,255,255,0.06)',
                  color: activeTable === tName ? 'var(--primary-light)' : 'var(--text-muted)',
                  padding: '1px 6px',
                  borderRadius: 10,
                  fontWeight: 600
                }}>
                  {tMeta.count}
                </span>
              </button>
            ))}
          </div>

          <div style={{ padding: 20 }}>
            {/* Table Schema Description */}
            <div style={{ marginBottom: 20 }}>
              <h4 style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 8, textTransform: 'uppercase' }}>
                Table Schema: <code>{activeTable}</code> ({columns.length} columns, {currentTableMeta?.count} rows)
              </h4>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                {columns.map(col => (
                  <div
                    key={col.name}
                    style={{
                      background: 'var(--bg-elevated)',
                      border: '1px solid var(--border-color)',
                      padding: '4px 10px',
                      borderRadius: 6,
                      fontSize: 12,
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6
                    }}
                  >
                    {col.pk && <span title="Primary Key" style={{ fontSize: 11 }}>🔑</span>}
                    <strong style={{ color: col.pk ? 'var(--primary-light)' : 'var(--text-primary)' }}>{col.name}</strong>
                    <span style={{ color: 'var(--text-muted)', fontSize: 10, fontFamily: 'JetBrains Mono' }}>{col.type}</span>
                    {col.notnull && <span style={{ color: 'var(--danger)', fontSize: 10 }}>NOT NULL</span>}
                  </div>
                ))}
              </div>
            </div>

            {/* Filter and Live Data Table */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <input
                className="form-input"
                style={{ maxWidth: 280, padding: '6px 12px', fontSize: 12 }}
                placeholder={`Search ${activeTable}...`}
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                Showing {filteredRows.length} record(s)
              </span>
            </div>

            {tableLoading ? (
              <Spinner label={`Querying ${activeTable}...`} />
            ) : filteredRows.length === 0 ? (
              <div style={{ padding: 30, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
                No records match search filter or table is currently empty.
              </div>
            ) : (
              <div className="table-wrapper" style={{ maxHeight: 420, overflowY: 'auto' }}>
                <table className="claims-table" style={{ fontSize: 12 }}>
                  <thead>
                    <tr>
                      {columns.map(col => (
                        <th key={col.name} style={{ whiteSpace: 'nowrap' }}>
                          {col.name}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {filteredRows.map((row, idx) => (
                      <tr key={idx}>
                        {columns.map(col => {
                          const val = row[col.name];
                          return (
                            <td key={col.name} style={{
                              maxWidth: 240,
                              overflow: 'hidden',
                              textOverflow: 'ellipsis',
                              whiteSpace: 'nowrap',
                              fontFamily: col.type === 'INTEGER' || col.type === 'REAL' ? 'JetBrains Mono' : 'inherit'
                            }}>
                              {val == null ? (
                                <span style={{ color: 'var(--text-muted)', fontStyle: 'italic' }}>NULL</span>
                              ) : typeof val === 'object' ? (
                                JSON.stringify(val)
                              ) : (
                                String(val)
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
