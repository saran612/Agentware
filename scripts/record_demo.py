"""Record a 1280x720 hands-off demo video of CI-Medic using Playwright."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT_DIR = Path("docs/demo")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    srv = subprocess.Popen(
        [".venv/bin/uvicorn", "backend.server:app", "--port", "8001"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(2)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(OUT_DIR),
                record_video_size={"width": 1280, "height": 720},
            )
            page = ctx.new_page()
            page.goto("http://127.0.0.1:8001/app", wait_until="networkidle")

            # Add static caption bar
            page.evaluate("""() => {
                const b = document.createElement('div');
                b.id = 'demo-cap';
                b.textContent = 'MOCK replay — CI-Medic Demo';
                b.style.cssText = 'position:fixed;bottom:8px;left:8px;background:#1A1A19;color:#FAFAF9;padding:4px 10px;font-size:12px;border-radius:4px;z-index:9999;';
                document.body.appendChild(b);
            }""")

            # 0:00 Overview
            page.wait_for_timeout(3000)

            # Incidents: Timeline, Diff, Report, Audit
            page.get_by_role("button", name="Incidents", exact=True).click()
            page.wait_for_timeout(2000)
            for tab in ("Diff", "Report", "Audit", "Timeline"):
                page.get_by_role("tab", name=tab).click()
                page.wait_for_timeout(1500)

            # Guardrails: tighten rejection
            page.get_by_role("button", name="Guardrails", exact=True).click()
            page.wait_for_timeout(1500)
            page.get_by_placeholder("New max_steps").fill("99")
            page.get_by_role("button", name="Tighten", exact=True).click()
            page.wait_for_timeout(2000)

            # Logs & AI harness
            page.get_by_role("button", name="Logs", exact=True).click()
            page.wait_for_timeout(1500)
            page.get_by_role("button", name="AI harness", exact=True).click()
            page.wait_for_timeout(1500)

            # Kill switch
            page.get_by_role("button", name="Kill", exact=True).click()
            page.wait_for_timeout(2000)

            vid_path = page.video.path() if page.video else None
            ctx.close()
            browser.close()

        Path("KILL").unlink(missing_ok=True)
        if vid_path:
            dst_webm = OUT_DIR / "demo.webm"
            Path(vid_path).rename(dst_webm)
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(dst_webm), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(OUT_DIR / "demo.mp4")],
                capture_output=True,
                check=False,
            )
            print("Recorded:", dst_webm, "and", OUT_DIR / "demo.mp4")
    finally:
        srv.terminate()
        srv.wait(timeout=5)

    srt = (
        "1\n00:00:00,000 --> 00:00:05,000\nCI-Medic Overview: proof-gated autonomy for failed CI runs (MOCK replay).\n\n"
        "2\n00:00:05,000 --> 00:00:12,000\nIncidents view: Timeline, Diff, safe Markdown Report, and hash-chained Audit.\n\n"
        "3\n00:00:12,000 --> 00:00:18,000\nGuardrails: tighten-only policy rejects loosening (422) and logs every change.\n\n"
        "4\n00:00:18,000 --> 00:00:25,000\nLogs, AI harness, and one-click Kill switch halting execution immediately.\n"
    )
    (OUT_DIR / "captions.srt").write_text(srt, encoding="utf-8")
    (OUT_DIR / "voiceover.txt").write_text(
        "CI-Medic Overview: proof-gated autonomy for failed CI runs.\n"
        "Incidents view: Timeline, Diff, safe Markdown Report, and hash-chained Audit.\n"
        "Guardrails: tighten-only policy rejects loosening.\n"
        "One-click Kill switch halts execution immediately.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
