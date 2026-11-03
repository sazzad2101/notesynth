"""22 Oct: the bug button - any signed-in user reports, only the system administrator reads."""
import io

from PIL import Image

from test_admin import w  # noqa: F401  (admin, lecturer, student fixture)


def png():
    b = io.BytesIO(); Image.new("RGB", (40, 30), "red").save(b, "PNG"); return b.getvalue()


def test_report_goes_to_the_admin_only(w, tmp_path, monkeypatch):
    from notesynth.services import bugs
    monkeypatch.setattr(bugs, "UPLOAD_DIR", tmp_path)
    c, admin, st, lec = w["c"], w["admin"], w["st"], w["lec"]
    form = {"text": "Heading shortcut doesn't work", "page": "?p=class&c=1&v=synth&w=2",
            "where": "My classes › Computer Networks › Synthesised › Week 2",
            "browser": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15"}
    r = c.post("/bugs", data=form, files={"file": ("shot.png", png(), "image/png")}, headers=st)
    assert r.status_code == 200 and r.json()["status"] == "new"
    assert c.post("/bugs", data={"text": "Dashboard chart is empty"}, headers=lec).status_code == 200
    for _ in range(8):                                     # no limit while testing
        assert c.post("/bugs", data={"text": "again"}, headers=st).status_code == 200
    assert c.post("/bugs", data={"text": "   "}, headers=st).status_code == 400
    assert c.post("/bugs", data={"text": "x"}, files={"file": ("a.txt", b"hello", "text/plain")}, headers=st).status_code == 400
    assert c.post("/bugs", data={"text": "x"}, files={"file": ("a.png", b"not an image", "image/png")}, headers=st).status_code == 400
    assert c.post("/bugs", data={"text": "signed out"}).status_code in (401, 403)
    for who in (st, lec):                                  # nobody but the admin can read them
        assert c.get("/admin/bugs", headers=who).status_code == 403
        assert c.get("/admin/bugs/new-count", headers=who).status_code == 403
    v = c.get("/admin/bugs", headers=admin).json()
    assert v["counts"] == {"new": 10, "seen": 0, "fixed": 0}
    first = next(x for x in v["reports"] if x["text"] == "Heading shortcut doesn't work")
    assert first["where"].endswith("Week 2") and first["page"] == "?p=class&c=1&v=synth&w=2"
    assert first["role"] == "student" and first["email"] == "s@mail.apu.edu.my" and first["has_screenshot"]
    shot = c.get(f"/admin/bugs/{first['id']}/screenshot", headers=admin)
    assert shot.status_code == 200 and shot.headers["content-type"] == "image/png"
    assert c.get(f"/admin/bugs/{first['id']}/screenshot", headers=st).status_code == 403
    assert c.post(f"/admin/bugs/{first['id']}/status", json={"status": "seen"}, headers=admin).json()["status"] == "seen"
    assert c.post(f"/admin/bugs/{first['id']}/status", json={"status": "fixed"}, headers=st).status_code == 403
    assert c.post(f"/admin/bugs/{first['id']}/status", json={"status": "gone"}, headers=admin).status_code == 400
    assert c.get("/admin/bugs/new-count", headers=admin).json() == {"new": 9}
    assert c.delete(f"/admin/bugs/{first['id']}", headers=admin).status_code == 200
    assert not list(tmp_path.rglob("*.png"))               # its screenshot is deleted too
    assert c.get(f"/admin/bugs/{first['id']}/screenshot", headers=admin).status_code == 404


def test_browser_label():
    from notesynth.ui.admin import browser_label
    assert browser_label("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
                         "Version/18.0 Safari/605.1.15") == "Safari on Mac"
    assert browser_label("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36 "
                         "Edg/131.0") == "Edge on Windows"
    assert browser_label("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) CriOS/131.0 Mobile Safari") == "Chrome on iPhone"
    assert browser_label("") == "unknown browser"
