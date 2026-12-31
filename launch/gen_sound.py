#!/usr/bin/env python3
"""Synthesize the 20 s zsh-blood launch soundtrack.

Fast dark cinematic tech-trailer cue (~140 BPM): pulsing synth bass, four-on-floor
kick with syncopated accents, snare/claps, 16th hats, supersaw pads, pluck arps,
scene risers, impacts and a reverb-washed resolve.  Deterministic, 48 kHz stereo.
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

L = np.zeros(N, dtype=np.float64)
R = np.zeros(N, dtype=np.float64)
REV_L = np.zeros(N, dtype=np.float64)
REV_R = np.zeros(N, dtype=np.float64)

BPM = 140.0
BEAT = 60.0 / BPM
STEP = BEAT / 4.0  # 16th note
BAR = BEAT * 4.0
SCENES = [0.0, 4.0, 8.0, 12.0, 16.0, 20.0]


def midi(note: float) -> float:
    return 440.0 * (2.0 ** ((note - 69.0) / 12.0))


def add(sig: np.ndarray, start: float, pan: float = 0.0, gain: float = 1.0,
        reverb: float = 0.0) -> None:
    """Mix mono/stereo *sig* into the master and optional reverb send."""
    i = int(round(start * SR))
    if sig.ndim == 1:
        gl = gain * (1.0 if pan <= 0 else 1.0 - 0.75 * pan)
        gr = gain * (1.0 if pan >= 0 else 1.0 + 0.75 * pan)
        stereo = np.vstack((sig * gl, sig * gr))
    else:
        stereo = sig * gain
    s0 = max(0, -i)
    i0 = max(0, i)
    m = min(stereo.shape[1] - s0, N - i0)
    if m <= 0:
        return
    L[i0:i0 + m] += stereo[0, s0:s0 + m]
    R[i0:i0 + m] += stereo[1, s0:s0 + m]
    if reverb > 0.0:
        REV_L[i0:i0 + m] += stereo[0, s0:s0 + m] * reverb
        REV_R[i0:i0 + m] += stereo[1, s0:s0 + m] * reverb


def tvec(dur: float) -> np.ndarray:
    return np.arange(int(round(dur * SR)), dtype=np.float64) / SR


def fade(sig: np.ndarray, a: float = 0.002, r: float = 0.01) -> np.ndarray:
    na = min(len(sig), int(a * SR))
    nr = min(len(sig), int(r * SR))
    if na > 0:
        sig[:na] *= np.linspace(0.0, 1.0, na) ** 1.5
    if nr > 0:
        sig[-nr:] *= np.linspace(1.0, 0.0, nr)
    return sig


def additive_saw(freq: float, dur: float, harmonics: int = 10,
                 decay_per_harm: float = 0.0, phase: float = 0.0) -> np.ndarray:
    t = tvec(dur)
    out = np.zeros_like(t)
    for k in range(1, harmonics + 1):
        fk = freq * k
        if fk >= 16500:
            break
        w = 1.0 / k
        if decay_per_harm > 0:
            w *= math.exp(-decay_per_harm * (k - 1))
        out += w * np.sin(2.0 * math.pi * fk * t + phase * k)
    return out


def supersaw(freq: float, dur: float, voices: int = 5, detune: float = 0.012,
             harmonics: int = 7) -> np.ndarray:
    out = np.zeros((2, int(round(dur * SR))), dtype=np.float64)
    for v in range(voices):
        pos = (v / (voices - 1)) * 2.0 - 1.0 if voices > 1 else 0.0
        f = freq * (1.0 + detune * pos)
        sig = additive_saw(f, dur, harmonics=harmonics, decay_per_harm=0.18,
                           phase=0.7 * v)
        p = 0.65 * pos
        gl = 1.0 if p <= 0 else 1.0 - 0.7 * p
        gr = 1.0 if p >= 0 else 1.0 + 0.7 * p
        out[0] += sig * gl
        out[1] += sig * gr
    return out / math.sqrt(voices)


# ---------------------------------------------------------------------------
# Instruments
# ---------------------------------------------------------------------------
def kick(amp: float = 1.0, dur: float = 0.45, punch: float = 1.0) -> np.ndarray:
    t = tvec(dur)
    f = 43.0 + 125.0 * np.exp(-t * 26.0)
    ph = 2.0 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 11.0)
    click = np.exp(-t * 180.0) * np.sin(2.0 * np.pi * 1800.0 * t) * 0.22 * punch
    sub = np.sin(2.0 * np.pi * 42.0 * t) * np.exp(-t * 5.0) * 0.35
    x = np.tanh((body * 1.5 + click + sub) * 1.4)
    x = fade(x, 0.001, 0.05)
    return x * amp


def snare(amp: float = 1.0, dur: float = 0.32, bright: float = 1.0) -> np.ndarray:
    t = tvec(dur)
    noise = RNG.standard_normal(len(t))
    # crude bright noise shaping: emphasise high frequencies by differencing
    bright_noise = np.diff(noise, prepend=0.0) * 0.9 + noise * 0.5
    body = np.sin(2.0 * np.pi * (185.0 * np.exp(-t * 3.0) + 120.0) * t) * np.exp(-t * 24.0)
    env = np.exp(-t * 17.0)
    x = bright_noise * env * 0.55 * bright + body * 0.7
    x = np.tanh(x * 1.6)
    return fade(x, 0.001, 0.03) * amp


def clap(amp: float = 1.0, dur: float = 0.28, pan: float = 0.0) -> np.ndarray:
    t = tvec(dur)
    noise = RNG.standard_normal(len(t))
    x = np.zeros_like(t)
    for d, a in ((0.0, 0.8), (0.011, 0.6), (0.023, 0.5), (0.036, 0.85)):
        k = int(d * SR)
        env = np.exp(-np.arange(len(t) - k) / SR * 45.0) if k < len(t) else np.array([])
        if k < len(t):
            x[k:] += noise[:len(env)] * env * a
    # short tail
    x += noise * np.exp(-t * 22.0) * 0.25
    x = fade(np.tanh(x * 1.2), 0.0005, 0.03)
    if pan == 0.0:
        return x * amp
    return x * amp  # pan handled by caller


def hat(amp: float = 1.0, dur: float = 0.045, open_: bool = False) -> np.ndarray:
    d = 0.24 if open_ else dur
    t = tvec(d)
    noise = RNG.standard_normal(len(t))
    # high-pass by first difference + second difference
    hp = np.diff(noise, n=2, prepend=[0.0, 0.0]) * 0.75 + noise * 0.15
    env = np.exp(-t * (13.0 if open_ else 70.0))
    x = fade(hp * env, 0.0005, 0.01)
    return x * amp


def impact(amp: float = 1.0, dur: float = 2.2) -> np.ndarray:
    t = tvec(dur)
    f = 30.0 + 95.0 * np.exp(-t * 9.0)
    ph = 2.0 * np.pi * np.cumsum(f) / SR
    sub = np.sin(ph) * np.exp(-t * 2.6) * 1.1
    noise = RNG.standard_normal(len(t))
    lp = np.zeros_like(noise)
    # cheap low-passed noise via cumulative smoothing at two scales
    lp = np.convolve(noise, np.ones(64) / 64.0, mode="same") * 0.7 + noise * np.exp(-t * 18.0) * 0.25
    # remove eventual DC from the convolution window
    x = np.tanh((sub + lp * np.exp(-t * 3.0)) * 1.2)
    return fade(x, 0.002, 0.3) * amp


def riser(dur: float = 0.9, amp: float = 0.4, seed: int = 0) -> np.ndarray:
    t = tvec(dur)
    u = t / max(dur, 1e-6)
    r = np.random.default_rng(1000 + seed)
    noise = r.standard_normal(len(t))
    # rising brightness: blend noise with differentiator increasing over time
    hp = np.diff(noise, prepend=0.0)
    sig = noise * (1.0 - u) * 0.45 + hp * u * 0.9
    env = np.clip(u, 0, 1) ** 2.3
    sweep_f = 180.0 * (2.0 ** (u * 2.7))
    tone = np.sin(2.0 * np.pi * np.cumsum(sweep_f) / SR) * 0.28
    x = (sig * 0.7 + tone) * env
    return fade(x, 0.01, 0.03) * amp


def reverse_swell(dur: float = 0.5, amp: float = 0.3) -> np.ndarray:
    t = tvec(dur)
    u = t / dur
    noise = RNG.standard_normal(len(t))
    hp = np.diff(noise, n=2, prepend=[0.0, 0.0])
    env = (u ** 3.0)
    return fade(hp * env, 0.01, 0.02) * amp


def pluck(freq: float, dur: float = 0.22, amp: float = 1.0,
          bright: float = 0.5) -> np.ndarray:
    t = tvec(dur)
    # 3 detuned saw partials + triangle body, decaying brightness
    x = np.zeros_like(t)
    for det in (-0.004, 0.0, 0.004):
        f = freq * (1.0 + det)
        for k in range(1, 9):
            if f * k > 15000:
                break
            w = (1.0 / k) * math.exp(-k * (0.55 - 0.35 * bright))
            x += w * np.sin(2.0 * math.pi * f * k * t + 0.1 * k)
    env = (1.0 - np.exp(-t / 0.002)) * np.exp(-t * 13.0)
    x = x * env * 0.45
    return fade(x, 0.001, 0.02) * amp


def bass_note(freq: float, dur: float, amp: float = 1.0, drive: float = 1.0) -> np.ndarray:
    t = tvec(dur)
    saw = additive_saw(freq, dur, harmonics=10, decay_per_harm=0.3)
    saw2 = additive_saw(freq * 1.004, dur, harmonics=8, decay_per_harm=0.42, phase=1.1)
    sub = np.sin(2.0 * np.pi * (freq * 0.5) * t)
    env = np.minimum(1.0, t / 0.006) * np.exp(-t * (4.0 + 2.0 / max(dur, 0.02)))
    gate = np.ones_like(t)
    nr = int(0.015 * SR)
    if nr > 0:
        gate[-nr:] = np.linspace(1.0, 0.0, nr)
    x = (saw * 0.45 + saw2 * 0.25 + sub * 0.85) * env * gate
    x = np.tanh(x * drive)
    return fade(x, 0.002, 0.01) * amp


def braam(chord_midis: list[float], dur: float = 1.4, amp: float = 1.0) -> np.ndarray:
    out = np.zeros((2, int(round(dur * SR))), dtype=np.float64)
    for j, m in enumerate(chord_midis):
        s = supersaw(midi(m), dur, voices=5, detune=0.014, harmonics=8)
        # brass-like swell envelope
        t = tvec(dur)
        env = (1.0 - np.exp(-t / 0.035)) * np.exp(-t * 1.8)
        out += s * env * (0.7 if j > 0 else 1.0)
    out = np.tanh(out * 0.55)
    return out * amp


# ---------------------------------------------------------------------------
# Arrangement helpers
# ---------------------------------------------------------------------------
def scene_of(t: float) -> int:
    for i in range(len(SCENES) - 1):
        if SCENES[i] <= t < SCENES[i + 1]:
            return i
    return 4


CHORDS = {
    0: [38, 45, 50, 53],          # D2 A2 D3 F3 (Dm, no third in pad maybe)
    1: [38, 50, 53, 57, 62],      # D2 D3 F3 A3 D4 (Dm)
    2: [34, 46, 50, 53, 58],      # Bb1 Bb2 D3 F3 Bb3 (Bb)
    3: [41, 48, 53, 57, 60],      # F2 C3 F3 A3 C4 (F)
    4: [38, 45, 50, 53, 57],      # D2 A2 D3 F3 A3 (Dm resolve)
}
ROOTS = {
    0: (26, 38),                  # D1, D2
    1: (26, 38),
    2: (22, 34),                  # Bb0, Bb1
    3: (29, 41),                  # F1, F2
    4: (26, 38),
}
ARP_PATTERNS = {
    0: [0, 2, 1, 3, 2, 1, 0, 2],
    1: [0, 2, 3, 1, 2, 3, 0, 1],
    2: [0, 1, 3, 2, 4, 2, 3, 1],
    3: [0, 2, 4, 3, 1, 3, 2, 4],
    4: [0, 2, 1, 3, 2, 1, 0, 2],
}
ARP_LIFT = {0: 12, 1: 24, 2: 24, 3: 24, 4: 12}
BASS_ACCENT = [1.0, 0.5, 0.85, 0.55, 1.0, 0.5, 0.9, 0.55,
               1.0, 0.5, 0.85, 0.55, 0.9, 0.6, 1.0, 0.55]

# Timing grid: run through all 16th steps across 20 s.
total_steps = int(math.ceil(DUR / STEP))
kick_times: list[float] = []

for step in range(total_steps):
    t = step * STEP
    if t >= DUR - 0.02:
        break
    sc = scene_of(t)
    in_scene = t - SCENES[sc]
    # ---- Kick ----
    kick_amp = 0.0
    if sc == 0:
        # sparse heartbeat pulse building into 4 s
        if step % 8 == 0 or (step % 8 == 6 and t >= 2.5):
            kick_amp = 0.42 + 0.28 * (t / 4.0)
    elif sc == 1:
        if step % 4 == 0:
            kick_amp = 0.86
        elif step % 8 == 7:
            kick_amp = 0.48
    elif sc == 2:
        if step % 4 == 0:
            kick_amp = 0.9
        elif step % 16 in (10, 15):
            kick_amp = 0.55
    elif sc == 3:
        if step % 4 == 0:
            kick_amp = 0.98
        elif step % 16 in (6, 10, 14):
            kick_amp = 0.6
    else:
        # outro: sparse half-time thump and final accent
        if step % 8 == 0 and t < 18.8:
            kick_amp = 0.62
        elif abs(t - 19.286) < STEP * 0.6:
            kick_amp = 0.5
    if kick_amp > 0:
        add(kick(kick_amp, 0.45, 1.0), t, 0.0, 1.0, reverb=0.04)
        kick_times.append(t)

    # ---- Snare / clap ----
    if sc in (1, 2, 3):
        if step % 8 == 4:  # beats 2 and 4
            snare_amp = {1: 0.48, 2: 0.56, 3: 0.65}[sc]
            add(snare(snare_amp, 0.30, 1.0), t, 0.0, 1.0, reverb=0.30)
            add(clap(snare_amp * 0.55, 0.25, 0.0), t + 0.006, 0.15, 1.0, reverb=0.30)
    # Snare build/roll into 12 and 16
    if 11.2 <= t < 12.0:
        u = (t - 11.2) / 0.8
        if step % 2 == 0 or u > 0.65:
            add(snare(0.22 + 0.35 * u, 0.16, 1.1), t, RNG.uniform(-0.2, 0.2), 0.85,
                reverb=0.25)
    if 15.2 <= t < 16.0:
        u = (t - 15.2) / 0.8
        if step % 2 == 0 or u > 0.45:
            add(snare(0.25 + 0.4 * u, 0.16, 1.1), t, RNG.uniform(-0.25, 0.25), 0.9,
                reverb=0.25)
    # Tom fill into 8 and 12
    if 7.55 <= t < 8.0:
        m = (t - 7.55) / 0.45
        f = 180.0 * (1.0 - 0.55 * m)
        tt = tvec(0.12)
        tom = np.sin(2 * np.pi * f * tt * (1 + 0.4 * np.exp(-tt * 30))) * np.exp(-tt * 24)
        add(fade(tom, 0.001, 0.02) * (0.45 + 0.35 * m), t, -0.3 + 0.6 * m, 1.0, reverb=0.18)
    if 11.55 <= t < 12.0:
        m = (t - 11.55) / 0.45
        f = 200.0 * (1.0 - 0.6 * m)
        tt = tvec(0.12)
        tom = np.sin(2 * np.pi * f * tt * (1 + 0.4 * np.exp(-tt * 30))) * np.exp(-tt * 24)
        add(fade(tom, 0.001, 0.02) * (0.5 + 0.35 * m), t, 0.35 - 0.7 * m, 1.0, reverb=0.18)

    # ---- Hats / percussion ----
    if sc == 0:
        if step % 2 == 0:
            add(hat(0.10 + 0.06 * (t / 4.0), 0.04), t, 0.15 if step % 4 else -0.15, 1.0)
        if step % 16 == 14 and t > 2.0:
            add(hat(0.12, 0.2, True), t, 0.1, 1.0)
    elif sc in (1, 2, 3):
        vel = 0.16 if step % 4 != 0 else 0.22
        if step % 2 == 1:
            vel *= 0.65
        add(hat(vel, 0.035), t, 0.22 if step % 4 in (0, 1) else -0.22, 1.0)
        if step % 8 == 2:
            add(hat(0.18, 0.2, True), t, 0.15, 1.0, reverb=0.08)
        # subtle shaker 8ths
        if step % 2 == 0 and sc >= 2:
            sh = RNG.standard_normal(int(0.08 * SR))
            tt = np.arange(len(sh)) / SR
            sh = np.diff(sh, prepend=0) * np.exp(-tt * 42) * 0.12
            add(fade(sh, 0.001, 0.01), t + STEP * 0.5, -0.35, 1.0, reverb=0.06)
    else:
        if step % 8 == 2:
            add(hat(0.09, 0.04), t, 0.2, 1.0)
        if step % 16 == 8:
            add(hat(0.08, 0.18, True), t, -0.15, 1.0, reverb=0.12)

    # ---- Bass ostinato ----
    if sc == 0:
        if step % 2 == 0:
            root = midi(ROOTS[sc][1])
            amp = 0.34 + 0.12 * (t / 4.0)
            add(bass_note(root, STEP * 1.6, amp, 0.8), t, 0.0, 0.8)
    elif sc in (1, 2, 3):
        root_m = ROOTS[sc][1]
        if sc == 3 and step % 16 in (3, 7, 11, 15):
            root_m += 12
        if sc == 2 and step % 16 in (6, 14):
            root_m += 12
        acc = BASS_ACCENT[step % 16]
        amp = {1: 0.52, 2: 0.58, 3: 0.68}[sc] * acc
        add(bass_note(midi(root_m), STEP * 0.92, amp, 1.25 if sc == 3 else 1.0),
            t, 0.0, 0.95)
    else:
        if step % 4 == 0 and t < 19.1:
            root = midi(ROOTS[sc][1])
            add(bass_note(root, STEP * 2.8, 0.42, 0.8), t, 0.0, 0.8)
        elif step % 8 == 6 and t < 18.6:
            add(bass_note(midi(ROOTS[sc][1] + 12), STEP * 1.4, 0.24, 0.7), t, 0.0, 0.8)

# ---------------------------------------------------------------------------
# Sustained pads, arps, scene FX
# ---------------------------------------------------------------------------
# Sidechain envelope used later for bass/pads/arp (duck around every kick)
side = np.ones(N, dtype=np.float64)
for kt in kick_times:
    i = int(kt * SR)
    ln = min(N - i, int(0.34 * SR))
    if ln <= 0:
        continue
    t = np.arange(ln) / SR
    duck = 1.0 - 0.42 * np.exp(-t * 12.0) * np.minimum(1.0, t / 0.004)
    side[i:i + ln] = np.minimum(side[i:i + ln], duck)

BASS_L = np.zeros(N)
BASS_R = np.zeros(N)
PAD_L = np.zeros(N)
PAD_R = np.zeros(N)
ARP_L = np.zeros(N)
ARP_R = np.zeros(N)
DRONE_L = np.zeros(N)
DRONE_R = np.zeros(N)

# We need separated buses for sidechain; regenerate key rhythmic parts into buses.
# Rather than duplicating all generation, apply extra sidechain globally after mix
# would also duck kicks, so keep a parallel softer version: build pads/arps directly
# into buses and add bass to a bus by subtracting?  Simpler: bass/pads/arps were
# added to master; instead generate pads and arps here into buses and apply sidechain
# before summing into the master.  Bass was already mixed; apply a light global
# sidechain only to pad/arp/drone sends and regenerate bass bus via small helper.

def add_bus(bus_l: np.ndarray, bus_r: np.ndarray, sig: np.ndarray, start: float,
            pan: float = 0.0, gain: float = 1.0) -> None:
    i = int(round(start * SR))
    if sig.ndim == 1:
        gl = gain * (1.0 if pan <= 0 else 1.0 - 0.75 * pan)
        gr = gain * (1.0 if pan >= 0 else 1.0 + 0.75 * pan)
        stereo = np.vstack((sig * gl, sig * gr))
    else:
        stereo = sig * gain
    s0 = max(0, -i)
    i0 = max(0, i)
    m = min(stereo.shape[1] - s0, N - i0)
    if m <= 0:
        return
    bus_l[i0:i0 + m] += stereo[0, s0:s0 + m]
    bus_r[i0:i0 + m] += stereo[1, s0:s0 + m]


# Pads per scene
for sc in range(5):
    start = SCENES[sc]
    dur = SCENES[sc + 1] - start
    if sc == 0:
        dur_pad = dur
    else:
        dur_pad = dur + 0.18
    chord = CHORDS[sc]
    pad = np.zeros((2, int(round(dur_pad * SR))), dtype=np.float64)
    for j, m in enumerate(chord):
        f = midi(m)
        s = supersaw(f, dur_pad, voices=5, detune=0.011, harmonics=6)
        gain = 0.10 if j == 0 else 0.075
        pad += s * gain
    t = tvec(dur_pad)
    if sc == 0:
        env = np.minimum(1.0, t / 0.8) * np.minimum(1.0, np.maximum(0.0, (dur_pad - t) / 0.4))
    elif sc == 4:
        env = np.minimum(1.0, t / 0.08) * np.exp(-t * 0.55) * np.minimum(1.0, np.maximum(0.0, (dur_pad - t) / 0.5))
    else:
        env = np.minimum(1.0, t / 0.06) * np.minimum(1.0, np.maximum(0.0, (dur_pad - t) / 0.15))
    pad *= env[None, :]
    add_bus(PAD_L, PAD_R, pad, start, 0.0, 1.0)

# Intro/outro drone: dark low pulse
for start, dur, m, amp in [(0.0, 4.0, 38, 0.12), (16.0, 3.8, 26, 0.22),
                           (16.0, 3.8, 38, 0.14)]:
    f = midi(m)
    t = tvec(dur)
    sig = additive_saw(f, dur, harmonics=8, decay_per_harm=0.28) * 0.65
    sig += np.sin(2 * np.pi * f * 0.5 * t) * 0.6
    env = np.minimum(1.0, t / 0.6) * np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.8))
    add_bus(DRONE_L, DRONE_R, sig * env, start, 0.0, amp)

# Pluck arp: run 16th grid; skip some notes for groove; different pattern per scene
for step in range(total_steps):
    t = step * STEP
    if t >= DUR - 0.03:
        break
    sc = scene_of(t)
    if sc == 0 and (step < 8 or t < 2.0):
        continue
    if sc == 4 and t > 19.15:
        continue
    chord = CHORDS[sc]
    pat = ARP_PATTERNS[sc]
    idx = pat[step % len(pat)]
    m = chord[idx % len(chord)] + ARP_LIFT[sc]
    if sc == 0 and step % 2 == 1:
        continue
    if sc == 4 and step % 2 == 1 and t > 17.2:
        continue
    freq = midi(m)
    bright = {0: 0.35, 1: 0.55, 2: 0.65, 3: 0.8, 4: 0.45}[sc]
    amp = {0: 0.12, 1: 0.17, 2: 0.19, 3: 0.23, 4: 0.13}[sc]
    if sc == 0:
        amp *= t / 4.0
    if step % 4 == 0:
        amp *= 1.25
    pan = 0.35 * math.sin(step * 0.9 + sc)
    note = pluck(freq, 0.26, amp, bright)
    add_bus(ARP_L, ARP_R, note, t, pan, 1.0)
    # dotted-16th / 16th delay echo
    add_bus(ARP_L, ARP_R, note, t + STEP * 3.0, -pan, 0.32)
    add_bus(ARP_L, ARP_R, note, t + STEP * 6.0, pan * 0.7, 0.16)

# Apply sidechain to pads/arps/drone then add to master/reverb
PAD_L *= side
PAD_R *= side
ARP_L *= side
ARP_R *= side
DRONE_L *= side
DRONE_R *= side
L += PAD_L * 0.95 + ARP_L * 0.9 + DRONE_L * 0.9
R += PAD_R * 0.95 + ARP_R * 0.9 + DRONE_R * 0.9
REV_L += PAD_L * 0.35 + ARP_L * 0.45 + DRONE_L * 0.12
REV_R += PAD_R * 0.35 + ARP_R * 0.45 + DRONE_R * 0.12

# Scene instruments at boundaries: impacts, risers, reverse swells, braams
for k, t0 in enumerate([4.0, 8.0, 12.0, 16.0]):
    # riser before the hit
    add(riser(0.95, 0.35 if k < 3 else 0.42, seed=k + 1), t0 - 0.95,
        0.0 if k % 2 == 0 else 0.12, 1.0, reverb=0.25)
    add(reverse_swell(0.45, 0.22), t0 - 0.45, -0.2 if k % 2 else 0.2, 1.0, reverb=0.2)
    # impact
    add(impact(0.62 if k < 3 else 0.72, 2.4), t0, 0.0, 1.0, reverb=0.12)
    # braam chord at the first three scene changes and lighter at outro
    chord = CHORDS[scene_of(t0 + 0.01)]
    br = braam([chord[0] + 12, chord[2] + 12, chord[3] + 12],
               1.5 if k < 3 else 2.2, 0.30 if k < 3 else 0.38)
    add(br, t0, 0.0, 1.0, reverb=0.45)

# Intro chime motif (subtle) and outro chime resolve
for t0, m, amp in [(0.0, 74, 0.12), (1.0, 69, 0.09), (2.0, 77, 0.10),
                   (3.0, 74, 0.12), (16.0, 69, 0.13), (16.86, 74, 0.10),
                   (17.7, 77, 0.08)]:
    f = midi(m)
    tt = tvec(0.9)
    bell = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * f * 2.01 * tt)
            + 0.18 * np.sin(2 * np.pi * f * 3.0 * tt)) * np.exp(-tt * 5.5)
    add(fade(bell, 0.003, 0.1) * amp, t0, 0.25 if m % 2 else -0.25, 1.0, reverb=0.5)

# Subtle tick/clock 16ths in intro
for step in range(int(4.0 / STEP)):
    t = step * STEP
    if step % 2 == 0:
        tt = tvec(0.03)
        tick = np.sin(2 * np.pi * 2400 * tt) * np.exp(-tt * 120) * 0.06
        add(tick, t, 0.2 if step % 4 else -0.2, 1.0, reverb=0.12)

# Sub pulse layer at end for final resolve
sub_t = tvec(1.5)
sub_env = np.minimum(1.0, sub_t / 0.02) * np.exp(-sub_t * 2.2)
add(np.sin(2 * np.pi * 36.71 * sub_t) * sub_env * 0.45, 19.0, 0.0, 1.0, reverb=0.05)

# ---------------------------------------------------------------------------
# Reverb (convolution with synthetic decaying stereo IR), master, write
# ---------------------------------------------------------------------------
def make_ir(dur: float = 2.2, seed: int = 7) -> np.ndarray:
    r = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = np.exp(-t * 3.4) * (1.0 - np.exp(-t * 90.0))
    ir = np.zeros((2, n), dtype=np.float64)
    for ch in range(2):
        noise = r.standard_normal(n)
        # soften highs slightly with a small moving average
        soft = np.convolve(noise, np.ones(4) / 4.0, mode="same")
        ir[ch] = (noise * 0.55 + soft * 0.65) * env
        # sparse early reflections
        for _ in range(18):
            idx = r.integers(0, int(0.08 * SR))
            ir[ch, idx] += r.uniform(-0.5, 0.5)
    ir /= np.sqrt(np.sum(ir ** 2, axis=1, keepdims=True)).clip(min=1e-9)
    return ir


def fft_convolve(x: np.ndarray, h: np.ndarray) -> np.ndarray:
    n = len(x) + len(h) - 1
    sz = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, sz) * np.fft.rfft(h, sz), sz)[:n]
    return y[:len(x)]


ir = make_ir(2.1)
rev_l = fft_convolve(REV_L, ir[0]) * 0.20
rev_r = fft_convolve(REV_R, ir[1]) * 0.20
L += rev_l
R += rev_r

# Gentle stereo widening on mid/high content is already provided by pads/hats.
# Master bus: high-pass-ish DC remove via mean subtraction, soft clip, normalize.
L -= np.mean(L)
R -= np.mean(R)
stereo = np.vstack((L, R))
# gentle glue: soft saturation, then normalize with headroom
stereo = np.tanh(stereo * 1.15) / 1.15
peak = float(np.max(np.abs(stereo)))
if peak > 0:
    # target roughly -14 LUFS integrated while keeping true peaks well below 0 dBFS
    stereo *= 0.51 / peak

# 15 ms fade in, 450 ms fade out at the end
fi = int(0.015 * SR)
fo = int(0.45 * SR)
stereo[:, :fi] *= np.linspace(0.0, 1.0, fi) ** 1.2
stereo[:, -fo:] *= np.linspace(1.0, 0.0, fo) ** 1.4

# 16-bit PCM stereo
pcm = np.clip(stereo.T, -1.0, 1.0)
pcm = np.round(pcm * 32767.0).astype(np.int16)
with wave.open(str(OUT), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())

rms = float(np.sqrt(np.mean(stereo ** 2)))
print(f"wrote {OUT} ({OUT.stat().st_size} bytes) peak={peak:.3f} rms={rms:.3f}")
