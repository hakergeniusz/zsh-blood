# zsh-blood launch video

`zsh-blood-launch.mp4` is a 20-second 1920x1080 60 fps H.264 + AAC launch film
rendered with [Bloodshot](https://github.com/anomalyco/bloodshot)
(0.0.0-dev-729; stable 0.1.1 does not route the internal project renderer).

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

- `launch.json` - Bloodshot project: five scenes with kinetic typography,
  data cards, a test-tile mosaic, terminal code, and the synthesized
  soundtrack in `soundtrack.wav`.
- `make_project.py` - regenerates `launch.json`.
- `gen_sound.py` - synthesizes `soundtrack.wav` (requires Python 3 + numpy).
- `fonts/` - Anton, OpenMono Brand, IBM Plex Mono, Noto Serif; all under the
  SIL Open Font License 1.1 (see `fonts/OFL-AND-NOTICES.md` and
  `fonts/OFL-NotoSerif.txt`).

Render with a Bloodshot CLI that supports project render:

```sh
bloodshot project render launch.json \
  --codec h264 --quality 14 --keyframes 60 --replace \
  -o zsh-blood-launch.mp4
```

Still frames can be checked with:

```sh
bloodshot project still launch.json --at f60 -o still_60.png --replace
```
