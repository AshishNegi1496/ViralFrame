"""Persistent job manager. State + events live in SQLite, so phones can disconnect and
resume; a single worker serialises GPU-heavy work."""
from __future__ import annotations
import importlib, json, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .config import Settings
from .db import DB, now, jdump
from .media import MediaLibrary
from .pipeline import Cancelled, PipelineContext

ACTIVE = ("queued", "running")


class Jobs:
    def __init__(self, db: DB, cfg: Settings, lib: MediaLibrary):
        self.db, self.cfg, self.lib = db, cfg, lib
        mod, cls = cfg.pipeline.split(":")
        self.pipeline = getattr(importlib.import_module(mod), cls)()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="render")
        self._cancel: dict[str, threading.Event] = {}
        self._t0: dict[str, float] = {}
        # Jobs that were mid-flight when the server stopped cannot continue: mark retryable.
        for j in self.db.all("SELECT id FROM jobs WHERE status IN ('queued','running')"):
            self._fail(j["id"], "Interrupted by server restart. Press Retry.")

    # -- helpers ----------------------------------------------------------------
    def _event(self, job_id: str, typ: str, data: dict):
        self.db.run("INSERT INTO job_events(job_id,ts,type,data) VALUES(?,?,?,?)", (job_id, now(), typ, jdump(data)))

    def _set(self, job_id: str, **f):
        f["updated"] = now()
        self.db.run(f"UPDATE jobs SET {','.join(k+'=?' for k in f)} WHERE id=?", [*f.values(), job_id])

    def _fail(self, job_id: str, err: str):
        self._set(job_id, status="failed", error=err)
        self._event(job_id, "status", {"status": "failed", "error": err})

    def public(self, j: dict | None) -> dict | None:
        if not j:
            return None
        j = dict(j)
        for k in ("params", "timeline"):
            j[k] = json.loads(j[k]) if j.get(k) else None
        j["has_video"] = bool(j.pop("output_path", None))
        j["media"] = [{"id": m["id"], "name": m["name"], "kind": m["kind"], "has_thumb": bool(m["thumb_path"])}
                      for m in self.lib.resolve((j["params"] or {}).get("media_ids", []))]
        return j

    def get(self, job_id: str) -> dict | None:
        return self.db.one("SELECT * FROM jobs WHERE id=? AND deleted=0", (job_id,))

    def list(self, today: bool = False, limit: int = 50) -> list[dict]:
        sql, a = "SELECT * FROM jobs WHERE deleted=0", []
        if today:
            sql += " AND created>=?"; a.append(time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1)))
        rows = self.db.all(sql + " ORDER BY created DESC LIMIT ?", [*a, limit])
        return [self.public(r) for r in rows]

    def events_after(self, job_id: str, last: int) -> list[dict]:
        return self.db.all("SELECT id,ts,type,data FROM job_events WHERE job_id=? AND id>? ORDER BY id LIMIT 200", (job_id, last))

    # -- lifecycle ----------------------------------------------------------------
    def create(self, device_id: str, params: dict, parent_id: str | None = None) -> dict:
        jid = uuid.uuid4().hex[:12]
        self.db.run("INSERT INTO jobs(id,parent_id,device_id,status,stage,progress,prompt,params,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (jid, parent_id, device_id, "queued", "queued", 0, params.get("prompt", ""), jdump(params), now(), now()))
        self._event(jid, "status", {"status": "queued"})
        self._submit(jid)
        return self.public(self.get(jid))

    def _submit(self, jid: str):
        self._cancel[jid] = threading.Event()
        self.pool.submit(self._run, jid)

    def retry(self, jid: str) -> dict | None:
        j = self.get(jid)
        if not j or j["status"] not in ("failed", "cancelled"):
            return None
        self._set(jid, status="queued", stage="queued", progress=0, error=None, eta_s=None)
        self._event(jid, "status", {"status": "queued", "retry": True})
        self._submit(jid)
        return self.public(self.get(jid))

    def revise(self, device_id: str, jid: str, changes: dict, revision: dict | None = None) -> dict | None:
        j = self.get(jid)
        if not j:
            return None
        params = json.loads(j["params"])
        params.update(changes)
        if revision:
            params["revision"] = {**(params.get("revision") or {}), **revision}
        return self.create(device_id, params, parent_id=jid)

    def stop(self, jid: str) -> bool:
        j = self.get(jid)
        if not j or j["status"] not in ACTIVE:
            return False
        ev = self._cancel.get(jid)
        if ev:
            ev.set()
        if j["status"] == "queued":
            self._set(jid, status="cancelled"); self._event(jid, "status", {"status": "cancelled"})
        return True

    def delete(self, jid: str) -> bool:
        j = self.get(jid)
        if not j or j["status"] in ACTIVE:
            return False
        if j["output_path"]:
            Path(j["output_path"]).unlink(missing_ok=True)
        self._set(jid, deleted=1)
        return True

    def review(self, jid: str, decision: str) -> bool:
        j = self.get(jid)
        if not j or j["status"] != "done":
            return False
        self._set(jid, review=decision)
        self._event(jid, "review", {"review": decision})
        return True

    # -- worker -------------------------------------------------------------------
    def _run(self, jid: str):
        cancel = self._cancel[jid]
        j = self.get(jid)
        if not j or cancel.is_set():
            if j: self._set(jid, status="cancelled")
            return
        params = json.loads(j["params"])
        self._t0[jid] = time.time()
        for k in [k for k in self._stage_t0 if k[0] == jid]: self._stage_t0.pop(k)
        self._set(jid, status="running", stage="planning", error=None)
        self._event(jid, "status", {"status": "running"})
        out = self.cfg.data_dir / "outputs" / f"{jid}.mp4"

        def report(stage, progress, message, extra):
            fields = {"stage": stage, "message": message}
            eta = None
            if progress is not None:
                fields["progress"] = round((STAGE_BASE.get(stage, 0) + progress * STAGE_W.get(stage, 0)), 3)
                if stage in ("voiceover", "rendering") and progress > 0.1:  # only where measurable
                    st = self._stage_t0.setdefault((jid, stage), time.time())
                    eta = round((time.time() - st) / progress * (1 - progress), 1)
            fields["eta_s"] = eta
            if "story" in extra: fields["story"] = extra["story"]
            if "timeline" in extra: fields["timeline"] = jdump(extra["timeline"])
            self._set(jid, **fields)
            self._event(jid, "progress", {"stage": stage, "stage_progress": progress, "progress": fields.get("progress"),
                                          "message": message, "eta_s": eta, **{k: v for k, v in extra.items() if k != "timeline"}})

        ctx = PipelineContext(jid, params, self.lib.resolve(params.get("media_ids", [])), out, report, cancel.is_set)
        try:
            result = self.pipeline.run(ctx)
            self._set(jid, status="done", stage="done", progress=1.0, eta_s=None,
                      output_path=str(result) if result else None)
            self._event(jid, "status", {"status": "done"})
        except Cancelled:
            self._set(jid, status="cancelled", eta_s=None)
            self._event(jid, "status", {"status": "cancelled"})
        except Exception as e:  # noqa
            self._fail(jid, f"{type(e).__name__}: {e}"[:500])
        finally:
            self._cancel.pop(jid, None)

    _stage_t0: dict = {}


STAGE_BASE = {"planning": 0.0, "story": 0.1, "voiceover": 0.3, "rendering": 0.55}
STAGE_W = {"planning": 0.1, "story": 0.2, "voiceover": 0.25, "rendering": 0.45}
