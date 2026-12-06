"""Edit the real take into ALETHEIA-demo.mp4 (+ .srt, voiceover-script.txt). python video/build.py"""
import json, bisect, re, subprocess, os
from PIL import Image
from playwright.sync_api import sync_playwright

B, OUT = "video/build", "video"
W, H, FPS = 1920, 1080, 30
d = json.load(open(f"{B}/take.json")); F = d["frames"]; T0 = d["marks"]["s0"]; M = {k: v - T0 for k, v in d["marks"].items()}
Fr = [f - T0 for f in F]

# ---------------------------------------------------------------- narration (real words) + timing
VO = ["Simulated lab, real question: infection, or the bench? ALETHEIA would have raised the alarm on run five, fifteen days before the contact tracing.",
      "Replayed on past runs only, the alarm points to hood H2. An association, not a proven cause.",
      "Test T113: late signal, no CSF infection sign, a stronger neighbour in well six. Probable contamination, confidence zero point eight seven, each clue traced to its file.",
      "Change one Ct, and the Merkle root changes. Nobody rewrites a verdict quietly.",
      "A hundred and eighteen tests judged. It warns; the technician decides. This is ALETHEIA."]
SPOKEN = [("Aleh-thee-ah", "ALETHEIA"), ("H two", "H2"), ("T one-thirteen", "T113"), ("C S F", "CSF"), ("C T", "Ct")]
D = [10.72, 7.00, 13.44, 6.01, 6.59]          # speech length of s0..s4 (trailing silence trimmed)
LEAD, GAP, TAIL = .3, .5, .8
A = [LEAD]; S = [0.0]                           # audio starts, scene starts
for i in range(1, 5):
    S.append(A[-1] + D[i - 1] + GAP); A.append(S[-1])
TOTAL = A[4] + D[4] + TAIL
S.append(TOTAL)

# ---------------------------------------------------------------- edit decision list (source seconds from the take)
Z = 1.4
def punch(box, t_in, t_out, z=Z):
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return [(t_in, 1, cx, cy), (t_in + .3, z, cx, cy), (t_out - .3, z, cx, cy), (t_out, 1, cx, cy)]
bx = d["boxes"]
def union(*ks): return [min(bx[k][0] for k in ks), min(bx[k][1] for k in ks), max(bx[k][2] for k in ks), max(bx[k][3] for k in ks)]
L0 = S[1] - S[0]; L1 = S[2] - S[1]; L2 = S[3] - S[2]; L3 = S[4] - S[3]
SC = [  # per scene: clips (src_start, dur, keyframes in clip time)
    [(0.0, L0, punch(union("s0_lead", "s0_tiles_first", "s0_tiles_last"), 1.8, L0 - .2, 1.3))],
    [(13.6, 3.0, []),
     (23.0, 2.5, punch([878, 600, 1078, 900], .1, 2.5)),                  # red ALARM line at R05 (monitor)
     (M["sus"] + .6, L1 - 5.5, punch([418, 270, 860, 340], .1, L1 - 5.5))],  # last sentence of the Top suspect box
    [(41.0, 4.5, punch(union("s2_fp", "s2_fp_title"), 1.2, 4.5)),
     (M["vd"] - .6, L2 - 4.5, [(.4, 1, 1120, 700), (.7, 1.35, 1120, 690), (5.2, 1.35, 1120, 690), (6.2, 1.35, 1120, 860),
                               (L2 - 4.5 - .3, 1.35, 1120, 860), (L2 - 4.5, 1, 1120, 860)])],
    [(M["tclick"] - 1.6, 1.8, []),
     (M["tres"], L3 - 1.8, punch(union("s3_hash0", "s3_hash1", "s3_badge"), .2, L3 - 1.8, 1.3))],
]
LT = [("Alarm on run 5, 15 days before the contact tracing", 2.1, L0 - .3),
      ("This is an association, not a proven cause.", 4.0, L1),
      ("▲ Probable contamination · confidence 0.87", 7.2, L2),
      ("✗ Root changed: the seal exposes the edit", 2.2, L3)]
CARD = ["118 tests judged · 7 probable contaminations · 10 justified inconclusive", "It warns; the technician decides.",
        "46 automated tests · simulated data only", "github.com/Mayssam-Hergli/Men-b3id- · BIOCRYPT 1.0 · INSAT Tunis"]
CARD_T = [.3, 2.2, 4.0, 5.0]

# ---------------------------------------------------------------- overlays rendered as HTML in Archivo
FONT = "<link href='https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..900&display=swap' rel='stylesheet'>"
BASE = "html,body{margin:0;width:1920px;height:1080px;background:transparent;font-family:Archivo,Arial,sans-serif}"
def html(body, css=""): return f"<html><head>{FONT}<style>{BASE}{css}</style></head><body>{body}</body></html>"
CORNER = ".c{position:absolute;left:28px;bottom:26px;padding:7px 14px;background:rgba(241,241,241,.94);border:2px solid #13355B;color:#13355B;font-weight:700;font-size:22px}"
LTCSS = ".l{position:absolute;left:300px;bottom:70px;max-width:1300px;padding:16px 28px 16px 24px;background:#13355B;color:#fff;font-weight:800;font-size:40px;border-left:10px solid #D9622B;box-shadow:0 6px 24px rgba(0,0,0,.25)}"
CARDCSS = ("body{background:#13355B!important;color:#F1F1F1}.w{position:absolute;left:150px;top:150px;font-weight:900;font-size:120px;letter-spacing:-.02em}"
           ".bar{position:absolute;left:150px;top:300px;width:220px;height:12px;background:#D9622B}"
           ".k{position:absolute;left:150px;font-weight:700;font-size:44px}.k.o{color:#D9622B;font-weight:900;font-size:60px}.k.s{font-size:32px;font-weight:600;color:#C9D3E0}")
def render_overlays():
    os.makedirs(f"{B}/ov", exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": W, "height": H})
        def snap(h, name, transparent=True):
            pg.set_content(h); pg.wait_for_load_state("networkidle"); pg.evaluate("document.fonts.ready")
            pg.screenshot(path=f"{B}/ov/{name}.png", omit_background=transparent)
        snap(html("<div class=c>Simulated data · not clinical</div>", CORNER), "corner")
        for i, (t, *_ ) in enumerate(LT): snap(html(f"<div class=l>{t}</div>", LTCSS), f"lt{i}")
        tops, cls = [380, 500, 620, 700], ["k", "k o", "k s", "k s"]
        for n in range(5):
            lines = "".join(f"<div class='{cls[i]}' style='top:{tops[i]}px'>{CARD[i]}</div>" for i in range(n))
            snap(html(f"<div class=w>ALETHEIA</div><div class=bar></div>{lines}", CARDCSS), f"card{n}", transparent=False)
        b.close()

# ---------------------------------------------------------------- compositor
_cache = {}
def src(t):
    k = max(0, bisect.bisect_right(Fr, t) - 1)
    if k not in _cache:
        _cache.clear(); _cache[k] = Image.open(f"{B}/frames/{k + 1:05d}.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    return _cache[k]
def ease(x): x = min(max(x, 0), 1); return x * x * (3 - 2 * x)
def view(kf, t):
    if not kf: return 1, W / 2, H / 2
    if t <= kf[0][0]: return kf[0][1:]
    for a, b in zip(kf, kf[1:]):
        if t <= b[0]:
            u = ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 1
            return tuple(a[i] + (b[i] - a[i]) * u for i in (1, 2, 3))
    return kf[-1][1:]
def zoomed(im, z, cx, cy):
    if z <= 1.001: return im
    w, h = W / z, H / z; x0 = min(max(cx - w / 2, 0), W - w); y0 = min(max(cy - h / 2, 0), H - h)
    return im.crop((round(x0), round(y0), round(x0 + w), round(y0 + h))).resize((W, H), Image.LANCZOS)
def clip_frame(c, tl):
    s0, dur, kf = c
    return zoomed(src(s0 + min(tl, dur + .3)), *view(kf, tl))
XF = .3
def scene_frame(i, tl):            # tl = time in scene
    if i == 4:
        n = sum(tl >= x for x in CARD_T); im = OV[f"card{n}"]
        if n and tl - CARD_T[n - 1] < .4: im = Image.blend(OV[f"card{n-1}"], im, (tl - CARD_T[n - 1]) / .4)
        return im.copy()
    t = 0
    for j, c in enumerate(SC[i]):
        if tl < t + c[1] or j == len(SC[i]) - 1:
            im = clip_frame(c, tl - t)
            if j > 0 and tl - t < XF / 2:   # short dissolve between sub-clips
                im = Image.blend(clip_frame(SC[i][j - 1], tl - t + SC[i][j - 1][1]), im, .5 + (tl - t) / XF)
            break
        t += c[1]
    text, a, b = LT[i]
    if a <= tl <= b:
        al = min(1, (tl - a) / .25, (b - tl) / .25 + .0)
        ov = OV[f"lt{i}"]
        if al < 1: ov = ov.copy(); ov.putalpha(ov.getchannel("A").point(lambda v: int(v * al)))
        im = im.copy(); im.paste(ov, (0, 0), ov)
    return im
def frame(t):
    i = min(bisect.bisect_right(S, t) - 1, 4)
    im = scene_frame(i, t - S[i])
    if i > 0 and t - S[i] < XF / 2:                       # 0.3 s cross-fade centred on the scene cut
        im = Image.blend(scene_frame(i - 1, t - S[i - 1]), im, .5 + (t - S[i]) / XF)
    elif i < 4 and S[i + 1] - t < XF / 2:
        im = Image.blend(im, scene_frame(i + 1, t - S[i + 1]), .5 - (S[i + 1] - t) / XF)
    im = im.copy() if im.mode == "RGB" else im.convert("RGB")
    im.paste(OV["corner"], (0, 0), OV["corner"])
    return im

# ---------------------------------------------------------------- audio, captions, script
def audio():
    ins, fl = [], []
    for i in range(5):
        ins += ["-i", f"{B}/s{i}.mp3"]
        fl.append(f"[{i}:a]atrim=0:{D[i]},asetpts=PTS-STARTPTS,adelay={int(A[i]*1000)}:all=1[a{i}]")
    fl.append("".join(f"[a{i}]" for i in range(5)) + f"amix=inputs=5:normalize=0,apad,atrim=0:{TOTAL},loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[o]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex", ";".join(fl), "-map", "[o]", f"{B}/voice.wav"], check=True)
def ts(x): return f"{int(x//3600):02d}:{int(x%3600//60):02d}:{int(x%60):02d},{int(round(x%1*1000))%1000:03d}"
def captions():
    cues = []
    for i in range(5):
        vt = open(f"{B}/s{i}.vtt", encoding="utf-8").read()
        for a, b, txt in re.findall(r"(\d\d:\d\d:\d\d[.,]\d+) --> (\d\d:\d\d:\d\d[.,]\d+)\s*\n(.+?)(?:\n\n|\Z)", vt, re.S):
            sec = lambda s: sum(float(x) * m for x, m in zip(s.replace(",", ".").split(":"), (3600, 60, 1)))
            txt = " ".join(txt.split())
            for sp, real in SPOKEN: txt = txt.replace(sp, real)
            a, b = A[i] + sec(a), min(A[i] + sec(b), A[i] + D[i])
            words = txt.split()
            if len(txt) > 84:                               # long sentence: two cues, split at the comma nearest the middle
                cut = min((k for k in range(1, len(words)) if words[k - 1].endswith(",")), key=lambda k: abs(k - len(words) / 2), default=len(words) // 2)
                m = a + (b - a) * len(" ".join(words[:cut])) / len(txt)
                cues += [(a, m, " ".join(words[:cut])), (m, b, " ".join(words[cut:]))]
            else:
                cues.append((a, b, txt))
    def wrap(t):
        if len(t) <= 42: return t
        w = t.split(); best = min(range(1, len(w)), key=lambda k: abs(len(" ".join(w[:k])) - len(t) / 2))
        return " ".join(w[:best]) + "\n" + " ".join(w[best:])
    with open(f"{OUT}/ALETHEIA-demo.srt", "w", encoding="utf-8") as f:
        for n, (a, b, t) in enumerate(cues, 1): f.write(f"{n}\n{ts(a)} --> {ts(b)}\n{wrap(t)}\n\n")
    assert " ".join(c[2] for c in cues).split() == " ".join(VO).split(), "captions differ from the voiceover"
    names = ["S0 · Hook", "S1 · The alarm", "S2 · One sample", "S3 · The seal", "S4 · Close"]
    with open(f"{OUT}/voiceover-script.txt", "w", encoding="utf-8") as f:
        f.write("ALETHEIA demo · voiceover (93 words) · voice: en-US-AvaMultilingualNeural (edge-tts), rate +0%\n"
                "Simulated data (fake_data), not clinical.\n\n")
        for i in range(5): f.write(f"{names[i]}  [{ts(A[i])[3:8]}–{ts(A[i]+D[i])[3:8]}]\n{VO[i]}\n\n")
        f.write("Pronunciation: ALETHEIA = a-leh-THEE-a · PCR, CSF, Ct = letter by letter · T113 = \"T one-thirteen\" · H2 = \"H two\" · Merkle = \"MER-kul\"\n")

if __name__ == "__main__":
    render_overlays()
    OV = {os.path.splitext(f)[0]: Image.open(f"{B}/ov/{f}").convert("RGBA" if not f.startswith("card") else "RGB") for f in os.listdir(f"{B}/ov")}
    audio(); captions()
    n = round(TOTAL * FPS)
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                            "-i", f"{B}/voice.wav", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(FPS),
                            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", f"{OUT}/ALETHEIA-demo.mp4"], stdin=subprocess.PIPE)
    for k in range(n):
        enc.stdin.write(frame(k / FPS).tobytes())
        if k in (int(t * FPS) for t in (5, 15, 21, 27, 36, 43)): frame(k / FPS).resize((640, 360)).save(f"{B}/qa_{k:04d}.jpg")
    enc.stdin.close(); enc.wait()
    print("scenes", [round(x, 2) for x in S], "total", round(TOTAL, 2))
