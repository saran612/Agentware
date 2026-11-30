import React, { useState } from 'react'

interface Props {
  title: string
  subtitle: string
  rows: Record<string, string | number>[]
  emptyActionLabel?: string
  onEmptyAction?: () => void
  children: React.ReactNode
}

export function ChartCard({ title, subtitle, rows, emptyActionLabel, onEmptyAction, children }: Props) {
  const [asTable, setAsTable] = useState(false)

  function downloadCsv() {
    if (rows.length === 0) return
    const cols = Object.keys(rows[0])
    const csv = [cols.join(','), ...rows.map((r) => cols.map((c) => JSON.stringify(r[c] ?? '')).join(','))].join('\n')
    const blob = new Blob([csv], { type: 'text/csv' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `${title.toLowerCase().replace(/\s+/g, '_')}.csv`
    a.click()
  }

  return (
    <div className="card" style={{ minHeight: 280, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 8 }}>
        <div>
          <h3 style={{ fontSize: 16, margin: 0 }}>{title}</h3>
          <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{subtitle}</div>
        </div>
        <div style={{ display: 'flex', gap: 4 }}>
          <button className="btn compact" onClick={() => setAsTable(!asTable)}>{asTable ? 'View as chart' : 'View as table'}</button>
          <button className="btn compact" onClick={downloadCsv} disabled={rows.length === 0}>Download CSV</button>
        </div>
      </div>

      {rows.length === 0 ? (
        <div style={{ padding: 24, textAlign: 'center', color: 'var(--text-muted)' }}>
          <p>No data yet</p>
          {emptyActionLabel && onEmptyAction && <button className="btn compact primary" onClick={onEmptyAction}>{emptyActionLabel}</button>}
        </div>
      ) : asTable ? (
        <div style={{ overflowX: 'auto', maxHeight: 190 }}>
          <table>
            <thead><tr>{Object.keys(rows[0]).map((k) => <th key={k}>{k}</th>)}</tr></thead>
            <tbody>{rows.map((r, i) => <tr key={i}>{Object.values(r).map((v, j) => <td key={j} className="num">{String(v)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : (
        <div style={{ flex: 1, display: 'flex', alignItems: 'center' }}>{children}</div>
      )}
    </div>
  )
}
