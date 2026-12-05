"""Music analysis in pure numpy: tempo, beat grid, downbeats, energy, drops.

Cuts in a promo land on the beat, so everything downstream is timed against
the grid computed here. Method: spectral-flux onset envelope → tempo by
autocorrelation with a log-normal prior around 120 BPM → dynamic-programming
beat tracker (Ellis 2007) → downbeat phase from low-band (kick) onsets →
RMS energy curve → "drops" (downbeats with the biggest energy jump) and
best sustained windows for common promo lengths.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

SR = 22050
HOP = 512
NFFT = 2048
FRAME_T = HOP / SR       # ≈ 23 ms


def decode(path: Path, sr: int = SR) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True)
    if r.returncode:
        raise RuntimeError(f"cannot decode audio {path}: {r.stderr.decode()[:300]}")
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def _stft_mag(y: np.ndarray) -> np.ndarray:
    y = np.pad(y, (NFFT // 2, NFFT // 2))          # centred frames: frame n ↔ n*HOP/SR
    if len(y) < NFFT:
        y = np.pad(y, (0, NFFT - len(y)))
    n = 1 + (len(y) - NFFT) // HOP
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    win = np.hanning(NFFT).astype(np.float32)
    frames = y[idx] * win
    return np.abs(np.fft.rfft(frames, axis=1)).astype(np.float32)      # (frames, bins)


def _bands(mag: np.ndarray, lo_hz: float, hi_hz: float, n: int = 40) -> np.ndarray:
    """Average FFT bins into n log-spaced bands (a cheap mel spectrogram): keeps
    broadband hats from outvoting the kick and snare."""
    freqs = np.fft.rfftfreq(NFFT, 1 / SR)
    edges = np.geomspace(max(lo_hz, 30.0), hi_hz, n + 1)
    cols = []
    for a, b in zip(edges[:-1], edges[1:]):
        sel = (freqs >= a) & (freqs < b)
        if sel.any():
            cols.append(mag[:, sel].mean(axis=1))
    return np.stack(cols, axis=1)


def _flux(mag: np.ndarray, lo_hz: float = 30, hi_hz: float = 8000) -> np.ndarray:
    B = _bands(mag, lo_hz, hi_hz, 40 if hi_hz - lo_hz > 1000 else 6)
    S = 20 * np.log10(np.maximum(B, 1e-10))
    S = np.maximum(S, S.max() - 80)                 # 80 dB floor
    d = np.diff(S, axis=0, prepend=S[:1])
    o = np.maximum(d, 0).mean(axis=1)
    # remove slow trend, keep transients
    k = max(1, int(0.5 / FRAME_T))
    trend = np.convolve(o, np.ones(k) / k, mode="same")
    o = np.maximum(o - trend, 0)
    return o / (o.max() + 1e-9)


def _tempo(onset: np.ndarray, bpm_lo=60, bpm_hi=200, prior=120.0) -> float:
    o = onset - onset.mean()
    ac = np.correlate(o, o, mode="full")[len(o) - 1:]
    lags = np.arange(len(ac))
    with np.errstate(divide="ignore"):
        bpm = 60.0 / (lags * FRAME_T)
    ok = (bpm >= bpm_lo) & (bpm <= bpm_hi)
    weight = np.exp(-0.5 * (np.log2(np.where(ok, bpm, 1) / prior) / 0.9) ** 2)
    score = np.where(ok, ac * weight, -np.inf)
    i = int(np.argmax(score))
    if 1 <= i < len(score) - 1 and np.isfinite(score[i - 1]) and np.isfinite(score[i + 1]):
        a, b, c = score[i - 1], score[i], score[i + 1]   # parabolic refinement
        den = a - 2 * b + c
        i = i + (0.5 * (a - c) / den if den else 0)
    return 60.0 / (i * FRAME_T)


def _track(onset: np.ndarray, bpm: float, tightness: float = 100.0) -> np.ndarray:
    period = 60.0 / bpm / FRAME_T
    n = len(onset)
    score = onset.astype(np.float64).copy()
    back = np.full(n, -1)
    lo, hi = int(round(period / 2)), int(round(period * 2))
    offs = np.arange(lo, hi + 1)
    pen = -tightness * np.log(offs / period) ** 2
    for t in range(hi, n):
        cand = score[t - offs] + pen
        j = int(np.argmax(cand))
        score[t] = onset[t] + cand[j]
        back[t] = t - offs[j]
    # start from the best score in the last period
    tail = max(0, n - int(period))
    t = tail + int(np.argmax(score[tail:]))
    beats = []
    while t >= 0:
        beats.append(t)
        t = back[t]
    return np.array(beats[::-1]) * FRAME_T


def _rms(y: np.ndarray, step: float = 0.1) -> np.ndarray:
    k = int(SR * step)
    n = len(y) // k
    if n == 0:
        return np.zeros(1)
    r = np.sqrt((y[: n * k].reshape(n, k) ** 2).mean(axis=1))
    return r / (r.max() + 1e-9)


def analyze(path: Path, lengths=(10, 15, 20, 30)) -> dict:
    y = decode(path)
    dur = len(y) / SR
    mag = _stft_mag(y)
    kick = _flux(mag, 30, 160)
    # kick/snare anchor the beat in almost all promo music; broadband flux alone
    # locks onto off-beat hi-hats
    onset = _flux(mag) + kick
    onset /= onset.max() + 1e-9
    bpm = _tempo(onset)
    # most promo music sits 85-170 BPM; fold octave errors into that range
    while bpm < 85:
        bpm *= 2
    while bpm > 170:
        bpm /= 2
    beats = _track(onset, bpm)
    beats = beats[(beats >= 0) & (beats <= dur)]
    if len(beats) > 8:     # re-estimate tempo from the tracked grid (least squares:
        bpm = 60.0 / float(np.polyfit(np.arange(len(beats)), beats, 1)[0])  # beats sit on 23 ms frames)
    energy = _rms(y, 0.1)                       # 10 per second
    smooth = np.convolve(energy, np.ones(10) / 10, mode="same")

    def e_mean(t0, t1):
        a, b = int(t0 * 10), max(int(t0 * 10) + 1, int(t1 * 10))
        return float(smooth[a:b].mean()) if a < len(smooth) else 0.0

    bar = 4 * 60.0 / bpm
    # energy jump at every beat: next 2 bars vs previous 2 bars
    jumps = np.array([e_mean(t, t + 2 * bar) - e_mean(t - 2 * bar, t)
                      if 2 * bar <= t <= dur - 2 * bar else -1.0 for t in beats])
    # Downbeat phase. A clear drop almost always lands on bar 1, so take the
    # phase from the strongest jump; otherwise from the loudest low-band hits.
    if len(beats) >= 8 and jumps.max() > 0.15:
        phase = int(np.argmax(jumps)) % 4
    elif len(beats) >= 8:
        lows = _bands(mag, 30, 160, 1)[:, 0]
        idx = np.clip(np.round(beats / FRAME_T).astype(int), 0, len(lows) - 1)
        kb = np.array([lows[max(0, i - 2):i + 3].max() for i in idx])
        phase = int(np.argmax([kb[p::4].mean() for p in range(4)]))
    else:
        phase = 0
    downbeats = beats[phase::4]

    # drops: downbeats where the next 2 bars are much louder than the previous 2
    drops = sorted(((float(jumps[i]), float(beats[i])) for i in range(phase, len(beats), 4)
                    if jumps[i] > 0.08), reverse=True)
    top_drops = [t for _, t in drops[:3]]                    # strongest first

    windows = {}
    for L in lengths:
        best = None
        for t in downbeats:
            if t + L > dur:
                break
            s = e_mean(t, t + L) + 0.6 * max(0.0, e_mean(t, t + bar) - e_mean(max(0, t - bar), t))
            if best is None or s > best[0]:
                best = (s, float(t))
        if best:
            windows[str(L)] = round(best[1], 3)

    suggested = top_drops[0] if top_drops else windows.get("20", float(downbeats[0]) if len(downbeats) else 0.0)
    return {
        "file": str(path), "duration": round(dur, 3), "bpm": round(bpm, 2),
        "beat_seconds": round(60.0 / bpm, 4),
        "beats": [round(float(b), 3) for b in beats],
        "downbeats": [round(float(b), 3) for b in downbeats],
        "drops": [round(t, 3) for t in top_drops],
        "windows": windows,
        "suggested_start": round(float(suggested), 3),
        "energy": [round(float(v), 3) for v in smooth[::5]],     # every 0.5 s
    }


def grid_from(music: dict | None, start: float, length: float, bpm_default: float = 120.0) -> list[float]:
    """Beat times relative to video t=0 (music time `start`), extended past the
    end of the track (or synthesised at bpm_default with no music)."""
    if music and music.get("beats"):
        beats = [b - start for b in music["beats"] if b >= start - 1e-3]
        step = music.get("beat_seconds", 0.5)
    else:
        beats, step = [], 60.0 / bpm_default
    if not beats:
        beats = [0.0]
    if abs(beats[0]) > 0.06:            # t=0 is always a cut point
        beats.insert(0, 0.0)
    while beats[-1] < length + 4 * step:
        beats.append(beats[-1] + step)
    return [round(b, 4) for b in beats]


def snap_start(music: dict, t: float) -> float:
    """Snap a requested music start to the nearest beat (downbeat if close)."""
    if not music or not music.get("beats"):
        return max(0.0, t)
    db = np.array(music["downbeats"] or music["beats"])
    b = np.array(music["beats"])
    d = db[np.argmin(np.abs(db - t))]
    if abs(d - t) <= music["beat_seconds"] * 0.75:
        return float(d)
    return float(b[np.argmin(np.abs(b - t))])
