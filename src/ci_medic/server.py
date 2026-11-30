"""FastAPI webhook, kill switch, and live SSE monitor server."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse

app = FastAPI(title="CI-Medic", version="0.1.0")

_ACTIVE_TASKS: set[asyncio.Task[Any]] = set()
_EVENT_LOG: list[dict[str, Any]] = []


def register_task(task: asyncio.Task[Any]) -> None:
    _ACTIVE_TASKS.add(task)
    task.add_done_callback(_ACTIVE_TASKS.discard)


def publish_event(event: dict[str, Any]) -> None:
    _EVENT_LOG.append(event)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook/github")
def github_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    action = payload.get("action")
    wf = payload.get("workflow_run", {})
    conclusion = wf.get("conclusion")
    run_id = wf.get("id")
    if action == "completed" and conclusion == "failure":
        return {"accepted": True, "workflow_run_id": run_id}
    return {"accepted": False, "reason": "not_a_failed_workflow_run"}


@app.post("/kill")
def kill_switch() -> dict[str, Any]:
    cancelled = 0
    for task in list(_ACTIVE_TASKS):
        if not task.done():
            task.cancel()
            cancelled += 1
    publish_event({"event": "KILLED", "cancelled_tasks": cancelled})
    return {"killed": True, "cancelled_tasks": cancelled}


@app.get("/events")
async def sse_events() -> StreamingResponse:
    async def gen():
        for ev in _EVENT_LOG[-50:]:
            yield f"data: {json.dumps(ev)}\n\n"
            await asyncio.sleep(0)

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/incidents")
def list_incidents() -> dict[str, Any]:
    reports_dir = Path("reports")
    items = []
    if reports_dir.exists():
        for p in sorted(reports_dir.glob("*.md")):
            items.append({"run_id": p.stem, "report_path": str(p)})
    return {"incidents": items}


@app.get("/reports/{run_id}")
def get_report(run_id: str) -> dict[str, str]:
    p = Path("reports") / f"{run_id}.md"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Report not found")
    return {"run_id": run_id, "content": p.read_text(encoding="utf-8")}


@app.post("/incidents/{run_id}/approve")
def approve_incident(run_id: str) -> dict[str, Any]:
    from ci_medic.audit import AuditLogger

    trail = AuditLogger(Path("traces") / f"decisions_{run_id}.jsonl")
    trail.append({"event": "DECISION", "run_id": run_id, "decision": "approved"})
    return {"status": "approved", "run_id": run_id}


@app.post("/incidents/{run_id}/reject")
def reject_incident(run_id: str) -> dict[str, Any]:
    from ci_medic.audit import AuditLogger

    trail = AuditLogger(Path("traces") / f"decisions_{run_id}.jsonl")
    trail.append({"event": "DECISION", "run_id": run_id, "decision": "rejected"})
    return {"status": "rejected", "run_id": run_id}


@app.get("/monitor", response_class=HTMLResponse)
def monitor_page() -> str:
    return """<!doctype html>
<html><head><title>CI-Medic Live Monitor</title>
<style>body{font-family:sans-serif;margin:20px} #kill{background:#c00;color:#fff;padding:12px 24px;font-weight:bold;border:none;cursor:pointer}</style>
</head>
<body>
<h1>CI-Medic Live Monitor</h1>
<button id="kill" onclick="fetch('/kill',{method:'POST'})">KILL</button>
<h2>Incidents</h2>
<ul id="incidents"></ul>
<h2>Live Timeline (SSE)</h2>
<pre id="log"></pre>
<script>
fetch('/incidents').then(r=>r.json()).then(d=>{
  const ul=document.getElementById('incidents');
  (d.incidents||[]).forEach(i=>{
    const li=document.createElement('li');
    li.innerHTML = i.run_id + ' <button onclick="fetch(\'/incidents/'+i.run_id+'/approve\',{method:\'POST\'})">Approve</button> <button onclick="fetch(\'/incidents/'+i.run_id+'/reject\',{method:\'POST\'})">Reject</button>';
    ul.appendChild(li);
  });
});
const es = new EventSource('/events');
es.onmessage = (e) => {
  document.getElementById('log').textContent += e.data + '\\n';
};
</script>
</body></html>"""
