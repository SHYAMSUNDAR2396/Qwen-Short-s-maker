# Qwen Cloud → Backblaze + NVIDIA NIM + Genblaze Migration — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move all generation off Qwen Cloud (DashScope + Alibaba OSS) onto Backblaze B2 + NVIDIA NIM, orchestrated through the Genblaze SDK, without changing the LangGraph pipeline or craft logic.

**Architecture:** Anti-corruption adapter boundary. The five client modules keep their exact public signatures; only their bodies change. All raw Genblaze `Pipeline`/provider/sink usage is isolated in ONE new helper module `clients/_genblaze.py` (built and verified against the installed package in Task 2). Every other task calls that helper's stable, concrete functions. `graph.py`, all `agents/*`, `budget.py`, the critic gate, the human-approval interrupt, `SHOWRUNNER_MOCK`, and `series/orchestrator.py` are untouched.

**Tech Stack:** Python ≥3.11, Genblaze (`genblaze` 0.4.x umbrella → `genblaze_core` 0.3.x, `genblaze_nvidia` 0.3.x, `genblaze_s3` 0.3.x), Backblaze B2 (S3 API via boto3), NVIDIA NIM, pytest, LangGraph (unchanged).

## Global Constraints

- `requires-python = ">=3.11"` — do not use 3.12+-only syntax.
- **Signature preservation:** `OSSClient.put`, `QwenClient.chat/chat_json/vl_check/vl_multi`, `QwenImageClient.generate_reference/generate_reference_candidates/edit_keyframe`, `WanClient.animate`, `TTSClient.speak` keep their current signatures exactly. Only bodies change.
- **MOCK invariant:** with `SHOWRUNNER_MOCK=1` the full pipeline runs with zero network and zero spend, and still produces verifiable manifests. Every task's tests run in mock mode unless explicitly credential-gated.
- **Adapter boundary:** changes are confined to `src/showrunner/clients/{_genblaze.py,oss.py,qwen.py,qwen_image.py,wan.py,tts.py}`, `src/showrunner/config.py`, `pyproject.toml`, `tests/`, and one chained-pipeline call site inside `qwen_image.py`/`wan.py`. Do NOT edit `graph.py`, `agents/*`, `budget.py`, `state.py`, `series/*`.
- **Real Genblaze API surface (verified from wheel source, use these exact names):**
  - `from genblaze_s3 import S3StorageBackend` → `S3StorageBackend.for_backblaze(bucket=None, *, region=None, key_id=None, app_key=None, public_url_base=None, auto_lifecycle=False, preflight=True)`; env `B2_BUCKET/B2_REGION/B2_KEY_ID/B2_APP_KEY`; `.put(key, data, *, content_type=None, metadata=None) -> key`; `.get_durable_url(key)`, `.presigned_get_url(key, expires_in=)`.
  - `from genblaze import Pipeline, Modality, ObjectStorageSink, KeyStrategy, Asset, Manifest` (umbrella shim over `genblaze_core`).
  - `Pipeline(name, chain=<bool>).step(provider, *, model, prompt=None, modality=Modality.IMAGE, step_type=StepType.GENERATE, input_from=None, external_inputs=None, **params).run(sink=None, timeout=None, raise_on_failure=None) -> PipelineResult`; `result` destructures `run, manifest = result`; `result.save(path, embed=True)`; `result.manifest.verify()`; `result.succeeded_steps()`.
  - `Modality.{IMAGE,VIDEO,AUDIO,TEXT}`; `StepType.{GENERATE,EDIT}`.
  - `from genblaze_nvidia import NvidiaImageProvider, NvidiaVideoProvider, NvidiaAudioProvider, chat` (NOTE: `Nvidia*`, not `NVIDIA*`); `chat(model, messages, **kwargs) -> ChatResponse`; env `NVIDIA_API_KEY`.
  - `from genblaze_core.testing import MockProvider, MockVideoProvider, MockAudioProvider`.
- **Hard blocker:** dev disk is full (~154 MiB free). Task 1 frees space; nothing else can run until it does.

---

## File structure

| File | Responsibility | Tasks |
|---|---|---|
| `pyproject.toml` | Declare genblaze deps; drop `oss2`/`dashscope` from hot path (Task 9) | 1, 9 |
| `src/showrunner/config.py` | New env (`NVIDIA_API_KEY`, `B2_*`), NIM model-id table, NIM pricing, mock-provider selector | 3 |
| `src/showrunner/clients/_genblaze.py` (new) | The ONLY module touching raw Genblaze `Pipeline`/providers/sinks. Stable helper functions used by every client. | 2 (build), used by 4-8 |
| `src/showrunner/clients/oss.py` | `OSSClient.put` body → B2 backend | 4 |
| `src/showrunner/clients/qwen.py` | chat/vl bodies → `genblaze_nvidia.chat` | 5 |
| `src/showrunner/clients/qwen_image.py` | reference/keyframe bodies → `_genblaze.generate_image` | 6 |
| `src/showrunner/clients/wan.py` | `animate` body → `_genblaze.animate` + keyframe→clip chain | 7 |
| `src/showrunner/clients/tts.py` | `speak` body → NvidiaAudio or Piper | 8 |
| `tests/clients/test_*.py` | Per-client mock + credential-gated tests | each |
| `README.md`, `.env.example` | B2/NVIDIA env docs; remove Alibaba/Qwen framing | 9 |

---

## Task 1: Free disk, install Genblaze, lock deps

**Files:**
- Modify: `pyproject.toml` (dependencies)
- Create: `.env.example`

**Interfaces:**
- Produces: an environment where `import genblaze, genblaze_s3, genblaze_nvidia, genblaze_core` all succeed and `pytest` runs.

- [ ] **Step 1: Free disk space**

Run: `df -h /` — confirm free space. If <2 GiB free, reclaim space (pip/npm caches, `~/Library/Caches`, old venvs, Docker). Do not proceed until `df -h /` shows ≥2 GiB free.

- [ ] **Step 2: Add genblaze deps to `pyproject.toml`**

In `[project].dependencies`, add:
```toml
    "genblaze>=0.4,<0.5",
    "genblaze-core>=0.3,<0.4",
    "genblaze-s3>=0.3,<0.4",
    "genblaze-nvidia>=0.3,<0.4",
    "boto3>=1.34",
```
Leave `oss2` and `dashscope` in place for now (removed in Task 9).

- [ ] **Step 3: Install**

Run: `.venv/bin/python -m pip install -e ".[dev,api]"`
Expected: completes without `No space left on device`.

- [ ] **Step 4: Verify imports**

Run:
```bash
.venv/bin/python -c "import genblaze, genblaze_core, genblaze_s3, genblaze_nvidia; from genblaze import Pipeline, Modality, ObjectStorageSink, KeyStrategy; from genblaze_s3 import S3StorageBackend; from genblaze_nvidia import NvidiaImageProvider, NvidiaVideoProvider, NvidiaAudioProvider, chat; from genblaze_core.testing import MockProvider, MockVideoProvider, MockAudioProvider; print('OK')"
```
Expected: prints `OK`. If any name errors, run `.venv/bin/python -c "import genblaze; print(dir(genblaze))"` and reconcile against the Global Constraints surface before continuing.

- [ ] **Step 5: Confirm existing suite still green**

Run: `.venv/bin/python -m pytest -q`
Expected: the existing 40 tests pass (deps added, nothing wired yet).

- [ ] **Step 6: Write `.env.example`**

```
SHOWRUNNER_MOCK=1
NVIDIA_API_KEY=nvapi-...
B2_BUCKET=showrunner-assets
B2_REGION=us-west-004
B2_KEY_ID=...
B2_APP_KEY=...
```

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml .env.example
git commit -m "build: add genblaze + boto3 deps; document B2/NVIDIA env"
```

---

## Task 2: Build the Genblaze helper module (`clients/_genblaze.py`)

This is the spike that pins the real API. All raw Pipeline/provider/sink code lives here and nowhere else. It exposes stable, concrete functions the other tasks call.

**Files:**
- Create: `src/showrunner/clients/_genblaze.py`
- Test: `tests/clients/test_genblaze_helper.py`

**Interfaces:**
- Produces (stable signatures other tasks depend on):
  - `b2_backend() -> S3StorageBackend`
  - `b2_sink() -> ObjectStorageSink`  (fresh per run; construct new each call)
  - `image_provider() -> BaseProvider`  (Nvidia in real mode, Mock in MOCK)
  - `video_provider() -> BaseProvider`
  - `generate_image(prompt: str, *, out_path: str, model: str, input_image: str | None = None) -> "Manifest"` — runs a 1-step image (or EDIT if `input_image`) pipeline, writes the image to `out_path`, returns the verifiable manifest.
  - `animate(prompt: str, *, out_path: str, model: str, keyframe: str, seconds: int, size: str) -> "Manifest"` — keyframe(image asset)→video chained pipeline, writes the clip to `out_path`, returns the manifest.
  - `chat(messages: list[dict], *, model: str) -> str` — NIM chat text.
  - `manifest_ok(m) -> bool` — `bool(m.verify())`.
- Consumes: `config.MOCK`, `config` env values.

- [ ] **Step 1: Write the failing test (mock mode — no creds, no network)**

```python
# tests/clients/test_genblaze_helper.py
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


def test_chat_mock_returns_text():
    txt = _genblaze.chat([{"role": "user", "content": "hi"}], model="qwen-2.5-72b")
    assert isinstance(txt, str) and txt
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/clients/test_genblaze_helper.py -q`
Expected: FAIL — `ModuleNotFoundError: showrunner.clients._genblaze`.

- [ ] **Step 3: Implement `_genblaze.py`**

```python
"""The single seam onto the Genblaze SDK.

Every raw Pipeline / provider / sink call in the codebase lives here. Clients
call the stable functions below; if the SDK's surface shifts, only this file
changes. In MOCK mode the same Pipeline machinery runs with Genblaze's built-in
mock providers and a local filesystem sink — real manifests, zero spend.
"""
from __future__ import annotations

from pathlib import Path

from genblaze import Pipeline, Modality, ObjectStorageSink, KeyStrategy, Asset
from genblaze_core.models.enums import StepType
from genblaze_core.testing import MockProvider, MockVideoProvider
from genblaze_nvidia import NvidiaImageProvider, NvidiaVideoProvider, chat as _nim_chat
from genblaze_s3 import S3StorageBackend

from .. import config


def b2_backend() -> S3StorageBackend:
    """B2 backend from env (B2_BUCKET/B2_REGION/B2_KEY_ID/B2_APP_KEY).

    preflight=False in MOCK so tests never touch the network; True otherwise so
    bad creds fail loudly at construction rather than mid-upload.
    """
    return S3StorageBackend.for_backblaze(preflight=not config.MOCK)


def b2_sink() -> ObjectStorageSink:
    """Fresh sink per run (ObjectStorageSink is run-scoped and closes on run)."""
    return ObjectStorageSink(b2_backend(), key_strategy=KeyStrategy.CONTENT_ADDRESSABLE)


def image_provider():
    return MockProvider() if config.MOCK else NvidiaImageProvider()


def video_provider():
    return MockVideoProvider() if config.MOCK else NvidiaVideoProvider()


def _sink():
    # In MOCK we don't upload to B2; the pipeline still produces a manifest.
    return None if config.MOCK else b2_sink()


def generate_image(prompt: str, *, out_path: str, model: str,
                   input_image: str | None = None):
    """1-step image generate (or EDIT when input_image is given). Writes the
    image to out_path and returns the verifiable Manifest."""
    p = Pipeline("image")
    step_kwargs = dict(model=model, prompt=prompt, modality=Modality.IMAGE)
    if input_image:
        step_kwargs["step_type"] = StepType.EDIT
        step_kwargs["external_inputs"] = [Asset.from_path(input_image)]
    result = p.step(image_provider(), **step_kwargs).run(sink=_sink(), timeout=300)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    result.save(out_path, embed=False)
    return result.manifest


def animate(prompt: str, *, out_path: str, model: str, keyframe: str,
            seconds: int, size: str):
    """keyframe(image) -> video, chained so the manifest carries image→clip
    lineage. Writes the clip to out_path and returns the Manifest."""
    aspect = "9:16"
    result = (
        Pipeline("episode-shot", chain=True)
        .step(image_provider(), model=config.IMAGE_EDIT_MODEL, prompt=prompt,
              modality=Modality.IMAGE, step_type=StepType.EDIT,
              external_inputs=[Asset.from_path(keyframe)])
        .step(video_provider(), model=model, prompt=prompt,
              modality=Modality.VIDEO, input_from=0,
              duration=seconds, aspect_ratio=aspect)
        .run(sink=_sink(), timeout=600)
    )
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    result.save(out_path, embed=True)  # embed manifest into the MP4
    return result.manifest


def chat(messages: list[dict], *, model: str) -> str:
    resp = _nim_chat(model, messages)
    return getattr(resp, "text", None) or resp.content or str(resp)


def manifest_ok(m) -> bool:
    return bool(m.verify())
```

- [ ] **Step 4: Run test; adjust to the real API if needed**

Run: `.venv/bin/python -m pytest tests/clients/test_genblaze_helper.py -q`
Expected: PASS. If a call errors (e.g. `Asset.from_path` missing, `result.save` signature differs, MockProvider needs args), introspect the real signature and fix ONLY this file:
```bash
.venv/bin/python -c "import inspect,genblaze_core.models.asset as a; print([n for n in dir(a.Asset) if not n.startswith('_')])"
.venv/bin/python -c "import inspect; from genblaze_core.pipeline.result import PipelineResult; print(inspect.signature(PipelineResult.save))"
.venv/bin/python -c "import inspect; from genblaze_core.testing import MockProvider; print(inspect.signature(MockProvider.__init__))"
```
Re-run until green. The helper's *function signatures* (Interfaces block) must not change — only their internals.

- [ ] **Step 5: Credential-gated real smoke test (optional at authoring, required before submission)**

```python
# append to tests/clients/test_genblaze_helper.py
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
```
If `succeeded_asset_key` is needed, add it to `_genblaze.py` reading `m` / `result.succeeded_steps()[-1]` asset key. Keep it in this file.

- [ ] **Step 6: Commit**

```bash
git add src/showrunner/clients/_genblaze.py tests/clients/test_genblaze_helper.py
git commit -m "feat(clients): add _genblaze helper — single seam onto Genblaze SDK"
```

---

## Task 3: Config — NIM models, B2 env, NIM pricing

**Files:**
- Modify: `src/showrunner/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `config.NVIDIA_API_KEY`, `config.B2_*` (via env), NIM model ids on the existing names (`IMAGE_MODEL`, `IMAGE_EDIT_MODEL`, `VIDEO_MODELS`, `TEXT_MODELS`, `VL_MODEL`, `TTS_MODEL`), NIM `PRICES` table. Names unchanged so callers don't move.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_config.py
from showrunner import config

def test_model_ids_are_non_empty_strings():
    assert isinstance(config.video_model(config.Tier.FINAL), str) and config.video_model(config.Tier.FINAL)
    assert config.IMAGE_MODEL and config.IMAGE_EDIT_MODEL
    assert config.TEXT_MODELS[config.Tier.FINAL] and config.VL_MODEL

def test_pricing_has_entries_for_active_models():
    for m in (config.IMAGE_MODEL, config.IMAGE_EDIT_MODEL,
              config.VIDEO_MODELS[config.Tier.FINAL]):
        assert m in config.PRICES
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_config.py -q`
Expected: FAIL on the pricing assertion (NIM model ids not yet in `PRICES`).

- [ ] **Step 3: Edit `config.py`**

Add near the DashScope block:
```python
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
B2_BUCKET = os.getenv("B2_BUCKET", "")
B2_REGION = os.getenv("B2_REGION", "us-west-004")
```
Repoint model ids (verify exact slugs on build.nvidia.com during first real run; these are the planned defaults):
```python
TEXT_MODELS = {Tier.DRAFT: "qwen-2.5-72b-instruct", Tier.FINAL: "qwen-2.5-72b-instruct"}
TEXT_MODEL_MAX = "llama-3.1-405b-instruct"
VL_MODEL = "nemotron-nano-omni-vision"
IMAGE_MODEL = "qwen-image"
IMAGE_EDIT_MODEL = "flux.1-kontext-dev"   # fallback if qwen-image-edit not on NIM
VIDEO_MODELS = {Tier.DRAFT: "ltx-2-i2v", Tier.FINAL: "ltx-2-i2v"}
TTS_MODEL = "fugatto"   # falls back to local Piper in tts.py if unavailable
```
Repoint `PRICES` to NIM credit estimates (USD-equivalent; refined after the Task-2 real smoke measures credits):
```python
PRICES = {
    "ltx-2-i2v": {"720p": 0.08, "1080p": 0.12},
    "qwen-2.5-72b-instruct": {"in": 0.0, "out": 0.0},   # free tier
    "llama-3.1-405b-instruct": {"in": 0.0, "out": 0.0},
    "qwen-image": {"image": 0.02},
    "flux.1-kontext-dev": {"image": 0.02},
    "nemotron-nano-omni-vision": {"in": 0.0, "out": 0.0},
    "fugatto": {"per_10k_chars": 0.0},
}
```

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_config.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/showrunner/config.py tests/test_config.py
git commit -m "config: repoint models/pricing to NVIDIA NIM; add B2 env"
```

---

## Task 4: Storage — `OSSClient.put` → Backblaze B2

**Files:**
- Modify: `src/showrunner/clients/oss.py`
- Test: `tests/clients/test_oss.py`

**Interfaces:**
- Consumes: `_genblaze.b2_backend()`.
- Produces: `OSSClient.put(local_path, key=None) -> str` (URL in real mode, local path in MOCK) — signature unchanged.

- [ ] **Step 1: Write the failing test**

```python
# tests/clients/test_oss.py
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/clients/test_oss.py -q`
Expected: FAIL — real branch still uses `oss2`.

- [ ] **Step 3: Rewrite `oss.py`**

```python
"""Asset store for keyframes, clips, audio, final renders.

In MOCK mode this returns local paths so the pipeline runs without cloud
credentials. In real mode it uploads to Backblaze B2 (S3-compatible) via the
Genblaze S3 backend and returns a durable URL.
"""
from __future__ import annotations

from pathlib import Path

from .. import config
from . import _genblaze


class OSSClient:
    def put(self, local_path: str, key: str | None = None) -> str:
        if config.MOCK:
            return local_path  # local path stands in for the remote URL
        key = key or Path(local_path).name
        backend = _genblaze.b2_backend()
        with open(local_path, "rb") as fh:
            backend.put(key, fh)
        return backend.get_durable_url(key)
```

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/clients/test_oss.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/showrunner/clients/oss.py tests/clients/test_oss.py
git commit -m "feat(clients): OSSClient.put uploads to Backblaze B2"
```

---

## Task 5: Chat/VL — `QwenClient` → NIM

**Files:**
- Modify: `src/showrunner/clients/qwen.py`
- Test: `tests/clients/test_qwen.py`

**Interfaces:**
- Consumes: `_genblaze.chat(messages, model=...)`.
- Produces: `QwenClient.chat/chat_json/vl_check/vl_multi` unchanged signatures; real branch calls NIM.

- [ ] **Step 1: Write the failing test**

```python
# tests/clients/test_qwen.py
from showrunner import config
from showrunner.clients.qwen import QwenClient

def test_chat_mock_unchanged(monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    out = QwenClient().chat("hello", model="qwen-2.5-72b-instruct")
    assert isinstance(out, str) and out

def test_chat_real_calls_nim(monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    seen = {}
    def fake_chat(messages, *, model):
        seen["model"] = model; seen["messages"] = messages; return "hi there"
    monkeypatch.setattr("showrunner.clients.qwen._genblaze.chat", fake_chat)
    out = QwenClient().chat("hello", model="qwen-2.5-72b-instruct", system="be nice")
    assert out == "hi there"
    assert seen["messages"][0]["role"] == "system"
    assert seen["model"] == "qwen-2.5-72b-instruct"
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/clients/test_qwen.py -q`
Expected: FAIL — real branch still constructs an `openai.OpenAI` client.

- [ ] **Step 3: Edit `qwen.py`**

Remove the `OpenAI` client construction in `__init__` (delete the `if not config.MOCK:` block and `self._client`). In `chat`, replace the real branch:
```python
        if config.MOCK:
            out = self._mock_chat(prompt, json_mode=json_mode)
        else:
            from . import _genblaze
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            out = _genblaze.chat(messages, model=model)
```
In `vl_check`/`vl_multi`, replace the real branch to build an OpenAI-style multimodal message and call `_genblaze.chat` with `config.VL_MODEL`:
```python
        # real branch of vl_check:
        from . import _genblaze
        content = [
            {"type": "text", "text": question},
            {"type": "image_url", "image_url": {"url": _image_to_url(image_path)}},
        ]
        raw = _genblaze.chat([{"role": "user", "content": content}], model=model)
        return json.loads(raw) if raw.strip().startswith("{") else {"score": 0, "notes": raw}
```
Keep `_image_to_url`, `_estimate_tokens`, mock helpers, and all ledger `charge_text` calls exactly as-is.

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/clients/test_qwen.py -q`
Expected: PASS.

- [ ] **Step 5: Full suite still green**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS (agents that call `QwenClient` are untouched and still work in mock).

- [ ] **Step 6: Commit**

```bash
git add src/showrunner/clients/qwen.py tests/clients/test_qwen.py
git commit -m "feat(clients): route QwenClient chat/VL through NVIDIA NIM"
```

---

## Task 6: Images — `QwenImageClient` → NIM image

**Files:**
- Modify: `src/showrunner/clients/qwen_image.py`
- Test: `tests/clients/test_qwen_image.py`

**Interfaces:**
- Consumes: `_genblaze.generate_image(prompt, out_path=, model=, input_image=)`.
- Produces: `generate_reference(character, prompt, idx=0) -> path`, `generate_reference_candidates(character, prompt, n=5) -> [path]`, `edit_keyframe(ref_image, scene_prompt, *, shot_index, size) -> path` — signatures unchanged.

- [ ] **Step 1: Write the failing test**

```python
# tests/clients/test_qwen_image.py
from showrunner import config
from showrunner.budget import BudgetLedger
from showrunner.clients.qwen_image import QwenImageClient

def test_generate_reference_mock(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    c = QwenImageClient(BudgetLedger(), out_dir=str(tmp_path))
    p = c.generate_reference("Kael", "a detective")
    assert p.endswith(".png")

def test_edit_keyframe_real_calls_helper(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    seen = {}
    def fake_gen(prompt, *, out_path, model, input_image=None):
        open(out_path, "wb").write(b"x"); seen.update(model=model, input_image=input_image)
        class M:
            def verify(self): return True
        return M()
    monkeypatch.setattr("showrunner.clients.qwen_image._genblaze.generate_image", fake_gen)
    c = QwenImageClient(BudgetLedger(), out_dir=str(tmp_path))
    ref = tmp_path / "ref.png"; ref.write_bytes(b"r")
    p = c.edit_keyframe(str(ref), "Kael, close-up", shot_index=3, size=config.FINAL_SIZE)
    assert p.endswith("shot_03.png")
    assert seen["input_image"] == str(ref)
    assert seen["model"] == config.IMAGE_EDIT_MODEL
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/clients/test_qwen_image.py -q`
Expected: FAIL — real branch still calls DashScope (`_real_generate`/`_real_edit`).

- [ ] **Step 3: Edit `qwen_image.py`**

Replace the real branches only; keep MOCK `_mockmedia` calls, ledger `charge_image` calls, and the class API.
```python
    def generate_reference(self, character: str, prompt: str, idx: int = 0) -> str:
        path = self.out_dir / "refs" / f"{_slug(character)}_{idx:02d}.png"
        if config.MOCK:
            _mockmedia.make_keyframe(path, f"REF {character}",
                                     config.SIZE_1080P.replace("*", "x"), idx)
        else:
            from . import _genblaze
            _genblaze.generate_image(prompt, out_path=str(path), model=config.IMAGE_MODEL)
        if self.ledger:
            self.ledger.charge_image(config.IMAGE_MODEL)
        return str(path)

    def edit_keyframe(self, ref_image: str, scene_prompt: str, *, shot_index: int, size: str) -> str:
        path = self.out_dir / "keyframes" / f"shot_{shot_index:02d}.png"
        if config.MOCK:
            _mockmedia.make_keyframe(path, f"KF {shot_index}", size.replace("*", "x"), shot_index)
        else:
            from . import _genblaze
            _genblaze.generate_image(scene_prompt, out_path=str(path),
                                     model=config.IMAGE_EDIT_MODEL, input_image=ref_image)
        if self.ledger:
            self.ledger.charge_image(config.IMAGE_EDIT_MODEL)
        return str(path)
```
Delete `_real_generate`, `_real_edit`, and now-unused httpx helpers (`_poll_image_task`, `_extract_image_url`, `_download`, `_to_base64_or_url`, `_raise_for_status`). Keep `_slug`.

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/clients/test_qwen_image.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/showrunner/clients/qwen_image.py tests/clients/test_qwen_image.py
git commit -m "feat(clients): route image gen/edit through NVIDIA NIM (Genblaze)"
```

---

## Task 7: Video — `WanClient.animate` → NIM video + chained manifest

**Files:**
- Modify: `src/showrunner/clients/wan.py`
- Test: `tests/clients/test_wan.py`

**Interfaces:**
- Consumes: `_genblaze.animate(prompt, out_path=, model=, keyframe=, seconds=, size=)`.
- Produces: `WanClient.animate(keyframe, prompt, *, shot_index, seconds, model, size, ref_image=None) -> path` — signature unchanged; charges ledger only on success.

- [ ] **Step 1: Write the failing test**

```python
# tests/clients/test_wan.py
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
    assert led.spent() > 0  # charged on success

def test_animate_real_calls_helper_and_charges(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    def fake_animate(prompt, *, out_path, model, keyframe, seconds, size):
        open(out_path, "wb").write(b"v")
        class M:
            def verify(self): return True
        return M()
    monkeypatch.setattr("showrunner.clients.wan._genblaze.animate", fake_animate)
    led = BudgetLedger()
    kf = tmp_path / "kf.png"; kf.write_bytes(b"k")
    c = WanClient(led, out_dir=str(tmp_path))
    p = c.animate(str(kf), "push in", shot_index=2, seconds=5,
                  model=config.VIDEO_MODELS[config.Tier.FINAL], size=config.SIZE_1080P)
    assert p.endswith("shot_02.mp4") and led.spent() > 0
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/clients/test_wan.py -q`
Expected: FAIL — real branch still uses DashScope.

- [ ] **Step 3: Edit `wan.py`**

Replace the real branch in `animate`; keep the MOCK branch, the `charge_video` call, and `_price_key`.
```python
        if config.MOCK:
            _mockmedia.make_clip(path, f"S{shot_index} {res}", seconds,
                                 size.replace("*", "x"), shot_index)
        else:
            from . import _genblaze
            _genblaze.animate(prompt, out_path=str(path), model=model,
                              keyframe=keyframe, seconds=seconds, size=size)
        if self.ledger:
            self.ledger.charge_video(model, _price_key(model, res), seconds)
        return str(path)
```
Delete `_real_animate`, `_animate_once`, and now-unused helpers (`_raise_for_status`, `_to_data_uri_or_url`, `_resolution`, `_is_retryable`, `_RETRYABLE_HINTS`, `_PERMANENT_HINTS`). Keep `_price_key`. (Retry/moderation handling now lives in Genblaze's provider layer via `run(max_retries=...)`; the ledger-on-success invariant is preserved because a failed `run` raises before `charge_video`.)

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/clients/test_wan.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/showrunner/clients/wan.py tests/clients/test_wan.py
git commit -m "feat(clients): animate via NVIDIA NIM with chained keyframe->clip manifest"
```

---

## Task 8: TTS — `TTSClient.speak` → NIM audio or local Piper

**Files:**
- Modify: `src/showrunner/clients/tts.py`
- Test: `tests/clients/test_tts.py`

**Interfaces:**
- Consumes: `genblaze_nvidia.NvidiaAudioProvider` OR local `piper` (fallback).
- Produces: `TTSClient.speak(text, *, shot_index, seconds=5, model=config.TTS_MODEL, voice=config.TTS_VOICE) -> path` — signature unchanged.

- [ ] **Step 1: Write the failing test**

```python
# tests/clients/test_tts.py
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
        open(out_path, "wb").write(b"RIFF....")
    monkeypatch.setattr("showrunner.clients.tts.TTSClient._real_speak",
                        lambda self, text, path, model, voice: fake_synth(text, str(path), model, voice))
    p = TTSClient(BudgetLedger(), out_dir=str(tmp_path)).speak("hi", shot_index=2)
    assert p.endswith("shot_02.wav")
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/clients/test_tts.py -q`
Expected: FAIL — `_real_speak` still imports `dashscope`.

- [ ] **Step 3: Edit `tts.py`**

Keep the `speak` method and ledger `charge_tts` call exactly. Replace `_real_speak` body:
```python
    def _real_speak(self, text: str, path: Path, model: str, voice: str) -> None:
        """Synthesize via NVIDIA NIM audio if available; else local Piper.

        Both paths write a WAV to `path`. Piper is a zero-credit fallback so the
        feature works even if no free TTS NIM is exposed (see migration §8)."""
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            from genblaze_nvidia import NvidiaAudioProvider
            from genblaze import Pipeline, Modality
            result = (Pipeline("tts")
                      .step(NvidiaAudioProvider(), model=model, prompt=text,
                            modality=Modality.AUDIO, voice=voice)
                      .run(timeout=120))
            result.save(str(path), embed=False)
        except Exception:
            self._piper(text, path, voice)

    def _piper(self, text: str, path: Path, voice: str) -> None:
        """Local Piper TTS fallback (zero credits). Requires `piper` on PATH."""
        import subprocess
        subprocess.run(["piper", "--model", voice, "--output_file", str(path)],
                       input=text.encode(), check=True)
```
Remove the `dashscope`/`tts_v2` import.

- [ ] **Step 4: Run to verify it passes**

Run: `.venv/bin/python -m pytest tests/clients/test_tts.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/showrunner/clients/tts.py tests/clients/test_tts.py
git commit -m "feat(clients): TTS via NVIDIA NIM audio with local Piper fallback"
```

---

## Task 9: Cleanup — drop DashScope/OSS from hot path, docs, full mock run

**Files:**
- Modify: `pyproject.toml`, `README.md`, `src/showrunner/config.py`
- Test: `tests/test_end_to_end_mock.py`

**Interfaces:**
- Produces: a green full-mock run asserting the pipeline still completes and emits a verifiable manifest.

- [ ] **Step 1: Write the end-to-end mock test**

```python
# tests/test_end_to_end_mock.py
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_end_to_end_mock.py -q`
Expected: the import-guard test may fail if stray `dashscope`/`oss2` references remain; fix them.

- [ ] **Step 3: Remove dead deps and references**

In `pyproject.toml` delete `"oss2>=2.18"` and `"dashscope>=1.20"`. Grep and remove any leftover `DASHSCOPE_WS_URL`/cosyvoice comments in `config.py` that no longer apply. Run `.venv/bin/python -m pip uninstall -y oss2 dashscope` (optional).

- [ ] **Step 4: Update README + run to verify pass**

Rewrite the project description and any Qwen/Alibaba framing in `README.md` to B2 + NVIDIA NIM + Genblaze; document the `.env` keys from `.env.example`.
Run: `.venv/bin/python -m pytest -q`
Expected: full suite PASS.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml README.md src/showrunner/config.py tests/test_end_to_end_mock.py
git commit -m "chore: drop dashscope/oss2; reframe README around B2+NIM+Genblaze"
```

---

## Self-review notes

- **Spec coverage:** §1 adapter table → Tasks 4–8; §2 config/env/mock → Task 3 + `_genblaze._sink`/mock providers; §3 URL bridge → Task 4 (`put`→`get_durable_url`); §4 provenance emit + verify → `_genblaze.animate` embeds manifest, Tasks 2/9 assert `verify()`; §5 error handling → `for_backblaze(preflight)`, `run(max_retries)`, ledger-on-success preserved (Task 7); §6 testing → per-task mock + Task 2 cred-gated smoke + Task 9 e2e; §7 order → task order (disk→storage→chat→image→video→tts→cleanup); §8 success criteria → Task 9 guards. **Deferred by spec (not planned here):** provenance viewer/verifier UI, provider-swap toggle UI, `genblaze index` Parquet catalog run — these belong to the provenance-UI sub-project.
- **Placeholder scan:** the only "verify live" item is the NIM model *slugs* in Task 3 — genuinely external (build.nvidia.com), flagged, with FLUX/Piper fallbacks specified; not a code placeholder.
- **Type consistency:** `_genblaze` function names/signatures are defined in Task 2's Interfaces block and used verbatim in Tasks 4–9 (`generate_image`, `animate`, `chat`, `b2_backend`, `manifest_ok`). Client method signatures match the current code exactly (checked against source).
