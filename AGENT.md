# AGENT.md

CI-Medic is an unattended incident-response agent for failed GitHub Actions `workflow_run` events.

## Loop
1. **OBSERVE**: Fetch logs, run metadata, recent commits.
2. **PLAN**: Form structured hypothesis, evidence, next tool.
3. **ACT**: Execute one tool call through the policy engine.
4. **VERIFY**: Check whether the tool result supports the hypothesis.
5. **REPORT**: Open a draft PR (`ci-medic/*`) or escalate with an incident summary.

## Hard Caps
- Max 6 steps per incident
- Max 3 repair attempts
- Wall-clock 10 min
- Token/cost budget per incident
