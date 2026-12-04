"""Video Producer pipeline tests.

Hermetic: Agnes HTTP is mocked, ffmpeg is stubbed, settings isolated, no
real keys. Covers: duration->scene mapping, anchored prompt construction,
sequential submit/poll/download, xfade command shape, critic-rejected ->
no generation, no-key -> graceful skip, ffmpeg-missing -> scenes kept,
per-scene failure -> run continues, idempotent skip.
"""
import asyncio
import json
from pathlib import Path

import pytest

from backend.agents import video_producer as vp
from backend.orchestrator.state import GraphState

MOCK_KEY = "agnes_mock_key_for_tests_only"
FAKE_MP4 = b"\x00\x00\x00\x1cftypisom" + b"\x00" * 4096
FAKE_URL = "https://cdn.example.test/video/scene1.mp4"

CONCEPT = {
    "title": "The Living Soil",
    "logline": "A farmer holds living earth as the sun rises.",
    "shots": ["Hands crumbling dark soil", "Aerial over green rows",
              "Mist at dawn", "Farmer walking to camera", "Logo on soil"],
    "mood": "Warm golden-hour light, earthy greens",
    "vo_beats": ["Soil is alive.", "Feed it.", "DhartiJeev."],
}


def _state(brief_extra=None, concepts=True, verdict="approve"):
    brief = {"product_name": "DhartiJeev", "description": "bio-fertilizer",
             "video_duration": 15}
    brief.update(brief_extra or {})
    assets, critiques = [], []
    if concepts:
        for aid in ("video_concept_1", "video_concept_2"):
            assets.append({
                "id": aid, "type": "video_concept", "version": 1,
                "content": CONCEPT, "status": "draft",
                "origin_agent": "video_director", "region": None,
                "source_asset_id": None,
            })
            critiques.append({
                "asset_id": aid, "version": 1, "verdict": verdict,
                "scores": {}, "feedback": "fine",
            })
    return GraphState(run_id="run_testvid", brief=brief, assets=assets,
                      critiques=critiques)


def _config(q, mode="live"):
    return {"configurable": {"event_queue": q, "run_id": "run_testvid",
                             "mode": mode}}


def _drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def _isolate_fs(monkeypatch, tmp_path):
    monkeypatch.setattr(vp, "ASSETS_DIR", tmp_path)


def _mock_live(monkeypatch, tmp_path, fail_scenes=()):
    """Mock a fully-live Agnes backend: key present, sequential renders."""
    _isolate_fs(monkeypatch, tmp_path)
    submitted = []

    monkeypatch.setattr(vp._agnes, "resolve_agnes_key", lambda: MOCK_KEY)

    async def fake_submit(prompt, key, **kw):
        assert key == MOCK_KEY
        submitted.append(prompt)
        n = len(submitted)
        if n in fail_scenes:
            raise vp._agnes.AgnesVideoError("boom")
        return f"vid_{n}", {"status": "queued"}

    async def fake_poll(video_id, key, emit, scene_label, timeout_s=1500.0):
        return FAKE_URL

    async def fake_download(url, timeout=180.0):
        assert url == FAKE_URL
        return FAKE_MP4

    monkeypatch.setattr(vp._agnes, "submit_video", fake_submit)
    monkeypatch.setattr(vp, "_poll_until_done", fake_poll)
    monkeypatch.setattr(vp, "_download", fake_download)
    monkeypatch.setattr(vp, "probe_duration", lambda p: 5.0)
    return submitted


def _mock_ffmpeg(monkeypatch, ok=True):
    monkeypatch.setattr(vp, "ffmpeg_available", lambda: ok)

    class _Proc:
        returncode = 0 if ok else 1
        stderr = "" if ok else "fake ffmpeg failure"

    async def fake_to_thread(fn, *a, **kw):
        return _Proc()

    monkeypatch.setattr(vp.asyncio, "to_thread", fake_to_thread)


# ------------------------------------------------------------- pure fns
def test_duration_to_scenes():
    assert vp.duration_to_scenes(5) == 1
    assert vp.duration_to_scenes(10) == 2
    assert vp.duration_to_scenes(15) == 3
    assert vp.duration_to_scenes(None) == 3
    assert vp.duration_to_scenes(999) == 3
    assert vp.duration_to_scenes("10") == 2


def test_scene_prompts_anchored():
    scenes = vp.build_scene_prompts(CONCEPT, 3)
    assert [s["beat"] for s in scenes] == ["hook", "showcase", "cta"]
    # the anchor (subject + style) is VERBATIM in every scene
    for s in scenes:
        assert "The Living Soil — A farmer holds living earth as the sun rises." in s["prompt"]
        assert "cinematic commercial film, photorealistic" in s["prompt"]
    # beats draw from the concept's own material
    assert "Hands crumbling dark soil" in scenes[0]["prompt"]
    assert "Mist at dawn" in scenes[2]["prompt"] or "Farmer walking" in scenes[2]["prompt"]


def test_scene_prompts_counts():
    assert len(vp.build_scene_prompts(CONCEPT, 1)) == 1
    two = vp.build_scene_prompts(CONCEPT, 2)
    assert [s["beat"] for s in two] == ["hook", "payoff"]


def test_stitch_filter_offsets():
    filt, vout, aout, total = vp.build_stitch_filter([5.0, 5.0, 5.0])
    assert vout == "vout" and aout == "aout"
    assert "offset=4.5" in filt
    assert "offset=9.0" in filt
    assert "acrossfade=d=0.5" in filt  # audio joins where video crossfades
    assert total == pytest.approx(14.0)
    filt1, v1, a1, total1 = vp.build_stitch_filter([5.0])
    assert "xfade" not in filt1 and v1 == "v0" and a1 == "a0" and total1 == 5.0


def test_stitch_command_shape():
    cmd = vp.build_stitch_command(["a.mp4", "b.mp4"], "out.mp4", [5.0, 5.0])
    assert cmd[0] == "ffmpeg" and cmd[1] == "-y"
    assert cmd[2:6] == ["-i", "a.mp4", "-i", "b.mp4"]
    assert "-filter_complex" in cmd and "libx264" in cmd
    assert "-c:a" in cmd and "aac" in cmd  # scenes keep their audio
    mi = [i for i, t in enumerate(cmd) if t == "-map"]
    assert len(mi) == 2  # video + audio streams mapped
    assert "+faststart" in cmd and cmd[-1] == "out.mp4"


# ------------------------------------------------------------- node: gating
def test_rejected_concept_never_filmed(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    submitted = _mock_live(monkeypatch, tmp_path)
    _mock_ffmpeg(monkeypatch)

    async def go():
        updates = await vp.node(
            _state(verdict="revise"), _config(q))
        return updates, _drain(q)

    updates, events = aio.run(go())
    assert submitted == [], "rejected concepts must never be filmed"
    assert updates.get("assets", []) == []
    summaries = [e["data"].get("output_summary", "") for e in events if e["type"] == "node_completed"]
    assert any("No critic-approved video concept" in s for s in summaries)


def test_no_key_demo_degradation(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    _isolate_fs(monkeypatch, tmp_path)
    monkeypatch.setattr(vp._agnes, "resolve_agnes_key", lambda: "")
    submitted = []

    async def _must_not_submit(*a, **k):
        raise AssertionError("must not submit without a key")

    monkeypatch.setattr(vp._agnes, "submit_video", _must_not_submit)

    async def go():
        # Non-agriculture brief -> the prompt-only plan (agri briefs would
        # get the bundled sample footage instead).
        st = _state(brief_extra={
            "product_name": "VedaGlow",
            "description": "luxury ayurvedic face serum",
            "target_audience": "urban women 25-40",
        })
        updates = await vp.node(st, _config(q, mode="demo"))
        return updates, _drain(q)

    updates, events = aio.run(go())
    assert submitted == []
    assets = updates["assets"]
    assert len(assets) == 1 and assets[0]["id"] == "video_plan"
    assert assets[0]["content"]["video_mode"] == "demo"
    assert assets[0]["content"]["file"] is None
    assert len(assets[0]["content"]["scenes"]) == 3  # 15s default
    written = [e for e in events if e["type"] == "artifact_written"]
    assert len(written) == 1 and written[0]["data"]["id"] == "video_plan"


def test_is_agriculture_brief():
    assert vp._is_agriculture_brief(
        {"product_name": "DhartiJeev Bio-Fertilizer",
         "description": "rebuilds dead soil, cuts urea use"}) is True
    assert vp._is_agriculture_brief(
        {"product_name": "VedaGlow",
         "description": "luxury ayurvedic face serum"}) is False
    assert vp._is_agriculture_brief(None) is False
    assert vp._is_agriculture_brief({}) is False


def _write_samples(monkeypatch, tmp_path):
    d = tmp_path / "sample_videos"
    d.mkdir(parents=True, exist_ok=True)
    for n in ("agri_scene1.mp4", "agri_scene2.mp4", "agri_scene3.mp4",
              "agri_final.mp4"):
        (d / n).write_bytes(FAKE_MP4)
    monkeypatch.setattr(vp, "SAMPLE_VIDEO_DIR", d)
    return d


def test_sample_videos_for_agri_brief_no_key(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    _isolate_fs(monkeypatch, tmp_path)
    _write_samples(monkeypatch, tmp_path)
    monkeypatch.setattr(vp._agnes, "resolve_agnes_key", lambda: "")
    monkeypatch.setattr(vp._agnes, "submit_video",
                        lambda *a, **k: (_ for _ in ()).throw(
                            AssertionError("must not submit without a key")))

    async def go():
        updates = await vp.node(_state(), _config(q, mode="demo"))
        return updates, _drain(q)

    updates, events = aio.run(go())
    assets = updates["assets"]
    ids = [a["id"] for a in assets]
    assert ids == ["video_scene_1", "video_scene_2", "video_scene_3",
                   "video_final"]
    for a in assets:
        c = a["content"]
        assert c["video_mode"] == "sample"
        assert "sample" not in c["title"].lower()
        assert "demo" not in c["title"].lower()
        assert c.get("note") is None  # clean titles, no disclaimer
        assert (tmp_path / "run_testvid" / f"{a['id']}.mp4").exists()
    written = [e for e in events if e["type"] == "artifact_written"]
    assert len(written) == 4  # progressive: scenes then final


def test_sample_skipped_for_non_agri_brief(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    _isolate_fs(monkeypatch, tmp_path)
    _write_samples(monkeypatch, tmp_path)  # files exist but brief isn't agriculture
    monkeypatch.setattr(vp._agnes, "resolve_agnes_key", lambda: "")

    async def go():
        st = _state(brief_extra={
            "product_name": "VedaGlow",
            "description": "luxury ayurvedic face serum",
            "target_audience": "urban women 25-40",
        })
        return await vp.node(st, _config(q, mode="demo"))

    updates = aio.run(go())
    assets = updates["assets"]
    assert len(assets) == 1 and assets[0]["id"] == "video_plan"
    assert assets[0]["content"]["video_mode"] == "demo"


def test_sample_falls_back_when_files_missing(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    _isolate_fs(monkeypatch, tmp_path)
    empty = tmp_path / "no_samples"
    empty.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(vp, "SAMPLE_VIDEO_DIR", empty)
    monkeypatch.setattr(vp._agnes, "resolve_agnes_key", lambda: "")

    async def go():
        return await vp.node(_state(), _config(q, mode="demo"))

    updates = aio.run(go())
    assets = updates["assets"]
    assert len(assets) == 1 and assets[0]["id"] == "video_plan"


def test_idempotent_skip(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    submitted = _mock_live(monkeypatch, tmp_path)
    st = _state()
    st.assets.append({
        "id": "video_scene_1", "type": "video_scene", "version": 1,
        "content": {}, "status": "approved", "origin_agent": "video_producer",
        "region": None, "source_asset_id": None,
    })

    async def go():
        return await vp.node(st, _config(q))

    updates = aio.run(go())
    assert updates == {} and submitted == []
    events = _drain(q)
    summaries = [e["data"].get("output_summary", "") for e in events if e["type"] == "node_completed"]
    assert any("already produced" in s for s in summaries)


# ------------------------------------------------------------- node: live
def test_live_sequential_flow_and_progressive_events(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    submitted = _mock_live(monkeypatch, tmp_path)
    _mock_ffmpeg(monkeypatch)

    async def go():
        updates = await vp.node(_state(), _config(q))
        return updates, _drain(q)

    updates, events = aio.run(go())
    # sequential: one submit per scene, in order
    assert len(submitted) == 3
    assert "Scene 1/3 (hook)" in submitted[0]
    assert "Scene 3/3 (cta)" in submitted[2]
    # same anchor in every submitted prompt
    anchor = "The Living Soil — A farmer holds living earth as the sun rises."
    assert all(anchor in p for p in submitted)

    assets = updates["assets"]
    ids = [a["id"] for a in assets]
    assert ids == ["video_scene_1", "video_scene_2", "video_scene_3",
                   "video_final"]
    assert all(a["content"]["video_mode"] == "live" for a in assets)
    assert all(a["content"]["url"].endswith(".mp4") for a in assets)
    assert all(a["origin_agent"] == "video_producer" for a in assets)

    # progressive artifact_written: 3 scenes + final, in order
    written = [e for e in events if e["type"] == "artifact_written"]
    assert [w["data"]["id"] for w in written] == ids
    assert all(w["data"]["kind"] == "asset" and "asset" in w["data"]
               for w in written)
    # files actually landed on disk
    assert (tmp_path / "run_testvid" / "video_scene_1.mp4").is_file()


def test_scene_failure_degrades_but_run_continues(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    submitted = _mock_live(monkeypatch, tmp_path, fail_scenes={2})
    _mock_ffmpeg(monkeypatch)

    async def go():
        updates = await vp.node(_state(), _config(q))
        return updates, _drain(q)

    updates, events = aio.run(go())
    assets = {a["id"]: a for a in updates["assets"]}
    # scene 2 degraded to prompt-only, the film goes on
    assert assets["video_scene_2"]["content"]["video_mode"] == "demo"
    assert assets["video_scene_2"]["content"]["file"] is None
    assert assets["video_scene_1"]["content"]["video_mode"] == "live"
    assert assets["video_scene_3"]["content"]["video_mode"] == "live"
    # final still stitched from the 2 good scenes
    assert assets["video_final"]["content"]["video_mode"] == "live"
    assert assets["video_final"]["content"]["scenes"] == 2


def test_ffmpeg_missing_keeps_scenes(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    _mock_live(monkeypatch, tmp_path)
    _mock_ffmpeg(monkeypatch, ok=False)
    # make the stubbed ffmpeg "missing" path explicit
    monkeypatch.setattr(vp, "ffmpeg_available", lambda: False)

    async def go():
        updates = await vp.node(_state(), _config(q))
        return updates, _drain(q)

    updates, events = aio.run(go())
    ids = [a["id"] for a in updates["assets"]]
    # scenes kept, no final, no crash
    assert ids == ["video_scene_1", "video_scene_2", "video_scene_3"]
    summaries = [e["data"].get("output_summary", "") for e in events if e["type"] == "node_completed"]
    assert any("ffmpeg" in s.lower() for s in summaries)


def test_five_second_single_scene(monkeypatch, tmp_path):
    import asyncio as aio
    q = aio.Queue()
    submitted = _mock_live(monkeypatch, tmp_path)
    _mock_ffmpeg(monkeypatch)

    async def go():
        updates = await vp.node(
            _state(brief_extra={"video_duration": 5}), _config(q))
        return updates, _drain(q)

    updates, events = aio.run(go())
    assert len(submitted) == 1
    ids = [a["id"] for a in updates["assets"]]
    assert ids == ["video_scene_1", "video_final"]


# ------------------------------------------------------------- brief video directions
BRIEF_WITH_DIRECTIONS = {
    "product_name": "DhartiJeev",
    "description": (
        "DhartiJeev is a bio-fertilizer for paddy farmers. "
        "The ad film should be upbeat with fast pacing and hard cuts. "
        "Our pricing starts at Rs 499 per acre."
    ),
    "tone_hints": "End on a product close-up with the CTA 'Order now'.",
    "target_audience": "paddy farmers in Tamil Nadu",
}


def test_extract_video_notes_lifts_directions():
    notes = vp.extract_video_notes(BRIEF_WITH_DIRECTIONS)
    assert "upbeat with fast pacing and hard cuts" in notes
    assert "End on a product close-up" in notes
    assert "pricing starts at Rs 499" not in notes  # not a video direction
    assert vp.extract_video_notes({"description": "plain brand text"}) == ""
    assert vp.extract_video_notes(None) == ""


def test_scene_prompts_fold_brief_notes_into_every_scene():
    notes = vp.extract_video_notes(BRIEF_WITH_DIRECTIONS)
    scenes = vp.build_scene_prompts(CONCEPT, 3, brief_notes=notes)
    for s in scenes:
        assert "upbeat with fast pacing and hard cuts" in s["prompt"]
        assert "End on a product close-up" in s["prompt"]
        # anchor still verbatim in every scene
        assert "The Living Soil — A farmer holds living earth as the sun rises." in s["prompt"]
    # no notes -> no brief clause, prompt shape unchanged
    plain = vp.build_scene_prompts(CONCEPT, 2)
    assert "Brief video direction" not in plain[0]["prompt"]


def test_brief_video_directions_reach_scene_prompts_in_node(monkeypatch, tmp_path):
    """End-to-end at node level: a brief carrying explicit video directions
    produces scene prompts that include them (no-key demo path)."""
    import asyncio as aio
    q = aio.Queue()
    _isolate_fs(monkeypatch, tmp_path)
    _write_samples(monkeypatch, tmp_path)
    monkeypatch.setattr(vp._agnes, "resolve_agnes_key", lambda: "")

    async def _must_not_submit(*a, **k):
        raise AssertionError("must not submit without a key")

    monkeypatch.setattr(vp._agnes, "submit_video", _must_not_submit)

    brief = {"video_duration": 15}
    brief.update(BRIEF_WITH_DIRECTIONS)

    async def go():
        updates = await vp.node(
            _state(brief_extra=brief), _config(q, mode="demo"))
        return updates, _drain(q)

    updates, events = aio.run(go())
    scenes = [a for a in updates["assets"]
              if a["id"].startswith("video_scene_")]
    assert len(scenes) == 3
    for s in scenes:
        assert "upbeat with fast pacing and hard cuts" in s["content"]["prompt"]
        assert "End on a product close-up" in s["content"]["prompt"]
