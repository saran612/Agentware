# AGENT.md

CI-Medic is an unattended incident-response agent for failed GitHub Actions `workflow_run` events.

## Loop
1. **OBSERVE**: Fetch logs, run metadata, recent commits.
2. **PLAN**: Form structured hypothesis, evidence, next tool.
3. **ACT**: Execute one tool call through the policy engine.
4. **VERIFY**: Check whether the tool result supports the hypothesis.
5. **REPORT**: Open a draft PR (`ci-medic/*`) or escalate with an incident summary.

## Models & Backends
- **Primary**: `GeminiLLM` (`gemini-2.5-flash` or `GEMINI_MODEL` via `GET /v1beta/models`, `x-goog-api-key` header, JSON schema output, `GEMINI_RPM` rate limiter).
- **Offline**: `MockLLM` replays `fixtures/*/mock_responses.json` with no API key.
- **Unverified**: `AnthropicLLM` and `OllamaLLM` are present in `src/ci_medic/llm.py` but unverified against live APIs.
- Max 6 steps per incident
- Max 3 repair attempts
- Wall-clock 10 min
- Token/cost budget per incident
