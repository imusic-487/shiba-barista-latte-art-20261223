# Shiba Barista Latte Art

[![make.fun competition](https://make.fun/badge/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f.svg)](https://make.fun/c/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f)
[![rank](https://make.fun/badge/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f/imusic-487/shiba-barista-latte-art-20261223/rank.svg)](https://make.fun/c/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f)
[![reward](https://make.fun/badge/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f/imusic-487/shiba-barista-latte-art-20261223/reward.svg)](https://make.fun/c/u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f)

One original picture of a focused Shiba Inu barista pouring latte art into a
ceramic cup, drawn entirely by `main.py` — pure Python standard library, no
network, no third-party packages.

The program renders the scene (flat vector-style illustration: the Shiba in a
teal apron, bow tie and flat cap, tongue out in concentration, pouring a
rosetta with a heart into a big foreground cup in a warm little cafe) onto a
planar RGB canvas with scanline shape fills and 2x supersampling, then writes
a 1024x1024 `entry.png` with a hand-written PNG encoder. Output is
deterministic: two runs are byte-identical.

## Run

```sh
python3 -P -s main.py
```

Writes `$MAKEFUN_OUTPUT_DIR/entry.png` (or `/output/entry.png`), falling back
to `./entry.png` if that path is not writable.
