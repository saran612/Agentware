import React from 'react'

export function Sparkline({ values, ariaLabel }: { values: number[]; ariaLabel: string }) {
  if (values.length === 0) return null
  const max = Math.max(1, ...values)
  const pts = values.map((v, i) => `${(i / Math.max(1, values.length - 1)) * 80},${24 - (v / max) * 20}`).join(' ')
  return (
    <svg role="img" aria-label={ariaLabel} viewBox="0 0 80 26" style={{ width: 80, height: 24 }}>
      <polyline fill="none" stroke="var(--chart-1)" strokeWidth="1.5" points={pts} />
    </svg>
  )
}
