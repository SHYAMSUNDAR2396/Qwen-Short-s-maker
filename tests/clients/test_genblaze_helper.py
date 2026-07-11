import os
from pathlib import Path
import pytest
from showrunner import config
from showrunner.clients import _genblaze


@pytest.fixture(autouse=True)
def _mock(monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)


def test_generate_image_mock_writes_file_and_verifiable_manifest(tmp_path):
    out = tmp_path / "ref.png"
    m = _genblaze.generate_image("a detective in a trench coat",
                                 out_path=str(out), model="qwen-image")
    assert out.exists() and out.stat().st_size > 0
    assert _genblaze.manifest_ok(m)


def test_animate_mock_writes_clip_and_manifest(tmp_path):
    kf = tmp_path / "kf.png"
    _genblaze.generate_image("kf", out_path=str(kf), model="qwen-image")
    out = tmp_path / "clip.mp4"
    m = _genblaze.animate("push in slowly", out_path=str(out),
                          model="ltx-2-i2v", keyframe=str(kf), seconds=5,
                          size=config.SIZE_1080P)
    assert out.exists() and out.stat().st_size > 0
    assert _genblaze.manifest_ok(m)


def test_synthesize_mock_writes_audio_and_manifest(tmp_path):
    out = tmp_path / "a.wav"
    m = _genblaze.synthesize("hello", out_path=str(out), model="fugatto",
                             voice="longanyang")
    assert out.exists() and out.stat().st_size > 0
    assert _genblaze.manifest_ok(m)


def test_chat_mock_returns_text():
    txt = _genblaze.chat([{"role": "user", "content": "hi"}], model="qwen-2.5-72b")
    assert isinstance(txt, str) and txt


def test_chat_real_json_mode_sets_response_format(monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    seen = {}

    class FakeResp:
        text = '{"ok": true}'

    def fake_nim_chat(model, messages, **kwargs):
        seen["model"] = model
        seen["messages"] = messages
        seen["kwargs"] = kwargs
        return FakeResp()

    monkeypatch.setattr(_genblaze, "_nim_chat", fake_nim_chat)
    out = _genblaze.chat([{"role": "user", "content": "x"}], model="m", json_mode=True)
    assert out == '{"ok": true}'
    assert seen["kwargs"] == {"response_format": {"type": "json_object"}}


def test_animate_run_requests_configured_retries(tmp_path, monkeypatch):
    """animate() must forward config.WAN_MAX_RETRIES into Pipeline.run() so
    transient GPU failures get retried (this is the wiring the migration
    dropped)."""
    kf = tmp_path / "kf.png"
    kf.write_bytes(b"k")
    out = tmp_path / "clip.mp4"
    captured = {}

    class FakeResult:
        def succeeded_steps(self):
            class Step:
                assets = [_genblaze._write_mock_asset(b"v", "video/mp4", ".mp4")]
            return [Step()]

        def save(self, path, embed=True):
            pass

        manifest = object()

    class FakePipeline:
        def __init__(self, name):
            pass

        def step(self, *args, **kwargs):
            return self

        def run(self, **kwargs):
            captured.update(kwargs)
            return FakeResult()

    monkeypatch.setattr(_genblaze, "Pipeline", FakePipeline)
    _genblaze.animate("push in", out_path=str(out), model="ltx-2-i2v",
                       keyframe=str(kf), seconds=5, size=config.SIZE_1080P)

    assert captured.get("max_retries") == config.WAN_MAX_RETRIES


import httpx
_HAS_B2 = all(os.getenv(k) for k in ("B2_BUCKET", "B2_KEY_ID", "B2_APP_KEY", "NVIDIA_API_KEY"))


@pytest.mark.skipif(not _HAS_B2, reason="B2/NVIDIA creds not set")
def test_real_image_roundtrips_to_b2(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    out = tmp_path / "real.png"
    m = _genblaze.generate_image("a red apple on a table",
                                 out_path=str(out), model=config.IMAGE_MODEL)
    assert _genblaze.manifest_ok(m)
    key = _genblaze.succeeded_asset_key(m)  # add helper if needed
    url = _genblaze.b2_backend().get_durable_url(key)
    assert httpx.get(url, timeout=30).status_code == 200
