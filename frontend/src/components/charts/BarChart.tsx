import React from 'react'

export interface BarDatum {
  label: string
  value: number
}

export function BarChart({ data, ariaLabel }: { data: BarDatum[]; ariaLabel: string }) {
  const max = Math.max(1, ...data.map((d) => d.value))
  return (
    <svg role="img" aria-label={ariaLabel} viewBox="0 0 360 160" style={{ width: '100%', height: 160 }}>
      {data.slice(0, 8).map((d, i) => {
        const w = 32
        const x = 16 + i * 42
        const h = Math.max(2, (d.value / max) * 110)
        const y = 130 - h
        return (
          <g key={d.label}>
            <title>{`${d.label}: ${d.value}`}</title>
            <rect x={x} y={y} width={w} height={h} rx={2} fill={`var(--chart-${(i % 6) + 1})`} />
            <text x={x + w / 2} y={146} textAnchor="middle" fontSize="10" fill="var(--text-muted)">{d.label.slice(0, 6)}</text>
          </g>
        )
      })}
    </svg>
  )
}
