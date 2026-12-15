"""Media library: indexed PC folders + phone uploads, thumbnails, path allowlisting."""
from __future__ import annotations
import hashlib, shutil, subprocess, uuid
from pathlib import Path
from PIL import Image, ImageOps
from .config import Settings
from .db import DB, now

IMG = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
VID = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
        ".heic": "image/heic", ".heif": "image/heif", ".mp4": "video/mp4", ".mov": "video/quicktime",
        ".m4v": "video/mp4", ".webm": "video/webm", ".mkv": "video/x-matroska"}


def kind_of(name: str) -> str | None:
    e = Path(name).suffix.lower()
    return "image" if e in IMG else "video" if e in VID else None


def sniff_ok(path: Path, ext: str) -> bool:
    """Check magic bytes match the claimed type (don't trust extensions/MIME from the client)."""
    with open(path, "rb") as f:
        h = f.read(32)
    if ext in (".jpg", ".jpeg"): return h[:3] == b"\xff\xd8\xff"
    if ext == ".png": return h[:8] == b"\x89PNG\r\n\x1a\n"
    if ext == ".webp": return h[:4] == b"RIFF" and h[8:12] == b"WEBP"
    if ext in (".heic", ".heif", ".mp4", ".m4v", ".mov"): return h[4:8] == b"ftyp"
    if ext in (".webm", ".mkv"): return h[:4] == b"\x1a\x45\xdf\xa3"
    return False


class MediaLibrary:
    def __init__(self, db: DB, cfg: Settings):
        self.db, self.cfg = db, cfg
        self.ffmpeg = shutil.which("ffmpeg")

    def allowed_roots(self) -> list[Path]:
        return [self.cfg.data_dir / "uploads", *self.cfg.library_dirs]

    def path_allowed(self, p: Path) -> bool:
        p = p.resolve()
        return any(p == r or r in p.parents for r in self.allowed_roots())

    def _thumb(self, mid: str, path: Path, kind: str) -> str | None:
        out = self.cfg.data_dir / "thumbs" / f"{mid}.jpg"
        try:
            if kind == "image":
                with Image.open(path) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((360, 360))
                    im.save(out, "JPEG", quality=78)
            elif self.ffmpeg:
                subprocess.run([self.ffmpeg, "-y", "-loglevel", "error", "-ss", "1", "-i", str(path),
                                "-frames:v", "1", "-vf", "scale=360:-2", str(out)], timeout=30, check=True)
            else:
                return None
            return str(out) if out.exists() else None
        except Exception:
            return None

    def add(self, path: Path, source: str, name: str | None = None) -> dict | None:
        path = path.resolve()
        kind = kind_of(path.name)
        if not kind or not self.path_allowed(path):
            return None
        existing = self.db.one("SELECT * FROM media WHERE path=?", (str(path),))
        if existing:
            return existing
        mid = hashlib.sha1(str(path).encode()).hexdigest()[:16] if source == "pc" else uuid.uuid4().hex[:16]
        thumb = self._thumb(mid, path, kind)
        self.db.run("INSERT INTO media(id,name,path,kind,size,source,folder,created,thumb_path) VALUES(?,?,?,?,?,?,?,?,?)",
                    (mid, name or path.name, str(path), kind, path.stat().st_size, source,
                     path.parent.name, now() if source == "phone" else path.stat().st_mtime, thumb))
        return self.db.one("SELECT * FROM media WHERE id=?", (mid,))

    def scan(self) -> int:
        n = 0
        for root in self.cfg.library_dirs:
            for p in root.rglob("*"):
                if p.is_file() and kind_of(p.name) and self.add(p, "pc"):
                    n += 1
        return n

    def list(self, q: str = "", kind: str = "", folder: str = "", source: str = "",
             limit: int = 200, offset: int = 0) -> list[dict]:
        sql, a = "SELECT id,name,kind,size,source,folder,created,thumb_path IS NOT NULL AS has_thumb FROM media WHERE 1=1", []
        if q: sql += " AND name LIKE ?"; a.append(f"%{q}%")
        if kind in ("image", "video"): sql += " AND kind=?"; a.append(kind)
        if folder: sql += " AND folder=?"; a.append(folder)
        if source in ("pc", "phone"): sql += " AND source=?"; a.append(source)
        sql += " ORDER BY created DESC LIMIT ? OFFSET ?"
        return self.db.all(sql, [*a, min(limit, 500), offset])

    def folders(self) -> list[dict]:
        return self.db.all("SELECT folder, COUNT(*) AS count FROM media GROUP BY folder ORDER BY count DESC")

    def get(self, mid: str) -> dict | None:
        return self.db.one("SELECT * FROM media WHERE id=?", (mid,))

    def resolve(self, ids: list[str]) -> list[dict]:
        out = []
        for i in ids:
            m = self.get(i)
            if m and self.path_allowed(Path(m["path"])):
                out.append(m)
        return out

    def latest(self, n: int = 12, kind: str = "") -> list[str]:
        return [m["id"] for m in self.list(kind=kind, limit=n)]
