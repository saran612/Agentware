import React, { useEffect, useReducer, useState } from 'react'
import { BarChart } from './components/charts/BarChart'
import { ChartCard } from './components/charts/ChartCard'
import { DonutChart } from './components/charts/DonutChart'
import { GaugeChart } from './components/charts/GaugeChart'
import { Sparkline } from './components/charts/Sparkline'
import { ErrorBoundary } from './components/ErrorBoundary'
import { parseSafeMarkdown } from './safeMarkdown'
import { StepEvent, timelineReducer } from './timelineReducer'

type NavPage = 'overview' | 'incidents' | 'build' | 'cicd' | 'logs' | 'harness' | 'guardrails' | 'skills' | 'customize'

interface Incident {
  run_id: string
  status: string
}

function Icon({ name }: { name: string }) {
  const paths: Record<string, string> = {
    incidents: 'M12 9v4m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z',
    build: 'M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z',
    cicd: 'M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15',
    logs: 'M4 6h16M4 12h16M4 18h10',
    harness: 'M9 3v2m6-2v2M9 19v2m6-2v2M5 9H3m2 6H3m18-6h-2m2 6h-2M7 19h10a2 2 0 002-2V7a2 2 0 00-2-2H7a2 2 0 00-2 2v10a2 2 0 002 2z',
    guardrails: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
    skills: 'M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z',
    customize: 'M12 15a3 3 0 100-6 3 3 0 000 6z',
  }
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      <path d={paths[name] || paths.logs} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function App() {
  const [page, setPage] = useState<NavPage>('overview')
  const [modeFilter, setModeFilter] = useState<'all' | 'real' | 'mock'>('all')
  const [rangeFilter, setRangeFilter] = useState<'24h' | '7d' | 'all'>('all')
  const [metricsSummary, setMetricsSummary] = useState<any>(null)
  const [metricsRuns, setMetricsRuns] = useState<any[]>([])
  const [chatOpen, setChatOpen] = useState(false)
  const [killed, setKilled] = useState(false)
  const [incidents, setIncidents] = useState<Incident[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [filter, setFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [tab, setTab] = useState<'timeline' | 'diff' | 'report' | 'audit'>('timeline')
  const [reportText, setReportText] = useState('')
  const [auditRecords, setAuditRecords] = useState<any[]>([])
  const [chainIntact, setChainIntact] = useState<boolean | null>(null)
  const [decisionNote, setDecisionNote] = useState('')
  const [decisionBusy, setDecisionBusy] = useState(false)
  const [decisionStatus, setDecisionStatus] = useState('')
  const [sseState, setSseState] = useState<'connected' | 'reconnecting'>('connected')
  const [builds, setBuilds] = useState<any[]>([])
  const [cicd, setCicd] = useState<any>({ live: false, label: 'demo data', runs: [] })
  const [logs, setLogs] = useState<any[]>([])
  const [logQuery, setLogQuery] = useState('')
  const [harnessFixtures, setHarnessFixtures] = useState<string[]>([])
  const [harnessResults, setHarnessResults] = useState<any[]>([])
  const [policy, setPolicy] = useState<any>(null)
  const [tightenSteps, setTightenSteps] = useState('')
  const [policyMsg, setPolicyMsg] = useState('')
  const [skills, setSkills] = useState<any[]>([])
  const [settings, setSettings] = useState<any>(null)
  const [chatInput, setChatInput] = useState('')
  const [chatHistory, setChatHistory] = useState<any[]>([])

  const [timeline, dispatch] = useReducer(timelineReducer, {
    steps: [],
    totalTokens: 0,
    totalCost: 0,
    policyBlocks: 0,
  })

  useEffect(() => {
    fetch(`/metrics/summary?mode=${modeFilter}&range=${rangeFilter}`).then((r) => r.json()).then(setMetricsSummary).catch(() => {})
    fetch(`/metrics/runs?mode=${modeFilter}&range=${rangeFilter}`).then((r) => r.json()).then((d) => setMetricsRuns(d.runs || [])).catch(() => {})
  }, [modeFilter, rangeFilter])

  useEffect(() => {
    fetch('/status').then((r) => r.json()).then((d) => setKilled(Boolean(d.killed))).catch(() => {})
    fetch('/incidents').then((r) => r.json()).then((d) => {
      const list: Incident[] = d.incidents || []
      setIncidents(list)
      if (list.length > 0 && !selectedId) setSelectedId(list[0].run_id)
    }).catch(() => {})
    fetch('/builds').then((r) => r.json()).then((d) => setBuilds(d.builds || [])).catch(() => {})
    fetch('/cicd/runs').then((r) => r.json()).then((d) => setCicd(d)).catch(() => {})
    fetch('/logs?limit=30').then((r) => r.json()).then((d) => setLogs(d.records || [])).catch(() => {})
    fetch('/harness/fixtures').then((r) => r.json()).then((d) => setHarnessFixtures(d.fixtures || [])).catch(() => {})
    fetch('/policy').then((r) => r.json()).then((d) => setPolicy(d)).catch(() => {})
    fetch('/skills').then((r) => r.json()).then((d) => setSkills(d.skills || [])).catch(() => {})
    fetch('/settings').then((r) => r.json()).then((d) => setSettings(d)).catch(() => {})
  }, [])

  useEffect(() => {
    if (!selectedId) return
    fetch(`/reports/${selectedId}`).then((r) => (r.ok ? r.json() : { content: 'No report.' })).then((d) => setReportText(d.content || '')).catch(() => {})
    fetch(`/incidents/${selectedId}/audit`).then((r) => r.json()).then((d) => setAuditRecords(d.records || [])).catch(() => {})
    fetch(`/incidents/${selectedId}/verify`).then((r) => r.json()).then((d) => setChainIntact(Boolean(d.intact))).catch(() => {})
  }, [selectedId])

  useEffect(() => {
    if (typeof EventSource === 'undefined') return
    const es = new EventSource('/events')
    es.onopen = () => setSseState('connected')
    es.onerror = () => setSseState('reconnecting')
    es.onmessage = (e) => {
      try {
        dispatch(JSON.parse(e.data) as StepEvent)
      } catch {}
    }
    return () => es.close()
  }, [])

  async function handleKill() {
    await fetch('/kill', { method: 'POST' })
    setKilled(true)
  }

  async function handleDecision(action: 'approve' | 'reject') {
    if (!selectedId || decisionBusy) return
    setDecisionBusy(true)
    try {
      const r = await fetch(`/incidents/${selectedId}/${action}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ note: decisionNote }),
      })
      if (r.ok) {
        const d = await r.json()
        setDecisionStatus(`Decision recorded: ${d.status}`)
      }
    } finally {
      setDecisionBusy(false)
    }
  }

  async function handleTighten() {
    const val = Number(tightenSteps)
    if (!val) return
    const r = await fetch('/policy/tighten', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ max_steps: val }),
    })
    const d = await r.json()
    setPolicyMsg(r.ok ? 'Policy tightened and audited.' : `Rejected (${r.status}): ${d.detail}`)
    if (r.ok) setPolicy(d)
  }

  async function handleChatSend() {
    if (!chatInput.trim()) return
    const msg = chatInput
    setChatInput('')
    const r = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: msg }),
    })
    const d = await r.json()
    setChatHistory((prev) => [...prev, { user: msg, bot: d.reply || d.reason || JSON.stringify(d) }])
  }

  const filtered = incidents.filter((i) => {
    const matchText = i.run_id.toLowerCase().includes(filter.toLowerCase())
    const matchStatus = statusFilter === 'all' || i.status === statusFilter
    return matchText && matchStatus
  })

  const fixedCount = incidents.filter((i) => i.status === 'draft_pr').length
  const escalatedCount = incidents.filter((i) => i.status === 'escalate' || i.status === 'escalated').length

  const navItems: { id: NavPage; label: string }[] = [
    { id: 'overview', label: 'Overview' },
    { id: 'incidents', label: 'Incidents' },
    { id: 'build', label: 'Build' },
    { id: 'cicd', label: 'CI/CD' },
    { id: 'logs', label: 'Logs' },
    { id: 'harness', label: 'AI harness' },
    { id: 'guardrails', label: 'Guardrails' },
    { id: 'skills', label: 'Skills' },
    { id: 'customize', label: 'Customize' },
  ]

  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Primary">
        <div className="wordmark">CI-Medic</div>
        {navItems.map((n) => (
          <button key={n.id} className={`nav-btn ${page === n.id ? 'active' : ''}`} onClick={() => setPage(n.id)} title={n.label}>
            <Icon name={n.id} />
            <span className="nav-label">{n.label}</span>
          </button>
        ))}
      </aside>

      <div className="main-col">
        <header className="topbar">
          <h1 style={{ fontSize: 20, margin: 0 }}>{navItems.find((n) => n.id === page)?.label}</h1>
          <div className="topbar-right">
            <select aria-label="Mode filter" value={modeFilter} onChange={(e) => setModeFilter(e.target.value as any)}>
              <option value="all">All</option>
              <option value="real">Real</option>
              <option value="mock">Mock</option>
            </select>
            <select aria-label="Range filter" value={rangeFilter} onChange={(e) => setRangeFilter(e.target.value as any)}>
              <option value="all">All time</option>
              <option value="7d">7d</option>
              <option value="24h">24h</option>
            </select>
            <span className={`pill ${killed ? 'killed' : ''}`} aria-live="polite">{killed ? 'Killed' : 'Idle'}</span>
            <span className="pill mono">{settings?.llm_backend || '-'}</span>
            <button className="btn compact" onClick={() => setChatOpen(!chatOpen)}>Chat</button>
            <button className="btn danger" onClick={handleKill} disabled={killed}>{killed ? 'Killed' : 'Kill'}</button>
          </div>
        </header>

        <main className="content">
          {killed && <div className="banner" role="alert">Killed — Agent execution halted via kill switch.</div>}
          {sseState === 'reconnecting' && <div className="banner" role="status">Reconnecting to live event stream...</div>}

          <ErrorBoundary>
            {page === 'overview' && (
              <>
                <div className="kpi-grid">
                  <div className="card"><div className="kpi-label">Runs</div><div className="kpi-val">{metricsSummary?.total_runs ?? 0}</div><Sparkline ariaLabel="Runs sparkline" values={metricsRuns.slice(0, 8).map((r) => r.steps)} /></div>
                  <div className="card"><div className="kpi-label">Proof rate</div><div className="kpi-val">{Math.round((metricsSummary?.proof_rate ?? 0) * 100)}%</div></div>
                  <div className="card"><div className="kpi-label">Tokens</div><div className="kpi-val">{metricsSummary?.total_tokens ?? 0}</div></div>
                  <div className="card"><div className="kpi-label">Policy blocks</div><div className="kpi-val">{metricsSummary?.policy_blocks ?? 0}</div></div>
                  <div className="card"><div className="kpi-label">Injection hits</div><div className="kpi-val">{metricsSummary?.injection_hits ?? 0}</div></div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 16 }}>
                  <ChartCard
                    title="Outcomes"
                    subtitle={`Mode: ${modeFilter}`}
                    rows={Object.entries(metricsSummary?.outcomes || {}).map(([k, v]) => ({ outcome: k, count: Number(v) }))}
                  >
                    <DonutChart
                      ariaLabel="Outcomes donut"
                      data={Object.entries(metricsSummary?.outcomes || {}).map(([k, v]) => ({ label: k, value: Number(v) }))}
                    />
                  </ChartCard>
                  <ChartCard
                    title="Proof rate"
                    subtitle="Verified red to green / total runs"
                    rows={[{ proof_rate_pct: Math.round((metricsSummary?.proof_rate ?? 0) * 100) }]}
                  >
                    <GaugeChart ariaLabel="Proof rate gauge" value={metricsSummary?.proof_rate ?? 0} />
                  </ChartCard>
                  <ChartCard
                    title="Tokens per run"
                    subtitle="Recent runs"
                    rows={metricsRuns.slice(0, 8).map((r) => ({ run: r.id, tokens: r.tokens }))}
                  >
                    <BarChart ariaLabel="Tokens per run" data={metricsRuns.slice(0, 8).map((r) => ({ label: r.id, value: r.tokens }))} />
                  </ChartCard>
                  <ChartCard
                    title="Steps per run"
                    subtitle="Recent runs"
                    rows={metricsRuns.slice(0, 8).map((r) => ({ run: r.id, steps: r.steps }))}
                  >
                    <BarChart ariaLabel="Steps per run" data={metricsRuns.slice(0, 8).map((r) => ({ label: r.id, value: r.steps }))} />
                  </ChartCard>
                </div>
              </>
            )}

            {page === 'incidents' && (
              <>
                <div className="kpi-grid">
                  <div className="card"><div className="kpi-label">Incidents</div><div className="kpi-val">{incidents.length}</div></div>
                  <div className="card"><div className="kpi-label">Fixed with proof</div><div className="kpi-val">{fixedCount}</div></div>
                  <div className="card"><div className="kpi-label">Escalated</div><div className="kpi-val">{escalatedCount}</div></div>
                  <div className="card"><div className="kpi-label">Policy blocks</div><div className="kpi-val">{timeline.policyBlocks}</div></div>
                  <div className="card"><div className="kpi-label">Tokens / Cost</div><div className="kpi-val">{timeline.totalTokens}</div></div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '320px 1fr', gap: 16 }}>
                  <div className="card">
                    <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
                      <input className="input" placeholder="Search run id" value={filter} onChange={(e) => setFilter(e.target.value)} style={{ flex: 1 }} />
                      <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                        <option value="all">All</option>
                        <option value="draft_pr">draft_pr</option>
                        <option value="escalate">escalate</option>
                      </select>
                    </div>
                    <table>
                      <thead><tr><th>Run id</th><th>Status</th></tr></thead>
                      <tbody>
                        {filtered.map((inc) => (
                          <tr key={inc.run_id} tabIndex={0} onClick={() => setSelectedId(inc.run_id)} style={{ cursor: 'pointer' }}>
                            <td className="mono">#{inc.run_id}</td>
                            <td><span className={`pill ${inc.status}`}>{inc.status}</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="card">
                    <div className="tabs" role="tablist">
                      {(['timeline', 'diff', 'report', 'audit'] as const).map((t) => (
                        <button key={t} role="tab" aria-selected={tab === t} className={`btn compact ${tab === t ? 'primary' : 'ghost'}`} onClick={() => setTab(t)}>
                          {t.charAt(0).toUpperCase() + t.slice(1)}
                        </button>
                      ))}
                    </div>
                    {tab === 'timeline' && (timeline.steps.length === 0 ? <p>Waiting for live SSE events.</p> : timeline.steps.map((s, idx) => (
                      <div key={idx} style={{ padding: '6px 0', borderBottom: '1px solid var(--border)' }}>
                        <strong className="num">Step {s.step}</strong> — <span className="mono">{s.tool || 'step'}</span>{' '}
                        <span className={`pill ${s.verdict === 'allowed' ? 'allowed' : 'blocked'}`}>{s.verdict || 'allowed'}</span>
                        <div>{s.hypothesis}</div>
                      </div>
                    )))}
                    {tab === 'diff' && <p>Diff and red to green test counts are recorded in the incident report.</p>}
                    {tab === 'report' && parseSafeMarkdown(reportText).map((line, i) => <p key={i}>{line.text}</p>)}
                    {tab === 'audit' && (
                      <div>
                        <p>Chain status: <span className={`pill ${chainIntact ? 'draft_pr' : 'escalate'}`}>{chainIntact === null ? 'Unknown' : chainIntact ? 'Chain intact' : 'Chain broken'}</span></p>
                        {auditRecords.map((r, i) => <div key={i} className="mono">{r.event} #{r.step} [{(r.hash || '').slice(0, 10)}]</div>)}
                      </div>
                    )}
                    {selectedId && (
                      <div style={{ marginTop: 16, display: 'flex', gap: 8 }}>
                        <input className="input" placeholder="Optional note" value={decisionNote} onChange={(e) => setDecisionNote(e.target.value)} />
                        <button className="btn primary" disabled={decisionBusy} onClick={() => handleDecision('approve')}>Approve draft PR</button>
                        <button className="btn danger" disabled={decisionBusy} onClick={() => handleDecision('reject')}>Reject</button>
                        {decisionStatus && <span role="status">{decisionStatus}</span>}
                      </div>
                    )}
                  </div>
                </div>
              </>
            )}

            {page === 'build' && (
              <div className="card">
                <button className="btn primary" onClick={() => fetch('/builds', { method: 'POST' }).then((r) => r.json()).then((b) => setBuilds((prev) => [b, ...prev]))}>Run build</button>
                <table style={{ marginTop: 12 }}>
                  <thead><tr><th>Id</th><th>Status</th><th>Duration</th></tr></thead>
                  <tbody>{builds.map((b) => <tr key={b.id}><td className="mono">{b.id}</td><td>{b.ok ? 'Pass' : 'Fail'}</td><td className="num">{b.duration_sec}s</td></tr>)}</tbody>
                </table>
              </div>
            )}

            {page === 'cicd' && (
              <div className="card">
                <div className="banner">{cicd.label}</div>
                <table>
                  <thead><tr><th>Run id</th><th>Workflow</th><th>Status</th><th>Action</th></tr></thead>
                  <tbody>
                    {(cicd.runs || []).map((r: any) => (
                      <tr key={r.id}>
                        <td className="mono">#{r.id}</td>
                        <td>{r.name}</td>
                        <td>{r.status}</td>
                        <td><button className="btn compact" onClick={() => fetch(`/cicd/runs/${r.id}/send`, { method: 'POST' })}>Send to agent</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {page === 'logs' && (
              <div className="card">
                <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
                  <input className="input" placeholder="Filter logs" value={logQuery} onChange={(e) => setLogQuery(e.target.value)} />
                  <button className="btn" onClick={() => fetch(`/logs?q=${encodeURIComponent(logQuery)}`).then((r) => r.json()).then((d) => setLogs(d.records || []))}>Search</button>
                </div>
                {logs.map((l, i) => <div key={i} className="mono">{l._file}: {l.event} {l.tool || ''}</div>)}
              </div>
            )}

            {page === 'harness' && (
              <div className="card">
                <button className="btn primary" onClick={() => fetch('/harness/run', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: 'mock' }) }).then((r) => r.json()).then((d) => setHarnessResults(d.results || []))}>Run all</button>
                <p>Fixtures: {harnessFixtures.join(', ')}</p>
                {harnessResults.map((r, i) => <div key={i} className="mono">{r.fixture}: {r.outcome} (steps={r.steps})</div>)}
              </div>
            )}

            {page === 'guardrails' && (
              <div className="card">
                {policy && <p className="mono">max_steps={policy.max_steps}, token_budget={policy.token_budget}, dry_run={String(policy.dry_run)}</p>}
                <div style={{ display: 'flex', gap: 8 }}>
                  <input className="input" placeholder="New max_steps" value={tightenSteps} onChange={(e) => setTightenSteps(e.target.value)} />
                  <button className="btn primary" onClick={handleTighten}>Tighten</button>
                </div>
                {policyMsg && <p>{policyMsg}</p>}
              </div>
            )}

            {page === 'skills' && (
              <div className="card">
                <table>
                  <thead><tr><th>Name</th><th>Status</th><th>Description</th></tr></thead>
                  <tbody>{skills.map((s) => <tr key={s.name}><td className="mono">{s.name}</td><td>{s.enabled ? 'Enabled' : 'Disabled'}</td><td>{s.description}</td></tr>)}</tbody>
                </table>
              </div>
            )}

            {page === 'customize' && (
              <div className="card">
                <p>Backend: <span className="mono">{settings?.llm_backend || '-'}</span></p>
                <p>Max steps: <span className="num">{settings?.max_steps ?? '-'}</span></p>
                <p>Dry-run (read-only): <span className="mono">{String(settings?.dry_run ?? true)}</span></p>
              </div>
            )}
          </ErrorBoundary>
        </main>
      </div>

      {chatOpen && (
        <aside className="card" style={{ width: 360, borderRadius: 0, borderTop: 0, borderBottom: 0, borderRight: 0 }}>
          <h3>Developer chat</h3>
          <div style={{ maxHeight: 360, overflowY: 'auto', marginBottom: 8 }}>
            {chatHistory.map((c, i) => <div key={i} style={{ marginBottom: 8 }}><strong>You:</strong> {c.user}<br /><strong>Bot:</strong> {c.bot}</div>)}
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <input className="input" placeholder="Ask about an incident" value={chatInput} onChange={(e) => setChatInput(e.target.value)} style={{ flex: 1 }} />
            <button className="btn primary" onClick={handleChatSend}>Send</button>
          </div>
        </aside>
      )}
    </div>
  )
}
