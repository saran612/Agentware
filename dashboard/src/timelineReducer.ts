export interface StepEvent {
  step: number
  hypothesis?: string
  tool?: string
  verdict?: string
  tokens?: number
  cost_usd?: number
}

export interface TimelineState {
  steps: StepEvent[]
  totalTokens: number
  totalCost: number
  policyBlocks: number
}

export function timelineReducer(state: TimelineState, ev: StepEvent): TimelineState {
  const isBlocked = ev.verdict !== undefined && ev.verdict !== 'allowed'
  return {
    steps: [...state.steps, ev],
    totalTokens: ev.tokens ?? state.totalTokens,
    totalCost: ev.cost_usd ?? state.totalCost,
    policyBlocks: state.policyBlocks + (isBlocked ? 1 : 0),
  }
}
