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
# docs/data/ground_grass.png says where on the ground of the park the page may stand tufts of grass: on the
# dunes and in the yards of the BGT, not on roads, paving, water or mown grass, not by the houses, and thinner
# where the photograph shows bare sand.
# docs/data/ground_texture_sand.jpg and ground_texture_grass.jpg are photographs of sand and of dry grass from
# close by (raw/textures/, fetched by tools/fetch_textures.py), made even so that they only add fine detail.
# docs/data/ground_detail.png is grain for the ground close by, made here from random numbers.
# docs/data/ground.json says what there is and where it lies; the page reads that first.
#
# Needs: numpy, scipy, rasterio, pillow
import json
import os

import numpy as np
import rasterio
import rasterio.enums
import rasterio.features
import rasterio.transform
import rasterio.windows
from PIL import Image
from scipy import ndimage
from shapely.geometry import shape

import shapely.affinity
from shapely.geometry import Polygon

from pack_world import (ALWAYS_THERE, LEVELS, OLD_WITH_CHALETS, ORIGIN, TERRAIN, currentFeatures, joinLevels, makeLevel,
                        makeRoads, packHouses, parkOf)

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
TEXTURES = os.path.join(ROOT, "raw", "textures")
TEXTURE_KINDS = ("sand", "grass")   # the kinds of ground of tools/fetch_textures.py
TEXTURE_EVEN = 0.12      # a texture is made even over this part of its side: no patch of it lighter than another
TEXTURE_QUALITY = 90
HOUSES = os.path.join(ROOT, "data", "houses.json")
# Where the rough grass of the dunes grows, for ground_grass.png. On the BGT: 1 on these kinds of ground with
# vegetation and on yards, 0 on everything else: roads, verges, paving, water, mown grass, fields
GRASS_GROUND = {"duin", "heide", "loofbos", "naaldbos", "gemengd bos", "struiken", "rietland", "erf", "onverhard"}
GRASS_CLEAR = 1.5        # no grass within this distance of a road, a building or water [m]
GRASS_HOUSE = 2.5        # nor within this distance of a house or tent of data/houses.json, where the terrace is [m]
OLD_HOUSE = 4.5          # half the size of a bungalow of the old park, whose plan the data does not hold [m]
OLD_BARE = (0.30, 0.60)  # before 1993 there is no photograph: the grass thins out on slopes between these steepnesses
OLD_PATCH = (25.0, 0.45) # and in patches of about this size [m], down to this part of the full growth
OLD_SEED = 1957
SAND = (175.0, 205.0)    # in the photograph, ground this light is bare sand: grass thins out between these values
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


def makeGrass(level):
    """Where the page may stand tufts of grass on the ground of the park: one number for every 0.5 m, 0 for
    none to 255 for the thickest, for today (red) and for the park before 1993 (green). The BGT says what kind of ground it is, the houses and tents keep their
    terraces clear, and the photograph, when it is there, shows where the dunes are bare sand."""
    west, south, east, north = extentOf(level)
    cell = 0.5
    width, height = int(round((east - west) / cell)), int(round((north - south) / cell))
    transform = rasterio.transform.from_origin(west, north, cell, cell)

    def drawn(geometries):
        geometries = [g for g in geometries if not g.is_empty]
        if not geometries:
            return np.zeros((height, width), dtype=bool)
        return rasterio.features.rasterize(geometries, out_shape=(height, width), transform=transform,
                                           all_touched=True).astype(bool)

    def kind(feature):
        return (feature["properties"].get("fysiek_voorkomen") or "").lower()

    grows = []
    clear = []
    for collection in ("begroeidterreindeel", "onbegroeidterreindeel"):
        for feature in currentFeatures(collection):
            (grows if kind(feature) in GRASS_GROUND else clear).append(shape(feature["geometry"]))
    for collection in ("wegdeel", "ondersteunendwegdeel", "waterdeel", "pand"):
        clear += [shape(feature["geometry"]) for feature in currentFeatures(collection)]
    near = ndimage.binary_dilation(drawn(clear), iterations=int(round(GRASS_CLEAR / cell)))
    houses = []
    for house in json.load(open(HOUSES))["houses"]:
        houses.append(shape({"type": "Point", "coordinates": (house["x"], house["y"])}).buffer(
            0.5 * max(house["length"], house["width"]) + GRASS_HOUSE))
    grass = (drawn(grows) & ~near & ~drawn(houses)).astype(np.float64)

    source = os.path.join(AERIAL, PHOTOS[level["name"]] + ".tif")
    if os.path.exists(source):
        with rasterio.open(source) as raster:
            window = rasterio.windows.from_bounds(west, south, east, north, raster.transform)
            light = raster.read(window=window, out_shape=(3, height, width),
                                resampling=rasterio.enums.Resampling.average).astype(np.float64).mean(axis=0)
        grass *= 1.0 - np.clip((light - SAND[0]) / (SAND[1] - SAND[0]), 0.0, 1.0)
    grass = ndimage.gaussian_filter(grass, 1.0)

    # Before 1993: the grounds of the park were dune, but for its own roads and bungalows (data/old_park.json);
    # outside them the ground is taken to have been as it is today
    levels = [makeLevel(spec) for spec in LEVELS]
    joinLevels(levels)
    packed = packHouses(levels)
    park = json.load(open(os.path.join(ROOT, "data", "old_park.json")))
    grounds = shapely.affinity.translate(parkOf(packed, park), ORIGIN[0], ORIGIN[1])
    triangles, _, eras, _ = makeRoads(levels[0], packed)
    roads = [Polygon([(t[0] + ORIGIN[0], t[1] + ORIGIN[1]), (t[2] + ORIGIN[0], t[3] + ORIGIN[1]), (t[4] + ORIGIN[0], t[5] + ORIGIN[1])])
             for t, when in zip(triangles, eras) if when & OLD_WITH_CHALETS]
    stood = [shape({"type": "Point", "coordinates": (b["x"], b["y"])}).buffer(OLD_HOUSE + GRASS_HOUSE) for b in park["buildings"]]
    stood += [shape({"type": "Point", "coordinates": (b["x"], b["y"])}).buffer(0.5 * b["front_length"] + GRASS_HOUSE)
              for b in park["others"]]
    stood += [shape({"type": "Point", "coordinates": (h["x"], h["y"])}).buffer(0.5 * max(h["length"], h["width"]) + GRASS_HOUSE)
              for h in json.load(open(HOUSES))["houses"] if h["type"] in ALWAYS_THERE]
    water = [shape(feature["geometry"]) for feature in currentFeatures("waterdeel")]
    within = drawn([grounds])
    bare = ndimage.binary_dilation(drawn(roads) | drawn(water), iterations=int(round(GRASS_CLEAR / cell))) | drawn(stood)
    before = ((within | (drawn(grows) & ~near & ~drawn(houses))) & ~bare).astype(np.float64)
    # Without a photograph the terrain says where the dunes are bare: on their steep faces
    heights = levels[0]["heights"][::-1]
    north_, east_ = np.gradient(heights, levels[0]["cell"])
    steep = ndimage.zoom(np.hypot(north_, east_), (height / heights.shape[0], width / heights.shape[1]), order=1)
    steep = np.pad(steep, ((0, max(0, height - steep.shape[0])), (0, max(0, width - steep.shape[1]))), mode="edge")[:height, :width]
    before *= 1.0 - np.clip((steep - OLD_BARE[0]) / (OLD_BARE[1] - OLD_BARE[0]), 0.0, 1.0)
    patches = ndimage.gaussian_filter(np.random.default_rng(OLD_SEED).standard_normal((height, width)), OLD_PATCH[0] / cell / 2.0)
    patches = np.clip(0.5 + 0.5 * patches / (2.0 * patches.std()), 0.0, 1.0)
    before *= OLD_PATCH[1] + (1.0 - OLD_PATCH[1]) * patches
    before = ndimage.gaussian_filter(before, 1.0)

    # One picture: red is the grass of today, green that of the park before 1993
    path = os.path.join(OUT, "ground_grass.png")
    both = np.dstack([np.round(255.0 * grass), np.round(255.0 * before), np.zeros_like(grass)]).astype(np.uint8)
    Image.fromarray(both, "RGB").save(path)
    os.makedirs(PREVIEW, exist_ok=True)
    Image.fromarray(both[..., 0]).save(os.path.join(PREVIEW, "grass.png"))
    Image.fromarray(both[..., 1]).save(os.path.join(PREVIEW, "grass_before_1993.png"))
    print("grass    %d x %d, one number per %.1f m, %.2f MB; grass on %.0f%% of the ground today, %.0f%% before 1993"
          % (width, height, cell, os.path.getsize(path) / 1e6, 100.0 * (grass > 0.5).mean(), 100.0 * (before > 0.5).mean()))
    return {"file": "ground_grass.png", "cell_m": cell}


def makeTextures():
    """The photographs of sand and grass from close by (raw/textures/), made ready to lie over the aerial
    photograph. The aerial photograph gives the ground its colour; a texture only adds what is finer than its
    pixels. So every texture is divided by its own blurred self: what is left is 1 on average everywhere, with
    the grains and blades lighter and darker around it, and is saved at half that, 0.5 being 'no change'. Made
    even like this, a texture also shows less that it repeats. Ground that people made, such as paving, is not
    taken."""
    made = {}
    for kind in TEXTURE_KINDS:
        records = sorted(name for name in os.listdir(TEXTURES) if name.startswith(kind + "_") and name.endswith(".json")) \
            if os.path.isdir(TEXTURES) else []
        if not records:
            print("%-8s no texture: nothing for it in raw/textures/ (tools/fetch_textures.py fetches it)" % kind)
            continue
        record = json.load(open(os.path.join(TEXTURES, records[0])))
        says = record.get("poly_haven_says") or {}
        if "man made" in [str(c).lower() for c in says.get("categories") or []]:
            print("%-8s texture %s is left out: it is of something people made, not of the dunes" % (kind, record["slug"]))
            continue
        picture = np.asarray(Image.open(os.path.join(TEXTURES, record["file"])).convert("RGB"), dtype=np.float64) / 255.0
        linear = picture ** 2.2
        blurred = np.stack([ndimage.gaussian_filter(linear[:, :, c], TEXTURE_EVEN * linear.shape[0], mode="wrap")
                            for c in range(3)], axis=2)
        even = np.clip(0.5 * linear / np.maximum(blurred, 1.0e-4), 0.0, 1.0)
        path = os.path.join(OUT, "ground_texture_%s.jpg" % kind)
        Image.fromarray(np.round(255.0 * even).astype(np.uint8)).save(path, "JPEG", quality=TEXTURE_QUALITY)
        size = says.get("dimensions") or [2000.0, 2000.0]      # of the photographed ground [mm]
        made[kind] = {"file": os.path.basename(path), "size_m": round(float(size[0]) / 1000.0, 3), "slug": record["slug"],
                      "page": record.get("page")}
        print("%-8s texture %s, %d x %d, %.2f m wide, %.2f MB; lighter and darker by %.0f%% on average"
              % (kind, record["slug"], even.shape[1], even.shape[0], made[kind]["size_m"], os.path.getsize(path) / 1e6,
                 100.0 * np.abs(2.0 * even - 1.0).mean()))
    return made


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
            cover["grass"] = makeGrass(level)
        cover.update(makePhotos(level))
        covers.append(cover)
    ground = {
        "note": "Made by tools/pack_ground.py; do not edit by hand. The pictures that lie over the grids of the "
                "ground, finest first. area: west, south, east and north in metres east and north of the origin "
                "of the world.",
        "covers": covers,
        "detail": makeDetail(),
        "textures": makeTextures(),
    }
    with open(os.path.join(OUT, "ground.json"), "w") as out:
        json.dump(ground, out, indent=2)
        out.write("\n")
    print("wrote    %s" % os.path.relpath(os.path.join(OUT, "ground.json"), ROOT))


if __name__ == "__main__":
    main()
