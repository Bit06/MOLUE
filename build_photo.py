"""Real colours for the land: satellite images and the country around the route.

    python build_photo.py        # run once, after build_geo.py; needs the internet

Images: Sentinel-2 cloudless 2016 by EOX IT Services GmbH (contains modified Copernicus
Sentinel data 2016), CC BY 4.0. The 2016 edition is used because it is free to reuse with
credit; most later editions forbid commercial use. So towns look as they did in 2016.

Writes to web/data/photo/:
    wide.jpg   about 1,100 km across, so the land carries on past the edge of the view
    mid.jpg    the area the detailed terrain covers
    13_X_Y.jpg sharp squares along the road, loaded as the camera nears them
and web/data/wide.bin, rough terrain to match wide.jpg.
"""
from __future__ import annotations

import io
import json
import math
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

from build_geo import (CACHE, EAST, KX, KY, LAT0, LON0, NORTH, OUT, SOUTH, WEST, fetch, road, save,
                       tile_of)

URL = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg"
DEM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
PHOTO = OUT / "photo"
CX, CY, HALF, WIDE_GRID = 50_000.0, 88_000.0, 560_000.0, 4_000.0
SHARP, NEAR = 13, 4_500.0         # tile level of the sharp squares, and how close to the road


def tone(a):
    """The images are dark and hazy. One curve for all of them, so they match where they meet."""
    a = np.clip((np.asarray(a, np.float32) - 14) / 190, 0, 1) ** 0.82
    a = a * np.float32([0.93, 1.0, 0.86])
    grey = a.mean(-1, keepdims=True)
    return (np.clip(grey + (a - grey) * 1.08, 0, 1) * 255).round().astype(np.uint8)


def tiles(z, west, south, east, north, url, ext, convert):
    x0, y0 = tile_of(west, north, z)
    x1, y1 = tile_of(east, south, z)
    x0, y0, x1, y1 = x0 - 1, y0 - 1, x1 + 1, y1 + 1
    jobs = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    print(f"level {z}: {len(jobs)} tiles", flush=True)
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda t: fetch(url.format(z=z, x=t[0], y=t[1]), f"{ext}_{z}_{t[0]}_{t[1]}"), jobs))
    first = convert(got[0])
    big = np.zeros(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256, *first.shape[2:]), np.float32)
    for (x, y), body in zip(jobs, got):
        big[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = convert(body)
    return big, x0, y0


def sample(big, x0, y0, z, x, y):
    """Values at local metres, for a grid given by its columns x and its rows y."""
    n = 2 ** z * 256
    px = (x / KX + LON0 + 180) / 360 * n - x0 * 256 - 0.5
    py = (1 - np.arcsinh(np.tan(np.radians(y / KY + LAT0))) / math.pi) / 2 * n - y0 * 256 - 0.5
    i, j = np.floor(py).astype(int), np.floor(px).astype(int)
    fy, fx = (py - i)[:, None], (px - j)[None, :]
    if big.ndim == 3:
        fy, fx = fy[..., None], fx[..., None]
    a, b = big[i], big[i + 1]
    return (a[:, j] * (1 - fx) + a[:, j + 1] * fx) * (1 - fy) + (b[:, j] * (1 - fx) + b[:, j + 1] * fx) * fy


def rgb(body):
    return np.asarray(Image.open(io.BytesIO(body)).convert("RGB"), np.float32)


def metres(body):
    a = rgb(body)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


def picture(name, z, west, south, east, north, w, h, quality):
    big, x0, y0 = tiles(z, west, south, east, north, URL, "photo", rgb)
    x = west + (np.arange(w) + 0.5) * (east - west) / w
    y = north - (np.arange(h) + 0.5) * (north - south) / h
    out = tone(sample(big, x0, y0, z, x, y)).astype(np.float32)
    # Out at sea the images end in a hard grey band, so open water is painted one colour by depth.
    dem, x0, y0 = tiles(7, west, south, east, north, DEM, "wide_dem", metres)
    deep = np.clip(-sample(dem, x0, y0, 7, x, y)[..., None] / 1500, 0, 1) ** 0.5
    wet = np.clip(deep * 22 - 1.2, 0, 1)
    out = out * (1 - wet) + wet * (np.float32([44, 98, 118]) * (1 - deep) + np.float32([17, 52, 82]) * deep)
    Image.fromarray(out.round().astype(np.uint8)).save(PHOTO / name, quality=quality, progressive=True)
    print(name, f"{(PHOTO / name).stat().st_size / 1e6:.2f} MB", flush=True)


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    PHOTO.mkdir(parents=True, exist_ok=True)
    box = (CX - HALF, CY - HALF, CX + HALF, CY + HALF)
    picture("wide.jpg", 8, *box, 2048, 2048, 82)
    big, x0, y0 = tiles(7, *box, DEM, "wide_dem", metres)
    line = np.arange(-HALF, HALF + 1, WIDE_GRID)
    grid = np.maximum(sample(big, x0, y0, 7, CX + line, CY + line), 0)
    save("wide.bin", np.round(grid), np.int16)
    picture("mid.jpg", 11, WEST, SOUTH, EAST, NORTH, 2048, 2958, 80)

    _, _, rx, ry = road()
    want = {tile_of(x + a, y + b, SHARP) for x, y in zip(rx[::20], ry[::20])
            for a in (-NEAR, 0, NEAR) for b in (-NEAR, 0, NEAR)}
    print(f"{len(want)} sharp squares", flush=True)

    def sharp(t):
        out = Image.new("RGB", (512, 512))
        for a in (0, 1):
            for b in (0, 1):
                z, x, y = SHARP + 1, 2 * t[0] + a, 2 * t[1] + b
                out.paste(Image.open(io.BytesIO(fetch(URL.format(z=z, x=x, y=y), f"photo_{z}_{x}_{y}"))).convert("RGB"),
                          (256 * a, 256 * b))
        Image.fromarray(tone(out)).save(PHOTO / f"{SHARP}_{t[0]}_{t[1]}.jpg", quality=80)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(sharp, sorted(want)))
    (OUT / "photo.json").write_text(json.dumps({
        "wide": {"cx": CX, "cy": CY, "half": HALF, "grid": WIDE_GRID, "n": len(line)},
        "level": SHARP, "tiles": sorted(want)}, separators=(",", ":")))
    print("total", f"{sum(p.stat().st_size for p in PHOTO.iterdir()) / 1e6:.1f} MB")
