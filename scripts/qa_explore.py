"""Autonomous Playwright explorer for CI-Medic dashboard."""

from __future__ import annotations

from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000/app"
PAGES = ["Overview", "Incidents", "Build", "CI/CD", "Logs", "AI harness", "Guardrails", "Skills", "Customize"]


def main() -> None:
    screens = Path("docs/screens")
    screens.mkdir(parents=True, exist_ok=True)
    findings: list[tuple[str, str, str, str, str]] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for scheme in ("light", "dark"):
            for width in (1280, 900):
                ctx = browser.new_context(viewport={"width": width, "height": 720}, color_scheme=scheme)
                page = ctx.new_page()
                console_errs: list[str] = []
                net_errs: list[str] = []
                page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: console_errs.append(str(e)))
                page.on("response", lambda r: net_errs.append(f"{r.status} {r.url}") if r.status >= 400 else None)

                page.goto(BASE, wait_until="networkidle")
                for nav in PAGES:
                    btn = page.get_by_role("button", name=nav, exact=True)
                    if btn.count() > 0:
                        btn.first.click()
                        page.wait_for_timeout(200)
                    overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                    if overflow:
                        findings.append((nav, f"Horizontal overflow at {width}px ({scheme})", "medium", f"{width}px", "no"))
                    if scheme == "light" and width == 1280:
                        slug = nav.lower().replace("/", "_").replace(" ", "_")
                        page.screenshot(path=str(screens / f"{slug}.png"))

                if console_errs:
                    findings.append(("All", f"Console errors ({scheme}/{width}): {console_errs[0][:80]}", "high", "console", "no"))
                if net_errs:
                    findings.append(("All", f"HTTP >=400 ({scheme}/{width}): {net_errs[0][:80]}", "medium", "network", "no"))
                ctx.close()

        # Final step: Kill switch
        ctx = browser.new_context(viewport={"width": 1280, "height": 720})
        page = ctx.new_page()
        page.goto(BASE, wait_until="networkidle")
        kill_btn = page.get_by_role("button", name="Kill", exact=True)
        if kill_btn.count() > 0 and not kill_btn.is_disabled():
            kill_btn.click()
            page.wait_for_timeout(300)
        page.screenshot(path=str(screens / "killed.png"))
        ctx.close()
        browser.close()

    # Clean up KILL file created by QA
    Path("KILL").unlink(missing_ok=True)

    lines = [
        "# QA Report",
        "",
        "| Page | Issue | Severity | Evidence | Fixed |",
        "|---|---|---|---|---|",
    ]
    if not findings:
        lines.append("| All | No high/medium issues found | info | `docs/screens/*.png` | yes |")
    else:
        for pg, iss, sev, ev, fx in findings:
            lines.append(f"| {pg} | {iss} | {sev} | {ev} | {fx} |")
    Path("docs/QA_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"QA complete: {len(findings)} issues, screenshots in {screens}")


if __name__ == "__main__":
    main()
