#!/usr/bin/env python3
"""
Bridge: ainovel chapter -> motion-comic-film project scaffold.

Reads an ainovel project's committed chapter (`chapters/ch_NNN.md`),
`novel.json`, `world.json`, `characters.json`, and `summaries/chapters/ch_NNN.json`,
then scaffolds a complete `motion-comic-film` workspace ready for:
  - Antigravity built-in `image-generator` subagent (zero external server)
  - Optional `flow2api` (Gemini image / Veo 3.1 / Omni / Muse)
  - Optional `dreamina-canvas-cli` (image / video / speech / music)

Usage:
  python3 chapter_to_motion_comic.py <novel_dir> --chapter 1 [--out <film_dir>] [--aspect 9:16|16:9]
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import unicodedata
from pathlib import Path
from typing import Any, Dict, List


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", norm.lower()).strip("_")
    return slug or "char"


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


QUOTE_OPEN_RE = re.compile(r'[“"«]')
QUOTE_CLOSE_RE = re.compile(r'[”"»]')
QUOTED_SPAN_RE = re.compile(r'“[^”]*”|"[^"]*"|«[^»]*»')
KIEM_LINH_CUE_RE = re.compile(
    r"(kiếm linh|giọng nói cổ xưa|vang thẳng vào thức hải|giọng khàn cổ xưa|"
    r"sword spirit|ancient voice|echoed (?:straight )?(?:into|inside|through) (?:his|her|their) (?:mind|skull|sea of consciousness))",
    re.IGNORECASE,
)


def _strip_quoted_text(text: str) -> tuple[str, str]:
    """Split line into (outside_quotes, inside_quotes), handling split multi-line quotes."""
    inside_parts: List[str] = []

    def _collect(m: re.Match) -> str:
        inside_parts.append(m.group(0)[1:-1])
        return " "

    rem = QUOTED_SPAN_RE.sub(_collect, text)
    # Handle unclosed opening quote at end of line: `... nói: “Huynh…`
    if "“" in rem:
        before, after = rem.split("“", 1)
        inside_parts.append(after)
        rem = before
    # Handle closing quote from previous line at start of line: `lên đàn đi.” ...`
    if "”" in rem:
        before, after = rem.split("”", 1)
        inside_parts.append(before)
        rem = after
    return re.sub(r"\s+", " ", rem).strip(), " ".join(inside_parts).strip()


def _has_unclosed_quote(text: str) -> bool:
    opens = text.count("“")
    closes = text.count("”")
    if opens > closes:
        return True
    if text.count('"') % 2 == 1 and "“" not in text and "”" not in text:
        return True
    return False


def _match_char_in_text(
    zone: str,
    char_map: List[tuple],
    *,
    pick_last: bool = False,
    allow_pronouns: bool = True,
) -> str | None:
    if not zone:
        return None
    low = zone.lower()
    if KIEM_LINH_CUE_RE.search(low):
        return "kiem_linh"
    # Filter out object/meta phrases (Vietnamese & English) so addressed targets are not mistaken for the speaker
    cleaned = re.sub(
        r"\b(nhìn\s+thẳng\s+vào|ngước\s+nhìn|nhìn|về\s+phía|trước\s+mặt|bên\s+cạnh|trên\s+tóc|"
        r"vào\s+ngực|vào\s+người|vào\s+mặt|đập\s+thẳng\s+vào|bỏ\s+hẳn|hai\s+chữ|của|cho|tới|với)\s+[^,.;:!?]+",
        " ",
        low,
    )
    cleaned = re.sub(
        r"\b(?:glared\s+at|stared\s+at|looked\s+at|turned\s+to|pointed\s+at|stepped\s+toward|stepped\s+towards|"
        r"at|to|toward|towards|from|against|behind|beside|past|before|of)\s+(?:[a-z]+\s+){0,2}[a-z]+",
        " ",
        cleaned,
    )
    pronoun_set = {"nàng", "y", "hắn", "she", "he"}
    named = [(a, s) for a, s in char_map if a not in pronoun_set]
    pronouns = [(a, s) for a, s in char_map if a in pronoun_set] if allow_pronouns else []

    def _scan(text_to_scan: str, entries: List[tuple]) -> str | None:
        best_pos = -1 if pick_last else 10**9
        best_slug = None
        best_len = 0
        for alias_lower, slug in entries:
            m_iter = list(re.finditer(rf"(?<!\w){re.escape(alias_lower)}(?!\w)", text_to_scan))
            if not m_iter:
                continue
            pos = m_iter[-1].start() if pick_last else m_iter[0].start()
            if pick_last:
                if pos > best_pos or (pos == best_pos and len(alias_lower) > best_len):
                    best_pos, best_slug, best_len = pos, slug, len(alias_lower)
            else:
                if pos < best_pos or (pos == best_pos and len(alias_lower) > best_len):
                    best_pos, best_slug, best_len = pos, slug, len(alias_lower)
        return best_slug

    # Priority: named subject in cleaned clause -> pronoun subject in cleaned clause -> named anywhere -> pronoun anywhere
    return (
        _scan(cleaned, named)
        or _scan(cleaned, pronouns)
        or (_scan(low, named) if allow_pronouns else None)
        or _scan(low, pronouns)
    )


def _build_speaker_tables(characters: Dict[str, Any] | None) -> tuple[List[tuple], List[tuple], Dict[str, str]]:
    """Return (alias_map, self_pronoun_map, slug_to_label) from characters.json."""
    alias_map: List[tuple] = []
    slug_to_label: Dict[str, str] = {}
    female_slugs: set[str] = set()
    protagonist_slug: str | None = None
    for c in (characters or {}).get("characters", []):
        name = (c.get("name") or "").strip()
        if not name:
            continue
        slug = slugify(name)
        slug_to_label[slug] = name.upper()
        if c.get("role") == "protagonist" and protagonist_slug is None:
            protagonist_slug = slug
        alias_map.append((name.lower(), slug))
        for al in c.get("aliases") or []:
            al_clean = str(al).strip().lower()
            if al_clean and len(al_clean) >= 3:
                alias_map.append((al_clean, slug))
        desc = f"{c.get('desire', '')} {c.get('flaw', '')} {c.get('voice_signature', '')} {c.get('gender', '')}".lower()
        if any(k in desc for k in ("nàng", "cô nương", "sư muội", "vị hôn thê", "nữ", "female", "woman", "girl", "lady", "sister", "daughter", "she ", " her ")):
            female_slugs.add(slug)

    alias_map.sort(key=lambda x: len(x[0]), reverse=True)

    # Strictly unambiguous first-person self-pronouns from address_matrix
    AMBIGUOUS_SELF = {"ta", "tôi", "con", "ngươi", "các hạ", "muội", "huynh", "sư đệ", "sư huynh", "đệ tử"}
    pronoun_owners: Dict[str, set[str]] = {}
    for row in (characters or {}).get("address_matrix") or []:
        sp = slugify(row.get("speaker", ""))
        raw_self = str(row.get("self_pronoun", ""))
        for token in re.split(r"[/,;]+", raw_self):
            tok = token.strip().lower()
            if tok and tok not in AMBIGUOUS_SELF and len(tok) >= 3:
                pronoun_owners.setdefault(tok, set()).add(sp)
    self_pronoun_map = [
        (tok, next(iter(owners)))
        for tok, owners in pronoun_owners.items()
        if len(owners) == 1
    ]
    self_pronoun_map.sort(key=lambda x: len(x[0]), reverse=True)

    if len(female_slugs) == 1:
        only_female = next(iter(female_slugs))
        alias_map.append(("nàng", only_female))
        alias_map.append(("she", only_female))
    if protagonist_slug:
        alias_map.append(("y", protagonist_slug))
        if protagonist_slug not in female_slugs:
            alias_map.append(("he", protagonist_slug))

    return alias_map, self_pronoun_map, slug_to_label


def detect_speaker(
    text: str,
    prev_text: str,
    char_map: List[tuple],
    *,
    prev_speaker: str = "narrator",
    prev2_text: str = "",
    next_text: str = "",
    self_pronoun_map: List[tuple] | None = None,
) -> str:
    """Attribute quoted dialogue lines accurately using outside-quote cues, continuation, and address_matrix."""
    has_quote = any(q in text for q in ('"', "“", "”", "«", "»"))
    if not has_quote:
        return "narrator"

    outside_cur, inside_cur = _strip_quoted_text(text)
    outside_prev, inside_prev = _strip_quoted_text(prev_text)
    outside_prev2, _ = _strip_quoted_text(prev2_text)

    # Identify vocative listeners addressed directly inside quotes (so they are not mistaken for the speaker)
    vocative_slugs: set[str] = set()
    for seg_q in re.split(r"[.!?…]+", inside_cur):
        seg_low = seg_q.strip().lower()
        if not seg_low:
            continue
        head = seg_low.split(",", 1)[0].strip()
        for alias_lower, slug in char_map:
            if alias_lower not in ("nàng", "y", "hắn", "she", "he") and (head == alias_lower or head.startswith(alias_lower + " ")):
                vocative_slugs.add(slug)

    non_voc_map = [(a, s) for a, s in char_map if s not in vocative_slugs] or char_map

    # 1. Continuation of an unclosed quote from previous line (unless a new named character speaks outside)
    if _has_unclosed_quote(prev_text) and prev_speaker != "narrator" and not _match_char_in_text(outside_cur, non_voc_map, allow_pronouns=False):
        return prev_speaker

    # 2. Explicit speaker outside quotes in the CURRENT line (if line starts with quote, pick first subject after quote; else pick last subject before colon/quote)
    starts_with_quote = text.lstrip().startswith(('“', '"', '«'))
    spk_cur = _match_char_in_text(outside_cur, non_voc_map, pick_last=not starts_with_quote)
    if spk_cur:
        return spk_cur

    # 3. Previous line ended with ':' introducing a speaker (e.g. `Lăng Uyên trầm giọng:`)
    if prev_text.rstrip().endswith(":"):
        spk_prev_colon = _match_char_in_text(outside_prev, non_voc_map, pick_last=True)
        if spk_prev_colon:
            return spk_prev_colon

    # 4. Unambiguous self-pronoun inside the quote (e.g. `vi sư`, `bổn tọa`, `lão nô`, `bổn sứ`)
    inside_low = f" {inside_cur.lower()} "
    for pron, slug in (self_pronoun_map or []):
        if re.search(rf"(?<!\w){re.escape(pron)}(?!\w)", inside_low):
            return slug

    # 5. Standalone short opening quote followed immediately by voice/subject attribution on NEXT line
    if not outside_cur and next_text:
        outside_next, _ = _strip_quoted_text(next_text)
        if outside_next and not any(q in next_text for q in ('"', "“", "”", "«")):
            is_voice_next = bool(
                re.match(r"^(tiếng\s+\w+|giọng(\s+nói)?|lời\s+\w+|the\s+voice\s+of|a\s+voice\b)", outside_next, re.IGNORECASE)
                or re.search(r"['’]s\s+(?:voice|whisper|snarl|roar|tone)\b", outside_next, re.IGNORECASE)
            )
            if is_voice_next:
                for alias_lower, slug in non_voc_map:
                    if alias_lower not in ("nàng", "y", "hắn", "she", "he") and re.search(rf"(?<!\w){re.escape(alias_lower)}(?!\w)", outside_next.lower()):
                        return slug
            spk_next = _match_char_in_text(outside_next, non_voc_map, pick_last=False, allow_pronouns=False)
            if spk_next:
                return spk_next

    # 6. Continuation paragraph by same speaker (previous line was dialogue by same speaker and not a question)
    if prev_speaker != "narrator" and not prev_text.rstrip().endswith(("?", "?”", '?"')):
        if prev_speaker not in vocative_slugs:
            return prev_speaker

    # 7. Dialogue ping-pong reply: previous line asked a question addressing character X inside quotes
    if prev_text.rstrip().endswith(("?", "?”", '?"')) and inside_prev:
        addressed = _match_char_in_text(inside_prev, char_map, pick_last=True, allow_pronouns=False)
        if addressed and addressed != prev_speaker:
            return addressed

    # 8. Subject of previous narration line (excluding object phrases like `vào ngực Thẩm Tịch`); if prev used `ông/lão/hắn`, check prev2_text
    spk_prev_subj = _match_char_in_text(outside_prev, non_voc_map, pick_last=True, allow_pronouns=False)
    if spk_prev_subj:
        return spk_prev_subj
    if outside_prev2:
        spk_prev2 = _match_char_in_text(outside_prev2, non_voc_map, pick_last=True, allow_pronouns=False)
        if spk_prev2:
            return spk_prev2

    spk_prev = _match_char_in_text(outside_prev, non_voc_map, pick_last=True)
    if spk_prev:
        return spk_prev

    return "narrator"


def split_prose_to_lines(
    prose: str,
    characters: Dict[str, Any] | None = None,
    max_chars: int = 160,
    mode: str = "full",
) -> List[Dict[str, Any]]:
    """
    Deterministically splits committed chapter prose into narration-ready lines for lines.json.
    Zero LLM tokens spent rewriting the novel:
      - full (default): preserves 100% of written prose & dialogue (~12-18 min per 2.5k-word chapter)
      - standard:       ~55-65 lines (~5-8 min), prioritizing dialogue & key beats
      - shorts:         ~14-18 lines (~1-1.5 min) for vertical teasers
    """
    char_map, self_pronoun_map, _ = _build_speaker_tables(characters)

    raw_chunks: List[Dict[str, Any]] = []
    idx = 1

    # Strip leading markdown H1/H2 chapter heading
    body = re.sub(r"^\s*#{1,3}\s+.*\n+", "", prose.strip(), count=1)
    # Split into paragraphs; treat '---' / '***' as scene breaks
    raw_blocks = re.split(r"\n\s*\n", body)
    pending_scene_break = False

    for block in raw_blocks:
        clean = block.strip()
        if not clean:
            continue
        if re.fullmatch(r"[-*_]{3,}", clean):
            pending_scene_break = True
            continue

        # Remove basic markdown emphasis
        clean = re.sub(r"[*_`]+", "", clean)
        clean = re.sub(r"\s+", " ", clean).strip()

        # Split long paragraphs into natural spoken sentences
        sentences = re.split(r"(?<=[.!?…\"”»])\s+", clean)
        buf = ""
        for s in sentences:
            s = s.strip()
            if not s:
                continue
            if buf and len(buf) + 1 + len(s) > max_chars:
                entry: Dict[str, Any] = {"id": f"{idx:03d}", "text": buf}
                if pending_scene_break:
                    entry["brk"] = 2
                    pending_scene_break = False
                raw_chunks.append(entry)
                idx += 1
                buf = s
            else:
                buf = f"{buf} {s}".strip() if buf else s
        if buf:
            entry = {"id": f"{idx:03d}", "text": buf}
            if pending_scene_break:
                entry["brk"] = 2
                pending_scene_break = False
            raw_chunks.append(entry)
            idx += 1

    lines_out: List[Dict[str, Any]] = []
    prev_text = ""
    prev2_text = ""
    prev_speaker = "narrator"
    for i, item in enumerate(raw_chunks):
        next_text = raw_chunks[i + 1]["text"] if i + 1 < len(raw_chunks) else ""
        spk = detect_speaker(
            item["text"],
            prev_text,
            char_map,
            prev_speaker=prev_speaker,
            prev2_text=prev2_text,
            next_text=next_text,
            self_pronoun_map=self_pronoun_map,
        )
        out_item: Dict[str, Any] = {"id": item["id"], "speaker": spk, "text": item["text"]}
        if "brk" in item:
            out_item["brk"] = item["brk"]
        lines_out.append(out_item)
        prev2_text = prev_text
        prev_text = item["text"]
        prev_speaker = spk

    target_caps = {"full": None, "standard": 60, "shorts": 16}
    cap = target_caps.get(mode)
    if cap and len(lines_out) > cap:
        # Keep opening, closing, scene-break openings, and dialogue evenly sampled up to cap
        must_keep = {0, len(lines_out) - 1}
        for i, item in enumerate(lines_out):
            if item.get("brk") == 2 or item.get("speaker") != "narrator":
                must_keep.add(i)
        if len(must_keep) <= cap:
            remaining = [i for i in range(len(lines_out)) if i not in must_keep]
            need = cap - len(must_keep)
            step = max(1, len(remaining) / max(1, need))
            picked = must_keep | {remaining[min(len(remaining) - 1, int(k * step))] for k in range(need)}
        else:
            ordered = sorted(must_keep)
            step = len(ordered) / cap
            picked = {ordered[min(len(ordered) - 1, int(k * step))] for k in range(cap)}
        selected = [lines_out[i] for i in sorted(picked)]
        for new_idx, item in enumerate(selected, start=1):
            item["id"] = f"{new_idx:03d}"
        return selected

    return lines_out


def build_dossier(
    novel: Dict[str, Any],
    world: Dict[str, Any],
    characters: Dict[str, Any],
    present_names: List[str],
) -> str:
    all_chars = characters.get("characters", [])
    present_set = {n.strip().lower() for n in present_names if n.strip()}
    selected = [
        c for c in all_chars
        if not present_set or c.get("name", "").strip().lower() in present_set
    ] or all_chars

    md: List[str] = [
        f"# Character Dossier — {novel.get('title', 'Untitled')}",
        "",
        f"- **Language:** `{novel.get('language', 'vi')}`",
        f"- **Genre / Tone:** {novel.get('genre', '')} — {novel.get('tone', '')}",
        f"- **Setting:** {world.get('setting_summary', '')}",
        "",
        "## Cast in This Episode",
        "",
    ]

    for c in selected:
        name = c.get("name", "Unknown")
        slug = slugify(name)
        md.append(f"### {name} (`refs/{slug}.png`)")
        md.append(f"- **Role:** {c.get('role', 'supporting')}")
        if c.get("age"):
            md.append(f"- **Age:** {c['age']}")
        if c.get("desire"):
            md.append(f"- **Desire:** {c['desire']}")
        if c.get("flaw"):
            md.append(f"- **Flaw:** {c['flaw']}")
        if c.get("voice_signature"):
            md.append(f"- **Voice:** {c['voice_signature']}")
        status = c.get("current_status") or {}
        if status:
            md.append(f"- **Current Status:** {json.dumps(status, ensure_ascii=False)}")
        md.append("- **Visual Signature (to approve):** _[Fill hair/hat, outfit, 1 signature prop]_")
        md.append("")

    matrix = characters.get("address_matrix") or []
    if matrix:
        md.append("## Vietnamese Xưng Hô Reference")
        md.append("")
        md.append("| Speaker | Listener | Tự xưng | Gọi đối phương | Bối cảnh |")
        md.append("| :--- | :--- | :--- | :--- | :--- |")
        for row in matrix:
            md.append(
                f"| {row.get('speaker', '')} | {row.get('listener', '')} | "
                f"{row.get('self_pronoun', '')} | {row.get('target_pronoun', '')} | "
                f"{row.get('context', '')} |"
            )
        md.append("")

    return "\n".join(md)


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert an ainovel chapter into a motion-comic-film project")
    parser.add_argument("novel_dir", help="Path to ainovel project directory")
    parser.add_argument("--chapter", type=int, required=True, help="Chapter number to adapt")
    parser.add_argument("--out", default=None, help="Output film project directory (default: <novel_dir>/motion_comics/ch_NNN)")
    parser.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"], help="Video aspect ratio (default: 16:9 widescreen for YouTube long-form)")
    parser.add_argument("--mode", default="full", choices=["full", "standard", "shorts"], help="Adaptation length: full (default, 100%% of written chapter, 0 LLM rewrite), standard (~5-8 min), shorts (~1-1.5 min)")
    parser.add_argument("--lines-per-shot", type=int, default=1, help="Initial lines grouped per storyboard shot (default 1 for 5-6s snappy pacing)")
    parser.add_argument("--force", action="store_true", help="Overwrite existing lines.json / prompts.json")
    args = parser.parse_args()

    novel_root = Path(args.novel_dir).expanduser().resolve()
    # Support both <series>/01_novel/ and legacy <series>/ root
    if (novel_root / "01_novel" / "novel.json").exists():
        series_root = novel_root
        novel_root = novel_root / "01_novel"
    elif novel_root.name == "01_novel":
        series_root = novel_root.parent
    else:
        series_root = novel_root

    ch_id = f"ch_{args.chapter:03d}"
    ep_id = f"ep_{args.chapter:03d}"
    ch_file = novel_root / "chapters" / f"{ch_id}.md"
    if not ch_file.exists():
        raise SystemExit(f"Committed chapter not found: {ch_file}")

    novel = read_json(novel_root / "novel.json", {})
    world = read_json(novel_root / "world.json", {})
    characters = read_json(novel_root / "characters.json", {})
    ch_sum = read_json(novel_root / "summaries/chapters" / f"{ch_id}.json", {})

    skill_root = Path(__file__).resolve().parent.parent
    cast_dir = series_root / "02_cast"
    refs_dir = cast_dir / "refs"
    locations_dir = cast_dir / "locations"
    props_dir = cast_dir / "props"
    film_dir = Path(args.out).expanduser().resolve() if args.out else (series_root / "03_episodes" / ep_id)

    for d in (
        refs_dir,
        locations_dir,
        props_dir,
        cast_dir / "brand",
        film_dir / "script",
        film_dir / "media" / "img",
        film_dir / "media" / "thumbnails",
        film_dir / "media" / "voice",
        film_dir / "media" / "sfx",
        film_dir / ".build" / "hi",
        film_dir / ".build" / "out",
        film_dir / ".build" / "hyperframes",
    ):
        d.mkdir(parents=True, exist_ok=True)

    # Copy stage renderer into hidden .build/
    stage_dst = film_dir / ".build" / "index.html"
    if not stage_dst.exists():
        shutil.copy(skill_root / "stage" / "index.html", stage_dst)
    fonts_dst = film_dir / ".build" / "fonts.css"
    if not fonts_dst.exists():
        fonts_dst.write_text("/* optional: @font-face rules for project.json \"font\" and \"titleFont\" */\n", encoding="utf-8")

    # Project config -> script/project.json
    lang = str(novel.get("language", "vi")).strip().lower()
    is_vi = lang == "vi"
    _, _, speaker_labels = _build_speaker_tables(characters)
    if is_vi:
        speaker_labels.setdefault("kiem_linh", "KIẾM LINH")
    else:
        speaker_labels.setdefault("kiem_linh", "ANCIENT VOICE")
    size = [1080, 1920] if args.aspect == "9:16" else [1920, 1080]
    ch_title = ch_sum.get("title") or (f"Chương {args.chapter}" if is_vi else f"Chapter {args.chapter}")
    film_title = f"{novel.get('title', 'UNTITLED')} — {ch_title}"
    proj_cfg = {
        "title": film_title,
        "size": size,
        "aspect": args.aspect,
        "language": lang,
        "source_novel": str(novel_root),
        "source_chapter": args.chapter,
        "endCard": [novel.get("title", "AI Novel Studio"), ch_title],
        "titleAt": None,
        "boil": 0.9,
        "speakerLabels": speaker_labels,
    }
    (film_dir / "script" / "project.json").write_text(json.dumps(proj_cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Narration lines -> script/lines.json (zero-token direct prose conversion)
    prose = ch_file.read_text(encoding="utf-8")
    lines = split_prose_to_lines(prose, characters=characters, mode=args.mode)
    lines_path = film_dir / "script" / "lines.json"
    if args.force or not lines_path.exists():
        lines_path.write_text(json.dumps(lines, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Shared Character Dossier -> 02_cast/CHARACTER-DOSSIER.md
    present_chars = ch_sum.get("characters_present", [])
    dossier_md = build_dossier(novel, world, characters, present_chars)
    dossier_path = cast_dir / "CHARACTER-DOSSIER.md"
    if args.force or not dossier_path.exists():
        dossier_path.write_text(dossier_md, encoding="utf-8")

    # Starter prompts.json & shots.json -> script/
    ref_list = [f"../../02_cast/refs/{slugify(name)}.jpg" for name in present_chars[:3]]
    aspect_label = "Vertical 9:16" if args.aspect == "9:16" else "Widescreen 16:9"
    shots_prompts: List[Dict[str, Any]] = []
    shots_timeline: List[Dict[str, Any]] = []
    step = max(1, args.lines_per_shot)
    for s_idx, i in enumerate(range(0, len(lines), step), start=1):
        chunk = lines[i : i + step]
        if not chunk:
            continue
        shot_name = f"s{s_idx:02d}"
        excerpt = " ".join(x["text"] for x in chunk)
        shots_prompts.append({
            "name": shot_name,
            "line": chunk[0]["id"],
            "refs": ref_list,
            "scene": f"[Refine visual beat from narration] {excerpt}",
            "motion_type": "still",
        })
        shots_timeline.append({
            "img": shot_name,
            "line": chunk[0]["id"],
            "kb": [0.5, 0.50, 1.0, 0.5, 0.42, 1.15] if s_idx % 2 == 1 else [0.52, 0.46, 1.12, 0.48, 0.46, 1.0],
        })

    prompts_data = {
        "style": (
            f"{aspect_label} motion-comic illustration, consistent style with reference image(s): "
            "clean expressive ink outlines, cinematic lighting, rich atmospheric depth. "
            "Keep exact face, hair, and outfit of each referenced character. "
            "Keep main subject in the upper two thirds; lower fifth calm and dark for subtitles. "
            "No text, no speech bubbles, no letters, no watermark.\nScene: "
        ),
        "edit": (
            "Edit the reference image. Keep EXACTLY the same composition, camera, characters, clothes, "
            "drawing style, background and lighting. Change ONLY this: "
        ),
        "media_backends": {
            "default_image": "antigravity_image_generator",
            "optional_batch_and_video": ["flow2api", "dreamina-canvas-cli"],
        },
        "shots": shots_prompts,
        "variants": [],
    }
    prompts_path = film_dir / "script" / "prompts.json"
    if args.force or not prompts_path.exists():
        prompts_path.write_text(json.dumps(prompts_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    shots_path = film_dir / "script" / "shots.json"
    if args.force or not shots_path.exists():
        shots_path.write_text(json.dumps(shots_timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Shared voices.json -> 02_cast/voices.json (language-aware single cohesive narrator default; opt into multi-voice via voice_mode: "multi")
    voices_path = cast_dir / "voices.json"
    if args.force or not voices_path.exists():
        voices_default = {
            "voice_mode": "single",
            "default_speaker": "narrator",
            "speakers": {
                "narrator": (
                    {"vieneu_voice": "Ngọc Huyền", "edge_voice": "vi-VN-NamMinhNeural"}
                    if is_vi
                    else {
                        "kokoro_voice": "bm_george",
                        "kokoro_speed": 0.94,
                        "kokoro_lang": "en-gb",
                        "edge_voice": "en-US-AndrewMultilingualNeural",
                        "edge_rate": "-4%",
                        "qwen_prompt": "Deep calm atmospheric dark fantasy storyteller",
                        "macos_voice": "Daniel",
                    }
                ),
            },
        }
        voices_path.write_text(json.dumps(voices_default, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "ok": True,
        "series_root": str(series_root),
        "cast_dir": str(cast_dir),
        "film_dir": str(film_dir),
        "chapter": args.chapter,
        "title": film_title,
        "lines_count": len(lines),
        "initial_shots_count": len(shots_prompts),
        "characters_detected": present_chars,
        "next_steps": [
            "1. Generate Cast References into 02_cast/refs/<slug>.jpg FIRST and run studio_board.py for user approval.",
            "2. Tighten script/lines.json & script/prompts.json, then generate 1 unique image every 5-7s into media/img/.",
            "3. Run tts_generate.py (VieNeu-TTS default) -> sfx_generate.py -> timeline.py -> prep_images.py -> render.mjs -> mix.py -> film.mp4.",
            "4. Run studio_board.py again to refresh STUDIO_BOARD.html.",
        ],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
