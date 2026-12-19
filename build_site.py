"""Put the website together in _site/, the folder GitHub Pages publishes.

    python build_site.py               # then: python -m http.server -d _site 8000

    _site/index.html       the front page (site/index.html)
    _site/map/             the 3D map (web/)
    _site/network/         the network dashboard (molue/net/web/), playing the recorded run
                           from site/network/replay/ (made by record_replay.py)
    _site/paper/           the paper: page images (paper/make_pages.py) and paper/molue.pdf
    _site/packet-tracer/   the picture of the Packet Tracer network

Nothing is generated or changed: the files are only copied. Everything is static, so any free
static host can serve it.
"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"


def main():
    replay = ROOT / "site" / "network" / "replay"
    if not (replay / "frames.json.gz").is_file():
        raise SystemExit("No recorded run: run record_replay.py first.")
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "site", OUT)                         # front page and the recording
    shutil.copytree(ROOT / "web", OUT / "map")
    shutil.copytree(ROOT / "molue" / "net" / "web", OUT / "network", dirs_exist_ok=True)
    shutil.copy2(ROOT / "paper" / "molue.pdf", OUT / "paper" / "molue.pdf")
    (OUT / "packet-tracer").mkdir()
    shutil.copy2(ROOT / "packet-tracer" / "screenshots" / "1_topology.png", OUT / "packet-tracer" / "1_topology.png")
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"_site: {sum(1 for f in OUT.rglob('*') if f.is_file())} files, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
