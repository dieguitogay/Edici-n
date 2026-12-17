# Composite an animated logo BETWEEN background and person (person matte from MODNet).
import sys, glob, os, json, math, subprocess
import numpy as np
from PIL import Image, ImageFilter
cfg = json.load(open(sys.argv[1]))
frames = sorted(glob.glob(cfg['frames'] + '/*.png')); alphas = cfg['alpha']
logo0 = Image.open(cfg['logo']).convert('RGBA')
fps = 30.0; t_in, t_hold_end = cfg['t_in'], cfg['t_out']
d_in, d_out = cfg.get('d_in', 0.6), cfg.get('d_out', 0.45)
cx, cy, lw = cfg['cx'], cfg['cy'], cfg['width']
def ease_out_back(x, s=1.4): x -= 1; return x * x * ((s + 1) * x + s) + 1
def ease_in_cubic(x): return x ** 3
def smooth(x): return x * x * (3 - 2 * x)
os.makedirs(cfg['out_dir'], exist_ok=True)
# temporal smoothing of the matte (3-frame)
def prep(path):
    m = Image.open(path).convert('L').filter(ImageFilter.MinFilter(cfg.get('erode', 7)))
    m = np.asarray(m, np.float32) / 255.
    m = np.clip((m - cfg.get('lo', 0.3)) / (cfg.get('hi', 0.85) - cfg.get('lo', 0.3)), 0, 1)
    return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(cfg.get('feather', 1.5))), np.float32) / 255.
A = [prep(os.path.join(alphas, os.path.basename(f))) for f in frames]
for i, f in enumerate(frames):
    t = i / fps
    bg = Image.open(f).convert('RGBA')
    a = (A[max(i - 1, 0)] + 2 * A[i] + A[min(i + 1, len(A) - 1)]) / 4
    if t < t_in or t > t_hold_end + d_out:
        bg.convert('RGB').save(os.path.join(cfg['out_dir'], os.path.basename(f))); continue
    if t < t_in + d_in:
        p = (t - t_in) / d_in
        sc = 0.55 + 0.45 * ease_out_back(p); op = smooth(min(p * 1.6, 1)); blur = 14 * (1 - smooth(p)); dy = 50 * (1 - smooth(p))
    elif t <= t_hold_end:
        p = (t - t_in - d_in) / max(t_hold_end - t_in - d_in, 1e-3)
        sc = 1.0 + 0.035 * p; op = 1; blur = 0; dy = 0
    else:
        p = (t - t_hold_end) / d_out
        e = ease_in_cubic(p); sc = 1.035 - 0.2 * e; op = 1 - smooth(p); blur = 10 * e; dy = -30 * e
    w = max(int(lw * sc), 2); h = int(logo0.height * w / logo0.width)
    lg = logo0.resize((w, h), Image.LANCZOS)
    if blur > 0.3:
        pad = int(blur * 3)
        tmp = Image.new('RGBA', (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0)); tmp.paste(lg, (pad, pad))
        lg = tmp.filter(ImageFilter.GaussianBlur(blur)); w, h = lg.size
    la = np.asarray(lg, np.float32) / 255.
    layer = np.zeros((bg.height, bg.width, 4), np.float32)
    x0, y0 = int(cx - w / 2), int(cy - h / 2 + dy)
    xs, ys = max(x0, 0), max(y0, 0); xe, ye = min(x0 + w, bg.width), min(y0 + h, bg.height)
    layer[ys:ye, xs:xe] = la[ys - y0:ye - y0, xs - x0:xe - x0]
    la_a = layer[..., 3] * op * (1 - a)          # hidden where the person is
    B = np.asarray(bg.convert('RGB'), np.float32) / 255.
    out = B * (1 - la_a[..., None]) + layer[..., :3] * la_a[..., None]
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(cfg['out_dir'], os.path.basename(f)))
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', cfg['out_dir'] + '/%04d.png', '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', cfg['out_mp4']], check=True)
print('ok', cfg['out_mp4'])
