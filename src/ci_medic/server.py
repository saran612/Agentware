"""FastAPI webhook, kill switch, and live SSE monitor server."""

from __future__ import annotations

import asyncio
import json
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


@app.get("/monitor", response_class=HTMLResponse)
def monitor_page() -> str:
    return """<!doctype html>
<html><head><title>CI-Medic Live Monitor</title></head>
<body>
<h1>CI-Medic Live Monitor</h1>
<pre id="log"></pre>
<script>
const es = new EventSource('/events');
es.onmessage = (e) => {
  document.getElementById('log').textContent += e.data + '\\n';
};
</script>
</body></html>"""
