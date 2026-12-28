#!/usr/bin/env python3
# Slufter3D - draws the fine patterns of the materials of houses and trees: brick, roof tiles, thatch, boards,
# slate and bark
# Author: Jan de Kort
# Created: 2026-12-27
#
# Usage: python3 tools/make_materials.py [--preview build/materials_preview.png]
#
# A model says of every face which colour it has and what it is made of (core/Material.h). The colour is how
# the face looks from afar. Close by the page lays the pattern of its material over it: the courses of brick,
# the rows of tiles. This script draws those patterns: docs/data/materials.jpg, a strip of squares of 512
# pixels, one below the other, and docs/data/materials.json, which says which square is of which material and
# how large it is on a wall.
#   red   = how light the face is there, as a part of its colour: 128 is the colour itself, and the mean of
#           every square is 128, so that a wall keeps its colour, unless the material is to be lighter (gain)
#   green = 255 in a joint with mortar, which has a colour of its own, 0 elsewhere
#   blue  = how high the face stands there, on the scale of red: joints and edges lie deep
# A pattern lies on a face with its width level and its height up the wall or up the roof, repeats without a
# seam, and has relief, so that the sun catches the edge of a brick.
# The patterns are drawn, not photographed: made from random numbers with a fixed seed, so the same on every
# run, and nobody's but ours.
#
# Needs: numpy, scipy, pillow
import argparse
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "data")
PICTURE = "materials.jpg"
INDEX = "materials.json"

TILE = 512              # pixels of one square
FINE = 2                # drawn this many times larger, then made smaller: smooth edges
SEED = 1971
QUALITY = 90


def grid():
    """Across and up of every pixel of a square that is drawn FINE times too large, each from 0 to 1."""
    n = TILE * FINE
    at = (np.arange(n) + 0.5) / n
    return np.meshgrid(at, at[::-1])


def noise(random, rows, columns):
    """Smooth random numbers around 0, about -1 to 1, with this many bumps up and across, without a seam."""
    n = TILE * FINE
    coarse = random.uniform(-1.0, 1.0, (rows, columns))
    return ndimage.zoom(coarse, (n / rows, n / columns), order=3, mode="grid-wrap", grid_mode=True)


def joint(part, width, soft):
    """0 in the joint at the start of a part that runs from 0 to 1, 1 beyond it, with an edge this soft."""
    return np.clip((np.minimum(part, 1.0 - part) - 0.5 * width) / soft + 0.5, 0.0, 1.0)


def courses(random, u, v, across, up, shift):
    """Blocks in courses, every other course shifted: the part of the way across and up within each block, and
    a random number from -1 to 1 for each block."""
    course = np.floor(v * up).astype(int)
    along = u * across + shift * (course % 2)
    block = np.floor(along).astype(int) % across
    own = random.uniform(-1.0, 1.0, (up, across))
    return along - np.floor(along), v * up - course, own[course, block]


def brick(random):
    # Bricks of 210 by 50 mm in joints of 10 mm: four bricks and sixteen courses. The bricks of one wall are
    # much alike; the mortar has a colour of its own, the same under light and under dark brick
    u, v = grid()
    fu, fv, own = courses(random, u, v, 4, 16, 0.5)
    face = joint(fu, 10.0 / 220.0, 0.012) * joint(fv, 10.0 / 62.5, 0.05)
    tone = 1.0 + 0.035 * own + 0.025 * noise(random, 64, 64) + 0.025 * noise(random, 256, 256)
    return tone, 1.0 - face, tone * (0.72 + 0.28 * face)


def paintedBrick(random):
    # Brick under a coat of paint: bricks and joints have the one colour of the paint. What shows is the
    # relief, the joints lying a little deeper, and the faint shade that gives
    u, v = grid()
    fu, fv, own = courses(random, u, v, 4, 16, 0.5)
    face = joint(fu, 10.0 / 220.0, 0.02) * joint(fv, 10.0 / 62.5, 0.08)
    tone = (1.0 + 0.010 * own + 0.012 * noise(random, 128, 128)) * (0.955 + 0.045 * face)
    return tone, None, 1.0 - 0.22 * (1.0 - face) + 0.02 * noise(random, 64, 64)


def mixedBrick(random):
    # Hand-formed brick as on the luxe houses: no two bricks of one tone. Most lie around the colour of the
    # wall, one in six is a dark, hard-fired one, a few are pale; each face is uneven in itself. Grey mortar
    u, v = grid()
    # Eight bricks and thirty-two courses, so that a dark brick does not come back every fourth
    fu, fv, own = courses(random, u, v, 8, 32, 0.5)
    _, _, kind = courses(random, u, v, 8, 32, 0.5)
    face = joint(fu, 10.0 / 220.0, 0.028) * joint(fv, 10.0 / 62.5, 0.12)
    fired = np.where(kind < -0.66, -0.26, np.where(kind > 0.80, 0.14, 0.0))     # dark ones, pale ones
    tone = 1.0 + 0.11 * own + fired + 0.05 * noise(random, 48, 48) + 0.04 * noise(random, 256, 256)
    return tone, 1.0 - face, tone * (0.70 + 0.30 * face)


def planks(random):
    # Boards laid level, six up, each lapping over the one below: its lower edge stands out and shades the top of
    # the next. Grain along the board, a butt joint here and there
    u, v = grid()
    fu, fv, own = courses(random, u, v, 1, 6, 0.37)
    grain = 0.05 * noise(random, 256, 4) + 0.03 * noise(random, 512, 8)
    shade = 1.0 - 0.42 * np.clip((fv - 0.88) / 0.08, 0.0, 1.0)         # under the edge of the board above
    butt = 0.75 + 0.25 * joint(fu, 0.004, 0.002)
    tone = (1.0 + 0.06 * own + grain) * shade * butt
    return tone, None, tone * (1.0 - 0.18 * fv)


def asphalt(random):
    # Asphalt: fine grain, here and there a lighter stone, slow patches of wear
    grain = 0.08 * noise(random, 256, 256) + 0.05 * noise(random, 128, 128)
    stones = 0.22 * np.clip((noise(random, 256, 256) - 0.72) / 0.2, 0.0, 1.0)
    tone = 1.0 + grain + stones + 0.05 * noise(random, 6, 6)
    return tone, None, tone


def pavers(random):
    # Small bricks of 21 by 10.5 cm laid in courses, every other course half a brick along, sand in the joints
    u, v = grid()
    fu, fv, own = courses(random, u, v, 8, 16, 0.5)
    face = joint(fu, 0.03, 0.02) * joint(fv, 0.06, 0.04)
    tone = (1.0 + 0.08 * own + 0.04 * noise(random, 128, 128)) * (0.72 + 0.28 * face)
    return tone, None, tone


def shells(random):
    # Crushed shells: coarse grain, light bits of shell and darker sand between them
    grain = 0.07 * noise(random, 200, 200) + 0.05 * noise(random, 90, 90)
    bits = 0.16 * np.clip((noise(random, 256, 256) - 0.45) / 0.3, 0.0, 1.0)
    sand = -0.12 * np.clip((noise(random, 180, 180) - 0.55) / 0.3, 0.0, 1.0)
    tone = 1.0 + grain + bits + sand + 0.05 * noise(random, 5, 5)
    return tone, None, tone


def roofTile(random):
    # Pantiles: four across, three rows up the roof. A tile is a wave across, and its lower edge lies on the
    # row below and shades it
    u, v = grid()
    fu, fv, own = courses(random, u, v, 4, 3, 0.0)
    wave = 0.16 * np.cos(2.0 * np.pi * (fu - 0.3)) + 0.05 * np.cos(4.0 * np.pi * (fu - 0.3))
    shade = 1.0 - 0.42 * np.clip((fv - 0.86) / 0.10, 0.0, 1.0)     # under the edge of the row above
    lap = 1.0 - 0.30 * (1.0 - joint(fu, 0.035, 0.02))               # where a tile laps over its neighbour
    return (1.0 + wave + 0.05 * own + 0.06 * (0.5 - fv) + 0.03 * noise(random, 128, 128)) * shade * lap


def thatch(random):
    # Reed runs down the roof: fine across, long up, and in layers
    u, v = grid()
    reed = 0.10 * noise(random, 6, 256) + 0.07 * noise(random, 16, 512) + 0.05 * noise(random, 3, 48)
    layer = v * 4.0 - np.floor(v * 4.0)
    return 1.0 + reed + 0.05 * noise(random, 8, 8) - 0.10 * np.clip((layer - 0.9) / 0.1, 0.0, 1.0)


def boards(random):
    # Upright boards, six across, each with its own tone and grain, and a dark gap between them
    u, v = grid()
    fu, fv, own = courses(random, u, v, 6, 1, 0.0)
    grain = 0.05 * noise(random, 4, 256) + 0.03 * noise(random, 8, 512)
    return (1.0 + 0.07 * own + grain) * (0.62 + 0.38 * joint(fu, 0.07, 0.04))


def slate(random):
    # Slates of fibre cement, hung on their point: each shows as a six-sided scale with upright sides, four
    # across and four rows, every other row half a slate along. All of one even colour; a slate lies over the
    # two below it, so its lower edges stand out and shade them a little. On the wall a slate is 0.33 m wide and the
    # rows lie 0.20 m apart, counted from a photograph of a gable: about twenty across, ten rows to the ridge
    u, v = grid()
    across, up = 4, 4
    x = u * across
    y = v * up * 0.75           # in heights of a slate: rows lie three quarters of a height apart
    best = np.full(u.shape, 9.0)
    below = np.zeros(u.shape)
    own = np.zeros(u.shape)
    tones = random.uniform(-1.0, 1.0, (up, across))
    for row in range(-1, up + 1):
        for column in range(-1, across + 1):
            dx = x - (column + 0.5 * (row % 2) + 0.5)
            dy = (y - (0.75 * row + 0.5)) * (2.0 / np.sqrt(3.0))    # in widths of a slate
            out = np.maximum(np.abs(dx), 0.5 * np.abs(dx) + 0.5 * np.sqrt(3.0) * np.abs(dy)) * 2.0   # 1 on its edge
            nearer = out < best
            best = np.where(nearer, out, best)
            below = np.where(nearer, dy, below)
            own = np.where(nearer, tones[row % up, column % across], own)
    edge = np.clip((1.0 - best) / 0.035, 0.0, 1.0)                       # 0 on the edge of a slate
    # Under the lower edges of the slates above: the upper part of a slate, near its edge
    shade = 1.0 - 0.16 * np.clip((best - 0.80) / 0.20, 0.0, 1.0) * np.clip(below / 0.2, 0.0, 1.0)
    tone = (1.0 + 0.025 * own + 0.02 * noise(random, 64, 64)) * shade * (0.72 + 0.28 * edge)
    return tone, None, tone * (1.0 - 0.10 * np.clip(below + 0.5, 0.0, 1.0))


def bark(random):
    # Plates of bark, longer than wide, with dark cracks between them
    plates = noise(random, 5, 14) + 0.5 * noise(random, 12, 40)
    cracks = np.clip(np.abs(plates) / 0.22, 0.0, 1.0)
    return (1.0 + 0.10 * noise(random, 10, 28) + 0.06 * noise(random, 32, 128)) * (0.55 + 0.45 * cracks)


# material: its number in core/Material.h; size: of a square on the wall, across and up [m]; relief: how deep
# the low of the pattern lies, 0->flat; joint: the colour on the screen of the mortar in the joints, whatever the
# colour of the face, and joint_strength: how much of it shows, the rest being the colour of the face.
# gain: the material is this much lighter on the screen than the colour of the face says.
# A pattern is drawn as how light it is, and may add where its joints are and how high it stands.
LAYERS = [
    {"name": "brick", "material": 1, "size_m": [0.88, 1.00], "relief": 0.7, "draw": brick,
     "joint": [0.80, 0.79, 0.75], "joint_strength": 0.75},
    {"name": "roof tile", "material": 2, "size_m": [0.92, 0.96], "relief": 1.6, "draw": roofTile},
    {"name": "thatch", "material": 3, "size_m": [1.20, 1.60], "relief": 0.8, "draw": thatch},
    {"name": "boards", "material": 4, "size_m": [0.84, 1.50], "relief": 1.0, "draw": boards},
    {"name": "slate", "material": 5, "size_m": [1.30, 0.80], "relief": 1.0, "draw": slate},
    {"name": "bark", "material": 6, "size_m": [0.70, 1.10], "relief": 1.4, "draw": bark},
    {"name": "pale brick", "material": 8, "size_m": [0.88, 1.00], "relief": 0.7, "draw": brick, "gain": 1.14,
     "joint": [0.80, 0.79, 0.75], "joint_strength": 0.75},
    {"name": "painted brick", "material": 9, "size_m": [0.88, 1.00], "relief": 0.45, "draw": paintedBrick},
    {"name": "mixed brick", "material": 10, "size_m": [1.76, 2.00], "relief": 0.8, "draw": mixedBrick,
     "joint": [0.66, 0.64, 0.60], "joint_strength": 0.8},
    {"name": "planks", "material": 11, "size_m": [3.60, 1.08], "relief": 1.2, "draw": planks},
    {"name": "asphalt", "material": 12, "size_m": [1.60, 1.60], "relief": 0.4, "draw": asphalt},
    {"name": "pavers", "material": 13, "size_m": [1.68, 1.68], "relief": 0.6, "draw": pavers},
    {"name": "shells", "material": 14, "size_m": [1.30, 1.30], "relief": 0.5, "draw": shells},
]


def main():
    parser = argparse.ArgumentParser(description="Draws docs/data/materials.jpg, the patterns of the materials.")
    parser.add_argument("--preview", help="also write the patterns next to each other, each twice across and up")
    args = parser.parse_args()

    random = np.random.default_rng(SEED)
    squares = []
    for layer in LAYERS:
        drawn = layer["draw"](random)
        tone, joints, height = drawn if isinstance(drawn, tuple) else (drawn, None, None)
        scale = layer.get("gain", 1.0) / tone.mean()     # a wall keeps its colour, but for its gain
        joints = np.zeros_like(tone) if joints is None else joints
        height = tone if height is None else height
        channels = [128.0 * tone * scale, 255.0 * joints, 128.0 * height * scale]
        small = (tone * scale).reshape(TILE, FINE, TILE, FINE).mean(axis=(1, 3))
        squares.append(np.dstack([np.clip(np.rint(c.reshape(TILE, FINE, TILE, FINE).mean(axis=(1, 3))), 0, 255).astype(np.uint8)
                                  for c in channels]))
        print("  %-10s %.2f x %.2f m, from %.2f to %.2f of the colour" % (layer["name"], layer["size_m"][0], layer["size_m"][1],
                                                                         small.min(), small.max()))
    os.makedirs(OUT, exist_ok=True)
    Image.fromarray(np.vstack(squares), "RGB").save(os.path.join(OUT, PICTURE), quality=QUALITY, subsampling=0)
    index = {"file": PICTURE, "tile": TILE, "neutral": 128,
             "layers": [{k: layer[k] for k in ("name", "material", "size_m", "relief", "gain", "joint", "joint_strength") if k in layer}
                        for layer in LAYERS]}
    with open(os.path.join(OUT, INDEX), "w") as f:
        json.dump(index, f, indent=1)
        f.write("\n")
    print("docs/data/%s: %d squares, %d kB; docs/data/%s" % (PICTURE, len(squares), os.path.getsize(os.path.join(OUT, PICTURE)) // 1024, INDEX))
    if args.preview:
        os.makedirs(os.path.dirname(os.path.abspath(args.preview)), exist_ok=True)
        Image.fromarray(np.hstack([np.tile(s[..., 0], (2, 2)) for s in squares]), "L").save(args.preview)
        print("preview:", args.preview)


if __name__ == "__main__":
    main()
