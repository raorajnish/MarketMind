"""Reference product image tests (image side only — no video).

Hermetic: CAMPAIGN_DB is redirected to a temp file before the app import,
REFS_DIR is patched to a tmp dir per test, all Agnes HTTP is mocked, and no
real keys exist anywhere.

Covers:
- POST /api/uploads/reference: accepts jpeg/png/webp <=5MB (201 + ref_id);
  rejects other content types (400) and oversize files (400).
- POST /api/campaigns: wires a staged upload into refs/<run_id>/ref.<ext>
  and records reference_image_path in the stored brief; an unknown ref_id
  is ignored gracefully (the campaign is still created).
- GET /api/campaigns/{run_id}/reference: 200 + image when attached,
  404 when the brief had none.
- agnes_images.generate_image(..., reference_image=...): sends the "image"
  param for URL / data-URI / local-path inputs; falls back to a plain
  generation (no "image" key) when the local file is missing or unreadable.
- visual_designer: threads brief["reference_image_url"] (preferred) else
  brief["reference_image_path"] into generate_image — on the Agnes path
  only; the HF path never receives the kwarg.
"""
import asyncio
import base64
import json
import os
import tempfile

# Isolate the API's DB before importing the app (module-level Store reads env).
os.environ.setdefault("CAMPAIGN_DB",
                      os.path.join(tempfile.mkdtemp(), "test-refimg.db"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.agents import agnes_images as ag  # noqa: E402
from backend.agents import visual_designer as vd  # noqa: E402
from backend.api import main as api_main  # noqa: E402

MOCK_KEY = "agnes_mock_key_for_tests_only"
from io import BytesIO

from PIL import Image

_png = BytesIO()
Image.new("RGB", (32, 32)).save(_png, format="PNG", compress_level=0)
FAKE_PNG = _png.getvalue()
FAKE_URL = "https://cdn.example.test/img/abc123.png"
REF_URL = "https://shop.example.test/products/fertilizer.jpg"


# ------------------------------------------------------------- fakes
class _FakeResponse:
    def __init__(self, status=200, body=b"", ctype="application/json",
                 json_body=None):
        self.status_code = status
        self._body = body
        self.headers = {"content-type": ctype}
        self._json = json_body
        self.text = (body.decode("utf-8", "replace") if isinstance(body, bytes)
                     else str(body))

    def json(self):
        if self._json is not None:
            return self._json
        return json.loads(self.text or "{}")

    @property
    def content(self):
        return self._body


class _FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def _next(self, method, url, json=None):
        self.calls.append({"method": method, "url": url, "json": json})
        nxt = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    async def post(self, url, headers=None, json=None):
        return self._next("POST", url, json)

    async def get(self, url, headers=None, params=None):
        return self._next("GET", url)


def _patch_client(monkeypatch, script):
    import httpx as _httpx
    shared = _FakeClient(script)
    monkeypatch.setattr(_httpx, "AsyncClient", lambda *a, **k: shared)
    return shared


def _gen_script():
    return [
        _FakeResponse(200, json_body={"data": [{"url": FAKE_URL}],
                                     "created": 1}),
        _FakeResponse(200, body=FAKE_PNG, ctype="image/png"),
    ]


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(api_main, "REFS_DIR", tmp_path / "refs")

    async def _noop_execute(run_id, brief):
        return None

    monkeypatch.setattr(api_main, "_execute_run", _noop_execute)
    return TestClient(api_main.app, base_url="http://127.0.0.1")


def _brief(**over):
    b = {
        "product_name": "TestGrow",
        "description": "Fertilizer for testing",
        "target_audience": "Testers",
        "tone_hints": "bold",
        "launch_window": "2026-11-01",
        "video_duration": 5,
    }
    b.update(over)
    return b


# ------------------------------------------------------------- upload endpoint
def test_upload_accepts_png(client):
    r = client.post("/api/uploads/reference",
                    files={"file": ("ref.png", FAKE_PNG, "image/png")})
    assert r.status_code == 201, r.text
    ref_id = r.json()["ref_id"]
    assert len(ref_id) == 32
    staged = list((api_main.REFS_DIR).glob(f"{ref_id}.*"))
    assert len(staged) == 1 and staged[0].read_bytes() == FAKE_PNG


def test_upload_rejects_wrong_type(client):
    r = client.post("/api/uploads/reference",
                    files={"file": ("evil.txt", b"not an image",
                                    "text/plain")})
    assert r.status_code == 400, r.text
    assert "jpeg" in r.json()["detail"]


def test_upload_rejects_invalid_image_even_with_allowed_mime(client):
    response = client.post("/api/uploads/reference",
                           files={"file": ("invalid.png", b"not an image", "image/png")})
    assert response.status_code == 400


def test_upload_rejects_oversize(client):
    big = b"\x00" * (5 * 1024 * 1024 + 1)
    r = client.post("/api/uploads/reference",
                    files={"file": ("big.png", big, "image/png")})
    assert r.status_code == 400, r.text
    assert "5MB" in r.json()["detail"]


# ------------------------------------------------------------- campaign wiring
def test_create_campaign_wires_reference_file(client):
    r = client.post("/api/uploads/reference",
                    files={"file": ("ref.png", FAKE_PNG, "image/png")})
    ref_id = r.json()["ref_id"]

    r = client.post("/api/campaigns", json=_brief(reference_image_ref=ref_id))
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]

    # staged file moved into the run's dir, extension kept
    dest = api_main.REFS_DIR / run_id / "ref.png"
    assert dest.is_file() and dest.read_bytes() == FAKE_PNG
    assert not list(api_main.REFS_DIR.glob(f"{ref_id}.*"))  # staging empty

    # brief payload carries the absolute local path
    stored = api_main.store.get_run(run_id)
    assert stored is not None
    assert stored["brief"]["reference_image_path"] == str(dest.resolve())

    # admin preview serves it
    r = client.get(f"/api/campaigns/{run_id}/reference")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/png"
    assert r.content == FAKE_PNG


def test_create_campaign_unknown_ref_id_is_graceful(client):
    r = client.post("/api/campaigns",
                    json=_brief(reference_image_ref="0" * 32))
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    stored = api_main.store.get_run(run_id)
    assert "reference_image_path" not in stored["brief"]
    r = client.get(f"/api/campaigns/{run_id}/reference")
    assert r.status_code == 404


def test_reference_preview_404_without_reference(client):
    r = client.post("/api/campaigns", json=_brief())
    run_id = r.json()["run_id"]
    r = client.get(f"/api/campaigns/{run_id}/reference")
    assert r.status_code == 404


# ------------------------------------------------------------- agnes client
def test_generate_image_sends_url_reference(monkeypatch):
    holder = _patch_client(monkeypatch, _gen_script())

    async def go():
        return await ag.generate_image("a bag", MOCK_KEY,
                                       reference_image=REF_URL, timeout=5)

    data, info = asyncio.run(go())
    assert data == FAKE_PNG
    post = holder.calls[0]
    assert post["json"]["image"] == REF_URL


def test_generate_image_sends_data_uri_reference(monkeypatch):
    holder = _patch_client(monkeypatch, _gen_script())
    uri = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff"
                                                       + b"\x00" * 64).decode()

    async def go():
        return await ag.generate_image("a bag", MOCK_KEY,
                                       reference_image=uri, timeout=5)

    asyncio.run(go())
    assert holder.calls[0]["json"]["image"] == uri


def test_generate_image_embeds_local_path_as_data_uri(monkeypatch, tmp_path):
    holder = _patch_client(monkeypatch, _gen_script())
    p = tmp_path / "ref.png"
    p.write_bytes(FAKE_PNG)

    async def go():
        return await ag.generate_image("a bag", MOCK_KEY,
                                       reference_image=str(p), timeout=5)

    asyncio.run(go())
    sent = holder.calls[0]["json"]["image"]
    assert sent.startswith("data:image/png;base64,")
    assert base64.b64decode(sent.split(",", 1)[1]) == FAKE_PNG


def test_generate_image_falls_back_on_missing_file(monkeypatch, tmp_path):
    holder = _patch_client(monkeypatch, _gen_script())

    async def go():
        return await ag.generate_image(
            "a bag", MOCK_KEY,
            reference_image=str(tmp_path / "nope.png"), timeout=5)

    data, _ = asyncio.run(go())
    assert data == FAKE_PNG  # campaign survives the bad reference
    assert "image" not in holder.calls[0]["json"]


def test_generate_image_falls_back_on_unknown_format(monkeypatch, tmp_path):
    holder = _patch_client(monkeypatch, _gen_script())
    p = tmp_path / "ref.bin"
    p.write_bytes(b"\x00" * 128)

    async def go():
        return await ag.generate_image("a bag", MOCK_KEY,
                                       reference_image=str(p), timeout=5)

    asyncio.run(go())
    assert "image" not in holder.calls[0]["json"]


def test_generate_image_without_reference_unchanged(monkeypatch):
    holder = _patch_client(monkeypatch, _gen_script())

    async def go():
        return await ag.generate_image("a bag", MOCK_KEY, timeout=5)

    asyncio.run(go())
    assert "image" not in holder.calls[0]["json"]


# ------------------------------------------------------------- visual_designer
class _FakeAgnesNS:
    """Stands in for vd._agnes: records generate_image kwargs."""

    IMAGE_MODEL = "agnes-image-2.1-flash"

    class AgnesImageError(Exception):
        pass

    def __init__(self, assets_dir):
        self.calls = []
        self._assets_dir = assets_dir

    @staticmethod
    def resolve_agnes_key():
        return MOCK_KEY

    async def generate_image(self, prompt, key, **kw):
        self.calls.append({"prompt": prompt, "key": key, "kw": kw})
        return FAKE_PNG, {"model": self.IMAGE_MODEL, "latency_ms": 5,
                          "retries": 0}

    def save_png(self, run_id, aid, png):
        d = self._assets_dir / run_id
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{aid}.png").write_bytes(png)

    def asset_url(self, run_id, aid):
        return f"/api/campaigns/{run_id}/assets/{aid}.png"


def _viz_state(brief_extra):
    from backend.orchestrator.state import GraphState
    brief = {"product_name": "TestGrow", "description": "fertilizer"}
    brief.update(brief_extra)
    assets = [{
        "id": "instagram_post", "type": "instagram_post", "version": 1,
        "content": {"text": "Grow more."}, "status": "approved",
        "origin_agent": "social_copywriter", "region": None,
        "source_asset_id": None,
    }]
    return GraphState(run_id="run_refviz", brief=brief,
                      brand_voice={"persona": "earthy"}, assets=assets,
                      critiques=[])


def _run_viz(monkeypatch, tmp_path, state):
    from backend import config as cfg_mod
    fake_settings = tmp_path / "settings.json"
    fake_settings.write_text("{}")
    monkeypatch.setattr(cfg_mod, "_SETTINGS_PATH", str(fake_settings))
    monkeypatch.setattr(cfg_mod, "_SETTINGS_DIR", str(tmp_path))
    fake = _FakeAgnesNS(tmp_path / "assets")
    monkeypatch.setattr(vd, "_agnes", fake)

    async def go():
        q = asyncio.Queue()
        cfg = {"configurable": {"event_queue": q, "run_id": "run_refviz",
                                "mode": "demo"}}
        return await vd.node(state, cfg)

    updates = asyncio.run(go())
    return fake, updates


def test_visual_designer_prefers_url_reference(monkeypatch, tmp_path):
    fake, updates = _run_viz(
        monkeypatch, tmp_path,
        _viz_state({"reference_image_url": REF_URL,
                    "reference_image_path": "/tmp/ignored.png"}))
    assert len(fake.calls) == 3
    for c in fake.calls:
        assert c["kw"]["reference_image"] == REF_URL
    for a in updates["assets"]:
        assert a["content"]["reference_used"] is True


def test_visual_designer_falls_back_to_path_reference(monkeypatch, tmp_path):
    fake, updates = _run_viz(
        monkeypatch, tmp_path,
        _viz_state({"reference_image_url": "",
                    "reference_image_path": "/tmp/ref.png"}))
    assert len(fake.calls) == 3
    for c in fake.calls:
        assert c["kw"]["reference_image"] == "/tmp/ref.png"
    assert updates["assets"][0]["content"]["reference_used"] is True


def test_visual_designer_no_reference_no_kwarg(monkeypatch, tmp_path):
    fake, updates = _run_viz(monkeypatch, tmp_path, _viz_state({}))
    assert len(fake.calls) == 3
    for c in fake.calls:
        assert "reference_image" not in c["kw"]
    assert updates["assets"][0]["content"]["reference_used"] is False


def test_visual_designer_hf_path_never_gets_kwarg(monkeypatch, tmp_path):
    from backend import config as cfg_mod
    fake_settings = tmp_path / "settings.json"
    fake_settings.write_text("{}")
    monkeypatch.setattr(cfg_mod, "_SETTINGS_PATH", str(fake_settings))
    monkeypatch.setattr(cfg_mod, "_SETTINGS_DIR", str(tmp_path))
    fake = _FakeAgnesNS(tmp_path / "assets")  # records kwargs like HF would
    monkeypatch.setattr(vd, "_select_image_backend",
                        lambda: (fake, "hf_tok", "hf-model"))

    async def go():
        q = asyncio.Queue()
        cfg = {"configurable": {"event_queue": q, "run_id": "run_refviz",
                                "mode": "demo"}}
        return await vd.node(_viz_state({"reference_image_url": REF_URL}),
                             cfg)

    asyncio.run(go())
    assert len(fake.calls) == 3
    for c in fake.calls:
        assert "reference_image" not in c["kw"]


def test_orchestrator_brief_keeps_reference_fields():
    """Regression: the runner re-validates via orchestrator Brief — the
    reference fields must survive, or visual/video agents never see them."""
    from backend.orchestrator.state import Brief
    b = Brief(product_name="x", description="y",
              reference_image_url="http://e/x.jpg",
              reference_image_ref="abc123",
              reference_image_path="/tmp/r.jpg")
    d = b.model_dump()
    assert d["reference_image_url"] == "http://e/x.jpg"
    assert d["reference_image_ref"] == "abc123"
    assert d["reference_image_path"] == "/tmp/r.jpg"
