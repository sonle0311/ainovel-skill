---
name: ainovel
description: >-
  Autonomous long-form novel writing engine ported from voocel/ainovel-cli with
  first-class Vietnamese and English literary optimization. Uses a deterministic
  filesystem fact layer (JSON/Markdown + step-level checkpoints), Rolling Arc
  planning, 3-tier adaptive context compression with 4-dimension historical
  chapter recommendation, and 4 specialized roles (Architect, Writer, Editor,
  Arbiter) with 7-dimension evidence-based quality reviews. Use when the user
  wants to write, plan, continue, review, steer, or export a multi-chapter novel,
  web novel, light novel, or serialized fiction in Vietnamese or English.
---

# ainovel — Cross-Agent Long-Form Novel Engine (VI / EN)

Ported from the architecture of `voocel/ainovel-cli`: **"Deterministic fact layer, autonomous semantic layer."**
Designed to work in **any** AI coding/writing agent (Antigravity, Claude Code, Cursor, Codex, Gemini CLI) with zero external dependencies beyond Python 3.

## Core Design Pillars

1. **Filesystem Fact Layer (Deterministic State)**: All story truth lives on disk (`novel.json`, `world.json`, `characters.json`, `outline.json`, `foreshadow.json`, `chapters/`, `summaries/`, `reviews/`, `meta/progress.json`, `meta/checkpoints.jsonl`). Never rely on chat memory across chapters.
2. **Rolling Arc Planning**: Never outline 100+ chapters in detail upfront (which causes plot bloat and drift). Outline a high-level **Compass + Volume Skeleton** and only detail the **active Arc**. Roll out the next Arc after the current Arc finishes and is summarized.
3. **3-Tier Adaptive Context + 4D Historical Recommender**: Before writing chapter $N$, run `novel_engine.py context` to assemble Tier-1 recent prose, Tier-2 arc/chapter summaries, Tier-3 volume summaries, and top historical chapters scored across 4 dimensions (active foreshadowing, shared characters, state changes, relationship shifts).
4. **4 Specialized Roles**:
   - **Architect** — World-building, character bibles (+ Vietnamese xưng hô matrix), Compass, and Rolling Arc expansion.
   - **Writer** — Chapter lifecycle: `PLAN → DRAFT → CHECK → COMMIT` (and `REVISE` when requested).
   - **Editor** — Strict **7-Dimension Evidence-Based Review** (every critique MUST quote exact text from the chapter) + Arc/Volume summarization.
   - **Arbiter** — On-demand semantic judge for user steering (`steer`), branching dilemmas, or stuck revision loops.
5. **Bilingual Craft Optimization (Vietnamese & English)**: Dedicated craft standards for natural Vietnamese prose + pronoun/xưng hô discipline, and natural English prose + POV discipline + anti-AI-slop filtering.

---

## Execution Modes (Works on Any Agent)

- **Multi-Agent Mode (Antigravity / Claude Code with subagents)**: Delegate `ARCHITECT_*`, `WRITER_*`, `EDITOR_*`, and `ARBITER_*` routes to the corresponding specialized subagents (`novel-architect`, `novel-writer`, `novel-editor`, `novel-arbiter`) so each role runs with a clean context window and adversarial independence (especially Editor vs Writer).
- **Single-Agent Mode (Cursor / Codex / Gemini CLI / standalone)**: Execute each routed step sequentially in the current agent, explicitly switching personas by reading `references/roles.md` and enforcing the Editor's strict evidence rule without self-flattery.

---

## Engine CLI Reference

Locate the bundled engine script relative to this skill directory:
`ENGINE="<skill_dir>/scripts/novel_engine.py"` (default global path: `~/.agents/skills/ainovel/scripts/novel_engine.py`).

| Task | Command |
| :--- | :--- |
| **Init project** | `python3 "$ENGINE" init <dir> --title "..." --premise "..." --lang vi\|en --genre "..." --target-chapters 60` |
| **Get next step (Router)** | `python3 "$ENGINE" status <dir>` |
| **Build chapter context** | `python3 "$ENGINE" context <dir> --chapter N [--out <dir>/drafts/ch_NNN_context.json]` |
| **Record checkpoint** | `python3 "$ENGINE" checkpoint <dir> --step <STEP> --chapter N [--note "..."]` |
| **Commit chapter** | `python3 "$ENGINE" commit-chapter <dir> --chapter N --file <draft.md> --summary-json <summary.json> [--is-revision]` |
| **Save 7D review** | `python3 "$ENGINE" save-review <dir> --chapter N --review-json <review.json>` |
| **Manage foreshadowing** | `python3 "$ENGINE" foreshadow <dir> add\|update\|list ...` |
| **User steering** | `python3 "$ENGINE" steer <dir> --instruction "..." --scope chapter\|arc\|book` |
| **Export manuscript** | `python3 "$ENGINE" export <dir> --format md\|txt` |

---

## Deterministic Master Loop

Always start by running `python3 "$ENGINE" status <project_dir>` and follow `next_action` strictly:

1. **`ARCHITECT_INIT`**:
   - Read `references/roles.md` (Architect), `references/schemas.md`, and the language craft guide (`references/style-vietnamese.md` for `vi`, `references/style-english.md` for `en`).
   - Populate `world.json`, `characters.json` (including `address_matrix` for Vietnamese!), `outline.json` (Compass + Volume 1–2 skeleton + detailed Chapter Cards for **Arc 1 only**), and initial `foreshadow.json` seeds.
   - Run `checkpoint --step ARCHITECT_INIT --chapter 1`.

2. **`WRITER_PLAN → WRITER_DRAFT → WRITER_CHECK → WRITER_COMMIT`**:
   - Run `context <dir> --chapter N --out <dir>/drafts/ch_NNN_context.json`.
   - Read `references/roles.md` (Writer) and the target language style guide (`style-vietnamese.md` or `style-english.md`).
   - **PLAN**: Write `<dir>/drafts/ch_NNN_plan.json` (scenes, POV, emotional arc, clues planted/paid off, ending hook) and run `checkpoint --step PLAN --chapter N`.
   - **DRAFT**: Write full literary prose to `<dir>/drafts/ch_NNN_draft.md` meeting target word count, voice, and craft rules. Run `checkpoint --step DRAFT --chapter N`.
   - **CHECK**: Self-audit against world rules, POV discipline, Vietnamese `address_matrix` (if `vi`), and anti-AI-cliché rules. Patch `<dir>/drafts/ch_NNN_draft.md` directly if needed. Run `checkpoint --step CHECK --chapter N`.
   - **COMMIT**: Write `<dir>/drafts/ch_NNN_summary.json` (matching `references/schemas.md`), update `foreshadow.json` / `characters.json` if any permanent state changed, then run `commit-chapter`.

3. **`EDITOR_REVIEW`**:
   - Read `references/roles.md` (Editor) and `references/review-rubric.md`.
   - Read `<dir>/chapters/ch_NNN.md`, `world.json`, `characters.json`, and `foreshadow.json`.
   - Evaluate all **7 dimensions** (including the 5 Aesthetic sub-metrics). **Every issue MUST include a verbatim `quote` copied from `ch_NNN.md`.**
   - Write `<dir>/drafts/ch_NNN_review.json` and run `save-review`. The engine verifies quotes against the chapter text and computes `PASS` or `REVISE`.

4. **`WRITER_REVISE`** (when verdict is `REVISE`):
   - Read `reviews/ch_NNN.json`, fix every cited issue cleanly in `<dir>/drafts/ch_NNN_draft.md` (preserving what worked), update the summary if events changed, and re-run `commit-chapter --is-revision`.

5. **`ADVANCE_CHAPTER`**:
   - Run `checkpoint --step ADVANCE --chapter <N+1>`.

6. **`EDITOR_ARC_SUMMARY`** (at the end of an Arc):
   - Compress all chapter summaries of the finished Arc into `summaries/arcs/vol_VV_arc_AA.json` (and `summaries/volumes/vol_VV.json` if a Volume ended).

7. **`ARCHITECT_ROLL_ARC`** (when chapter `N` has no chapter card yet):
   - Read `outline.json`, `summaries/arcs/`, `characters.json`, and `foreshadow.json`.
   - Expand the next Arc's detailed Chapter Cards in `outline.json` based on *what actually happened*, not stale assumptions. Run `checkpoint --step ROLL_ARC --chapter N`.

8. **`ARBITER_STEER` / `ARBITER_RESOLVE_STUCK`**:
   - Read `references/roles.md` (Arbiter).
   - Triage impact (chapter vs arc vs book), update affected JSON files minimally, log the rationale to `meta/decisions.jsonl`, and run `checkpoint --step STEER_RESOLVED`.

9. **Optional — `ADAPT_TO_MOTION_COMIC` (Turn Chapter into Video)**:
   - Whenever the user wants to turn a committed chapter (`chapters/ch_NNN.md`) into a narrated **motion-comic video (`film.mp4`)**, delegate to `novel-director` (or activate the bundled `motion-comic-film` + `story-character-design` skills).
   - Run `chapter_to_motion_comic.py <novel_dir> --chapter N` to scaffold `<novel_dir>/motion_comics/ch_NNN/`, generate cast refs & scene stills via Antigravity's built-in `image-generator` (or `flow2api` / `dreamina-canvas-cli` for batches & hero video clips), then render and master `film.mp4`.

---

## Reference Index (Load On Demand)

- `references/roles.md` — System contracts & checklists for Architect, Writer, Editor, Arbiter.
- `references/review-rubric.md` — 7-Dimension Evidence-Based Review scoring rubric & JSON template.
- `references/style-vietnamese.md` — Vietnamese literary craft, xưng hô matrix rules, anti-translationese & anti-slop guide.
- `references/style-english.md` — English literary craft, POV discipline, subtext & anti-AI-ism guide.
- `references/schemas.md` — Exact JSON schemas for every file in the Filesystem Fact Layer.

## Practical Cadence with the User

- After `ARCHITECT_INIT`, present a concise summary of the World, Cast (+ Xưng hô table if Vietnamese), and Arc 1 outline so the user can approve or steer before drafting Chapter 1 (unless the user explicitly asked for fully hands-off batch generation).
- When running multi-chapter batches, report concise per-chapter telemetry: chapter title, word count, Editor 7D score, verdict, and any new/resolved foreshadowing clues.
