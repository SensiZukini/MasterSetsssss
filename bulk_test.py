"""Use an isolated workspace. Run twice against a generated pack folder to test restart."""

import sys, os

assert os.environ.get("FOLIO_HOME")
import app as a, time, psutil
from pathlib import Path

if not a.lib:
    a.install(sys.argv[1], True)
if not a.jobs:
    keys = [g for g in a.lib.names if g.startswith(("Pokémon/", "Artists/"))]
    a.estimate(keys, dict(a.defaults, style=sys.argv[2]), False)
    print({**a.plan, "items": len(a.plan["items"])}, flush=True)
    a.action("run", {})
a.threading.Thread(target=a.worker, daemon=True).start()
while any(j["state"] in ("pending", "running") for j in a.jobs):
    time.sleep(0.3)
    if "--crash" in sys.argv and sum(j["state"] == "done" for j in a.jobs) >= 5:
        with a.lock:
            a.action("cancel", {})
            print("cancel", a.Counter(j["state"] for j in a.jobs), flush=True)
            assert any(j["state"] == "cancelled" for j in a.jobs)
            a.action("retry", {})
        time.sleep(0.42)
        a.os._exit(7)
print(
    a.Counter(j["state"] for j in a.jobs),
    sum(j.get("seconds", 0) for j in a.jobs),
    sum(p.stat().st_size for p in a.exports.rglob("*") if p.is_file()),
    getattr(psutil.Process().memory_info(), "peak_wset", psutil.Process().memory_info().rss),
)
assert all(j["state"] == "done" for j in a.jobs)
assert all(a.valid(h, h["fp"]) for h in a.prefs["history"].values())
