# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

A self-contained Space Invaders clone. The entire game lives in a single file: `index.html` (HTML + CSS + vanilla JS, no dependencies, no build step).

## Running the Game

Open `index.html` directly in a browser, or serve it with any static file server:

```bash
python3 -m http.server 8080
# then open http://localhost:8080
```

There are no tests, no linter, and no package manager.

## Architecture

### Single-file structure

All game logic, styles, and markup are in `index.html`. The `<script>` block starts at line 79.

### Dual `requestAnimationFrame` loops

`update(ts)` and `render(ts)` are launched as independent `requestAnimationFrame` loops at boot (lines 537–538). `update` mutates state; `render` reads it. They are not synchronized frame-by-frame — `render` always runs even when `update` is paused (e.g. on the title screen).

### State machine

The `state` string variable drives all game flow:

| Value | Meaning |
|---|---|
| `'title'` | Title screen, waiting for input |
| `'playing'` | Active gameplay |
| `'dead'` | (reserved) |
| `'gameover'` | Game over screen |
| `'win'` | (reserved) |

`update()` returns early (without scheduling the next frame logic) on any non-`'playing'` state, but still re-schedules itself via `requestAnimationFrame`.

### Invader types and scoring

Three invader types are defined by the `type` field (0/1/2), set at spawn by row:

| type | rows | color | points |
|---|---|---|---|
| 0 | bottom 2 | green `#0f0` | 10 |
| 1 | middle 2 | cyan `#0ff` | 20 |
| 2 | top 1 | magenta `#f0f` | 30 |

### Pixel art rendering

`drawPixelArt(x, y, rows, pw, ph)` (line 220) renders ASCII strings where `'X'` becomes a filled rectangle of size `pw × ph`. Each invader type has two animation frames (toggled by `invFrame` between 0 and 1) defined as arrays of strings inline in `drawInvader()`.

### Level progression

`level` increments on `nextLevel()`. It directly scales:
- `invMoveInterval` — invader step frequency (faster at higher levels)
- `invShootInterval` — enemy fire rate
- Step distance per move tick: `8 + level * 1.5`
- Enemy bullet speed: `3 + level * 0.5`

### Collision detection

All collisions use AABB via `rectHit(a, b)` (line 451). Shields have 3 HP and degrade visually via alpha (`s.hp / 3`).
