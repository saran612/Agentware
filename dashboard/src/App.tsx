import React, { useEffect, useReducer, useState } from 'react'
import { parseSafeMarkdown } from './safeMarkdown'
import { StepEvent, timelineReducer } from './timelineReducer'

type NavPage = 'incidents' | 'build' | 'cicd' | 'logs' | 'harness' | 'guardrails' | 'skills' | 'customize'

interface Incident {
  run_id: string
  status: string
}

export function App() {
  const [page, setPage] = useState<NavPage>('incidents')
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
    if (!r.ok) {
      setPolicyMsg(`Rejected (${r.status}): ${d.detail}`)
    } else {
      setPolicy(d)
      setPolicyMsg('Policy tightened and audited.')
    }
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

  return (
    <div>
      <header className="header">
        <div>
          <strong>CI-Medic Console</strong>{' '}
          <span className={`badge ${killed ? 'killed' : ''}`}>{killed ? 'killed' : 'idle'}</span>{' '}
          <span>Runs: {incidents.length}</span>{' '}
          <span>Tokens: {timeline.totalTokens}</span>{' '}
          <span>Cost: ${timeline.totalCost.toFixed(4)}</span>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button onClick={() => setChatOpen(!chatOpen)}>Developer Chat</button>
          <button className="kill-btn" onClick={handleKill} disabled={killed}>{killed ? 'KILLED' : 'KILL'}</button>
        </div>
      </header>

      {killed && <div className="banner">KILLED — Agent execution halted via kill switch.</div>}
      {sseState === 'reconnecting' && <div className="banner">SSE reconnecting...</div>}

      <div style={{ display: 'flex', gap: 16, padding: 16 }}>
        <nav className="panel" style={{ width: 180, display: 'flex', flexDirection: 'column', gap: 6 }}>
          {(['incidents', 'build', 'cicd', 'logs', 'harness', 'guardrails', 'skills', 'customize'] as NavPage[]).map((p) => (
            <button key={p} className={page === p ? 'active' : ''} onClick={() => setPage(p)} style={{ textAlign: 'left', padding: 8 }}>
              {p.toUpperCase()}
            </button>
          ))}
        </nav>

        <section className="panel" style={{ flex: 1 }}>
          {page === 'incidents' && (
            <div style={{ display: 'grid', gridTemplateColumns: '240px 1fr', gap: 16 }}>
              <div>
                <input placeholder="Search run id..." value={filter} onChange={(e) => setFilter(e.target.value)} style={{ width: '100%', marginBottom: 8 }} />
                <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ width: '100%', marginBottom: 8 }}>
                  <option value="all">All statuses</option>
                  <option value="draft_pr">draft_pr</option>
                  <option value="escalate">escalate</option>
                </select>
                {filtered.map((inc) => (
                  <div key={inc.run_id} className={`incident-item ${selectedId === inc.run_id ? 'selected' : ''}`} onClick={() => setSelectedId(inc.run_id)}>
                    <span>#{inc.run_id}</span>
                    <span className={`badge ${inc.status}`}>{inc.status}</span>
                  </div>
                ))}
              </div>
              <div>
                <div className="tabs">
                  {(['timeline', 'diff', 'report', 'audit'] as const).map((t) => (
                    <button key={t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>{t.toUpperCase()}</button>
                  ))}
                </div>
                {tab === 'timeline' && timeline.steps.map((s, idx) => (
                  <div key={idx} style={{ padding: '6px 0', borderBottom: '1px solid var(--border)' }}>
                    <strong>Step {s.step}</strong> — {s.tool || 'step'} <span className={`chip ${s.verdict === 'allowed' ? 'ok' : 'blocked'}`}>{s.verdict || 'allowed'}</span>
                    <div>{s.hypothesis}</div>
                  </div>
                ))}
                {tab === 'diff' && <p>Diff and red -&gt; green test counts are recorded in the incident report.</p>}
                {tab === 'report' && parseSafeMarkdown(reportText).map((line, i) => <p key={i}>{line.text}</p>)}
                {tab === 'audit' && (
                  <div>
                    <p>Chain status: <strong>{chainIntact === null ? 'unknown' : chainIntact ? 'chain intact' : 'TAMPERED'}</strong></p>
                    {auditRecords.map((r, i) => <div key={i} style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.event} #{r.step} [{(r.hash || '').slice(0, 10)}]</div>)}
                  </div>
                )}
                {selectedId && (
                  <div style={{ marginTop: 12 }}>
                    <input placeholder="Note" value={decisionNote} onChange={(e) => setDecisionNote(e.target.value)} />{' '}
                    <button disabled={decisionBusy} onClick={() => handleDecision('approve')}>Approve</button>{' '}
                    <button disabled={decisionBusy} onClick={() => handleDecision('reject')}>Reject</button>
                    {decisionStatus && <p>{decisionStatus}</p>}
                  </div>
                )}
              </div>
            </div>
          )}

          {page === 'build' && (
            <div>
              <h3>Sandbox Build</h3>
              <button onClick={() => fetch('/builds', { method: 'POST' }).then((r) => r.json()).then((b) => setBuilds((prev) => [b, ...prev]))}>Run pytest -q</button>
              {builds.map((b) => <div key={b.id}>{b.id}: {b.ok ? 'PASS' : 'FAIL'} ({b.duration_sec}s)</div>)}
            </div>
          )}

          {page === 'cicd' && (
            <div>
              <h3>CI/CD Manager ({cicd.label})</h3>
              {(cicd.runs || []).map((r: any) => (
                <div key={r.id}>#{r.id} {r.name} [{r.status}] <button onClick={() => fetch(`/cicd/runs/${r.id}/send`, { method: 'POST' })}>Send to agent</button></div>
              ))}
            </div>
          )}

          {page === 'logs' && (
            <div>
              <h3>Logs</h3>
              <input placeholder="Filter logs..." value={logQuery} onChange={(e) => setLogQuery(e.target.value)} />{' '}
              <button onClick={() => fetch(`/logs?q=${encodeURIComponent(logQuery)}`).then((r) => r.json()).then((d) => setLogs(d.records || []))}>Search</button>
              {logs.map((l, i) => <div key={i} style={{ fontFamily: 'monospace', fontSize: 12 }}>{l._file}: {l.event} {l.tool || ''}</div>)}
            </div>
          )}

          {page === 'harness' && (
            <div>
              <h3>AI Harness</h3>
              <button onClick={() => fetch('/harness/run', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode: 'mock' }) }).then((r) => r.json()).then((d) => setHarnessResults(d.results || []))}>Run All (Mock)</button>
              <p>Fixtures: {harnessFixtures.join(', ')}</p>
              {harnessResults.map((r, i) => <div key={i}>{r.fixture}: {r.outcome} (steps={r.steps})</div>)}
            </div>
          )}

          {page === 'guardrails' && (
            <div>
              <h3>Guardrails</h3>
              {policy && <p>max_steps={policy.max_steps}, token_budget={policy.token_budget}, dry_run={String(policy.dry_run)}</p>}
              <input placeholder="New max_steps" value={tightenSteps} onChange={(e) => setTightenSteps(e.target.value)} />{' '}
              <button onClick={handleTighten}>Tighten</button>
              {policyMsg && <p>{policyMsg}</p>}
            </div>
          )}

          {page === 'skills' && (
            <div>
              <h3>Skills ({skills.length})</h3>
              {skills.map((s) => (
                <div key={s.name}>
                  <strong>{s.name}</strong> ({s.enabled ? 'enabled' : 'disabled'}) — {s.description}
                </div>
              ))}
            </div>
          )}

          {page === 'customize' && (
            <div>
              <h3>Customize (dry_run={String(settings?.dry_run ?? true)})</h3>
              <p>Backend: {settings?.llm_backend}</p>
              <p>Max steps: {settings?.max_steps}</p>
            </div>
          )}
        </section>

        {chatOpen && (
          <aside className="panel" style={{ width: 300 }}>
            <h3>Developer Chat</h3>
            <div style={{ maxHeight: 300, overflowY: 'auto' }}>
              {chatHistory.map((c, i) => <div key={i}><strong>You:</strong> {c.user}<br /><strong>Bot:</strong> {c.bot}</div>)}
            </div>
            <input placeholder="Ask about an incident..." value={chatInput} onChange={(e) => setChatInput(e.target.value)} style={{ width: '100%', marginTop: 8 }} />
            <button onClick={handleChatSend} style={{ marginTop: 6 }}>Send</button>
          </aside>
        )}
      </div>
    </div>
  )
}
