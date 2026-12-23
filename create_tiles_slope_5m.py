# -*- coding: utf-8 -*-
"""
Erzeugt XYZ-PNG-Kacheln (256 x 256) aus dem neu berechneten
5-m-Hangneigungs-Klassenraster.

Quelle:
  D:\Allgaeu_Karte\mapterhorn_slope_prototype\allgaeu_work\
  allgaeu_extended_slope_5m_classes.tif

Ziel:
  D:\GitHub\allgaeu-snowsurf-map\tiles_slope_5m

Die Quelldatei wird nicht veraendert. Klasse 0 (<10 Grad) und NoData
werden in den PNG-Kacheln transparent dargestellt.
"""

from pathlib import Path
import math
import sys

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import calculate_default_transform, reproject, transform_bounds
from rasterio.windows import from_bounds
from PIL import Image


SOURCE = Path(
    r"D:\Allgaeu_Karte\mapterhorn_slope_prototype\allgaeu_work"
    r"\allgaeu_extended_slope_5m_classes.tif"
)
OUTPUT = Path(r"D:\GitHub\allgaeu-snowsurf-map\tiles_slope_5m")

MIN_ZOOM = 8
MAX_ZOOM = 17
TILE_SIZE = 256
WEB_MERCATOR_LIMIT = 20037508.342789244
WEB_MERCATOR_CRS = "EPSG:3857"
TEMP_WARPED = OUTPUT.parent / "_slope_5m_temp_3857.tif"

# Farbklassen wie im berechneten Mapterhorn-Klassenraster.
# Klasse 0 (<10 Grad) und 255 (NoData) bleiben transparent.
PALETTE = {
    1: (225, 245, 220),
    2: (190, 225, 155),
    3: (55, 125, 55),
    4: (245, 210, 65),
    5: (225, 45, 40),
    6: (185, 25, 25),
    7: (115, 10, 15),
    8: (45, 0, 5),
}


def tile_x(lon_or_x, zoom):
    n = 2 ** zoom
    return int(math.floor((lon_or_x + WEB_MERCATOR_LIMIT) /
                          (2 * WEB_MERCATOR_LIMIT) * n))


def tile_y(y_mercator, zoom):
    n = 2 ** zoom
    return int(math.floor((WEB_MERCATOR_LIMIT - y_mercator) /
                          (2 * WEB_MERCATOR_LIMIT) * n))


def tile_bounds_xyz(x, y, zoom):
    n = 2 ** zoom
    span = 2 * WEB_MERCATOR_LIMIT / n
    left = -WEB_MERCATOR_LIMIT + x * span
    right = left + span
    top = WEB_MERCATOR_LIMIT - y * span
    bottom = top - span
    return left, bottom, right, top


def main():
    if not SOURCE.exists():
        raise FileNotFoundError(f"Quelldatei nicht gefunden: {SOURCE}")

    OUTPUT.mkdir(parents=True, exist_ok=True)

    print("[1/3] Pruefe Quelldaten und berechne Web-Mercator-Zielraster ...")
    with rasterio.open(SOURCE) as src:
        if src.crs is None:
            raise RuntimeError("Das Quellraster besitzt kein CRS.")
        bounds_3857 = transform_bounds(
            src.crs, WEB_MERCATOR_CRS, *src.bounds, densify_pts=21
        )
        dst_transform, dst_width, dst_height = calculate_default_transform(
            src.crs,
            WEB_MERCATOR_CRS,
            src.width,
            src.height,
            *src.bounds,
            resolution=5.0,
        )
        profile = {
            "driver": "GTiff",
            "width": dst_width,
            "height": dst_height,
            "count": 1,
            "dtype": "uint8",
            "crs": WEB_MERCATOR_CRS,
            "transform": dst_transform,
            "nodata": 255,
            "compress": "LZW",
            "tiled": True,
            "blockxsize": 512,
            "blockysize": 512,
        }

        print(f"  Quelle: {src.width} x {src.height}, {src.crs}")
        print(f"  Zielraster: {dst_width} x {dst_height}, {WEB_MERCATOR_CRS}")
        print(f"  Kachelordner: {OUTPUT}")

        print("[2/3] Reprojiziere das Klassenraster einmalig nach EPSG:3857 ...")
        with rasterio.open(TEMP_WARPED, "w", **profile) as dst:
            reproject(
                source=rasterio.band(src, 1),
                destination=rasterio.band(dst, 1),
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=255,
                dst_transform=dst_transform,
                dst_crs=WEB_MERCATOR_CRS,
                dst_nodata=255,
                resampling=Resampling.nearest,
                num_threads=4,
                init_dest_nodata=True,
            )

    print("[3/3] Erzeuge XYZ-PNG-Kacheln ...")
    total_tiles = 0

    with rasterio.open(TEMP_WARPED) as warped:
        left, bottom, right, top = bounds_3857

        for zoom in range(MIN_ZOOM, MAX_ZOOM + 1):
            n = 2 ** zoom
            x_min = max(0, tile_x(left, zoom))
            x_max = min(n - 1, tile_x(right, zoom))
            y_min = max(0, tile_y(top, zoom))
            y_max = min(n - 1, tile_y(bottom, zoom))

            zoom_dir = OUTPUT / str(zoom)
            zoom_dir.mkdir(parents=True, exist_ok=True)

            zoom_count = 0
            for y in range(y_min, y_max + 1):
                for x in range(x_min, x_max + 1):
                    bounds = tile_bounds_xyz(x, y, zoom)
                    window = from_bounds(*bounds, transform=warped.transform)

                    # Read directly into 256x256; nearest keeps discrete classes.
                    data = warped.read(
                        1,
                        window=window,
                        out_shape=(TILE_SIZE, TILE_SIZE),
                        boundless=True,
                        fill_value=255,
                        resampling=Resampling.nearest,
                    )

                    rgba = np.zeros((TILE_SIZE, TILE_SIZE, 4), dtype=np.uint8)
                    for class_value, rgb in PALETTE.items():
                        mask = data == class_value
                        rgba[mask, 0] = rgb[0]
                        rgba[mask, 1] = rgb[1]
                        rgba[mask, 2] = rgb[2]
                        rgba[mask, 3] = 255

                    # class 0 (<10 degrees) and 255 (NoData) stay transparent.
                    tile_path = zoom_dir / str(x) / f"{y}.png"
                    tile_path.parent.mkdir(parents=True, exist_ok=True)
                    Image.fromarray(rgba, mode="RGBA").save(
                        tile_path, format="PNG", optimize=True
                    )
                    zoom_count += 1

            total_tiles += zoom_count
            print(f"  Zoom {zoom}: {zoom_count:,} Kacheln".replace(",", "."))

    # Remove temporary warped raster only after successful tile generation.
    try:
        TEMP_WARPED.unlink()
    except OSError:
        print(f"Hinweis: temporaere Datei konnte nicht geloescht werden: {TEMP_WARPED}")

    print()
    print("Fertig!")
    print(f"  Erzeugte Kacheln: {total_tiles:,}".replace(",", "."))
    print(f"  Ausgabe: {OUTPUT}")
    print("  Klasse 0 (<10 Grad) und NoData sind transparent.")
    print("  Das 1-m-Verzeichnis tiles_extended wurde nicht veraendert.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print()
        print(f"FEHLER: {exc}", file=sys.stderr)
        raise
