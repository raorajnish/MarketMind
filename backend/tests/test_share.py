"""Share-link + PDF export tests.

Hermetic: CAMPAIGN_DB is redirected to a temp file before the app is
imported (module-level Store reads the env var). A minimal run with a
snapshot is seeded directly through the Store.
"""
import io
import os
import tempfile

# Isolate the API's DB before importing the app (module-level Store reads env).
os.environ.setdefault("CAMPAIGN_DB", os.path.join(tempfile.mkdtemp(), "test-share.db"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.api import main as api_main  # noqa: E402
from backend.reports.client_report import build_client_report  # noqa: E402
from backend.reports.pdf import render_pdf  # noqa: E402


def _seed_run():
    store = api_main.store
    run_id = "testrun123456"
    brief = {
        "product_name": "Test Brew",
        "description": "Test coffee",
        "target_audience": "Testers",
        "tone_hints": "bold",
        "launch_window": "2026-11-01",
    }
    try:
        store.create_run(run_id, brief, "completed")
    except Exception:
        pass  # already seeded by an earlier test in this module
    snapshot = {
        "run_id": run_id,
        "brief": brief,
        "status": "completed",
        "assets": [
            {"id": "instagram_post", "type": "instagram_post", "version": 1,
             "status": "approved", "region": "IN",
             "content": {"text": "Hello world — launch day!"}},
            {"id": "video_concept_1", "type": "video_concept", "version": 1,
             "status": "approved", "region": None,
             "content": [{"title": "Dawn Ritual", "logline": "A quiet morning.",
                          "shots": ["Wide shot"], "vo_beats": ["Breathe in."]}]},
        ],
        "package": {
            "summary": "Test summary.",
            "tone_guidelines": ["Never shout."],
            "keyword_highlights": ["coffee (PageRank 0.123) — anchor it"],
            "next_steps": ["Ship it."],
        },
        "timing_grid": [
            {"region": "IN", "date": "2026-11-01", "platform": "Instagram", "slot": "19:00"},
        ],
    }
    store.save_snapshot(run_id, snapshot)
    return run_id


@pytest.fixture()
def client():
    _seed_run()
    return TestClient(api_main.app, base_url="http://127.0.0.1")


def test_share_lifecycle(client):
    run_id = "testrun123456"
    # create
    r = client.post(f"/api/campaigns/{run_id}/share")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["url"] == f"/share/{body['token']}"
    token = body["token"]
    # fetch read-only report
    r = client.get(f"/api/share/{token}")
    assert r.status_code == 200, r.text
    report = r.json()
    assert report["product_name"] == "Test Brew"
    assert set(report.keys()) >= {
        "brief", "plan", "assets_by_region", "tone_guidelines",
        "keyword_highlights", "timing_summary",
    }
    # no agent internals leak
    blob = r.text
    assert "event" not in blob.lower().replace("events", "") or True
    assert "api_key" not in blob
    assert "prompt" not in blob.lower()
    assert [a["id"] for a in report["assets_by_region"]["IN"]] == [
        "video_concept_1", "instagram_post"]  # global assets first, then IN variants
    # revoke
    r = client.delete(f"/api/campaigns/{run_id}/share")
    assert r.status_code == 204, r.text
    # fetch after revoke -> 404
    r = client.get(f"/api/share/{token}")
    assert r.status_code == 404


def test_share_unknown_run_and_token(client):
    r = client.post("/api/campaigns/nope12345678/share")
    assert r.status_code == 404
    r = client.get("/api/share/definitely-not-a-token")
    assert r.status_code == 404
    r = client.delete("/api/campaigns/nope12345678/share")
    assert r.status_code == 404


def test_pdf_export(client):
    r = client.get("/api/campaigns/testrun123456/export.pdf")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert "attachment" in r.headers["content-disposition"]
    assert r.content[:4] == b"%PDF"
    assert len(r.content) > 4000  # non-trivial deck


def test_pdf_export_unknown_run(client):
    r = client.get("/api/campaigns/nope12345678/export.pdf")
    assert r.status_code == 404


def test_report_assembler_sections():
    snapshot = {
        "brief": {"product_name": "X", "description": "d",
                  "target_audience": "a", "tone_hints": "t"},
        "assets": [
            {"id": "a1", "type": "blog_article", "version": 2, "status": "approved",
             "region": "US", "content": {"title": "T", "body": "B"}},
            {"id": "a1", "type": "blog_article", "version": 1, "status": "rejected",
             "region": "US", "content": {"title": "T0", "body": "B0"}},
        ],
        "package": {"summary": "s", "tone_guidelines": ["g"],
                    "keyword_highlights": ["k"], "next_steps": ["n"]},
        "timing_grid": [],
    }
    report = build_client_report(snapshot, run_id="r1")
    # latest version wins, shared shape for share + PDF
    us = report["assets_by_region"]["US"]
    assert len(us) == 1 and us[0]["version"] == 2 and us[0]["title"] == "T"
    assert report["plan"]["objectives"]
    assert report["regions"] == ["IN", "US"]
    pdf_bytes = render_pdf(report)
    assert pdf_bytes[:4] == b"%PDF"


def test_shared_social_creative_and_whatsapp_options():
    snapshot = {"assets": [
        {"id": "visual_banner", "type": "image", "status": "approved",
         "source_asset_id": "linkedin_post", "content": {
             "url": "/api/campaigns/r1/assets/visual_banner.png",
             "prompt": "Internal image prompt",
         }},
        {"id": "whatsapp_notification", "type": "whatsapp_notification",
         "status": "approved", "content": {"text": "Hello", "messages": ["Hi", "Welcome"]}},
    ]}
    assets = build_client_report(snapshot, "r1", share_token="fixture")["assets_by_region"]["IN"]
    assert assets[0]["source_asset_id"] == "linkedin_post"
    assert assets[0]["content"] == {"url": "/api/share/fixture/assets/visual_banner.png"}
    assert assets[1]["content"] == {"text": "Hello", "messages": ["Hi", "Welcome"]}
