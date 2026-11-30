# Submission Checklist

1. **Make repo public**: Ensure `https://github.com/saran612/Agentware` is public and `.env` is untracked (`git ls-files .env` is empty).
2. **Verify tests & traces**:
   ```bash
   make test
   for f in traces/*.jsonl; do uv run ci-medic verify "$f"; done
   ```
3. **Record 3-minute demo video** (see `demo/DEMO_SCRIPT.md`):
   ```bash
   bash scripts/demo.sh
   ```
4. **Submit form**:
   - **Team:** saran karthick (`saran612`)
   - **Track:** Track 5: Developer Workflow
   - **Repo URL:** `https://github.com/saran612/Agentware`
   - **Video URL:** `<paste recorded demo URL>`
