import json, subprocess, sys

S = "/tmp/claude-0/s/393197403777/scratchpad"
RAW = f"{S}/raw"
OUT = sys.argv[1] if len(sys.argv) > 1 else f"{S}/work/edit.mp4"
PREVIEW = "--preview" in sys.argv

srcs = ["IMG_3700", "IMG_3701", "IMG_3707", "IMG_3709"]
gain = {"IMG_3700": 2.2, "IMG_3701": -0.4, "IMG_3707": 0.0, "IMG_3709": 4.2}

XF = 0.06      # crossfade on jump cuts inside a take
LTAIL = 0.30   # L-cut: outgoing audio keeps playing under the next shot
JLEAD = 0.45   # J-cut: 3709 voice starts under the b-roll before its picture

# Video edit list: (source, in, out)
V = [
    ("IMG_3700", 1.04, 3.86),
    ("IMG_3700", 4.18, 9.16),
    ("IMG_3700", 9.38, 14.34),
    ("IMG_3700", 14.52, 20.04),
    ("IMG_3700", 20.34, 22.44),
    ("IMG_3700", 23.16, 32.50),
    ("IMG_3701", 1.08, 5.94),
    None,                       # b-roll 3707, length computed below
    ("IMG_3709", None, 5.08),   # in computed below (J-cut)
    ("IMG_3709", 9.28, 10.75),
]
A8 = (7.02, 9.48)     # 3701 second sentence, plays under b-roll (L-cut)
A9_IN = 1.00          # 3709 audio start ("Hay gente", 0.12 s pre-roll)
BROLL_IN = 6.60
blen = (A8[1] - A8[0]) + JLEAD
V[7] = ("IMG_3707", BROLL_IN, BROLL_IN + blen)
V[8] = ("IMG_3709", A9_IN + JLEAD, 5.08)

# timeline starts of video pieces
T = []
t = 0.0
for s, a, b in V:
    T.append(t)
    t += b - a
TOTAL = t

# Audio pieces: (source, src_in, src_out, timeline_start, fade_in, fade_out)
A = []
def sync(i, ext_in, ext_out, fin, fout):
    s, a, b = V[i]
    A.append((s, a - ext_in, b + ext_out, T[i] - ext_in, fin, fout))

h = XF / 2
sync(0, 0.0, h, 0.10, XF)            # first piece: short fade-in from start
for i in range(1, 5):
    sync(i, h, h, XF, XF)            # jump cuts inside take 3700
sync(5, h, LTAIL, XF, LTAIL)          # L-cut: 3700 tail rings under 3701 picture
sync(6, 0.0, h, 0.12, XF)             # 3701 fades in at the cut, under 3700's tail
# 3701 second sentence continues under the 3707 b-roll (L-cut)
A.append(("IMG_3701", A8[0] - h, A8[1] + LTAIL, T[7] - h, XF, LTAIL))
# 3709 voice: starts under the b-roll (J-cut), then the 3709 picture
a9_t = T[7] + (A8[1] - A8[0])
A.append(("IMG_3709", A9_IN, 5.08 + h, a9_t, 0.12, XF))
s, a, b = V[9]
A.append((s, a - h, b, T[9] - h, XF, 0.35))

# sanity: piece 8 sync with its audio
assert abs((a9_t + (V[8][1] - A9_IN)) - T[8]) < 1e-6

# ---------------------------------------------------------------- captions
# word timings measured on the edited audio itself (whisper pass on the cut)
W = json.load(open(f"{S}/work/prevwords.json"))
chunks = [
 (1,"¡Epa!"),(3,"Acompáñame a contar"),(3,"todos los iPhone"),(2,"que llegaron"),
 (3,"En este caso"),(3,"llegaron iPhone 14"),(3,"en varios colores"),(2,"Azul, medianoche"),
 (1,"lila"),(2,"También tenemos"),(3,"iPhone 13 Pro"),(4,"de 128, 256"),
 (4,"Nos llegó iPhone 15"),(2,"También tenemos"),(3,"15 Pro Max"),(3,"También nos llegaron"),
 (4,"17 Pro Max sellados"),(4,"Tenemos 16 Pro Max"),(4,"clase A, 16 Pro"),(3,"También tenemos disponibles"),
 (5,"17 Pro Max Open Box"),(4,"17 Pro Max sellados"),(4,"Y los tres colores"),(5,"de los 18 Pro Max"),
 (2,"Glaciar, negro"),(2,"y burgundy"),(4,"Y bueno, puede ser"),(3,"que vean muchos"),
 (4,"iPhone 18 Pro Max"),(4,"pero por la fecha"),(2,"de diciembre"),(3,"les recomiendo apartar"),
 (4,"y dar tu iPhone"),(4,"como forma de pago"),(5,"para que te lo lleves"),(4,"Hay gente que tiene"),
 (4,"iPhone de 700 dólares"),(4,"forro de 5 dólares"),(5,"y tiene la tapa así"),(2,"toda partida"),
]
assert sum(c for c, _ in chunks) == len(W), (sum(c for c, _ in chunks), len(W))
spans = []
k = 0
for c, txt in chunks:
    spans.append((W[k][0], W[k + c - 1][1], txt)); k += c

def ts(x):
    x = max(0, x)
    return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"

lines = []
for i, (st, en, txt) in enumerate(spans):
    st = max(0, st - 0.05)
    if i + 1 < len(spans):
        en = min(max(en + 0.25, st + 0.5), spans[i + 1][0] - 0.05)
    else:
        en = TOTAL
    if not txt.startswith("iPhone"):
        txt = txt[0].upper() + txt[1:]
    lines.append(f"Dialogue: 0,{ts(st)},{ts(en)},Cap,,0,0,0,,{{\\fad(40,0)}}{txt}")

ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Inter Display ExtraBold,86,&H00FFFFFF,&H00FFFFFF,&H64000000,&H78000000,0,0,0,0,100,100,-1,0,1,1.5,4,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(lines) + "\n"
open(f"{S}/work/subs.ass", "w").write(ass)
print("\n".join(lines))
print("TOTAL", round(TOTAL, 2))

# ---------------------------------------------------------------- ffmpeg graph
inputs = []
for s in srcs:
    inputs += ["-i", f"{RAW}/{s}.MOV"]
idx = {s: i for i, s in enumerate(srcs)}
fc = []
# tone-map HLG -> SDR bt709 once per source, then split
tm = ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
      "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,fps=30,setsar=1")
from collections import Counter
cnt = Counter(v[0] for v in V)
for s in srcs:
    if cnt[s]:
        fc.append(f"[{idx[s]}:v:0]{tm},split={cnt[s]}" + "".join(f"[{s}v{j}]" for j in range(cnt[s])))
used = Counter()
vl = []
for i, (s, a, b) in enumerate(V):
    j = used[s]; used[s] += 1
    fc.append(f"[{s}v{j}]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]")
    vl.append(f"[v{i}]")
fc.append("".join(vl) + f"concat=n={len(V)}:v=1:a=0,ass={S}/work/subs.ass[vout]")

acnt = Counter(a[0] for a in A)
for s in srcs:
    if acnt[s]:
        fc.append(f"[{idx[s]}:a:0]aresample=48000,highpass=f=80,volume={gain[s]}dB,asplit={acnt[s]}"
                  + "".join(f"[{s}a{j}]" for j in range(acnt[s])))
used = Counter()
al = []
for i, (s, a, b, t0, fi, fo) in enumerate(A):
    j = used[s]; used[s] += 1
    d = b - a
    ms = int(round(t0 * 1000))
    fc.append(f"[{s}a{j}]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,"
              f"afade=t=in:st=0:d={fi:.3f}:curve=qsin,afade=t=out:st={d - fo:.3f}:d={fo:.3f}:curve=qsin,"
              f"adelay={ms}|{ms}[a{i}]")
    al.append(f"[a{i}]")
fc.append("".join(al) + f"amix=inputs={len(A)}:normalize=0:dropout_transition=0,"
          f"atrim=end={TOTAL:.3f},loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[aout]")

cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + inputs + [
    "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
    "-c:v", "libx264", "-preset", "veryfast" if PREVIEW else "slow", "-crf", "18", "-pix_fmt", "yuv420p",
    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-movflags", "+faststart", "-t", f"{TOTAL:.3f}", OUT]
open(f"{S}/work/cmd.txt", "w").write(" ".join(cmd))
subprocess.run(cmd, check=True)
print("done", OUT)
