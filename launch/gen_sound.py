import math, random, struct, wave

sr = 48000
dur = 20.0
n = int(sr * dur)
buf = [0.0] * n
random.seed(509)

def add(i, v):
    if 0 <= i < n:
        buf[i] += v

def kick(t0, amp=0.9, length=0.38):
    start = int(t0 * sr)
    ln = int(length * sr)
    end = min(n, start + ln)
    for k in range(max(0, end - start)):
        t = k / sr
        env = math.exp(-t * 14.0)
        freq = 46.0 + 90.0 * math.exp(-t * 28.0)
        ph = 2 * math.pi * freq * t
        add(start + k, amp * env * math.sin(ph))

def hat(t0, amp=0.2, length=0.05):
    start = int(t0 * sr)
    ln = int(length * sr)
    end = min(n, start + ln)
    for k in range(max(0, end - start)):
        t = k / sr
        env = math.exp(-t * 75.0)
        add(start + k, amp * env * (random.random() * 2 - 1))

def click(t0, amp=0.35, freq=1800.0, length=0.08):
    start = int(t0 * sr)
    ln = int(length * sr)
    end = min(n, start + ln)
    for k in range(max(0, end - start)):
        t = k / sr
        env = math.exp(-t * 50.0)
        add(start + k, amp * env * math.sin(2 * math.pi * freq * t))

def woosh(t0, length=0.7, amp=0.28):
    start = int(t0 * sr)
    ln = int(length * sr)
    prev = 0.0
    for k in range(ln):
        t = k / ln
        noise = random.random() * 2 - 1
        cutoff = 0.02 + 0.25 * t
        prev = prev + cutoff * (noise - prev)
        env = math.sin(math.pi * min(1.0, t * 1.15)) ** 2
        add(start + k, amp * env * prev)

def tone(t0, dur_s, freq, amp=0.18, decay=0.8, harmonics=(1.0, 0.45, 0.25)):
    start = int(t0 * sr)
    ln = int(dur_s * sr)
    for k in range(ln):
        i = start + k
        if i >= n:
            break
        t = k / sr
        env = math.exp(-t * decay)
        s = 0.0
        for h, w in enumerate(harmonics, 1):
            s += w * math.sin(2 * math.pi * freq * h * t)
        add(i, amp * env * s)

beat = 0.5
notes = [55.0, 55.0, 65.41, 55.0, 73.42, 55.0, 82.41, 65.41]
# 20s = 40 beats; light pulse in intro, full groove in infographic body, resolve at outro
for b in range(39):
    t0 = b * beat
    scene = int(t0 // 4.0)  # 0..4
    if scene == 0:
        if b % 2 == 0:
            kick(t0, 0.45 if b == 0 else 0.3)
        hat(t0 + beat / 2, 0.07)
        if b < 7:
            tone(t0, 0.45, notes[b % len(notes)], 0.07, 3.2, (1.0, 0.25))
    elif scene in (1, 2, 3):
        kick(t0, 0.82 if b % 2 == 0 else 0.62)
        if b % 2 == 1:
            click(t0 + beat / 2, 0.2, 2300, 0.06)
        hat(t0 + beat / 2, 0.14)
        tone(t0, 0.46, notes[b % len(notes)], 0.15, 2.9, (1.0, 0.35, 0.2))
    else:
        if b % 2 == 0:
            kick(t0, 0.55 if b < 37 else 0.4)
        tone(t0, 0.46, notes[b % len(notes)], 0.12, 2.4, (1.0, 0.35, 0.2))

for t in (3.8, 7.8, 11.8, 15.8):
    woosh(t, 0.45, 0.25)
for t in (4.0, 8.0, 12.0, 16.0):
    click(t, 0.35, 900, 0.25)
    for d, a in ((0.0, 0.2), (0.07, 0.12), (0.14, 0.08)):
        click(t + d, a, 2600, 0.12)

# final resolve
tone(16.0, 3.4, 110.0, 0.22, 0.9, (1.0, 0.5, 0.3, 0.15))
tone(16.0, 3.4, 164.81, 0.13, 0.9, (1.0, 0.4, 0.2))
tone(16.0, 3.4, 220.0, 0.10, 0.9, (1.0, 0.3))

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
