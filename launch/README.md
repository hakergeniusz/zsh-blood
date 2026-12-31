# zsh-blood launch video

`zsh-blood-launch.mp4` is a 9-second 1920x1080 60 fps H.264 + AAC launch film
rendered entirely with [Bloodshot](https://github.com/anomalyco/bloodshot)
(0.0.0-dev-729 on this machine; Bloodshot 0.1.1 stable does not yet route the
internal project renderer).

- `launch.json` - Bloodshot project: kinetic type, glow, particles, film grain,
  and the synthesized soundtrack in `soundtrack.wav`.
- `make_project.py` - regenerates `launch.json`.
- `gen_sound.py` - synthesizes `soundtrack.wav` (stdlib only).
- `fonts/` - Anton, OpenMono Brand, IBM Plex Mono under the SIL Open Font
  License 1.1 (see `fonts/OFL-AND-NOTICES.md`).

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
