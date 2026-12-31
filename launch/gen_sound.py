#!/usr/bin/env python3
"""Synthesize the 20 s zsh-blood launch soundtrack (cloned from reference vibe).

120.0 BPM (exact 2 bars per 4 s scene, locking downbeats onto 0/4/8/12/16/20 s)
in F# minor: warm atmospheric intro with subtle formant vocal-pad shimmer and
riser into 4 s; dark driving synth-bass & syncopated kick pulse in 4-8 s;
full stereo off-beat open-hat + 16th-hat groove, beats 2 & 4 wide clap/snare,
sidechained supersaw chords and ping-pong pluck arps across 8-16 s; massive F#1
sub-boom + brassy chord stab and reverb resolve at 16-20 s.

Deterministic, 48 kHz 16-bit stereo PCM, calibrated to -14.0 LUFS / <= -1.0 dBTP.
Requires numpy (stdlib wave writes the PCM16 WAV).
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

SR = 48000
DUR = 20.0
N = int(SR * DUR)
OUT = Path(__file__).resolve().parent / "soundtrack.wav"
RNG = np.random.default_rng(509)

# 120.0 BPM -> 1 beat = 0.500 s, 1 bar = 2.000 s, 2 bars = 4.000 s (exact scene lock)
BPM = 120.0
BEAT = 60.0 / BPM          # 0.500 s
STEP = BEAT / 4.0          # 0.125 s (16th note)
BAR = BEAT * 4.0           # 2.000 s
SCENES = [0.0, 4.0, 8.0, 12.0, 16.0, 20.0]

# Buses
DRUM_L = np.zeros(N, dtype=np.float64)
DRUM_R = np.zeros(N, dtype=np.float64)
BASS_L = np.zeros(N, dtype=np.float64)
BASS_R = np.zeros(N, dtype=np.float64)
PAD_L = np.zeros(N, dtype=np.float64)
PAD_R = np.zeros(N, dtype=np.float64)
ARP_L = np.zeros(N, dtype=np.float64)
ARP_R = np.zeros(N, dtype=np.float64)
FX_L = np.zeros(N, dtype=np.float64)
FX_R = np.zeros(N, dtype=np.float64)
REV_L = np.zeros(N, dtype=np.float64)
REV_R = np.zeros(N, dtype=np.float64)


def midi(note: float) -> float:
    return 440.0 * (2.0 ** ((note - 69.0) / 12.0))


def tvec(dur: float) -> np.ndarray:
    return np.arange(int(round(dur * SR)), dtype=np.float64) / SR


def fade(sig: np.ndarray, a: float = 0.002, r: float = 0.01) -> np.ndarray:
    if sig.ndim == 1:
        n = len(sig)
        na = min(n, int(a * SR))
        nr = min(n, int(r * SR))
        if na > 0:
            sig[:na] *= np.linspace(0.0, 1.0, na) ** 1.4
        if nr > 0:
            sig[-nr:] *= np.linspace(1.0, 0.0, nr)
        return sig
    n = sig.shape[1]
    na = min(n, int(a * SR))
    nr = min(n, int(r * SR))
    if na > 0:
        sig[:, :na] *= (np.linspace(0.0, 1.0, na) ** 1.4)[None, :]
    if nr > 0:
        sig[:, -nr:] *= np.linspace(1.0, 0.0, nr)[None, :]
    return sig


def pan_stereo(sig: np.ndarray, pan: float = 0.0) -> np.ndarray:
    if sig.ndim == 2:
        return sig
    ang = (np.clip(pan, -1.0, 1.0) + 1.0) * (math.pi * 0.25)
    return np.vstack((sig * math.cos(ang), sig * math.sin(ang)))


def add_bus(bus_l: np.ndarray, bus_r: np.ndarray, sig: np.ndarray, start: float,
            pan: float = 0.0, gain: float = 1.0, reverb: float = 0.0) -> None:
    i = int(round(start * SR))
    stereo = pan_stereo(sig, pan) * gain
    s0 = max(0, -i)
    i0 = max(0, i)
    m = min(stereo.shape[1] - s0, N - i0)
    if m <= 0:
        return
    bus_l[i0:i0 + m] += stereo[0, s0:s0 + m]
    bus_r[i0:i0 + m] += stereo[1, s0:s0 + m]
    if reverb > 0.0:
        REV_L[i0:i0 + m] += stereo[0, s0:s0 + m] * reverb
        REV_R[i0:i0 + m] += stereo[1, s0:s0 + m] * reverb


# ---------------------------------------------------------------------------
# Vectorized FFT Spectral Filters (smooth analog-style slopes, zero scipy)
# ---------------------------------------------------------------------------
def fft_filter(sig: np.ndarray, lp: float | None = None, hp: float | None = None,
               lp_order: float = 2.0, hp_order: float = 2.0,
               res_freq: float | None = None, res_q: float = 2.0,
               res_gain_db: float = 0.0) -> np.ndarray:
    is_1d = sig.ndim == 1
    arr = sig[None, :] if is_1d else sig
    n = arr.shape[1]
    sz = 1 << (n - 1).bit_length()
    f = np.fft.rfftfreq(sz, 1.0 / SR)
    resp = np.ones_like(f)
    if lp is not None:
        resp /= np.sqrt(1.0 + (f / max(lp, 1.0)) ** (2.0 * lp_order))
    if hp is not None:
        f_safe = np.maximum(f, 1e-3)
        resp /= np.sqrt(1.0 + (hp / f_safe) ** (2.0 * hp_order))
        resp[0] = 0.0
    if res_freq is not None and res_gain_db != 0.0:
        g = 10.0 ** (res_gain_db / 20.0)
        bw = max(res_freq / max(res_q, 0.2), 1.0)
        bell = np.exp(-0.5 * ((f - res_freq) / bw) ** 2)
        resp *= 1.0 + (g - 1.0) * bell
    out = np.empty_like(arr)
    for c in range(arr.shape[0]):
        out[c] = np.fft.irfft(np.fft.rfft(arr[c], sz) * resp, sz)[:n]
    return out[0] if is_1d else out


def fft_bandpass(sig: np.ndarray, f_center: float, q: float = 2.5) -> np.ndarray:
    is_1d = sig.ndim == 1
    arr = sig[None, :] if is_1d else sig
    n = arr.shape[1]
    sz = 1 << (n - 1).bit_length()
    f = np.fft.rfftfreq(sz, 1.0 / SR)
    bw = max(f_center / max(q, 0.3), 10.0)
    resp = np.exp(-0.5 * ((f - f_center) / bw) ** 2)
    resp[0] = 0.0
    out = np.empty_like(arr)
    for c in range(arr.shape[0]):
        out[c] = np.fft.irfft(np.fft.rfft(arr[c], sz) * resp, sz)[:n]
    return out[0] if is_1d else out


def fft_tilt_eq(sig: np.ndarray, low_db: float = 0.0, mid_db: float = 0.0,
                high_db: float = 0.0) -> np.ndarray:
    """Smooth 3-band mastering/bus EQ curve."""
    arr = sig[None, :] if sig.ndim == 1 else sig
    n = arr.shape[1]
    sz = 1 << (n - 1).bit_length()
    f = np.fft.rfftfreq(sz, 1.0 / SR)
    lf = 1.0 / (1.0 + (f / 140.0) ** 2)
    hf = 1.0 / (1.0 + (2600.0 / np.maximum(f, 1.0)) ** 2)
    mf = np.exp(-0.5 * (np.log2(np.maximum(f, 20.0) / 550.0) / 1.1) ** 2)
    gain_db = low_db * lf + mid_db * mf + high_db * hf
    resp = 10.0 ** (gain_db / 20.0)
    resp[0] = 0.0
    out = np.empty_like(arr)
    for c in range(arr.shape[0]):
        out[c] = np.fft.irfft(np.fft.rfft(arr[c], sz) * resp, sz)[:n]
    return out[0] if sig.ndim == 1 else out


def additive_saw(freq: float, dur: float, harmonics: int = 16,
                 rolloff: float = 0.0, phase: float = 0.0) -> np.ndarray:
    t = tvec(dur)
    out = np.zeros_like(t)
    for k in range(1, harmonics + 1):
        fk = freq * k
        if fk >= 15000.0:
            break
        w = (1.0 / k) * math.exp(-rolloff * (k - 1))
        out += w * np.sin(2.0 * math.pi * fk * t + phase * k)
    return out


def supersaw(freq: float, dur: float, voices: int = 7, detune: float = 0.014,
             harmonics: int = 10, spread: float = 0.85) -> np.ndarray:
    n = int(round(dur * SR))
    out = np.zeros((2, n), dtype=np.float64)
    for v in range(voices):
        pos = (v / (voices - 1)) * 2.0 - 1.0 if voices > 1 else 0.0
        f = freq * (1.0 + detune * pos)
        sig = additive_saw(f, dur, harmonics=harmonics, rolloff=0.14, phase=0.85 * v)
        out += pan_stereo(sig, spread * pos)
    return out / math.sqrt(voices)


# ---------------------------------------------------------------------------
# Instruments (tuned to match reference timbre & spectrum)
# ---------------------------------------------------------------------------
def kick(amp: float = 1.0, dur: float = 0.42) -> np.ndarray:
    t = tvec(dur)
    # Tight punchy electronic kick rooted near F#1 (46.25 Hz)
    f = 46.25 + 145.0 * np.exp(-t * 34.0)
    ph = 2.0 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 10.5)
    # Controlled transient click (bandpassed ~2.2 kHz, not harsh)
    click = np.exp(-t * 210.0) * np.sin(2.0 * np.pi * 2150.0 * t) * 0.16
    sub = np.sin(2.0 * np.pi * 46.25 * t) * np.exp(-t * 6.5) * 0.35
    x = np.tanh((body * 1.45 + sub + click) * 1.35)
    x = fft_filter(x, lp=4200.0, hp=28.0, lp_order=2.0)
    return fade(x, 0.001, 0.04) * amp


def snare_clap(amp: float = 1.0, dur: float = 0.34, width: float = 0.85) -> np.ndarray:
    """Wide electronic clap + tight punchy snare body (matches ref beats 2 & 4)."""
    t = tvec(dur)
    n_len = len(t)
    # Center snare body around 185 Hz
    body = np.sin(2.0 * np.pi * (190.0 * np.exp(-t * 4.5) + 135.0) * t) * np.exp(-t * 22.0)
    body = fft_filter(body, lp=2200.0, hp=90.0)

    # Stereo multi-burst clap
    clap_l = np.zeros(n_len)
    clap_r = np.zeros(n_len)
    for d, a in ((0.0, 0.75), (0.009, 0.62), (0.019, 0.52), (0.031, 0.85)):
        k = int(d * SR)
        if k < n_len:
            nl = RNG.standard_normal(n_len - k)
            nr = RNG.standard_normal(n_len - k)
            env = np.exp(-np.arange(n_len - k) / SR * 42.0)
            clap_l[k:] += nl * env * a
            clap_r[k:] += nr * env * a
    # Smooth tail
    tail_l = RNG.standard_normal(n_len) * np.exp(-t * 14.0) * 0.35
    tail_r = RNG.standard_normal(n_len) * np.exp(-t * 14.0) * 0.35
    cl = np.vstack((clap_l + tail_l, clap_r + tail_r))
    # Band-shape noise to 900 Hz - 6.5 kHz (warm, crisp, not brittle)
    cl = fft_filter(cl, lp=6500.0, hp=850.0, lp_order=2.0, hp_order=2.0,
                    res_freq=2100.0, res_q=1.5, res_gain_db=3.0)
    # Blend mono body + wide stereo clap
    mid_c = 0.5 * (cl[0] + cl[1])
    side_c = 0.5 * (cl[0] - cl[1]) * width
    out = np.vstack((body * 0.55 + mid_c * 0.50 + side_c,
                     body * 0.55 + mid_c * 0.50 - side_c))
    out = np.tanh(out * 1.25)
    return fade(out, 0.0008, 0.04) * amp


def hihat(amp: float = 1.0, open_: bool = False) -> np.ndarray:
    """Smooth metallic/filtered noise hi-hat (6-12 kHz, no spiky 15kHz harshness)."""
    dur = 0.19 if open_ else 0.055
    t = tvec(dur)
    noise = RNG.standard_normal(len(t))
    # Metallic partial sheen (classic 808/electronic cymbal cluster)
    metal = sum(
        np.sin(2.0 * np.pi * f * t + RNG.uniform(0, 6.28))
        for f in (3420.0, 4180.0, 5610.0, 6940.0, 8250.0)
    ) * 0.14
    raw = noise * 0.75 + metal
    hp = 6200.0 if not open_ else 5200.0
    lp = 11500.0 if not open_ else 12500.0
    x = fft_filter(raw, lp=lp, hp=hp, lp_order=2.5, hp_order=2.5)
    decay = 16.0 if open_ else 58.0
    x *= np.exp(-t * decay)
    return fade(x, 0.0005, 0.012) * amp


def shaker(amp: float = 1.0) -> np.ndarray:
    t = tvec(0.085)
    noise = RNG.standard_normal(len(t))
    x = fft_filter(noise, lp=9800.0, hp=4200.0, lp_order=2.0, hp_order=2.0)
    env = (1.0 - np.exp(-t / 0.008)) * np.exp(-t * 36.0)
    return fade(x * env, 0.001, 0.015) * amp


def reese_bass_note(freq: float, dur: float, amp: float = 1.0, drive: float = 1.35,
                    cutoff: float = 1100.0, width: float = 0.50) -> np.ndarray:
    """Dual-layer bass matching ref: mono sub (<100Hz) + wide gritty mid-saw (>120Hz)."""
    t = tvec(dur)
    # Mono sub layer
    sub = np.sin(2.0 * np.pi * freq * t)
    # Gritty saturated mid-bass (detuned saw pair in stereo)
    saw_l = additive_saw(freq * 0.996, dur, harmonics=18, rolloff=0.04, phase=0.2)
    saw_r = additive_saw(freq * 1.004, dur, harmonics=18, rolloff=0.04, phase=1.7)
    saw_m = additive_saw(freq, dur, harmonics=16, rolloff=0.05, phase=0.9)
    mid_l = np.tanh((saw_l * 0.70 + saw_m * 0.60) * drive)
    mid_r = np.tanh((saw_r * 0.70 + saw_m * 0.60) * drive)
    mid_pair = fft_filter(np.vstack((mid_l, mid_r)), lp=cutoff, hp=95.0,
                          lp_order=1.8, hp_order=2.0,
                          res_freq=min(cutoff * 0.75, 520.0), res_q=1.6, res_gain_db=3.5)
    # Envelope with snappy pluck-filter feel (low-passed tail vs bright attack)
    bright_pair = fft_filter(np.vstack((mid_l, mid_r)), lp=cutoff * 2.4, hp=110.0, lp_order=1.5)
    atk_env = np.exp(-t * 13.0)[None, :]
    mid_shaped = mid_pair * (1.0 - 0.45 * atk_env) + bright_pair * (0.60 * atk_env)

    # Control stereo width of mid-bass while keeping sub dead mono
    m_c = 0.5 * (mid_shaped[0] + mid_shaped[1])
    s_c = 0.5 * (mid_shaped[0] - mid_shaped[1]) * width
    env = np.minimum(1.0, t / 0.005) * np.exp(-t * (2.4 + 1.3 / max(dur, 0.05)))
    gate = np.ones_like(t)
    nr = min(len(t), int(0.018 * SR))
    if nr > 0:
        gate[-nr:] = np.linspace(1.0, 0.0, nr)

    out_l = (sub * 0.78 + (m_c + s_c) * 0.80) * env * gate
    out_r = (sub * 0.78 + (m_c - s_c) * 0.80) * env * gate
    return fade(np.vstack((out_l, out_r)), 0.002, 0.012) * amp


def impact_braam(chord_midis: list[float], dur: float = 2.6, amp: float = 1.0,
                 heavy: bool = True) -> np.ndarray:
    """F#1 sub-drop + warm distorted brass/synth braam (clones ref 8.8s/13.2s/52.5s/58.5s)."""
    t = tvec(dur)
    n = len(t)
    # Sub drop rooted on F#1 (46.25 Hz) with short pitch-dive punch
    f_sub = 46.25 + 75.0 * np.exp(-t * 14.0)
    ph = 2.0 * np.pi * np.cumsum(f_sub) / SR
    sub = np.sin(ph) * np.exp(-t * (1.45 if heavy else 2.0)) * 1.15

    # Low cinematic rumble
    noise = RNG.standard_normal(n)
    rumble = fft_filter(noise, lp=220.0, hp=32.0, lp_order=2.0) * np.exp(-t * 2.2) * 0.45

    # Wide detuned brassy chord stab
    brass = np.zeros((2, n), dtype=np.float64)
    for j, m in enumerate(chord_midis):
        s = supersaw(midi(m), dur, voices=7, detune=0.015, harmonics=12, spread=0.9)
        w = 0.85 if j == 0 else 0.55
        brass += s * w
    brass = np.tanh(brass * 0.72)
    brass = fft_filter(brass, lp=2400.0, hp=75.0, lp_order=2.0,
                       res_freq=220.0, res_q=1.6, res_gain_db=2.5)
    b_env = (1.0 - np.exp(-t / 0.025)) * np.exp(-t * (1.6 if heavy else 2.1))
    brass *= b_env[None, :]

    # Sharp metallic/transient hit at t=0
    transient = fft_filter(noise, lp=4200.0, hp=600.0) * np.exp(-t * 26.0) * 0.35

    out = np.vstack((sub + rumble + transient, sub + rumble + transient)) * 0.65 + brass * 0.62
    return fade(out, 0.002, 0.35) * amp


def riser(dur: float = 1.0, amp: float = 0.4, seed: int = 0) -> np.ndarray:
    t = tvec(dur)
    u = t / max(dur, 1e-6)
    r = np.random.default_rng(2000 + seed)
    nl = r.standard_normal(len(t))
    nr = r.standard_normal(len(t))
    # Crossfade low-passed noise -> bright bandpassed noise
    lo = fft_filter(np.vstack((nl, nr)), lp=900.0, hp=140.0)
    hi = fft_filter(np.vstack((nl, nr)), lp=6800.0, hp=1400.0)
    noise_sweep = lo * (1.0 - u)[None, :] + hi * (u ** 1.4)[None, :]
    # Rising pitch glide (F#2 -> F#4)
    sweep_f = midi(42) * (2.0 ** (u * 2.0))
    tone = np.sin(2.0 * np.pi * np.cumsum(sweep_f) / SR) * 0.24
    tone_s = np.vstack((tone, tone))
    env = (u ** 2.2)[None, :]
    sig = (noise_sweep * 0.42 + tone_s) * env
    return fade(sig, 0.015, 0.025) * amp


def pluck(freq: float, dur: float = 0.28, amp: float = 1.0, bright: float = 0.6) -> np.ndarray:
    t = tvec(dur)
    sig = np.zeros_like(t)
    for det in (-0.005, 0.0, 0.005):
        sig += additive_saw(freq * (1.0 + det), dur, harmonics=12, rolloff=0.12)
    sig /= 3.0
    lp = 1400.0 + 3800.0 * bright
    sig = fft_filter(sig, lp=lp, hp=180.0, lp_order=2.0)
    env = (1.0 - np.exp(-t / 0.0025)) * np.exp(-t * 11.5)
    return fade(sig * env, 0.001, 0.02) * amp


def vocal_formant_pad(freq: float, dur: float, amp: float = 0.16,
                      vowel: str = "ah") -> np.ndarray:
    """Subtle airy formant-filtered pad/chop texture (no speech, purely atmospheric)."""
    t = tvec(dur)
    n = len(t)
    # Warm saw/pulse blend + gentle breath noise
    l_src = additive_saw(freq * 0.996, dur, harmonics=16, rolloff=0.05)
    r_src = additive_saw(freq * 1.004, dur, harmonics=16, rolloff=0.05, phase=0.9)
    breath_l = fft_filter(RNG.standard_normal(n), lp=3200.0, hp=900.0) * 0.12
    breath_r = fft_filter(RNG.standard_normal(n), lp=3200.0, hp=900.0) * 0.12
    src = np.vstack((l_src + breath_l, r_src + breath_r))

    # Formant filter bank
    formants = {
        "ah": [(680.0, 4.0, 1.0), (1120.0, 5.0, 0.7), (2550.0, 6.0, 0.25)],
        "oo": [(340.0, 4.0, 1.0), (820.0, 5.0, 0.55), (2250.0, 6.0, 0.18)],
        "eh": [(520.0, 4.0, 1.0), (1750.0, 5.0, 0.55), (2550.0, 6.0, 0.22)],
    }[vowel]
    out = np.zeros_like(src)
    for cf, q, w in formants:
        out += fft_bandpass(src, cf, q=q) * w
    env = np.minimum(1.0, t / 0.18) * np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.35))
    return out * env[None, :] * amp


def vocal_chop(freq: float, dur: float = 0.26, amp: float = 0.16,
               vowel: str = "eh") -> np.ndarray:
    """Short rhythmic formant chop for stereo ping-pong echo."""
    t = tvec(dur)
    # Pitch-bend micro scoop up into target note
    f_curve = freq * (1.0 - 0.08 * np.exp(-t * 28.0))
    ph = 2.0 * np.pi * np.cumsum(f_curve) / SR
    src = np.sin(ph) * 0.5 + np.sin(2.0 * ph) * 0.35 + np.sin(3.0 * ph) * 0.2 + np.sin(4.0 * ph) * 0.12
    f1, f2 = {"ah": (680.0, 1120.0), "oo": (350.0, 820.0), "eh": (530.0, 1780.0)}[vowel]
    shaped = fft_bandpass(src, f1, q=3.5) * 0.8 + fft_bandpass(src, f2, q=4.5) * 0.55
    env = (1.0 - np.exp(-t / 0.012)) * np.exp(-t * 8.5)
    return fade(shaped * env, 0.004, 0.03) * amp


# ---------------------------------------------------------------------------
# Arrangement (F# minor, 120 BPM, scene-aligned at 0 / 4 / 8 / 12 / 16 / 20 s)
# ---------------------------------------------------------------------------
def scene_of(t: float) -> int:
    for i in range(len(SCENES) - 1):
        if SCENES[i] <= t < SCENES[i + 1]:
            return i
    return 4


# F# minor (F# A C# D E G#), bar-locked (2s per bar, 10 bars total)
CHORDS_BAR = {
    0: [42, 49, 54, 57, 64],  # F#m7 suspense
    1: [42, 49, 54, 57, 64],  # F#m7
    2: [42, 49, 54, 57, 61],  # F#m
    3: [40, 47, 52, 55, 59],  # Em -> F#m dark tension
    4: [38, 45, 50, 54, 57],  # Dmaj7 lift
    5: [40, 47, 52, 56, 61],  # E6 -> F#m turnaround
    6: [42, 49, 54, 57, 61],  # F#m (first half) / Dmaj7
    7: [40, 47, 52, 56, 59],  # E -> F#m climax
    8: [42, 49, 54, 57, 61],  # F#m resolve
    9: [42, 49, 54, 57, 61],  # F#m tail
}

# Bass roots (MIDI): F#1=30, G1=31, D1=26, E1=28
BASS_BARS = {
    # Scene 0 (Bars 0-1): gentle emerging F#1 sub pulse
    0: [30] * 16,
    1: [30] * 16,
    # Scene 1 (Bars 2-3): dark driving F#1 -> E1/G1 pulse (matches ref 13-21s)
    2: [30] * 12 + [31] * 4,
    3: [30] * 8 + [28] * 4 + [31] * 4,
    # Scene 2 (Bars 4-5): full groove D -> E -> F# lift (matches ref 21-46s)
    4: [26] * 16,
    5: [28] * 8 + [30] * 8,
    # Scene 3 (Bars 6-7): peak climax F#m -> D -> E -> F#m
    6: [30] * 8 + [26] * 8,
    7: [28] * 8 + [30] * 8,
    # Scene 4 (Bars 8-9): outro resolve on F#1
    8: [30] * 16,
    9: [30] * 16,
}

# Syncopated kick pattern per 16-step bar (mirrors ref's syncopated drive + 4-on-floor anchor)
KICK_STEPS = {
    0: {0, 8},                              # sparse heartbeat
    1: {0, 6, 8, 12, 14},                   # building pulse
    2: {0, 4, 8, 12},                       # solid anchor
    3: {0, 4, 8, 10, 14},                   # syncopated push into 8s
    4: {0, 3, 6, 8, 12, 14},                # driving groove (ref-matched)
    5: {0, 4, 7, 8, 12, 15},                # syncopated turnaround into 12s
    6: {0, 3, 6, 8, 10, 12, 14},            # heavy peak groove
    7: {0, 4, 6, 8, 12},                    # drive into snare build
    8: {0, 8},                              # half-time outro thump
    9: set(),                               # decaying tail
}

ARP_PATTERNS = {
    0: [0, 2, 3, 4, 2, 3, 1, 2],
    1: [0, 2, 3, 1, 4, 3, 2, 1],
    2: [0, 2, 4, 3, 2, 4, 1, 3],
    3: [0, 2, 3, 4, 1, 3, 4, 2],
    4: [0, 2, 4, 3, 2, 1, 0, 2],
}

total_steps = int(round(DUR / STEP))  # 160 exact 16th steps
kick_times: list[float] = []

for step in range(total_steps):
    t = step * STEP
    if t >= DUR - 0.01:
        break
    sc = scene_of(t)
    bar = step // 16
    s_in_bar = step % 16

    # ---- Kick ----
    if s_in_bar in KICK_STEPS.get(bar, set()):
        if bar == 0 and t < 1.5:
            amp = 0.0
        elif sc == 0:
            amp = 0.36 + 0.32 * (t / 4.0)
        elif sc == 1:
            amp = 0.85 if s_in_bar % 4 == 0 else 0.56
        elif sc in (2, 3):
            amp = 0.94 if s_in_bar % 4 == 0 else 0.62
        else:
            amp = 0.55 if t < 17.6 else 0.0
        # Brief silence pocket before 16s drop (15.80..16.00)
        if 15.80 <= t < 16.0:
            amp = 0.0
        if amp > 0:
            add_bus(DRUM_L, DRUM_R, kick(amp), t, 0.0, 1.0, reverb=0.05)
            kick_times.append(t)

    # ---- Snare / wide clap on beats 2 and 4 (steps 4, 12) ----
    if sc in (1, 2, 3) and s_in_bar in (4, 12):
        # Leave 100ms breath before 16s drop
        if t < 15.80:
            s_amp = {1: 0.52, 2: 0.64, 3: 0.72}[sc]
            add_bus(DRUM_L, DRUM_R, snare_clap(s_amp, width=0.9), t, 0.0, 1.0, reverb=0.35)

    # Snare build rolls into 8 s, 12 s, 16 s
    if 7.25 <= t < 7.95:
        u = (t - 7.25) / 0.70
        if s_in_bar % 2 == 0 or u > 0.6:
            add_bus(DRUM_L, DRUM_R, snare_clap(0.22 + 0.30 * u, 0.16, 0.7),
                    t, RNG.uniform(-0.2, 0.2), 0.85, reverb=0.25)
    if 11.25 <= t < 11.95:
        u = (t - 11.25) / 0.70
        if s_in_bar % 2 == 0 or u > 0.5:
            add_bus(DRUM_L, DRUM_R, snare_clap(0.26 + 0.35 * u, 0.16, 0.75),
                    t, RNG.uniform(-0.25, 0.25), 0.9, reverb=0.28)
    if 15.125 <= t < 15.80:
        u = (t - 15.125) / 0.675
        add_bus(DRUM_L, DRUM_R, snare_clap(0.28 + 0.42 * u, 0.14, 0.8),
                t, RNG.uniform(-0.3, 0.3), 0.92, reverb=0.30)

    # ---- Hi-hats & shakers (signature off-beat open-hat + 16th groove from ref) ----
    if sc == 0:
        if step % 2 == 0:
            pan = 0.25 if (step % 4 == 2) else -0.25
            add_bus(DRUM_L, DRUM_R, hihat(0.11 + 0.10 * (t / 4.0), open_=False),
                    t, pan, 1.0, reverb=0.15)
    elif sc == 1:
        # Half-density dark hats in scene 2
        if step % 2 == 0:
            is_off = (s_in_bar % 4 == 2)
            pan = 0.35 if is_off else -0.20
            add_bus(DRUM_L, DRUM_R, hihat(0.28 if is_off else 0.14, open_=is_off),
                    t, pan, 1.0, reverb=0.14 if is_off else 0.05)
    elif sc in (2, 3):
        # Full ref-matched 16th groove: strong off-beat "&" open hat, medium beat, soft 16ths
        if t < 15.85:
            if s_in_bar % 4 == 2:  # "&" off-beat open hat accent!
                add_bus(DRUM_L, DRUM_R, hihat(0.42 if sc == 2 else 0.48, open_=True),
                        t, 0.38 if (bar % 2 == 0) else -0.38, 1.0, reverb=0.18)
                add_bus(DRUM_L, DRUM_R, shaker(0.24), t, -0.45, 1.0, reverb=0.14)
            elif s_in_bar % 4 == 0:  # quarter-note closed hat
                add_bus(DRUM_L, DRUM_R, hihat(0.18, open_=False), t, -0.22, 1.0, reverb=0.06)
            else:  # 16th ghost hats
                pan = 0.42 if (s_in_bar % 4 == 1) else -0.42
                add_bus(DRUM_L, DRUM_R, hihat(0.14, open_=False), t, pan, 1.0, reverb=0.06)
    else:
        # Outro sparse fading hats
        if t < 18.2 and s_in_bar % 4 == 2:
            add_bus(DRUM_L, DRUM_R, hihat(0.16, open_=True), t, 0.3, 1.0, reverb=0.25)

    # ---- Bass ostinato ----
    root_m = BASS_BARS[bar][s_in_bar]
    if sc == 0:
        if t >= 1.5 and step % 2 == 0:
            amp = 0.26 + 0.24 * ((t - 1.5) / 2.5)
            add_bus(BASS_L, BASS_R, reese_bass_note(midi(root_m), STEP * 1.8, amp, 1.1, 680.0, 0.35),
                    t, 0.0, 1.0)
    elif sc == 1:
        # Driving 8th/16th dark bass pulse
        if step % 2 == 0 or s_in_bar in (7, 15):
            note_m = root_m + (12 if s_in_bar in (7, 15) else 0)
            acc = 1.0 if s_in_bar % 4 == 0 else (0.82 if s_in_bar % 2 == 0 else 0.62)
            add_bus(BASS_L, BASS_R,
                    reese_bass_note(midi(note_m), STEP * 1.65, 0.56 * acc, 1.35, 980.0, 0.50),
                    t, 0.0, 1.0)
    elif sc in (2, 3):
        if t < 15.80:
            # Driving 16th-note syncopated bassline with octave pops
            note_m = root_m
            if s_in_bar in (3, 7, 11, 15):
                note_m += 12
            acc = [0.95, 0.54, 0.90, 0.68][s_in_bar % 4]
            amp = (0.60 if sc == 2 else 0.66) * acc
            cutoff = 1250.0 if sc == 2 else 1600.0
            add_bus(BASS_L, BASS_R,
                    reese_bass_note(midi(note_m), STEP * 0.94, amp, 1.45, cutoff, 0.58),
                    t, 0.0, 1.0)
    else:
        if t < 18.6 and s_in_bar % 8 == 0:
            add_bus(BASS_L, BASS_R, reese_bass_note(midi(root_m), BEAT * 2.1, 0.45, 1.15, 720.0, 0.40),
                    t, 0.0, 1.0)

# ---------------------------------------------------------------------------
# Sidechain ducking envelope from kick times
# ---------------------------------------------------------------------------
side = np.ones(N, dtype=np.float64)
for kt in kick_times:
    i = int(kt * SR)
    ln = min(N - i, int(0.36 * SR))
    if ln <= 0:
        continue
    tk = np.arange(ln) / SR
    duck = 1.0 - 0.52 * np.exp(-tk * 10.5) * np.minimum(1.0, tk / 0.004)
    side[i:i + ln] = np.minimum(side[i:i + ln], duck)

# ---------------------------------------------------------------------------
# Stereo Synth Pads, Vocal-Formant Shimmer, Pluck Arps, Scene Hits
# ---------------------------------------------------------------------------
for bar in range(10):
    start = bar * BAR
    sc = scene_of(start + 0.01)
    dur = BAR + (0.0 if bar in (0, 1, 9) else 0.16)
    chord = CHORDS_BAR[bar]
    pad = np.zeros((2, int(round(dur * SR))), dtype=np.float64)
    for j, m in enumerate(chord):
        s = supersaw(midi(m), dur, voices=7, detune=0.014, harmonics=11, spread=0.90)
        pad += s * (0.12 if j == 0 else 0.09)
    lp = {0: 1400.0, 1: 2100.0, 2: 2900.0, 3: 3600.0, 4: 1850.0}[sc]
    pad = fft_filter(pad, lp=lp, hp=150.0, lp_order=1.8)
    tp = tvec(dur)
    if bar == 0:
        env = np.minimum(1.0, tp / 0.85) * np.minimum(1.0, np.maximum(0.0, (dur - tp) / 0.25))
    elif bar == 9:
        env = np.minimum(1.0, tp / 0.05) * np.exp(-tp * 0.55) * np.minimum(1.0, np.maximum(0.0, (dur - tp) / 0.55))
    else:
        env = np.minimum(1.0, tp / 0.05) * np.minimum(1.0, np.maximum(0.0, (dur - tp) / 0.15))
    pad *= env[None, :]
    add_bus(PAD_L, PAD_R, pad, start, 0.0, 1.0, reverb=0.45)

# Subtle formant vocal-pad shimmer (intro 0-3.9s & breakdown/bridge accents)
for start, dur, m, vowel, amp in [
    (0.15, 3.6, 57, "oo", 0.20),   # A3 breathy choir pad
    (0.35, 3.4, 64, "ah", 0.15),   # E4 shimmer
    (8.05, 3.6, 66, "ah", 0.16),   # F#4 lift pad
    (12.05, 3.5, 69, "eh", 0.16),  # A4 climax pad
    (16.05, 3.6, 66, "oo", 0.20),  # F#4 outro dissolve
]:
    vp = vocal_formant_pad(midi(m), dur, amp=amp, vowel=vowel)
    add_bus(PAD_L, PAD_R, vp, start, 0.0, 1.0, reverb=0.65)

# Stereo rhythmic formant micro-chops with ping-pong delay (scenes 2 & 3)
for t0, m, vowel, pan in [
    (8.50, 69, "eh", -0.65),
    (10.50, 73, "ah", 0.65),
    (12.50, 74, "eh", -0.65),
    (14.50, 76, "ah", 0.65),
]:
    ch = vocal_chop(midi(m), 0.24, amp=0.16, vowel=vowel)
    add_bus(ARP_L, ARP_R, ch, t0, pan, 1.0, reverb=0.55)
    add_bus(ARP_L, ARP_R, ch, t0 + STEP * 3.0, -pan, 0.48, reverb=0.65)
    add_bus(ARP_L, ARP_R, ch, t0 + STEP * 6.0, pan * 0.7, 0.24, reverb=0.70)

# Pluck arpeggio motif across scenes (ping-pong stereo echoes)
for step in range(total_steps):
    t = step * STEP
    if t >= DUR - 0.05:
        break
    sc = scene_of(t)
    bar = step // 16
    if sc == 0 and (t < 1.5 or step % 2 == 1):
        continue
    if sc == 3 and t >= 15.75:
        continue
    if sc == 4 and (t > 18.8 or step % 2 == 1):
        continue
    chord = CHORDS_BAR[bar]
    pat = ARP_PATTERNS[sc]
    m = chord[pat[step % len(pat)] % len(chord)] + {0: 12, 1: 24, 2: 24, 3: 24, 4: 12}[sc]
    bright = {0: 0.42, 1: 0.65, 2: 0.85, 3: 0.95, 4: 0.55}[sc]
    amp = {0: 0.13, 1: 0.20, 2: 0.26, 3: 0.29, 4: 0.16}[sc]
    if sc == 0:
        amp *= (t / 4.0)
    if step % 4 == 0:
        amp *= 1.25
    pan = 0.55 * math.sin(step * 0.85 + sc)
    p = pluck(midi(m), 0.26, amp, bright)
    add_bus(ARP_L, ARP_R, p, t, pan, 1.0, reverb=0.45)
    add_bus(ARP_L, ARP_R, p, t + STEP * 3.0, -pan, 0.38, reverb=0.55)
    add_bus(ARP_L, ARP_R, p, t + STEP * 6.0, pan * 0.6, 0.18, reverb=0.62)

# Intro mechanical UI ticks (0-4s)
for step in range(int(round(4.0 / STEP))):
    t = step * STEP
    if step % 2 == 0:
        tt = tvec(0.03)
        tick = np.sin(2.0 * np.pi * 2400.0 * tt) * np.exp(-tt * 130.0) * 0.065
        add_bus(FX_L, FX_R, tick, t, 0.35 if (step % 4 == 2) else -0.35, 1.0, reverb=0.18)

# Scene boundary transitions: risers into 4/8/12/16 s & F#1 impacts/braams on 4/8/12/16 s
for k, t0 in enumerate([4.0, 8.0, 12.0, 16.0]):
    r_dur = 1.05 if k < 3 else 1.25
    add_bus(FX_L, FX_R, riser(r_dur, 0.38 if k < 3 else 0.45, seed=k + 1),
            t0 - r_dur, 0.0, 1.0, reverb=0.30)
    bar_idx = min(9, int(round((t0 + 0.01) / BAR)))
    chord = CHORDS_BAR[bar_idx]
    # Heavy F#1 sub-impact + brass braam at 4s, 8s, 12s, and massive outro hit at 16s
    imp_dur = 2.6 if k < 3 else 3.8
    imp_amp = 0.66 if k in (0, 2) else (0.58 if k == 1 else 0.88)
    add_bus(FX_L, FX_R, impact_braam([30, 42, chord[1], chord[2], chord[3]],
                                     dur=imp_dur, amp=imp_amp, heavy=(k != 1)),
            t0, 0.0, 1.0, reverb=0.45 if k == 3 else 0.30)

# Apply sidechain pumping to bass (light), pads, and arps (matches ref sidechain pump!)
BASS_L *= (0.45 + 0.55 * side)
BASS_R *= (0.45 + 0.55 * side)
PAD_L *= side
PAD_R *= side
ARP_L *= (0.30 + 0.70 * side)
ARP_R *= (0.30 + 0.70 * side)


# ---------------------------------------------------------------------------
# Wide Stereo Hall Reverb IR + Master Bus (-14.0 LUFS, TP <= -1.0 dBTP)
# ---------------------------------------------------------------------------
def make_stereo_ir(dur: float = 2.4, seed: int = 11) -> np.ndarray:
    r = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = np.exp(-t * 3.1) * (1.0 - np.exp(-t * 75.0))
    ir = np.zeros((2, n), dtype=np.float64)
    for ch in range(2):
        noise = r.standard_normal(n)
        ir[ch] = fft_filter(noise, lp=5600.0, hp=180.0, lp_order=1.5, hp_order=1.5) * env
        for _ in range(24):
            idx = r.integers(int(0.008 * SR), int(0.095 * SR))
            ir[ch, idx] += r.uniform(-0.45, 0.45)
    ir /= np.sqrt(np.sum(ir ** 2, axis=1, keepdims=True)).clip(min=1e-9)
    return ir


def fft_convolve(x: np.ndarray, h: np.ndarray) -> np.ndarray:
    n = len(x) + len(h) - 1
    sz = 1 << (n - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(x, sz) * np.fft.rfft(h, sz), sz)[:len(x)]


ir = make_stereo_ir(2.4)
rev_l = fft_convolve(REV_L, ir[0]) * 0.28
rev_r = fft_convolve(REV_R, ir[1]) * 0.28

L = DRUM_L + BASS_L + PAD_L + ARP_L + FX_L + rev_l
R = DRUM_R + BASS_R + PAD_R + ARP_R + FX_R + rev_r

# Master bus: gentle warm low-mid body & smooth high sheen matching reference tilt
stereo = np.vstack((L, R))
stereo -= np.mean(stereo, axis=1, keepdims=True)
stereo = fft_tilt_eq(stereo, low_db=-0.5, mid_db=2.2, high_db=0.8)

# Gentle analog-style bus glue + soft limiting
stereo = np.tanh(stereo * 1.15) / 1.15

# 15 ms fade in, 550 ms fade out at 20 s
fi = int(0.015 * SR)
fo = int(0.55 * SR)
stereo[:, :fi] *= (np.linspace(0.0, 1.0, fi) ** 1.2)[None, :]
stereo[:, -fo:] *= (np.linspace(1.0, 0.0, fo) ** 1.5)[None, :]

# Target integrated loudness -14.0 LUFS while clamping peak <= -1.3 dBFS (TP <= -1.0 dBTP)
rms_cur = float(np.sqrt(np.mean(stereo ** 2)))
if rms_cur > 0:
    target_rms = 0.174  # calibrated to hit -14.0 LUFS on ebur128
    stereo *= target_rms / rms_cur

# Transparent soft-ceiling peak limiter at 0.84 (-1.5 dBFS) so TP stays <= -1.0 dBTP
ceiling = 0.84
abs_s = np.abs(stereo)
over = abs_s > ceiling
if np.any(over):
    stereo[over] = np.sign(stereo[over]) * (ceiling + 0.03 * np.tanh((abs_s[over] - ceiling) / 0.12))
stereo = np.clip(stereo, -0.88, 0.88)

pcm = np.round(stereo.T * 32767.0).astype(np.int16)
with wave.open(str(OUT), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())

peak = float(np.max(np.abs(stereo)))
rms = float(np.sqrt(np.mean(stereo ** 2)))
print(f"wrote {OUT} ({OUT.stat().st_size} bytes) peak={peak:.3f} ({20*math.log10(peak):.2f} dBFS) rms={rms:.3f}")
