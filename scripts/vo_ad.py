# 配音转化版：前段用一条原片（只截前 N 秒，干净不加字），后段换素材库镜头 + 英文配音 + 逐词高亮字幕 + 优惠收尾
# 用法：python3 scripts/vo_ad.py vo_plans/X.json --intro <解密后的原片> [--materials materials] [--out renders] [--preview]
import argparse, json, os, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser()
ap.add_argument("plan"); ap.add_argument("--intro", default="")
ap.add_argument("--materials", default="materials"); ap.add_argument("--out", default="renders")
ap.add_argument("--work", default="work_vo"); ap.add_argument("--preview", action="store_true", help="540x960 快速预览")
A = ap.parse_args()
P = json.load(open(A.plan)); NAME, MODEL = P["name"], P["model"]
K = 0.5 if A.preview else 1.0
W, H, FPS = int(1080 * K), int(1920 * K), (30 if A.preview else 60)   # 正式版 1080p60
WORK = os.path.join(A.work, NAME); os.makedirs(WORK, exist_ok=True); os.makedirs(A.out, exist_ok=True)
FONT = os.path.join(ROOT, "assets/fonts/Inter-Variable.ttf")
ENC = ["-c:v", "libx264", "-preset", "ultrafast" if A.preview else "slow", "-crf", "16", "-pix_fmt", "yuv420p",
       "-r", str(FPS), "-video_track_timescale", "15360"]
# 后段外拍镜头：轻度冷调，向前段棚拍的暗调靠拢
GRADE = ("eq=contrast=1.08:brightness=-0.03:saturation=0.85,"
         "curves=all='0/0.02 0.25/0.21 0.5/0.49 0.78/0.80 1/0.96',vignette=angle=PI/5")

def run(cmd): subprocess.run(cmd, check=True)
def spec(f):   # 打印素材的分辨率和帧率，方便确认是不是高清原片
    e = subprocess.run(["ffmpeg", "-hide_banner", "-i", f], capture_output=True, text=True).stderr
    return next((l.split("Video:")[1].strip()[:140] for l in e.splitlines() if "Video:" in l), "?")
def font(sz, weight):
    f = ImageFont.truetype(FONT, int(sz * K)); f.set_variation_by_name(weight); return f
def spaced(d, x, y, text, f, track, fill):
    ws = [d.textlength(c, font=f) for c in text]; x -= (sum(ws) + track * (len(text) - 1)) / 2
    for c, w in zip(text, ws): d.text((x, y), c, font=f, fill=fill, anchor="ls"); x += w + track

CUT = P["intro"]["cut"] if P.get("intro") else 0.0
durs = [s["dur"] for s in P["segments"]]
XF = P.get("xfade", 0.5)          # 镜头之间柔和叠化的秒数（禁止硬切）
_all = ([CUT] if CUT > 0 else []) + durs
STARTS = [0.0]
for d in _all[:-1]: STARTS.append(STARTS[-1] + d - XF)
TOTAL = STARTS[-1] + _all[-1]
SEG_ST = STARTS[1:] if CUT > 0 else STARTS        # 素材镜头在成片里的起点

# ---------- 1. 前段原片：低分辨率放大到 1080x1920（lanczos + 轻降噪 + 轻锐化），不加任何字 ----------
segs = []
o = os.path.join(WORK, "intro.mp4")
LOWRES = False
if CUT > 0:
    _sp = spec(A.intro); print("原片规格", _sp)
    import re; _m = re.search(r"(\d{3,4})x(\d{3,4})", _sp); LOWRES = bool(_m) and int(_m.group(1)) < 1000   # 低清原片才降噪锐化
if CUT > 0: segs.append(o); run(["ffmpeg", "-v", "error", "-y", "-t", f"{CUT:.3f}", "-i", A.intro, "-an", "-vf",
     (f"fps={FPS},hqdn3d=1.5:1.5:3:3,scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
      f"unsharp=5:5:0.6,format=yuv420p" if LOWRES else
      f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},fps={FPS},format=yuv420p"), *ENC, "-t", f"{CUT:.3f}", o])

# ---------- 2. 后段镜头 ----------
for i, s in enumerate(P["segments"]):
    src = os.path.join(A.materials, MODEL, s["clip"]); o = os.path.join(WORK, f"seg{i:02d}.mp4"); segs.append(o)
    sp = s.get("speed", 1.0)    # <1 = 慢镜头（静态展示镜头太短时放慢），补帧到 60 帧保证顺滑
    slow = (f"setpts=PTS/{sp},minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1," if not A.preview
            else f"setpts=PTS/{sp},framerate=fps={FPS},") if sp < 1 else ""
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(s["start"]), "-t", f"{s['dur'] * sp + 0.03:.3f}", "-i", src, "-an", "-vf",
         f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},{slow}fps={FPS},{GRADE},format=yuv420p",
         *ENC, "-t", f"{s['dur']:.3f}", o])
    print(f"   素材规格 {spec(src)}")
    print(f"镜头 {i + 1}/{len(P['segments'])} {s['clip']} @{s['start']} +{s['dur']}s")
body = os.path.join(WORK, "body.mp4")
_in = sum([["-i", x] for x in segs], []); _fc = []; _prev = "[0:v]"
for k in range(1, len(segs)):
    _fc.append(f"{_prev}[{k}:v]xfade=transition=fade:duration={XF}:offset={STARTS[k]:.3f}[x{k}]"); _prev = f"[x{k}]"
_fc.append(f"{_prev}format=yuv420p[v]")
run(["ffmpeg", "-v", "error", "-y", *_in, "-filter_complex", ";".join(_fc), "-map", "[v]", *ENC, "-t", f"{TOTAL:.3f}", body])

# ---------- 3. 字幕（逐词变黄）和优惠卡，都做成透明 PNG ----------
V = P["vo"]; _vj = json.load(open(os.path.join(ROOT, V["words"]))); WD, LINES = _vj["words"], _vj["lines"]
_c = [0]
for _l in LINES: _c.append(_c[-1] + len(_l.split()))
assert _c[-1] == len(WD), "配音逐词数和台词对不上"
V.setdefault("lines", [[_c[i], _c[i + 1] - 1] for i in range(len(LINES))]); T0 = CUT + V["delay"]
# 配音跟着画面走：line_seg[i] = 第 i 句对应的镜头序号（null = 紧接上一句）。没有 line_seg 就整段连续从 T0 开始
SHIFT = []; _pe = None
for li, (a, b) in enumerate(V["lines"]):
    ls = V.get("line_seg"); os_ = WD[a]["s"]
    if not ls: ds = os_ + T0
    elif ls[li] is None: ds = _pe + 0.2
    else: ds = max(SEG_ST[ls[li]] + XF + 0.15, (_pe + 0.25) if _pe is not None else 0)
    SHIFT.append(ds - os_); _pe = WD[b]["e"] + ds - os_
assert _pe < TOTAL - 0.3, f"配音超出成片：{_pe:.2f} > {TOTAL:.2f}"
WS = [None] * len(WD)
for li, (a, b) in enumerate(V["lines"]):
    for j in range(a, b + 1): WS[j] = {"s": WD[j]["s"] + SHIFT[li], "e": WD[j]["e"] + SHIFT[li]}
T0 = WS[0]["s"]      # 配乐在第一句配音前压低
SUB_Y = 1235          # 字幕基线（Reels 底部约 35% 会被按钮和文案挡住，字幕放在中下）
def wrap(words, f, d, maxw):
    rows, cur = [], []
    for w in words:
        if cur and d.textlength(" ".join(cur + [w]), font=f) > maxw: rows.append(cur); cur = []
        cur.append(w)
    rows.append(cur)
    if len(rows) == 2 and len(rows[1]) == 1 and len(rows[0]) > 2: rows = [rows[0][:-1], rows[0][-1:] + rows[1]]   # 避免孤词
    return rows
def sub_png(words, hi, path):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = font(66, b"ExtraBold")
    rows = wrap(words, f, d, W - 170 * K); lh = 86 * K; y0 = SUB_Y * K - (len(rows) - 1) * lh
    sp = d.textlength(" ", font=f); k = 0; glyphs = []
    for r, row in enumerate(rows):
        x = (W - d.textlength(" ".join(row), font=f)) / 2; y = y0 + r * lh
        for w in row:
            glyphs.append((x, y, w, k == hi)); x += d.textlength(w, font=f) + sp; k += 1
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ds = ImageDraw.Draw(sh)
    for x, y, w, _ in glyphs: ds.text((x, y), w, font=f, fill=(0, 0, 0, 210), anchor="ls", stroke_width=int(7 * K), stroke_fill=(0, 0, 0, 210))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3 * K)))
    for x, y, w, h in glyphs:
        d.text((x, y), w, font=f, fill=(255, 214, 0, 255) if h else (255, 255, 255, 255), anchor="ls",
               stroke_width=int(4 * K), stroke_fill=(0, 0, 0, 255))
    im.save(path)
overlays = []   # (png, start, end)
for li, (a, b) in enumerate(V["lines"]):
    words = LINES[li].rstrip(".").split()          # 用原句（带逗号），句末句号去掉
    assert len(words) == b - a + 1, (LINES[li], b - a + 1)
    # 句子用原文（带标点）
    nxt = WS[V["lines"][li + 1][0]]["s"] if li + 1 < len(V["lines"]) else TOTAL
    end_line = min(nxt, WS[b]["e"] + 0.8)
    for j in range(a, b + 1):
        s = WS[j]["s"] if j > a else (WS[a]["s"] - 0.08)
        e = WS[j + 1]["s"] if j < b else end_line
        p = os.path.join(WORK, f"sub_{li}_{j}.png"); sub_png(words, j - a, p); overlays.append((p, s, e))

def offer_png(o):
    """优惠卡：奢侈品式极简——放在下三分之一，小 logo + 细体 20% OFF + 细线 + 小字权益，底部轻微压暗，不挡头盔"""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = Image.new("L", (1, H))      # 只在下半部轻轻压暗，托住小字
    for y in range(H): g.putpixel((0, y), int(150 * min(1, max(0, (y - 860 * K) / (560 * K))) ** 1.6))
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 255)); dark.putalpha(g.resize((W, H))); im.alpha_composite(dark)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(txt)
    lg = Image.open(os.path.join(ROOT, "assets/logo/CYRIL_Logo_white.png")).convert("RGBA")
    lw = int(230 * K); lg = lg.resize((lw, int(lg.height * lw / lg.width)), Image.LANCZOS)
    lg.putalpha(lg.getchannel("A").point(lambda v: int(v * 0.95)))
    txt.alpha_composite(lg, (int((W - lw) / 2), int(1036 * K)))
    spaced(d, W / 2, 1292 * K, o["title"], font(92, b"Light"), 10 * K, (255, 255, 255, 250))
    d.rectangle([W / 2 - 28 * K, 1326 * K, W / 2 + 28 * K, 1327.5 * K], fill=(255, 255, 255, 170))
    for i, line in enumerate(o.get("perks", [])):
        spaced(d, W / 2, (1378 + i * 42) * K, line, font(24, b"Regular"), 6 * K, (255, 255, 255, 225))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh.putalpha(txt.getchannel("A").point(lambda v: v * 0.35).filter(ImageFilter.GaussianBlur(10 * K)))
    im.alpha_composite(sh); im.alpha_composite(txt)
    p = os.path.join(WORK, "offer.png"); im.save(p); return p
ost = SEG_ST[[k for k, s in enumerate(P["segments"]) if s.get("offer")][0]] + XF / 2
offer = offer_png(P["offer"])
overlays = [(p_, s_, min(e_, ost)) for p_, s_, e_ in overlays if s_ < ost - 0.05]   # 优惠卡出现后不再叠字幕（配音照常）

# ---------- 4. 叠加 ----------
ins = ["-i", body, "-loop", "1", "-t", f"{TOTAL:.3f}", "-i", offer]
fc = [f"[1:v]format=rgba,fade=in:st={ost:.3f}:d=0.7:alpha=1[of]", f"[0:v][of]overlay=0:0:enable='gte(t,{ost:.3f})'[v0]"]
for k, (p, s, e) in enumerate(overlays):
    ins += ["-i", p]
    fc.append(f"[v{k}][{k + 2}:v]overlay=0:0:enable='between(t,{s:.3f},{e - 0.001:.3f})'[v{k + 1}]")
fc.append(f"[v{len(overlays)}]format=yuv420p[v]")
vid = os.path.join(WORK, "video.mp4")
run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(fc), "-map", "[v]", *ENC, "-t", f"{TOTAL:.3f}", vid])

# ---------- 5. 声音：配乐全程且很淡，配音进来前 0.4 秒再压低；配音响度拉齐 ----------
# 配乐先统一到 -14 LUFS；level=配音前（含前段原片）的音量倍数，duck=配音下的音量倍数；都要淡，别抢配音
M = P["music"]; MUSIC = os.path.join(ROOT, "assets/music", M["file"]); dk = M["duck"]; lv = M.get("level", 1.0)
NAT = CUT > 0 and P["intro"].get("audio") == "original"   # 前段用原片原声，不叠配乐
ramp = f"if(lt(t,{T0 - 0.4:.3f}),{lv},if(lt(t,{T0:.3f}),{lv}-({lv}-{dk})*(t-{T0 - 0.4:.3f})/0.4,{dk}))"
NL = len(V["lines"])
fca = (f"[1:a]aresample=48000,loudnorm=I=-14:TP=-2,volume='{ramp}':eval=frame,afade=out:st={TOTAL - 1.2:.3f}:d=1.2"
       + (f",afade=in:st={CUT - XF:.3f}:d=0.8" if NAT else "") + "[m];"
       f"[2:a]aresample=48000,loudnorm=I=-15:TP=-1.5:LRA=7,asplit={NL}{''.join(f'[r{i}]' for i in range(NL))};"
       + "".join(f"[r{i}]atrim={max(0, WD[a]['s'] - 0.08):.3f}:{WD[b]['e'] + 0.15:.3f},asetpts=PTS-STARTPTS,"
                 f"adelay={int((max(0, WD[a]['s'] - 0.08) + SHIFT[i]) * 1000)}:all=1[l{i}];" for i, (a, b) in enumerate(V["lines"]))
       + f"{''.join(f'[l{i}]' for i in range(NL))}amix=inputs={NL}:duration=longest:normalize=0,apad[vo];")
mix = ["[m]", "[vo]"]
if NAT:   # 原声：响度拉到 -16 LUFS，叠化处淡出
    fca += (f"[3:a]atrim=0:{CUT:.3f},asetpts=PTS-STARTPTS,aresample=48000,loudnorm=I=-16:TP=-1.5,"
            f"afade=out:st={CUT - XF - 0.2:.3f}:d={XF + 0.2:.3f},apad[n];"); mix.append("[n]")
fca += f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,alimiter=limit=0.89:level=false[a]"
out = os.path.join(A.out, f"{NAME}{'_preview' if A.preview else ''}.mp4")
run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-ss", str(M["start"]), "-t", f"{TOTAL:.3f}", "-i", MUSIC,
     "-i", os.path.join(ROOT, V["audio"]), *(["-i", A.intro] if NAT else []), "-filter_complex", fca, "-map", "0:v", "-map", "[a]",
     "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-t", f"{TOTAL:.3f}", out])
run(["ffmpeg", "-v", "error", "-y", "-ss", "0.1", "-i", out, "-frames:v", "1", os.path.join(A.out, f"{NAME}_cover.jpg")])
print("完成", out, f"{TOTAL:.2f}s")
