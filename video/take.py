"""One continuous take of the REAL running app on fake_data (Chrome screencast frames + markers).
python video/take.py   (app must be running on :8501)"""
import os, re, json, time, base64, shutil
from playwright.sync_api import sync_playwright

B = "video/build"; FR = f"{B}/frames"
shutil.rmtree(FR, ignore_errors=True); os.makedirs(FR)
DSF = 1.1                      # browser zoom 110% on a 1920x1080 frame
frames, marks, boxes = [], {}, {}

CURSOR = """
(() => { const add = () => { if (document.getElementById('__dot')) return;
  const d = document.createElement('div'); d.id='__dot';
  d.style.cssText='position:fixed;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;background:rgba(217,98,43,.55);border:2px solid rgba(19,53,91,.8);pointer-events:none;z-index:2147483647;transition:transform .15s';
  document.body.appendChild(d);
  addEventListener('mousemove', e => { d.style.left=e.clientX+'px'; d.style.top=e.clientY+'px'; }, true);
  addEventListener('mousedown', e => { const r=document.createElement('div');
    r.style.cssText=`position:fixed;left:${e.clientX}px;top:${e.clientY}px;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;border:3px solid rgba(217,98,43,.9);pointer-events:none;z-index:2147483646;transition:transform .5s ease-out,opacity .5s ease-out`;
    document.body.appendChild(r); requestAnimationFrame(()=>{r.style.transform='scale(3)';r.style.opacity='0'}); setTimeout(()=>r.remove(),600); }, true); };
  if (document.body) add(); else addEventListener('DOMContentLoaded', add); })();"""


def main():
    with sync_playwright() as p:
        br = p.chromium.launch()
        page = br.new_page(viewport={"width": 1746, "height": 982}, device_scale_factor=DSF)
        page.add_init_script(CURSOR)
        W = page.wait_for_timeout
        mouse = [873, 491]

        def idle(extra=800, cap=40000):
            W(400); t0 = time.time()
            while page.locator('[data-testid="stStatusWidget"]').is_visible() and (time.time() - t0) * 1000 < cap:
                W(200)
            W(extra)

        def glide(x, y, ms=700):
            n = max(8, ms // 25)
            page.mouse.move(x, y, steps=n); mouse[:] = [x, y]

        def click(loc, ms=700):
            loc.scroll_into_view_if_needed(); bb = loc.bounding_box()
            glide(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2, ms); W(150); page.mouse.down(); W(60); page.mouse.up()

        def box(name, loc, grow=(0, 0, 0, 0)):
            try:
                bb = loc.bounding_box(timeout=3000)
            except Exception:
                bb = None
            if bb:   # frame pixels
                l, t, r, b = grow
                boxes[name] = [(bb["x"] - l) * DSF, (bb["y"] - t) * DSF, (bb["x"] + bb["width"] + r) * DSF, (bb["y"] + bb["height"] + b) * DSF]
            return bb

        def mark(n): marks[n] = time.time()

        def center(loc):
            loc.evaluate("e => e.scrollIntoView({behavior:'smooth', block:'center'})"); W(900)

        page.goto("http://localhost:8501/?page=0"); idle(2500)
        sb = page.locator('[data-testid="stSidebar"]')
        sb.locator('[data-testid="stSelectbox"]').first.click(); W(400)
        page.get_by_role("option", name="fake_data").click(); idle(3000)
        assert sb.locator('[data-testid="stSelectbox"] input').first.input_value() == "fake_data", "dataset selector does not show fake_data"
        page.mouse.move(*mouse)

        cdp = page.context.new_cdp_session(page)
        def on_frame(ev):
            frames.append(ev["metadata"]["timestamp"])
            open(f"{FR}/{len(frames):05d}.jpg", "wb").write(base64.b64decode(ev["data"]))
            cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        cdp.on("Page.screencastFrame", on_frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": 1920, "maxHeight": 1080, "everyNthFrame": 1})
        W(500)

        # S0 hook: headline + six tiles
        mark("s0"); lead = page.locator("p.lead").first
        lb = box("s0_lead", lead); tiles = page.locator(".tile")
        tb = box("s0_tiles_last", tiles.nth(5)); box("s0_tiles_first", tiles.nth(0))
        glide(lb["x"] + 80, lb["y"] + lb["height"] + 60, 1500); W(1500)
        glide(tb["x"] + tb["width"] / 2, tb["y"] + tb["height"] / 2, 3500); W(7000)

        # S1 alarm: replay, fast, play, monitor, then Suspects page
        mark("s1"); click(page.get_by_role("tab", name="Lab replay")); idle(600)
        click(page.locator('[data-testid="stButtonGroup"] button:visible', has_text=re.compile(r"^fast$")), 500); idle(300)
        click(page.get_by_role("button", name="Play the lab"), 500); mark("play"); W(3500)
        mon = page.get_by_text("Alarm monitor: watch").first
        center(mon); mark("mon")
        W(5500)  # replay passes R05 and keeps going (fast = 0.9 s / run)
        a = page.locator("text.annotation-text").filter(has_text=re.compile(r"^ALARM$")).last
        box("s1_alarm", a, (60, 10, 60, 240)); box("s1_mon", page.locator('[data-testid="stPlotlyChart"]:visible').last)
        glide(*(lambda bb: (bb["x"] + 10, bb["y"] + 40))(a.bounding_box() or {"x": 900, "y": 500}), 900); W(2500)
        mark("mon_end")
        click(sb.get_by_text("06 · Suspects"), 900); idle(1200); mark("sus")
        h = page.locator(".headline").first; center(h); box("s1_sus", h); W(3500)

        # S2 one sample: T113 -> Fingerprint -> Verdict
        click(sb.get_by_text("00 · Digital twin"), 800); idle(1500)
        mark("s2"); click(page.get_by_role("tab", name="Follow one sample")); idle(800)
        seg = lambda name: page.locator('[data-testid="stButtonGroup"] button:visible', has_text=re.compile(rf"^{name}$"))
        click(seg("Fingerprint")); idle(800); mark("fp")
        fp = page.get_by_text(re.compile(r"Contamination Fingerprint of")).first; center(fp)
        box("s2_fp", page.locator('[data-testid="stPlotlyChart"]:visible').first); box("s2_fp_title", fp); W(4000)
        click(seg("Verdict")); idle(800)
        j = page.locator("p", has_text="Justification.").first; center(j); mark("vd")
        box("s2_just", j, (10, 160, 10, 10)); ev = page.locator("p", has_text="Evidence (file · column).").first
        box("s2_ev", ev); jb = j.bounding_box(); glide(jb["x"] + 200, jb["y"] + jb["height"] / 2, 1500); W(5000)
        eb = ev.bounding_box(); glide(eb["x"] + eb["width"] * .7, eb["y"] + eb["height"] / 2, 2500); W(3500)
        page.screenshot(path=f"{B}/check_verdict.png")

        # S3 seal: tamper test with defaults
        mark("s3"); click(page.get_by_role("tab", name="Tamper test")); idle(800)
        btn = page.get_by_role("button", name="Tamper and re-run"); center(btn)
        page.screenshot(path=f"{B}/check_tamper_defaults.png")
        click(btn, 900); mark("tclick"); idle(1000, 90000)
        badge = page.get_by_text(re.compile(r"ROOT CHANGED")).first
        h1 = page.locator(".hash").first; center(h1); mark("tres")
        box("s3_hash0", page.locator(".hash").nth(0)); box("s3_hash1", page.locator(".hash").nth(1)); box("s3_badge", badge)
        bb = badge.bounding_box(); glide(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2, 1500); W(5500)
        page.screenshot(path=f"{B}/check_tamper_result.png")
        mark("end")
        cdp.send("Page.stopScreencast"); W(300); br.close()
    json.dump(dict(frames=frames, marks=marks, boxes=boxes), open(f"{B}/take.json", "w"), indent=1)
    print(len(frames), "frames;", {k: round(v - marks["s0"], 2) for k, v in marks.items()})
    print(json.dumps({k: [round(x) for x in v] for k, v in boxes.items()}))


if __name__ == "__main__":
    main()
