"""Record one run of the network version, so the dashboard can play it back on a static website.

    python record_replay.py            # about 15 minutes; writes site/network/replay/

It starts the devices on this computer (molue.net.local), asks the dashboard for every device's
state once a second, the same request the live page makes, and saves the answers. A device's
state is stored only when it changed, so the recording stays small. Nothing is simulated or
edited afterwards: the replay shows exactly what the devices reported.
"""
import argparse
import gzip
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
        return json.loads(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--release-hours", default="60")
    ap.add_argument("--withdraw", default="school-3b@2.5")
    ap.add_argument("--damage", default="0.002")
    ap.add_argument("--out", default=str(ROOT / "site" / "network" / "replay"))
    a = ap.parse_args()
    settings = {"days": a.days, "release_hours": float(a.release_hours), "withdraw": a.withdraw,
                "damage": float(a.damage), "recorded": time.strftime("%Y-%m-%d")}
    demo = subprocess.Popen([sys.executable, "-m", "molue.net.local", "--days", str(a.days), "--port", str(a.port),
                             "--release-hours", a.release_hours, "--withdraw", a.withdraw, "--damage", a.damage],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while True:
            try:
                plan = get(a.port, "/api/plan")
                break
            except OSError:
                time.sleep(1)
        frames, last, end = [], {}, plan["end"]
        while True:
            t0 = time.time()
            try:
                nodes = get(a.port, "/api/state")["nodes"]
            except OSError:
                time.sleep(1)
                continue
            now = max((s["now"] for s in nodes.values() if s), default=0)
            # Only the devices whose state changed since the last frame.
            changed = {n: s for n, s in nodes.items() if json.dumps(s, sort_keys=True) != last.get(n)}
            for n, s in changed.items():
                last[n] = json.dumps(s, sort_keys=True)
            frames.append([round(now, 1), changed])
            if len(frames) % 60 == 0:
                print(f"day {now / 86400 + 1:.2f} of {end / 86400 + 1:.2f}, {len(frames)} frames", flush=True)
            if now >= end:
                break
            time.sleep(max(0.0, 1.0 - (time.time() - t0)))
    finally:
        demo.terminate()
        demo.wait(10)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan, separators=(",", ":")), encoding="utf-8")
    body = json.dumps({"settings": settings, "frames": frames}, separators=(",", ":"))
    # Stored compressed (36 MB becomes about 3 MB); the page unpacks it in the browser.
    (out / "frames.json.gz").write_bytes(gzip.compress(body.encode(), 9, mtime=0))   # same bytes for the same run
    print(f"{len(frames)} frames, {len(body) / 1e6:.1f} MB, {(out / 'frames.json.gz').stat().st_size / 1e6:.1f} MB compressed")


if __name__ == "__main__":
    main()
