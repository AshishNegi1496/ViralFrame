"""HTTP API for the phone remote. Contains no AI/render logic: it talks to `Jobs`/`Pipeline`."""
import asyncio, io, json, uuid
from pathlib import Path
from typing import Optional
import qrcode
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .auth import COOKIE, Auth, require_admin
from .commands import Commands
from .config import Settings
from .db import DB
from .jobs import Jobs
from .media import MediaLibrary
from . import metrics
from .uploads import Uploads

WEB = Path(__file__).resolve().parent.parent / "web"


def create_app(cfg: Settings | None = None) -> FastAPI:
    cfg = cfg or Settings()
    db = DB(cfg.db_path)
    auth, lib = Auth(db, cfg.pairing_ttl_s), MediaLibrary(db, cfg)
    jobs, ups = Jobs(db, cfg, lib), Uploads(db, cfg, lib)
    cmds = Commands(db, jobs, lib, cfg.ollama_url, cfg.ollama_model)
    app = FastAPI(title="Shorts Remote", docs_url=None, redoc_url=None, openapi_url=None)  # no public API explorer
    app.state.cfg, app.state.auth, app.state.jobs, app.state.lib = cfg, auth, jobs, lib
    dev = Depends(auth.device_for)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; "
                                                "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'")
        if request.url.path.startswith("/api/"):
            r.headers["Cache-Control"] = "no-store"
        return r

    # ---- public: pairing only ---------------------------------------------------
    class PairIn(BaseModel):
        code: str = Field(..., max_length=16)
        name: str = Field("Phone", max_length=60)

    @app.post("/api/pair")
    def pair(body: PairIn, request: Request, response: Response):
        token = auth.pair(body.code, body.name, request.client.host if request.client else "?")
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=60 * 60 * 24 * 365,
                            secure=request.url.scheme == "https")
        return {"token": token}

    @app.post("/api/local-login")
    def local_login(request: Request, response: Response):
        """Browser on the PC itself needs no pairing code. Refused for any non-loopback/proxied request."""
        require_admin(request)
        token = auth.local_login(request.client.host)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=60 * 60 * 24 * 365)
        return {"token": token}

    @app.get("/api/me")
    def me(d=dev):
        return {"device_id": d["id"], "name": d["name"], "max_upload_mb": cfg.max_upload_mb}

    @app.post("/api/session")      # re-issue cookie from a stored bearer token (e.g. after cookie clear)
    def session(request: Request, response: Response, d=dev):
        tok = request.headers["authorization"][7:].strip()
        response.set_cookie(COOKIE, tok, httponly=True, samesite="strict", max_age=60 * 60 * 24 * 365,
                            secure=request.url.scheme == "https")
        return {"ok": True}

    # ---- host-only admin (PC dashboard) -------------------------------------------
    @app.post("/admin/pairing")
    def admin_pairing(request: Request):
        require_admin(request)
        return auth.new_pairing_code()

    @app.get("/admin/state")
    def admin_state(request: Request):
        require_admin(request)
        return {"devices": auth.devices(), "active_jobs": [j for j in jobs.list(limit=20) if j["status"] in ("queued", "running")],
                "url": app.state.public_url if hasattr(app.state, "public_url") else ""}

    @app.get("/admin/qr.png")
    def admin_qr(request: Request, data: str):
        require_admin(request)
        buf = io.BytesIO(); qrcode.make(data, box_size=8, border=2).save(buf, "PNG")
        return Response(buf.getvalue(), media_type="image/png")

    @app.delete("/admin/devices/{device_id}")
    def admin_revoke(device_id: str, request: Request):
        require_admin(request)
        auth.revoke(device_id); return {"ok": True}

    @app.get("/admin/audit")
    def admin_audit(request: Request):
        require_admin(request)
        return cmds.audit_log()

    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard(request: Request):
        require_admin(request)
        return (WEB / "dashboard.html").read_text(encoding="utf-8")

    @app.get("/dashboard.js")
    def dashboard_js(request: Request):
        require_admin(request)
        return FileResponse(WEB / "dashboard.js", media_type="text/javascript")

    @app.get("/api/system")
    def system(d=dev):
        return metrics.collect(db, cfg.data_dir)

    # ---- devices --------------------------------------------------------------------
    @app.get("/api/devices")
    def devices(d=dev):
        return [{**x, "current": x["id"] == d["id"]} for x in auth.devices()]

    @app.delete("/api/devices/{device_id}")
    def revoke(device_id: str, d=dev):
        auth.revoke(device_id)
        return {"ok": True}

    # ---- media ----------------------------------------------------------------------
    @app.get("/api/media")
    def media(q: str = "", kind: str = "", folder: str = "", source: str = "", limit: int = 200, offset: int = 0, d=dev):
        return {"items": lib.list(q, kind, folder, source, limit, offset), "folders": lib.folders()}

    @app.post("/api/media/scan")
    def scan(d=dev):
        return {"indexed": lib.scan()}

    @app.get("/api/media/{mid}/thumb")
    def thumb(mid: str, d=dev):
        m = lib.get(mid)
        if not m or not m["thumb_path"]:
            raise HTTPException(404)
        return FileResponse(m["thumb_path"], media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/media/{mid}/file")
    def media_file(mid: str, d=dev):
        m = lib.get(mid)
        if not m or not lib.path_allowed(Path(m["path"])):
            raise HTTPException(404)
        return FileResponse(m["path"])

    # ---- uploads --------------------------------------------------------------------
    class UpInit(BaseModel):
        filename: str = Field(..., max_length=255)
        size: int
        resume_id: Optional[str] = None

    @app.post("/api/uploads")
    def up_init(b: UpInit, d=dev):
        return ups.init(d["id"], b.filename, b.size, b.resume_id)

    @app.get("/api/uploads/{uid}")
    def up_status(uid: str, d=dev):
        return ups.status(d["id"], uid)

    @app.put("/api/uploads/{uid}/chunk")
    async def up_chunk(uid: str, offset: int, request: Request, d=dev):
        data = await request.body()
        return await asyncio.to_thread(ups.write_chunk, d["id"], uid, offset, data)

    @app.post("/api/uploads/{uid}/complete")
    def up_done(uid: str, d=dev):
        return ups.complete(d["id"], uid)

    @app.delete("/api/uploads/{uid}")
    def up_cancel(uid: str, d=dev):
        ups.cancel(d["id"], uid); return {"ok": True}

    # ---- commands -------------------------------------------------------------------
    class CmdIn(BaseModel):
        text: str = Field(..., min_length=1, max_length=2000)
        job_id: str = ""
        selected_media_ids: list[str] = Field(default_factory=list, max_length=300)
        duration_s: Optional[int] = None
        randomness: float = 0.5
        overrides: dict = Field(default_factory=dict)   # explicit form controls (re-validated against CreateVideo)

    @app.post("/api/commands")
    def command(b: CmdIn, d=dev):
        return cmds.submit(d, b.text, b.model_dump(exclude={"text"}))

    class Confirm(BaseModel):
        approve: bool

    @app.post("/api/commands/{cid}/confirm")
    def confirm(cid: str, b: Confirm, d=dev):
        return cmds.confirm(d, cid, b.approve)

    @app.get("/api/audit")
    def audit(d=dev):
        return [r for r in cmds.audit_log(50) if r["device_id"] == d["id"]]

    # ---- jobs -----------------------------------------------------------------------
    @app.get("/api/jobs")
    def list_jobs(today: bool = False, d=dev):
        return jobs.list(today=today)

    def _job(jid):
        j = jobs.get(jid)
        if not j: raise HTTPException(404, "No such job")
        return j

    @app.get("/api/jobs/{jid}")
    def get_job(jid: str, d=dev):
        return jobs.public(_job(jid))

    @app.delete("/api/jobs/{jid}")
    def delete_job(jid: str, d=dev):
        """Direct delete for the UI (which asks the user to confirm first). Audited like command-driven deletes."""
        _job(jid)
        if not jobs.delete(jid):
            raise HTTPException(409, "Stop the job before deleting it")
        cmds._audit(uuid.uuid4().hex[:12], d["id"], "delete project (UI)", {"op": "delete_job", "job_id": jid}, "executed")
        return {"deleted": jid}

    @app.post("/api/jobs/{jid}/stop")
    def stop(jid: str, d=dev):
        _job(jid); return {"stopped": jobs.stop(jid)}

    @app.post("/api/jobs/{jid}/retry")
    def retry(jid: str, d=dev):
        _job(jid)
        r = jobs.retry(jid)
        if not r: raise HTTPException(409, "Only failed or cancelled jobs can be retried")
        return r

    @app.post("/api/jobs/{jid}/regenerate")
    def regen(jid: str, d=dev):
        j = jobs.revise(d["id"], _job(jid)["id"], {}, {"regenerate": "all"})
        return j

    class Review(BaseModel):
        decision: str = Field(..., pattern="^(approved|rejected)$")

    @app.post("/api/jobs/{jid}/review")
    def review(jid: str, b: Review, d=dev):
        _job(jid)
        if not jobs.review(jid, b.decision): raise HTTPException(409, "Job isn't finished")
        return {"review": b.decision}

    @app.get("/api/jobs/{jid}/video")
    def video(jid: str, download: bool = False, d=dev):
        j = _job(jid)
        if not j["output_path"] or not Path(j["output_path"]).exists():
            raise HTTPException(404, "No rendered video")
        return FileResponse(j["output_path"], media_type="video/mp4",
                            filename=f"short_{jid}.mp4" if download else None,
                            content_disposition_type="attachment" if download else "inline")

    @app.get("/api/jobs/{jid}/events")
    async def events(jid: str, request: Request, d=dev):
        """Server-Sent Events. Replays persisted events after Last-Event-ID, so a reopened
        browser catches up instead of losing state."""
        _job(jid)
        last = int(request.headers.get("last-event-id") or request.query_params.get("last") or 0)

        async def gen():
            nonlocal last
            idle = 0
            yield "retry: 2000\n\n"
            while not await request.is_disconnected():
                evs = await asyncio.to_thread(jobs.events_after, jid, last)
                for e in evs:
                    last = e["id"]
                    yield f"id: {e['id']}\nevent: {e['type']}\ndata: {e['data']}\n\n"
                snap = await asyncio.to_thread(jobs.get, jid)
                if not evs:
                    idle += 1
                    if idle % 15 == 0: yield ": keepalive\n\n"
                    if snap and snap["status"] not in ("queued", "running") and idle > 2:
                        yield f"event: end\ndata: {json.dumps({'status': snap['status']})}\n\n"
                        return
                else:
                    idle = 0
                await asyncio.sleep(0.5)
        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    # ---- PWA (static, contains no secrets) -------------------------------------------
    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    app.mount("/", StaticFiles(directory=WEB), name="web")
    return app
