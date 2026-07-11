# AI Drama Studio — UI/UX Requirements (for Google Stitch)

> Reference doc for generating/iterating on the Studio UI in Google Stitch.
> The current hand-built implementation lives at `src/showrunner/api/static/`
> and already follows this spec — use this doc to regenerate or extend screens.

## Product
A web app that turns a **novel excerpt or one-line idea** into a **multi-episode
vertical (9:16) short-drama series with a constant AI cast**. Flow: plan a series
→ review a shot-by-shot storyboard of AI keyframes → approve → generate video →
play & export. Feel: a **premium, cinematic creative tool** (Runway × CapCut × a
film-editing suite) — calm, confident, dark, not cluttered.

## Platform
Responsive web, **desktop-first**. Left icon sidebar + top context bar. Tablet
graceful; mobile = preview/read only.

## Design system
- **Theme: dark.** Base `#0B0B0F`, surface `#15151C`, elevated card `#1C1C25`,
  hairline border `#2A2A33`. Text `#F5F5F7` / muted `#A0A0AB`.
- **Accents:** amber/gold `#F0A93B` (primary CTA + brand), violet `#8B5CF6`
  (AI / "generate" actions + progress), crimson `#E5484D` (spend/destructive),
  emerald `#34D399` (approved/success).
- **Type:** UI = **Inter**; series & episode titles = a cinematic serif
  (**Fraunces** or Playfair Display); costs/numbers tabular.
- **Shape/feel:** 14px card radius, soft ambient shadows, subtle top-lit
  gradients on hero panels, faint film-grain on empty states, 150–200ms
  transitions, gentle shimmer on generating tiles.
- **Signature motif:** 9:16 portrait thumbnails everywhere, VL score bars,
  status chips, spend pills.

## Global chrome
- **Left rail (64px):** logo · Dashboard · New · Library (characters) · Trends
  · Settings.
- **Top bar:** breadcrumb (Series ▸ Episode) · **MODE badge (MOCK/LIVE)** ·
  live **spend pill** · avatar.

## Screens (each is a paste-ready Stitch prompt)

**1. Dashboard / My Series** — Grid of series cards; each = a fanned stack of
9:16 episode posters, serif title, genre chip, episode count, last-edited.
First tile = big "＋ New Series". Empty state: film-grain hero, "Turn a story
into a series" + CTA.

**2. New Series** — Centered creation panel. Segmented toggle
**Idea | Paste Novel | From Trends**. Large textarea (novel mode: char counter
+ .txt drag-drop). Controls: episode-count stepper (3–8), genre (auto/select),
tone. Right: live "what you'll get" preview (cast + episode chips). Primary CTA
**"Plan Series"** (amber, violet sparkle). Loading = plan skeleton.

**3. Series Overview** — Header: poster, serif title, logline, chips,
"Add Episode". Two zones: **Cast/Character Library** (horizontal cards: 9:16
reference portrait + name + role chip + "locked" badge; helper "reused across
every episode") and **Episodes** (rows: index, title, synopsis, status chip
[Planned / Generating… / Needs Approval / Ready / Halted], spend pill,
thumbnail, action Generate/Review/Play).

**4. Episode Storyboard + Approval gate** *(hero screen)* — Grid of **8 shot
cards**: 9:16 keyframe, shot # + type, camera move, narration caption, **VL
identity score bar** (amber). Shimmer while generating. Sticky bottom bar: est.
cost pill + "Regenerate" + **primary "Approve & Generate Video"** with note
"Video is the paid step — review keyframes first."

**5. Generation Progress** — Per-shot list (8 rows): thumbnail, shot name,
violet progress bar, states (queued → animating → done → skipped), running
spend pill, overall bar. Skipped shots show amber tag + reason
(transient/content/quota). Non-blocking.

**6. Episode Player / Export** — Center: 9:16 player (poster, play, scrubber,
captions toggle). Side: metadata, cast used, **spend breakdown**, cliffhanger
text, actions: Download MP4, Copy subtitles, **"Generate Next Episode"**
(chains series, same cast). Filmstrip of 8 shots below.

**7. Character Library (detail)** *(secondary)* — Character cards across
series; open → locked reference portrait + alt candidates, description, voice
style, role, "episodes appeared in". Emphasize the consistency promise.

**8. Trend Scout picker** *(secondary)* — Genre menu → top-5 idea cards
(title, source badge YouTube/Qwen, view count, "visual arc" blurb, thumbnail)
→ select prefills New Series.

## Reusable components
`ThumbnailTile9x16` (shimmer + score bar), `StatusChip`, `SpendPill`,
`CastCard` (locked badge), `ShotCard`, `SegmentedToggle`, `Stepper`,
`PrimaryButton` (amber) / `AIButton` (violet sparkle), `ProgressRow`,
`ModeBadge`, `EmptyState` (film grain), `Player`.

## States (every screen)
Loading (skeletons) · empty · generating (shimmer/progress) · success ·
error/halted (actionable: quota / content / transient) · approval gate.

## Primary flow
New → Plan Series → Series Overview → (per episode) Storyboard → **Approve** →
Progress → Player → "Generate Next Episode" (loops, constant cast). Trends → New.
