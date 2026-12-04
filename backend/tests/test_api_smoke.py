from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api import main
from backend.db.store import Store


def test_api_requests_and_browser_preflight():
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/providers").status_code == 200
    response = client.options(
        "/api/campaigns",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert "POST" in response.headers["access-control-allow-methods"]


def test_workspace_requires_sign_in_when_configured(monkeypatch, tmp_path):
    monkeypatch.setenv("MARKETMIND_ADMIN_TOKEN", "test-workspace-token")
    monkeypatch.setattr(main, "store", Store(str(tmp_path / "workspace.db")))
    client = TestClient(app, base_url="https://workspace.example")
    assert client.get("/api/campaigns").status_code == 401
    assert client.put("/api/settings", json={"scope": "global"}).status_code == 401
    assert client.post("/api/session", json={"token": "wrong"}).status_code == 401
    response = client.post("/api/session", json={"token": "test-workspace-token"})
    assert response.status_code == 200
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Secure" in response.headers["set-cookie"]
    assert client.get("/api/campaigns").json() == []


def test_events_resume_after_last_event_id(monkeypatch, tmp_path):
    store = Store(str(tmp_path / "events.db"))
    store.create_run("resume", {}, "running")
    store.append_event("resume", {"type": "run_started"})
    event_id = store.get_events("resume", after_id=0)[0]["id"]
    store.append_event("resume", {"type": "run_completed", "data": {"snapshot": {"assets": []}}})
    monkeypatch.setattr(main, "store", store)
    client = TestClient(app, base_url="http://127.0.0.1")
    response = client.get("/api/campaigns/resume/events", headers={"Last-Event-ID": str(event_id)})
    assert response.status_code == 200
    assert "run_started" not in response.text
    assert "run_completed" in response.text
    assert store.get_snapshot("resume")["status"] == "completed"


def test_company_profile_and_rerun_keep_original_brief(monkeypatch, tmp_path):
    from pathlib import Path

    async def skip_execution(run_id, brief):
        pass

    store = Store(str(tmp_path / "campaigns.db"))
    monkeypatch.setattr(main, "store", store)
    monkeypatch.setattr(main, "REFS_DIR", tmp_path / "refs")
    monkeypatch.setattr(main, "_execute_run", skip_execution)
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.put("/api/company-profile", json={"name": "Riverstone", "audience": "Commuters"}).status_code == 200
    assert client.get("/api/company-profile").json()["name"] == "Riverstone"

    response = client.post("/api/campaigns", json={"product_name": "Refill Bottle", "description": "Reusable steel bottle"})
    assert response.status_code == 200
    original_id = response.json()["run_id"]
    assert client.post(f"/api/campaigns/{original_id}/rerun").status_code == 409
    original = store.get_run(original_id)["brief"]
    assert original["company_profile"]["name"] == "Riverstone"
    assert original["target_audience"] == "Commuters"

    image = main.REFS_DIR / original_id / "ref.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"fixture image")
    original["reference_image_path"] = str(image)
    copy_id = "abcdef012345"
    store.create_run(copy_id, original, "failed")
    stored_image = main.REFS_DIR / copy_id / image.name
    stored_image.parent.mkdir()
    stored_image.write_bytes(image.read_bytes())

    assert client.put("/api/company-profile", json={"name": "New profile"}).status_code == 200
    rerun = client.post(f"/api/campaigns/{copy_id}/rerun")
    assert rerun.status_code == 201, rerun.text
    new_id = rerun.json()["run_id"]
    brief = store.get_run(new_id)["brief"]
    assert new_id != copy_id
    assert brief["rerun_of"] == copy_id
    assert brief["company_profile"]["name"] == "Riverstone"
    assert Path(brief["reference_image_path"]).parent.name == new_id
    assert Path(brief["reference_image_path"]).read_bytes() == b"fixture image"
    assert store.get_run(copy_id)["status"] == "failed"

def test_public_share_only_serves_approved_media_until_revoked(monkeypatch, tmp_path):
    from backend.agents import hf_images

    monkeypatch.setenv("MARKETMIND_ADMIN_TOKEN", "test-workspace-token")
    store = Store(str(tmp_path / "share.db"))
    monkeypatch.setattr(main, "store", store)
    monkeypatch.setattr(hf_images, "ASSETS_DIR", tmp_path / "assets")
    run_id = "a123456789bc"
    run_dir = hf_images.ASSETS_DIR / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "approved.png").write_bytes(b"approved image")
    (run_dir / "draft.png").write_bytes(b"draft image")
    store.create_run(run_id, {}, "completed")
    store.save_snapshot(run_id, {"assets": [
        {"id": name, "type": "image", "status": name, "content": {
            "url": f"/api/campaigns/{run_id}/assets/{name}.png",
            "prompt": "private image prompt",
        }}
        for name in ("approved", "draft")
    ]})
    token = store.create_share(run_id)["token"]
    client = TestClient(app, base_url="https://workspace.example")
    endpoint = f"/api/share/{token}"
    response = client.get(endpoint)
    assert response.status_code == 200
    assert "private image prompt" not in response.text
    assets = response.json()["assets_by_region"]["IN"]
    assert [asset["id"] for asset in assets] == ["approved"]
    assert client.get(assets[0]["content"]["url"]).content == b"approved image"
    assert client.get(f"{endpoint}/assets/draft.png").status_code == 404
    store.revoke_share(run_id)
    assert client.get(f"{endpoint}/assets/approved.png").status_code == 404
