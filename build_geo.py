"""Turn open map data into the compact files the 3D map loads. Run once; needs the internet.

    python -m pip install pillow
    python build_geo.py

Sources: OpenStreetMap buildings, roads and water (ODbL) through OpenFreeMap tiles, and
Terrain Tiles elevation (Mapzen/AWS open data, mostly SRTM here).

Coordinates are metres: x east and y north of Oshodi terminal.
"""
from __future__ import annotations

import gzip
import io
import json
import math
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).parent
CACHE, OUT = HERE / "data" / "tile_cache", HERE / "web" / "data"
LON0, LAT0 = 3.349, 6.557
KX, KY = 111_320 * math.cos(math.radians(7.35)), 110_574.0
STEP = 20.0                      # metres between road samples
GRID = 150.0                     # metres between terrain samples
WEST, EAST, SOUTH, NORTH = -22_000.0, 122_000.0, -16_000.0, 192_000.0
NEAR_BUILDING, NEAR_ROAD = 420.0, 900.0
ROADS = {"motorway": 0, "trunk": 0, "primary": 1, "secondary": 1, "tertiary": 2, "minor": 3, "service": 4,
         "track": 4}


def xy(lon, lat):
    return (np.asarray(lon) - LON0) * KX, (np.asarray(lat) - LAT0) * KY


def tile_of(x, y, z):
    lon, lat = x / KX + LON0, math.radians(y / KY + LAT0)
    n = 2 ** z
    return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(lat)) / math.pi) / 2 * n)


def lonlat(tx, ty, z):
    """Fractional tile coordinates to longitude and latitude."""
    n = 2 ** z
    return tx / n * 360 - 180, np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * np.asarray(ty) / n))))


def fetch(url, name):
    path = CACHE / name
    if not path.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (map data build script)"})
        for attempt in range(8):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    body = r.read()
                break
            except OSError:              # slow or dropped connection; finished files are kept
                if attempt == 7:
                    raise
                time.sleep(2 * attempt)
        path.write_bytes(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)
    return path.read_bytes()


def fields(buf):
    """Walk one protobuf message: (field number, value)."""
    i, n = 0, len(buf)

    def varint():
        nonlocal i
        x = shift = 0
        while True:
            b = buf[i]
            i += 1
            x |= (b & 127) << shift
            if b < 128:
                return x
            shift += 7
    while i < n:
        key = varint()
        wire = key & 7
        if wire == 0:
            yield key >> 3, varint()
        else:
            size = varint() if wire == 2 else {1: 8, 5: 4}[wire]
            yield key >> 3, buf[i:i + size]
            i += size


def packed(buf):
    out, x, shift = [], 0, 0
    for b in buf:
        x |= (b & 127) << shift
        shift += 7
        if b < 128:
            out.append(x)
            x = shift = 0
    return out


def vector_tile(body, wanted):
    """Yield (layer, properties, parts, extent) for the wanted Mapbox Vector Tile layers."""
    for number, layer in fields(body):
        parts = [p for p in fields(layer)] if number == 3 else []
        name = next((v.decode() for k, v in parts if k == 1), None)
        if name not in wanted:
            continue
        keys = [v.decode() for k, v in parts if k == 3]
        values = [next(((v.decode() if f == 1 else v) for f, v in fields(m)), None) for k, m in parts if k == 4]
        extent = next((v for k, v in parts if k == 5), 4096)
        for k, feature in parts:
            if k != 2:
                continue
            f = dict(fields(feature))
            tags = packed(f.get(2, b""))
            props = {keys[a]: values[b] for a, b in zip(tags[::2], tags[1::2])}
            cmds, i, x, y, lines = packed(f[4]), 0, 0, 0, []
            while i < len(cmds):
                op, count = cmds[i] & 7, cmds[i] >> 3
                i += 1
                if op == 7:                       # close the ring
                    lines[-1].append(lines[-1][0])
                    continue
                for _ in range(count):
                    x += (cmds[i] >> 1) ^ -(cmds[i] & 1)
                    y += (cmds[i + 1] >> 1) ^ -(cmds[i + 1] & 1)
                    i += 2
                    if op == 1:
                        lines.append([])
                    lines[-1].append((x, y))
            yield name, props, lines, extent


def smooth(a, sigma):
    k = np.arange(-int(4 * sigma), int(4 * sigma) + 1)
    w = np.exp(-k ** 2 / (2 * sigma ** 2))
    pad = len(k) // 2
    ends = np.concatenate([2 * a[0] - a[pad:0:-1], a, 2 * a[-1] - a[-2:-pad - 2:-1]])  # keeps the ends fixed
    return np.convolve(ends, w / w.sum(), "valid")


def terrain():
    z = 10                       # about 150 m per pixel here, the same as GRID
    (x0, y1), (x1, y0) = tile_of(WEST, SOUTH, z), tile_of(EAST, NORTH, z)
    jobs = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda t: fetch(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{t[0]}/{t[1]}.png",
                                            f"dem_{z}_{t[0]}_{t[1]}.png"), jobs))
    big = np.zeros(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256), np.float32)
    for (x, y), png in zip(jobs, got):
        a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB"), np.float32)
        big[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = \
            a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768

    def height(x, y):
        lon, lat = np.asarray(x) / KX + LON0, np.radians(np.asarray(y) / KY + LAT0)
        n = 2 ** z * 256
        px = (lon + 180) / 360 * n - x0 * 256 - 0.5
        py = (1 - np.arcsinh(np.tan(lat)) / math.pi) / 2 * n - y0 * 256 - 0.5
        i, j = np.floor(py).astype(int), np.floor(px).astype(int)
        fy, fx = py - i, px - j
        return ((big[i, j] * (1 - fx) + big[i, j + 1] * fx) * (1 - fy)
                + (big[i + 1, j] * (1 - fx) + big[i + 1, j + 1] * fx) * fy)
    gx, gy = np.meshgrid(np.arange(WEST, EAST + 1, GRID), np.arange(SOUTH, NORTH + 1, GRID))
    return height, np.maximum(height(gx, gy), -2)


def road():
    lon_lat = np.array(json.loads((HERE / "data" / "road.json").read_text(encoding="utf-8"))["lon_lat"])
    import sys
    sys.path.insert(0, str(HERE))
    from molue.world import Road
    real = Road()
    n = int(real.length // STEP) + 1
    at = np.linspace(0, real.length, n)
    x, y = xy(lon_lat[:, 0], lon_lat[:, 1])
    # Light smoothing turns the survey points into drivable curves.
    return real.length, at, smooth(np.interp(at, real.at, x), 1.6), smooth(np.interp(at, real.at, y), 1.6)


def nearest(px, py, rx, ry, reach):
    """Index of, and distance to, the closest road sample. Coarse grid first, then exact."""
    best, dist = np.zeros(len(px), int), np.full(len(px), np.inf)
    cell = 2000.0
    key = lambda a, b: (np.floor(a / cell).astype(int), np.floor(b / cell).astype(int))
    buckets: dict = {}
    for i, k in enumerate(zip(*key(rx, ry))):
        buckets.setdefault(k, []).append(i)
    groups: dict = {}
    for i, k in enumerate(zip(*key(px, py))):
        groups.setdefault(k, []).append(i)
    for (a, b), pts in groups.items():
        near = [i for da in (-1, 0, 1) for db in (-1, 0, 1) for i in buckets.get((a + da, b + db), ())]
        if near:
            near, pts = np.array(near), np.array(pts)
            d = np.hypot(px[pts, None] - rx[near], py[pts, None] - ry[near])
            j = d.argmin(1)
            best[pts], dist[pts] = near[j], d[np.arange(len(pts)), j]
    return best, dist


def osm(rx, ry):
    z = 14
    tiles = sorted({tile_of(x + dx, y + dy, z) for x, y in zip(rx[::10], ry[::10])
                    for dx in (-NEAR_ROAD, 0, NEAR_ROAD) for dy in (-NEAR_ROAD, 0, NEAR_ROAD)})
    meta = json.loads(fetch("https://tiles.openfreemap.org/planet", "planet.json"))
    url = meta["tiles"][0]
    with ThreadPoolExecutor(4) as pool:
        raw = list(pool.map(lambda t: fetch(url.format(z=z, x=t[0], y=t[1]), f"osm_{z}_{t[0]}_{t[1]}.pbf"), tiles))
    boxes, lines, seen = [], [], set()
    for (tx, ty), body in zip(tiles, raw):
        if not body:
            continue

        def place(ring, extent):
            p = np.asarray(ring, float)
            return np.column_stack(xy(*lonlat(tx + p[:, 0] / extent, ty + p[:, 1] / extent, z)))
        for layer, props, parts, extent in vector_tile(body, ("building", "transportation")):
            if layer == "transportation":
                kind = ROADS.get(props.get("class"))
                lines += [(kind, place(p, extent)) for p in parts if kind is not None and len(p) > 1]
                continue
            for part in parts:
                p = place(part, extent)
                edge = np.diff(p, axis=0)
                if len(edge) < 3:
                    continue
                e = edge[np.hypot(*edge.T).argmax()]
                a = math.atan2(e[1], e[0])
                u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
                s, t = p @ u, p @ v
                w, d = np.ptp(s), np.ptp(t)
                c = u * (s.max() + s.min()) / 2 + v * (t.max() + t.min()) / 2
                key = (round(c[0] / 3), round(c[1] / 3))          # tiles overlap at their edges
                if key in seen or w < 3 or d < 3 or w > 250:
                    continue
                seen.add(key)
                h = props.get("render_height")
                boxes.append((*c, w, d, a, h if isinstance(h, int) else 0))
    return len(tiles), np.array(boxes), lines


def save(name, array, dtype):
    body = gzip.compress(np.ascontiguousarray(array, dtype).tobytes(), 9, mtime=0)
    (OUT / name).write_bytes(body)
    print(f"{name:<15}{len(body) / 1e6:6.2f} MB")


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    length, at, rx, ry = road()
    height, grid = terrain()
    rz = smooth(height(rx, ry), 12)
    n_tiles, boxes, lines = osm(rx, ry)
    i, d = nearest(boxes[:, 0], boxes[:, 1], rx, ry, NEAR_BUILDING)
    # Keep clear of our own carriageway, then sort along the road so the map can load by distance.
    keep = (d < NEAR_BUILDING) & (d > 13 + np.minimum(boxes[:, 2], boxes[:, 3]) / 2)
    boxes, i = boxes[keep], i[keep]
    order = np.argsort(i)
    boxes, i = boxes[order], i[order]
    rows = np.column_stack([boxes, height(boxes[:, 0], boxes[:, 1]), i]).astype(np.float32)
    parts, meta = [], []
    for kind, p in lines:
        i2, d2 = nearest(p[:, 0], p[:, 1], rx, ry, NEAR_ROAD)
        if d2.min() > NEAR_ROAD or (kind <= 1 and np.median(d2) < 25):   # drop our own road
            continue
        meta.append((len(p), kind, int(i2[d2.argmin()])))
        parts.append(p)
    order = np.argsort([m[2] for m in meta])
    save("road.bin", np.column_stack([rx, ry, rz]), np.float32)
    save("terrain.bin", np.round(grid * 10), np.int16)
    save("buildings.bin", rows, np.float32)
    save("lines.bin", np.concatenate([parts[k] for k in order]), np.float32)
    save("lines_index.bin", np.array([meta[k] for k in order]), np.int32)
    (OUT / "geo.json").write_text(json.dumps({
        "length": length, "samples": len(at), "lon0": LON0, "lat0": LAT0, "kx": KX, "ky": KY,
        "grid": GRID, "west": WEST, "south": SOUTH, "cols": grid.shape[1], "rows": grid.shape[0],
        "attribution": "Map data (c) OpenStreetMap contributors, OpenFreeMap, OpenMapTiles. "
                       "Elevation: Terrain Tiles on AWS (Mapzen, NASA SRTM)."}))
    km = at[i] / 1000
    print(n_tiles, "tiles,", len(rows), "buildings,", len(meta), "side roads")
    print("buildings per 20 km:", np.histogram(km, np.arange(0, 241, 20))[0].tolist())
    print("road height, m:", [int(h) for h in rz[::1000]], "grid", grid.min(), grid.max())
