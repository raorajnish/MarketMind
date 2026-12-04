"""Reference product image -> video side tests.

Hermetic: Agnes HTTP is faked, ffmpeg stubbed, no real keys. Covers:
- build_scene_prompts marks exactly the showcase scene per duration, and
  ONLY when a reference exists (no-reference behavior byte-identical).
- Story scenes carry varied framing + no-product directive; the showcase
  scene carries the locked-medium-shot directive.
- _resolve_first_frame resolution order: pasted URL wins (no HTTP);
  visual designer's hosted ad frame reused (no HTTP, no extra generation);
  uploaded file mints one public frame via img2img; failures -> None.
- _submit_scene_video routes showcase scenes to img2video, falls back to
  text-to-video when no frame or when img2video submit fails.
- node(): showcase scene rendered via img2video with the resolved frame,
  story scenes via text submit, frame resolved once per run, asset content
  carries use_reference / first_frame_url.
"""
import asyncio

import pytest

from backend.agents import video_producer as vp
from backend.orchestrator.state import GraphState

MOCK_KEY = "agnes_mock_key_for_tests_only"
FAKE_MP4 = b"\x00\x00\x00\x1cftypisom" + b"\x00" * 4096
FAKE_URL = "https://cdn.example.test/video/scene1.mp4"
FRAME_URL = "https://platform-outputs.agnes-ai.space/images/i2i/task_x/output.png"
REF_URL = "https://example.test/product/fert.jpg"

CONCEPT = {
    "title": "The Living Soil",
    "logline": "A farmer holds living earth as the sun rises.",
    "shots": ["Hands crumbling dark soil", "Aerial over green rows",
              "Mist at dawn", "Farmer walking to camera", "Logo on soil"],
    "mood": "Warm golden-hour light, earthy greens",
    "vo_beats": ["Soil is alive.", "Feed it.", "DhartiJeev."],
}


# ------------------------------------------------------------------ fakes
class _FakeResp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


class _FakeAsyncClient:
    """Stand-in for httpx.AsyncClient; class-level next_response drives it."""
    next_response = _FakeResp()
    instances = []

    def __init__(self, *a, **kw):
        self.posts = []
        _FakeAsyncClient.instances.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, headers=None, json=None):
        self.posts.append({"url": url, "headers": headers, "json": json})
        return _FakeAsyncClient.next_response


def _patch_http(monkeypatch, response):
    _FakeAsyncClient.next_response = response
    _FakeAsyncClient.instances = []
    monkeypatch.setattr("httpx.AsyncClient", _FakeAsyncClient)


def _state(brief_extra=None):
    brief = {"product_name": "DhartiJeev", "description": "bio-fertilizer",
             "video_duration": 15}
    brief.update(brief_extra or {})
    assets, critiques = [], []
    for aid in ("video_concept_1", "video_concept_2"):
        assets.append({
            "id": aid, "type": "video_concept", "version": 1,
            "content": CONCEPT, "status": "draft",
            "origin_agent": "video_director", "region": None,
            "source_asset_id": None,
        })
        critiques.append({
            "asset_id": aid, "version": 1, "verdict": "approve",
            "scores": {}, "feedback": "fine",
        })
    return GraphState(run_id="run_testref", brief=brief, assets=assets,
                      critiques=critiques)


def _config(q, mode="live"):
    return {"configurable": {"event_queue": q, "run_id": "run_testref",
                             "mode": mode}}


def _drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def _isolate_fs(monkeypatch, tmp_path):
    monkeypatch.setattr(vp, "ASSETS_DIR", tmp_path)


def _mock_ffmpeg(monkeypatch):
    monkeypatch.setattr(vp, "ffmpeg_available", lambda: True)

    class _Proc:
        returncode = 0
        stderr = ""

    async def fake_to_thread(fn, *a, **kw):
        return _Proc()

    monkeypatch.setattr(vp.asyncio, "to_thread", fake_to_thread)


# ------------------------------------------------- scene marking (pure)
def test_showcase_marked_per_duration_only_with_reference():
    # 5s -> scene 1; 10s -> scene 2; 15s -> scene 2. Exactly one each.
    one = vp.build_scene_prompts(CONCEPT, 1, has_reference=True)
    assert [s["use_reference"] for s in one] == [True]
    two = vp.build_scene_prompts(CONCEPT, 2, has_reference=True)
    assert [s["use_reference"] for s in two] == [False, True]
    three = vp.build_scene_prompts(CONCEPT, 3, has_reference=True)
    assert [s["use_reference"] for s in three] == [False, True, False]


def test_no_reference_leaves_prompts_untouched():
    for n in (1, 2, 3):
        scenes = vp.build_scene_prompts(CONCEPT, n)
        assert all(s["use_reference"] is False for s in scenes)
        for s in scenes:
            assert vp.SHOWCASE_FRAMING_DIRECTIVE not in s["prompt"]
            assert vp.STORY_NO_PRODUCT not in s["prompt"]


def test_showcase_prompt_carries_framing_directive():
    scenes = vp.build_scene_prompts(CONCEPT, 3, has_reference=True)
    showcase = scenes[1]
    assert vp.SHOWCASE_FRAMING_DIRECTIVE in showcase["prompt"]
    # anchor still verbatim in every scene
    anchor = "The Living Soil — A farmer holds living earth as the sun rises."
    assert all(anchor in s["prompt"] for s in scenes)


def test_story_scenes_varied_framing_and_no_product():
    scenes = vp.build_scene_prompts(CONCEPT, 3, has_reference=True)
    story = [s for s in scenes if not s["use_reference"]]
    assert len(story) == 2
    for s in story:
        assert vp.STORY_NO_PRODUCT in s["prompt"]
        assert vp.SHOWCASE_FRAMING_DIRECTIVE not in s["prompt"]
    # framing differs between the two story scenes
    framings = [vp.STORY_FRAMING[i] for i in range(2)]
    assert framings[0] in story[0]["prompt"]
    assert framings[1] in story[1]["prompt"]
    assert framings[0] not in story[1]["prompt"]


def test_has_reference_helper():
    assert vp._has_reference({"reference_image_url": REF_URL})
    assert vp._has_reference({"reference_image_path": "/tmp/r.jpg"})
    assert not vp._has_reference({"product_name": "x"})
    assert not vp._has_reference({})
    assert not vp._has_reference(None)
    assert not vp._has_reference({"reference_image_url": "  "})


# ------------------------------------------------- first-frame resolution
def test_resolve_prefers_pasted_url_without_http(monkeypatch):
    _patch_http(monkeypatch, _FakeResp())  # any HTTP would be recorded
    brief = {"reference_image_url": REF_URL,
             "reference_image_path": "/tmp/should_not_be_used.jpg"}
    out = asyncio.run(vp._resolve_first_frame(brief, MOCK_KEY))
    assert out == REF_URL
    assert _FakeAsyncClient.instances == []


def test_resolve_mints_public_frame_for_upload(monkeypatch, tmp_path):
    ref = tmp_path / "ref.jpg"
    ref.write_bytes(b"\xff\xd8\xff" + b"\x00" * 200)  # jpeg magic
    _patch_http(monkeypatch, _FakeResp(200, {"data": [{"url": FRAME_URL}]}))
    out = asyncio.run(
        vp._resolve_first_frame({"reference_image_path": str(ref)}, MOCK_KEY))
    assert out == FRAME_URL
    posts = _FakeAsyncClient.instances[0].posts
    assert len(posts) == 1
    payload = posts[0]["json"]
    assert payload["image"].startswith("data:image/jpeg;base64,")
    assert posts[0]["url"].endswith("/v1/images/generations")
    # the key travels only in the Authorization header, never in the payload
    assert MOCK_KEY not in str(payload)


def test_resolve_reuses_designer_frame_without_http(monkeypatch, tmp_path):
    # Upload present, but the designer's already-hosted ad frame wins:
    # zero HTTP, zero extra generation.
    _patch_http(monkeypatch, _FakeResp())
    ref = tmp_path / "ref.jpg"
    ref.write_bytes(b"\xff\xd8\xff" + b"\x00" * 200)
    visuals = [{"content": {"reference_used": True, "source_url": FRAME_URL}},
               {"content": {"reference_used": False, "source_url": None}}]
    out = asyncio.run(vp._resolve_first_frame(
        {"reference_image_path": str(ref)}, MOCK_KEY, visuals))
    assert out == FRAME_URL
    assert _FakeAsyncClient.instances == []


def test_resolve_pasted_url_still_wins_over_designer_frame(monkeypatch):
    _patch_http(monkeypatch, _FakeResp())
    visuals = [{"content": {"reference_used": True, "source_url": FRAME_URL}}]
    out = asyncio.run(vp._resolve_first_frame(
        {"reference_image_url": REF_URL}, MOCK_KEY, visuals))
    assert out == REF_URL
    assert _FakeAsyncClient.instances == []


def test_resolve_skips_visuals_without_usable_frame(monkeypatch, tmp_path):
    # Visuals exist but carry no usable frame -> falls through to minting.
    ref = tmp_path / "ref.jpg"
    ref.write_bytes(b"\xff\xd8\xff" + b"\x00" * 200)
    _patch_http(monkeypatch, _FakeResp(200, {"data": [{"url": FRAME_URL}]}))
    visuals = [{"content": {"reference_used": True, "source_url": None}},
               {"content": {"reference_used": False,
                             "source_url": "https://cdn.example/x.png"}},
               {}]
    out = asyncio.run(vp._resolve_first_frame(
        {"reference_image_path": str(ref)}, MOCK_KEY, visuals))
    assert out == FRAME_URL
    assert len(_FakeAsyncClient.instances[0].posts) == 1  # minted once


def test_resolve_falls_back_when_mint_fails(monkeypatch, tmp_path):
    ref = tmp_path / "ref.png"
    ref.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 200)
    _patch_http(monkeypatch, _FakeResp(500, {}))
    out = asyncio.run(
        vp._resolve_first_frame({"reference_image_path": str(ref)}, MOCK_KEY))
    assert out is None


def test_resolve_none_without_reference():
    assert asyncio.run(vp._resolve_first_frame({}, MOCK_KEY)) is None
    assert asyncio.run(vp._resolve_first_frame(None, MOCK_KEY)) is None


def test_mint_none_for_unreadable_reference(monkeypatch):
    _patch_http(monkeypatch, _FakeResp())
    out = asyncio.run(vp._mint_public_frame(MOCK_KEY, "/tmp/does_not_exist.jpg"))
    assert out is None
    assert _FakeAsyncClient.instances == []  # no HTTP attempted


# ------------------------------------------------- submit routing
def test_submit_img2video_sends_image_param(monkeypatch):
    _patch_http(monkeypatch, _FakeResp(200, {"video_id": "vid_9"}))
    vid, info = asyncio.run(
        vp._submit_img2video("showcase prompt", MOCK_KEY, FRAME_URL))
    assert vid == "vid_9"
    payload = _FakeAsyncClient.instances[0].posts[0]["json"]
    assert payload["image"] == [FRAME_URL]
    assert payload["prompt"] == "showcase prompt"
    assert info["model"] == vp._agnes.VIDEO_MODEL


def test_submit_scene_video_routes_and_falls_back(monkeypatch):
    calls = []

    async def fake_img2video(prompt, key, frame):
        calls.append(("img2video", frame))
        return "vid_i", {}

    async def fake_text(prompt, key, **kw):
        calls.append(("text", None))
        return "vid_t", {}

    monkeypatch.setattr(vp, "_submit_img2video", fake_img2video)
    monkeypatch.setattr(vp._agnes, "submit_video", fake_text)

    out = asyncio.run(vp._submit_scene_video("p", MOCK_KEY, FRAME_URL))
    assert out[0] == "vid_i"
    out = asyncio.run(vp._submit_scene_video("p", MOCK_KEY, None))
    assert out[0] == "vid_t"
    assert calls == [("img2video", FRAME_URL), ("text", None)]


def test_submit_scene_video_text_fallback_on_img2video_failure(monkeypatch):
    async def boom(prompt, key, frame):
        raise vp._agnes.AgnesVideoError("img2video down")

    async def fake_text(prompt, key, **kw):
        return "vid_t", {}

    monkeypatch.setattr(vp, "_submit_img2video", boom)
    monkeypatch.setattr(vp._agnes, "submit_video", fake_text)
    out = asyncio.run(vp._submit_scene_video("p", MOCK_KEY, FRAME_URL))
    assert out[0] == "vid_t"


# ------------------------------------------------- node-level routing
def _mock_live_node(monkeypatch, tmp_path, frame=FRAME_URL):
    _isolate_fs(monkeypatch, tmp_path)
    monkeypatch.setattr(vp._agnes, "resolve_agnes_key", lambda: MOCK_KEY)
    text_submits, i2v_submits, resolves = [], [], []

    async def fake_resolve(brief, key, visuals=None):
        resolves.append(brief)
        return frame

    async def fake_i2v(prompt, key, first_frame):
        i2v_submits.append((prompt, first_frame))
        return "vid_i2v", {"status": "queued"}

    async def fake_text(prompt, key, **kw):
        text_submits.append(prompt)
        return "vid_text", {"status": "queued"}

    async def fake_poll(video_id, key, emit, scene_label, timeout_s=1500.0):
        return FAKE_URL

    async def fake_download(url, timeout=180.0):
        return FAKE_MP4

    monkeypatch.setattr(vp, "_resolve_first_frame", fake_resolve)
    monkeypatch.setattr(vp, "_submit_img2video", fake_i2v)
    monkeypatch.setattr(vp._agnes, "submit_video", fake_text)
    monkeypatch.setattr(vp, "_poll_until_done", fake_poll)
    monkeypatch.setattr(vp, "_download", fake_download)
    monkeypatch.setattr(vp, "probe_duration", lambda p: 5.0)
    _mock_ffmpeg(monkeypatch)
    return text_submits, i2v_submits, resolves


def test_node_routes_showcase_to_img2video(monkeypatch, tmp_path):
    q = asyncio.Queue()
    text_submits, i2v_submits, resolves = _mock_live_node(monkeypatch, tmp_path)
    state = _state({"reference_image_url": REF_URL})

    async def go():
        updates = await vp.node(state, _config(q))
        return updates, _drain(q)

    updates, _events = asyncio.run(go())

    # scenes 1+3 (story) via text, scene 2 (showcase) via img2video w/ frame
    assert len(text_submits) == 2
    assert len(i2v_submits) == 1
    assert i2v_submits[0][1] == FRAME_URL
    assert "Scene 2/3 (showcase)" in i2v_submits[0][0]
    assert vp.SHOWCASE_FRAMING_DIRECTIVE in i2v_submits[0][0]
    # frame resolved exactly once per run, not per showcase scene
    assert len(resolves) == 1

    assets = {a["id"]: a for a in updates["assets"]}
    assert assets["video_scene_2"]["content"]["use_reference"] is True
    assert assets["video_scene_2"]["content"]["first_frame_url"] == FRAME_URL
    assert assets["video_scene_1"]["content"]["use_reference"] is False
    assert assets["video_scene_1"]["content"]["first_frame_url"] is None
    assert assets["video_scene_3"]["content"]["use_reference"] is False


def test_node_falls_back_to_text_when_no_frame(monkeypatch, tmp_path):
    q = asyncio.Queue()
    text_submits, i2v_submits, _resolves = _mock_live_node(
        monkeypatch, tmp_path, frame=None)
    state = _state({"reference_image_path": "/tmp/ref.jpg"})

    async def go():
        updates = await vp.node(state, _config(q))
        return updates, _drain(q)

    updates, _events = asyncio.run(go())
    # all three scenes via text submit; nothing lost
    assert len(text_submits) == 3
    assert i2v_submits == []
    assets = {a["id"]: a for a in updates["assets"]}
    assert all(a["content"]["video_mode"] == "live" for a in assets.values()
               if a["id"].startswith("video_scene"))
    assert assets["video_scene_2"]["content"]["use_reference"] is True
    assert assets["video_scene_2"]["content"]["first_frame_url"] is None


def test_node_without_reference_behaves_as_before(monkeypatch, tmp_path):
    q = asyncio.Queue()
    text_submits, i2v_submits, resolves = _mock_live_node(monkeypatch, tmp_path)
    state = _state()  # no reference keys at all

    async def go():
        updates = await vp.node(state, _config(q))
        return updates, _drain(q)

    updates, _events = asyncio.run(go())
    assert len(text_submits) == 3
    assert i2v_submits == []
    assert resolves == []  # no frame resolution attempted
    assets = {a["id"]: a for a in updates["assets"]}
    assert all(a["content"]["use_reference"] is False for a in assets.values()
               if a["id"].startswith("video_scene"))


def test_showcase_prompt_describes_product_not_story_beats():
    """Regression: the showcase scene's prompt must describe the product.
    A story-beat prompt makes img2video abandon the product first-frame
    (proven live: scene 2 rendered hands/soil, zero product)."""
    from backend.agents.video_producer import build_scene_prompts
    concept = {"title": "T", "logline": "L", "mood": "warm",
               "shots": ["farmer scoops soil", "hands in earth",
                         "sunrise field", "harvest"],
               "vo_beats": ["v1", "v2", "v3"]}
    brief = {"product_name": "DhartiJeev Organic Fertilizer",
             "description": "An organic bio-fertilizer that restores living soil."}
    scenes = build_scene_prompts(concept, 3, has_reference=True, brief=brief)
    showcase = scenes[1]
    assert showcase["use_reference"] is True
    assert "DhartiJeev Organic Fertilizer" in showcase["prompt"]
    assert "scoops soil" not in showcase["prompt"]
    assert "hands in earth" not in showcase["prompt"]
    assert scenes[0]["use_reference"] is False
    assert scenes[2]["use_reference"] is False
