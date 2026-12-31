import json
from pathlib import Path

FPS = 60
DUR = 540  # 9s

def k(at, value, ease="smooth"):
    return {"at": at, "value": value, "ease": ease}

def fade(dur, fin=10, fout=10):
    keys = [k(0, 0), k(fin, 1, "smooth")]
    if dur > fin + fout:
        keys.append(k(dur - fout, 1, "hold"))
    keys.append(k(dur, 0, "smooth"))
    return keys

def rise(dur, fin=14, fout=10, dy=26):
    # opacity + upward slide
    return {
        "opacity": fade(dur, fin, fout),
        "ty": [k(0, dy), k(fin, 0, "smooth")],
    }

def text(name, txt, size, color, font="fonts/anton.ttf", align="left", **kw):
    d = {"type": "text", "text": txt, "size": size, "color": color,
         "font": font, "align": align}
    d.update(kw)
    return d

media = {
    "bg": {"type": "gradient", "from": "#0A0204", "to": "#180507", "angle": 68},
    "veil": {"type": "gradient", "from": "#00000000", "to": "#080102CC", "angle": 90},
    "pool": {"type": "solid", "color": "#5C0A0C", "radius": 140},
    "card": {"type": "solid", "color": "#130708", "radius": 28},
    "pill": {"type": "solid", "color": "#FF3B30", "radius": 999},
    "rule": {"type": "gradient", "from": "#FF3B30", "to": "#FFB86B", "angle": 0},
    "grade": {"type": "adjustment"},
    "embers": {
        "type": "particles", "seed": 509, "rate": 46, "life_ms": 1800,
        "life_random": 0.45, "burst": [{"at": 0, "value": 120}, {"at": 300, "value": 90}, {"at": 450, "value": 160}],
        "angle": -90, "spread": 120, "speed": 200, "speed_random": 0.8,
        "gravity": [0, 90], "drag": 0.35, "size": [2, 5, 1],
        "color": "#FFE7A8", "mid_color": "#FF7A45", "end_color": "#B01E2480",
        "color_at": 0.35, "fade": [0.5, 1, 0], "fade_at": 0.1,
        "streak_ms": 10, "blend": "add", "shape": "box", "origin": [0.5, 0.86], "extent": [1000, 90],
        "emitter_velocity": [0, -40],
    },
    "music": "soundtrack.wav",
}

# scene 1
media["s1_kicker"] = text("s1_kicker", "CLEAN-ROOM  ·  MIT  ·  BLOOD 0.0.26", 26, "#D8C5BC", font="fonts/openmono-brand-700.ttf", tracking_em=0.06)
media["s1_zsh"] = text("s1_zsh", "zsh", 370, "#F6F0E8", tracking_em=-0.03)
media["s1_blood"] = text("s1_blood", "blood.", 224, "#FF3D33", tracking_em=-0.02)
media["s1_tag"] = text("s1_tag", "A SHELL, COMPILED IN BLOOD.", 40, "#EADDD5", font="fonts/openmono-brand-700.ttf", tracking_em=0.02)
media["s1_hint"] = text("s1_hint", "github.com/hakergeniusz/zsh-blood", 28, "#C9A8A0", font="fonts/ibm-plex-mono-400.ttf", tracking_em=0.01)

# scene 2
media["s2_parity"] = text("s2_parity", "PARITY", 250, "#F6F0E8", tracking_em=-0.03)
media["s2_measured"] = text("s2_measured", "MEASURED.", 190, "#FF3D33", tracking_em=-0.02)
media["s2_body"] = text("s2_body", "509 / 509   extracted ztst cases\n137 / 137   differential corpus\n312 / 312   Blood tests passing", 34, "#EADDD5", font="fonts/ibm-plex-mono-400.ttf", line_height=52)
media["s2_big"] = text("s2_big", "509", 340, "#FFB86B", tracking_em=-0.04)
media["s2_biglabel"] = text("s2_biglabel", "CASES. ZERO FAILURES.", 32, "#F6F0E8", font="fonts/openmono-brand-700.ttf", align="center", tracking_em=0.08)
media["s2_pilltext"] = text("s2_pilltext", "PARITY, NOT VIBES", 26, "#180304", font="fonts/openmono-brand-700.ttf", align="center", tracking_em=0.08)

# scene 3
media["s3_real"] = text("s3_real", "REAL SHELL.", 240, "#F6F0E8", tracking_em=-0.03)
media["s3_blood"] = text("s3_blood", "BLOOD ENGINE.", 196, "#FF3D33", tracking_em=-0.02)
media["s3_feat"] = text("s3_feat", "›  quoting · redirects · heredocs · multios\n›  parameters · arrays · arithmetic · glob\n›  pipelines · functions · builtins · traps", 36, "#EADDD5", font="fonts/ibm-plex-mono-400.ttf", line_height=58)
media["s3_tag"] = text("s3_tag", "ZSH 5.9.3 SEMANTICS  /  CLEAN-ROOM IMPLEMENTATION", 26, "#C9A8A0", font="fonts/openmono-brand-700.ttf", tracking_em=0.04)

# scene 4
media["s4_logo"] = text("s4_logo", "zsh-blood", 236, "#F6F0E8", align="center", tracking_em=-0.03)
media["s4_url"] = text("s4_url", "github.com/hakergeniusz/zsh-blood", 46, "#FF4A3D", font="fonts/openmono-brand-700.ttf", align="center", tracking_em=0.01)
media["s4_foot"] = text("s4_foot", "MIT  ·  BLOOD 0.0.26  ·  NON-INTERACTIVE CORE", 26, "#C9A8A0", font="fonts/ibm-plex-mono-400.ttf", align="center", tracking_em=0.03)

clips = []
def clip(id, src, track, at, dur, rect=None, **kw):
    c = {"id": id, "src": src, "track": track, "at": at, "in": 0, "duration": dur}
    if rect is not None:
        c["rect"] = [v - (v % 2) for v in rect]
    c.update(kw)
    clips.append(c)

# persistent
clip("bg", "bg", 0, 0, DUR, [0, 0, 1920, 1080])
clip("pool", "pool", 1, 0, DUR, [1120, 120, 720, 780], opacity=0.5,
     transform={"opacity": [k(0, 0.28), k(120, 0.56), k(300, 0.38), k(450, 0.62), k(540, 0.4)],
                "scale_x": [k(0, 1), k(270, 1.12), k(540, 1.04)],
                "scale_y": [k(0, 1), k(270, 1.12), k(540, 1.04)]},
     effects=[{"type": "blur", "radius": 110}])
clip("veil", "veil", 2, 0, DUR, [0, 0, 1920, 1080], opacity=0.55)
clip("embers", "embers", 3, 0, DUR, [0, 0, 1920, 1080])
clip("grain", "grade", 4, 0, DUR, None,
     effects=[{"type": "film_grain", "amount": 0.35, "size": 1.15, "seed": 509}])
clip("music", "music", 90, 0, DUR, audio=True)

# scene 1 (0..150)
s1 = 150
clip("s1_kicker", "s1_kicker", 10, 0, s1, [120, 92, 1100, 46],
     transform={"opacity": fade(s1, 14, 12), "tx": [k(0, -18), k(18, 0, "smooth")]})
clip("s1_zsh", "s1_zsh", 11, 0, s1, [112, 205, 900, 420],
     transform={"scale_x": [k(0, 1.14), k(26, 1.0, "smooth")],
                "scale_y": [k(0, 1.14), k(26, 1.0, "smooth")],
                "opacity": fade(s1, 8, 10)},
     effects=[{"type": "glow", "tint": [1, 0.22, 0.12, 0.55], "threshold": 0.2, "knee": 0.15, "radius": 28, "intensity": 0.55}])
clip("s1_blood", "s1_blood", 12, 0, s1, [116, 598, 860, 300],
     transform={"opacity": fade(s1, 14, 10), "tx": [k(0, -90), k(24, 0, "smooth")]},
     effects=[{"type": "glow", "tint": [1, 0.16, 0.08, 0.8], "threshold": 0.18, "knee": 0.12, "radius": 36, "intensity": 0.9}])
clip("s1_tag", "s1_tag", 13, 0, s1, [120, 892, 1320, 58],
     transform={"opacity": fade(s1, 22, 10), "ty": [k(0, 18), k(22, 0, "smooth")]})
clip("s1_hint", "s1_hint", 14, 0, s1, [122, 968, 900, 40],
     transform={"opacity": [k(0, 0), k(34, 1), k(128, 1), k(150, 0)]})

# scene 2 (150..300)
s2at, s2 = 150, 150
clip("card", "card", 20, s2at, s2, [1130, 196, 690, 600], opacity=0.86,
     transform={"opacity": [k(0, 0), k(14, 0.86), k(136, 0.86), k(150, 0)],
                "tx": [k(0, 70), k(22, 0, "smooth")],
                "scale_x": [k(0, 0.96), k(22, 1.0, "smooth")],
                "scale_y": [k(0, 0.96), k(22, 1.0, "smooth")]})
clip("s2_parity", "s2_parity", 10, s2at, s2, [104, 220, 920, 310],
     transform={"opacity": fade(s2, 10, 10), "tx": [k(0, -90), k(18, 0, "smooth")]})
clip("s2_measured", "s2_measured", 11, s2at, s2, [108, 486, 980, 250],
     transform={"opacity": fade(s2, 16, 10), "tx": [k(0, -60), k(24, 0, "smooth")]},
     effects=[{"type": "glow", "tint": [1, 0.2, 0.1, 0.65], "threshold": 0.18, "knee": 0.14, "radius": 26, "intensity": 0.55}])
clip("s2_body", "s2_body", 12, s2at, s2, [112, 768, 960, 190],
     transform={"opacity": [k(0, 0), k(26, 1), k(132, 1), k(150, 0)], "ty": [k(0, 20), k(26, 0, "smooth")]})
clip("s2_big", "s2_big", 21, s2at, s2, [1176, 218, 590, 380],
     transform={"opacity": [k(0, 0), k(18, 1), k(134, 1), k(150, 0)],
                "scale_x": [k(6, 0.82), k(30, 1.0, "smooth")],
                "scale_y": [k(6, 0.82), k(30, 1.0, "smooth")]},
     effects=[{"type": "glow", "tint": [1, 0.45, 0.18, 0.6], "threshold": 0.2, "knee": 0.15, "radius": 34, "intensity": 0.6}])
clip("s2_biglabel", "s2_biglabel", 22, s2at, s2, [1140, 610, 660, 50],
     transform={"opacity": [k(0, 0), k(28, 1), k(134, 1), k(150, 0)]})
clip("s2_pill", "pill", 23, s2at, s2, [1180, 694, 470, 58], opacity=0.94,
     transform={"opacity": [k(0, 0), k(34, 0.94), k(134, 0.94), k(150, 0)], "scale_x": [k(20, 0.6), k(38, 1.0, "smooth")], "scale_y": [k(20, 0.6), k(38, 1.0, "smooth")]})
clip("s2_pilltext", "s2_pilltext", 24, s2at, s2, [1180, 706, 470, 38],
     transform={"opacity": [k(0, 0), k(38, 1), k(134, 1), k(150, 0)]})

# scene 3 (300..450)
s3at, s3 = 300, 150
clip("s3_real", "s3_real", 10, s3at, s3, [104, 200, 1430, 290],
     transform={"opacity": fade(s3, 10, 10), "tx": [k(0, -80), k(18, 0, "smooth")]})
clip("s3_blood", "s3_blood", 11, s3at, s3, [108, 462, 1430, 245],
     transform={"opacity": fade(s3, 16, 10), "tx": [k(0, -50), k(24, 0, "smooth")]},
     effects=[{"type": "glow", "tint": [1, 0.2, 0.1, 0.7], "threshold": 0.18, "knee": 0.14, "radius": 30, "intensity": 0.7}])
clip("s3_feat", "s3_feat", 12, s3at, s3, [116, 756, 1320, 200],
     transform={"opacity": [k(0, 0), k(28, 1), k(132, 1), k(150, 0)], "ty": [k(0, 22), k(28, 0, "smooth")]})
clip("s3_rule", "rule", 13, s3at, s3, [116, 704, 700, 8],
     transform={"opacity": [k(0, 0), k(22, 1), k(132, 1), k(150, 0)], "scale_x": [k(0, 0.05), k(32, 1.0, "smooth")]},
     effects=[{"type": "glow", "tint": [1, 0.35, 0.2, 0.9], "threshold": 0.25, "knee": 0.2, "radius": 22, "intensity": 1.2}])
clip("s3_tag", "s3_tag", 14, s3at, s3, [116, 982, 1200, 42],
     transform={"opacity": [k(0, 0), k(40, 1), k(132, 1), k(150, 0)]})

# scene 4 (450..540)
s4at, s4 = 450, 90
clip("s4_logo", "s4_logo", 10, s4at, s4, [86, 292, 1750, 320],
     transform={"opacity": [k(0, 0), k(12, 1), k(78, 1), k(90, 0)],
                "scale_x": [k(0, 1.12), k(18, 1.0, "smooth")],
                "scale_y": [k(0, 1.12), k(18, 1.0, "smooth")]},
     effects=[{"type": "glow", "tint": [1, 0.22, 0.12, 0.65], "threshold": 0.18, "knee": 0.14, "radius": 34, "intensity": 0.7}])
clip("s4_rule", "rule", 11, s4at, s4, [620, 644, 680, 8],
     transform={"opacity": [k(0, 0), k(16, 1), k(78, 1), k(90, 0)], "scale_x": [k(8, 0.1), k(34, 1.0, "smooth")]},
     effects=[{"type": "glow", "tint": [1, 0.35, 0.2, 0.9], "threshold": 0.25, "knee": 0.2, "radius": 22, "intensity": 1.1}])
clip("s4_url", "s4_url", 12, s4at, s4, [140, 696, 1640, 66],
     transform={"opacity": [k(0, 0), k(26, 1), k(78, 1), k(90, 0)]})
clip("s4_foot", "s4_foot", 13, s4at, s4, [160, 894, 1600, 44],
     transform={"opacity": [k(0, 0), k(38, 1), k(78, 1), k(90, 0)]})

project = {
    "version": 1,
    "rate": str(FPS),
    "size": [1920, 1080],
    "shutter_deg": 180,
    "shutter_samples": 4,
    "markers": {"intro": 0, "parity": 150, "engine": 300, "outro": 450},
    "media": media,
    "clips": clips,
}
Path("/tmp/ai-agent/zsh-launch/launch.json").write_text(json.dumps(project, indent=2) + "\n")
print("wrote launch.json", len(clips), "clips")
