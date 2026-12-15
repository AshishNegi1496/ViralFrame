"""Chunked, resumable uploads. Client: init -> PUT chunks at offsets -> complete.
Re-querying an upload returns the confirmed offset so an interrupted transfer resumes."""
from __future__ import annotations
import os, re, uuid
from pathlib import Path
from fastapi import HTTPException
from .config import Settings
from .db import DB, now
from .media import MediaLibrary, kind_of, sniff_ok, MIME


def _safe_name(n: str) -> str:
    n = re.sub(r"[^\w.\- ]", "_", Path(n).name)[:120]
    return n or "file"


class Uploads:
    def __init__(self, db: DB, cfg: Settings, lib: MediaLibrary):
        self.db, self.cfg, self.lib = db, cfg, lib
        self.max = cfg.max_upload_mb * 1024 * 1024

    def init(self, device_id: str, filename: str, size: int, resume_key: str | None = None) -> dict:
        filename = _safe_name(filename)
        kind = kind_of(filename)
        if not kind:
            raise HTTPException(415, "Unsupported file type")
        if size <= 0 or size > self.max:
            raise HTTPException(413, f"File must be 1 byte to {self.cfg.max_upload_mb} MB")
        # Resume an unfinished upload of the same file by the same device.
        if resume_key:
            u = self.db.one("SELECT * FROM uploads WHERE device_id=? AND id=? AND status='open'", (device_id, resume_key))
            if u and u["size"] == size and u["filename"] == filename:
                return self._pub(u)
        uid = uuid.uuid4().hex
        tmp = self.cfg.data_dir / "tmp" / f"{uid}.part"
        tmp.touch()
        self.db.run("INSERT INTO uploads(id,device_id,filename,size,received,mime,kind,tmp_path,status,created) VALUES(?,?,?,?,0,?,?,?,'open',?)",
                    (uid, device_id, filename, size, MIME.get(Path(filename).suffix.lower()), kind, str(tmp), now()))
        return self._pub(self.db.one("SELECT * FROM uploads WHERE id=?", (uid,)))

    def _get(self, device_id: str, uid: str) -> dict:
        u = self.db.one("SELECT * FROM uploads WHERE id=? AND device_id=?", (uid, device_id))
        if not u:
            raise HTTPException(404, "Unknown upload")
        return u

    def _pub(self, u: dict) -> dict:
        return {"id": u["id"], "received": u["received"], "size": u["size"], "status": u["status"],
                "chunk_size": self.cfg.chunk_mb * 1024 * 1024, "media_id": u["media_id"]}

    def status(self, device_id: str, uid: str) -> dict:
        return self._pub(self._get(device_id, uid))

    def write_chunk(self, device_id: str, uid: str, offset: int, data: bytes) -> dict:
        u = self._get(device_id, uid)
        if u["status"] != "open":
            raise HTTPException(409, "Upload not open")
        if offset != u["received"]:           # client must continue exactly where the server is
            raise HTTPException(409, detail={"expected_offset": u["received"]})
        if offset + len(data) > u["size"] or len(data) > self.cfg.chunk_mb * 1024 * 1024 * 2:
            raise HTTPException(413, "Chunk exceeds declared size")
        with open(u["tmp_path"], "r+b") as f:
            f.seek(offset); f.write(data)
        self.db.run("UPDATE uploads SET received=? WHERE id=?", (offset + len(data), uid))
        return self.status(device_id, uid)

    def complete(self, device_id: str, uid: str) -> dict:
        u = self._get(device_id, uid)
        if u["status"] == "done":
            return self._pub(u)
        tmp = Path(u["tmp_path"])
        if u["received"] != u["size"] or tmp.stat().st_size != u["size"]:
            raise HTTPException(409, "Upload incomplete")
        ext = Path(u["filename"]).suffix.lower()
        if not sniff_ok(tmp, ext):
            tmp.unlink(missing_ok=True)
            self.db.run("UPDATE uploads SET status='rejected' WHERE id=?", (uid,))
            raise HTTPException(415, "File content does not match its type")
        dest = self.cfg.data_dir / "uploads" / f"{uid[:8]}_{u['filename']}"
        os.replace(tmp, dest)
        m = self.lib.add(dest, "phone", u["filename"])
        self.db.run("UPDATE uploads SET status='done', media_id=? WHERE id=?", (m["id"], uid))
        return self._pub(self.db.one("SELECT * FROM uploads WHERE id=?", (uid,)))

    def cancel(self, device_id: str, uid: str):
        u = self._get(device_id, uid)
        Path(u["tmp_path"]).unlink(missing_ok=True)
        self.db.run("UPDATE uploads SET status='cancelled' WHERE id=?", (uid,))
