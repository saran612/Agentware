"""Tests for sandbox-restricted GitHubClient."""

from __future__ import annotations

import httpx
import pytest

from ci_medic.github_client import GitHubClient


def test_github_client_operations_and_repo_restriction():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/actions/runs"):
            return httpx.Response(200, json={"workflow_runs": [{"id": 42, "conclusion": "failure"}]})
        if request.url.path.endswith("/git/refs"):
            return httpx.Response(201, json={"ref": "refs/heads/ci-medic/42"})
        if request.url.path.endswith("/pulls"):
            return httpx.Response(201, json={"number": 7, "draft": True})
        if request.url.path.endswith("/comments"):
            return httpx.Response(201, json={"id": 99})
        return httpx.Response(404)

    gh = GitHubClient(
        token="ghp_test_token_123",
        repo="saran612/Agentware-sandbox",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    runs = gh.list_failed_runs()
    assert len(runs) == 1 and runs[0]["id"] == 42
    assert gh.create_branch("ci-medic/42", "abc123")["ref"] == "refs/heads/ci-medic/42"
    assert gh.open_draft_pr("ci-medic/42", "Fix", "Body")["draft"] is True
    assert gh.post_comment(7, "Report")["id"] == 99

    with pytest.raises(PermissionError, match="Refusing operation"):
        gh.list_failed_runs(target_repo="other/repo")
