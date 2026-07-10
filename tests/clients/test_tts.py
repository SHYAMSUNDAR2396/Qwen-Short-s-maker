from pathlib import Path

from showrunner import config
from showrunner.budget import BudgetLedger
from showrunner.clients.tts import TTSClient


def test_speak_mock(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    led = BudgetLedger()
    p = TTSClient(led, out_dir=str(tmp_path)).speak("hello world", shot_index=1)
    assert p.endswith("shot_01.wav")


def test_speak_real_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    captured = {}

    def fake_synthesize(text, *, out_path, model, voice):
        captured["text"] = text
        captured["out_path"] = out_path
        captured["model"] = model
        captured["voice"] = voice
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"RIFF....")
        return object()

    monkeypatch.setattr("showrunner.clients.tts._genblaze.synthesize", fake_synthesize)
    led = BudgetLedger()
    p = TTSClient(led, out_dir=str(tmp_path)).speak(
        "hi", shot_index=2, model="fugatto", voice="longanyang"
    )
    assert p.endswith("shot_02.wav")
    assert captured["text"] == "hi"
    assert captured["out_path"] == p
    assert captured["model"] == "fugatto"
    assert captured["voice"] == "longanyang"
    # charge_tts fired: an entry was recorded (rate for "fugatto" is 0.0 in
    # config.PRICES, so `led.spent` itself would stay 0 even when charged).
    assert len(led.entries) == 1
    assert led.entries[0][0].startswith("tts:fugatto:")
