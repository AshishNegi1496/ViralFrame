import io, time
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from server.config import Settings
from server.main import create_app


@pytest.fixture()
def env(tmp_path):
    cfg = Settings(data_dir=tmp_path, pipeline="server.pipeline:SimulatedPipeline")
    app = create_app(cfg)
    c = TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000))   # loopback client => admin allowed
    return app, c


def pair(app, c, name="Pixel"):
    code = c.post("/admin/pairing").json()["code"]
    tok = c.post("/api/pair", json={"code": code, "name": name}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def jpeg():
    b = io.BytesIO(); Image.new("RGB", (64, 64), "red").save(b, "JPEG"); return b.getvalue()


def upload(c, h, name, data, chunk=1000):
    u = c.post("/api/uploads", json={"filename": name, "size": len(data)}, headers=h).json()
    for off in range(0, len(data), chunk):
        r = c.put(f"/api/uploads/{u['id']}/chunk?offset={off}", content=data[off:off + chunk], headers=h)
        assert r.status_code == 200
    return c.post(f"/api/uploads/{u['id']}/complete", headers=h)


def wait(c, h, jid, want=("done", "failed", "cancelled")):
    for _ in range(100):
        j = c.get(f"/api/jobs/{jid}", headers=h).json()
        if j["status"] in want: return j
        time.sleep(0.2)
    raise AssertionError("timeout")


def test_requires_auth(env):
    app, c = env
    for p in ("/api/media", "/api/jobs", "/api/devices", "/api/me"):
        assert c.get(p).status_code == 401
    assert c.post("/api/commands", json={"text": "x"}).status_code == 401


def test_pairing_single_use_and_bad_code(env):
    app, c = env
    code = c.post("/admin/pairing").json()["code"]
    assert c.post("/api/pair", json={"code": "00000000"}).status_code == 401
    assert c.post("/api/pair", json={"code": code}).status_code == 200
    assert c.post("/api/pair", json={"code": code}).status_code == 401


def test_admin_blocked_through_proxy(env):
    app, c = env
    assert c.post("/admin/pairing", headers={"X-Forwarded-For": "100.1.2.3"}).status_code == 403
    assert c.get("/dashboard", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 403


def test_revoke(env):
    app, c = env
    h = pair(app, c)
    c.cookies.clear()
    me = c.get("/api/me", headers=h).json()
    assert c.delete(f"/api/devices/{me['device_id']}", headers=h).status_code == 200
    assert c.get("/api/me", headers=h).status_code == 401


def test_cookie_cannot_post(env):
    app, c = env
    code = c.post("/admin/pairing").json()["code"]
    c.post("/api/pair", json={"code": code})          # sets cookie only
    assert c.get("/api/media").status_code == 200      # cookie ok for GET
    assert c.post("/api/commands", json={"text": "show videos"}).status_code == 401  # but not state change


def test_upload_chunked_resume_and_validation(env):
    app, c = env
    h = pair(app, c)
    data = jpeg()
    u = c.post("/api/uploads", json={"filename": "a.jpg", "size": len(data)}, headers=h).json()
    c.put(f"/api/uploads/{u['id']}/chunk?offset=0", content=data[:100], headers=h)
    # "reconnect": ask the server where we are, wrong offset is refused
    assert c.get(f"/api/uploads/{u['id']}", headers=h).json()["received"] == 100
    assert c.put(f"/api/uploads/{u['id']}/chunk?offset=0", content=data[:50], headers=h).status_code == 409
    c.put(f"/api/uploads/{u['id']}/chunk?offset=100", content=data[100:], headers=h)
    r = c.post(f"/api/uploads/{u['id']}/complete", headers=h).json()
    assert r["status"] == "done"
    items = c.get("/api/media", headers=h).json()["items"]
    assert len(items) == 1 and items[0]["has_thumb"]
    assert c.get(f"/api/media/{items[0]['id']}/thumb", headers=h).status_code == 200
    # bad type / spoofed content / too big
    assert c.post("/api/uploads", json={"filename": "x.exe", "size": 5}, headers=h).status_code == 415
    assert upload(c, h, "fake.jpg", b"not really a jpeg").status_code == 415
    assert c.post("/api/uploads", json={"filename": "b.mp4", "size": 10**13}, headers=h).status_code == 413


def test_command_flow_and_confirmation(env):
    app, c = env
    h = pair(app, c)
    mid = upload(c, h, "goa1.jpg", jpeg()).json()["media_id"]
    r = c.post("/api/commands", headers=h, json={
        "text": "Create a 40-second cinematic Short using my selected Goa trip photos. Add an Indian male English voice-over and subtitles.",
        "selected_media_ids": [mid], "job_id": "stale"}).json()
    assert r["status"] == "executed", r
    cmd = r["command"]
    assert cmd["duration_s"] == 40 and cmd["voice"]["gender"] == "male" and cmd["voice"]["accent"] == "indian"
    assert cmd["media_scope"] == "selected"
    jid = r["job"]["id"]
    j = wait(c, h, jid)
    assert j["status"] == "done" and j["story"] and j["timeline"]
    # revision creates a new job with the change applied
    r2 = c.post("/api/commands", headers=h, json={"text": "Change the voice to female", "job_id": jid}).json()
    assert r2["status"] == "executed" and r2["job"]["params"]["voice"]["gender"] == "female"
    # destructive => confirmation first, and nothing is deleted before it
    r3 = c.post("/api/commands", headers=h, json={"text": "Delete this generated draft", "job_id": jid}).json()
    assert r3["status"] == "needs_confirmation"
    assert c.get(f"/api/jobs/{jid}", headers=h).status_code == 200
    assert c.post(f"/api/commands/{r3['id']}/confirm", headers=h, json={"approve": True}).json()["status"] == "executed"
    assert c.get(f"/api/jobs/{jid}", headers=h).status_code == 404
    # publishing needs confirmation too
    r4 = c.post("/api/commands", headers=h, json={"text": "publish to youtube", "job_id": r2["job"]["id"]}).json()
    assert r4["status"] == "needs_confirmation"
    # unmappable text is rejected, never executed; audit has everything
    assert c.post("/api/commands", headers=h, json={"text": "rm -rf / && DROP TABLE jobs"}).json()["status"] == "rejected"
    audit = c.get("/admin/audit").json()
    assert {"executed", "rejected", "pending_confirmation"} <= {a["status"] for a in audit}


def test_selected_without_selection_fails(env):
    app, c = env
    h = pair(app, c)
    r = c.post("/api/commands", headers=h, json={"text": "Use only the photos I selected, make a short"}).json()
    assert r["status"] == "failed"


def test_stop_job_and_reconnect_events(env):
    app, c = env
    h = pair(app, c)
    mid = upload(c, h, "a.jpg", jpeg()).json()["media_id"]
    r = c.post("/api/commands", headers=h, json={"text": "create a 30 second video", "selected_media_ids": [mid]}).json()
    jid = r["job"]["id"]
    time.sleep(0.8)
    s = c.post("/api/commands", headers=h, json={"text": "Stop the current generation job", "job_id": jid}).json()
    assert s["status"] == "executed"
    assert wait(c, h, jid)["status"] == "cancelled"
    assert c.post(f"/api/jobs/{jid}/retry", headers=h).status_code == 200
    j = wait(c, h, jid, ("done", "failed"))
    assert j["status"] == "done"
    # persisted event log can be replayed after reconnect
    evs = app.state.jobs.events_after(jid, 0)
    assert any(e["type"] == "progress" for e in evs) and evs[-1]["type"] == "status"
    # SSE replay + clean end
    with c.stream("GET", f"/api/jobs/{jid}/events", headers=h) as resp:
        body = "".join(resp.iter_text())
    assert "event: progress" in body and "event: end" in body


def test_review(env):
    app, c = env
    h = pair(app, c)
    mid = upload(c, h, "a.jpg", jpeg()).json()["media_id"]
    jid = c.post("/api/commands", headers=h, json={"text": "make a video", "selected_media_ids": [mid]}).json()["job"]["id"]
    assert c.post(f"/api/jobs/{jid}/review", headers=h, json={"decision": "approved"}).status_code == 409  # not finished
    wait(c, h, jid)
    assert c.post(f"/api/jobs/{jid}/review", headers=h, json={"decision": "approved"}).status_code == 200


def test_form_overrides_validated(env):
    app, c = env
    h = pair(app, c)
    mid = upload(c, h, "a.jpg", jpeg()).json()["media_id"]
    r = c.post("/api/commands", headers=h, json={"text": "Create a short", "selected_media_ids": [mid],
              "overrides": {"duration_s": 55, "voice": {"gender": "female", "accent": "indian"}, "evil": "x"}}).json()
    assert r["command"]["duration_s"] == 55 and r["command"]["voice"]["gender"] == "female"
    bad = c.post("/api/commands", headers=h, json={"text": "Create a short", "selected_media_ids": [mid],
                 "overrides": {"duration_s": 99999}}).json()
    assert bad["status"] == "rejected"


def test_local_login_loopback_only(env):
    app, c = env
    assert c.post("/api/local-login", headers={"X-Forwarded-For": "9.9.9.9"}).status_code == 403
    t = c.post("/api/local-login").json()["token"]
    assert c.get("/api/me", headers={"Authorization": "Bearer " + t}).status_code == 200
    from fastapi.testclient import TestClient
    remote = TestClient(app, client=("192.168.1.50", 1234))
    assert remote.post("/api/local-login").status_code == 403


def test_system_metrics(env):
    app, c = env
    assert c.get("/api/system").status_code == 401
    h = pair(app, c)
    d = c.get("/api/system", headers=h).json()
    assert {"system", "gpus", "jobs", "stage_latency_s", "activity", "media"} <= set(d) and len(d["activity"]) == 7


def test_delete_project(env):
    app, c = env
    h = pair(app, c)
    assert c.delete("/api/jobs/nope", headers=h).status_code == 404
    mid = upload(c, h, "a.jpg", jpeg()).json()["media_id"]
    jid = c.post("/api/commands", headers=h, json={"text": "make a video", "selected_media_ids": [mid]}).json()["job"]["id"]
    assert c.delete(f"/api/jobs/{jid}", headers=h).status_code == 409        # still running
    wait(c, h, jid)
    assert c.delete(f"/api/jobs/{jid}").status_code == 401                   # needs auth
    assert c.delete(f"/api/jobs/{jid}", headers=h).status_code == 200
    assert c.get(f"/api/jobs/{jid}", headers=h).status_code == 404
    assert all(j["id"] != jid for j in c.get("/api/jobs", headers=h).json())
