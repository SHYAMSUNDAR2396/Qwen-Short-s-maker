# AI Showrunner

Autonomous short-drama (*duanju*) generation pipeline built on **Qwen Cloud** — submit a brief, get a finished 9:16 vertical MP4. Developed for the **Qwen Cloud Hackathon Track 2 ("AI Showrunner")**.

---

## What it does

Optionally start with **Trend Scout** — pick a genre, get the top 5 *actually trending* ideas from YouTube + Qwen web search. Each idea includes a **visual narrative** extracted by downloading the first 30 seconds of the real trending video and analysing 6 keyframes with Qwen-VL-Max — so the Writer gets a full story arc description, not just a title. Trends are cached daily to preserve YouTube quota.

Then, given a brief (e.g. *"a revenge story set in modern Shanghai"*), the pipeline applies the **A-to-Z script-writing method**:

1. **Writes** a complete narration script using a 3-act structure, explicit craft rules (hook in shot 0, cliffhanger in final shot, show-don't-tell, visual motif), and a full character bible with motivation / goal / flaw / arc (Qwen-Max)
2. **Storyboards** a 6–8 shot list with act-aware camera moves — visual motif placed in setup and echoed at the cliffhanger (Qwen-Plus)
3. **Locks character identity** — 5 candidate reference images, Qwen-VL picks best, Qwen-Image-Edit places the same face into every shot as a keyframe
4. **Scores** the script and keyframes with a 6-dimension critic gate — hook quality, escalation, cliffhanger strength, subtext, narrative, and visual consistency. A weak hook or flat ending forces a rewrite even if other scores pass. Unlimited cheap revisions (~$0.01/round) before any video spend
5. **Pauses for human review** — shows all keyframes with per-shot VL scores; waits for your approval
6. **Animates** every keyframe with Wan image-to-video: draft pass @480p (~$0.60), then native 1080p final pass with R2V reference conditioning (~$6.00)
7. **Synthesises voiceover** — CosyVoice TTS per narration line, aligned to clips
8. **Assembles** the final MP4 — ffmpeg stitch, burned/embedded subtitles, audio mix

**Target cost per episode: ~$7–8 out of a $10 per-run cap.**

---

## Architecture

```
Trend Scout  (optional)
  YouTube Data API v3 + Qwen web search  →  top-5 trending ideas per genre
  yt-dlp downloads first 30s of each video
  ffmpeg extracts 6 keyframes
  Qwen-VL-Max describes narrative arc across frames  →  visual_narrative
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
        ├─►║  Writer        qwen-flash draft → qwen3-max revision                          ║
        │  ║    │           3-act structure · hook · cliffhanger · visual motif             ║
        │  ║    │           character motivation / goal / flaw / arc                        ║
        │  ║    │           CRAFT RULES: show-don't-tell · rising stakes · ≤14 words/line  ║
        │  ║    ▼                                                                           ║
        │  ║  Director      qwen-plus                                                       ║
        │  ║    │           Act-aware shot list: wide/medium in setup                       ║
        │  ║    │           Close-ups at Act III peak · motif in shot 0 and final shot      ║
        │  ║    ▼                                                                           ║
        │  ║  Art-Director  Qwen-Image (×5 refs) → Qwen-VL pick best                       ║
        │  ║    │           → Qwen-Image-Edit (per-shot keyframe) → Qwen-VL QA each        ║
        │  ║    │           Retry any keyframe scoring < 7/10                               ║
        │  ║    ▼                                                                           ║
        │  ║  Critic Gate   qwen-plus + Qwen-VL  ·  6-dimension scoring:                  ║
        │  ║    │             narrative · consistency · hook · escalation                   ║
        │  ║    │             cliffhanger · subtext                                         ║
        │  ║    │           HARD GATE: hook < 8 OR cliffhanger < 8 → fail regardless       ║
        │  ║    │           FAIL → revise (loop back to Writer, unlimited rounds ~$0.01/rd) ║
        │  ║    │           PASS → ── HUMAN INTERRUPT ─────────────────────────────────    ║
        │  ╚════╪══════════════════════════════════════════════════════════════════════════╝
        │       │  Human approves keyframes via CLI prompt or POST /run/{id}/approve
        │  ╔════╪══════════════════════════════════════════════════════════════════════════╗
        │  ║    ▼                                                                           ║
        │  ║  Video-gen     Draft: wan2.2-i2v-flash @480p  all 8 clips  ~$0.60            ║
        │  ║    │           Qwen-VL drift check on draft clips                              ║
        │  ║    │           Final: wan2.6-i2v @1080p + R2V ref  all 8 clips  ~$6.00       ║
        │  ║    │           Async FC create-task → poll · pay-for-success · clips → OSS    ║
        │  ║    ▼                                                                           ║
        │  ║  Voiceover     cosyvoice-v3-flash · per narration line → OSS                  ║
        │  ║    ▼                                                                           ║
        │  ║  Editor        ffmpeg: normalize · concat · embed subtitles · mux TTS         ║
        │  ╚══════════════ EXPENSIVE ZONE (video + audio) ═══════════════════════════════╝
        │
        ▼
Final MP4 (9:16 · 1080p · 30–40s · burned subtitles) → OSS → delivery

Infrastructure (Alibaba Cloud)
  State + Checkpoints  →  RDS / Tablestore
  Job Queue            →  SMQ / EventBridge
  Assets               →  OSS
  Observability        →  CloudMonitor / SLS
```

### Key design principles

| Principle | How it's implemented |
|---|---|
| **A-to-Z script craft** | 3-act structure, hook/cliffhanger discipline, show-don't-tell — baked into Writer prompts, enforced by Critic sub-scores |
| **Real audience signal** | Trend Scout fetches what's actually trending; Qwen-VL-Max describes the video arc from real frames — not just titles |
| Identity locked in image space | Qwen-Image-Edit keyframes before any video spend |
| Video is ~90% of cost | 6-dimension critic + human gate blocks video until quality passes |
| All finals at native 1080p | 6–8 clips × $0.15/s = ~$6 flat; no upscaling needed |
| R2V conditioning on every clip | Same character reference passed to every `wan2.6-i2v` call |
| Pay-for-success billing | Failed Wan jobs are not charged; ledger increments on success only |
| Hard budget cap | `budget.py` halts before any video call that would exceed $10 |
| Resumable after crash | LangGraph PostgresSaver checkpointing; resume with same thread ID |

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
│   │   ├── video.py                 Draft @480p + final @1080p + R2V
│   │   ├── voiceover.py             CosyVoice TTS per line
│   │   └── editor.py                ffmpeg stitch + subtitle + audio mux
│   │
│   ├── clients/
│   │   ├── qwen.py                  Chat (Flash/Plus/Max) + vl_check + vl_multi (multi-image)
│   │   ├── qwen_image.py            Qwen-Image (ref gen) + Qwen-Image-Edit (keyframes)
│   │   ├── wan.py                   Wan i2v async create-task → poll
│   │   ├── tts.py                   CosyVoice REST client
│   │   ├── oss.py                   Alibaba Cloud OSS upload/download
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
- A Qwen Cloud / Model Studio API key ([DashScope](https://dashscope-intl.aliyuncs.com/compatible-mode/v1))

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
DASHSCOPE_API_KEY=sk-your-key-here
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

For cloud asset storage via OSS:

```dotenv
OSS_ENDPOINT=oss-ap-southeast-1.aliyuncs.com
OSS_BUCKET=your-bucket-name
OSS_ACCESS_KEY_ID=your-access-key-id
OSS_ACCESS_KEY_SECRET=your-access-key-secret
```

---

## Running the pipeline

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

---

## Trend Scout — how it works

### Signal sources

**YouTube Data API v3** — actual view counts per genre:
- Broad genres (Comedy, Music, Historical): `/videos?chart=mostPopular&videoCategoryId=...`
- Niche genres (Revenge Thriller, CEO Romance, AI Shorts): `/search?order=viewCount&q=...` with keyword filters

**Qwen web search** — AI-shorts-specific topics YouTube taxonomy misses:
- `qwen-plus` with `enable_search=True`; searches "trending AI shorts {genre}" in real time

### Video frame analysis (LIVE mode)

For each YouTube result, the system:
1. Downloads the first 30 seconds at the lowest available resolution (yt-dlp)
2. Extracts 6 evenly-spaced frames (ffmpeg at 1 frame / 5 seconds)
3. Passes all 6 frames as a sequence to `qwen-vl-max` (`vl_multi()`)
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
| `voice_style` | TTS voice guidance for CosyVoice |

### Critic scoring (6 dimensions)

| Dimension | What it measures | Hard gate? |
|---|---|---|
| `narrative_score` | Overall story quality and emotional impact | No |
| `consistency_score` | Qwen-VL identity match across keyframes | No |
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

All 40 tests pass:

```
tests/test_budget_guard.py::test_guard_allows_within_cap                         PASSED
tests/test_budget_guard.py::test_guard_raises_when_over_cap                      PASSED
tests/test_budget_guard.py::test_video_node_halts_on_budget                      PASSED
tests/test_budget_guard.py::test_summary_format                                  PASSED
tests/test_critic_gate.py::test_critic_pass_allows_proceed                       PASSED
tests/test_critic_gate.py::test_critic_fail_triggers_retry                       PASSED
tests/test_critic_gate.py::test_critic_fail_hits_max_revisions                   PASSED
tests/test_critic_gate.py::test_critic_node_runs_and_scores                      PASSED
tests/test_slice.py::test_pipeline_pauses_at_human_gate                          PASSED
tests/test_slice.py::test_pipeline_auto_approve_produces_mp4                     PASSED
tests/test_slice.py::test_writer_agent                                            PASSED
tests/test_slice.py::test_director_agent                                          PASSED
tests/test_trend_scout.py::test_list_genres_returns_dict                          PASSED
tests/test_trend_scout.py::test_fetch_returns_five_ideas_in_mock                 PASSED
tests/test_trend_scout.py::test_fetch_ai_shorts_convenience                      PASSED
tests/test_trend_scout.py::test_trending_idea_as_brief                           PASSED
tests/test_trend_scout.py::test_trending_idea_display                            PASSED
tests/test_trend_scout.py::test_cache_saves_and_loads                            PASSED
tests/test_trend_scout.py::test_require_keys_passes_in_mock                      PASSED
tests/test_trend_scout.py::test_require_keys_fails_live_without_keys             PASSED
tests/test_trend_scout.py::test_require_keys_passes_live_with_youtube_key        PASSED
tests/test_trend_scout.py::test_as_brief_includes_visual_narrative               PASSED
tests/test_trend_scout.py::test_as_brief_falls_back_to_description_without_visual_narrative PASSED
tests/test_trend_scout.py::test_mock_ideas_have_visual_narrative                 PASSED
tests/test_trend_scout.py::test_cache_expires                                    PASSED
tests/test_writer_craft.py::test_writer_emits_craft_fields                       PASSED
tests/test_writer_craft.py::test_writer_emits_character_arc_fields               PASSED
tests/test_writer_craft.py::test_writer_narration_exactly_max_clips              PASSED
tests/test_writer_craft.py::test_critic_emits_all_sub_scores                     PASSED
tests/test_writer_craft.py::test_critic_gate_fails_on_weak_hook                  PASSED
tests/test_wan_retry.py::test_internal_server_error_is_retryable                 PASSED
tests/test_wan_retry.py::test_timeout_and_throttle_are_retryable                 PASSED
tests/test_wan_retry.py::test_content_moderation_is_not_retryable                PASSED
tests/test_wan_retry.py::test_invalid_parameter_is_not_retryable                 PASSED
tests/test_wan_retry.py::test_permanent_hint_wins_over_retryable_hint            PASSED
tests/test_wan_retry.py::test_unknown_message_is_not_retryable                  PASSED
tests/test_series.py::test_plan_series_returns_cast_and_episodes                PASSED
tests/test_series.py::test_series_store_round_trips                             PASSED
tests/test_series.py::test_series_character_constant_across_episodes            PASSED
tests/test_series.py::test_music_mix_falls_back_to_synth_bed                    PASSED
```

---

## Models used

| Stage | Model | Cost (Singapore/Intl endpoint) |
|---|---|---|
| Script drafts | `qwen-flash` | $0.05 in / $0.40 out per 1M tokens |
| Shot list + critique | `qwen-plus` | $0.40 in / $1.20 out per 1M tokens |
| Final writing pass | `qwen3-max` | $1.20 in / $6.00 out per 1M tokens |
| Keyframe VL QA (single image) | `qwen-vl-plus` | ~$0.01 per check |
| Video frame analysis (multi-image) | `qwen-vl-max` | ~$0.01 per image |
| Character ref generation | `qwen-image` | $0.035/image |
| Per-shot keyframes | `qwen-image-edit` | $0.050/image |
| Draft video @480p | `wan2.2-i2v-flash` | $0.015/second |
| Final video @1080p | `wan2.6-i2v` | $0.150/second |
| Voiceover | `cosyvoice-v3-flash` | $0.13/10K characters |

> Pricing figures are Singapore/International endpoint rates as of mid-2026.
> Confirm live rates in the [Model Studio console](https://dashscope-intl.aliyuncs.com) before budgeting.

---

## Cost breakdown (per demo episode)

| Step | What runs | Projected cost |
|---|---|---|
| Trend Scout frames (cached daily) | yt-dlp + VL-Max × 5 videos × 6 frames | ~$0.30 |
| Script (all revision rounds) | qwen-flash drafts + qwen3-max final | ~$0.30 |
| Character refs (5 candidates) | Qwen-Image × 5 | ~$0.18 |
| VL ref selection | Qwen-VL × 5 | ~$0.05 |
| Keyframes (8 shots) | Qwen-Image-Edit × 8 | ~$0.40 |
| VL keyframe QA | Qwen-VL × 8 | ~$0.08 |
| Critic scoring (per round) | qwen-plus + VL | ~$0.02 |
| Draft clips (480p) | wan2.2-i2v-flash × 8 × 5s | ~$0.60 |
| VL draft clip review | Qwen-VL × 8 | ~$0.08 |
| Final clips (1080p + R2V) | wan2.6-i2v × 8 × 5s | ~$6.00 |
| Voiceover (8 lines) | cosyvoice-v3-flash | ~$0.02 |
| Assembly | ffmpeg (local) | $0.00 |
| **TOTAL** | | **~$8** |

With the $40 Qwen Cloud coupon + 90-day trial: **4–5 full episodes** (3 rehearsal runs + 1 polished final demo).
Trend Scout frame analysis is cached daily so it's only paid once per genre, not per run.

---

## Configuration reference

| Variable | Default | Description |
|---|---|---|
| `DASHSCOPE_API_KEY` | — | Your Model Studio API key |
| `DASHSCOPE_BASE_URL` | `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` | OpenAI-compatible chat endpoint |
| `DASHSCOPE_REST_BASE` | `https://dashscope-intl.aliyuncs.com/api/v1` | Native REST base (Wan async, image gen) |
| `SHOWRUNNER_MOCK` | `1` | `1` = mock mode (no spend), `0` = live |
| `EPISODE_BUDGET_USD` | `10` | Hard cap per run in USD |
| `MAX_CLIPS` | `8` | Number of shots per episode (6–8) |
| `CRITIC_SCORE_THRESHOLD` | `8.0` | Minimum score on each dimension to proceed to video |
| `MAX_REVISIONS` | `10` | Max critic revision rounds (`0` = unlimited) |
| `YOUTUBE_API_KEY` | — | YouTube Data API v3 key (for Trend Scout LIVE mode) |
| `TREND_CACHE_TTL_HOURS` | `24` | How long to cache trend results before re-fetching |
| `VIDEO_ANALYSIS_FRAMES` | `6` | Frames to extract per trending video for VL analysis |
| `VIDEO_ANALYSIS_DURATION_S` | `30` | Seconds to download from the start of each trending video |
| `OSS_ENDPOINT` | — | Alibaba Cloud OSS endpoint |
| `OSS_BUCKET` | — | OSS bucket name for assets |
| `DATABASE_URL` | — | PostgreSQL DSN for LangGraph checkpointing |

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

## Submission checklist (Hackathon)

- [x] Public repo with MIT `LICENSE` visible in About section
- [ ] Architecture diagram (`infra/diagram.md`)
- [ ] Recorded proof backend runs on Alibaba Cloud (FC + OSS + DB + queue)
- [ ] ~3-minute demo video
- [ ] README + text description (this file)
- [ ] Track identification

---

## License

MIT — see [LICENSE](LICENSE).
