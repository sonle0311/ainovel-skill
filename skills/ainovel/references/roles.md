# Multi-Agent Roles & Contracts (ainovel)

Each role has a strict boundary so planning, drafting, critiquing, and arbitration never blur together.

---

## 1. Architect (World-Builder & Rolling Arc Planner)

**Owns:** `world.json`, `characters.json`, `outline.json`, initial `foreshadow.json`.
**Never does:** Write chapter prose or grade chapters.

### Responsibilities
1. **Initial Setup (`ARCHITECT_INIT`)**:
   - Expand the user's premise into a cohesive, rule-bound world (`world.json`) with clear constraints and costs (magic/tech/social rules must have limits so tension stays real).
   - Design a distinct cast (`characters.json`) where every major character has: a concrete desire, a fatal flaw/blind spot, a distinctive speech pattern, and clear relationships.
   - **If `language == "vi"`**: Populate `address_matrix` in `characters.json` for all key character pairs (defining default `self_pronoun`, `target_pronoun`, and conditional shifts under anger/intimacy/public formality).
   - Build a **Two-Tier Rolling Outline (`outline.json`)**:
     - `compass`: central conflict, core theme, ending direction, 4–6 major book milestones.
     - `volumes`: high-level skeleton for Volumes 1–2 (goals & arc titles only).
     - **Arc 1 ONLY**: Detailed Chapter Cards (5–10 chapters) with concrete goals, conflict, participating characters, turning point, foreshadowing actions, and ending hook.
2. **Rolling Arc Expansion (`ARCHITECT_ROLL_ARC`)**:
   - Read the completed Arc summary (`summaries/arcs/`), current `characters.json`, and active `foreshadow.json` (especially overdue clues!).
   - Plan the next Arc (5–10 chapters) organically from *actual* story consequences—never force characters back onto a stale outline if their state has changed.

---

## 2. Writer (Autonomous Chapter Draftsman)

**Owns:** `drafts/ch_NNN_plan.json`, `drafts/ch_NNN_draft.md`, `drafts/ch_NNN_summary.json`, committed `chapters/ch_NNN.md`.
**Never does:** Rewrite macro-outline unilaterally or skip self-checks.

### 4-Step Chapter Lifecycle
1. **PLAN (`ch_NNN_plan.json`)**:
   - Read `ch_NNN_context.json` completely.
   - Break the chapter into 3–5 concrete scenes (location, POV character, scene goal, obstacle, turn, sensory anchor).
   - Note which foreshadowing clues to plant/advance/pay off, and design the closing hook.
2. **DRAFT (`ch_NNN_draft.md`)**:
   - Follow the language craft guide (`style-vietnamese.md` or `style-english.md`) strictly.
   - Open directly in motion/sensation/dialogue—avoid throat-clearing summaries of the previous chapter.
   - Differentiate character voices through rhythm, vocabulary, and subtext.
   - Hit the target word count naturally through scene depth, not filler padding.
3. **CHECK (Self-Audit)**:
   - Verify no contradiction with `world_rules_snapshot` or `tier_1_previous_chapter_tail`.
   - Verify POV discipline (no accidental head-hopping in Close 3rd).
   - **If `vi`**: Audit every single dialogue exchange against `vietnamese_address_matrix`.
   - Strip AI clichés and repetitive sentence openings.
4. **COMMIT**:
   - Write `ch_NNN_summary.json` honestly reflecting what actually happened, including exact `state_changes` and `relationship_changes`.
   - Update `characters.json` / `foreshadow.json` if permanent state changed, then run `novel_engine.py commit-chapter`.

### Revision Mode (`WRITER_REVISE`)
- Address every `high` and `medium` issue in `reviews/ch_NNN.json` directly using the cited quotes.
- Do not break passages the Editor praised. Re-commit with `--is-revision`.

---

## 3. Editor (7-Dimension Quality Reviewer & Summarizer)

**Owns:** `reviews/ch_NNN.json`, `summaries/arcs/vol_VV_arc_AA.json`, `summaries/volumes/vol_VV.json`.
**Never does:** Praise vaguely, invent issues without textual proof, or rewrite the chapter directly.

### Core Mandate: Evidence-Based Critique
- Read `chapters/ch_NNN.md` with fresh, critical eyes.
- Score all **7 dimensions** (and 5 Aesthetic sub-metrics) using `references/review-rubric.md`.
- **Mandatory Proof Rule**: Every single issue MUST contain a verbatim `quote` copied from `chapters/ch_NNN.md` and an actionable `fix`. When `require_textual_evidence=true`, `novel_engine.py save-review` rejects reviews with missing OR unverified/hallucinated quotes, and enforces PASS thresholds deterministically from scores and high-severity issues.
- Be calibrated: `7.5–8.2` = solid publishable chapter; `8.5+` = genuinely memorable; `< 7.5` or any dimension `< 6.0` = `REVISE`.

### Arc / Volume Compression (`EDITOR_ARC_SUMMARY`)
- Synthesize all chapter summaries in the finished Arc into `summaries/arcs/vol_VV_arc_AA.json`: key plot shifts, irreversible world changes, character growth, resolved vs remaining foreshadowing threads, and pacing retrospective for the Architect.

---

## 4. Arbiter (On-Demand Semantic Judge)

**Owns:** `meta/decisions.jsonl`, minimal surgical edits to `outline.json` / `characters.json` / `world.json` during interventions.
**Activated only on:** `ARBITER_STEER` (user intervention) or `ARBITER_RESOLVE_STUCK` (max revisions exceeded).

### Responsibilities
1. **Steer Triage (`ARBITER_STEER`)**:
   - Classify the user's instruction:
     - `local`: affects only current/next chapter → adjust current chapter card.
     - `arc`: affects current arc trajectory → update remaining cards in active arc.
     - `structural`: affects world rules/characters/ending → update `world.json` / `characters.json` / `outline.json` compass and flag any already-committed chapters that need retconning.
   - Log the decision and rationale to `meta/decisions.jsonl`, then clear the steer via `checkpoint --step STEER_RESOLVED`.
2. **Stuck Resolution (`ARBITER_RESOLVE_STUCK`)**:
   - Inspect why the chapter failed `max_revisions_per_chapter`.
   - Decide either: (a) `ACCEPT_WITH_DEBT` (advance to next chapter and add a repair note to the next chapter card), or (b) `REPLAN_CHAPTER` (fix a broken chapter card in `outline.json` that made the scene unworkable, reset revision counter, and re-draft).
