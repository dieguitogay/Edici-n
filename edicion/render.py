#!/usr/bin/env python3
"""Render del video UGC — Soporte de pared para casco y traje de motociclista.

Uso:
    python3 edicion/render.py --material <carpeta_material> --out salida/ [--font Clarify-EB.otf]

La carpeta de material es la descarga de la carpeta "UGC" de Drive (ver descargar_material.sh).
Todo el montaje (cortes a ritmo, textos, color, diseño sonoro y exportación) sale de este script,
así que cualquier ajuste se hace aquí y se vuelve a renderizar.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile

import librosa
import numpy as np
import pyloudnorm
import scipy.ndimage as ndi
import scipy.signal as sig
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 48000

# ----------------------------------------------------------------------------------------------
# MATERIAL
# ----------------------------------------------------------------------------------------------
SRC = {
    "largo": "largo_78AB1AB3.mov",        # video largo: mesa+llave / casco al soporte / traje / plano final
    "fij": "02-Fijacion-lateral.mp4",
    "gancho": "03-Gancho-en-uso.mp4",
    "cancion": "cancion_screenrec.mp4",
}
# Orden de la ráfaga: ángulos alternos para que cada clic se note; cierra de perfil, igual que el plano de fijación.
PHOTO_ORDER = ["21D3CC6E", "CB80F29F", "C8ADD42C", "D7108EF2", "4817D2AE", "CD0B4F43", "59251704"]

# Planos del video largo (detectados con detección de escena): 0–1.333 / 1.333–4.333 / 4.333–7.333 / 7.333–12.333
SHOTS = {"largo_mesa": (0.0, 1.3334), "largo_casco": (1.3334, 4.3333), "largo_final": (7.3334, 12.3333),
         "fij": (0.0, 3.0), "gancho": (0.0, 2.0)}

# ----------------------------------------------------------------------------------------------
# LÍNEA DE TIEMPO (en pulsos de la canción, ~95.7 BPM -> 1 pulso ≈ 0.627 s)
# El bombo cae en los pulsos pares. Cada evento físico (llave, casco, gancho) cae sobre un pulso.
# ----------------------------------------------------------------------------------------------
SCENES = [
    # 1 · Gancho inicial. La llave cae en 0.65 s (pulso 1). La cola estática se ralentiza un poco
    #     (0.73x, interpolada) para dar 1.57 s de lectura al texto.
    dict(id="s1", src="largo", shot="largo_mesa", b0=0.0, b1=2.5, src_in=0.0, ramp_at=0.70,
         text="Lo que todo biker necesita"),
    # 2 · Ráfaga de 7 fotos, una por corchea (≈0.31 s), corte seco + obturador en cada cambio.
    dict(id="s2", photos=True, b0=2.5, b1=6.0, step=0.5),
    # 3 · Fijación a la pared (movimiento de cámara original).
    dict(id="s3", src="fij", shot="fij", b0=6.0, b1=9.0, src_in=1.0, text="Fijación a la pared."),
    # 4 · Casco al soporte. Contacto real en 2.99 s del video largo -> pulso 11.
    dict(id="s4", src="largo", shot="largo_casco", b0=9.0, b1=13.0, sync=(2.99, 11.0),
         text="Tu casco, en su sitio."),
    # 5 · Traje al gancho. Contacto de la cinta en 0.78 s -> pulso 14.
    dict(id="s5", src="gancho", shot="gancho", b0=13.0, b1=16.0, sync=(0.78, 14.0),
         text="Y tu traje también."),
    # 6 · Resultado y cierre (entra en bombo, pulso 16).
    dict(id="s6", src="largo", shot="largo_final", b0=16.0, b1=22.5, src_end=12.30, final=True),
]

TEXT_FINAL = "Todo en un solo sitio."
PRICE = "20$"
# Texto original quemado en el plano final (medido fotograma a fotograma): glifos x 317–761, y 1479–1609,
# sombra de ~4 px, estático en pantalla desde t=9.333 s del video largo. El cartel blanco lo cubre con margen.
ORIG_TEXT_BOX = (317, 1479, 761, 1609)
COVER_MARGIN = 34

# ----------------------------------------------------------------------------------------------
# ESTILO
# ----------------------------------------------------------------------------------------------
DEFAULT_FONT = "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBold.otf"  # sustituto de Clarify-EB
CAPTION = dict(size=60, bar_h=112, center_y=1290, radius=14, alpha=int(round(255 * 0.75)))
# Color: contraste moderado, negros definidos, rojo y azul del producto ligeramente realzados.
# Todo el etalonaje se hace en RGB con conversiones BT.709 explícitas a la entrada y a la salida
# (si no, ffmpeg vuelve a YUV con BT.601, el archivo se etiqueta BT.709 y los colores se desplazan).
TO_RGB = "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=gbrp"
TO_YUV = ("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
          "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv")
GRADE = ("curves=master='0/0 0.05/0.03 0.25/0.235 0.5/0.5 0.75/0.77 0.95/0.965 1/1',"
         "huesaturation=saturation=0.04,huesaturation=saturation=0.10:colors=r+b:strength=3")
GRADE_VIDEO = f"{TO_RGB},{GRADE},{TO_YUV}"
GRADE_PHOTO = f"format=gbrp,huesaturation=saturation=0.06:colors=r+b:strength=3,{TO_YUV}"
SEG_CODEC = ["-c:v", "ffv1", "-pix_fmt", "yuv420p"]  # intermedios sin pérdida, todos con el mismo formato
COLOR_TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def run(cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def ff(*args):
    run(["ffmpeg", "-v", "error", "-y", *args])


# ----------------------------------------------------------------------------------------------
# CANCIÓN: rejilla de pulsos
# ----------------------------------------------------------------------------------------------
def beat_grid(song_wav):
    y, sr = librosa.load(song_wav, sr=22050, mono=True)
    oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=256)
    _, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=sr, hop_length=256, units="time", tightness=400)
    beats = beats[(beats > 2.5) & (beats < 23.5)]          # tramo con la base completa
    k = np.arange(len(beats))
    T, a = np.polyfit(k, beats, 1)                          # tempo constante: beat_k = a + k*T
    # Afinar la fase con el ataque de graves de los bombos (pulsos pares)
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=64))
    f = librosa.fft_frequencies(sr=sr, n_fft=1024)
    flux = np.maximum(0, np.diff(S[f < 150].sum(0), prepend=0))
    t = librosa.times_like(flux, sr=sr, hop_length=64)
    offs = []
    for i in range(0, len(beats), 2):
        bt = a + i * T
        w = (t > bt - 0.05) & (t < bt + 0.05)
        offs.append(t[w][np.argmax(flux[w])] - bt)
    a += float(np.median(offs))
    return float(a), float(T)


def frame_of(beat, T):
    return int(round(beat * T * FPS))


# ----------------------------------------------------------------------------------------------
# FOTOS: producto centrado, mismo tamaño visual, fondo de estudio extendido a 9:16 (sin recortar)
# ----------------------------------------------------------------------------------------------
def prep_photo(path, out_png, target_area=880 * 1000, center=(540, 930)):
    im = Image.open(path).convert("RGB")
    rgb = np.asarray(im).astype(np.float32) / 255
    hsv = np.asarray(im.convert("HSV")).astype(np.float32) / 255
    prod = (hsv[..., 1] > 0.30) & (hsv[..., 2] > 0.12)
    prod = ndi.binary_opening(prod, iterations=2)
    lab, n = ndi.label(prod)
    sizes = ndi.sum(prod, lab, range(1, n + 1))
    prod = np.isin(lab, 1 + np.where(sizes > 0.01 * sizes.max())[0])
    ys, xs = np.where(prod)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    bw, bh = x1 - x0, y1 - y0
    s = np.sqrt(target_area / (bw * bh))
    s = min(s, 960 / bw, 1180 / bh)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ox, oy = center[0] - s * cx, center[1] - s * cy

    # Modelo del fondo (polinomio 2D de grado 2 por canal) sobre píxeles de fondo
    h, w = prod.shape
    bg = (~ndi.binary_dilation(prod, iterations=30)) & (hsv[..., 1] < 0.15)
    yy, xx = np.mgrid[0:h:4, 0:w:4]
    m = bg[::4, ::4]
    u, v = xx[m] / w, yy[m] / h

    def basis(u, v):
        return np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], -1)

    coefs = []
    for c in range(3):
        z = rgb[::4, ::4, c][m]
        A = basis(u, v)
        cf = np.linalg.lstsq(A, z, rcond=None)[0]
        r = z - A @ cf
        keep = np.abs(r) < 2.5 * r.std()
        cf = np.linalg.lstsq(A[keep], z[keep], rcond=None)[0]
        coefs.append(cf)

    # Fondo limpio = foto con el producto sustituido por el modelo, muy suavizado; el lienzo 9:16 se
    # rellena prolongando sus bordes, así la extensión continúa exactamente el tono del borde de la foto.
    Yf, Xf = np.mgrid[0:h, 0:w].astype(np.float32)
    model = np.stack([basis(Xf / w, Yf / h) @ cf for cf in coefs], -1)
    hole = ndi.binary_dilation(prod, iterations=30)[..., None]
    clean = np.where(hole, model, rgb)
    clean = ndi.gaussian_filter(clean, sigma=(14, 14, 0), mode="nearest")
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    py_, px_ = np.clip((Y - oy) / s, 0, h - 1), np.clip((X - ox) / s, 0, w - 1)
    plate = np.stack([ndi.map_coordinates(clean[..., c], [py_, px_], order=1, mode="nearest")
                      for c in range(3)], -1)
    rng = np.random.default_rng(7)
    plate += rng.normal(0, 0.8 / 255, plate.shape)  # grano mínimo para evitar bandas

    sw, sh = int(round(w * s)), int(round(h * s))
    photo = np.asarray(im.resize((sw, sh), Image.LANCZOS)).astype(np.float32) / 255
    # alfa con bordes suavizados
    feather = 70
    ay = np.minimum(np.arange(sh), np.arange(sh)[::-1]) / feather
    ax = np.minimum(np.arange(sw), np.arange(sw)[::-1]) / feather
    alpha = np.clip(np.minimum(ay[:, None], ax[None, :]), 0, 1)
    alpha = alpha * alpha * (3 - 2 * alpha)
    canvas = plate.copy()
    px, py = int(round(ox)), int(round(oy))
    cx0, cy0 = max(px, 0), max(py, 0)
    cx1, cy1 = min(px + sw, W), min(py + sh, H)
    sub = photo[cy0 - py:cy1 - py, cx0 - px:cx1 - px]
    al = alpha[cy0 - py:cy1 - py, cx0 - px:cx1 - px, None]
    canvas[cy0:cy1, cx0:cx1] = sub * al + canvas[cy0:cy1, cx0:cx1] * (1 - al)
    Image.fromarray((np.clip(canvas, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out_png)


# ----------------------------------------------------------------------------------------------
# TEXTOS
# ----------------------------------------------------------------------------------------------
def _font(path, size):
    return ImageFont.truetype(path, size)


def _rounded_layer(box, radius, fill, ss=4):
    """Rectángulo redondeado con antialias (supersampling)."""
    big = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([int(c * ss) for c in box], radius=radius * ss, fill=fill)
    return big.resize((W, H), Image.LANCZOS)


def caption_png(text, out_png, font_path):
    """Estilo Snapchat: barra negra al 75 % de lado a lado, texto blanco centrado."""
    c = CAPTION
    top, bot = c["center_y"] - c["bar_h"] / 2, c["center_y"] + c["bar_h"] / 2
    img = _rounded_layer((0, top, W, bot), c["radius"], (0, 0, 0, c["alpha"]))
    d = ImageDraw.Draw(img)
    f = _font(font_path, c["size"])
    cap_h = -f.getbbox("H", anchor="ls")[1]
    d.text((W / 2, c["center_y"] + cap_h / 2), text, font=f, fill=(255, 255, 255, 255), anchor="ms")
    img.save(out_png)


def final_card_png(out_png, font_path):
    """Cartel blanco 100 % opaco sobre el texto original, con mensaje + precio."""
    f1, f2 = _font(font_path, 54), _font(font_path, 92)
    w1 = f1.getlength(TEXT_FINAL)
    cap1 = -f1.getbbox("H", anchor="ls")[1]
    cap2 = -f2.getbbox("2", anchor="ls")[1]
    pad_x, pad_y, gap = 46, 40, 30
    bw = max(w1 + 2 * pad_x, ORIG_TEXT_BOX[2] - ORIG_TEXT_BOX[0] + 2 * COVER_MARGIN)
    bh = max(cap1 + gap + cap2 + 2 * pad_y, ORIG_TEXT_BOX[3] - ORIG_TEXT_BOX[1] + 2 * COVER_MARGIN)
    cx = (ORIG_TEXT_BOX[0] + ORIG_TEXT_BOX[2]) / 2
    cy = (ORIG_TEXT_BOX[1] + ORIG_TEXT_BOX[3]) / 2
    box = (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
    # el cartel tiene que contener el texto original + margen
    assert box[0] <= ORIG_TEXT_BOX[0] - COVER_MARGIN and box[2] >= ORIG_TEXT_BOX[2] + COVER_MARGIN
    assert box[1] <= ORIG_TEXT_BOX[1] - COVER_MARGIN and box[3] >= ORIG_TEXT_BOX[3] + COVER_MARGIN
    img = _rounded_layer(box, 18, (255, 255, 255, 255))
    d = ImageDraw.Draw(img)
    content_h = cap1 + gap + cap2
    y_base1 = cy - content_h / 2 + cap1
    y_base2 = y_base1 + gap + cap2
    d.text((cx, y_base1), TEXT_FINAL, font=f1, fill=(12, 12, 12, 255), anchor="ms")
    d.text((cx, y_base2), PRICE, font=f2, fill=(214, 32, 28, 255), anchor="ms")
    img.save(out_png)
    return box


# ----------------------------------------------------------------------------------------------
# DISEÑO SONORO (sintetizado, sin librerías de terceros)
# ----------------------------------------------------------------------------------------------
def _bp(x, lo, hi, order=2):
    sos = sig.butter(order, [lo, hi], btype="band", fs=SR, output="sos")
    return sig.sosfilt(sos, x)


def _env(n, tau):
    return np.exp(-np.arange(n) / (tau * SR))


def sfx_shutter(seed):
    """Obturador: 'clic' de apertura + 'clac' de cierre del espejo/cortinilla."""
    rng = np.random.default_rng(seed)
    n = int(0.12 * SR)
    out = np.zeros(n)

    def click(at, amp, tau_hi, tau_body, f_body):
        i = int(at * SR)
        m = n - i
        hi = _bp(rng.normal(0, 1, m), 2500, 9000) * _env(m, tau_hi)
        body = _bp(rng.normal(0, 1, m), 900, 3200) * _env(m, tau_body)
        thunk = np.sin(2 * np.pi * f_body * np.arange(m) / SR) * _env(m, 0.012)
        out[i:] += amp * (1.0 * hi + 0.6 * body + 0.35 * thunk)

    click(0.0, 1.0, 0.0025, 0.009, 210 + rng.uniform(-15, 15))
    click(0.042 + rng.uniform(-0.004, 0.004), 0.7, 0.002, 0.012, 160 + rng.uniform(-15, 15))
    return out / np.abs(out).max()


def sfx_thud():
    """Contacto suave del casco sobre la base acolchada."""
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    f = 95 * np.exp(-t * 3) + 70
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.06)
    rng = np.random.default_rng(3)
    tap = _bp(rng.normal(0, 1, n), 300, 2200) * _env(n, 0.008)
    x = body + 0.5 * tap
    return x / np.abs(x).max()


def sfx_rustle(dur, seed=11):
    """Movimiento del traje (cuero/textil): ruido filtrado con micro-crujidos."""
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    base = _bp(rng.normal(0, 1, n), 700, 6500)
    grains = np.zeros(n)
    for _ in range(int(dur * 55)):
        i = rng.integers(0, n - 800)
        grains[i:i + 800] += rng.uniform(0.3, 1.0) * _env(800, rng.uniform(0.002, 0.008))
    grains = ndi.gaussian_filter1d(grains, 30)
    shape = np.sin(np.pi * np.clip(np.arange(n) / n, 0, 1)) ** 0.8
    x = base * (0.35 + grains / (grains.max() + 1e-9)) * shape
    return x / np.abs(x).max()


def sfx_tick(seed=5):
    """Contacto de la cinta del traje con el gancho (plástico duro)."""
    rng = np.random.default_rng(seed)
    n = int(0.09 * SR)
    hi = _bp(rng.normal(0, 1, n), 1800, 7000) * _env(n, 0.004)
    ring = np.sin(2 * np.pi * 1650 * np.arange(n) / SR) * _env(n, 0.018)
    x = hi + 0.25 * ring
    return x / np.abs(x).max()


def load_audio(path, start, dur, ch=2):
    """Decodifica un tramo de audio a float32 (SR, estéreo)."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.4f}", "-t", f"{dur:.4f}", "-i", path,
                        "-vn", "-ac", str(ch), "-ar", str(SR), "-f", "f32le", "-"], check=True, capture_output=True)
    a = np.frombuffer(p.stdout, np.float32).reshape(-1, ch).astype(np.float64)
    n = int(round(dur * SR))
    if len(a) < n:
        a = np.vstack([a, np.zeros((n - len(a), ch))])
    return a[:n]


def place(buf, x, at, gain, pan=0.0):
    i = int(round(at * SR))
    if x.ndim == 1:
        x = np.stack([x * (1 - max(pan, 0)), x * (1 + min(pan, 0))], -1)
    j = min(len(buf), i + len(x))
    if j > i >= 0:
        buf[i:j] += gain * x[: j - i]


def fade(x, fin, fout):
    n = len(x)
    g = np.ones(n)
    a, b = int(fin * SR), int(fout * SR)
    if a:
        g[:a] = np.linspace(0, 1, a)
    if b:
        g[n - b:] = np.linspace(1, 0, b)
    return x * g[:, None]


def limiter(x, ceiling_db=-1.0, release=0.08):
    thr = 10 ** (ceiling_db / 20)
    up = 4
    pk = np.abs(sig.resample_poly(x, up, 1, axis=0)).max(1).reshape(-1, up).max(1)[: len(x)]
    need = np.minimum(1, thr / np.maximum(pk, 1e-9))
    need = ndi.minimum_filter1d(need, int(0.003 * SR))  # lookahead ~3 ms
    g = np.empty_like(need)
    r = np.exp(-1 / (release * SR))
    cur = 1.0
    for i, v in enumerate(need):
        cur = v if v < cur else v + (cur - v) * r
        g[i] = cur
    g = ndi.uniform_filter1d(g, int(0.002 * SR))
    return x * np.minimum(g, need)[:, None]


# ----------------------------------------------------------------------------------------------
# RENDER
# ----------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--material", required=True)
    ap.add_argument("--out", default="salida")
    ap.add_argument("--font", default=DEFAULT_FONT)
    ap.add_argument("--name", default="UGC_soporte_casco_9x16")
    args = ap.parse_args()
    M = lambda k: os.path.join(args.material, SRC[k])  # noqa: E731
    os.makedirs(args.out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="ugc_")

    # --- canción y rejilla ---
    song_wav = os.path.join(tmp, "song22.wav")
    ff("-i", M("cancion"), "-vn", "-ac", "1", "-ar", "22050", song_wav)
    a0, T = beat_grid(song_wav)
    print(f"tempo {60 / T:.2f} BPM · pulso {T:.4f}s · inicio de la música en {a0:.3f}s del archivo")
    total_frames = frame_of(SCENES[-1]["b1"], T)
    total = total_frames / FPS

    # --- segmentos de video ---
    seg_files, timeline = [], []
    for sc in SCENES:
        f0, f1 = frame_of(sc["b0"], T), frame_of(sc["b1"], T)
        nfr = f1 - f0
        out = os.path.join(tmp, f"{sc['id']}.mkv")
        info = dict(id=sc["id"], start=f0 / FPS, end=f1 / FPS, frames=nfr)
        if sc.get("photos"):
            seq = os.path.join(tmp, "seq")
            os.makedirs(seq, exist_ok=True)
            cuts = [frame_of(sc["b0"] + i * sc["step"], T) - f0 for i in range(len(PHOTO_ORDER))] + [nfr]
            k = 0
            for i, pid in enumerate(PHOTO_ORDER):
                src = os.path.join(args.material, "fotos", f"{pid}.png")
                png = os.path.join(tmp, f"foto_{i}.png")
                prep_photo(src, png)
                for _ in range(cuts[i + 1] - cuts[i]):
                    shutil.copy(png, os.path.join(seq, f"{k:04d}.png"))
                    k += 1
            ff("-framerate", str(FPS), "-i", os.path.join(seq, "%04d.png"),
               "-vf", GRADE_PHOTO, "-frames:v", str(nfr), *SEG_CODEC, out)
            info["photo_cuts"] = [(f0 + c) / FPS for c in cuts[:-1]]
        else:
            s0, s1 = SHOTS[sc["shot"]]
            dur = nfr / FPS
            if "ramp_at" in sc:
                ra = int(round(sc["ramp_at"] * FPS))
                src_frames = int(round((s1 - s0) * FPS))
                tail_out = nfr - ra
                k = tail_out / (src_frames - ra)
                fg = (f"[0:v]trim=start_frame=0:end_frame={ra},setpts=PTS-STARTPTS[a];"
                      f"[0:v]trim=start_frame={ra}:end_frame={src_frames},setpts=(PTS-STARTPTS)*{k:.5f},"
                      f"minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,"
                      f"tpad=stop_mode=clone:stop=4,trim=end_frame={tail_out},setpts=PTS-STARTPTS[b];"
                      f"[a][b]concat=n=2:v=1,{GRADE_VIDEO}[v]")
                ff("-i", M(sc["src"]), "-filter_complex", fg, "-map", "[v]", "-frames:v", str(nfr),
                   "-r", str(FPS), *SEG_CODEC, out)
                info.update(src_in=0.0, ramp=f"{sc['ramp_at']}s -> x{1 / k:.2f}")
            else:
                if "sync" in sc:
                    ev, beat = sc["sync"]
                    src_in = ev - (frame_of(beat, T) - f0) / FPS
                elif "src_end" in sc:
                    src_in = sc["src_end"] - dur
                else:
                    src_in = sc["src_in"]
                # Se permite apurar hasta 3 fotogramas más allá del final del plano congelando el último
                # (solo se usa en el gancho, donde el traje ya está quieto) para clavar el contacto en el pulso.
                src_in = min(max(src_in, s0), s1 - dur + 3 / FPS)
                sf = int(round(src_in * FPS))
                last = int(round(s1 * FPS))
                hold = max(0, sf + nfr - last)
                vf = (f"trim=start_frame={sf}:end_frame={min(sf + nfr, last)},setpts=PTS-STARTPTS,"
                      + (f"tpad=stop_mode=clone:stop={hold}," if hold else "")
                      + f"scale={W}:{H},{GRADE_VIDEO}")
                ff("-i", M(sc["src"]), "-vf", vf, "-frames:v", str(nfr), "-r", str(FPS), *SEG_CODEC, out)
                if hold:
                    info["hold_last_frames"] = hold
                info["src_in"] = sf / FPS
        seg_files.append(out)
        timeline.append(info)
        print(f"  {sc['id']}: {info['start']:.3f}–{info['end']:.3f}s ({nfr} fotogramas)"
              + (f" · origen desde {info['src_in']:.3f}s" if "src_in" in info else ""))

    concat_txt = os.path.join(tmp, "concat.txt")
    with open(concat_txt, "w") as fh:
        fh.writelines(f"file '{p}'\n" for p in seg_files)
    video = os.path.join(tmp, "video.mkv")
    ff("-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", video)

    # --- textos ---
    overlays = []
    for sc, info in zip(SCENES, timeline):
        if sc.get("text"):
            png = os.path.join(tmp, f"txt_{sc['id']}.png")
            caption_png(sc["text"], png, args.font)
            overlays.append((png, info["start"], info["end"]))
        if sc.get("final"):
            png = os.path.join(tmp, "final_card.png")
            box = final_card_png(png, args.font)
            overlays.append((png, info["start"], total + 1))  # desde el primer fotograma del plano hasta el final
            info["card_box"] = [round(v) for v in box]

    # --- audio ---
    n = int(round(total * SR))
    sfx = np.zeros((n, 2))
    tl = {t["id"]: t for t in timeline}
    # llave (sonido directo, 0–0.75 s)
    key = fade(load_audio(M("largo"), 0.0, 0.80), 0.0, 0.10)
    place(sfx, key, 0.0, 0.45)
    # obturador en cada foto
    for i, t in enumerate(tl["s2"]["photo_cuts"]):
        place(sfx, sfx_shutter(100 + i), t, 10 ** (-4 / 20), pan=0.12 * (-1) ** i)
    # casco: sonido directo del contacto + golpe suave sintetizado
    s4 = tl["s4"]
    d4 = s4["end"] - s4["start"]
    direct = load_audio(M("largo"), s4["src_in"], d4)
    place(sfx, fade(direct, 0.04, 0.08), s4["start"], 0.7)
    hit = s4["start"] + (2.99 - s4["src_in"])
    place(sfx, sfx_thud(), hit - 0.005, 10 ** (-21 / 20))
    # traje: roce de tela mientras la mano coloca la cinta + contacto con el gancho
    s5 = tl["s5"]
    contact = s5["start"] + (0.78 - s5["src_in"])
    place(sfx, sfx_rustle(contact - s5["start"] + 0.12), s5["start"], 10 ** (-24 / 20))
    g_dir = load_audio(M("gancho"), 0.62, 0.42)
    place(sfx, fade(g_dir, 0.05, 0.12), contact - (0.78 - 0.62), 1.0)
    place(sfx, sfx_tick(), contact - 0.004, 10 ** (-22 / 20))
    place(sfx, sfx_rustle(0.35, seed=12), contact + 0.02, 10 ** (-28 / 20))  # balanceo del traje

    music = load_audio(M("cancion"), a0 - 0.010, total)
    music = fade(music, 0.010, 0.75)
    meter = pyloudnorm.Meter(SR)
    music *= 10 ** ((-16.5 - meter.integrated_loudness(music)) / 20)
    mix = music + sfx
    g = 10 ** ((-14.0 - meter.integrated_loudness(mix)) / 20)
    mix = limiter(mix * g, -1.5)
    stem = limiter(sfx * g, -1.5)  # versión sin música: mismos niveles de SFX que la mezcla final

    def write_wav(x, p):
        raw = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "pipe:0", p],
                       input=raw, check=True)

    mix_wav, stem_wav = os.path.join(tmp, "mix.wav"), os.path.join(tmp, "stem.wav")
    write_wav(mix, mix_wav)
    write_wav(stem, stem_wav)
    print(f"  mezcla: {meter.integrated_loudness(mix):.1f} LUFS · pico {20 * np.log10(np.abs(mix).max()):.1f} dBFS")

    # --- composición final + exportación (H.264, 1080x1920, 30 fps, ~17 Mbps, 2 pasadas) ---
    def export(audio_wav, out_path):
        inputs = ["-i", video]
        fg, last = [], "0:v"
        for i, (png, a, b) in enumerate(overlays):
            inputs += ["-i", png]
            fa, fb = int(round(a * FPS)), int(round(b * FPS)) - 1
            fg.append(f"[{i + 1}:v]scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[o{i}];"
                      f"[{last}][o{i}]overlay=0:0:format=yuv420:enable='between(n,{fa},{fb})'[v{i}]")
            last = f"v{i}"
        fg.append(f"[{last}]format=yuv420p[vout]")
        ai = len(overlays) + 1
        common = [*inputs, "-i", audio_wav, "-filter_complex", ";".join(fg), "-map", "[vout]", "-map", f"{ai}:a",
                  "-frames:v", str(total_frames), "-r", str(FPS),
                  "-c:v", "libx264", "-preset", "slow", "-profile:v", "high", "-level:v", "4.2",
                  "-b:v", "17M", "-maxrate", "20M", "-bufsize", "34M", "-g", "60", *COLOR_TAGS]
        log = os.path.join(tmp, "x264")
        ff(*common, "-pass", "1", "-passlogfile", log, "-an", "-f", "null", os.devnull)
        ff(*common, "-pass", "2", "-passlogfile", log, "-c:a", "aac", "-b:a", "320k", "-ar", str(SR),
           "-shortest", "-movflags", "+faststart", out_path)

    out_main = os.path.join(args.out, f"{args.name}.mp4")
    out_stem = os.path.join(args.out, f"{args.name}_sin_musica.mp4")
    export(mix_wav, out_main)
    export(stem_wav, out_stem)
    with open(os.path.join(args.out, f"{args.name}_timeline.json"), "w") as fh:
        json.dump(dict(tempo_bpm=60 / T, music_start_in_file=a0, duration=total, scenes=timeline), fh, indent=2)
    print("OK:", out_main, out_stem)
    shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
