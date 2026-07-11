# Qwen Cloud → Backblaze B2 + NVIDIA NIM + Genblaze — Migration Design

**Date:** 2026-07-11
**Scope:** Sub-project 1 of the Backblaze hackathon migration. Swap the model +
storage + orchestration layer off Qwen Cloud (DashScope + Alibaba OSS) onto
**Backblaze B2 + NVIDIA NIM + the Genblaze SDK**, using an anti-corruption
adapter boundary so the LangGraph pipeline and craft logic are preserved.
**Not in scope:** novel→series ingestion pipeline, provenance viewer/verifier UI
(each its own sub-project). See `docs/BACKBLAZE_MIGRATION_PLAN.md` for the whole.

---

## 0. API verification (done before this design — corrects the migration plan)

The Genblaze packages are real on PyPI and were read from wheel source
(`genblaze` 0.4.1, `genblaze-core` 0.3.4, `genblaze-nvidia` 0.3.1,
`genblaze-s3` 0.3.4). Findings that override `BACKBLAZE_MIGRATION_PLAN.md` §3/§8:

- `genblaze` is a lazy re-export **shim** over `genblaze_core` (the real engine,
  a separate distribution pulled as a dependency). Import either
  `from genblaze import Pipeline` or `from genblaze_core import Pipeline`.
- **Provider class names** are `NvidiaImageProvider`, `NvidiaVideoProvider`,
  `NvidiaChatProvider`, `NvidiaAudioProvider` (+ `chat`/`achat` helpers) —
  NOT the plan's `NVIDIAImageProvider` capitalization.
- `S3StorageBackend.for_backblaze(bucket=None, *, region=None, key_id=None,
  app_key=None, public_url_base=None, auto_lifecycle=False, preflight=True)` is
  real. It reads env `B2_BUCKET / B2_REGION / B2_KEY_ID / B2_APP_KEY` — NOT the
  plan's `OSS_*` names. `preflight=True` raises on bad creds at construction.
- `S3StorageBackend.put(key, data: bytes|BinaryIO, *, content_type=None,
  metadata=None, ...)` returns the **storage key, not a URL**. URLs come from
  `get_url()` / `presigned_get_url(key, expires_in=)` / `get_durable_url(key)`,
  or `public_url_base` for public buckets. This differs from the current
  `OSSClient.put(local_path) → signed_url` shape and must be bridged (§3).
- Confirmed real: `Pipeline`, `Modality`, `ObjectStorageSink`, `KeyStrategy`
  (with `CONTENT_ADDRESSABLE`), `Manifest`/`ManifestVerification` (`.verify()`),
  `ParquetSink` (→ the `genblaze index` catalog), `ModelSpec` + pricing
  registration, and `genblaze_core.testing.MockProvider / MockVideoProvider /
  MockAudioProvider`.

**Still unverified (do during Week 1 build):** exact NIM model *slugs* on
build.nvidia.com (`qwen-image`, `qwen-image-edit`, `ltx-2-i2v`, a vision-QA
model, a free TTS model). The provider *classes* are confirmed; the model ids
are not. FLUX.1-Kontext-dev is the image-edit fallback; local Piper is the TTS
fallback.

## 0a. Hard blocker

The dev machine disk is full (≈154 MiB free, 99–100% capacity). Installing
`genblaze genblaze-nvidia genblaze-s3` (pulls `genblaze_core` + boto3) will fail
until space is freed. **Free disk space before starting.**

---

## 1. Architecture — anti-corruption adapter boundary

Each of the five client modules keeps its **exact current public signature** as
the stable internal contract. Only the method bodies change to call Genblaze.
Everything above the clients is untouched.

| Seam (signature unchanged) | New body |
|---|---|
| `clients/oss.py` `OSSClient.put(local_path, key=None) → url` | `S3StorageBackend.for_backblaze(...).put(key, bytes)` then return a URL (§3) |
| `clients/qwen_image.py` `QwenImageClient.generate_reference / edit_keyframe → path` | `NvidiaImageProvider` (models: qwen-image / qwen-image-edit, FLUX.1-Kontext fallback) |
| `clients/wan.py` `WanClient.animate(...) → clip path` | `NvidiaVideoProvider` (ltx-2-i2v) |
| `clients/qwen.py` `QwenClient.chat / chat_json / vl_check / vl_multi` | `genblaze_nvidia.chat` (OpenAI-compatible) + a vision NIM for `vl_*` |
| `clients/tts.py` `TTSClient.speak(...)` | `NvidiaAudioProvider` if a free TTS NIM exists, else local Piper wrapped as a manifest asset |

**Preserved unchanged:** `graph.py` (LangGraph), all `agents/*`,
`budget.py::BudgetLedger`, the critic gate, the human-approval interrupt,
`SHOWRUNNER_MOCK`, wan retry logic, `series/orchestrator.py`.

**Genblaze `Pipeline(chain=True)` is introduced at exactly one place:** the
keyframe→clip shot step (in `art_director.py` / `agents/video.py`), where the
chained lineage manifest (image asset → video asset) is a *scored feature*. It
is not forced across every stage — the rest use the provider classes directly
behind the existing client methods.

Why this shape: it contains the blast radius of a 0.x SDK to ~5 files on a
one-month deadline, keeps the working retry/budget/mock/VL-QA logic, and still
delivers the full "uses B2 + uses Genblaze + provenance manifests" story.

---

## 2. Config & environment (`config.py`)

- **New env vars:** `NVIDIA_API_KEY` (`nvapi-…`), `B2_BUCKET`, `B2_REGION`,
  `B2_KEY_ID`, `B2_APP_KEY`. Keep `OSS_*` / `DASHSCOPE_*` readable during the
  transition; delete in the Week-4 cleanup.
- **Model-ID table** repointed to NIM slugs (verify live). `IMAGE_EDIT_MODEL`
  falls back to `flux.1-kontext-dev` if qwen-image-edit is not exposed on NIM.
- **Pricing:** repoint `PRICES` to NIM credit accounting via Genblaze
  `register_pricing` / `ModelSpec`. `BudgetLedger` charge math is unchanged —
  only the per-model numbers move.
- **Mock mode:** behind the existing `config.MOCK` branch, wire
  `genblaze_core.testing.MockProvider / MockVideoProvider / MockAudioProvider`.
  Mock-mode then exercises the *real* Genblaze code path (manifests included)
  at zero spend, instead of the current `_mockmedia` stand-in only.

---

## 3. Storage URL-shape bridge (the one real interface mismatch)

The current `OSSClient.put(local_path, key=None)` returns a signed URL directly.
`S3StorageBackend.put(key, data)` returns a key. The adapter body:

1. `key = key or content-addressable-name(local_path)`
2. `backend.put(key, open(local_path,'rb'), content_type=…, metadata=…)`
3. return a URL: `backend.get_durable_url(key)` for public buckets (or
   `presigned_get_url(key, expires_in=3600)` for private).

Construct the backend once with `KeyStrategy.CONTENT_ADDRESSABLE` (dedup +
provenance-friendly keys). Callers of `.put()` see no signature change. In
MOCK, return the local path exactly as today.

---

## 4. Provenance — scope boundary for this migration

**In scope:** emit a `Manifest` per generated asset; emit a chained manifest at
the keyframe→clip step; `assert manifest.verify()` in tests; store
`manifest.json` alongside assets in B2; one `ParquetSink` / `genblaze index`
run producing the story catalog in B2.

**Deferred** to the provenance-UI sub-project: the in-SPA provenance viewer, the
public MP4 verifier page, and the provider-swap toggle UI. (Provider-swap as a
*capability* is free here — a provider constructor change — but its UI is
downstream.)

---

## 5. Error handling

- `for_backblaze(preflight=True)` raises on bad creds at construction — keep it
  on outside tests (fail fast); use `preflight=False` only for offline tests.
- **B2 region gotcha:** regions like `us-east-005` reject cross-region requests
  with 403 (not a 301 redirect), so auto-detect can't recover — `B2_REGION`
  must be set explicitly.
- NIM rate limit is 40 req/min → reuse the existing backoff.
- Preserve wan's "content-moderation blocks are NOT retried, server errors ARE"
  rule, mapped onto Genblaze `ProviderErrorCode` / retry.

---

## 6. Testing

- **Mock end-to-end:** run the existing pipeline in `SHOWRUNNER_MOCK=1` through
  the Genblaze Mock providers; assert a shot `Manifest.verify()` is `True`.
- **Per-client self-check:** one runnable `assert`-based check per swapped
  client (in `__main__` or a small `test_*.py`) — no new framework.
- **Credential-gated smoke test:** single image → NIM → B2 → `get_durable_url`
  reachable → manifest verifies. Skipped automatically when creds are absent.

---

## 7. Order of work (blocker first)

1. **Free disk space** (hard blocker), then
   `pip install genblaze genblaze-nvidia genblaze-s3`.
2. **Storage swap** `oss.py` → B2 (independent, verifiable alone) — prove one
   file round-trips (`put` → `get_durable_url` → fetch) before anything else.
3. `qwen.py` chat + `vl_*` → NIM.
4. `qwen_image.py` → NIM image.
5. `wan.py` → NIM video + the single Genblaze `Pipeline(chain=True)` at
   keyframe→clip.
6. `tts.py` → verify free NIM TTS, else local Piper wrapped as a manifest asset.
7. README/env cleanup (remove Alibaba/Qwen framing; document B2/NVIDIA env).

---

## 8. Success criteria

- `SHOWRUNNER_MOCK=1` full run produces a verifiable manifest, zero spend.
- One real image round-trips to B2 and its `get_durable_url` is fetchable.
- Existing test suite still passes (graph/agents/budget/critic untouched).
- No `oss2` / `dashscope` imports remain on the hot path; all generation flows
  through Genblaze providers + the B2 sink.
- Diff is confined to the five client files + `config.py` + tests (plus the one
  chained-pipeline call site).
