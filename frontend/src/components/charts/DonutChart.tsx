import React from 'react'

export interface DonutDatum {
  label: string
  value: number
}

export function DonutChart({ data, ariaLabel }: { data: DonutDatum[]; ariaLabel: string }) {
  const total = data.reduce((s, d) => s + d.value, 0)
  const r = 48
  const c = 2 * Math.PI * r
  let offset = 0
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 16, width: '100%' }}>
      <svg role="img" aria-label={ariaLabel} viewBox="0 0 130 130" style={{ width: 130, height: 130 }}>
        {data.map((d, i) => {
          const frac = total > 0 ? d.value / total : 0
          const dash = frac * c
          const el = (
            <circle
              key={d.label}
              cx="65"
              cy="65"
              r={r}
              fill="none"
              stroke={`var(--chart-${(i % 6) + 1})`}
              strokeWidth="16"
              strokeDasharray={`${dash} ${c - dash}`}
              strokeDashoffset={-offset}
            >
              <title>{`${d.label}: ${d.value}`}</title>
            </circle>
          )
          offset += dash
          return el
        })}
        <text x="65" y="70" textAnchor="middle" fontSize="16" fontWeight="600" fill="var(--text)">{total}</text>
      </svg>
      <div style={{ fontSize: 12 }}>
        {data.map((d, i) => (
          <div key={d.label} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ width: 8, height: 8, background: `var(--chart-${(i % 6) + 1})`, display: 'inline-block' }} />
            <span>{d.label}: <strong className="num">{d.value}</strong></span>
          </div>
        ))}
      </div>
    </div>
  )
}
