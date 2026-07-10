from showrunner import config
from showrunner.clients.oss import OSSClient

def test_put_mock_returns_local_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    f = tmp_path / "a.txt"; f.write_text("hi")
    assert OSSClient().put(str(f)) == str(f)

def test_put_real_uploads_and_returns_url(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    calls = {}
    class FakeBackend:
        def put(self, key, data, **kw): calls["key"] = key; return key
        def get_durable_url(self, key): return f"https://b2/{key}"
    monkeypatch.setattr("showrunner.clients.oss._genblaze.b2_backend", lambda: FakeBackend())
    f = tmp_path / "clip.mp4"; f.write_bytes(b"x")
    url = OSSClient().put(str(f))
    assert url == "https://b2/clip.mp4" and calls["key"] == "clip.mp4"
