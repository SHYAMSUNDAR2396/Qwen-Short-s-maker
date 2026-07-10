from showrunner import config
from showrunner.clients.qwen import QwenClient


def test_chat_mock_unchanged(monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    out = QwenClient().chat("hello", model="qwen-2.5-72b-instruct")
    assert isinstance(out, str) and out


def test_chat_real_calls_nim(monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    seen = {}

    def fake_chat(messages, *, model, json_mode=False):
        seen["model"] = model
        seen["messages"] = messages
        return "hi there"

    monkeypatch.setattr("showrunner.clients.qwen._genblaze.chat", fake_chat)
    out = QwenClient().chat("hello", model="qwen-2.5-72b-instruct", system="be nice")
    assert out == "hi there"
    assert seen["messages"][0]["role"] == "system"
    assert seen["model"] == "qwen-2.5-72b-instruct"


def test_chat_real_forwards_json_mode(monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    seen = {}

    def fake_chat(messages, *, model, json_mode=False):
        seen["json_mode"] = json_mode
        return '{"ok": true}'

    monkeypatch.setattr("showrunner.clients.qwen._genblaze.chat", fake_chat)
    QwenClient().chat("hello", model="qwen-2.5-72b-instruct", json_mode=True)
    assert seen["json_mode"] is True


def test_vl_check_real_calls_nim(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MOCK", False)
    seen = {}

    def fake_chat(messages, *, model, json_mode=False):
        seen["model"] = model
        seen["messages"] = messages
        seen["json_mode"] = json_mode
        return '{"match": true, "score": 9.0, "notes": "ok"}'

    monkeypatch.setattr("showrunner.clients.qwen._genblaze.chat", fake_chat)
    img = tmp_path / "frame.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    out = QwenClient().vl_check(str(img), "does this match?")
    assert out == {"match": True, "score": 9.0, "notes": "ok"}
    content = seen["messages"][0]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image_url"
    assert seen["json_mode"] is True


def test_vl_multi_real_calls_nim(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MOCK", False)
    seen = {}

    def fake_chat(messages, *, model):
        seen["model"] = model
        seen["messages"] = messages
        return "a description of the frames"

    monkeypatch.setattr("showrunner.clients.qwen._genblaze.chat", fake_chat)
    img = tmp_path / "frame.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    out = QwenClient().vl_multi([str(img), str(img)], "describe")
    assert out == "a description of the frames"
    content = seen["messages"][0]["content"]
    assert content[-1]["type"] == "text"
    assert content[0]["type"] == "image_url"
