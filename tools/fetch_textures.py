#!/usr/bin/env python3
# Slufter3D - downloads photographs of sand and of dry grass, seen from close by, from Poly Haven, once,
# into raw/textures/, and draws a preview of each
# Author: Jan de Kort
# Created: 2026-12-26
#
# Usage: python3 tools/fetch_textures.py                 download what is missing, then draw the previews
#        python3 tools/fetch_textures.py --dry-run       show what would be fetched; fetch nothing but the lists
#        python3 tools/fetch_textures.py --list grass    the textures of Poly Haven that could serve as grass
#        python3 tools/fetch_textures.py --grass SLUG    another texture than the script picks (also --sand)
#        python3 tools/fetch_textures.py --verify        check the files in raw/textures/ against their checksums
#
# The aerial photograph has pixels of 25 cm; close by, the ground needs finer detail than that. Poly Haven
# (polyhaven.com) gives away photographed, seamless ground textures under CC0: no rights reserved, no credit
# needed. A texture there has a name of its own, its slug, as in polyhaven.com/a/sand_03. This script fetches
# the colour picture of one texture for each kind of ground, 1024 pixels a side:
#   raw/textures/<kind>_<slug>_1k.jpg      as it came, byte for byte
#   raw/textures/<kind>_<slug>_1k.jpg.json where, when and how it was fetched, what Poly Haven says of it
#                                           (its makers, its size on the ground) and its checksums
# Raw data is written once and never changed: a kind of ground that has its file is skipped. To try another
# texture for a kind, move the old file and its record away by hand first.
# The previews go to build/preview/textures/; they are checks, not data.
#
# Needs: pillow for the previews (pip install pillow)
import argparse
import datetime
import hashlib
import json
import os
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RAW_DIR = os.path.join(ROOT, "raw", "textures")
PREVIEW_DIR = os.path.join(ROOT, "build", "preview", "textures")

API = "https://api.polyhaven.com"
USER_AGENT = "slufter3d-fetch-textures/1.0"     # Poly Haven asks every program to say who it is
TIMEOUT = 120.0          # per request [s]
RETRIES = 3
RESOLUTION = "1k"
COLOUR_MAPS = ["Diffuse", "diffuse", "Color", "color", "diff", "col"]   # how the colour picture may be named

SOURCE = {
    "library": "Poly Haven, https://polyhaven.com",
    "licence": "CC0 1.0",
    "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
}

# The kinds of ground. slug: the texture to take. --list shows the others of the library that have all of the
# tags "all", those with the most of the tags "some" first; what people made (paving, walls) is left out.
# withered_grass: brittle, sun-bleached blades in brown and tan, as the dunes are early in spring.
KINDS = {
    "sand": {"slug": "sand_03", "all": ["sand"], "some": ["beach", "fine", "dune", "coast"],
             "why": "Bare, fine sand: the paths and blowouts of the dunes, and the beach."},
    "grass": {"slug": "withered_grass", "all": ["grass"], "some": ["dry", "dead grass", "dry grass", "weathered"],
              "why": "Rough, dry grass seen from above: the ground between the tufts of marram."},
}
MAN_MADE = "man made"    # a category of Poly Haven: no ground of the dunes


# ---------------------------------------------------------------- requests

def get(url):
    """The body of the response to a GET request, retried on network errors"""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            body = error.read()
            raise RuntimeError("HTTP %d from %s\n%s" % (error.code, url, body[:1000].decode("utf-8", "replace")))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == RETRIES:
                raise RuntimeError("Could not reach %s after %d attempts: %s" % (url, RETRIES, error))
            print("    network error (%s), retrying in %d s" % (error, 5 * attempt))
            time.sleep(5 * attempt)
    raise RuntimeError("unreachable")


def getJson(url):
    body = get(url)
    try:
        return json.loads(body)
    except ValueError:
        raise RuntimeError("%s did not answer with JSON:\n%s" % (url, body[:500].decode("utf-8", "replace")))


def library(api):
    """Every texture of Poly Haven: slug -> what it says of it"""
    textures = getJson(api + "/assets?" + urllib.parse.urlencode({"t": "textures"}))
    if not isinstance(textures, dict) or not textures:
        raise RuntimeError("%s/assets gave no list of textures" % api)
    return textures


def words(entry):
    """The tags and categories of a texture, in lower case"""
    return {str(word).lower() for word in list(entry.get("tags") or []) + list(entry.get("categories") or [])}


def candidates(textures, kind):
    """The textures that could serve as a kind of ground, the likeliest first: (tags matched, slug)"""
    wanted = KINDS[kind]
    found = []
    for slug, entry in textures.items():
        have = words(entry)
        if all(word in have for word in wanted["all"]) and MAN_MADE not in have:
            found.append((sum(1 for word in wanted["some"] if word in have), slug))
    return sorted(found, key=lambda item: (-item[0], item[1]))


def choose(textures, kind, asked):
    slug = asked or KINDS[kind]["slug"]
    if slug is not None:
        if slug not in textures:
            raise RuntimeError("Poly Haven has no texture %s; see --list %s" % (slug, kind))
        return slug
    found = candidates(textures, kind)
    if not found:
        raise RuntimeError("Poly Haven has no texture with the tags %s; give one with --%s SLUG"
                           % (", ".join(KINDS[kind]["all"]), kind))
    return found[0][1]


def colourFile(api, slug):
    """Where the colour picture of a texture is, and what Poly Haven says of the file"""
    files = getJson(api + "/files/" + urllib.parse.quote(slug))
    for name in COLOUR_MAPS:
        sizes = files.get(name)
        if isinstance(sizes, dict) and RESOLUTION in sizes:
            formats = sizes[RESOLUTION]
            for extension in ("jpg", "png"):
                if isinstance(formats.get(extension), dict) and formats[extension].get("url"):
                    return name, extension, formats[extension]
    raise RuntimeError("%s has no colour picture of %s that this script knows; its files are: %s"
                       % (slug, RESOLUTION, ", ".join(sorted(files)) if isinstance(files, dict) else repr(files)[:200]))


# ---------------------------------------------------------------- files

def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def writeOnce(path, body):
    if os.path.exists(path):
        raise RuntimeError("%s exists; raw files are never replaced" % path)
    partial = path + ".part"
    with open(partial, "wb") as handle:
        handle.write(body)
    os.replace(partial, path)
    os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)


def present(rawDir, kind):
    """The record of the texture that is there for a kind of ground, None when there is none"""
    for name in sorted(os.listdir(rawDir)) if os.path.isdir(rawDir) else []:
        if name.startswith(kind + "_") and name.endswith(".json"):
            return json.load(open(os.path.join(rawDir, name)))
    return None


def isPicture(body):
    return body[:3] == b"\xff\xd8\xff" or body[:8] == b"\x89PNG\r\n\x1a\n"


def download(api, kind, slug, rawDir):
    mapName, extension, entry = colourFile(api, slug)
    info = getJson(api + "/info/" + urllib.parse.quote(slug))
    print("  fetch   %s: %s (%s)" % (kind, slug, info.get("name", "")))
    body = get(entry["url"])
    if not isPicture(body):
        raise RuntimeError("%s sent no picture: %s" % (entry["url"], body[:200].decode("utf-8", "replace")))
    if entry.get("md5") and hashlib.md5(body).hexdigest() != entry["md5"]:
        raise RuntimeError("%s: the picture is not the one Poly Haven describes (its MD5 differs); nothing was written"
                           % slug)
    name = "%s_%s_%s.%s" % (kind, slug, RESOLUTION, extension)
    os.makedirs(rawDir, exist_ok=True)
    path = os.path.join(rawDir, name)
    writeOnce(path, body)
    record = {
        "file": name,
        "kind": kind,
        "why": KINDS[kind]["why"],
        "slug": slug,
        "page": "https://polyhaven.com/a/" + slug,
        "source": SOURCE,
        "map": mapName,
        "resolution": RESOLUTION,
        "url": entry["url"],
        "fetched": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "poly_haven_says": info,
        "bytes": len(body),
        "md5": hashlib.md5(body).hexdigest(),
        "sha256": sha256(path),
    }
    writeOnce(path + ".json", (json.dumps(record, indent=2) + "\n").encode("utf-8"))
    print("  wrote   %s, %.1f MB" % (name, len(body) / 1e6))


def verify(rawDir):
    names = sorted(os.listdir(rawDir)) if os.path.isdir(rawDir) else []
    records = [name for name in names if name.endswith(".json")]
    if not names:
        print("Nothing to verify in %s" % rawDir)
        return True
    good = True
    for name in names:
        if not name.endswith(".json") and name + ".json" not in records:
            print("  NO RECORD %s" % name)
            good = False
    for name in records:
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


def drawPreviews(rawDir, outDir):
    """Every texture four times side by side, so that a seam would show"""
    from PIL import Image

    os.makedirs(outDir, exist_ok=True)
    written = []
    for name in sorted(os.listdir(rawDir)) if os.path.isdir(rawDir) else []:
        if name.endswith(".json"):
            continue
        picture = Image.open(os.path.join(rawDir, name)).convert("RGB").resize((512, 512))
        sheet = Image.new("RGB", (1024, 1024))
        for corner in ((0, 0), (512, 0), (0, 512), (512, 512)):
            sheet.paste(picture, corner)
        out = os.path.join(outDir, os.path.splitext(name)[0] + ".png")
        sheet.save(out)
        written.append(out)
    return written


# ---------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description="Fetch ground textures from Poly Haven into raw/textures/, once.")
    parser.add_argument("--dry-run", action="store_true", help="show what would be fetched; fetch only the lists")
    parser.add_argument("--list", choices=sorted(KINDS), metavar="KIND", help="list the textures that could serve: %s"
                        % ", ".join(sorted(KINDS)))
    for kind in sorted(KINDS):
        parser.add_argument("--" + kind, metavar="SLUG", help="the texture to take for %s" % kind)
    parser.add_argument("--verify", action="store_true", help="check the raw files against their checksums")
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--api", default=API, help="address of the library (default: %(default)s)")
    parser.add_argument("--raw-dir", default=RAW_DIR)
    parser.add_argument("--preview-dir", default=PREVIEW_DIR)
    parser.add_argument("--no-preview", action="store_true")
    arguments = parser.parse_args()

    if arguments.verify:
        return 0 if verify(arguments.raw_dir) else 1
    if not arguments.preview_only:
        missing = [kind for kind in sorted(KINDS) if present(arguments.raw_dir, kind) is None]
        for kind in sorted(KINDS):
            record = present(arguments.raw_dir, kind)
            if record is not None:
                print("  skip    %s: %s is there" % (kind, record["file"]))
        if missing or arguments.list:
            print("Reading the list of textures from %s" % arguments.api)
            textures = library(arguments.api)
            if arguments.list:
                for matched, slug in candidates(textures, arguments.list)[:40]:
                    print("  %-34s %d  https://polyhaven.com/a/%s  %s" % (slug, matched, slug,
                                                                         ", ".join(sorted(words(textures[slug])))[:70]))
                return 0
            for kind in missing:
                slug = choose(textures, kind, getattr(arguments, kind))
                if arguments.dry_run:
                    mapName, extension, entry = colourFile(arguments.api, slug)
                    print("  %s: %s, see https://polyhaven.com/a/%s\n    %s" % (kind, slug, slug, entry["url"]))
                else:
                    download(arguments.api, kind, slug, arguments.raw_dir)
        if arguments.dry_run:
            return 0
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
