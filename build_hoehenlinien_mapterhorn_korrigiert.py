#!/usr/bin/env python3
# Erstellt 100-m-Hoehenlinien aus den oeffentlichen Mapterhorn-Terrarium-Kacheln.
# Ausgabe: hoehenlinien_100m.geojson im selben Ordner wie dieses Skript.

from __future__ import annotations

import concurrent.futures
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

# ------------------------- Einstellungen -------------------------
# Erweiterter Allgaeu-Ausschnitt des SnowSurfMap-Projekts (WGS84)
WEST, SOUTH, EAST, NORTH = 9.852793, 47.270127, 10.714689, 47.767112

# Zoom 14 entspricht in dieser Region ca. 3-4 m pro Pixel.
# Fuer 100-m-Hoehenlinien ist das ein guter Kompromiss aus Detail und Downloadmenge.
ZOOM = 14
TILE_SIZE = 512
CONTOUR_INTERVAL_M = 100
SIMPLIFY_METERS = 2.0
MAX_WORKERS = 10
TILE_URL = "https://tiles.mapterhorn.com/{z}/{x}/{y}.webp"
OUTPUT_NAME = "hoehenlinien_100m.geojson"

# ---------------------------------------------------------------


def ensure_packages():
    packages = {
        "requests": "requests",
        "PIL": "Pillow",
        "numpy": "numpy",
        "contourpy": "contourpy",
        "shapely": "shapely",
    }
    missing = []
    for module, package in packages.items():
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    if missing:
        print("Installiere benoetigte Python-Pakete: " + ", ".join(missing))
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", *missing])


ensure_packages()

import numpy as np
import requests
from PIL import Image
from contourpy import contour_generator
from shapely.geometry import LineString, MultiLineString, box
from shapely.ops import linemerge, transform, unary_union


RADIUS = 6378137.0
BBOX_GEOM = box(WEST, SOUTH, EAST, NORTH)


def lon_to_tile_x(lon: float, z: int) -> float:
    return (lon + 180.0) / 360.0 * (2 ** z)


def lat_to_tile_y(lat: float, z: int) -> float:
    lat_rad = math.radians(lat)
    return (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * (2 ** z)


def tile_pixel_to_lonlat(tile_x: int, tile_y: int, col: float, row: float, z: int):
    world = TILE_SIZE * (2 ** z)
    px = tile_x * TILE_SIZE + col
    py = tile_y * TILE_SIZE + row
    lon = px / world * 360.0 - 180.0
    n = math.pi * (1.0 - 2.0 * py / world)
    lat = math.degrees(math.atan(math.sinh(n)))
    return lon, lat


def lonlat_to_mercator(x, y, z=None):
    # Shapely transform may call this with scalars or coordinate arrays.
    return RADIUS * np.radians(x), RADIUS * np.log(np.tan(np.pi / 4.0 + np.radians(y) / 2.0))


def mercator_to_lonlat(x, y, z=None):
    lon = np.degrees(x / RADIUS)
    lat = np.degrees(2.0 * np.arctan(np.exp(y / RADIUS)) - np.pi / 2.0)
    return lon, lat


def required_tiles():
    n = 2 ** ZOOM
    x_min = math.floor(lon_to_tile_x(WEST, ZOOM))
    x_max = math.floor(lon_to_tile_x(EAST, ZOOM))
    y_min = math.floor(lat_to_tile_y(NORTH, ZOOM))
    y_max = math.floor(lat_to_tile_y(SOUTH, ZOOM))
    return [(x, y) for y in range(y_min, y_max + 1) for x in range(x_min, x_max + 1)]


_thread_local = threading.local()


def get_session():
    if not hasattr(_thread_local, "session"):
        s = requests.Session()
        s.headers.update({"User-Agent": "SnowSurfMap-Allgaeu-contour-builder/1.0"})
        _thread_local.session = s
    return _thread_local.session


def download_tile(args):
    x, y, cache_dir = args
    path = cache_dir / f"{ZOOM}_{x}_{y}.webp"
    if path.exists() and path.stat().st_size > 100:
        return x, y, path, None

    url = TILE_URL.format(z=ZOOM, x=x, y=y)
    last_error = None
    for attempt in range(4):
        try:
            response = get_session().get(url, timeout=45)
            if response.status_code == 404:
                raise RuntimeError(f"Tile nicht vorhanden (HTTP 404): z={ZOOM}, x={x}, y={y}")
            response.raise_for_status()
            if not response.content:
                raise RuntimeError("Leere Antwort vom Mapterhorn-Server")
            path.write_bytes(response.content)
            return x, y, path, None
        except Exception as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    return x, y, path, str(last_error)


def read_elevation(path: Path):
    with Image.open(path) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.float32)
    if rgb.shape[:2] != (TILE_SIZE, TILE_SIZE):
        raise RuntimeError(f"Unerwartete Tile-Groesse {rgb.shape[1]}x{rgb.shape[0]} in {path.name}; erwartet 512x512")
    # Mapterhorn nutzt Terrarium: R*256 + G + B/256 - 32768 m
    return rgb[:, :, 0] * 256.0 + rgb[:, :, 1] + rgb[:, :, 2] / 256.0 - 32768.0


def line_to_bbox(line):
    if line.is_empty or line.length == 0:
        return None
    clipped = line.intersection(BBOX_GEOM)
    if clipped.is_empty:
        return None
    projected = transform(lonlat_to_mercator, clipped)
    projected = projected.simplify(SIMPLIFY_METERS, preserve_topology=True)
    result = transform(mercator_to_lonlat, projected)
    if result.is_empty:
        return None
    return result


def collect_lines_for_tile(x: int, y: int, elevation: np.ndarray, by_level: dict):
    minimum = float(np.nanmin(elevation))
    maximum = float(np.nanmax(elevation))
    first = math.ceil(minimum / CONTOUR_INTERVAL_M) * CONTOUR_INTERVAL_M
    last = math.floor(maximum / CONTOUR_INTERVAL_M) * CONTOUR_INTERVAL_M
    if first > last:
        return

    cg = contour_generator(x=np.arange(TILE_SIZE, dtype=np.float32),
                           y=np.arange(TILE_SIZE, dtype=np.float32),
                           z=elevation,
                           line_type="Separate")
    for level in range(first, last + 1, CONTOUR_INTERVAL_M):
        for coords in cg.lines(float(level)):
            if len(coords) < 2:
                continue
            # contourpy liefert die Koordinaten als (x, y) = (Spalte, Zeile).
            # Diese Reihenfolge muss unverändert in die Tile-Pixelkoordinaten gehen.
            lonlat = [tile_pixel_to_lonlat(x, y, float(col), float(row), ZOOM)
                      for col, row in coords]
            line = LineString(lonlat)
            clipped = line_to_bbox(line)
            if clipped is None:
                continue
            geoms = list(clipped.geoms) if hasattr(clipped, "geoms") else [clipped]
            for geom in geoms:
                if isinstance(geom, LineString) and len(geom.coords) >= 2 and geom.length > 0:
                    by_level.setdefault(level, []).append(geom)


def main():
    script_dir = Path(__file__).resolve().parent
    output_path = script_dir / OUTPUT_NAME
    cache_dir = Path(tempfile.gettempdir()) / f"mapterhorn_allgaeu_contour_tiles_z{ZOOM}"
    cache_dir.mkdir(parents=True, exist_ok=True)

    tiles = required_tiles()
    print("SnowSurfMap Allgaeu - Mapterhorn-Hoehenlinien")
    print(f"Gebiet: {WEST}, {SOUTH}, {EAST}, {NORTH}")
    print(f"Zoomstufe: {ZOOM} | Hoehenlinienabstand: {CONTOUR_INTERVAL_M} m")
    print(f"Zu ladende Kacheln: {len(tiles)} (512 x 512 Pixel)")
    print("Die Kacheln werden aus dem oeffentlichen Mapterhorn-Dienst geladen.")
    print("Bereits geladene Kacheln im Temp-Ordner werden bei erneutem Start wiederverwendet.\n")

    errors = []
    jobs = [(x, y, cache_dir) for x, y in tiles]
    completed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(download_tile, job) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            x, y, path, error = future.result()
            completed += 1
            if error:
                errors.append((x, y, error))
            if completed % 25 == 0 or completed == len(tiles):
                print(f"Download: {completed}/{len(tiles)}", end="\r", flush=True)

    print()
    if errors:
        print(f"FEHLER: {len(errors)} Kacheln konnten nicht geladen werden. Es wird keine unvollstaendige GeoJSON erzeugt.")
        for x, y, error in errors[:12]:
            print(f"  z={ZOOM} x={x} y={y}: {error}")
        print("Starte das Skript spaeter erneut; bereits geladene Kacheln bleiben im Temp-Cache.")
        raise SystemExit(1)

    by_level = {}
    for index, (x, y) in enumerate(tiles, start=1):
        tile_path = cache_dir / f"{ZOOM}_{x}_{y}.webp"
        try:
            elevation = read_elevation(tile_path)
            collect_lines_for_tile(x, y, elevation, by_level)
        except Exception as exc:
            raise RuntimeError(f"Fehler beim Verarbeiten von z={ZOOM}, x={x}, y={y}: {exc}") from exc
        if index % 20 == 0 or index == len(tiles):
            print(f"Konturen berechnet: {index}/{len(tiles)}", end="\r", flush=True)

    print("\nFuehre Linien je Hoehenstufe zusammen ...")
    features = []
    for level in sorted(by_level):
        parts = by_level[level]
        if not parts:
            continue
        unioned = unary_union(parts)
        merged = unioned if isinstance(unioned, LineString) else linemerge(unioned)
        if isinstance(merged, LineString):
            lines = [merged]
        elif isinstance(merged, MultiLineString):
            lines = list(merged.geoms)
        elif hasattr(merged, "geoms"):
            lines = [g for g in merged.geoms if isinstance(g, LineString)]
        else:
            lines = []
        lines = [g for g in lines if len(g.coords) >= 2 and g.length > 0]
        if not lines:
            continue
        features.append({
            "type": "Feature",
            "properties": {"elevation_m": int(level)},
            "geometry": {
                "type": "MultiLineString",
                "coordinates": [[list(coord[:2]) for coord in line.coords] for line in lines]
            }
        })
        print(f"  {level:4d} m: {len(lines)} Linien")

    feature_collection = {
        "type": "FeatureCollection",
        "name": "Mapterhorn-Hoehenlinien-100m-Allgaeu",
        "metadata": {
            "source": "Mapterhorn Terrain, Terrarium-encoded elevation tiles",
            "source_url": "https://tiles.mapterhorn.com/{z}/{x}/{y}.webp",
            "attribution": "Elevation data: Mapterhorn (https://mapterhorn.com/attribution)",
            "contour_interval_m": CONTOUR_INTERVAL_M,
            "tile_zoom": ZOOM,
            "tile_size": TILE_SIZE,
            "bbox_wgs84": [WEST, SOUTH, EAST, NORTH],
            "simplify_tolerance_m": SIMPLIFY_METERS
        },
        "features": features
    }

    with output_path.open("w", encoding="utf-8") as f:
        json.dump(feature_collection, f, ensure_ascii=False, separators=(",", ":"))

    size_mb = output_path.stat().st_size / (1024 * 1024)
    print("\nFERTIG!")
    print(f"Datei: {output_path}")
    print(f"Hoehenstufen: {len(features)}")
    print(f"Dateigroesse: {size_mb:.2f} MB")
    print("\nDie GeoJSON-Datei liegt neben diesem Skript. Bitte noch nicht ins Repository kopieren;")
    print("ich passe im naechsten Schritt deine beiden Karten-Dateien daran an.")


if __name__ == "__main__":
    main()
