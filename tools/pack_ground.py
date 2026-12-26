#!/usr/bin/env python3
# Slufter3D - makes the pictures that the page lays over the ground of the park: its fine relief, from the
# AHN, and the aerial photograph, when it has been fetched
# Author: Jan de Kort
# Created: 2026-12-26
#
# Usage: python3 tools/pack_ground.py     (run tools/make_terrain.py first)
#
# The ground of the park is a grid of 3 m tiles, but the AHN measured it every 0.5 m. A grid that fine would be
# millions of triangles, so the page keeps the 3 m grid for the shape of the ground and takes the way the
# ground faces from a picture: docs/data/ground_relief.jpg, a normal for every 0.5 m. The light then falls on
# every hump and hollow the AHN has, though the outline of the ground stays that of the 3 m grid.
#   red, green, blue = the normal's east, up and south, each from -1 to 1 as 0 to 255
# The aerial photograph (raw/aerial/, fetched by tools/fetch_aerial.py) gives the ground its colours: one
# picture for each grid of the ground, docs/data/ground_<grid>_photo.jpg, and a smaller one for phones. Where the
# photograph is blank, out at sea, it is filled in from its nearest part. Without raw/aerial/ the ground keeps
# its drawn colours.
# docs/data/ground_detail.png is grain for the ground close by, made here from random numbers.
# docs/data/ground.json says what there is and where it lies; the page reads that first.
#
# Needs: numpy, scipy, rasterio, pillow
import json
import os

import numpy as np
import rasterio
import rasterio.windows
from PIL import Image
from scipy import ndimage

from pack_world import LEVELS, ORIGIN, TERRAIN

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "docs", "data")
AERIAL = os.path.join(ROOT, "raw", "aerial")
PREVIEW = os.path.join(ROOT, "build", "preview", "ground")

SMOOTH = 0.5             # the heights are smoothed over this distance before their slope is taken [m]: the
                         # laser is a few centimetres off from point to point, which would show as grain
RELIEF_QUALITY = 92      # of ground_relief.jpg, saved without thinning its colours
PHOTO_QUALITY = 88
PHOTO_SIDES = {"photo": 4096, "photo_small": 2048}  # longest side [pixels]: what a computer and a phone can hold
PHOTOS = {"park": "park_rgb_25cm", "tip": "tip_rgb_1m", "horizon": "horizon_rgb_4m"}    # the file for each grid
DETAIL_SIDE = 512        # of ground_detail.png [pixels]
DETAIL_GRAINS = [(1.2, 0.5), (3.0, 0.3), (9.0, 0.2)]   # its grain: size [pixels] and share, fine to coarse
BLANK = 250              # a pixel with red, green and blue all this high may be blank: outside the photograph
BLANK_AREA = 2000        # and is, when it lies in a patch of this many such pixels


def extentOf(level):
    """West, south, east and north of a grid, in RD New [m]"""
    west, south, east, north = level["extent"]
    return ORIGIN[0] + west, ORIGIN[1] + south, ORIGIN[0] + east, ORIGIN[1] + north


def makeRelief(extent):
    with rasterio.open(os.path.join(TERRAIN, LEVELS[0]["name"] + "_ground.tif")) as source:
        window = rasterio.windows.from_bounds(*extent, source.transform).round_offsets().round_lengths()
        margin = 8
        wide = rasterio.windows.Window(window.col_off - margin, window.row_off - margin,
                                       window.width + 2 * margin, window.height + 2 * margin)
        ground = source.read(1, window=wide).astype(np.float64)
        cell = source.res[0]
    smooth = ndimage.gaussian_filter(ground, SMOOTH / cell)
    alongSouth, alongEast = np.gradient(smooth, cell)   # rows run from north to south
    normal = np.stack([-alongEast, np.ones_like(alongEast), -alongSouth])
    normal /= np.linalg.norm(normal, axis=0)
    normal = normal[:, margin:-margin, margin:-margin]
    picture = np.clip(np.round((np.moveaxis(normal, 0, -1) * 0.5 + 0.5) * 255.0), 0, 255).astype(np.uint8)
    path = os.path.join(OUT, "ground_relief.jpg")
    Image.fromarray(picture).save(path, "JPEG", quality=RELIEF_QUALITY, subsampling=0)
    # How far the picture is off after it has been saved as JPEG
    back = np.asarray(Image.open(path), dtype=np.float64) / 255.0 * 2.0 - 1.0
    back /= np.linalg.norm(back, axis=2, keepdims=True)
    off = np.degrees(np.arccos(np.clip(np.sum(back * np.moveaxis(normal, 0, -1), axis=2), -1.0, 1.0)))
    print("relief   %d x %d, one normal per %.1f m, %.2f MB; off by %.2f degrees on average, %.1f at most"
          % (picture.shape[1], picture.shape[0], cell, os.path.getsize(path) / 1e6, off.mean(), off.max()))
    preview(normal)
    return {"file": "ground_relief.jpg", "cell_m": cell}


def preview(normal):
    """The relief lit from the north-west, as on a map"""
    os.makedirs(PREVIEW, exist_ok=True)
    light = np.array([-0.5, 0.6, -0.62])
    shade = np.clip(np.tensordot(light / np.linalg.norm(light), normal, axes=1), 0.0, 1.0)
    Image.fromarray(np.round(255.0 * shade / shade.max()).astype(np.uint8)).save(os.path.join(PREVIEW, "relief.png"))


def makeDetail():
    """Grain for the ground close by, where a pixel of the photograph is as wide as a hand: a square of fine,
    even noise that repeats without a seam. The page lays it over the photograph at several sizes; it only
    makes the colours of the photograph a little lighter and darker, so it adds no colour of its own."""
    random = np.random.default_rng(20261226)
    grain = np.zeros((DETAIL_SIDE, DETAIL_SIDE))
    for size, share in DETAIL_GRAINS:
        layer = ndimage.gaussian_filter(random.standard_normal(grain.shape), size, mode="wrap")
        grain += share * layer / layer.std()
    grain = np.clip(0.5 + grain / (4.0 * grain.std()), 0.0, 1.0)     # two deviations either way
    path = os.path.join(OUT, "ground_detail.png")
    Image.fromarray(np.round(255.0 * grain).astype(np.uint8)).save(path)
    print("detail   %d x %d, %.2f MB" % (DETAIL_SIDE, DETAIL_SIDE, os.path.getsize(path) / 1e6))
    return {"file": "ground_detail.png"}


def filled(picture):
    """The photograph with its blank parts, large white patches, taken from the nearest part that is not blank"""
    white = np.all(picture >= BLANK, axis=2)
    patches, count = ndimage.label(white)
    if count == 0:
        return picture, 0.0
    sizes = ndimage.sum(white, patches, np.arange(1, count + 1))
    blank = np.concatenate([[False], sizes >= BLANK_AREA])[patches]
    if not blank.any():
        return picture, 0.0
    rows, columns = ndimage.distance_transform_edt(blank, return_distances=False, return_indices=True)
    return picture[rows, columns], float(blank.mean())


def makePhotos(level):
    """The photograph over one grid, for a computer and for a phone; nothing when it has not been fetched"""
    name = level["name"]
    source = os.path.join(AERIAL, PHOTOS[name] + ".tif")
    if not os.path.exists(source):
        print("%-8s no photograph: %s is not there (tools/fetch_aerial.py fetches it)"
              % (name, os.path.relpath(source, ROOT)))
        return {}
    with rasterio.open(source) as raster:
        window = rasterio.windows.from_bounds(*extentOf(level), raster.transform).round_offsets().round_lengths()
        picture = np.moveaxis(raster.read(window=window), 0, -1)
        cell = raster.res[0]
    picture, blank = filled(picture)
    record = json.load(open(source + ".json")) if os.path.exists(source + ".json") else {}
    made = {"photo_year": record.get("year")}
    for kind, side in PHOTO_SIDES.items():
        image = Image.fromarray(picture)
        scale = min(1.0, side / max(image.size))
        if scale < 1.0:
            image = image.resize((int(round(image.width * scale)), int(round(image.height * scale))), Image.LANCZOS)
        path = os.path.join(OUT, "ground_%s_%s.jpg" % (name, kind))
        image.save(path, "JPEG", quality=PHOTO_QUALITY)
        made[kind] = {"file": os.path.basename(path), "cell_m": round(cell / scale, 3)}
        print("%-8s %-11s %d x %d, %.2f m a pixel, %.2f MB%s" % (
            name, kind, image.width, image.height, cell / scale, os.path.getsize(path) / 1e6,
            ", %.0f%% blank filled in" % (100.0 * blank) if blank > 0.0 and kind == "photo" else ""))
    return made


def main():
    os.makedirs(OUT, exist_ok=True)
    for stale in os.listdir(OUT):
        if stale.startswith("ground_") and stale.endswith((".jpg", ".png")):
            os.remove(os.path.join(OUT, stale))
    covers = []
    for index, level in enumerate(LEVELS):
        cover = {"name": level["name"], "area": list(level["extent"])}
        if index == 0:
            cover["relief"] = makeRelief(extentOf(level))
        cover.update(makePhotos(level))
        covers.append(cover)
    ground = {
        "note": "Made by tools/pack_ground.py; do not edit by hand. The pictures that lie over the grids of the "
                "ground, finest first. area: west, south, east and north in metres east and north of the origin "
                "of the world.",
        "covers": covers,
        "detail": makeDetail(),
    }
    with open(os.path.join(OUT, "ground.json"), "w") as out:
        json.dump(ground, out, indent=2)
        out.write("\n")
    print("wrote    %s" % os.path.relpath(os.path.join(OUT, "ground.json"), ROOT))


if __name__ == "__main__":
    main()
