"""Device pairing + session auth.

* The PC (loopback only) mints a one-time pairing code (5 min TTL, 5 attempts).
* The phone exchanges it for a random 256-bit device token. Only its SHA-256 is stored.
* Token is accepted as `Authorization: Bearer` (all methods) or the HttpOnly SameSite=Strict
  cookie (GET/HEAD only, for <img>/<video>/EventSource). State-changing calls therefore
  can't be forged cross-site.
"""
from __future__ import annotations
import hashlib, hmac, secrets, threading, time, uuid
from fastapi import HTTPException, Request
from .db import DB, now

COOKIE = "sr_session"
_LOOPBACK = {"127.0.0.1", "::1", "localhost"}
LOCAL_ADDRS: set[str] = set()   # this PC's own tailnet IP (PC reaching itself); peers cannot spoof it


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def is_local_admin(request: Request) -> bool:
    """True only for a direct loopback connection (not via a reverse proxy / tunnel)."""
    h = request.headers
    if any(k in h for k in ("x-forwarded-for", "forwarded", "x-real-ip", "tailscale-user-login")):
        return False
    return bool(request.client) and (request.client.host in _LOOPBACK or request.client.host in LOCAL_ADDRS)


def require_admin(request: Request):
    if not is_local_admin(request):
        raise HTTPException(403, "This endpoint is only available on the host PC")


class Auth:
    def __init__(self, db: DB, ttl: int):
        self.db, self.ttl = db, ttl
        self._lock = threading.Lock()
        self._code: dict | None = None
        self._fails: dict[str, list[float]] = {}

    # -- pairing --------------------------------------------------------------
    def new_pairing_code(self) -> dict:
        code = f"{secrets.randbelow(10**8):08d}"
        with self._lock:
            self._code = {"hash": _h(code), "expires": time.time() + self.ttl, "attempts": 0}
        return {"code": code, "expires_in": self.ttl}

    def pair(self, code: str, name: str, ip: str) -> str:
        with self._lock:
            recent = [t for t in self._fails.get(ip, []) if time.time() - t < 600]
            self._fails[ip] = recent
            if len(recent) >= 8:
                raise HTTPException(429, "Too many failed attempts; try later")
            c = self._code
            ok = bool(c) and time.time() < c["expires"] and c["attempts"] < 5
            if c and ok:
                c["attempts"] += 1
            if not ok or not hmac.compare_digest(c["hash"], _h(code.strip())):
                self._fails[ip].append(time.time())
                raise HTTPException(401, "Invalid or expired pairing code")
            self._code = None  # single use
        token = secrets.token_urlsafe(32)
        self.db.run("INSERT INTO devices(id,name,token_hash,created,last_seen,last_ip) VALUES(?,?,?,?,?,?)",
                    (uuid.uuid4().hex[:12], (name or "Phone")[:60], _h(token), now(), now(), ip))
        return token

    def local_login(self, ip: str) -> str:
        """Session for a browser on the host PC itself (caller must have passed require_admin)."""
        token = secrets.token_urlsafe(32)
        self.db.run("INSERT INTO devices(id,name,token_hash,created,last_seen,last_ip) VALUES(?,?,?,?,?,?)",
                    (uuid.uuid4().hex[:12], "This PC (browser)", _h(token), now(), now(), ip))
        return token

    # -- sessions -------------------------------------------------------------
    def device_for(self, request: Request) -> dict:
        token = None
        a = request.headers.get("authorization", "")
        if a.lower().startswith("bearer "):
            token = a[7:].strip()
        elif request.method in ("GET", "HEAD"):
            token = request.cookies.get(COOKIE)
        if not token:
            raise HTTPException(401, "Not authenticated")
        d = self.db.one("SELECT * FROM devices WHERE token_hash=? AND revoked=0", (_h(token),))
        if not d:
            raise HTTPException(401, "Session invalid or revoked")
        if now() - (d["last_seen"] or 0) > 15:
            ip = request.client.host if request.client else ""
            self.db.run("UPDATE devices SET last_seen=?, last_ip=? WHERE id=?", (now(), ip, d["id"]))
        return d

    def devices(self) -> list[dict]:
        rows = self.db.all("SELECT id,name,created,last_seen,last_ip,revoked FROM devices ORDER BY created DESC")
        for r in rows:
            r["online"] = (not r["revoked"]) and now() - (r["last_seen"] or 0) < 45
        return rows

    def revoke(self, device_id: str) -> bool:
        self.db.run("UPDATE devices SET revoked=1 WHERE id=?", (device_id,))
        return True
