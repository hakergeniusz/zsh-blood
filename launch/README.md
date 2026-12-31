# zsh-blood launch video

`zsh-blood-launch.mp4` is a 20-second 1920x1080 60 fps H.264 + AAC launch film
rendered with [Bloodshot](https://github.com/anomalyco/bloodshot) 0.1.2. The
film is an interactive-shell story: REPL and line editing, completion and
compsys, job control, startup files, modules, and the ztst parity gates behind
them.

The look follows the editorial infographic launch style of recent Blood
projects: cream/crimson/ink palette, large serif data cards, monospaced
terminal and test labels, code card, and an echo typography end card.

The soundtrack is a 20-second 120 BPM F# minor electronic/cinematic tech-trailer
soundalike recreation inspired by the reference launch video's background music
(driving dual-layer sub + wide gritty Reese synth bass, syncopated electronic
kick, wide beats 2/4 clap-snare, off-beat open-hat + 16th-hat groove,
sidechained supersaw pads, ping-pong pluck arps, subtle formant vocal-pad
shimmer/chops, risers, F#1 sub-impacts/braams, and decaying reverb resolve;
normalized to -14.0 LUFS integrated and <= -1 dBTP without spoken voiceover).

## Scenes

1. **Cover (0-4s).** `zsh / blood.` title, kicker `ZSH-BLOOD / 0.1.0 / MIT`,
   tagline `THE SHELL, WRITTEN IN BLOOD.`, and the line
   `ZSH 5.9.3 · INTERACTIVE REPL · COMPLETION · JOB CONTROL · MODULES`.
   The ink terminal panel runs an interactive session (`print -r --`, `jobs`)
   over `523 / 523 blood tests` and `209 / 209 ztst`.
2. **Proof card (4-8s).** `622/667` stage-3 extracted ztst, with the four green
   gates beneath it: differential corpus `137/137`, mandatory ztst `209/209`,
   stage-4 ztst `166/166`, stage-5 ztst `23/23`, and the honest remainder
   `45 OF 667 REMAINING.`
3. **Data spread (8-12s).** `523/523` Blood tests and `137/137` differential
   corpus on the left; the deep-red panel carries `300/300` next-stage ztst,
   the test-tile mosaic, the `B03/C01/C02/C04/D08/D09` families, and the note
   `STAGE 7 314/314 ORACLE · PARITY PENDING · STAGE 6 92/278`.
4. **Engine (12-16s).** `SHELL IN BLOOD.` beside a terminal panel that shows
   completion (`compinit`, `ls <TAB>`), background jobs (`sleep 30 &`, `jobs`),
   and the feature list: quoting, redirects, heredocs, multios, arrays,
   arithmetic, glob, traps, pipelines, job control, modules, completion.
5. **Outro (16-20s).** Echo typography `ZSH-BLOOD`, repository URL, and
   `MIT · OPEN SOURCE · WRITTEN IN BLOOD`.

All numbers are the verified main gates recorded in the repository at
`03ad667` (see `README.md` and `docs/parity.md`): 523/523 Blood tests,
137/137 differential corpus, 209/209 mandatory ztst (`A03`/`A04`/`A06`/`A07`),
166/166 stage-4 ztst, 23/23 stage-5 ztst, 300/300 next-stage ztst, 622/667
stage-3 ztst (timeout 5), and stage 6 at 92/278. Stage 7 is shown as
oracle-validated 314/314 with candidate parity still pending, which is the
current honest state.

## Sources

- `launch.json` - Bloodshot project: five scenes with kinetic typography,
  data cards, a test-tile mosaic, terminal code, and the soundtrack in
  `soundtrack.wav`.
- `make_project.py` - regenerates `launch.json` next to itself (the repo copy),
  with no `/tmp` side output. It has no dependencies beyond Python 3.
- `gen_sound.py` - synthesizes `soundtrack.wav` (requires Python 3 + numpy).
- `fonts/` - Anton, OpenMono Brand, IBM Plex Mono, Noto Serif; all under the
  SIL Open Font License 1.1 (see `fonts/OFL-AND-NOTICES.md` and
  `fonts/OFL-NotoSerif.txt`).

## Render

The 0.1.2 release CLI delegates project rendering to a launcher at
`./scripts/bloodshot` (the dev checkout's own launcher). Running the release
binary directly therefore needs that launcher next to the project. From a
scratch copy of this directory:

```sh
mkdir -p scripts
printf '#!/bin/sh\nexec /path/to/bloodshot "$@"\n' > scripts/bloodshot
chmod +x scripts/bloodshot

bloodshot project validate launch.json
taskset -c 0-1 nice -n 19 ionice -c 3 \
  bloodshot project render launch.json \
  --codec h264 --quality 20 --keyframes 60 --no-audio --replace \
  -o video.mp4
```

`taskset -c 0-1` caps the renderer and its ffmpeg child at two cores; without
it the Vulkan renderer uses every core and makes the machine unusable. The
checked-in film was rendered this way (1200 frames at ~1.6 fps, 5.46 MB
picture) and then muxed with the cloned soundtrack:

```sh
ffmpeg -y -i video.mp4 -i soundtrack.wav \
  -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -ar 48000 -ac 2 \
  -movflags +faststart zsh-blood-launch.mp4
```

The mux produces the same AAC packets and decoded PCM as the previous master
(verified with `-f md5` and `-c copy -f adts`), so the cloned soundtrack is
unchanged; integrated loudness stays at -14.0 LUFS. Final file: 20.000 s,
1920x1080, 60 fps, H.264 High, AAC LC 48 kHz stereo, 5.96 MB.

Still frames can be checked with:

```sh
bloodshot project still launch.json --at f60 -o still_60.png --replace
```

Stable 0.1.1 cannot render projects (`_project-render` is missing); use 0.1.2
or a dev build.
