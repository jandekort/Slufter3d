#!/usr/bin/env python3
# Slufter3D - draws the picture of the sprays of a pine: the ends of branches with their twigs and needles
# Author: Jan de Kort
# Created: 2026-12-27
#
# Usage: python3 tools/make_sprays.py [--preview build/sprays_preview.png]
#
# The crown of a tree is made of sprays (models/Spray.h): flat cards, each with the picture of the end of a
# branch on it. The page leaves out what lies between the needles, so that a crown of a few hundred triangles
# looks like one of thousands of needles. This script draws that picture, docs/data/tree_sprays.png: six
# sprays of 512 pixels, two to a row,
#   upper row: two sprays of a pine in needle      middle row: two bare sprays
#   lower row: two sprays of a shrub in leaf
# each with its base, where the twig leaves the branch, in the middle of its lower edge and its tip above.
# The picture is drawn, not photographed: it is made from random numbers with a fixed seed, so the same on
# every run, and it is nobody's but ours.
#   red, green, blue = how light the spray is there, as a part of the colour the tree gives it (255 = all)
#   alpha            = 255 on a needle or twig, 0 between them
#
# Needs: numpy, pillow
import argparse
import math
import os

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "data", "tree_sprays.png")

TILE = 512              # pixels of one spray in the picture
FINE = 2                # drawn this many times larger, then made smaller: smooth edges
SEED = 1993
MARGIN = 0.05           # nothing is drawn this close to the edge of a spray, so that sprays do not show in each other

TWIG = (0.95, 0.66, 0.50)       # bark of a twig, as a part of the green of the needles: brown
NEEDLE = (0.90, 1.00, 0.84)     # a needle: the colour of the tree, a little less red and blue
NEEDLE_LIGHT = (0.48, 1.00)     # the darkest and the lightest needle
NEEDLE_LENGTH = (0.020, 0.036)  # as a part of the spray
NEEDLE_WIDTH = 0.0036
NEEDLE_STEP = 0.0034            # distance between needles along a twig
NEEDLE_ANGLE = (28.0, 72.0)     # off the twig [deg]
LEAF_LENGTH = (0.030, 0.050)    # the leaves of a shrub: short and broad, fewer to a twig
LEAF_WIDTH = 0.015
LEAF_STEP = 0.011
LEAF_ANGLE = (30.0, 65.0)
BARE_LIGHT = (0.70, 1.00)       # a bare twig: all of the colour of the tree, which is that of twigs
BARE_GAIN = 2.5                 # and thin twigs more so
ALPHA_GAIN = 1.5                # thin needles stay solid when the picture is made smaller


class Spray:
    """One spray, drawn on a colour picture and on a picture of where it is solid, both FINE times too large."""

    def __init__(self, random, bare, leafy=False):
        self.random = random
        self.bare = bare
        # What grows on the young wood: needles, or the small leaves of a shrub
        self.leafLength = LEAF_LENGTH if leafy else NEEDLE_LENGTH
        self.leafWidth = LEAF_WIDTH if leafy else NEEDLE_WIDTH
        self.leafStep = LEAF_STEP if leafy else NEEDLE_STEP
        self.leafAngle = LEAF_ANGLE if leafy else NEEDLE_ANGLE
        self.leafFrom = (0.10, 0.30) if leafy else (0.35, 0.80)   # they start this far along an end twig, and along another
        self.size = TILE * FINE
        ground = tuple(int(255 * c * 0.72) for c in (NEEDLE if not bare else (1.0, 1.0, 1.0)))
        # The colour between the needles is never seen, but it does mix into their edges: so not black
        self.colour = Image.new("RGB", (self.size, self.size), ground)
        self.solid = Image.new("L", (self.size, self.size), 0)
        self.drawColour = ImageDraw.Draw(self.colour)
        self.drawSolid = ImageDraw.Draw(self.solid)
        self.tuft = 0.5
        self.needles = []       # (light, x0, y0, x1, y1): drawn last, the darkest first

    def pixel(self, x, y):
        return (x * self.size, (1.0 - y) * self.size)

    def line(self, x0, y0, x1, y1, width, colour):
        w = max(1, int(round(width * self.size)))
        points = [self.pixel(x0, y0), self.pixel(x1, y1)]
        self.drawColour.line(points, fill=tuple(int(255 * min(1.0, c)) for c in colour), width=w)
        self.drawSolid.line(points, fill=255, width=w)

    def inside(self, x, y):
        # Within a round outline, so that no spray shows the square of its card
        return math.hypot(x - 0.5, (y - 0.5) * 1.02) < 0.5 - MARGIN

    def twig(self, x, y, angle, length, width, depth):
        """A twig from (x, y) that bends a little, with side twigs left and right, and needles on its young wood."""
        random = self.random
        steps = max(4, int(length / 0.02))
        bend = random.uniform(-0.5, 0.5) / steps
        sides = []
        path = [(x, y, angle)]
        for k in range(steps):
            angle += bend + random.uniform(-0.03, 0.03)
            nx = x + math.cos(angle) * length / steps
            ny = y + math.sin(angle) * length / steps
            if not self.inside(nx, ny):
                break
            shade = random.uniform(0.85, 1.0) if not self.bare else random.uniform(*BARE_LIGHT)
            colour = tuple(shade * c for c in (TWIG if not self.bare else (1.0, 0.97, 0.93)))
            self.line(x, y, nx, ny, width * (1.0 - 0.5 * (k + 1) / steps), colour)
            x, y = nx, ny
            path.append((x, y, angle))
            at = (k + 1) / steps
            if depth > 0 and at > 0.22 and random.random() < (0.36 if not self.bare else 0.55):
                sides.append((x, y, angle, at))
        # Needles: on the outer part of a twig, where the wood is young
        # Every twig has its own tuft of needles, in the light or in the shade of the others
        self.tuft = random.random()
        if not self.bare:
            first = int((self.leafFrom[0] if depth == 0 else self.leafFrom[1]) * (len(path) - 1))
            for k in range(first, len(path) - 1):
                x0, y0, a = path[k]
                x1, y1, _ = path[k + 1]
                count = max(1, int(math.hypot(x1 - x0, y1 - y0) / self.leafStep))
                for j in range(count):
                    t = (j + random.random()) / count
                    self.needle(x0 + t * (x1 - x0), y0 + t * (y1 - y0), a, 1.0)
                    self.needle(x0 + t * (x1 - x0), y0 + t * (y1 - y0), a, -1.0)
            # The bud at the tip is a tuft of needles all around
            xt, yt, at = path[-1]
            for _ in range(16):
                self.needle(xt, yt, at + random.uniform(-0.5, 0.5), random.choice((-1.0, 1.0)), 0.6)
        side = random.choice((-1.0, 1.0))
        for (sx, sy, sa, at) in sides:
            side = -side
            turn = math.radians(random.uniform(24.0, 52.0)) * side
            self.twig(sx, sy, sa + turn, length * random.uniform(0.34, 0.50) * (1.25 - 0.5 * at), width * 0.62, depth - 1)

    def needle(self, x, y, angle, side, spread=1.0):
        random = self.random
        off = math.radians(random.uniform(*self.leafAngle)) * side * spread
        length = random.uniform(*self.leafLength)
        x1 = x + math.cos(angle + off) * length
        y1 = y + math.sin(angle + off) * length
        if self.inside(x1, y1):
            self.needles.append((0.7 * self.tuft + 0.3 * random.random(), x, y, x1, y1))

    def finish(self):
        """The spray at its own size: colour and where it is solid."""
        for (light, x0, y0, x1, y1) in sorted(self.needles):
            shade = NEEDLE_LIGHT[0] + (NEEDLE_LIGHT[1] - NEEDLE_LIGHT[0]) * light
            self.line(x0, y0, x1, y1, self.leafWidth, tuple(shade * c for c in NEEDLE))
        small = (TILE, TILE)
        colour = np.asarray(self.colour.resize(small, Image.LANCZOS))
        solid = np.asarray(self.solid.resize(small, Image.LANCZOS)).astype(np.float32)
        solid = np.clip(solid * (ALPHA_GAIN if not self.bare else BARE_GAIN), 0.0, 255.0).astype(np.uint8)
        return np.dstack([colour, solid])


def makeSpray(random, bare, leafy=False):
    spray = Spray(random, bare, leafy)
    # The branch comes in at the middle of the lower edge and forks at once: a fan as wide as it is high
    spray.twig(0.5, MARGIN + 0.005, math.radians(90.0 + random.uniform(-6.0, 6.0)), 0.74, 0.020 if not bare else 0.016, 3)
    for side in (-1.0, 1.0):
        spray.twig(0.5, MARGIN + 0.03, math.radians(90.0 + side * random.uniform(38.0, 56.0)), random.uniform(0.44, 0.56),
                   0.014 if not bare else 0.012, 2)
        spray.twig(0.5, MARGIN + 0.12, math.radians(90.0 + side * random.uniform(16.0, 30.0)), random.uniform(0.50, 0.62),
                   0.014 if not bare else 0.012, 2)
    return spray.finish()


def main():
    parser = argparse.ArgumentParser(description="Draws docs/data/tree_sprays.png, the picture of the sprays of a pine.")
    parser.add_argument("--preview", help="also write the sprays on a grey ground, to look at")
    args = parser.parse_args()

    import random as randomness
    random = randomness.Random(SEED)
    rows = [[makeSpray(random, False), makeSpray(random, False)], [makeSpray(random, True), makeSpray(random, True)],
            [makeSpray(random, False, True), makeSpray(random, False, True)]]
    picture = np.vstack([np.hstack(row) for row in rows])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    Image.fromarray(picture, "RGBA").save(OUT)
    solid = picture[..., 3] > 127
    print("%s: %d x %d, %d kB" % (os.path.relpath(OUT, ROOT), picture.shape[1], picture.shape[0], os.path.getsize(OUT) // 1024))
    for name, part in (("in needle", solid[:TILE]), ("bare", solid[TILE:2 * TILE]), ("in leaf", solid[2 * TILE:])):
        print("  %-10s %2.0f %% solid" % (name, 100.0 * part.mean()))
    if args.preview:
        ground = np.full(picture.shape[:2] + (3,), 150.0, np.float32)
        tint = np.array([[[70.0, 105.0, 80.0]]], np.float32) * 1.6
        alpha = picture[..., 3:4].astype(np.float32) / 255.0
        shown = ground * (1.0 - alpha) + picture[..., :3].astype(np.float32) / 255.0 * tint * alpha
        os.makedirs(os.path.dirname(os.path.abspath(args.preview)), exist_ok=True)
        Image.fromarray(np.clip(shown, 0.0, 255.0).astype(np.uint8), "RGB").save(args.preview)
        print("preview:", args.preview)


if __name__ == "__main__":
    main()
