from showrunner import config
from showrunner.budget import BudgetLedger
from showrunner.clients.wan import WanClient


def test_animate_mock(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    kf = tmp_path / "kf.png"; kf.write_bytes(b"k")
    led = BudgetLedger()
    c = WanClient(led, out_dir=str(tmp_path))
    p = c.animate(str(kf), "push in", shot_index=1, seconds=5,
                  model=config.VIDEO_MODELS[config.Tier.FINAL], size=config.SIZE_1080P)
    assert p.endswith("shot_01.mp4")
    assert led.spent > 0  # charged on success


def test_animate_real_calls_helper_and_charges(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    captured = {}
    def fake_animate(prompt, *, out_path, model, keyframe, seconds, size):
        captured.update(keyframe=keyframe, model=model, seconds=seconds, size=size)
        open(out_path, "wb").write(b"v")
        class M:
            def verify(self): return True
        return M()
    monkeypatch.setattr("showrunner.clients.wan._genblaze.animate", fake_animate)
    led = BudgetLedger()
    kf = tmp_path / "kf.png"; kf.write_bytes(b"k")
    c = WanClient(led, out_dir=str(tmp_path))
    model = config.VIDEO_MODELS[config.Tier.FINAL]
    p = c.animate(str(kf), "push in", shot_index=2, seconds=5,
                  model=model, size=config.SIZE_1080P)
    assert p.endswith("shot_02.mp4") and led.spent > 0
    assert captured == {
        "keyframe": str(kf), "model": model, "seconds": 5, "size": config.SIZE_1080P,
    }
