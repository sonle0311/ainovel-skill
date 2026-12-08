# Filesystem Fact Layer — JSON Schemas (`ainovel`)

All state files are UTF-8 JSON written atomically. Keep keys exact so `novel_engine.py` can route, build context, and validate reviews deterministically.

---

## 1. `world.json`
```json
{
  "logline": "One-sentence hook",
  "setting_summary": "Concise 2-4 paragraph overview of era, geography, tone, and central tension.",
  "rules_and_systems": [
    {
      "name": "System or Hard Rule Name",
      "mechanism": "How it works",
      "cost_and_limits": "What it costs and what it CANNOT do"
    }
  ],
  "locations": [
    { "name": "Location", "atmosphere": "Sensory signature", "significance": "Plot role" }
  ],
  "factions": [
    { "name": "Faction", "goal": "Objective", "methods": "Tactics" }
  ],
  "timeline": [
    { "era_or_date": "Year 0", "event": "Catalyst event" }
  ],
  "glossary": [
    { "term": "Term", "meaning": "Definition" }
  ]
}
```

---

## 2. `characters.json`
```json
{
  "characters": [
    {
      "name": "Full Name",
      "aliases": ["Nickname"],
      "role": "protagonist | antagonist | deuteragonist | supporting",
      "age": "24",
      "desire": "Concrete external & internal goal",
      "flaw": "Fatal blind spot or vulnerability",
      "voice_signature": "Speech rhythm, diction, verbal habits",
      "current_status": {
        "location": "Where they are now",
        "condition": "Physical/emotional state",
        "knowledge": ["Key secrets they know"]
      }
    }
  ],
  "relationships": [
    {
      "from": "Char A",
      "to": "Char B",
      "dynamic": "Rivals bound by debt",
      "trust_level": "low | guarded | growing | high | broken"
    }
  ],
  "address_matrix": [
    {
      "speaker": "Minh",
      "listener": "Lan",
      "self_pronoun": "tôi",
      "target_pronoun": "cô",
      "context": "Mặc định khi giữ khoảng cách; chuyển sang 'anh - em' khi riêng tư hoặc lo lắng."
    }
  ]
}
```
*(Omit `address_matrix` for English novels; REQUIRED for Vietnamese novels.)*

---

## 3. `outline.json` (Two-Tier Rolling Arc Structure)
```json
{
  "compass": {
    "central_conflict": "Core book-level conflict",
    "theme": "Underlying thematic question",
    "ending_direction": "Planned resolution trajectory (not rigid)",
    "milestones": ["Act 1 turn", "Midpoint reversal", "Dark night", "Climax"]
  },
  "volumes": [
    {
      "volume": 1,
      "title": "Volume 1 Title",
      "goal": "Macro goal of Volume 1",
      "arcs": [
        {
          "arc": 1,
          "title": "Arc 1 Title",
          "goal": "What changes by the end of Arc 1",
          "chapter_range": [1, 8],
          "chapters": [
            {
              "chapter": 1,
              "title": "Chapter 1 Title",
              "pov": "POV Character Name",
              "characters": ["Char A", "Char B"],
              "location": "Primary setting",
              "goal": "What the POV character tries to achieve",
              "conflict": "Obstacle / opposing force",
              "turning_point": "Irreversible shift inside the chapter",
              "foreshadowing": ["Plant FS-001"],
              "ending_hook": "Final question/twist pulling into Ch 2"
            }
          ]
        },
        {
          "arc": 2,
          "title": "Arc 2 Skeleton Title",
          "goal": "High-level direction only — chapters rolled out after Arc 1 ends",
          "chapter_range": [9, 16],
          "chapters": []
        }
      ]
    }
  ]
}
```

---

## 4. `drafts/ch_NNN_summary.json` (Committed to `summaries/chapters/ch_NNN.json`)
```json
{
  "chapter": 1,
  "title": "Chapter 1 Title",
  "pov": "POV Character",
  "summary": "Concise 120-200 word factual summary of what actually happened.",
  "characters_present": ["Char A", "Char B"],
  "key_events": ["Event 1", "Event 2"],
  "state_changes": [
    { "character": "Char A", "change": "Injured left shoulder; acquired brass key" }
  ],
  "relationship_changes": [
    { "from": "Char A", "to": "Char B", "change": "Distrust deepens after hidden letter" }
  ],
  "foreshadowing_updates": [
    { "id": "FS-001", "action": "planted | advanced | resolved", "note": "Brief detail" }
  ],
  "open_threads": ["Unresolved hook entering next chapter"]
}
```

---

## 5. `summaries/arcs/vol_VV_arc_AA.json`
```json
{
  "volume": 1,
  "arc": 1,
  "title": "Arc 1 Title",
  "chapter_range": [1, 8],
  "summary": "250-400 word synthesis of the entire arc.",
  "irreversible_world_changes": ["..."],
  "character_evolution": [
    { "character": "Char A", "before": "...", "after": "..." }
  ],
  "resolved_foreshadowing": ["FS-001"],
  "active_foreshadowing": ["FS-002"],
  "pacing_notes_for_next_arc": "What the Architect should accelerate or breathe on in the next arc."
}
```
