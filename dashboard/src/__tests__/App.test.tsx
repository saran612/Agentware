import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from '../App'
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

describe('App KILL button', () => {
  it('calls POST /kill exactly once', async () => {
    const fetchMock = vi.fn(async (url: string) => ({
      ok: true,
      json: async () => (url === '/incidents' ? { incidents: [] } : { killed: false }),
    }))
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)
    const btn = screen.getByRole('button', { name: 'KILL' })
    fireEvent.click(btn)
    const killCalls = fetchMock.mock.calls.filter((c) => c[0] === '/kill')
    expect(killCalls).toHaveLength(1)
    vi.unstubAllGlobals()
  })
})
