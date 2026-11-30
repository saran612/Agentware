"""Sandbox-restricted GitHub REST client for CI-Medic."""

from __future__ import annotations

import os
from typing import Any

import httpx


class GitHubClient:
    """GitHub API client restricted to a single configured sandbox repo."""

    _BASE = "https://api.github.com"

    def __init__(
        self,
        token: str | None = None,
        repo: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.token = token or os.getenv("GITHUB_TOKEN", "")
        self.repo = repo or os.getenv("GITHUB_REPO", "")
        if not self.repo or "/" not in self.repo:
            raise ValueError("GITHUB_REPO must be set as 'owner/repo'")
        self._client = client or httpx.Client(timeout=30.0)

    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def _assert_repo(self, target_repo: str | None) -> str:
        repo = target_repo or self.repo
        if repo != self.repo:
            raise PermissionError(f"Refusing operation on {repo!r}; restricted to {self.repo!r}")
        return repo

    def list_failed_runs(self, target_repo: str | None = None) -> list[dict[str, Any]]:
        repo = self._assert_repo(target_repo)
        r = self._client.get(
            f"{self._BASE}/repos/{repo}/actions/runs",
            params={"status": "failure", "per_page": 10},
            headers=self._headers(),
        )
        r.raise_for_status()
        return list(r.json().get("workflow_runs", []))

    def create_branch(self, branch: str, base_sha: str, target_repo: str | None = None) -> dict[str, Any]:
        repo = self._assert_repo(target_repo)
        r = self._client.post(
            f"{self._BASE}/repos/{repo}/git/refs",
            headers=self._headers(),
            json={"ref": f"refs/heads/{branch}", "sha": base_sha},
        )
        r.raise_for_status()
        return r.json()

    def open_draft_pr(
        self, branch: str, title: str, body: str, base: str = "main", target_repo: str | None = None
    ) -> dict[str, Any]:
        repo = self._assert_repo(target_repo)
        r = self._client.post(
            f"{self._BASE}/repos/{repo}/pulls",
            headers=self._headers(),
            json={"title": title, "head": branch, "base": base, "body": body, "draft": True},
        )
        r.raise_for_status()
        return r.json()

    def post_comment(self, issue_number: int, body: str, target_repo: str | None = None) -> dict[str, Any]:
        repo = self._assert_repo(target_repo)
        r = self._client.post(
            f"{self._BASE}/repos/{repo}/issues/{issue_number}/comments",
            headers=self._headers(),
            json={"body": body},
        )
        r.raise_for_status()
        return r.json()
