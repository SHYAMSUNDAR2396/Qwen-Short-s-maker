# AI Showrunner

Autonomous short-drama (*duanju*) generation pipeline built on **NVIDIA NIM** (chat, vision, image, video, TTS) and **Backblaze B2** (asset storage) — submit a brief, get a finished 9:16 vertical MP4. Model calls and object storage are routed through the [Genblaze](https://pypi.org/project/genblaze/) provider layer (`src/showrunner/clients/_genblaze.py`), which gives every stage retries, provenance manifests, and durable B2 URLs for free.

---

## What it does

Optionally start with **Trend Scout** — pick a genre, get the top 5 *actually trending* ideas from YouTube + web search. Each idea includes a **visual narrative** extracted by downloading the first 30 seconds of the real trending video and analysing 6 keyframes with a NIM vision-language model — so the Writer gets a full story arc description, not just a title. Trends are cached daily to preserve YouTube quota.

Then, given a brief (e.g. *"a revenge story set in modern Shanghai"*), the pipeline applies the **A-to-Z script-writing method**:

1. **Writes** a complete narration script using a 3-act structure, explicit craft rules (hook in shot 0, cliffhanger in final shot, show-don't-tell, visual motif), and a full character bible with motivation / goal / flaw / arc (NIM chat model)
2. **Storyboards** a 6–8 shot list with act-aware camera moves — visual motif placed in setup and echoed at the cliffhanger (NIM chat model)
3. **Locks character identity** — 5 candidate reference images, the VL model picks best, an image-edit model places the same face into every shot as a keyframe
4. **Scores** the script and keyframes with a 6-dimension critic gate — hook quality, escalation, cliffhanger strength, subtext, narrative, and visual consistency. A weak hook or flat ending forces a rewrite even if other scores pass. Unlimited cheap revisions (~$0.01/round) before any video spend
5. **Pauses for human review** — shows all keyframes with per-shot VL scores; waits for your approval
6. **Animates** every keyframe with an image-to-video NIM model: draft pass @480p, then native 1080p final pass (pay-for-success billing — failed jobs aren't charged)
7. **Synthesises voiceover** — NIM TTS per narration line (local Piper fallback if unavailable), aligned to clips
8. **Assembles** the final MP4 — ffmpeg stitch, burned/embedded subtitles, audio mix, background music

Every generated asset (image, video, audio) is uploaded to Backblaze B2 and stamped with a provenance manifest (`_genblaze.manifest_ok`) so runs are auditable end to end.

**Target cost per episode: ~$7–8 out of a $10 per-run cap.**

---

## Architecture

```
Trend Scout  (optional)
  YouTube Data API v3 + web search  →  top-5 trending ideas per genre
  yt-dlp downloads first 30s of each video
  ffmpeg extracts 6 keyframes
  NIM VL model describes narrative arc across frames  →  visual_narrative
  Daily JSON cache (24h TTL, burns quota once per day)
        │  user picks idea (or enters own)
        ▼
User Brief / Topic
        │
        ▼
FastAPI  (GET /trends  ·  POST /run  ·  GET /run/{id}  ·  GET /run/{id}/keyframes  ·  POST /run/{id}/approve)
        │
        ▼
LangGraph Orchestrator  ←  PostgresSaver checkpoint (resume after crash)
        │
        │  ╔══════════════ CHEAP ZONE (text + image space, pennies per round) ══════════════╗
        ├─►║  Writer        NIM chat draft → revision pass                                  ║
        │  ║    │           3-act structure · hook · cliffhanger · visual motif             ║
        │  ║    │           character motivation / goal / flaw / arc                        ║
        │  ║    │           CRAFT RULES: show-don't-tell · rising stakes · ≤14 words/line  ║
        │  ║    ▼                                                                           ║
        │  ║  Director      NIM chat model                                                  ║
        │  ║    │           Act-aware shot list: wide/medium in setup                       ║
        │  ║    │           Close-ups at Act III peak · motif in shot 0 and final shot      ║
        │  ║    ▼                                                                           ║
        │  ║  Art-Director  NIM image model (×5 refs) → NIM VL model picks best             ║
        │  ║    │           → image-edit model (per-shot keyframe) → VL QA each             ║
        │  ║    │           Retry any keyframe scoring < 7/10                               ║
        │  ║    ▼                                                                           ║
        │  ║  Critic Gate   NIM chat + VL models  ·  6-dimension scoring:                  ║
        │  ║    │             narrative · consistency · hook · escalation                   ║
        │  ║    │             cliffhanger · subtext                                         ║
        │  ║    │           HARD GATE: hook < 8 OR cliffhanger < 8 → fail regardless       ║
        │  ║    │           FAIL → revise (loop back to Writer, unlimited rounds ~$0.01/rd) ║
        │  ║    │           PASS → ── HUMAN INTERRUPT ─────────────────────────────────    ║
        │  ╚════╪══════════════════════════════════════════════════════════════════════════╝
        │       │  Human approves keyframes via CLI prompt or POST /run/{id}/approve
        │  ╔════╪══════════════════════════════════════════════════════════════════════════╗
        │  ║    ▼                                                                           ║
        │  ║  Video-gen     Draft: NIM image-to-video model @480p  all 8 clips             ║
        │  ║    │           VL drift check on draft clips                                   ║
        │  ║    │           Final: NIM image-to-video model @1080p  all 8 clips             ║
        │  ║    │           Genblaze run(max_retries) · pay-for-success · clips → B2        ║
        │  ║    ▼                                                                           ║
        │  ║  Voiceover     NIM TTS model (Piper fallback) · per narration line → B2        ║
        │  ║    ▼                                                                           ║
        │  ║  Editor        ffmpeg: normalize · concat · embed subtitles · mux TTS         ║
        │  ╚══════════════ EXPENSIVE ZONE (video + audio) ═══════════════════════════════╝
        │
        ▼
Final MP4 (9:16 · 1080p · 30–40s · burned subtitles) → Backblaze B2 → delivery

Infrastructure
  Model inference       →  NVIDIA NIM (build.nvidia.com), via genblaze-nvidia
  Assets                →  Backblaze B2, via genblaze-s3 (S3-compatible API)
  Provenance            →  genblaze manifests embedded per generated asset
  State + Checkpoints   →  Postgres (LangGraph PostgresSaver) or in-memory for dev
```

### Key design principles

| Principle | How it's implemented |
|---|---|
| **A-to-Z script craft** | 3-act structure, hook/cliffhanger discipline, show-don't-tell — baked into Writer prompts, enforced by Critic sub-scores |
| **Real audience signal** | Trend Scout fetches what's actually trending; a NIM VL model describes the video arc from real frames — not just titles |
| Identity locked in image space | Image-edit model keyframes before any video spend |
| Video is ~90% of cost | 6-dimension critic + human gate blocks video until quality passes |
| All finals at native 1080p | No upscaling needed |
| Same reference on every clip | Same character keyframe passed to every image-to-video call for consistency |
| Pay-for-success billing | Failed NIM video jobs are not charged; ledger increments on success only |
| Hard budget cap | `budget.py` halts before any video call that would exceed $10 |
| Resumable after crash | LangGraph PostgresSaver checkpointing; resume with same thread ID |
| Provenance everywhere | Every asset gets a `genblaze` manifest verifiable with `_genblaze.manifest_ok` |

---

## Project structure

```
<project-root>/                      ← run all commands from here (where pyproject.toml lives)
├── LICENSE                          MIT — required for hackathon submission
├── pyproject.toml                   Dependencies and build config
├── .env.example                     Copy to .env and fill in your keys
├── .venv/                           Virtual environment (create fresh if path changed)
│
├── src/showrunner/
│   ├── config.py                    Model IDs, pricing, budget cap, env flags
│   ├── state.py                     ShowState — typed LangGraph shared state
│   ├── budget.py                    Cost ledger + hard $10/run guardrail
│   ├── graph.py                     LangGraph DAG: nodes, critic loop, human interrupt
│   ├── cli.py                       CLI entry point with Trend Scout flow
│   │
│   ├── agents/
│   │   ├── trend_scout.py           Genre → top-5 trends (YouTube + Qwen search + VL frame analysis)
│   │   ├── writer.py                A-to-Z script: 3-act structure, craft rules, character arc
│   │   ├── director.py              Act-aware shot list with visual motif placement
│   │   ├── art_director.py          5 refs → VL pick → keyframes → VL QA
│   │   ├── critic.py                6-dimension scoring gate with hard hook/cliffhanger rules
│   │   ├── video.py                 Draft @480p + final @1080p
│   │   ├── voiceover.py             NIM TTS per line
│   │   └── editor.py                ffmpeg stitch + subtitle + audio mux
│   │
│   ├── clients/
│   │   ├── qwen.py                  Chat (draft/final tiers) + vl_check + vl_multi (multi-image), via NIM
│   │   ├── qwen_image.py            NIM image model (ref gen) + image-edit model (keyframes)
│   │   ├── wan.py                   NIM image-to-video, via Genblaze `run(max_retries)`
│   │   ├── tts.py                   NIM TTS client (local Piper fallback)
│   │   ├── oss.py                   Backblaze B2 upload/download (S3-compatible, via genblaze-s3)
│   │   ├── _genblaze.py             Shared Genblaze plumbing: NIM providers, B2 sink, manifest verify
│   │   └── _mockmedia.py            ffmpeg/Pillow stubs for zero-spend local runs
│   │
│   ├── assembly/
│   │   ├── compose.py               ffmpeg: normalize, concat, audio mix, extract_frame
│   │   ├── subtitles.py             SRT builder from shot narration + timings
│   │   └── music.py                 Background music mix (genre track or synth bed)
│   │
│   ├── series/                      Drama Studio: novel/idea → multi-episode series
│   │   ├── models.py                 Series · EpisodePlan · CharacterProfile · SeriesStore
│   │   ├── planner.py                novel/idea → cast + N episode briefs + cliffhangers
│   │   └── orchestrator.py           bridges a Series episode to the existing pipeline
│   │
│   └── api/
│       ├── app.py                   FastAPI: /run, /api/series/*, /api/media, /trends
│       └── static/                  Drama Studio SPA (vanilla HTML/CSS/JS, no build step)
│
├── scripts/
│   └── dev_slice.py                 Phase 1 smoke test — 3-shot end-to-end run
│
├── docs/
│   └── STITCH_UI_REQUIREMENTS.md    Studio UI/UX spec (design system + per-screen prompts)
│
└── tests/
    ├── test_budget_guard.py         Budget cap halt before video spend
    ├── test_critic_gate.py          Critic pass/fail/max-revisions logic
    ├── test_slice.py                Mock end-to-end pipeline: brief → ShowState → MP4
    ├── test_trend_scout.py          Genre listing, mock fetch, cache, visual_narrative
    ├── test_writer_craft.py         Craft fields: central_conflict, hook, motif, sub-scores
    ├── test_wan_retry.py            Wan retry classification (transient vs permanent)
    └── test_series.py               Planner, SeriesStore, character constancy, music mix
```

---

## Quick start

### Requirements

- Python ≥ 3.11
- ffmpeg (`brew install ffmpeg` on macOS)
- yt-dlp — installed automatically via `pip install -e` (for Trend Scout video frame analysis, LIVE mode only)
- An [NVIDIA NIM](https://build.nvidia.com/) API key (chat, VL, image, video, TTS models) for LIVE mode
- A [Backblaze B2](https://www.backblaze.com/cloud-storage) bucket + application key for LIVE mode asset storage
- None of the above are required for mock mode (`SHOWRUNNER_MOCK=1`, the default) — the pipeline runs fully offline with zero spend

### 1. Clone and install

The project root is the cloned directory itself — **do not `cd` into a subdirectory**.

```bash
git clone <your-repo-url>
cd <repo-folder>                   # e.g. cd "Qwen Short's maker"

# Create a fresh venv (never reuse one from a different path — venvs store absolute paths)
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -e ".[api,dev]"
pip install pillow                  # for mock keyframe generation
```

> **If you moved or renamed the project folder**, the existing `.venv` will be broken (venvs embed absolute paths). Delete it and recreate:
> ```bash
> rm -rf .venv
> python3 -m venv .venv
> source .venv/bin/activate
> pip install -e ".[api,dev]" && pip install pillow
> ```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```dotenv
NVIDIA_API_KEY=nvapi-your-key-here
SHOWRUNNER_MOCK=1          # set to 0 for live API calls
EPISODE_BUDGET_USD=10      # hard cap per run in USD
```

For Trend Scout with video frame analysis (LIVE mode):

```dotenv
YOUTUBE_API_KEY=your-youtube-data-api-v3-key
TREND_CACHE_TTL_HOURS=24   # cache duration before re-fetching
VIDEO_ANALYSIS_FRAMES=6    # frames to extract per trending video
VIDEO_ANALYSIS_DURATION_S=30  # seconds to download from start of video
```

For cloud asset storage via Backblaze B2 (LIVE mode):

```dotenv
B2_BUCKET=your-bucket-name
B2_REGION=us-west-004
B2_KEY_ID=your-key-id
B2_APP_KEY=your-application-key
```

---

## Running the pipeline

There are **four ways to run this project**, from a 15-second smoke test to a full multi-episode web Studio. All are mock-runnable with zero spend (`SHOWRUNNER_MOCK=1`, the default).

| # | Pipeline | Command | Produces | Use it to… |
|---|---|---|---|---|
| A | Dev slice | `python scripts/dev_slice.py` | `out/episode.mp4` (3 shots, ~15s) | Sanity-check the whole stack (image → video → TTS → ffmpeg) in seconds |
| B | Full episode (CLI) | `python -m showrunner.cli` | `out/<dir>/episode.mp4` (8 shots, 30–40s) | Generate one polished episode from a brief or Trend Scout pick, with human keyframe review |
| C | Full episode (API) | `uvicorn showrunner.api.app:app` + `curl` | Same as B, via HTTP | Drive the pipeline from scripts/other services |
| D | Drama Studio (web UI) | `uvicorn showrunner.api.app:app` → open browser | Multi-episode series, constant cast, music-scored MP4s | Plan a novel/idea into a series and produce episodes visually |

Each is detailed below.

### Option A — Smoke test (3-shot slice, fastest)

Runs a hardcoded 3-shot revenge drama end-to-end. No API keys needed in mock mode.

```bash
# Mock mode — zero spend, produces a real playable MP4
SHOWRUNNER_MOCK=1 python scripts/dev_slice.py

# Live mode — real API calls (~$2.66 projected for 3 clips)
SHOWRUNNER_MOCK=0 python scripts/dev_slice.py
```

Output: `out/episode.mp4` (9:16 MP4, ~15s, embedded subtitles)

---

### Option B — Full pipeline via CLI

**With Trend Scout** (omit `--brief` to pick from trending ideas):

```bash
SHOWRUNNER_MOCK=1 python -m showrunner.cli --out out/my_episode
```

```
==============================================================
  AI SHOWRUNNER — Trend Scout
==============================================================
Select a genre:

   1. Romance / CEO Drama
   2. Revenge Thriller
   3. Historical / Fantasy
   ...
  11. AI Generated Shorts
  12. All genres (AI-generated shorts focus)

Enter number [1-12]: 2

  [trend] Fetching trends for 'Revenge Thriller'...
  [trend] Analyzing frames for: She Came Back for Revenge...
  [trend] Analyzing frames for: The Heir's Secret Betrayal...

Top 5 trending ideas for 'Revenge Thriller':

  1. [youtube]     She Came Back for Revenge   2,400,000 views
     A poised woman in red enters a boardroom. Her expression
     shifts from calm to fury. Final frame: she leaves — red
     envelope in hand — outcome unresolved.

  2. [youtube]     The Heir's Secret Betrayal  1,800,000 views
     ...
  6. Enter my own idea

Pick an idea [1-6]: 1
```

The selected idea's **visual arc** (from the real video frames) becomes part of the brief. The Writer uses it as inspiration — genre, emotional arc, visual aesthetic — while generating an original story.

**With an explicit brief** (skips Trend Scout entirely):

```bash
# Mock mode — no spend, auto-approves human gate
SHOWRUNNER_MOCK=1 python -m showrunner.cli \
  --brief "a betrayal story set in modern Shanghai" \
  --auto-approve \
  --out out/my_episode

# Live mode — pauses for keyframe review before video spend
SHOWRUNNER_MOCK=0 python -m showrunner.cli \
  --brief "a revenge story" \
  --out out/my_episode
```

**Human review prompt** (live mode only):

```
============================================================
  HUMAN REVIEW — 8 keyframes
  Genre:   Revenge Drama
  Logline: A woman returns from exile to reclaim her company.
============================================================
  Shot 00 [wide    ] Lin Wan enters the hall — red envelope in hand
    narration : 'Her hands don't shake. They never do.'
    keyframe  : out/keyframes/shot_00.png
    VL score  : ████████░░ 8.7/10

  Shot 01 [medium  ] scans the room without blinking
    narration : 'Three years waiting for this moment.'
    keyframe  : out/keyframes/shot_01.png
    VL score  : █████████░ 9.0/10
  ...
============================================================
Approve keyframes and proceed to video generation? [y/N]
```

Type `y` to proceed to video generation (~$6), or `N` to abort.

CLI flags:

| Flag | Default | Description |
|---|---|---|
| `--brief` | *(empty)* | Episode topic/brief. **If omitted, launches Trend Scout.** |
| `--out` | `out` | Output directory |
| `--thread` | `default` | Run/thread ID (for resuming checkpointed runs) |
| `--auto-approve` | off | Skip human keyframe review gate |
| `--dump-state` | off | Print full ShowState JSON at end |

---

### Option C — FastAPI server

```bash
pip install ".[api]"
uvicorn showrunner.api.app:app --reload --port 8000
```

Endpoints:

```
GET /trends/genres
  Returns: list of available genres

GET /trends/{genre}?refresh=false
  Returns: top-5 trending ideas for a genre (cached daily),
           each with title, description, visual_narrative, and a ready `brief` field

GET /trends
  Returns: top-5 trends for AI-generated shorts (shortcut)

POST /run
  Body: {"brief": "..."}   ← use a trend's `brief` field directly
  Returns: {"run_id": "abc12345", "status": "awaiting_approval"}

GET /run/{run_id}
  Returns: full ShowState JSON (current pipeline state)

GET /run/{run_id}/keyframes
  Returns: list of keyframes with shot details and VL scores

POST /run/{run_id}/approve
  Body: {"approved": true}
  Resumes the pipeline; returns final state with final_video path
```

Example with curl:

```bash
# Pick a trend, use its brief directly
BRIEF=$(curl -s "http://localhost:8000/trends/Revenge%20Thriller" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['ideas'][0]['brief'])")

# Start a run
RUN_ID=$(curl -s -X POST http://localhost:8000/run \
  -H "Content-Type: application/json" \
  -d "{\"brief\":\"$BRIEF\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['run_id'])")

# Review keyframes
curl -s http://localhost:8000/run/$RUN_ID/keyframes | python3 -m json.tool

# Approve and generate video
curl -s -X POST http://localhost:8000/run/$RUN_ID/approve \
  -H "Content-Type: application/json" \
  -d '{"approved": true}'
```

---

### Option D — Drama Studio (web UI)

A TopView-style browser Studio built on the same FastAPI app: paste a novel
excerpt or a one-line idea, plan a **multi-episode series with a constant
cast**, then generate each episode through the approval-gated pipeline.

```bash
pip install ".[api]"
uvicorn showrunner.api.app:app --reload --port 8000
```

Open `http://localhost:8000` in a browser.

**Flow:** Dashboard → *New Series* (idea or pasted novel + episode count) →
series is planned (cast + N episode briefs with cliffhangers) → open an
episode → *Generate Storyboard* (script + 8 keyframes, no video spend) →
review → *Approve & Generate Video* → player with download + spend breakdown
→ *Generate Next Episode* (reuses the same locked character reference).

**Character constancy across episodes** — the mechanism, not a special case:
`art_director.py` already skips reference-image generation when
`character.ref_image` is set, and `writer.py` preserves a seeded character
instead of inventing a new one. The Series orchestrator (`series/orchestrator.py`)
exploits this: episode 1 seeds an unlocked character, locks a reference during
generation, and copies that reference back onto the series' protagonist —
so every subsequent episode is seeded with the same face/outfit for free.

**New endpoints** (`src/showrunner/api/app.py`):

```
POST /api/series                                {source, source_kind, n_episodes}
GET  /api/series                                 list all series
GET  /api/series/{sid}                           series detail (cast + episodes)
POST /api/series/{sid}/episodes/{eid}/generate    run to the keyframe gate (async)
POST /api/series/{sid}/episodes/{eid}/approve     resume to final MP4 (async)
GET  /api/media?path=...                          serve a file under out/
GET  /api/config                                  {"mock": true|false}
```

Generation runs in a background thread (Wan polling is slow); the UI polls
`GET /api/series/{sid}` until an episode's status leaves `generating`.

**New modules:**

```
src/showrunner/series/
├── models.py          Series · EpisodePlan · CharacterProfile · SeriesStore (JSON)
├── planner.py          novel/idea → cast + N episode briefs + cliffhangers (qwen-plus)
└── orchestrator.py     bridges a Series episode to the existing LangGraph pipeline

src/showrunner/assembly/music.py   background music, ducked under the voiceover
                                     (genre-matched track from MUSIC_DIR, or a
                                     synthesized ambient bed — no assets required)

src/showrunner/api/static/         the Studio SPA (vanilla HTML/CSS/JS, no build step)
```

Series state persists as flat JSON at `out/series/{id}/series.json` — no
database required for the demo. See `docs/STITCH_UI_REQUIREMENTS.md` for the
full UI/UX spec (design system + per-screen prompts) if regenerating the UI.

**Driving the series pipeline from the command line** (no browser needed —
useful for scripting or CI):

```bash
# 1. Plan a series (cast + N episode briefs + cliffhangers)
SID=$(curl -s -X POST http://localhost:8000/api/series \
  -H "Content-Type: application/json" \
  -d '{"source": "A disowned heir returns to reclaim the family empire that erased her.", "source_kind": "idea", "n_episodes": 3}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

# 2. Get the first episode's id
EID=$(curl -s http://localhost:8000/api/series/$SID \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['episodes'][0]['id'])")

# 3. Generate the storyboard (script + 8 keyframes, no video spend yet)
curl -s -X POST http://localhost:8000/api/series/$SID/episodes/$EID/generate

# 4. Poll until keyframes are ready
watch -n2 "curl -s http://localhost:8000/api/series/$SID | python3 -c \
  \"import sys,json; e=json.load(sys.stdin)['episodes'][0]; print(e['status'])\""

# 5. Approve → generates video, voiceover, and stitches the final MP4
curl -s -X POST http://localhost:8000/api/series/$SID/episodes/$EID/approve \
  -H "Content-Type: application/json" -d '{"approved": true}'

# 6. Poll again until status is "done", then download
curl -s http://localhost:8000/api/series/$SID \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['episodes'][0]['final_video'])"
```

The protagonist's locked reference image (set after episode 1's Art-Director
run) is automatically reused for every subsequent episode in the series — no
extra steps needed for character consistency.

---

## Trend Scout — how it works

### Signal sources

**YouTube Data API v3** — actual view counts per genre:
- Broad genres (Comedy, Music, Historical): `/videos?chart=mostPopular&videoCategoryId=...`
- Niche genres (Revenge Thriller, CEO Romance, AI Shorts): `/search?order=viewCount&q=...` with keyword filters

**Web search** — AI-shorts-specific topics YouTube taxonomy misses:
- NIM chat model with search enabled; searches "trending AI shorts {genre}" in real time

### Video frame analysis (LIVE mode)

For each YouTube result, the system:
1. Downloads the first 30 seconds at the lowest available resolution (yt-dlp)
2. Extracts 6 evenly-spaced frames (ffmpeg at 1 frame / 5 seconds)
3. Passes all 6 frames as a sequence to the NIM VL model (`vl_multi()`)
4. Asks for: main character appearance, emotional arc, central conflict, turning point, cliffhanger status

The result is stored as `visual_narrative` on each `TrendingIdea` and included in the brief sent to the Writer. **Cost: ~$0.06/video × 5 videos = ~$0.30/genre**, covered by the daily cache.

If any step fails (video unavailable, download error, VL failure), it degrades gracefully to title-only.

### Caching

Results are saved to `out/.trend_cache/{genre}.json`. On the next call within the TTL window (default 24h), the cache is served directly — no YouTube API calls, no downloads, no VL spend.

---

## Script-writing craft (A-to-Z method)

The Writer applies a 7-rule craft system derived from professional screenwriting methodology, enforced at the prompt level and verified by the Critic:

### CRAFT RULES (always enforced)

| Rule | What it means | How it's checked |
|---|---|---|
| **3-act structure** | Shots 0–1 = Setup, 2–5 = Confrontation, 6–7 = Resolution | Director assigns shot types per act |
| **Hook first** | Shot 0 grabs in under 3 seconds | `hook_score` in Critic gate |
| **Cliffhanger last** | Final shot MUST leave central conflict unresolved | `cliffhanger_score` in Critic gate (hard gate) |
| **Show don't tell** | Emotion implied through imagery/action, never stated directly | `subtext_score` in Critic gate |
| **Rising stakes** | Every shot raises pressure or reveals new information | `escalation_score` in Critic gate |
| **Visual motif** | One recurring image/symbol seeded in setup, echoed at cliffhanger | Director places it in shot 0 and final shot |
| **Economy** | Each narration line ≤ 14 words, present tense, one emotional turn | Enforced via Writer prompt instruction |

### Character bible

The Writer produces a full character model — not just appearance:

| Field | Purpose |
|---|---|
| `name` + `description` | Visual reference for Art-Director |
| `motivation` | Deep internal driver behind all actions |
| `goal` | Specific objective in this episode |
| `flaw` | Wound or weakness that creates the central conflict |
| `arc` | Start-state → end-state (even if unresolved at the cliffhanger) |
| `voice_style` | TTS voice guidance for the NIM TTS model |

### Critic scoring (6 dimensions)

| Dimension | What it measures | Hard gate? |
|---|---|---|
| `narrative_score` | Overall story quality and emotional impact | No |
| `consistency_score` | NIM VL model identity match across keyframes | No |
| `hook_score` | Does shot 0 grab in under 3 seconds? | **Yes** — fail if < 8 |
| `escalation_score` | Do stakes rise across confrontation shots? | No |
| `cliffhanger_score` | Is the final shot genuinely unresolved? | **Yes** — fail if < 8 |
| `subtext_score` | Show-don't-tell quality of narration | No |

A revision note from the Critic names the specific failing dimension so the Writer knows exactly what to fix.

---

## Running tests

```bash
SHOWRUNNER_MOCK=1 pytest tests/ -v
```

Covers budget guard, critic gate, the mock end-to-end slice, Trend Scout,
writer craft rules, video retry classification, series planning, and
(`tests/test_end_to_end_mock.py`) a full mock keyframe → clip → verified
Genblaze manifest run plus an import guard that fails the suite if
`dashscope`/`oss2` ever creep back into the hot-path clients.

---

## Models used

| Stage | NIM model | Cost |
|---|---|---|
| Script drafts + shot list + critique | `qwen-2.5-72b-instruct` | free tier on NIM |
| Hardest reasoning pass (reserved) | `llama-3.1-405b-instruct` | free tier on NIM |
| Keyframe / clip VL QA | `nemotron-nano-omni-vision` | free tier on NIM |
| Character ref + keyframe generation | `qwen-image` (fallback: `flux.1-kontext-dev`) | $0.02/image |
| Draft + final video (480p / 1080p) | `ltx-2-i2v` | $0.08/s (720p) · $0.12/s (1080p), pay-for-success |
| Voiceover | `fugatto` (local Piper fallback) | see NIM pricing |

> Model slugs and prices are set in `src/showrunner/config.py::PRICES` and must be
> confirmed against the live [NVIDIA NIM catalog](https://build.nvidia.com/) —
> exact model availability changes over time.

---

## Cost breakdown (per demo episode)

| Step | What runs | Projected cost |
|---|---|---|
| Trend Scout frames (cached daily) | yt-dlp + NIM VL model × 5 videos × 6 frames | ~$0.30 |
| Script (all revision rounds) | NIM chat drafts + final pass | free tier |
| Character refs (5 candidates) | NIM image model × 5 | ~$0.10 |
| VL ref selection | NIM VL model × 5 | free tier |
| Keyframes (8 shots) | NIM image-edit model × 8 | ~$0.16 |
| VL keyframe QA | NIM VL model × 8 | free tier |
| Critic scoring (per round) | NIM chat + VL models | free tier |
| Draft clips (480p) | `ltx-2-i2v` × 8 × 5s | ~$3.20 |
| VL draft clip review | NIM VL model × 8 | free tier |
| Final clips (1080p) | `ltx-2-i2v` × 8 × 5s | ~$4.80 |
| Voiceover (8 lines) | NIM TTS model | small |
| Assembly | ffmpeg (local) | $0.00 |
| **TOTAL** | | **~$8, under the $10 cap** |

Trend Scout frame analysis is cached daily so it's only paid once per genre, not per run.
Actual cost depends on live NIM pricing at call time — confirm against `PRICES` in
`src/showrunner/config.py` and the [NIM catalog](https://build.nvidia.com/) before budgeting.

---

## Configuration reference

| Variable | Default | Description |
|---|---|---|
| `NVIDIA_API_KEY` | — | NVIDIA NIM API key (chat, VL, image, video, TTS) |
| `B2_BUCKET` | — | Backblaze B2 bucket name for assets |
| `B2_REGION` | `us-west-004` | Backblaze B2 region |
| `B2_KEY_ID` | — | Backblaze B2 application key ID |
| `B2_APP_KEY` | — | Backblaze B2 application key |
| `SHOWRUNNER_MOCK` | `1` | `1` = mock mode (no spend), `0` = live |
| `EPISODE_BUDGET_USD` | `10` | Hard cap per run in USD |
| `MAX_CLIPS` | `8` | Number of shots per episode (6–8) |
| `CRITIC_SCORE_THRESHOLD` | `8.0` | Minimum score on each dimension to proceed to video |
| `MAX_REVISIONS` | `10` | Max critic revision rounds (`0` = unlimited) |
| `YOUTUBE_API_KEY` | — | YouTube Data API v3 key (for Trend Scout LIVE mode) |
| `TREND_CACHE_TTL_HOURS` | `24` | How long to cache trend results before re-fetching |
| `VIDEO_ANALYSIS_FRAMES` | `6` | Frames to extract per trending video for VL analysis |
| `VIDEO_ANALYSIS_DURATION_S` | `30` | Seconds to download from the start of each trending video |
| `WAN_MAX_RETRIES` | `3` | Video job retry attempts on transient server errors |
| `WAN_RETRY_BACKOFF_S` | `10` | Backoff seconds between video job retries |
| `DATABASE_URL` | — | PostgreSQL DSN for LangGraph checkpointing |

`DASHSCOPE_API_KEY` / `DASHSCOPE_BASE_URL` / `DASHSCOPE_REST_BASE` still exist as
optional env vars — they are only read by `agents/trend_scout.py`'s web-search
fallback and are unrelated to the NIM/B2 generation pipeline.

---

## Troubleshooting

### Code changes don't seem to take effect (any pipeline)

`pip install -e` occasionally installs a **static copy** of the package into
`.venv/lib/.../site-packages/showrunner/` instead of an editable link to
`src/showrunner/` — every pipeline above then silently runs stale code with
no error. Check which one is active:

```bash
python -c "import showrunner; print(showrunner.__file__)"
# Should print .../src/showrunner/__init__.py — if it prints a path under
# .venv/lib/.../site-packages/showrunner instead, the install is stale.
```

Fix by forcing a true editable reinstall:

```bash
pip uninstall showrunner -y
pip install -e ".[api,dev]"
python -c "import showrunner; print(showrunner.__file__)"   # confirm src/ path
```

### `ModuleNotFoundError: No module named 'showrunner'`

You're running the system `python`/`python3` instead of the venv's. Either
`source .venv/bin/activate` first, or call `.venv/bin/python -m showrunner.cli`
explicitly.

### `python -m showrunner.cli` exits instantly with no output

Confirms `cli.py` has `if __name__ == "__main__": main()` at the bottom
(present in this repo) — without it, `-m` loads the module but never calls
`main()`.

---

## Resuming a crashed run

The pipeline uses LangGraph's `PostgresSaver` for durable checkpointing. Every node completion is persisted. To resume:

```bash
# Same --thread ID as the original run resumes from the last checkpoint
python -m showrunner.cli \
  --brief "a revenge story" \
  --thread my-run-001 \
  --out out/my_episode
```

In development, `MemorySaver` is used (in-process only). Switch to `PostgresSaver` for production by setting `DATABASE_URL` in `.env`.

---

## Submission checklist

- [x] Public repo with MIT `LICENSE` visible in About section
- [ ] Architecture diagram (`infra/diagram.md`)
- [ ] Recorded proof of a live run against NVIDIA NIM + Backblaze B2
- [ ] ~3-minute demo video
- [ ] README + text description (this file)

---

## License

MIT — see [LICENSE](LICENSE).
