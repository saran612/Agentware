"""Record a ~3-minute (175s) 1280x720 hands-off demo video of CI-Medic using Playwright."""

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

            page.evaluate("""() => {
                const b = document.createElement('div');
                b.id = 'demo-cap';
                b.textContent = 'MOCK replay — CI-Medic 3-Minute Demo';
                b.style.cssText = 'position:fixed;bottom:8px;left:8px;background:#1A1A19;color:#FAFAF9;padding:4px 10px;font-size:12px;border-radius:4px;z-index:9999;';
                document.body.appendChild(b);
            }""")

            # 0:00 - 0:15 Overview page (15s)
            page.wait_for_timeout(15000)

            # 0:15 - 0:30 Top bar & mode/range filters (15s)
            page.get_by_label("Mode filter").select_option("mock")
            page.wait_for_timeout(7500)
            page.get_by_label("Mode filter").select_option("all")
            page.wait_for_timeout(7500)

            # 0:30 - 1:40 Incidents: Timeline, Diff, Report, Audit (70s)
            page.get_by_role("button", name="Incidents", exact=True).click()
            page.wait_for_timeout(15000)
            page.get_by_role("tab", name="Diff").click()
            page.wait_for_timeout(18000)
            page.get_by_role("tab", name="Report").click()
            page.wait_for_timeout(19000)
            page.get_by_role("tab", name="Audit").click()
            page.wait_for_timeout(18000)

            # 1:40 - 2:10 Guardrails: tighten-only 422 rejection (30s)
            page.get_by_role("button", name="Guardrails", exact=True).click()
            page.wait_for_timeout(10000)
            page.get_by_placeholder("New max_steps").fill("99")
            page.get_by_role("button", name="Tighten", exact=True).click()
            page.wait_for_timeout(20000)

            # 2:10 - 2:35 Kill switch mid-run (25s)
            page.get_by_role("button", name="Kill", exact=True).click()
            page.wait_for_timeout(25000)

            # 2:35 - 2:55 Logs & AI harness (20s)
            page.get_by_role("button", name="Logs", exact=True).click()
            page.wait_for_timeout(10000)
            page.get_by_role("button", name="AI harness", exact=True).click()
            page.wait_for_timeout(10000)

            # 2:55 - 3:00 Customize / Known limits (5s)
            page.get_by_role("button", name="Customize", exact=True).click()
            page.wait_for_timeout(5000)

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
    finally:
        srv.terminate()
        srv.wait(timeout=5)

    srt = (
        "1\n00:00:00,000 --> 00:00:15,000\nCI-Medic Overview: proof-gated autonomy for failed CI runs (MOCK replay).\n\n"
        "2\n00:00:15,000 --> 00:00:30,000\nTop bar: global All/Real/Mock filter, time range, dry-run status, and Kill switch.\n\n"
        "3\n00:00:30,000 --> 00:01:40,000\nIncidents: Timeline, red-to-green Diff, safe Markdown Report, and hash-chained Audit.\n\n"
        "4\n00:01:40,000 --> 00:02:10,000\nGuardrails: tighten-only policy rejects loosening (422) and logs every change.\n\n"
        "5\n00:02:10,000 --> 00:02:35,000\nOne-click Kill switch halts execution immediately and displays the Killed banner.\n\n"
        "6\n00:02:35,000 --> 00:02:55,000\nLogs and AI harness: searchable audit trail and Trap Pack results.\n\n"
        "7\n00:02:55,000 --> 00:03:00,000\nCustomize & Known limits: dry-run enforced in code; API keys never exposed.\n"
    )
    (OUT_DIR / "captions.srt").write_text(srt, encoding="utf-8")
    (OUT_DIR / "voiceover.txt").write_text(
        "0:00 CI-Medic Overview: proof-gated autonomy for failed CI runs.\n"
        "0:15 Top bar: global All/Real/Mock filter, time range, dry-run status, and Kill switch.\n"
        "0:30 Incidents: Timeline, red-to-green Diff, safe Markdown Report, and hash-chained Audit.\n"
        "1:40 Guardrails: tighten-only policy rejects loosening (422) and logs every change.\n"
        "2:10 One-click Kill switch halts execution immediately and displays the Killed banner.\n"
        "2:35 Logs and AI harness: searchable audit trail and Trap Pack results.\n"
        "2:55 Customize & Known limits: dry-run enforced in code; API keys never exposed.\n",
        encoding="utf-8",
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(OUT_DIR / "demo.mp4"), "-vf", f"subtitles={OUT_DIR / 'captions.srt'}", "-c:a", "copy", str(OUT_DIR / "demo_with_captions.mp4")],
        capture_output=True,
        check=False,
    )
    print("Done 3-minute demo export.")


if __name__ == "__main__":
    main()
