"""Audio effects.

Every effect is a small function ``f(data, samplerate) -> data`` operating on a
float32 array of shape (n_frames, n_channels). Use :func:`make_effect` to bind
parameters into such a callable for the project's ``apply_effect`` methods.

The set is tuned for music (e.g. Kurdish wedding songs that intentionally have
rich highs and lows): the emphasis is on *enhancing* tools (boosts, warmth,
reverb, gentle cleanup) rather than aggressive filters that gut the sound.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import butter, sosfiltfilt, iirnotch, filtfilt, oaconvolve


# --------------------------------------------------------------------------
# Level effects
# --------------------------------------------------------------------------
def normalize(data, samplerate, target_peak=0.98):
    """Scale so the loudest sample hits ``target_peak`` (peak normalisation)."""
    peak = float(np.max(np.abs(data))) if data.size else 0.0
    if peak <= 1e-9:
        return data.copy()
    return (data * (target_peak / peak)).astype(np.float32)


def gain(data, samplerate, gain_db=0.0):
    """Volume change in decibels (positive = louder)."""
    factor = 10.0 ** (gain_db / 20.0)
    return np.clip(data * factor, -1.0, 1.0).astype(np.float32)


def fade_in(data, samplerate, seconds=1.0):
    n = min(int(seconds * samplerate), len(data))
    if n <= 0:
        return data.copy()
    out = data.copy()
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
    out[:n] *= ramp
    return out


def fade_out(data, samplerate, seconds=1.5):
    n = min(int(seconds * samplerate), len(data))
    if n <= 0:
        return data.copy()
    out = data.copy()
    ramp = np.linspace(1.0, 0.0, n, dtype=np.float32)[:, None]
    out[-n:] *= ramp
    return out


# --------------------------------------------------------------------------
# Tone / EQ (enhancing - shelves boost, they don't cut the music)
# --------------------------------------------------------------------------
def bass_boost(data, samplerate, gain_db=4.0, freq=120.0):
    """Warm, fuller low end (low shelf). Positive dB boosts."""
    b, a = _shelf(samplerate, freq, gain_db, kind="low")
    return _apply_ba(data, b, a)


def treble_boost(data, samplerate, gain_db=3.0, freq=6000.0):
    """Add air/sparkle to the highs (high shelf). Positive dB boosts."""
    b, a = _shelf(samplerate, freq, gain_db, kind="high")
    return _apply_ba(data, b, a)


def presence(data, samplerate, gain_db=3.0):
    """A gentle vocal 'presence' lift around 3 kHz (peaking bell)."""
    b, a = _peaking(samplerate, 3000.0, gain_db, q=0.9)
    return _apply_ba(data, b, a)


# --------------------------------------------------------------------------
# Cleanup (gentle by default)
# --------------------------------------------------------------------------
def remove_rumble(data, samplerate, cutoff=40.0):
    """Remove inaudible sub-bass rumble/thumps below ``cutoff`` Hz.

    Default 40 Hz is below musical bass, so it cleans without thinning the song.
    """
    nyq = samplerate / 2.0
    norm = float(np.clip(cutoff / nyq, 1e-4, 0.999))
    sos = butter(2, norm, btype="highpass", output="sos")
    out = np.empty_like(data)
    for ch in range(data.shape[1]):
        out[:, ch] = sosfiltfilt(sos, data[:, ch])
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def remove_hum(data, samplerate, freq=50.0):
    """Notch out mains hum (use 50 Hz in EU, 60 Hz in US) and its 2nd harmonic."""
    out = data.astype(np.float64)
    for f in (freq, freq * 2.0):
        w0 = f / (samplerate / 2.0)
        if not (0 < w0 < 1):
            continue
        b, a = iirnotch(w0, Q=30.0)
        for ch in range(out.shape[1]):
            out[:, ch] = filtfilt(b, a, out[:, ch])
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def reduce_noise(data, samplerate, strength=0.30):
    """Gentle spectral-gate noise reduction. Keep ``strength`` low (0.2-0.4) for
    music so you clean hiss without the 'underwater' artefacts."""
    import noisereduce as nr

    strength = float(np.clip(strength, 0.0, 1.0))
    y = data.T  # noisereduce wants (channels, frames)
    reduced = nr.reduce_noise(y=y, sr=samplerate, stationary=True,
                              prop_decrease=strength)
    reduced = np.asarray(reduced, dtype=np.float32)
    if reduced.ndim == 1:
        reduced = reduced[None, :]
    return np.ascontiguousarray(reduced.T)


def trim_silence(data, samplerate, threshold_db=-45.0, pad_ms=80.0):
    """Trim leading/trailing near-silence below ``threshold_db``."""
    if data.size == 0:
        return data.copy()
    mono = np.mean(np.abs(data), axis=1)
    thresh = 10.0 ** (threshold_db / 20.0)
    loud = np.where(mono > thresh)[0]
    if loud.size == 0:
        return data.copy()
    pad = int(pad_ms / 1000.0 * samplerate)
    start = max(0, loud[0] - pad)
    end = min(len(data), loud[-1] + pad)
    return data[start:end].copy()


# --------------------------------------------------------------------------
# Space
# --------------------------------------------------------------------------
def reverb(data, samplerate, amount=0.25, decay=1.2):
    """Subtle hall reverb (adds space/warmth). ``amount`` is wet mix 0..0.6."""
    amount = float(np.clip(amount, 0.0, 0.9))
    decay = float(np.clip(decay, 0.1, 4.0))
    n_ir = int(decay * samplerate)
    if n_ir < 2 or amount <= 1e-4:
        return data.copy()
    t = np.linspace(0, decay, n_ir, dtype=np.float32)
    rng = np.random.default_rng(42)
    ir = rng.standard_normal(n_ir).astype(np.float32) * np.exp(-3.0 * t / decay)
    ir[0] = 1.0  # keep the dry transient crisp
    ir /= np.sqrt(np.sum(ir ** 2))
    out = np.empty_like(data)
    for ch in range(data.shape[1]):
        wet = oaconvolve(data[:, ch], ir)[:len(data)]
        out[:, ch] = (1.0 - amount) * data[:, ch] + amount * wet
    return np.clip(out, -1.0, 1.0).astype(np.float32)


# --------------------------------------------------------------------------
# Biquad helpers (RBJ audio EQ cookbook)
# --------------------------------------------------------------------------
def _shelf(fs, f0, gain_db, kind):
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * f0 / fs
    cos_w0, sin_w0 = np.cos(w0), np.sin(w0)
    alpha = sin_w0 / 2.0 * np.sqrt(2.0)  # shelf slope S = 1
    sa = 2.0 * np.sqrt(A) * alpha
    if kind == "low":
        b0 = A * ((A + 1) - (A - 1) * cos_w0 + sa)
        b1 = 2 * A * ((A - 1) - (A + 1) * cos_w0)
        b2 = A * ((A + 1) - (A - 1) * cos_w0 - sa)
        a0 = (A + 1) + (A - 1) * cos_w0 + sa
        a1 = -2 * ((A - 1) + (A + 1) * cos_w0)
        a2 = (A + 1) + (A - 1) * cos_w0 - sa
    else:  # high
        b0 = A * ((A + 1) + (A - 1) * cos_w0 + sa)
        b1 = -2 * A * ((A - 1) + (A + 1) * cos_w0)
        b2 = A * ((A + 1) + (A - 1) * cos_w0 - sa)
        a0 = (A + 1) - (A - 1) * cos_w0 + sa
        a1 = 2 * ((A - 1) - (A + 1) * cos_w0)
        a2 = (A + 1) - (A - 1) * cos_w0 - sa
    b = np.array([b0, b1, b2]) / a0
    a = np.array([a0, a1, a2]) / a0
    return b, a


def _peaking(fs, f0, gain_db, q=1.0):
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * f0 / fs
    cos_w0, sin_w0 = np.cos(w0), np.sin(w0)
    alpha = sin_w0 / (2.0 * q)
    b0 = 1 + alpha * A
    b1 = -2 * cos_w0
    b2 = 1 - alpha * A
    a0 = 1 + alpha / A
    a1 = -2 * cos_w0
    a2 = 1 - alpha / A
    b = np.array([b0, b1, b2]) / a0
    a = np.array([a0, a1, a2]) / a0
    return b, a


def _apply_ba(data, b, a):
    out = np.empty_like(data, dtype=np.float64)
    for ch in range(data.shape[1]):
        out[:, ch] = filtfilt(b, a, data[:, ch].astype(np.float64))
    return np.clip(out, -1.0, 1.0).astype(np.float32)


# --------------------------------------------------------------------------
# Registry used by the UI
# --------------------------------------------------------------------------
# name -> (function, {param_name: (label, default, min, max, step, suffix)})
EFFECTS = {
    "Normalize (even out volume)": (normalize, {
        "target_peak": ("Peak level", 0.98, 0.1, 1.0, 0.01, ""),
    }),
    "Volume": (gain, {
        "gain_db": ("Amount", 0.0, -30.0, 30.0, 0.5, " dB"),
    }),
    "Bass Boost": (bass_boost, {
        "gain_db": ("Amount", 4.0, -12.0, 12.0, 0.5, " dB"),
        "freq": ("Below", 120.0, 40.0, 400.0, 5.0, " Hz"),
    }),
    "Treble Boost (air)": (treble_boost, {
        "gain_db": ("Amount", 3.0, -12.0, 12.0, 0.5, " dB"),
        "freq": ("Above", 6000.0, 2000.0, 14000.0, 100.0, " Hz"),
    }),
    "Vocal Presence": (presence, {
        "gain_db": ("Amount", 3.0, -8.0, 8.0, 0.5, " dB"),
    }),
    "Reverb (add space)": (reverb, {
        "amount": ("Mix", 0.25, 0.0, 0.8, 0.05, ""),
        "decay": ("Room size", 1.2, 0.2, 3.5, 0.1, " s"),
    }),
    "Remove Rumble (sub-bass)": (remove_rumble, {
        "cutoff": ("Below", 40.0, 20.0, 200.0, 5.0, " Hz"),
    }),
    "Remove Hum (50/60 Hz)": (remove_hum, {
        "freq": ("Mains", 50.0, 50.0, 60.0, 10.0, " Hz"),
    }),
    "Gentle Noise Reduction": (reduce_noise, {
        "strength": ("Strength", 0.30, 0.0, 1.0, 0.05, ""),
    }),
    "Trim Silence (ends)": (trim_silence, {
        "threshold_db": ("Threshold", -45.0, -80.0, -10.0, 1.0, " dB"),
    }),
}


def make_effect(name: str, params: dict):
    """Return a bound ``f(data, sr)`` callable for the given effect + params."""
    func, _ = EFFECTS[name]
    return lambda data, sr: func(data, sr, **params)
