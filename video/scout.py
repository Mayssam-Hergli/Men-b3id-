"""Scout the real app: screenshots of each state the shot list needs (no recording)."""
import sys, time
from playwright.sync_api import sync_playwright

OUT = sys.argv[1] if len(sys.argv) > 1 else "video/build/scout"
import os; os.makedirs(OUT, exist_ok=True)

def shot(page, name, full=False):
    page.screenshot(path=f"{OUT}/{name}.png", full_page=full)

def wait_idle(page, t=1.0):
    # Streamlit shows a "Running..." status widget while a script run is in progress
    time.sleep(.4)
    for _ in range(120):
        if not page.locator('[data-testid="stStatusWidget"]').is_visible():
            break
        time.sleep(.25)
    time.sleep(t)

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1746, "height": 982}, device_scale_factor=1.1)
    page.goto("http://localhost:8501/?page=0"); wait_idle(page, 3)
    sb = page.locator('[data-testid="stSidebar"]')
    sb.get_by_text("data/real").first.click(); time.sleep(.5)
    page.get_by_role("option", name="fake_data").click(); wait_idle(page, 3)
    shot(page, "00_top")
    page.get_by_role("tab", name="Lab replay").click(); wait_idle(page)
    shot(page, "01_replay", full=True)
    page.get_by_role("tab", name="Follow one sample").click(); wait_idle(page)
    shot(page, "02_follow", full=True)
    page.get_by_text("Fingerprint", exact=True).last.click(); wait_idle(page)
    shot(page, "03_fp", full=True)
    page.get_by_text("Verdict", exact=True).last.click(); wait_idle(page)
    shot(page, "04_verdict", full=True)
    page.get_by_role("tab", name="Tamper test").click(); wait_idle(page)
    shot(page, "05_tamper", full=True)
    page.get_by_role("button", name="Tamper and re-run").click(); wait_idle(page, 2)
    shot(page, "06_tampered", full=True)
    sb.get_by_text("06 · Suspects").click(); wait_idle(page, 2)
    shot(page, "07_suspects")
    b.close()
