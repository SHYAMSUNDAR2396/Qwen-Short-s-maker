from showrunner import config
from showrunner.clients import _genblaze


def test_full_mock_shot_manifest_verifies(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    kf = tmp_path / "kf.png"
    _genblaze.generate_image("a detective", out_path=str(kf), model=config.IMAGE_MODEL)
    m = _genblaze.animate("push in", out_path=str(tmp_path / "c.mp4"),
                          model=config.VIDEO_MODELS[config.Tier.FINAL],
                          keyframe=str(kf), seconds=5, size=config.SIZE_1080P)
    assert _genblaze.manifest_ok(m)


def test_no_dashscope_import_on_hot_path():
    import importlib, showrunner.clients.qwen as q, showrunner.clients.wan as w
    import showrunner.clients.qwen_image as qi, showrunner.clients.tts as t
    for mod in (q, w, qi, t):
        src = importlib.util.find_spec(mod.__name__).origin
        text = open(src).read()
        assert "dashscope" not in text and "oss2" not in text
