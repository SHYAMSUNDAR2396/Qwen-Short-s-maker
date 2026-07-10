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
    def fake_synth(text, out_path, model, voice):
        from pathlib import Path
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        open(out_path, "wb").write(b"RIFF....")
    monkeypatch.setattr("showrunner.clients.tts.TTSClient._real_speak",
                        lambda self, text, path, model, voice: fake_synth(text, str(path), model, voice))
    p = TTSClient(BudgetLedger(), out_dir=str(tmp_path)).speak("hi", shot_index=2)
    assert p.endswith("shot_02.wav")
