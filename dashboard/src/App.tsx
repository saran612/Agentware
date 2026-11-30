import React, { useEffect, useReducer, useState } from 'react'
import { parseSafeMarkdown } from './safeMarkdown'
import { StepEvent, timelineReducer } from './timelineReducer'

interface Incident {
  run_id: string
  status: string
}

interface AuditRecord {
  event?: string
  step?: number
  tool?: string
  hash?: string
  prev_hash?: string
}

export function App() {
  const [killed, setKilled] = useState(false)
  const [incidents, setIncidents] = useState<Incident[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [filter, setFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [tab, setTab] = useState<'timeline' | 'diff' | 'report' | 'audit'>('timeline')
  const [reportText, setReportText] = useState('')
  const [auditRecords, setAuditRecords] = useState<AuditRecord[]>([])
  const [chainIntact, setChainIntact] = useState<boolean | null>(null)
  const [decisionNote, setDecisionNote] = useState('')
  const [decisionBusy, setDecisionBusy] = useState(false)
  const [decisionStatus, setDecisionStatus] = useState('')
  const [sseState, setSseState] = useState<'connected' | 'reconnecting'>('connected')
  const [timeline, dispatch] = useReducer(timelineReducer, {
    steps: [],
    totalTokens: 0,
    totalCost: 0,
    policyBlocks: 0,
  })

  useEffect(() => {
    fetch('/status')
      .then((r) => r.json())
      .then((d) => setKilled(Boolean(d.killed)))
      .catch(() => {})
    fetch('/incidents')
      .then((r) => r.json())
      .then((d) => {
        const list: Incident[] = d.incidents || []
        setIncidents(list)
        if (list.length > 0 && !selectedId) setSelectedId(list[0].run_id)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (!selectedId) return
    fetch(`/reports/${selectedId}`)
      .then((r) => (r.ok ? r.json() : { content: 'No report available.' }))
      .then((d) => setReportText(d.content || ''))
      .catch(() => setReportText('Failed to load report.'))
    fetch(`/incidents/${selectedId}/audit`)
      .then((r) => r.json())
      .then((d) => setAuditRecords(d.records || []))
      .catch(() => setAuditRecords([]))
    fetch(`/incidents/${selectedId}/verify`)
      .then((r) => r.json())
      .then((d) => setChainIntact(Boolean(d.intact)))
      .catch(() => setChainIntact(null))
  }, [selectedId])

  useEffect(() => {
    if (typeof EventSource === 'undefined') return
    const es = new EventSource('/events')
    es.onopen = () => setSseState('connected')
    es.onerror = () => setSseState('reconnecting')
    es.onmessage = (e) => {
      try {
        const ev: StepEvent = JSON.parse(e.data)
        dispatch(ev)
      } catch {
        // ignore malformed SSE line
      }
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

  const filtered = incidents.filter((i) => {
    const matchText = i.run_id.toLowerCase().includes(filter.toLowerCase())
    const matchStatus = statusFilter === 'all' || i.status === statusFilter
    return matchText && matchStatus
  })

  return (
    <div>
      <header className="header">
        <div>
          <strong>CI-Medic</strong>{' '}
          <span className={`badge ${killed ? 'killed' : ''}`}>{killed ? 'killed' : 'idle'}</span>{' '}
          <span>Runs: {incidents.length}</span>{' '}
          <span>Tokens: {timeline.totalTokens}</span>{' '}
          <span>Cost: ${timeline.totalCost.toFixed(4)}</span>
        </div>
        <button className="kill-btn" onClick={handleKill} disabled={killed}>
          {killed ? 'KILLED' : 'KILL'}
        </button>
      </header>

      {killed && <div className="banner">KILLED — Agent execution halted via kill switch.</div>}
      {sseState === 'reconnecting' && <div className="banner">SSE reconnecting...</div>}

      <main className="layout">
        <aside className="panel">
          <h3>Incidents</h3>
          <input
            placeholder="Search run id..."
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            style={{ width: '100%', marginBottom: 8 }}
          />
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ width: '100%', marginBottom: 8 }}>
            <option value="all">All statuses</option>
            <option value="draft_pr">draft_pr</option>
            <option value="escalate">escalate</option>
          </select>
          {filtered.length === 0 && <p>No incidents.</p>}
          {filtered.map((inc) => (
            <div
              key={inc.run_id}
              className={`incident-item ${selectedId === inc.run_id ? 'selected' : ''}`}
              onClick={() => setSelectedId(inc.run_id)}
            >
              <span>#{inc.run_id}</span>
              <span className={`badge ${inc.status}`}>{inc.status}</span>
            </div>
          ))}
        </aside>

        <section className="panel">
          <div className="tabs">
            {(['timeline', 'diff', 'report', 'audit'] as const).map((t) => (
              <button key={t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>
                {t.toUpperCase()}
              </button>
            ))}
          </div>

          {tab === 'timeline' && (
            <div>
              {timeline.steps.length === 0 && <p>Waiting for live SSE events...</p>}
              {timeline.steps.map((s, idx) => (
                <div key={idx} style={{ padding: '6px 0', borderBottom: '1px solid var(--border)' }}>
                  <strong>Step {s.step}</strong> — {s.tool || 'step'}{' '}
                  <span className={`chip ${s.verdict === 'allowed' ? 'ok' : 'blocked'}`} title={s.verdict}>
                    {s.verdict || 'allowed'}
                  </span>
                  <div>{s.hypothesis}</div>
                </div>
              ))}
            </div>
          )}

          {tab === 'diff' && <p>Diff and red -&gt; green test counts are recorded in the incident report.</p>}

          {tab === 'report' && (
            <div>
              {parseSafeMarkdown(reportText).map((line, i) => {
                if (line.kind === 'h1') return <h2 key={i}>{line.text}</h2>
                if (line.kind === 'h2') return <h3 key={i}>{line.text}</h3>
                if (line.kind === 'li') return <li key={i}>{line.text}</li>
                return <p key={i}>{line.text}</p>
              })}
            </div>
          )}

          {tab === 'audit' && (
            <div>
              <p>
                Chain status:{' '}
                <strong>{chainIntact === null ? 'unknown' : chainIntact ? 'chain intact' : 'TAMPERED'}</strong>
              </p>
              {auditRecords.map((r, i) => (
                <div key={i} style={{ fontFamily: 'monospace', fontSize: 12 }}>
                  {r.event} #{r.step} {r.tool || ''} [{(r.hash || '').slice(0, 10)}]
                </div>
              ))}
            </div>
          )}

          {selectedId && (
            <div style={{ marginTop: 16, paddingTop: 12, borderTop: '1px solid var(--border)' }}>
              <input
                placeholder="Optional approval/rejection note"
                value={decisionNote}
                onChange={(e) => setDecisionNote(e.target.value)}
              />{' '}
              <button disabled={decisionBusy} onClick={() => handleDecision('approve')}>Approve</button>{' '}
              <button disabled={decisionBusy} onClick={() => handleDecision('reject')}>Reject</button>
              {decisionStatus && <p>{decisionStatus}</p>}
            </div>
          )}
        </section>

        <aside className="panel">
          <h3>Guardrails</h3>
          <p>Policy blocks: {timeline.policyBlocks}</p>
          <p>Dry-run default: enabled</p>
          <p>Max steps: 6</p>
        </aside>
      </main>
    </div>
  )
}
