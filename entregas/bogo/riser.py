import numpy as np, sys
from scipy.signal import stft, istft, butter, sosfilt
import wave
sr = 48000
L = float(sys.argv[2]) if len(sys.argv) > 2 else 3.3   # build length (peak at L)
tail = 1.6
N = int((L + tail) * sr); t = np.arange(N) / sr
rng = np.random.default_rng(7)
p = np.clip(t / L, 0, 1)
build = (t < L)

def noise_layer(seed):
    n = np.random.default_rng(seed).standard_normal(N)
    f, fr, Z = stft(n, sr, nperseg=2048, noverlap=1536)
    tt = fr / L
    fc = 250 * 2 ** (np.clip(tt, 0, 1) * 4.6)          # 250 Hz -> ~6 kHz sweep
    bw = 0.55                                            # octaves
    mask = np.exp(-0.5 * (np.log2(np.maximum(f[:, None], 1) / fc[None, :]) / bw) ** 2)
    _, y = istft(Z * mask, sr, nperseg=2048, noverlap=1536)
    y = y[:N]; return y / (np.max(np.abs(y)) + 1e-9)

nl, nr = noise_layer(1), noise_layer(2)
# tonal: rising detuned saw-ish (additive), 2 octaves up
def tone(det):
    f0 = 98 * 2 ** (2.0 * p ** 1.6) * det
    ph = 2 * np.pi * np.cumsum(f0) / sr
    s = sum(np.sin(k * ph) / k for k in range(1, 9))
    return s / 2
tl = tone(1.0) + tone(1.006)
tr = tone(0.995) + tone(1.011)
trem = 0.75 + 0.25 * np.sin(2 * np.pi * np.cumsum(4 + 14 * p ** 2) / sr)
env = (p ** 2.4) * build
# micro fade at cutoff
cut = int(L * sr); env[cut - 240:cut] *= np.linspace(1, 0, 240)
left = (0.55 * nl + 0.45 * tl * trem) * env
right = (0.55 * nr + 0.45 * tr * trem) * env
# impact at L: sub drop + soft noise thump
ti = np.clip(t - L, 0, None); on = (t >= L)
fsub = 38 + 50 * np.exp(-ti * 9)
sub = np.sin(2 * np.pi * np.cumsum(fsub * on) / sr) * np.exp(-ti * 3.2) * on
thump = sosfilt(butter(2, 900, 'low', fs=sr, output='sos'), rng.standard_normal(N)) * np.exp(-ti * 14) * on
imp = 0.9 * sub + 0.35 * thump / (np.max(np.abs(thump)) + 1e-9)
left += imp; right += imp
st = np.stack([left, right], 1)
st = st / np.max(np.abs(st)) * 0.89
st = sosfilt(butter(2, 30, 'high', fs=sr, output='sos'), st, axis=0)
with wave.open(sys.argv[1], 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((np.clip(st, -1, 1) * 32767).astype('<i2').tobytes())
print("ok", N / sr)
