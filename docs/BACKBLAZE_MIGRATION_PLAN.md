# Backblaze Generative Media Hackathon — Migration Plan

**Source project:** AI Showrunner (Qwen Cloud duanju generator)
**Target:** [Backblaze Generative Media Hackathon](https://backblaze-generative-media.devpost.com/)
**Prepared:** 2026-07-03 · **Deadline:** 2026-08-03 5PM EDT (~1 month)

---

## 0. Verdict

The project is a strong fit and eligible from India. Two mandatory tech swaps
(Alibaba OSS → **Backblaze B2**, custom orchestration → **Genblaze SDK**) plus a
model-layer swap (Qwen/Wan on DashScope → **NVIDIA NIM**) convert it into a
qualifying entry. The reframe is "**provenance-first AI drama studio**": the same
multi-episode studio, but every generated asset carries a verifiable SHA-256
lineage manifest stored in B2. This maximises 2 of the 4 judging criteria for free.

---

## 1. Rules that shape the build

| Item | Detail |
|---|---|
| Eligibility | India **allowed** (only Brazil, Quebec, Russia, Crimea, Cuba, Iran, N. Korea excluded) |
| Mandatory tech | **Backblaze B2 Cloud Storage** + **Genblaze SDK** |
| Must be | New OR significantly updated during submission window to incorporate B2/Genblaze |
| Deliverables | Judge-accessible **live URL** · public GitHub repo · text description · **<3-min demo video** |
| Judging (4 equal) | Real-world Utility · Production Readiness · **B2 Storage + Data Orchestration** · **Use of Genblaze** |
| Prizes | $7,000 / $2,000 / $1,000 + 10× 1-hr mentorship |
| Key dates | Submissions close **Aug 3 2026 5PM EDT**; judging Aug 5–11; winners Aug 12 |

Two of four criteria are *directly* about the sponsor tech → the plan must
**showcase** B2 + Genblaze as features, not bury them as plumbing.

---

## 2. Model layer — NVIDIA NIM (free tier)

Sign up: NVIDIA Developer Program → any model → "Get API Key" → `nvapi-...`
(1,000 credits, requestable to 5,000; 40 req/min; no card).

| Pipeline stage | Old (DashScope) | New (NVIDIA NIM) | Notes |
|---|---|---|---|
| Script draft/revise | qwen-flash / qwen3-max | **Qwen 2.5 72B** (or Llama 3.1 405B / Nemotron) | chat NIM, OpenAI-compatible |
| Shot list / critique | qwen-plus | **Qwen 2.5 72B** | same |
| VL keyframe QA | qwen-vl-plus | **Nemotron 3 Nano Omni** (vision) | multimodal NIM for QA scoring |
| Character ref image | qwen-image | **Qwen-Image** (or FLUX.2-dev) | on build.nvidia.com |
| Per-shot keyframe edit | qwen-image-edit | **Qwen-Image-Edit** (or FLUX.1-Kontext-dev) | subject consistency = character lock |
| Image→video | wan2.6-i2v | **LTX-2 Image-to-Video** | primary; Cosmos = fallback |
| Voiceover TTS | cosyvoice-v3 | **NVIDIA TTS NIM / Fugatto** *(verify)* — else local Piper/Coqui | see §8 open item |
| Music bed | local synth | keep local (music.py) or Fugatto | no change needed |

**Credit budgeting:** video dominates. Plan ~2–3 *full live* episodes max on the
free tier; do dev in `SHOWRUNNER_MOCK=1`, pre-render hero episodes once, store in B2.

---

## 3. Genblaze integration (this is 25% of the score)

Genblaze gives you, for free, the things judges reward:
- **Unified Pipeline API** across image/video/audio/chat with `chain=True` asset threading
- **One-line provider swap** (NVIDIA ↔ GMICloud ↔ OpenAI) — demo as a feature
- **SHA-256 provenance manifests** (provider, model, prompt, params, timestamps), embeddable into MP4/PNG, `verify()`-able
- **B2 storage sink** with `HIERARCHICAL` or `CONTENT_ADDRESSABLE` layouts
- **CLI**: `genblaze extract|verify|replay|index`

### Install
```bash
pip install genblaze genblaze-nvidia genblaze-s3
```

### Wiring (replace the per-stage custom clients)
```python
from genblaze_core import Pipeline, Modality, ObjectStorageSink, KeyStrategy
from genblaze_nvidia import NVIDIAImageProvider, NVIDIAVideoProvider
from genblaze_s3 import S3StorageBackend

storage = ObjectStorageSink(
    S3StorageBackend.for_backblaze("showrunner-assets"),
    key_strategy=KeyStrategy.CONTENT_ADDRESSABLE,   # dedup + provenance-friendly
)

# keyframe -> clip, chained, with manifest
run = (
    Pipeline("episode-shot", chain=True)
    .step(NVIDIAImageProvider(), model="qwen-image-edit",
          prompt=shot.keyframe_prompt, modality=Modality.IMAGE)
    .step(NVIDIAVideoProvider(), model="ltx-2-i2v",
          prompt=shot.motion_prompt, modality=Modality.VIDEO,
          duration=5, aspect_ratio="9:16")
    .run(sink=storage, timeout=600)
)
assert run.manifest.verify()
clip_url = run.run.steps[-1].assets[0].url
```

### Migration mapping (existing modules → Genblaze)
| Existing | Action |
|---|---|
| `clients/oss.py` | Replace with `S3StorageBackend.for_backblaze(...)` (B2 is S3-compatible) |
| `clients/wan.py` | Replace with `NVIDIAVideoProvider(model="ltx-2-i2v")` step |
| `clients/qwen_image.py` | Replace with `NVIDIAImageProvider(model="qwen-image[-edit]")` steps |
| `clients/qwen.py` (chat) | Point at NIM (OpenAI-compatible base URL + `NVIDIA_API_KEY`) or Genblaze chat provider |
| `clients/tts.py` | NVIDIA TTS NIM/Fugatto, else local — wrap output as a manifest asset |
| `agents/video.py`, `art_director.py`, `editor.py` | Call Genblaze pipelines; keep budget/critic/human-gate logic intact |
| `budget.py` | Re-point pricing to NIM credit accounting via Genblaze `register_pricing` |

Keep untouched: LangGraph orchestration, Writer/Director/Critic craft logic,
6-dimension critic gate, human approval gate, series/character-constancy.
Those are your "real-world utility" differentiators.

---

## 3A. Novel → Series ingestion pipeline (the core product)

The heart of the product: **book in → binge-able illustrated drama series out**,
with one cast that stays visually identical across every scene and every episode.
Extends the existing `src/showrunner/series/` modules (idea/novel → cast + episodes).

### Stages

**A. Ingest & normalize** — accept `.txt/.epub/.pdf/.docx`; extract clean text
(ebooklib / PyMuPDF / python-docx); detect chapters (heading regex); store raw +
normalized text in B2 as the *source asset* (provenance starts at the input).

**B. Structural parse & chunking (map-reduce over a large book)** — split into
scenes/chapters; where absent, sliding-window token chunks (~2–4k tokens, overlap).
- *Map:* per-chunk summary → events, characters present, setting, POV, key dialogue, emotional beat (Qwen 2.5 72B on NIM).
- *Reduce:* global outline + timeline + relationship graph from the chunk summaries.
- Build a retrieval index (embeddings → local FAISS, or keyword) so later stages pull the exact source passages for a scene → **fidelity, not hallucination**.
- Persist chunk index + summaries to B2.

**C. Cast extraction (full character bible — every character, not just the lead)** —
aggregate mentions across all chunks; coreference-merge aliases; dedup. Per character:
name/aliases, role, first appearance, relationships, aggregated physical description,
wardrobe/era, personality, motivation/goal/flaw/arc, and **speech style** (drives a
distinct TTS voice). Rank by narrative centrality → majors get full visual treatment,
minors simplified to control cost. Output: **Cast Bible** JSON in B2. Extends
`series/models.py::CharacterProfile`.

**D. Character reference bank — "every possible angle" (the consistency engine)** —
for each major character build a **multi-angle turnaround sheet**: front, 3/4 L,
3/4 R, profile, back + expression set (neutral/angry/sad/smiling) + full-body + close-up.
- Method on NIM: (1) canonical portrait from the aggregated description (Qwen-Image / FLUX.2); (2) image-edit (Qwen-Image-Edit / FLUX-Kontext) derives every other angle/expression *conditioned on the canonical face* → identity lock; (3) VL-QA each angle for identity match, retry < threshold.
- Store the locked ref bank per `character_id` in B2 (content-addressable). **Generated once, reused in every scene of every episode** — the mechanism `art_director.py` already uses for one protagonist, generalized to the whole cast.

**E. Episode segmentation (you assign the parts)** — planner proposes grouping
scenes/chapters into N episodes, each with its own arc + cliffhanger. **Manual
override**: you assign chapter/scene ranges to episodes (UI + API). Each episode =
ordered scenes with cast present, setting, beat.

**F. Detailed screenplay (per episode, RAG-grounded)** — retrieve the episode's
source passages (Stage B index) and generate a **proper screenplay**: scene headings
(INT/EXT · location · time), action lines, character cues, dialogue, parentheticals,
narration/VO. Decompose screenplay → scenes → **shots** (a *conversation* becomes an
establishing shot + alternating character close-ups + reactions). Gates: existing
craft critic (hook/escalation/cliffhanger) **+ new fidelity check** (does the scene
match its source passage?).

**G. Per-scene keyframe images (identity-consistent, multi-character)** — per shot:
prompt = setting + characters-present (each with locked refs) + blocking + camera +
mood. Generate via image-edit conditioned on the relevant character reference(s);
**multi-subject scenes** compose 2+ locked characters into one frame (multi-reference
edit / sequential compositing). VL-QA identity + composition; retry low scores.

**H. Keyframe → video clip** — each keyframe → LTX-2 i2v with a motion/camera prompt;
reuse character refs for drift control.

**I. Voiceover + per-character dialogue** — narrator VO **plus multi-voice dialogue**;
each character's `speech style` maps to a distinct TTS voice. Align to shots.

**J. Assembly** — stitch shots → scenes → episode MP4; mux dialogue + narration + music;
subtitles; **embed provenance manifest**; store in B2. Roll-up manifests: shot → scene
→ episode → series, plus the character-bank lineage (which ref locked which shot).

### Why this supercharges the sponsor-criteria scores
- **B2 data orchestration**: source text, chunk index, cast bible, ref banks, screenplays, keyframes, clips, audio, finals — all content-addressed with metadata; `genblaze index` → a searchable Parquet **story catalog** in B2. Literal "media/metadata management + asset library + provenance archive."
- **Use of Genblaze**: chained text→image→video pipelines per shot; provider-swap; manifests embedded in every MP4/PNG; lineage graph from character ref → final clip.
- **Real-world utility**: authors/studios turning IP into illustrated series is a genuine, monetizable workflow.

### Scope reality (critical — free credits)
A whole novel = hundreds–thousands of images + clips, far beyond the NIM free tier.
**Design for the full book; demo on a bounded slice:**
- Ingest a full (short) **public-domain** novel to prove parsing/cast/segmentation (no rights issues).
- Fully render **1 episode, ~2–3 characters, ~6–10 shots** live; pre-bake 1–2 more into B2.
- Everything else runs in `SHOWRUNNER_MOCK=1` for dev. Episode/scene selection is the cost throttle.

---

## 4. Provenance-first reframe (the winning narrative)

Rename/positioning: **"Provenance Studio"** (or similar) — an agentic short-drama
studio where *every* generated frame, clip, and voice line is content-addressed
and carries a verifiable manifest.

New headline features to build (small, high-scoring):
1. **Lineage per episode** — store `manifest.json` per shot + a rolled-up episode manifest in B2 (`runs/{series}/{episode}/manifest.json`).
2. **Provenance viewer** in the Studio SPA — for each asset show provider/model/prompt/params/timestamp/SHA-256 + a green "Verified" badge (`manifest.verify()`).
3. **Public verifier page** — judge uploads the episode MP4 → server runs `genblaze extract`/`verify` → shows embedded manifest. Cheap, live, memorable.
4. **Provider-swap toggle** — UI switch NVIDIA↔(GMI/other) proving Genblaze's swap; renders the "Use of Genblaze" story visually.
5. **B2 dataset index** — `genblaze index` → Parquet catalog of all runs stored in B2 (media search / asset library angle).

---

## 5. Target architecture

```
UPLOAD novel (.txt/.epub/.pdf/.docx)          [or Trend Scout / brief — kept]
        │
[A] Ingest & normalize ─────────────────────────────→ source text in B2
[B] Chunk + map-reduce summarize ─→ outline/timeline + retrieval index → B2
[C] Cast extraction ─────────────────→ Cast Bible (ALL characters) → B2
[D] Character reference bank (multi-angle turnarounds, identity-locked) → B2
[E] Episode segmentation  ── you assign chapter ranges (auto-suggested) ──
        │
   FastAPI (Render/Fly) + Studio SPA (segmentation editor · provenance viewer · verifier · swap toggle)
        │
   LangGraph orchestrator (craft critic + NEW fidelity gate) · HUMAN APPROVAL
        │
   ┌──────────────────── per episode ────────────────────┐
   │ [F] RAG screenplay → scenes → shots                   │
   │ [G] Keyframe/shot (locked refs, multi-subject) ─ NIM image ─ Genblaze ─ B2
   │ [H] Keyframe → clip (LTX-2 i2v)                ─ NIM video ─ Genblaze ─ B2
   │ [I] Multi-voice dialogue + narration (TTS)            │
   │ [J] Assemble episode MP4 (manifest embedded) → B2      │
   └──────────────────────────────────────────────────────┘
        ▼
   Series in B2:  source · chunks · cast · ref-banks · screenplays · shots · clips · finals
   + genblaze index → searchable Parquet story catalog  → served to judges
```

---

## 6. Hosting + demo strategy

**Host:** Render Web Service (paid Starter ~$7/mo, no cold sleep) or Fly.io.
Run `uvicorn showrunner.api.app:app`; existing background-thread generation stays.

**Reliability trick (do NOT live-render for judges):**
- Pre-render **2–3 hero episodes** once, store MP4 + manifests + keyframes in B2.
- Live URL always plays those instantly from B2.
- Judges can live-run only the **cheap storyboard path** (script + keyframes, pennies).
- Live **provenance verifier** works offline of credits — always impressive.

This guarantees a working URL regardless of NIM rate limits / credit exhaustion.

---

## 7. How each judging criterion is won

| Criterion | Evidence in the build |
|---|---|
| Real-world Utility | Turn a novel/idea into a multi-episode 9:16 drama series with constant cast — a real creator workflow; trend-scout grounding |
| Production Readiness | Budget cap, critic gate, human approval, resumable checkpoints, provenance/verification, hosted URL, tests (40 passing) |
| B2 Storage + Data Orchestration | Content-addressable asset layout, per-episode manifests, Parquet index, dedup, permanent asset URLs, media/metadata separation |
| Use of Genblaze | Chained multi-step pipelines, provider-swap toggle, embedded verifiable manifests, CLI verify/replay, SDK feedback via GitHub issues (optional bonus) |

---

## 8. Open verification items (do first — 1–2 hrs)

1. Confirm exact NIM model IDs live on build.nvidia.com: `qwen-image`, `qwen-image-edit`, `ltx-2-i2v`, a vision QA model, a **TTS** model. If Qwen-Image-Edit isn't exposed, use **FLUX.1-Kontext-dev** for keyframe edits.
2. Confirm Genblaze `genblaze-nvidia` registers LTX-2 / Qwen-Image; if not, register via `ModelSpec` + `register_pricing` (unknown models pass through).
3. Confirm a **free TTS** path (NVIDIA TTS NIM or Fugatto), ideally with **multiple voices** for per-character dialogue. Fallback: local **Piper**/**Coqui** (multi-voice) wrapped as a Genblaze manifest asset — zero credit cost.
4. Create B2 bucket + app key; confirm `S3StorageBackend.for_backblaze()` connects.
5. Measure credits/episode on one live render to size how many hero episodes to pre-bake.
6. **Multi-subject conditioning**: verify how many reference images the chosen image-edit NIM accepts per call (for 2+ characters in one frame); if only one, plan sequential compositing.
7. **Book parsing + retrieval**: pick parser libs (ebooklib / PyMuPDF / python-docx) and an embedding path for the index (NIM embeddings vs local FAISS).

---

## 9. Four-week timeline

**Week 1 — Foundations + ingestion spine**
- NVIDIA dev account + key; B2 bucket + key; do §8 verification.
- `pip install genblaze genblaze-nvidia genblaze-s3`; swap `clients/oss.py` → B2 sink; one image through Genblaze→B2 with a verified manifest.
- Ingestion A+B: upload → normalize → chunk → map-reduce summaries + retrieval index → B2 (extend `series/planner.py`).

**Week 2 — Cast bible + reference bank + segmentation**
- Stage C: full-cast extraction with coref merge → Cast Bible in B2.
- Stage D: multi-angle reference bank + VL-QA identity lock → B2 (generalize `art_director.py` to the whole cast).
- Stage E: episode segmentation with manual override (API + minimal UI).

**Week 3 — Screenplay → images → clips + provenance UI**
- Stage F: RAG screenplay → scenes → shots + fidelity gate; point chat clients (writer/director/critic) at NIM.
- Stages G/H: keyframes + LTX-2 clips via Genblaze pipelines (multi-subject); Stage I multi-voice TTS; Stage J assembly with embedded manifest.
- Provenance viewer + verifier page; provider-swap toggle; `genblaze index` → Parquet catalog.
- Render 1 full episode live; pre-bake 1–2 hero episodes → B2. Keep all budget/critic/human-gate logic.

**Week 4 — Polish + submit**
- Deploy to Render/Fly; smoke-test judge URL.
- Record <3-min demo (idea → series → storyboard → approve → episode → verify manifest → swap provider).
- Rewrite README around B2+Genblaze; text description; MIT license visible.
- Optional: file Genblaze SDK feedback issue (feedback-prize eligible).
- Submit before Aug 3, 5PM EDT (buffer 2–3 days).

---

## 10. Submission checklist

- [ ] Public repo, MIT license visible
- [ ] Uses Backblaze B2 (asset + manifest storage) — demonstrable
- [ ] Uses Genblaze SDK (pipelines + provenance) — demonstrable
- [ ] Live judge-accessible URL (pre-rendered gallery + cheap live path + verifier)
- [ ] <3-min demo video
- [ ] Text description of features + B2/Genblaze implementation
- [ ] README updated (remove Alibaba/Qwen-hackathon framing)
- [ ] (Bonus) Genblaze GitHub feedback issue filed

---

## 11. Risks & mitigations

| Risk | Mitigation |
|---|---|
| NIM free credits exhausted | Mock-mode dev; pre-render heroes; cheap live path only |
| LTX-2 quality weaker than Wan | Genblaze one-line swap to GMI/Veo if credits obtained; keep Cosmos fallback |
| TTS not free on NIM | Local Piper/Coqui wrapped as manifest asset |
| Long video jobs on host | Background thread (exists) + poll; heavies pre-baked |
| Genblaze API drift from README | Verify against repo Week 1; adapters are opt-in/extensible |
| Repo still reads "Qwen hackathon" | README rewrite is a Week-4 checklist item |
| Whole-novel cost explosion | Bounded slice (1 live episode); episode/scene selection throttles spend; mock-mode dev |
| Multi-character consistency in one frame | Multi-reference edit + sequential compositing + VL-QA/retry; fall back to singles/OTS shots |
| Large-book context limits | Map-reduce summaries + retrieval index — never feed the whole book to one call |
| Coreference/alias errors in cast | Dedicated merge pass + human edit of the Cast Bible in the UI |
| Source-text rights | Use public-domain novels for the demo |
