import json
from pathlib import Path

FPS = 60
SCENE = 240
DUR = SCENE * 5  # 20s

PAPER = "#F2E8DC"
PAPER2 = "#EADFD2"
CRIMSON = "#C4122D"
DEEPRED = "#8E0D20"
INK = "#1A0B0E"
CREAM = "#FFF6EA"
MUTED = "#7C5A54"

SERIF = "fonts/NotoSerif-Bold.ttf"
SERIF_R = "fonts/NotoSerif-Regular.ttf"
MONO = "fonts/openmono-brand-700.ttf"
MONO_R = "fonts/ibm-plex-mono-400.ttf"


def k(at, value, ease="smooth"):
    return {"at": at, "value": value, "ease": ease}


def fade(dur, fin=8, fout=8):
    keys = [k(0, 0), k(fin, 1, "smooth")]
    if dur > fin + fout:
        keys.append(k(dur - fout, 1, "hold"))
    keys.append(k(dur, 0, "smooth"))
    return keys


def text(name, txt, size, color, font=SERIF, align="left", **kw):
    d = {"type": "text", "text": txt, "size": size, "color": color,
         "font": font, "align": align}
    d.update(kw)
    return d


media = {
    "paper": {"type": "solid", "color": PAPER},
    "paper2": {"type": "solid", "color": PAPER2},
    "crimson": {"type": "solid", "color": CRIMSON},
    "deepred": {"type": "solid", "color": DEEPRED},
    "ink": {"type": "solid", "color": INK},
    "cream": {"type": "solid", "color": CREAM},
    "panel_ink": {"type": "solid", "color": INK, "radius": 28},
    "panel_deep": {"type": "solid", "color": DEEPRED, "radius": 30},
    "panel_paper": {"type": "solid", "color": PAPER2, "radius": 24},
    "rule": {"type": "solid", "color": CRIMSON},
    "rule_cream": {"type": "solid", "color": CREAM},
    "rule_ink": {"type": "solid", "color": INK},
    "grade": {"type": "adjustment"},
    "music": "soundtrack.wav",
}

# Scene 1 - title / editorial cover
media["s1_kicker"] = text("s1_kicker", "ZSH-BLOOD  /  0.1.0  /  MIT", 28, INK, font=MONO, tracking_em=0.08)
media["s1_zsh"] = text("s1_zsh", "zsh", 310, CRIMSON, font=SERIF, tracking_em=-0.04)
media["s1_blood"] = text("s1_blood", "blood.", 310, INK, font=SERIF, tracking_em=-0.04)
media["s1_sub"] = text("s1_sub", "THE SHELL, WRITTEN IN BLOOD.", 40, INK, font=MONO, tracking_em=0.02)
media["s1_small"] = text("s1_small", "ZSH 5.9.3  ·  INTERACTIVE REPL  ·  COMPLETION  ·  JOB CONTROL  ·  MODULES", 24, MUTED, font=MONO_R, tracking_em=0.03)
media["s1_code"] = text("s1_code", "$ zsh-blood\nzsh-blood% print -r -- hi\nhi\nzsh-blood% jobs\n[1]  + running  sleep 9\n\n+ 523 / 523  blood tests\n+ 209 / 209  ztst", 32, CREAM, font=MONO_R, line_height=58)
media["s1_code_head"] = text("s1_code_head", "TERMINAL", 24, CRIMSON, font=MONO, tracking_em=0.12)

# Scene 2 - red proof card
media["s2_big"] = text("s2_big", "622/667", 360, CREAM, font=SERIF, tracking_em=-0.05)
media["s2_lab"] = text("s2_lab", "STAGE-3 EXTRACTED ZTST PASSING", 44, CREAM, font=MONO, tracking_em=0.07)
media["s2_zero"] = text("s2_zero", "45 OF 667 REMAINING.", 128, "#6A0614", font=SERIF, tracking_em=-0.03)
media["s2_a03"] = text("s2_a03", "DIFFERENTIAL\n137 / 137", 30, CREAM, font=MONO_R, line_height=44)
media["s2_a04"] = text("s2_a04", "MANDATORY ZTST\n209 / 209", 30, CREAM, font=MONO_R, line_height=44)
media["s2_a06"] = text("s2_a06", "STAGE 4 ZTST\n166 / 166", 30, CREAM, font=MONO_R, line_height=44)
media["s2_a07"] = text("s2_a07", "STAGE 5 ZTST\n23 / 23", 30, CREAM, font=MONO_R, line_height=44)

# Scene 3 - cream data spread
media["s3_big1"] = text("s3_big1", "523/523", 250, CRIMSON, font=SERIF, tracking_em=-0.05)
media["s3_lab1"] = text("s3_lab1", "BLOOD TESTS PASSING", 38, INK, font=MONO, tracking_em=0.07)
media["s3_big2"] = text("s3_big2", "137/137", 250, CRIMSON, font=SERIF, tracking_em=-0.05)
media["s3_lab2"] = text("s3_lab2", "DIFFERENTIAL CORPUS", 38, INK, font=MONO, tracking_em=0.07)
media["s3_big3"] = text("s3_big3", "300/300", 230, CREAM, font=SERIF, tracking_em=-0.05)
media["s3_lab3"] = text("s3_lab3", "NEXT-STAGE ZTST", 36, CREAM, font=MONO, tracking_em=0.08)
media["s3_families"] = text("s3_families", "B03  ·  C01  ·  C02\nC04  ·  D08  ·  D09", 34, CREAM, font=MONO_R, line_height=52)
media["s3_note"] = text("s3_note", "STAGE 7 314/314 ORACLE  ·  PARITY PENDING  ·  STAGE 6 92/278", 23, MUTED, font=MONO_R, tracking_em=0.04)

# Scene 4 - dark code slide
media["s4_shell"] = text("s4_shell", "SHELL", 270, CRIMSON, font=SERIF, tracking_em=-0.04)
media["s4_in_blood"] = text("s4_in_blood", "IN BLOOD.", 196, CREAM, font=SERIF, tracking_em=-0.04)
media["s4_code"] = text("s4_code", "zsh-blood% compinit\nzsh-blood% ls <TAB>\ncompletions.zsh  core/  exec/\nzsh-blood% sleep 30 &\n[1] 48213\nzsh-blood% jobs\n[1]  + running  sleep 30\n> quoting     redirects\n> heredocs    multios\n> arrays      arithmetic\n> glob        traps\n> pipelines   job control\n> modules     completion", 28, CREAM, font=MONO_R, line_height=44)
media["s4_bar"] = text("s4_bar", "ZSH 5.9.3 SEMANTICS  /  COMPILED NATIVE  /  OPEN SOURCE", 24, "#D8B6B0", font=MONO, tracking_em=0.06)

# Scene 5 - red end card with echo
media["s5_echo1"] = text("s5_echo1", "ZSH-BLOOD", 300, "#7C0A1A", font=SERIF, align="center", tracking_em=-0.05)
media["s5_logo"] = text("s5_logo", "ZSH-BLOOD", 300, CREAM, font=SERIF, align="center", tracking_em=-0.05)
media["s5_url"] = text("s5_url", "github.com/hakergeniusz/zsh-blood", 50, CREAM, font=MONO, align="center", tracking_em=0.01)
media["s5_foot"] = text("s5_foot", "MIT  ·  OPEN SOURCE  ·  WRITTEN IN BLOOD", 28, CREAM, font=MONO_R, align="center", tracking_em=0.05)

clips = []


def clip(id, src, track, at, dur, rect=None, **kw):
    c = {"id": id, "src": src, "track": track, "at": at, "in": 0, "duration": dur}
    if rect is not None:
        c["rect"] = [v - (v % 2) for v in rect]
    c.update(kw)
    clips.append(c)

# texture overlay across the whole film
clip("grain", "grade", 80, 0, DUR, None,
     effects=[{"type": "film_grain", "amount": 0.12, "size": 1.0, "seed": 509}])
clip("music", "music", 90, 0, DUR, audio=True)

# Scene 1: paper cover
a, d = 0, SCENE
clip("s1_bg", "paper", 0, a, d, [0, 0, 1920, 1080])
clip("s1_toprule", "rule", 1, a, d, [96, 78, 1728, 4],
     transform={"scale_x": [k(0, 0.02), k(24, 1.0, "smooth")]})
clip("s1_kicker", "s1_kicker", 10, a, d, [96, 102, 1100, 44],
     transform={"opacity": fade(d, 12, 6), "tx": [k(0, -24), k(18, 0, "smooth")]})
clip("s1_zsh", "s1_zsh", 11, a, d, [88, 175, 980, 350],
     transform={"opacity": fade(d, 8, 6), "tx": [k(0, -60), k(20, 0, "smooth")]})
clip("s1_blood", "s1_blood", 12, a, d, [88, 510, 1040, 350],
     transform={"opacity": fade(d, 12, 6), "tx": [k(0, -40), k(24, 0, "smooth")]})
clip("s1_sub", "s1_sub", 13, a, d, [96, 874, 1300, 62],
     transform={"opacity": [k(0, 0), k(26, 1), k(230, 1), k(240, 0)]})
clip("s1_small", "s1_small", 14, a, d, [96, 968, 1300, 38],
     transform={"opacity": [k(0, 0), k(38, 1), k(230, 1), k(240, 0)]})
clip("s1_panel", "panel_ink", 20, a, d, [1190, 170, 630, 700],
     transform={"opacity": [k(0, 0), k(14, 1), k(230, 1), k(240, 0)],
                "ty": [k(0, 40), k(24, 0, "smooth")]})
clip("s1_code_head", "s1_code_head", 21, a, d, [1230, 214, 400, 34],
     transform={"opacity": [k(0, 0), k(24, 1), k(230, 1), k(240, 0)]})
clip("s1_code", "s1_code", 22, a, d, [1230, 282, 560, 520],
     transform={"opacity": [k(0, 0), k(30, 1), k(230, 1), k(240, 0)]})
clip("s1_accent", "crimson", 23, a, d, [1190, 806, 630, 10],
     transform={"opacity": [k(0, 0), k(20, 1), k(230, 1), k(240, 0)]})

# Scene 2: crimson proof card
a, d = SCENE, SCENE
clip("s2_bg", "crimson", 0, a, d, [0, 0, 1920, 1080])
clip("s2_big", "s2_big", 10, a, d, [88, 132, 1744, 420],
     transform={"opacity": fade(d, 8, 6), "ty": [k(0, 34), k(18, 0, "smooth")]})
clip("s2_lab", "s2_lab", 11, a, d, [96, 588, 1300, 64],
     transform={"opacity": [k(0, 0), k(22, 1), k(230, 1), k(240, 0)]})
clip("s2_line", "rule_cream", 12, a, d, [96, 690, 1728, 3], opacity=0.55,
     transform={"scale_x": [k(0, 0.02), k(32, 1.0, "smooth")]})
clip("s2_a03", "s2_a03", 13, a, d, [96, 738, 360, 110],
     transform={"opacity": [k(0, 0), k(32, 1), k(230, 1), k(240, 0)], "ty": [k(0, 20), k(34, 0, "smooth")]})
clip("s2_a04", "s2_a04", 14, a, d, [520, 738, 360, 110],
     transform={"opacity": [k(0, 0), k(38, 1), k(230, 1), k(240, 0)], "ty": [k(0, 20), k(40, 0, "smooth")]})
clip("s2_a06", "s2_a06", 15, a, d, [960, 738, 360, 110],
     transform={"opacity": [k(0, 0), k(44, 1), k(230, 1), k(240, 0)], "ty": [k(0, 20), k(46, 0, "smooth")]})
clip("s2_a07", "s2_a07", 16, a, d, [1400, 738, 360, 110],
     transform={"opacity": [k(0, 0), k(50, 1), k(230, 1), k(240, 0)], "ty": [k(0, 20), k(52, 0, "smooth")]})
clip("s2_zero", "s2_zero", 17, a, d, [96, 886, 1600, 140],
     transform={"opacity": [k(0, 0), k(58, 1), k(230, 1), k(240, 0)], "tx": [k(0, -30), k(74, 0, "smooth")]})

# Scene 3: cream data spread
a, d = SCENE * 2, SCENE
clip("s3_bg", "paper", 0, a, d, [0, 0, 1920, 1080])
clip("s3_big1", "s3_big1", 10, a, d, [86, 120, 940, 320],
     transform={"opacity": fade(d, 8, 6), "tx": [k(0, -40), k(18, 0, "smooth")]})
clip("s3_lab1", "s3_lab1", 11, a, d, [96, 438, 900, 54],
     transform={"opacity": [k(0, 0), k(24, 1), k(230, 1), k(240, 0)]})
clip("s3_big2", "s3_big2", 12, a, d, [86, 556, 940, 320],
     transform={"opacity": [k(0, 0), k(32, 1), k(230, 1), k(240, 0)], "tx": [k(0, -40), k(42, 0, "smooth")]})
clip("s3_lab2", "s3_lab2", 13, a, d, [96, 872, 900, 54],
     transform={"opacity": [k(0, 0), k(46, 1), k(230, 1), k(240, 0)]})
clip("s3_panel", "panel_deep", 20, a, d, [1000, 110, 830, 850],
     transform={"opacity": [k(0, 0), k(14, 1), k(230, 1), k(240, 0)],
                "tx": [k(0, 70), k(26, 0, "smooth")]})
clip("s3_big3", "s3_big3", 21, a, d, [1028, 160, 780, 320],
     transform={"opacity": [k(0, 0), k(26, 1), k(230, 1), k(240, 0)]})
clip("s3_lab3", "s3_lab3", 22, a, d, [1030, 496, 760, 54],
     transform={"opacity": [k(0, 0), k(34, 1), k(230, 1), k(240, 0)]})
# test-tile grid, echoing the dashboard mosaic of the reference film
tiles = []
for r in range(5):
    for c in range(8):
        tiles.append((r, c))
for (r, c) in tiles:
    clip(f"tile_{r}_{c}", "cream" if (r + c) % 5 != 0 else "crimson", 30 + r * 8 + c, a, d,
         [1040 + c * 90, 610 + r * 30, 72, 18],
         transform={"opacity": [k(0, 0), k(46 + r * 4 + c * 2, 0.85), k(230, 0.85), k(240, 0)]})
clip("s3_families", "s3_families", 70, a, d, [1040, 774, 760, 124],
     transform={"opacity": [k(0, 0), k(70, 1), k(230, 1), k(240, 0)]})
clip("s3_note", "s3_note", 71, a, d, [96, 1004, 900, 38],
     transform={"opacity": [k(0, 0), k(58, 1), k(230, 1), k(240, 0)]})

# Scene 4: dark code slide
a, d = SCENE * 3, SCENE
clip("s4_bg", "ink", 0, a, d, [0, 0, 1920, 1080])
clip("s4_toprule", "rule", 1, a, d, [96, 78, 1728, 4],
     transform={"scale_x": [k(0, 0.02), k(26, 1.0, "smooth")]})
clip("s4_shell", "s4_shell", 10, a, d, [84, 124, 1080, 330],
     transform={"opacity": fade(d, 8, 6), "tx": [k(0, -70), k(18, 0, "smooth")]})
clip("s4_in_blood", "s4_in_blood", 11, a, d, [84, 448, 1080, 300],
     transform={"opacity": [k(0, 0), k(18, 1), k(230, 1), k(240, 0)],
                "tx": [k(0, -40), k(32, 0, "smooth")]})
clip("s4_code_panel", "panel_paper", 20, a, d, [1130, 160, 690, 700], opacity=0.07,
     transform={"opacity": [k(0, 0), k(16, 0.07), k(230, 0.07), k(240, 0)]})
clip("s4_code", "s4_code", 21, a, d, [1160, 196, 630, 580],
     transform={"opacity": [k(0, 0), k(34, 1), k(230, 1), k(240, 0)]})
clip("s4_line", "rule", 22, a, d, [96, 828, 1728, 3], opacity=0.55,
     transform={"scale_x": [k(0, 0.02), k(40, 1.0, "smooth")]})
clip("s4_bar", "s4_bar", 23, a, d, [96, 870, 1500, 42],
     transform={"opacity": [k(0, 0), k(48, 1), k(230, 1), k(240, 0)]})

# Scene 5: red end card with echo
a, d = SCENE * 4, SCENE
clip("s5_bg", "crimson", 0, a, d, [0, 0, 1920, 1080])
clip("s5_echo_top", "s5_echo1", 10, a, d, [60, 80, 1800, 330], opacity=0.7,
     transform={"opacity": [k(0, 0), k(18, 0.7), k(230, 0.7), k(240, 0)],
                "tx": [k(0, -60), k(26, 0, "smooth")]})
clip("s5_echo_bot", "s5_echo1", 11, a, d, [60, 650, 1800, 330], opacity=0.55,
     transform={"opacity": [k(0, 0), k(22, 0.55), k(230, 0.55), k(240, 0)],
                "tx": [k(0, 60), k(30, 0, "smooth")]})
clip("s5_logo", "s5_logo", 12, a, d, [40, 300, 1840, 360],
     transform={"opacity": [k(0, 0), k(10, 1), k(230, 1), k(240, 0)],
                "scale_x": [k(0, 1.10), k(18, 1.0, "smooth")],
                "scale_y": [k(0, 1.10), k(18, 1.0, "smooth")]})
clip("s5_rule", "rule_cream", 13, a, d, [560, 716, 800, 3], opacity=0.8,
     transform={"opacity": [k(0, 0), k(28, 0.8), k(230, 0.8), k(240, 0)],
                "scale_x": [k(10, 0.08), k(44, 1.0, "smooth")]})
clip("s5_url", "s5_url", 14, a, d, [120, 764, 1680, 78],
     transform={"opacity": [k(0, 0), k(34, 1), k(230, 1), k(240, 0)]})
clip("s5_foot", "s5_foot", 15, a, d, [160, 916, 1600, 46],
     transform={"opacity": [k(0, 0), k(46, 1), k(230, 1), k(240, 0)]})

project = {
    "version": 1,
    "rate": str(FPS),
    "size": [1920, 1080],
    "shutter_deg": 180,
    "shutter_samples": 4,
    "markers": {"cover": 0, "proof": 240, "corpus": 480, "engine": 720, "outro": 960},
    "media": media,
    "clips": clips,
}
Path(__file__).resolve().parent.joinpath("launch.json").write_text(json.dumps(project, indent=2) + "\n")
print("wrote launch.json", len(clips), "clips")
