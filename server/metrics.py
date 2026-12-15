"""Read-only system + job metrics for the Monitoring/Dashboard pages. Real data only; missing sensors are null."""
from __future__ import annotations
import json, shutil, subprocess, time
from .db import DB

try:
    import psutil
except ImportError:  # optional
    psutil = None

_gpu_cache: tuple[float, list] = (0, [])


def gpus() -> list[dict]:
    global _gpu_cache
    if time.time() - _gpu_cache[0] < 3:
        return _gpu_cache[1]
    out: list[dict] = []
    if shutil.which("nvidia-smi"):
        try:
            r = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                                "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3)
            for line in r.stdout.strip().splitlines():
                n, u, mu, mt, t = [x.strip() for x in line.split(",")]
                out.append({"name": n, "util": float(u), "mem_used_mb": float(mu), "mem_total_mb": float(mt), "temp_c": float(t)})
        except Exception:
            pass
    _gpu_cache = (time.time(), out)
    return out


def stage_latency(db: DB, n: int = 20) -> dict:
    """Average seconds spent per pipeline stage over the last n finished jobs (from persisted events)."""
    jobs = db.all("SELECT id, updated FROM jobs WHERE status='done' AND deleted=0 ORDER BY updated DESC LIMIT ?", (n,))
    acc: dict[str, list[float]] = {}
    for j in jobs:
        first: dict[str, float] = {}
        for e in db.all("SELECT ts, data FROM job_events WHERE job_id=? AND type='progress' ORDER BY id", (j["id"],)):
            st = json.loads(e["data"]).get("stage")
            if st and st not in first:
                first[st] = e["ts"]
        order = sorted(first.items(), key=lambda kv: kv[1])
        for i, (st, t0) in enumerate(order):
            t1 = order[i + 1][1] if i + 1 < len(order) else j["updated"]
            acc.setdefault(st, []).append(max(0.0, t1 - t0))
    return {k: round(sum(v) / len(v), 2) for k, v in acc.items()}


def collect(db: DB, data_dir) -> dict:
    sysm = {"cpu": None, "ram": None, "disk": None}
    if psutil:
        vm = psutil.virtual_memory()
        du = shutil.disk_usage(data_dir)
        sysm = {"cpu": psutil.cpu_percent(interval=0.1), "cores": psutil.cpu_count(),
                "ram": {"used_gb": round(vm.used / 2**30, 1), "total_gb": round(vm.total / 2**30, 1), "pct": vm.percent},
                "disk": {"used_gb": round(du.used / 2**30, 1), "total_gb": round(du.total / 2**30, 1), "pct": round(du.used / du.total * 100, 1)}}
    by = {r["status"]: r["n"] for r in db.all("SELECT status, COUNT(*) n FROM jobs WHERE deleted=0 GROUP BY status")}
    day = 86400
    today0 = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    activity = []
    for i in range(6, -1, -1):
        a = today0 - i * day
        n = db.one("SELECT COUNT(*) n FROM jobs WHERE deleted=0 AND created>=? AND created<?", (a, a + day))["n"]
        activity.append({"day": time.strftime("%a", time.localtime(a)), "count": n})
    dur = db.one("SELECT AVG(updated-created) a FROM jobs WHERE status='done' AND deleted=0")["a"]
    media = {r["kind"]: r["n"] for r in db.all("SELECT kind, COUNT(*) n FROM media GROUP BY kind")}
    return {"system": sysm, "gpus": gpus(), "jobs": {"by_status": by, "total": sum(by.values()), "avg_total_s": round(dur, 1) if dur else None},
            "stage_latency_s": stage_latency(db), "activity": activity,
            "media": {"image": media.get("image", 0), "video": media.get("video", 0)}}
