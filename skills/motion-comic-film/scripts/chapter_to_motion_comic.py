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


def detect_speaker(text: str, prev_text: str, char_map: List[tuple]) -> str:
    """Heuristically attribute quoted dialogue lines to a character slug without LLM tokens."""
    has_quote = any(q in text for q in ('"', "“", "”", "«"))
    if not has_quote:
        return "narrator"
    search_zone = f"{prev_text} {text}".lower()
    for name_lower, slug in char_map:
        if name_lower in search_zone:
            return slug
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
    char_map: List[tuple] = []
    for c in (characters or {}).get("characters", []):
        name = (c.get("name") or "").strip()
        if name:
            char_map.append((name.lower(), slugify(name)))
    char_map.sort(key=lambda x: len(x[0]), reverse=True)

    lines_out: List[Dict[str, Any]] = []
    idx = 1

    # Strip leading markdown H1/H2 chapter heading
    body = re.sub(r"^\s*#{1,3}\s+.*\n+", "", prose.strip(), count=1)
    # Split into paragraphs; treat '---' / '***' as scene breaks
    raw_blocks = re.split(r"\n\s*\n", body)
    pending_scene_break = False
    prev_text = ""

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
                entry: Dict[str, Any] = {
                    "id": f"{idx:03d}",
                    "speaker": detect_speaker(buf, prev_text, char_map),
                    "text": buf,
                }
                if pending_scene_break:
                    entry["brk"] = 2
                    pending_scene_break = False
                lines_out.append(entry)
                prev_text = buf
                idx += 1
                buf = s
            else:
                buf = f"{buf} {s}".strip() if buf else s
        if buf:
            entry = {
                "id": f"{idx:03d}",
                "speaker": detect_speaker(buf, prev_text, char_map),
                "text": buf,
            }
            if pending_scene_break:
                entry["brk"] = 2
                pending_scene_break = False
            lines_out.append(entry)
            prev_text = buf
            idx += 1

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
    parser.add_argument("--aspect", default="9:16", choices=["9:16", "16:9"], help="Video aspect ratio")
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
        film_dir / "script",
        film_dir / "media" / "img",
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
    size = [1080, 1920] if args.aspect == "9:16" else [1920, 1080]
    ch_title = ch_sum.get("title") or f"Chapter {args.chapter}"
    film_title = f"{novel.get('title', 'UNTITLED')} — {ch_title}"
    proj_cfg = {
        "title": film_title,
        "size": size,
        "aspect": args.aspect,
        "language": novel.get("language", "vi"),
        "source_novel": str(novel_root),
        "source_chapter": args.chapter,
        "endCard": [novel.get("title", "AI Novel Studio"), ch_title],
        "titleAt": None,
        "boil": 0.9,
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

    # Shared voices.json -> 02_cast/voices.json (VieNeu-TTS priority for Vietnamese)
    voices_path = cast_dir / "voices.json"
    if args.force or not voices_path.exists():
        is_vi = novel.get("language", "vi") == "vi"
        voices_default = {
            "default_speaker": "narrator",
            "speakers": {
                "narrator": {"vieneu_voice": "Ngọc Huyền"} if is_vi else {"qwen_prompt": "Calm atmospheric storyteller"},
                "male_lead": {"vieneu_voice": "Thiện Minh"} if is_vi else {"qwen_prompt": "Young resolute male"},
                "female_lead": {"vieneu_voice": "Ngọc Huyền"} if is_vi else {"qwen_prompt": "Expressive female lead"},
                "antagonist": {"vieneu_voice": "Đức Trí"} if is_vi else {"qwen_prompt": "Deep cold authoritative male"},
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
