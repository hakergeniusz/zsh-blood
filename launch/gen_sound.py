import math, random, struct, wave

sr = 48000
dur = 9.0
n = int(sr * dur)
buf = [0.0] * n
random.seed(42)

def add(i, v):
    if 0 <= i < n:
        buf[i] += v

def kick(t0, amp=0.9, length=0.38):
    start = int(t0 * sr)
    ln = int(length * sr)
    for k in range(ln):
        t = k / sr
        env = math.exp(-t * 14.0)
        freq = 46.0 + 90.0 * math.exp(-t * 28.0)
        ph = 2 * math.pi * freq * t
        add(start + k, amp * env * math.sin(ph))

def hat(t0, amp=0.22, length=0.05, bright=1.0):
    start = int(t0 * sr)
    ln = int(length * sr)
    for k in range(ln):
        t = k / sr
        env = math.exp(-t * 70.0 / length * 0.05)
        add(start + k, amp * env * (random.random() * 2 - 1) * bright)

def click(t0, amp=0.35, freq=1800.0, length=0.08):
    start = int(t0 * sr)
    ln = int(length * sr)
    for k in range(ln):
        t = k / sr
        env = math.exp(-t * 50.0)
        add(start + k, amp * env * math.sin(2 * math.pi * freq * t))

def woosh(t0, length=0.7, amp=0.28, up=True):
    start = int(t0 * sr)
    ln = int(length * sr)
    prev = 0.0
    for k in range(ln):
        t = k / ln
        noise = random.random() * 2 - 1
        # low-passed noise sweep
        cutoff = 0.02 + 0.25 * (t if up else 1 - t)
        prev = prev + cutoff * (noise - prev)
        env = math.sin(math.pi * min(1.0, t * 1.15)) ** 2
        add(start + k, amp * env * prev)

def tone(t0, dur_s, freq, amp=0.18, decay=0.8, harmonics=(1.0, 0.45, 0.25)):
    start = int(t0 * sr)
    ln = int(dur_s * sr)
    for k in range(ln):
        t = k / sr
        env = math.exp(-t * decay)
        s = 0.0
        for h, w in enumerate(harmonics, 1):
            s += w * math.sin(2 * math.pi * freq * h * t)
        add(start + k, amp * env * s)

# 120 BPM grid: beat = 0.5s
beat = 0.5
# bass drone/pattern in A minor
notes = [55.0, 55.0, 65.41, 55.0, 73.42, 55.0, 82.41, 65.41]
for b in range(18):
    t0 = b * beat
    kick(t0, 0.85 if b % 2 == 0 else 0.7)
    if b % 2 == 1:
        click(t0 + beat / 2, 0.22, 2300, 0.06)
    hat(t0 + beat / 2, 0.16)
    if b < 17:
        tone(t0, 0.46, notes[b % len(notes)], 0.16, 2.8, (1.0, 0.35, 0.2))

# scene transitions and accents
for t in (2.35, 4.85, 7.35):
    woosh(t, 0.55, 0.3, True)
for t in (2.5, 5.0, 7.5):
    click(t, 0.35, 900, 0.25)
    for d, a in ((0.0, 0.2), (0.07, 0.12), (0.14, 0.08)):
        click(t + d, a, 2600, 0.12)

# final resolve / logo
tone(7.5, 1.4, 110.0, 0.22, 1.5, (1.0, 0.5, 0.3, 0.15))
tone(7.5, 1.4, 164.81, 0.13, 1.8, (1.0, 0.4, 0.2))
tone(7.5, 1.4, 220.0, 0.10, 2.0, (1.0, 0.3))

# gentle master fade + normalize
peak = max(1e-9, max(abs(x) for x in buf))
scale = 0.82 / peak
fade_n = int(0.15 * sr)
for k in range(n):
    env = 1.0
    if k < fade_n:
        env = k / fade_n
    elif k > n - fade_n:
        env = max(0.0, (n - k) / fade_n)
    buf[k] *= scale * env

# soft clip slightly
out = []
for x in buf:
    x = max(-0.98, min(0.98, x))
    out.append(int(x * 32767))

with wave.open('/tmp/ai-agent/zsh-launch/soundtrack.wav', 'wb') as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(sr)
    raw = bytearray()
    for v in out:
        raw += struct.pack('<hh', v, v)
    w.writeframes(bytes(raw))
print('wrote soundtrack.wav peak', round(max(abs(x) for x in buf), 3))
