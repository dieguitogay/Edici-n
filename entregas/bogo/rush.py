# Organic "speed" riser: wind/air rush that accelerates, ending in a doppler pass-by whoosh.
import numpy as np, sys, wave
from scipy.signal import stft, istft, butter, sosfilt
sr = 48000
L = float(sys.argv[2]); tail = 1.0
N = int((L + tail) * sr); t = np.arange(N) / sr
p = np.clip(t / L, 0, 1); on = t >= L; ti = np.clip(t - L, 0, None)
R = np.random.default_rng(11)

def lfnoise(rate, seed):   # smooth random modulation
    r = np.random.default_rng(seed); k = int((L + tail) * rate) + 3
    pts = r.standard_normal(k); x = np.linspace(0, k - 3, N)
    return np.interp(x, np.arange(k), pts)

def shaped(seed, fc, bw, nper=2048):
    n = np.random.default_rng(seed).standard_normal(N)
    f, fr, Z = stft(n, sr, nperseg=nper, noverlap=nper * 3 // 4)
    fcs = np.interp(fr, t, fc); bws = np.interp(fr, t, bw)
    m = np.exp(-0.5 * (np.log2(np.maximum(f[:, None], 1) / fcs[None, :]) / bws[None, :]) ** 2)
    m *= (1 / np.sqrt(np.maximum(f[:, None], 20)))   # pinkish
    _, y = istft(Z * m, sr, nperseg=nper, noverlap=nper * 3 // 4)
    y = y[:N]; return y / (np.max(np.abs(y)) + 1e-9)

# center frequency: accelerating rise, then pass-by drop
rise = 180 * 2 ** (4.0 * p ** 1.8)
fc = np.where(on, rise[-1] * 0 + 180 * 2 ** 4.0 * 2 ** (-2.2 * (1 - np.exp(-ti * 5))), rise)
bw = 0.9 - 0.35 * p
out = np.zeros((N, 2))
for ch in (0, 1):
    air = shaped(10 + ch, fc, bw)
    hiss = shaped(20 + ch, fc * 2.6, bw * 0.8)
    turb = 1 + 0.35 * lfnoise(6 + 10 * 1, 30 + ch) * (0.4 + 0.6 * p)
    out[:, ch] = (0.75 * air + 0.35 * hiss) * turb
# low rumble (approaching body), lowpass sweep
rum = R.standard_normal(N); rum = np.cumsum(rum); rum -= np.convolve(rum, np.ones(4800) / 4800, 'same')
rum = sosfilt(butter(2, 220, 'low', fs=sr, output='sos'), rum); rum /= np.max(np.abs(rum)) + 1e-9
rum *= (0.3 + 0.7 * p) * (1 + 0.3 * lfnoise(9, 40))
out += 0.45 * rum[:, None]
# envelope: present from the start, accelerating build, pass-by peak at L then fast decay
env = np.where(on, np.exp(-ti * 5.5), 0.38 + 0.62 * p ** 1.7)
env *= np.clip(t / 0.12, 0, 1)
pk = np.exp(-((t - L) / 0.09) ** 2) * 0.6   # pass-by swell around the cut
env = env + pk
# stereo pan sweep L->R across the pass-by, widening during build
pan = np.where(on, np.clip(0.5 + ti * 2.5, 0.5, 1), 0.5 - 0.25 * np.sin(np.pi * p) * (p > 0.7))
out[:, 0] *= env * np.sqrt(2 * (1 - pan)); out[:, 1] *= env * np.sqrt(2 * pan)
out = sosfilt(butter(2, 35, 'high', fs=sr, output='sos'), out, axis=0)
out[-2400:] *= np.linspace(1, 0, 2400)[:, None]
out = out / np.max(np.abs(out)) * 0.89
with wave.open(sys.argv[1], 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((np.clip(out, -1, 1) * 32767).astype('<i2').tobytes())
print('ok', N / sr)
