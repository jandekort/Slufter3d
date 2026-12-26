#!/usr/bin/env python3
# Slufter3D - downloads the aerial photograph of the park and its surroundings from PDOK, once,
# into raw/aerial/, and draws previews to check that it lies where the houses are
# Author: Jan de Kort
# Created: 2026-12-26
#
# Usage: python3 tools/fetch_aerial.py                  download what is missing, then draw the previews
#        python3 tools/fetch_aerial.py --dry-run        show the requests; fetch nothing
#        python3 tools/fetch_aerial.py --layers         list the photographs the service offers
#        python3 tools/fetch_aerial.py --layer 2025_orthoHR   another year than the newest
#        python3 tools/fetch_aerial.py --preview-only   draw the previews from what is in raw/aerial/
#        python3 tools/fetch_aerial.py --verify         check the files in raw/aerial/ against their checksums
#        python3 tools/fetch_aerial.py --only park_rgb_25cm
#
# The photograph is the national orthophoto mosaic (Landelijke Voorziening Beeldmateriaal), flown every year
# and served by PDOK as a map service (WMS). The service draws pictures of at most a few thousand pixels a
# side, so every area is asked for in tiles, which are laid side by side into one GeoTIFF on the grid of the
# AHN: <name>.tif, next to <name>.tif.json with where, when and how it was fetched, the address and SHA-256
# of every tile as it came and the SHA-256 of the file. The tiles come as JPEG and the file is JPEG inside
# (quality 95), so the photograph is compressed once more than the service's own; at this quality that does
# not show.
#
# Raw data is written once and never changed. A file that exists is skipped, never replaced, and every file
# is made read-only. The year of the photograph is the newest the service has when the script first runs; it
# is written in the record, and a later run asks for that same year, so that all files are of one flight.
# The service's own description (GetCapabilities) is kept in raw/aerial/service/ with the date of the download.
# The previews go to build/preview/aerial/; they are checks, not data.
#
# Licence of the photographs: CC BY 4.0, attribution to Beeldmateriaal.nl.
#
# Needs: numpy, rasterio, matplotlib (pip install numpy rasterio matplotlib)
import argparse
import datetime
import hashlib
import io
import json
import os
import re
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import warnings
import xml.etree.ElementTree as ElementTree

import numpy as np
import rasterio
import rasterio.errors
import rasterio.windows
from rasterio.transform import from_origin


ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RAW_DIR = os.path.join(ROOT, "raw", "aerial")
PREVIEW_DIR = os.path.join(ROOT, "build", "preview", "aerial")
HOUSES = os.path.join(ROOT, "data", "houses.json")

SERVICE_URL = "https://service.pdok.nl/hwh/luchtfotorgb/wms/v1_0"
WMS_VERSION = "1.3.0"
RD_NEW = 28992           # EPSG code of Amersfoort / RD New
TIMEOUT = 600.0          # per request [s]
RETRIES = 3
USER_AGENT = "slufter-fetch-aerial/1.0"
TILE = 2000              # largest picture this script asks for [pixels a side]; less when the service says so
FORMATS = ["image/jpeg", "image/png"]   # in order of preference
QUALITY = 95             # of the JPEG inside the GeoTIFF
BLANK = 0.98             # a tile is blank when this part of it is one colour: outside the photograph
YEARLY = re.compile(r"^(\d{4})_ortho(HR|25)$", re.IGNORECASE)   # a year's finished mosaic; not the quick one

SOURCE = {
    "dataset": "Luchtfoto Beeldmateriaal, RGB orthophoto mosaic, as served by the PDOK WMS",
    "owner": "Beeldmateriaal Nederland; served by Kadaster (PDOK)",
    "licence": "CC BY 4.0",
    "licence_url": "https://creativecommons.org/licenses/by/4.0/",
    "attribution": "Beeldmateriaal.nl",
    "landing_page": "https://www.beeldmateriaal.nl",
}

# Rectangles in RD New [m]: west, south, east, north. The same as in tools/fetch_ahn.py, so that the photograph
# lies on the grid of the heights; this script stands on its own, so they are written out here once more.
AREAS = {
    "park": {
        "bounds": (118200, 574500, 119600, 575500),
        "why": "Landal Sluftervallei with a margin: the ground that is walked on.",
    },
    "tip": {
        "bounds": (114500, 574400, 119900, 578000),
        "why": "From the park west to the North Sea and north past the lighthouse: what is seen close by"
               " and flown over.",
    },
    "horizon": {
        "bounds": (113000, 570500, 123000, 580000),
        "why": "The northern part of Texel with the North Sea and the Wadden Sea around it:"
               " the land on the horizon.",
    },
}

# Files to fetch: name, area, cell [m], and which mosaic: HR is 8 cm, 25 is 25 cm
DOWNLOADS = [
    {"name": "park_rgb_25cm", "area": "park", "cell": 0.25, "mosaic": "HR"},
    {"name": "tip_rgb_1m", "area": "tip", "cell": 1.0, "mosaic": "25"},
    {"name": "horizon_rgb_4m", "area": "horizon", "cell": 4.0, "mosaic": "25"},
]


# ---------------------------------------------------------------- reading and writing

def fetch(url):
    """The body of the response to a GET request, retried on network errors"""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            body = error.read()
            raise RuntimeError("HTTP %d from %s\n%s" % (error.code, url, body[:2000].decode("utf-8", "replace")))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == RETRIES:
                raise RuntimeError("Could not reach %s after %d attempts: %s" % (url, RETRIES, error))
            print("    network error (%s), retrying in %d s" % (error, 5 * attempt))
            time.sleep(5 * attempt)
    raise RuntimeError("unreachable")


def exceptionText(body):
    """The message of an exception report of the service, or the start of whatever came back"""
    text = body[:4000].decode("utf-8", "replace")
    try:
        root = ElementTree.fromstring(body)
        messages = [element.text.strip() for element in root.iter() if element.text and element.text.strip()]
        if messages:
            return " | ".join(messages)
    except ElementTree.ParseError:
        pass
    return text


def writeOnce(path, body):
    if os.path.exists(path):
        raise RuntimeError("%s exists; raw files are never replaced" % path)
    partial = path + ".part"
    with open(partial, "wb") as handle:
        handle.write(body)
    os.replace(partial, path)
    os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------- the service's own description

def localName(element):
    return element.tag.rsplit("}", 1)[-1]


def child(element, name):
    for candidate in element:
        if localName(candidate) == name:
            return candidate
    return None


def readCapabilities(body):
    """Layers by name with their title, the picture formats and the largest picture of a WMS"""
    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError:
        raise RuntimeError("The service did not answer with its description:\n%s" % exceptionText(body))
    layers = {}
    formats = []
    limits = {}
    for element in root.iter():
        name = localName(element)
        if name == "Layer":
            own = child(element, "Name")
            title = child(element, "Title")
            if own is not None and own.text:
                layers[own.text.strip()] = title.text.strip() if title is not None and title.text else ""
        elif name == "GetMap":
            formats = [f.text.strip() for f in element if localName(f) == "Format" and f.text]
        elif name in ("MaxWidth", "MaxHeight") and element.text:
            limits[name] = int(element.text)
    if not layers:
        raise RuntimeError("The service lists no layers:\n%s" % exceptionText(body))
    return {"layers": layers, "formats": formats, "limits": limits}


def newestYear(layers):
    """The latest year of which the service has a finished mosaic"""
    years = sorted({int(YEARLY.match(name).group(1)) for name in layers if YEARLY.match(name)})
    if not years:
        raise RuntimeError("The service has no yearly mosaic (a layer such as 2025_orthoHR). It has: %s"
                           % ", ".join(sorted(layers)))
    return years[-1]


def layerFor(layers, year, mosaic):
    """The name of a year's mosaic as the service spells it; the 8 cm one when there is no 25 cm one"""
    wanted = ["%d_ortho%s" % (year, mosaic), "%d_orthoHR" % year]
    for want in wanted:
        for name in layers:
            if name.lower() == want.lower():
                return name
    raise RuntimeError("The service has no mosaic %s. It has: %s" % (wanted[0], ", ".join(sorted(layers))))


def chooseFormat(formats):
    for wanted in FORMATS:
        if wanted in formats:
            return wanted
    raise RuntimeError("The service offers none of %s; it offers %s" % (", ".join(FORMATS), ", ".join(formats)))


# ---------------------------------------------------------------- requests

def gridSize(item):
    west, south, east, north = AREAS[item["area"]]["bounds"]
    cell = item["cell"]
    width = int(round((east - west) / cell))
    height = int(round((north - south) / cell))
    if abs(width * cell - (east - west)) > 1e-6 or abs(height * cell - (north - south)) > 1e-6:
        raise ValueError("Area %s is not a whole number of %g m cells" % (item["area"], cell))
    return width, height


def tiles(item, side):
    """The pictures an area is asked for in: column, row, width and height in pixels, from the north-west"""
    width, height = gridSize(item)
    return [(column, row, min(side, width - column), min(side, height - row))
            for row in range(0, height, side) for column in range(0, width, side)]


def mapUrl(item, tile, layer, pictureFormat, service):
    west, _, _, north = AREAS[item["area"]]["bounds"]
    cell = item["cell"]
    column, row, width, height = tile
    # RD New has its first axis east and its second north, so the box is west, south, east, north in WMS 1.3.0 too
    box = (west + column * cell, north - (row + height) * cell, west + (column + width) * cell, north - row * cell)
    query = {
        "SERVICE": "WMS",
        "VERSION": WMS_VERSION,
        "REQUEST": "GetMap",
        "LAYERS": layer,
        "STYLES": "",
        "CRS": "EPSG:%d" % RD_NEW,
        "BBOX": ",".join("%.2f" % value for value in box),
        "WIDTH": width,
        "HEIGHT": height,
        "FORMAT": pictureFormat,
    }
    return service + "?" + urllib.parse.urlencode(query)


def isPicture(body):
    return body[:3] == b"\xff\xd8\xff" or body[:8] == b"\x89PNG\r\n\x1a\n"


def decode(body, width, height):
    """A picture of the service as rows of red, green and blue"""
    # The picture says nothing of where it lies, which rasterio warns of; the request says where
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(io.BytesIO(body)) as picture:
            if picture.width != width or picture.height != height:
                raise RuntimeError("the picture is %d x %d, asked for %d x %d"
                                   % (picture.width, picture.height, width, height))
            bands = picture.read()
    if bands.shape[0] == 1:
        bands = np.repeat(bands, 3, axis=0)
    return bands[:3]


def blankShare(bands):
    """The part of a picture that has the colour of its first pixel"""
    return float(np.mean(np.all(bands == bands[:, :1, :1], axis=0)))


def download(item, layer, pictureFormat, side, service, rawDir):
    name = item["name"]
    path = os.path.join(rawDir, name + ".tif")
    if os.path.exists(path) and os.path.exists(path + ".json"):
        print("  skip    %s (exists)" % name)
        return
    if os.path.exists(path) or os.path.exists(path + ".json"):
        raise RuntimeError("%s is there without its record, or the record without it; raw files are never replaced. "
                           "Look at raw/aerial/ by hand." % name)
    width, height = gridSize(item)
    west, _, _, north = AREAS[item["area"]]["bounds"]
    mosaic = np.zeros((3, height, width), dtype=np.uint8)
    records = []
    wanted = tiles(item, side)
    for index, tile in enumerate(wanted):
        url = mapUrl(item, tile, layer, pictureFormat, service)
        print("  fetch   %s, tile %d of %d" % (name, index + 1, len(wanted)))
        body = fetch(url)
        if not isPicture(body):
            raise RuntimeError("%s: the service sent no picture for\n    %s\n    %s" % (name, url, exceptionText(body)))
        column, row, tileWidth, tileHeight = tile
        bands = decode(body, tileWidth, tileHeight)
        mosaic[:, row:row + tileHeight, column:column + tileWidth] = bands
        records.append({"url": url, "column": column, "row": row, "width": tileWidth, "height": tileHeight,
                        "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                        "blank_share": round(blankShare(bands), 4)})

    blank = [record for record in records if record["blank_share"] >= BLANK]
    if len(blank) == len(records):
        raise RuntimeError("%s: every tile is one colour; layer %s has no photograph here. Nothing was written."
                           % (name, layer))
    profile = {"driver": "GTiff", "width": width, "height": height, "count": 3, "dtype": "uint8",
               "crs": "EPSG:%d" % RD_NEW, "transform": from_origin(west, north, item["cell"], item["cell"]),
               "compress": "jpeg", "jpeg_quality": QUALITY, "photometric": "ycbcr", "tiled": True,
               "blockxsize": 512, "blockysize": 512}
    partial = path + ".part"
    with rasterio.open(partial, "w", **profile) as out:
        out.write(mosaic)
    os.replace(partial, path)
    os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    record = {
        "file": name + ".tif",
        "source": SOURCE,
        "service": service,
        "layer": layer,
        "year": int(YEARLY.match(layer).group(1)) if YEARLY.match(layer) else None,
        "fetched": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "area": item["area"],
        "why": AREAS[item["area"]]["why"],
        "crs": "EPSG:%d" % RD_NEW,
        "bounds_west_south_east_north": list(AREAS[item["area"]]["bounds"]),
        "cell_m": item["cell"],
        "width": width,
        "height": height,
        "made": "tiles laid side by side, not resampled; JPEG quality %d inside the GeoTIFF" % QUALITY,
        "tiles": records,
        "blank_tiles": len(blank),
        "bytes": os.path.getsize(path),
        "sha256": sha256(path),
    }
    writeOnce(path + ".json", (json.dumps(record, indent=2) + "\n").encode("utf-8"))
    outside = ", %d blank tiles (outside the photograph)" % len(blank) if blank else ""
    print("  wrote   %s, %d x %d, %.1f MB%s" % (name + ".tif", width, height, record["bytes"] / 1e6, outside))


def fetchedLayers(rawDir):
    """The year of the files that are there already, None when there are none"""
    years = set()
    for name in sorted(os.listdir(rawDir)) if os.path.isdir(rawDir) else []:
        if name.endswith(".tif.json"):
            year = json.load(open(os.path.join(rawDir, name))).get("year")
            if year:
                years.add(year)
    if len(years) > 1:
        raise RuntimeError("raw/aerial/ holds photographs of %s; they should be of one year" % sorted(years))
    return years.pop() if years else None


def verify(rawDir):
    names = sorted(os.listdir(rawDir)) if os.path.isdir(rawDir) else []
    sidecars = [f for f in names if f.endswith(".tif.json")]
    if not any(f.endswith(".tif") or f.endswith(".tif.json") for f in names):
        print("Nothing to verify in %s" % rawDir)
        return True
    good = True
    for name in names:
        if name.endswith(".tif") and name + ".json" not in sidecars:
            print("  NO RECORD %s" % name)
            good = False
    for name in sidecars:
        record = json.load(open(os.path.join(rawDir, name)))
        path = os.path.join(rawDir, record["file"])
        if not os.path.exists(path):
            print("  MISSING   %s" % record["file"])
            good = False
            continue
        same = sha256(path) == record["sha256"]
        good = good and same
        print("  %-9s %s" % ("ok" if same else "CHANGED", record["file"]))
    return good


# ---------------------------------------------------------------- previews

def drawPreviews(rawDir, outDir):
    """Every photograph with the houses of data/houses.json on it: they must stand on their roofs"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    os.makedirs(outDir, exist_ok=True)
    houses = json.load(open(HOUSES))["houses"] if os.path.exists(HOUSES) else []
    written = []
    for name in sorted(os.listdir(rawDir)) if os.path.isdir(rawDir) else []:
        if not name.endswith(".tif"):
            continue
        with rasterio.open(os.path.join(rawDir, name)) as source:
            step = max(1, int(np.ceil(max(source.width, source.height) / 3000.0)))
            picture = source.read(out_shape=(3, source.height // step, source.width // step))
            west, south, east, north = source.bounds
        figure, axis = plt.subplots(figsize=(16, 16.0 * (north - south) / (east - west)), dpi=150)
        axis.imshow(np.moveaxis(picture, 0, -1), extent=(west, east, south, north))
        inside = [h for h in houses if west <= h["x"] <= east and south <= h["y"] <= north]
        if inside:
            axis.plot([h["x"] for h in inside], [h["y"] for h in inside], linestyle="none", marker="+",
                      markersize=5, markeredgewidth=0.6, color="#ffe000")
        axis.set_title("%s: the aerial photograph, with the houses of data/houses.json as yellow crosses.\n"
                       "Source: Beeldmateriaal.nl (CC BY 4.0)" % name, fontsize=10)
        axis.set_xlabel("RD east [m]")
        axis.set_ylabel("RD north [m]")
        out = os.path.join(outDir, name[:-4] + ".png")
        figure.savefig(out, bbox_inches="tight")
        plt.close(figure)
        written.append(out)
        if name.startswith("park") and inside:
            # The middle of the park, large: here a shift of a few metres shows
            figure, axis = plt.subplots(figsize=(14, 14), dpi=150)
            with rasterio.open(os.path.join(rawDir, name)) as source:
                window = rasterio.windows.from_bounds(118650, 574750, 118950, 575050, source.transform)
                detail = source.read(window=window)
            axis.imshow(np.moveaxis(detail, 0, -1), extent=(118650, 118950, 574750, 575050))
            near = [h for h in inside if 118650 <= h["x"] <= 118950 and 574750 <= h["y"] <= 575050]
            axis.plot([h["x"] for h in near], [h["y"] for h in near], linestyle="none", marker="+", markersize=12,
                      markeredgewidth=1.2, color="#ffe000")
            axis.set_title("Detail of %s around the Reception: every yellow cross must lie on a roof" % name,
                           fontsize=10)
            out = os.path.join(outDir, name[:-4] + "_detail.png")
            figure.savefig(out, bbox_inches="tight")
            plt.close(figure)
            written.append(out)
    return written


# ---------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description="Fetch the aerial photograph from PDOK into raw/aerial/, once.")
    parser.add_argument("--dry-run", action="store_true", help="show the requests; fetch nothing but the description")
    parser.add_argument("--layers", action="store_true", help="list the photographs the service offers")
    parser.add_argument("--layer", metavar="NAME", help="a year's mosaic, such as 2025_orthoHR (default: the newest)")
    parser.add_argument("--preview-only", action="store_true", help="only draw the previews of what is in raw/aerial/")
    parser.add_argument("--verify", action="store_true", help="check the raw files against their checksums")
    parser.add_argument("--only", nargs="+", metavar="NAME", help="fetch only these (names from the list below)")
    parser.add_argument("--service", default=SERVICE_URL, help="WMS address (default: %(default)s)")
    parser.add_argument("--raw-dir", default=RAW_DIR)
    parser.add_argument("--preview-dir", default=PREVIEW_DIR)
    parser.add_argument("--no-preview", action="store_true")
    arguments = parser.parse_args()

    if arguments.verify:
        return 0 if verify(arguments.raw_dir) else 1
    if arguments.preview_only:
        for path in drawPreviews(arguments.raw_dir, arguments.preview_dir):
            print("  preview %s" % path)
        return 0

    chosen = DOWNLOADS
    if arguments.only:
        names = {item["name"] for item in DOWNLOADS}
        unknown = sorted(set(arguments.only) - names)
        if unknown:
            parser.error("unknown names %s; choose from %s" % (", ".join(unknown), ", ".join(sorted(names))))
        chosen = [item for item in DOWNLOADS if item["name"] in arguments.only]

    def complete(item):
        path = os.path.join(arguments.raw_dir, item["name"] + ".tif")
        return os.path.exists(path) and os.path.exists(path + ".json")

    missing = [item for item in chosen if not complete(item)]
    if not missing and not arguments.layers and not arguments.dry_run:
        print("Everything asked for is already in %s" % arguments.raw_dir)
    else:
        print("Reading the service description from %s" % arguments.service)
        body = fetch(arguments.service + "?" + urllib.parse.urlencode({"SERVICE": "WMS", "REQUEST": "GetCapabilities"}))
        described = readCapabilities(body)
        if arguments.layers:
            for name in sorted(described["layers"]):
                print("  %-28s %s" % (name, described["layers"][name]))
            return 0
        pictureFormat = chooseFormat(described["formats"])
        side = min([TILE] + list(described["limits"].values()))
        have = fetchedLayers(arguments.raw_dir)
        if arguments.layer:
            match = YEARLY.match(arguments.layer)
            if match is None or not any(arguments.layer.lower() == name.lower() for name in described["layers"]):
                parser.error("%s is not a year's mosaic of the service; see --layers" % arguments.layer)
            year = int(match.group(1))
        else:
            year = have if have else newestYear(described["layers"])
        if have and year != have:
            raise RuntimeError("raw/aerial/ holds the photograph of %d; all files should be of one year. Ask for "
                               "that year, or move raw/aerial/ away by hand first." % have)
        print("Photograph of %d, as %s, in tiles of at most %d pixels a side" % (year, pictureFormat, side))
        print("Files:")
        for item in chosen:
            width, height = gridSize(item)
            layer = layerFor(described["layers"], year, item["mosaic"])
            print("  %-16s %-14s %g m cells, %d x %d, %d tiles" % (item["name"], layer, item["cell"], width, height,
                                                                    len(tiles(item, side))))
        if arguments.dry_run:
            for item in chosen:
                layer = layerFor(described["layers"], year, item["mosaic"])
                first = mapUrl(item, tiles(item, side)[0], layer, pictureFormat, arguments.service)
                print("  %s, first tile:\n    %s" % (item["name"], first))
            return 0
        os.makedirs(os.path.join(arguments.raw_dir, "service"), exist_ok=True)
        description = os.path.join(arguments.raw_dir, "service",
                                   "GetCapabilities_%s.xml" % datetime.date.today().isoformat())
        if not os.path.exists(description):
            writeOnce(description, body)
        for item in chosen:
            download(item, layerFor(described["layers"], year, item["mosaic"]), pictureFormat, side,
                     arguments.service, arguments.raw_dir)

    if not arguments.no_preview:
        for path in drawPreviews(arguments.raw_dir, arguments.preview_dir):
            print("  preview %s" % path)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print("ERROR: %s" % error)
        sys.exit(1)
