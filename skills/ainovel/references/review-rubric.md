# 7-Dimension Evidence-Based Review Rubric

Ported from `voocel/ainovel-cli`'s Editor framework and extended with Vietnamese & English craft diagnostics.

## Golden Rule: No Proof, No Critique
Every item in `issues[]` **MUST** include:
- `severity`: `"high" | "medium" | "low"`
- `quote`: **exact verbatim substring** copied from `chapters/ch_NNN.md` (10–30 words).
- `problem`: why it hurts the chapter.
- `fix`: concrete, minimal instruction for the Writer.

---

## The 7 Dimensions (Scale: 1.0 – 10.0)

### 1. `setting_consistency` (Nhất quán thiết lập)
- Do locations, travel times, magic/tech limits, historical facts, and physical objects match `world.json` and prior chapters?
- Are costs and constraints of powers/systems respected (no sudden deus ex machina)?

### 2. `character_behavior` (Hành vi nhân vật & Chống OOC)
- Do decisions align with each character's established goals, flaws, intelligence, and emotional state?
- **Vietnamese check**: Does every character pair obey `characters.json -> address_matrix` (xưng hô) unless an intentional emotional shift occurs and is justified in-scene?

### 3. `pacing` (Nhịp điệu)
- Does the chapter open cleanly without redundant recap?
- Is time allocated proportionally to dramatic weight (expanding pivotal beats, compressing routine travel/transitions)?

### 4. `narrative_coherence` (Liên kết tường thuật & Chuyển cảnh)
- Are scene transitions clear in time, space, and cause-and-effect?
- Is POV discipline maintained (no accidental head-hopping in Close 3rd)?

### 5. `foreshadowing` (Phục bút & Manh mối)
- Are scheduled clues planted organically (never heavy-handed exposition)?
- Are overdue threads from `foreshadow.json` acknowledged or advanced appropriately?

### 6. `hooks` (Điểm nút & Sức hút cuối chương)
- Does the chapter end on a question, reversal, emotional sting, or rising threat that compels turning the page—without feeling like cheap clickbait?

### 7. `aesthetic_quality` (Chất lượng thẩm mỹ — 5 Tiểu mục)
Score `aesthetic_quality` as the average of these 5 sub-metrics (included in `sub_metrics`):
1. `descriptive_texture` (Tả cảnh & Giác quan): Concrete sensory anchors (sound, smell, temperature, light, physical micro-actions) rather than abstract adjectives.
2. `narrative_technique` (Kỹ thuật kể): Show-don't-tell balance, subtext, varied sentence cadence.
3. `dialogue_differentiation` (Phân biệt giọng thoại): Can you tell who is speaking without dialogue tags?
4. `word_quality` (Chất lượng từ ngữ): Precision, zero AI-isms/clichés, zero awkward translationese (for Vietnamese) or purple prose (for English).
5. `emotional_resonance` (Cảm xúc đọng lại): Earned emotional weight rather than melodramatic telling.

---

## Pass / Revise Thresholds
- **PASS**: `overall_score >= 7.5` AND no single dimension `< 6.0` AND zero unresolved `high`-severity continuity/OOC errors.
- **REVISE**: Otherwise.

---

## Required Review JSON Format (`drafts/ch_NNN_review.json`)

```json
{
  "chapter": 1,
  "verdict": "PASS",
  "strengths": [
    "Opening sensory grounding immediately establishes tension."
  ],
  "dimensions": {
    "setting_consistency": { "score": 8.5, "notes": "...", "issues": [] },
    "character_behavior": { "score": 8.0, "notes": "...", "issues": [] },
    "pacing": { "score": 7.8, "notes": "...", "issues": [] },
    "narrative_coherence": { "score": 8.2, "notes": "...", "issues": [] },
    "foreshadowing": { "score": 8.0, "notes": "...", "issues": [] },
    "hooks": { "score": 8.4, "notes": "...", "issues": [] },
    "aesthetic_quality": {
      "score": 8.0,
      "sub_metrics": {
        "descriptive_texture": 8.2,
        "narrative_technique": 8.0,
        "dialogue_differentiation": 7.8,
        "word_quality": 8.0,
        "emotional_resonance": 8.0
      },
      "notes": "...",
      "issues": [
        {
          "severity": "medium",
          "quote": "exact verbatim text from the chapter",
          "problem": "Abstract emotional telling instead of physical subtext.",
          "fix": "Replace with a concrete physical gesture or clipped dialogue."
        }
      ]
    }
  },
  "revision_priorities": []
}
```
