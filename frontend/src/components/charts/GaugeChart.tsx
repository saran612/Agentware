import React from 'react'

export function GaugeChart({ value, ariaLabel }: { value: number; ariaLabel: string }) {
  const pct = Math.max(0, Math.min(1, value))
  const r = 50
  const half = Math.PI * r
  return (
    <svg role="img" aria-label={ariaLabel} viewBox="0 0 140 90" style={{ width: 160, height: 100 }}>
      <path d="M 20 75 A 50 50 0 0 1 120 75" fill="none" stroke="var(--border)" strokeWidth="12" />
      <path
        d="M 20 75 A 50 50 0 0 1 120 75"
        fill="none"
        stroke="var(--chart-2)"
        strokeWidth="12"
        strokeDasharray={`${pct * half} ${half}`}
      />
      <text x="70" y="70" textAnchor="middle" fontSize="18" fontWeight="600" fill="var(--text)">{Math.round(pct * 100)}%</text>
    </svg>
  )
}
