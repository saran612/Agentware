import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from '../App'
import { ChartCard } from '../components/charts/ChartCard'
import { ErrorBoundary } from '../components/ErrorBoundary'
import { parseSafeMarkdown } from '../safeMarkdown'
import { timelineReducer, TimelineState } from '../timelineReducer'

describe('safeMarkdown', () => {
  it('escapes script tags', () => {
    const lines = parseSafeMarkdown('# Hello <script>alert(1)</script>')
    expect(lines[0].text).not.toContain('<script>')
    expect(lines[0].text).toContain('&lt;script&gt;')
  })
})

describe('timelineReducer', () => {
  it('accumulates steps, tokens, cost, and policy blocks', () => {
    let state: TimelineState = { steps: [], totalTokens: 0, totalCost: 0, policyBlocks: 0 }
    state = timelineReducer(state, { step: 1, tool: 'read_log', verdict: 'allowed', tokens: 100, cost_usd: 0.001 })
    state = timelineReducer(state, { step: 2, tool: 'open_draft_pr', verdict: 'blocked', tokens: 150, cost_usd: 0.002 })
    expect(state.steps).toHaveLength(2)
    expect(state.totalTokens).toBe(150)
    expect(state.policyBlocks).toBe(1)
  })
})

describe('ErrorBoundary', () => {
  it('renders fallback on throwing child', () => {
    const Boom = () => {
      throw new Error('boom')
    }
    vi.spyOn(console, 'error').mockImplementation(() => {})
    render(<ErrorBoundary><Boom /></ErrorBoundary>)
    expect(screen.getByText('Something failed to render')).toBeTruthy()
    expect(screen.getByText('boom')).toBeTruthy()
    vi.restoreAllMocks()
  })
})

describe('App Kill button', () => {
  it('calls POST /kill exactly once', async () => {
    const fetchMock = vi.fn(async (url: string) => ({
      ok: true,
      json: async () => (url === '/incidents' ? { incidents: [] } : { killed: false }),
    }))
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    const btn = screen.getByRole('button', { name: 'Kill' })
    fireEvent.click(btn)
    const killCalls = fetchMock.mock.calls.filter((c) => c[0] === '/kill')
    expect(killCalls).toHaveLength(1)
    vi.unstubAllGlobals()
  })
})


describe('ChartCard', () => {
  it('shows Empty state when rows are empty and toggles table view', () => {
    const { rerender } = render(
      <ChartCard title="Test Chart" subtitle="Sub" rows={[]}>
        <div>chart-body</div>
      </ChartCard>
    )
    expect(screen.getByText('No data yet')).toBeTruthy()

    rerender(
      <ChartCard title="Test Chart" subtitle="Sub" rows={[{ label: 'a', value: 42 }]}>
        <div>chart-body</div>
      </ChartCard>
    )
    expect(screen.getByText('chart-body')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'View as table' }))
    expect(screen.getByText('42')).toBeTruthy()
  })
})
