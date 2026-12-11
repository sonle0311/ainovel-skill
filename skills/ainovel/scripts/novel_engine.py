#!/usr/bin/env python3
"""
ainovel Deterministic Engine — Cross-Agent Filesystem Fact Layer & Context Router.
Ported from the architectural philosophy of voocel/ainovel-cli:
  "Deterministic fact layer, autonomous semantic layer."

Zero third-party dependencies (Python 3.9+ stdlib only).
Supports atomic JSON/Markdown writes, step-level checkpoints, rolling arc routing,
3-tier adaptive context compression, 4-dimension historical chapter recommendation,
Vietnamese xưng hô (address matrix) injection, evidence-based 7-dimension review
validation, user steering triage, and full manuscript export.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Atomic I/O & Helpers
# ---------------------------------------------------------------------------

def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def atomic_write_text(path: Path, content: str) -> None:
    """Atomic write: write temp file in same directory -> flush -> fsync -> os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, data: Any) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def append_jsonl(path: Path, record: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)
        f.flush()
        os.fsync(f.fileno())


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def chapter_id(n: int) -> str:
    return f"ch_{n:03d}"


def count_words(text: str, lang: str = "en") -> int:
    """Word counter supporting Vietnamese (space-delimited syllables/words) and English."""
    cleaned = re.sub(r"[#*_`>\[\]()—–-]+", " ", text)
    tokens = [t for t in cleaned.split() if any(c.isalnum() for c in t)]
    return len(tokens)


def normalize_project(project_dir: str) -> Path:
    p = Path(project_dir).expanduser().resolve()
    return p


def _normalize_quote_text(text: str) -> str:
    """Normalize Unicode (NFC), smart quotes, and whitespace for verbatim quote verification."""
    norm = unicodedata.normalize("NFC", text)
    norm = (
        norm.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )
    return re.sub(r"\s+", " ", norm).strip()


# ---------------------------------------------------------------------------
# English Prose Quality & Language Purity Checker (style-english.md)
# ---------------------------------------------------------------------------

VIETNAMESE_DIACRITIC_RE = re.compile(
    r"[ăâđêôơưĂÂĐÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
    r"ÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ]"
)

ENGLISH_AI_SLOP_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("shiver ran down spine", re.compile(r"\ba shiver ran down (?:his|her|their|my) spine\b", re.IGNORECASE)),
    ("breath didn't know holding", re.compile(r"\bbreath (?:he|she|they|i) didn['’]t know (?:he|she|they|i) (?:was|were) holding\b", re.IGNORECASE)),
    ("a testament to", re.compile(r"\ba testament to\b", re.IGNORECASE)),
    ("a symphony of", re.compile(r"\ba symphony of\b", re.IGNORECASE)),
    ("palpable tension", re.compile(r"\bpalpable tension\b", re.IGNORECASE)),
    ("eyes widened in shock", re.compile(r"\beyes widened in shock\b", re.IGNORECASE)),
    ("knuckles turned white", re.compile(r"\bknuckles turned white\b", re.IGNORECASE)),
    ("a predatory smile", re.compile(r"\ba predatory smile\b", re.IGNORECASE)),
    ("little did X know", re.compile(r"\blittle did (?:he|she|they) know\b", re.IGNORECASE)),
    ("the air was thick with", re.compile(r"\bthe air was thick with\b", re.IGNORECASE)),
    ("tapestry", re.compile(r"\btapestry\b", re.IGNORECASE)),
    ("delve", re.compile(r"\bdelve(?:d|s|ing)?\b", re.IGNORECASE)),
    ("beacon", re.compile(r"\bbeacon\b", re.IGNORECASE)),
    ("ethereal", re.compile(r"\bethereal\b", re.IGNORECASE)),
    ("nothing would ever be the same", re.compile(r"\bnothing would ever be the same\b", re.IGNORECASE)),
]

ENGLISH_FILTER_WORD_RE = re.compile(
    r"\b(?:he|she|they|i)\s+(?:saw|felt|noticed|realized|heard|watched|sensed)\s+(?:that\b|the\b|a\b|his\b|her\b)",
    re.IGNORECASE,
)

ENGLISH_ANTITHESIS_RE = re.compile(
    r"\b(?:it wasn['’]t just|not\s+just\s+\w+[^.!?]{0,40}(?:—|--|,\s*but\s+)|not\s+\w+,\s*but\s+)",
    re.IGNORECASE,
)


def check_english_prose(prose: str) -> Dict[str, Any]:
    """Deterministic English quality & purity check aligned with style-english.md."""
    lines = prose.splitlines()
    vietnamese_leaks: List[Dict[str, Any]] = []
    ai_slop_hits: List[Dict[str, Any]] = []
    filter_word_hits: List[Dict[str, Any]] = []
    antithesis_hits: List[Dict[str, Any]] = []
    unbalanced_quote_lines: List[Dict[str, Any]] = []

    for lineno, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line:
            continue
        if VIETNAMESE_DIACRITIC_RE.search(line):
            vietnamese_leaks.append({"line": lineno, "excerpt": line[:120]})
        for label, pat in ENGLISH_AI_SLOP_PATTERNS:
            if pat.search(line):
                ai_slop_hits.append({"line": lineno, "pattern": label, "excerpt": line[:120]})
        for m in ENGLISH_FILTER_WORD_RE.finditer(line):
            filter_word_hits.append({"line": lineno, "match": m.group(0), "excerpt": line[:120]})
        if ENGLISH_ANTITHESIS_RE.search(line):
            antithesis_hits.append({"line": lineno, "excerpt": line[:120]})

        # Check unmatched quotation marks on a paragraph line (excluding contractions/apostrophes)
        smart_delta = line.count("\u201c") - line.count("\u201d")
        straight_odd = (line.count('"') % 2 == 1) and ("\u201c" not in line and "\u201d" not in line)
        if smart_delta != 0 or straight_odd:
            unbalanced_quote_lines.append({"line": lineno, "excerpt": line[:120]})

    wc = count_words(prose, "en")
    warnings: List[str] = []
    errors: List[str] = []
    if vietnamese_leaks:
        errors.append(f"Found {len(vietnamese_leaks)} line(s) containing Vietnamese diacritics in English prose.")
    if ai_slop_hits:
        patterns = sorted({h["pattern"] for h in ai_slop_hits})
        warnings.append(f"Found {len(ai_slop_hits)} English AI-slop cliché hit(s): {', '.join(patterns[:6])}.")
    if len(filter_word_hits) > max(4, wc // 400):
        warnings.append(f"High filter-word density ({len(filter_word_hits)} hits in {wc} words); tighten psychic distance.")
    if len(antithesis_hits) > 2:
        warnings.append(f"Overused 'Not X, but Y' antithesis cadence ({len(antithesis_hits)} times; style guide limit is 1-2/chapter).")
    if unbalanced_quote_lines:
        warnings.append(f"Found {len(unbalanced_quote_lines)} line(s) with unbalanced quotes (may affect TTS speaker attribution).")

    return {
        "ok": len(errors) == 0,
        "language": "en",
        "word_count": wc,
        "errors": errors,
        "warnings": warnings,
        "vietnamese_leaks": vietnamese_leaks[:20],
        "ai_slop_hits": ai_slop_hits[:20],
        "filter_word_hits": filter_word_hits[:20],
        "antithesis_hits": antithesis_hits[:20],
        "unbalanced_quote_lines": unbalanced_quote_lines[:20],
    }


REQUIRED_REVIEW_DIMS = [
    "setting_consistency",
    "character_behavior",
    "pacing",
    "narrative_coherence",
    "foreshadowing",
    "hooks",
    "aesthetic_quality",
]


def evaluate_review_verdict(review: Dict[str, Any], novel: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically compute review scores and PASS/REVISE verdict against review_policy."""
    dims = review.get("dimensions")
    if not isinstance(dims, dict):
        raise ValueError("Review JSON missing 'dimensions' object.")
    missing_dims = [d for d in REQUIRED_REVIEW_DIMS if d not in dims]
    if missing_dims:
        raise ValueError(f"Review JSON missing required dimensions: {missing_dims}")

    policy = novel.get("review_policy") or {}
    min_pass = float(policy.get("min_pass_score", 7.5))
    min_dim_pass = float(policy.get("min_dim_score", 6.0))
    block_high = bool(policy.get("block_pass_on_high_severity", True))

    scores: List[float] = []
    for d in REQUIRED_REVIEW_DIMS:
        dim_obj = dims.get(d)
        if not isinstance(dim_obj, dict) or "score" not in dim_obj:
            raise ValueError(f"Review JSON dimension '{d}' is missing a numeric 'score'.")
        try:
            sc = float(dim_obj["score"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Review JSON dimension '{d}' has non-numeric score: {dim_obj['score']!r}") from exc
        if math.isnan(sc) or not (0.0 <= sc <= 10.0):
            raise ValueError(f"Review JSON dimension '{d}' score out of range [0, 10]: {sc}")
        scores.append(sc)

    high_severity_issues = 0
    for dim_val in dims.values():
        if not isinstance(dim_val, dict):
            continue
        for issue in dim_val.get("issues") or []:
            if isinstance(issue, dict) and str(issue.get("severity", "")).strip().lower() == "high":
                high_severity_issues += 1

    overall = round(sum(scores) / len(scores), 2)
    min_dim_score = min(scores)
    failure_reasons: List[str] = []
    if overall < min_pass:
        failure_reasons.append(f"overall_score {overall} < min_pass_score {min_pass}")
    if min_dim_score < min_dim_pass:
        failure_reasons.append(f"min_dim_score {min_dim_score} < min_dim_score threshold {min_dim_pass}")
    if block_high and high_severity_issues > 0:
        failure_reasons.append(f"{high_severity_issues} unresolved high-severity issue(s)")

    return {
        "overall_score": overall,
        "min_dim_score": min_dim_score,
        "high_severity_issues": high_severity_issues,
        "computed_verdict": "PASS" if not failure_reasons else "REVISE",
        "failure_reasons": failure_reasons,
    }


def is_review_passed(review: Any, novel: Dict[str, Any]) -> bool:
    """Return True only if review passed engine thresholds (or has an auditable override reason)."""
    if not isinstance(review, dict):
        return False
    if review.get("verdict") != "PASS":
        return False
    override = review.get("verdict_override")
    if isinstance(override, dict) and str(override.get("reason", "")).strip():
        return True
    try:
        ev = evaluate_review_verdict(review, novel)
    except ValueError:
        return False
    if ev["computed_verdict"] != "PASS":
        return False
    require_evidence = bool((novel.get("review_policy") or {}).get("require_textual_evidence", True))
    if require_evidence and review.get("unverified_quotes"):
        return False
    return True


def invalidate_summaries_for_chapter(root: Path, outline: Dict[str, Any], ch_num: int) -> List[str]:
    """Mark any existing arc/volume summaries covering ch_num as stale when ch_num is updated."""
    vol, arc = find_arc_containing(outline, ch_num)
    invalidated: List[str] = []
    now = utc_now()

    if vol and arc:
        arc_id = f"vol_{vol.get('volume', 1):02d}_arc_{arc.get('arc', 1):02d}"
        arc_path = root / "summaries/arcs" / f"{arc_id}.json"
        if arc_path.exists():
            arc_data = read_json(arc_path)
            if isinstance(arc_data, dict):
                stale_chs = sorted(set(arc_data.get("stale_chapters", [])) | {ch_num})
                arc_data["stale"] = True
                arc_data["stale_chapters"] = stale_chs
                arc_data["stale_at"] = now
                arc_data["stale_reason"] = f"Source chapter {ch_num} updated at {now}; arc summary must be refreshed."
                atomic_write_json(arc_path, arc_data)
                invalidated.append(arc_id)
                append_jsonl(root / "meta/checkpoints.jsonl", {
                    "ts": now,
                    "event": "ARC_SUMMARY_STALE",
                    "chapter": ch_num,
                    "arc_id": arc_id,
                    "status": "ok",
                    "note": arc_data["stale_reason"],
                })

    if vol:
        vol_id = f"vol_{vol.get('volume', 1):02d}"
        vol_path = root / "summaries/volumes" / f"{vol_id}.json"
        if vol_path.exists():
            vol_data = read_json(vol_path)
            if isinstance(vol_data, dict):
                stale_chs = sorted(set(vol_data.get("stale_chapters", [])) | {ch_num})
                vol_data["stale"] = True
                vol_data["stale_chapters"] = stale_chs
                vol_data["stale_at"] = now
                vol_data["stale_reason"] = f"Source chapter {ch_num} updated at {now}; volume summary must be refreshed."
                atomic_write_json(vol_path, vol_data)
                invalidated.append(vol_id)

    return invalidated


# ---------------------------------------------------------------------------
# Project Initialization
# ---------------------------------------------------------------------------

def cmd_init(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    if (root / "novel.json").exists() and not args.force:
        print(json.dumps({
            "ok": False,
            "error": f"Project already exists at {root}. Use --force to reinitialize."
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    for sub in [
        "meta",
        "chapters",
        "drafts",
        "summaries/chapters",
        "summaries/arcs",
        "summaries/volumes",
        "reviews",
        "exports",
    ]:
        (root / sub).mkdir(parents=True, exist_ok=True)

    lang = args.lang.lower()
    if lang not in ("vi", "en"):
        raise SystemExit("--lang must be 'vi' or 'en'")

    default_words = args.words_per_chapter or (2500 if lang == "vi" else 2800)
    default_pov = args.pov or ("Ngôi thứ ba hạn chế (Close Third-Person)" if lang == "vi" else "Close Third-Person")

    novel_cfg = {
        "schema_version": "1.0",
        "title": args.title,
        "premise": args.premise,
        "language": lang,
        "genre": args.genre,
        "tone": args.tone or ("giàu hình ảnh, tiết tấu chắc, giàu cảm xúc" if lang == "vi" else "vivid, grounded, high-tension, character-driven"),
        "pov": default_pov,
        "tense": args.tense or ("tự nhiên tiếng Việt" if lang == "vi" else "past"),
        "target_chapters": args.target_chapters,
        "words_per_chapter": {
            "min": int(default_words * 0.75),
            "target": default_words,
            "max": int(default_words * 1.4),
        },
        "review_policy": {
            "min_pass_score": 7.5,
            "max_revisions_per_chapter": 2,
            "require_textual_evidence": True,
        },
        "created_at": utc_now(),
    }

    world_data = {
        "logline": args.premise,
        "setting_summary": "",
        "rules_and_systems": [],
        "locations": [],
        "factions": [],
        "timeline": [],
        "glossary": [],
    }

    characters_data = {
        "characters": [],
        "relationships": [],
        "address_matrix": [] if lang == "vi" else None,
        "_note_vi": "Mỗi cặp nhân vật nên có self_pronoun (tự xưng), target_pronoun (gọi đối phương), context (bối cảnh/cảm xúc) để tránh loạn xưng hô." if lang == "vi" else None,
    }
    characters_data = {k: v for k, v in characters_data.items() if v is not None}

    outline_data = {
        "compass": {
            "central_conflict": "",
            "theme": "",
            "ending_direction": "",
            "milestones": [],
        },
        "volumes": [],
    }

    foreshadow_data = {
        "items": []
    }

    progress_data = {
        "phase": "INIT",
        "current_volume": 1,
        "current_arc": 1,
        "current_chapter": 1,
        "chapter_step": "NONE",
        "revision_count": 0,
        "committed_chapters": [],
        "pending_steer": None,
        "updated_at": utc_now(),
    }

    atomic_write_json(root / "novel.json", novel_cfg)
    atomic_write_json(root / "world.json", world_data)
    atomic_write_json(root / "characters.json", characters_data)
    atomic_write_json(root / "outline.json", outline_data)
    atomic_write_json(root / "foreshadow.json", foreshadow_data)
    atomic_write_json(root / "meta/progress.json", progress_data)
    append_jsonl(root / "meta/checkpoints.jsonl", {
        "ts": utc_now(),
        "event": "INIT",
        "chapter": 0,
        "status": "ok",
        "note": f"Initialized novel '{args.title}' ({lang})",
    })

    print(json.dumps({
        "ok": True,
        "project": str(root),
        "language": lang,
        "next_action": "ARCHITECT_INIT",
        "message": "Project initialized. Next step: invoke Architect to populate world.json, characters.json, and outline.json (Volume 1-2 skeleton + Arc 1 detailed chapter cards).",
    }, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Outline Helpers & Deterministic State Machine Router
# ---------------------------------------------------------------------------

def find_chapter_card(outline: Dict[str, Any], chapter_num: int) -> Tuple[Optional[Dict], Optional[Dict], Optional[Dict]]:
    """Returns (volume, arc, chapter_card) for a given chapter number."""
    for vol in outline.get("volumes", []):
        for arc in vol.get("arcs", []):
            for ch in arc.get("chapters", []):
                if ch.get("chapter") == chapter_num:
                    return vol, arc, ch
    return None, None, None


def find_arc_containing(outline: Dict[str, Any], chapter_num: int) -> Tuple[Optional[Dict], Optional[Dict]]:
    for vol in outline.get("volumes", []):
        for arc in vol.get("arcs", []):
            ch_range = arc.get("chapter_range")
            if isinstance(ch_range, list) and len(ch_range) == 2:
                if ch_range[0] <= chapter_num <= ch_range[1]:
                    return vol, arc
            for ch in arc.get("chapters", []):
                if ch.get("chapter") == chapter_num:
                    return vol, arc
    return None, None


def compute_route(root: Path) -> Dict[str, Any]:
    """Deterministic router: inspects filesystem fact layer and decides exact next step."""
    novel = read_json(root / "novel.json")
    if not novel:
        return {"ok": False, "error": f"No novel.json found in {root}"}

    progress = read_json(root / "meta/progress.json", {})
    outline = read_json(root / "outline.json", {})
    world = read_json(root / "world.json", {})
    characters = read_json(root / "characters.json", {})
    foreshadow = read_json(root / "foreshadow.json", {"items": []})

    committed = sorted(set(progress.get("committed_chapters", [])))
    target_chapters = novel.get("target_chapters", 100)
    cur_ch = progress.get("current_chapter", (committed[-1] + 1) if committed else 1)

    # 1. Pending user steer takes top priority -> Arbiter triage
    if progress.get("pending_steer"):
        return {
            "ok": True,
            "next_action": "ARBITER_STEER",
            "role": "Arbiter",
            "chapter": cur_ch,
            "pending_steer": progress["pending_steer"],
            "reason": "User intervention pending triage before continuing generation.",
        }

    # 2. Initial worldbuilding / outline check
    volumes = outline.get("volumes", [])
    if not volumes or not world.get("setting_summary") or not characters.get("characters"):
        return {
            "ok": True,
            "next_action": "ARCHITECT_INIT",
            "role": "Architect",
            "chapter": 1,
            "reason": "World, characters, or initial rolling outline (Compass + Arc 1) is incomplete.",
        }

    # 3. Current chapter review/revision/advance gate (MUST run before Arc summary!)
    ch_file = root / "chapters" / f"{chapter_id(cur_ch)}.md"
    sum_file = root / "summaries/chapters" / f"{chapter_id(cur_ch)}.json"
    rev_file = root / "reviews" / f"{chapter_id(cur_ch)}.json"
    draft_file = root / "drafts" / f"{chapter_id(cur_ch)}_draft.md"
    plan_file = root / "drafts" / f"{chapter_id(cur_ch)}_plan.json"
    step = progress.get("chapter_step", "NONE")
    max_rev = novel.get("review_policy", {}).get("max_revisions_per_chapter", 2)
    rev_count = progress.get("revision_count", 0)
    committed_set = set(committed)
    accepted_with_debt = set(progress.get("accepted_with_debt_chapters", []))

    if cur_ch in committed_set and ch_file.exists() and sum_file.exists():
        if not rev_file.exists():
            return {
                "ok": True,
                "next_action": "EDITOR_REVIEW",
                "role": "Editor",
                "chapter": cur_ch,
                "chapter_file": str(ch_file),
                "reason": f"Chapter {cur_ch} is committed and awaiting 7-dimension evidence-based Editor review.",
            }
        review = read_json(rev_file, {})
        if not is_review_passed(review, novel):
            if rev_count < max_rev:
                return {
                    "ok": True,
                    "next_action": "WRITER_REVISE",
                    "role": "Writer",
                    "chapter": cur_ch,
                    "revision_attempt": rev_count + 1,
                    "review_file": str(rev_file),
                    "reason": f"Editor requested revision for chapter {cur_ch} (score {review.get('overall_score')}).",
                }
            return {
                "ok": True,
                "next_action": "ARBITER_RESOLVE_STUCK",
                "role": "Arbiter",
                "chapter": cur_ch,
                "review_file": str(rev_file),
                "reason": f"Chapter {cur_ch} exceeded max revisions ({max_rev}). Arbiter must decide accept-with-notes vs outline rewrite.",
            }
        # Passed! Advance pointer cleanly
        return {
            "ok": True,
            "next_action": "ADVANCE_CHAPTER",
            "role": "Engine",
            "chapter": cur_ch,
            "next_chapter": cur_ch + 1,
            "reason": f"Chapter {cur_ch} passed review. Run checkpoint --step ADVANCE --chapter {cur_ch + 1} to proceed.",
        }

    # 4. Check completed arcs (all chapters committed AND approved, advanced past arc end)
    # Runs BEFORE book completion and BEFORE rolling/drafting the next arc.
    for vol_item in volumes:
        for arc_item in vol_item.get("arcs", []):
            arc_chapters = sorted({
                c.get("chapter")
                for c in arc_item.get("chapters", [])
                if isinstance(c.get("chapter"), int)
            })
            if not arc_chapters or max(arc_chapters) >= cur_ch:
                continue
            if not all(c in committed_set for c in arc_chapters):
                continue

            # Ensure every source chapter in this finished arc is reviewed & approved (or accepted with debt)
            for c in arc_chapters:
                if c in accepted_with_debt:
                    continue
                c_ch_file = root / "chapters" / f"{chapter_id(c)}.md"
                c_rev_file = root / "reviews" / f"{chapter_id(c)}.json"
                if not c_rev_file.exists():
                    return {
                        "ok": True,
                        "next_action": "EDITOR_REVIEW",
                        "role": "Editor",
                        "chapter": c,
                        "chapter_file": str(c_ch_file),
                        "reason": f"Chapter {c} in completed arc is missing an Editor review before arc summarization.",
                    }
                c_rev = read_json(c_rev_file, {})
                if not is_review_passed(c_rev, novel):
                    return {
                        "ok": True,
                        "next_action": "WRITER_REVISE",
                        "role": "Writer",
                        "chapter": c,
                        "review_file": str(c_rev_file),
                        "reason": f"Chapter {c} in completed arc has not passed review (score {c_rev.get('overall_score')}) before arc summarization.",
                    }

            arc_id = f"vol_{vol_item.get('volume', 1):02d}_arc_{arc_item.get('arc', 1):02d}"
            arc_summary_path = root / "summaries/arcs" / f"{arc_id}.json"
            if not arc_summary_path.exists():
                return {
                    "ok": True,
                    "next_action": "EDITOR_ARC_SUMMARY",
                    "role": "Editor",
                    "volume": vol_item.get("volume", 1),
                    "arc": arc_item.get("arc", 1),
                    "arc_id": arc_id,
                    "chapter_range": [min(arc_chapters), max(arc_chapters)],
                    "is_refresh": False,
                    "reason": f"Arc {arc_id} finished and all chapters passed review. Compress arc summary before proceeding.",
                }
            arc_sum_data = read_json(arc_summary_path)
            if not isinstance(arc_sum_data, dict) or arc_sum_data.get("stale") is True:
                stale_chs = arc_sum_data.get("stale_chapters", []) if isinstance(arc_sum_data, dict) else []
                return {
                    "ok": True,
                    "next_action": "EDITOR_ARC_SUMMARY",
                    "role": "Editor",
                    "volume": vol_item.get("volume", 1),
                    "arc": arc_item.get("arc", 1),
                    "arc_id": arc_id,
                    "chapter_range": [min(arc_chapters), max(arc_chapters)],
                    "is_refresh": True,
                    "stale_chapters": stale_chs,
                    "reason": f"Arc {arc_id} summary is stale after revising source chapter(s) {stale_chs}. Refresh arc summary before proceeding.",
                }

    # 5. Book completion check (after final arc summary is up to date)
    if len(committed) >= target_chapters and cur_ch > target_chapters:
        return {
            "ok": True,
            "next_action": "COMPLETED",
            "role": "None",
            "committed_count": len(committed),
            "target_chapters": target_chapters,
            "reason": "All target chapters are committed and reviewed. Ready to export.",
        }

    # 6. Check if current chapter has a detailed outline card; if not -> Rolling Arc Expansion!
    vol, arc, card = find_chapter_card(outline, cur_ch)
    if card is None:
        return {
            "ok": True,
            "next_action": "ARCHITECT_ROLL_ARC",
            "role": "Architect",
            "chapter": cur_ch,
            "committed_count": len(committed),
            "reason": f"No detailed chapter card for chapter {cur_ch}. Architect must roll out the next arc based on actual story state.",
        }

    # 7. Chapter not yet committed -> guide Writer step-by-step
    overdue_clues = [
        item["id"]
        for item in foreshadow.get("items", [])
        if item.get("status") in ("planted", "active")
        and item.get("payoff_by_chapter")
        and cur_ch >= item["payoff_by_chapter"]
    ]

    if not plan_file.exists() and step in ("NONE", "ADVANCE"):
        action = "WRITER_PLAN"
        reason = f"Build beat sheet / scene plan for chapter {cur_ch} using context packet."
    elif not draft_file.exists() and step in ("PLAN", "NONE", "ADVANCE"):
        action = "WRITER_DRAFT"
        reason = f"Write full prose draft for chapter {cur_ch} into {draft_file}."
    elif step == "DRAFT":
        action = "WRITER_CHECK"
        reason = f"Run consistency, POV, xưng hô/voice, and anti-cliché self-check on {draft_file}."
    else:
        action = "WRITER_COMMIT"
        reason = f"Commit polished chapter {cur_ch} and its structured chapter summary via commit-chapter."

    return {
        "ok": True,
        "next_action": action,
        "role": "Writer",
        "volume": vol.get("volume", 1),
        "arc": arc.get("arc", 1),
        "chapter": cur_ch,
        "chapter_title": card.get("title", ""),
        "chapter_step": step,
        "overdue_foreshadowing": overdue_clues,
        "committed_count": len(committed),
        "target_chapters": target_chapters,
        "reason": reason,
    }


def cmd_status(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    route = compute_route(root)
    print(json.dumps(route, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Checkpointing & Steering
# ---------------------------------------------------------------------------

def cmd_checkpoint(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    novel = read_json(root / "novel.json", {})
    progress = read_json(root / "meta/progress.json")
    if not progress:
        raise SystemExit(f"No meta/progress.json found in {root}")

    step = args.step.upper()
    old_ch = progress.get("current_chapter")
    if step == "ADVANCE" and isinstance(old_ch, int):
        committed_set = set(progress.get("committed_chapters", []))
        if old_ch in committed_set:
            old_rev = read_json(root / "reviews" / f"{chapter_id(old_ch)}.json")
            max_rev = novel.get("review_policy", {}).get("max_revisions_per_chapter", 2)
            accept_flag = bool(getattr(args, "accept_with_debt", False))
            if old_rev and not is_review_passed(old_rev, novel) and (
                accept_flag or progress.get("revision_count", 0) >= max_rev
            ):
                accepted = sorted(set(progress.get("accepted_with_debt_chapters", [])) | {old_ch})
                progress["accepted_with_debt_chapters"] = accepted
                append_jsonl(root / "meta/decisions.jsonl", {
                    "ts": utc_now(),
                    "type": "ARBITER_ACCEPT_WITH_DEBT",
                    "chapter": old_ch,
                    "note": args.note or "Accepted stuck chapter with repair debt during ADVANCE.",
                })

    if args.chapter is not None:
        progress["current_chapter"] = args.chapter
    progress["chapter_step"] = "NONE" if step == "ADVANCE" else step
    if step == "ADVANCE":
        progress["revision_count"] = 0
        progress["phase"] = "WRITING"
    elif step == "ARCHITECT_INIT":
        progress["phase"] = "WRITING"
        progress["chapter_step"] = "NONE"
    elif step == "STEER_RESOLVED":
        progress["pending_steer"] = None
    progress["updated_at"] = utc_now()

    atomic_write_json(root / "meta/progress.json", progress)
    append_jsonl(root / "meta/checkpoints.jsonl", {
        "ts": utc_now(),
        "event": step,
        "chapter": progress["current_chapter"],
        "status": args.status,
        "note": args.note or "",
    })

    print(json.dumps({
        "ok": True,
        "progress": progress,
        "route": compute_route(root),
    }, ensure_ascii=False, indent=2))


def cmd_steer(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    progress = read_json(root / "meta/progress.json")
    if not progress:
        raise SystemExit(f"No meta/progress.json found in {root}")

    steer_obj = {
        "ts": utc_now(),
        "scope": args.scope,
        "instruction": args.instruction,
        "at_chapter": progress.get("current_chapter", 1),
    }
    progress["pending_steer"] = steer_obj
    progress["updated_at"] = utc_now()

    atomic_write_json(root / "meta/progress.json", progress)
    append_jsonl(root / "meta/decisions.jsonl", {
        "ts": utc_now(),
        "type": "USER_STEER",
        "payload": steer_obj,
    })

    print(json.dumps({
        "ok": True,
        "message": "User steer recorded. Arbiter will triage impact on next turn.",
        "pending_steer": steer_obj,
    }, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# 3-Tier Adaptive Context Builder + 4-Dimension Historical Chapter Recommender
# ---------------------------------------------------------------------------

def recommend_historical_chapters(
    root: Path,
    target_ch: int,
    scheduled_chars: List[str],
    foreshadow: Dict[str, Any],
    max_recs: int = 4,
) -> List[Dict[str, Any]]:
    """
    4-Dimension Historical Chapter Recommender (ported from ainovel-cli):
      1. Foreshadowing (clues planted/referenced that are active or due)
      2. Character appearances (overlap with characters scheduled in target_ch)
      3. Character state changes
      4. Relationship shifts
    """
    sum_dir = root / "summaries/chapters"
    if not sum_dir.exists():
        return []

    scheduled_set = {c.strip().lower() for c in scheduled_chars if c.strip()}
    active_clues = [
        item for item in foreshadow.get("items", [])
        if item.get("status") in ("planted", "active")
    ]
    clue_chapters: Dict[int, List[str]] = {}
    for item in active_clues:
        planted = item.get("planted_chapter")
        if isinstance(planted, int) and planted < target_ch - 1:
            clue_chapters.setdefault(planted, []).append(item.get("id", item.get("title", "clue")))

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for p in sorted(sum_dir.glob("ch_*.json")):
        data = read_json(p)
        if not data:
            continue
        ch_num = data.get("chapter")
        if not isinstance(ch_num, int) or ch_num >= target_ch - 1:
            continue  # immediate previous chapter is already included in Tier 1

        score = 0.0
        reasons: List[str] = []

        # Dim 1: Foreshadowing
        if ch_num in clue_chapters:
            score += 4.0 * len(clue_chapters[ch_num])
            reasons.append(f"active_foreshadowing:{','.join(clue_chapters[ch_num])}")

        # Dim 2: Character overlap
        present = {c.strip().lower() for c in data.get("characters_present", []) if isinstance(c, str)}
        overlap = scheduled_set & present
        if overlap:
            score += 1.5 * len(overlap)
            reasons.append(f"shared_characters:{','.join(sorted(overlap))}")

        # Dim 3: Character state changes
        state_changes = data.get("state_changes", [])
        relevant_states = [
            s for s in state_changes
            if isinstance(s, dict) and s.get("character", "").strip().lower() in scheduled_set
        ]
        if relevant_states:
            score += 2.5 * len(relevant_states)
            reasons.append(f"state_changes:{len(relevant_states)}")

        # Dim 4: Relationship shifts
        rel_changes = data.get("relationship_changes", [])
        relevant_rels = [
            r for r in rel_changes
            if isinstance(r, dict) and (
                r.get("from", "").strip().lower() in scheduled_set
                or r.get("to", "").strip().lower() in scheduled_set
            )
        ]
        if relevant_rels:
            score += 2.5 * len(relevant_rels)
            reasons.append(f"relationship_shifts:{len(relevant_rels)}")

        if score > 0:
            scored.append((score, {
                "chapter": ch_num,
                "title": data.get("title", ""),
                "score": round(score, 2),
                "reasons": reasons,
                "summary": data.get("summary", ""),
                "open_threads": data.get("open_threads", []),
            }))

    scored.sort(key=lambda x: (-x[0], -x[1]["chapter"]))
    return [item for _, item in scored[:max_recs]]


def filter_address_matrix(characters: Dict[str, Any], scheduled_chars: List[str]) -> List[Dict[str, Any]]:
    """Extracts Vietnamese xưng hô rules relevant to characters in the current chapter."""
    matrix = characters.get("address_matrix") or []
    if not scheduled_chars:
        return matrix
    s_set = {c.strip().lower() for c in scheduled_chars if c.strip()}
    filtered = [
        row for row in matrix
        if isinstance(row, dict) and (
            row.get("speaker", "").strip().lower() in s_set
            or row.get("listener", "").strip().lower() in s_set
        )
    ]
    return filtered or matrix[:20]


def cmd_context(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    novel = read_json(root / "novel.json")
    if not novel:
        raise SystemExit(f"No novel.json found in {root}")

    world = read_json(root / "world.json", {})
    characters = read_json(root / "characters.json", {})
    outline = read_json(root / "outline.json", {})
    foreshadow = read_json(root / "foreshadow.json", {"items": []})
    target_ch = args.chapter
    lang = novel.get("language", "en")

    vol, arc, card = find_chapter_card(outline, target_ch)
    scheduled_chars: List[str] = []
    if card:
        scheduled_chars = card.get("characters", []) or []

    # Tier 3: Volume summaries (for completed prior volumes; skip stale summaries)
    volume_summaries = []
    stale_volume_summaries = []
    vol_dir = root / "summaries/volumes"
    if vol_dir.exists():
        for p in sorted(vol_dir.glob("vol_*.json")):
            vs = read_json(p)
            if isinstance(vs, dict) and vs.get("stale") is True:
                stale_volume_summaries.append(p.stem)
            elif vs:
                volume_summaries.append(vs)

    # Tier 2: Arc summaries (prior arcs; skip stale summaries so next arc never gets outdated context)
    arc_summaries = []
    stale_arc_summaries = []
    arc_dir = root / "summaries/arcs"
    if arc_dir.exists():
        for p in sorted(arc_dir.glob("vol_*_arc_*.json")):
            asum = read_json(p)
            if isinstance(asum, dict) and asum.get("stale") is True:
                stale_arc_summaries.append(p.stem)
            elif asum:
                arc_summaries.append(asum)

    recent_chapter_summaries = []
    sum_dir = root / "summaries/chapters"
    if sum_dir.exists():
        start_recent = max(1, target_ch - 8)
        for n in range(start_recent, target_ch):
            s = read_json(sum_dir / f"{chapter_id(n)}.json")
            if s:
                recent_chapter_summaries.append(s)

    # Tier 1: Immediate previous chapter ending / full text (adaptive to budget)
    prev_chapter_excerpt = ""
    if target_ch > 1:
        prev_path = root / "chapters" / f"{chapter_id(target_ch - 1)}.md"
        if prev_path.exists():
            txt = prev_path.read_text(encoding="utf-8")
            # Keep last ~6000 chars for seamless prose transition & voice continuity
            prev_chapter_excerpt = txt[-6000:] if len(txt) > 6000 else txt

    # Active & overdue foreshadowing
    active_foreshadow = [
        item for item in foreshadow.get("items", [])
        if item.get("status") in ("planted", "active")
    ]

    # 4-Dimension Historical Chapter Recommendations
    recommended_history = recommend_historical_chapters(root, target_ch, scheduled_chars, foreshadow)

    # Relevant character profiles
    all_chars = characters.get("characters", [])
    if scheduled_chars:
        s_set = {c.strip().lower() for c in scheduled_chars}
        relevant_chars = [
            c for c in all_chars
            if c.get("name", "").strip().lower() in s_set
            or any(a.strip().lower() in s_set for a in c.get("aliases", []))
        ]
        if not relevant_chars:
            relevant_chars = all_chars
    else:
        relevant_chars = all_chars

    packet: Dict[str, Any] = {
        "novel": {
            "title": novel.get("title"),
            "language": lang,
            "genre": novel.get("genre"),
            "tone": novel.get("tone"),
            "pov": novel.get("pov"),
            "tense": novel.get("tense"),
            "words_per_chapter": novel.get("words_per_chapter"),
        },
        "target_chapter": target_ch,
        "current_volume": {"volume": vol.get("volume"), "title": vol.get("title"), "goal": vol.get("goal")} if vol else None,
        "current_arc": {"arc": arc.get("arc"), "title": arc.get("title"), "goal": arc.get("goal")} if arc else None,
        "chapter_card": card,
        "world_rules_snapshot": {
            "setting_summary": world.get("setting_summary", ""),
            "rules_and_systems": world.get("rules_and_systems", []),
        },
        "characters_in_scene": relevant_chars,
        "active_foreshadowing": active_foreshadow,
        "tier_3_volume_summaries": volume_summaries,
        "tier_2_arc_summaries": arc_summaries[-4:],
        "tier_2_recent_chapter_summaries": recent_chapter_summaries,
        "recommended_historical_chapters_4d": recommended_history,
        "tier_1_previous_chapter_tail": prev_chapter_excerpt,
    }

    if stale_arc_summaries:
        packet["stale_arc_summaries_excluded"] = stale_arc_summaries
    if stale_volume_summaries:
        packet["stale_volume_summaries_excluded"] = stale_volume_summaries

    if lang == "vi":
        packet["vietnamese_address_matrix"] = filter_address_matrix(characters, scheduled_chars)

    out_str = json.dumps(packet, ensure_ascii=False, indent=2)
    if args.out:
        atomic_write_text(Path(args.out).expanduser().resolve(), out_str)
        print(json.dumps({"ok": True, "written_to": str(args.out), "chars": len(out_str)}, ensure_ascii=False))
    else:
        print(out_str)


# ---------------------------------------------------------------------------
# Commit Chapter & Validate 7-Dimension Evidence-Based Review
# ---------------------------------------------------------------------------

def cmd_commit_chapter(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    novel = read_json(root / "novel.json")
    progress = read_json(root / "meta/progress.json")
    if not novel or not progress:
        raise SystemExit(f"Invalid project at {root}")

    draft_path = Path(args.file).expanduser().resolve()
    sum_path = Path(args.summary_json).expanduser().resolve()
    if not draft_path.exists():
        raise SystemExit(f"Draft file not found: {draft_path}")
    if not sum_path.exists():
        raise SystemExit(f"Summary JSON not found: {sum_path}")

    prose = draft_path.read_text(encoding="utf-8").strip()
    summary = read_json(sum_path)
    lang = novel.get("language", "en")
    wc = count_words(prose, lang)
    min_words = novel.get("words_per_chapter", {}).get("min", 1000)

    warnings: List[str] = []
    if wc < min_words:
        warnings.append(f"Word count ({wc}) is below configured minimum ({min_words}).")

    english_quality: Optional[Dict[str, Any]] = None
    if lang == "en":
        english_quality = check_english_prose(prose)
        warnings.extend(english_quality["errors"])
        warnings.extend(english_quality["warnings"])

    required_summary_keys = ["chapter", "title", "summary", "characters_present"]
    missing = [k for k in required_summary_keys if k not in summary]
    if missing:
        raise SystemExit(f"Summary JSON missing required keys: {missing}")

    ch_num = args.chapter
    summary["chapter"] = ch_num
    summary["word_count"] = wc
    summary["committed_at"] = utc_now()

    ch_dest = root / "chapters" / f"{chapter_id(ch_num)}.md"
    sum_dest = root / "summaries/chapters" / f"{chapter_id(ch_num)}.json"
    atomic_write_text(ch_dest, prose + "\n")
    atomic_write_json(sum_dest, summary)

    # Clear old review whenever chapter prose is updated so Editor re-reviews cleanly
    rev_path = root / "reviews" / f"{chapter_id(ch_num)}.json"
    if rev_path.exists():
        rev_path.unlink()
        if args.is_revision:
            progress["revision_count"] = progress.get("revision_count", 0) + 1
    elif args.is_revision:
        progress["revision_count"] = progress.get("revision_count", 0) + 1

    # Re-committed chapter must be freshly reviewed even if previously accepted with debt
    if "accepted_with_debt_chapters" in progress:
        progress["accepted_with_debt_chapters"] = [
            c for c in progress.get("accepted_with_debt_chapters", []) if c != ch_num
        ]

    # Invalidate any existing arc/volume summary that covers this source chapter
    outline = read_json(root / "outline.json", {})
    invalidated_summaries = invalidate_summaries_for_chapter(root, outline, ch_num)

    committed = sorted(set(progress.get("committed_chapters", []) + [ch_num]))
    progress["committed_chapters"] = committed
    progress["current_chapter"] = ch_num
    progress["chapter_step"] = "COMMIT"
    progress["updated_at"] = utc_now()
    atomic_write_json(root / "meta/progress.json", progress)

    append_jsonl(root / "meta/checkpoints.jsonl", {
        "ts": utc_now(),
        "event": "COMMIT_REVISION" if args.is_revision else "COMMIT_CHAPTER",
        "chapter": ch_num,
        "word_count": wc,
        "status": "ok",
    })

    payload_out: Dict[str, Any] = {
        "ok": True,
        "chapter": ch_num,
        "word_count": wc,
        "warnings": warnings,
        "invalidated_summaries": invalidated_summaries,
        "chapter_file": str(ch_dest),
        "next_route": compute_route(root),
    }
    if english_quality is not None:
        payload_out["english_quality"] = english_quality
    print(json.dumps(payload_out, ensure_ascii=False, indent=2))


def cmd_check_prose(args: argparse.Namespace) -> None:
    """Run deterministic language purity & craft check on a draft or committed chapter."""
    root = normalize_project(args.project)
    novel = read_json(root / "novel.json", {})
    lang = (args.lang or novel.get("language") or "en").lower()

    if args.file:
        target_path = Path(args.file).expanduser().resolve()
    elif args.chapter is not None:
        ch_path = root / "chapters" / f"{chapter_id(args.chapter)}.md"
        draft_path = root / "drafts" / f"{chapter_id(args.chapter)}_draft.md"
        target_path = ch_path if ch_path.exists() else draft_path
    else:
        raise SystemExit("Provide either --file <path> or --chapter <N>.")

    if not target_path.exists():
        raise SystemExit(f"Prose file not found: {target_path}")

    prose = target_path.read_text(encoding="utf-8")
    if lang == "en":
        report = check_english_prose(prose)
    else:
        wc = count_words(prose, "vi")
        report = {
            "ok": True,
            "language": "vi",
            "word_count": wc,
            "errors": [],
            "warnings": [],
            "note": "Deterministic English slop/purity checks run only for lang='en'; use Editor 7-dim review + address_matrix for Vietnamese.",
        }
    report["file"] = str(target_path)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ok"] or (args.strict and report.get("warnings")):
        sys.exit(1)


def cmd_save_review(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    novel = read_json(root / "novel.json")
    progress = read_json(root / "meta/progress.json")
    if not novel or not progress:
        raise SystemExit(f"Invalid project at {root}")

    ch_num = args.chapter
    ch_file = root / "chapters" / f"{chapter_id(ch_num)}.md"
    if not ch_file.exists():
        raise SystemExit(f"Committed chapter not found: {ch_file}")
    prose = ch_file.read_text(encoding="utf-8")

    review = read_json(Path(args.review_json).expanduser().resolve())
    if not isinstance(review, dict):
        raise SystemExit("Review JSON must be a JSON object.")
    dims = review.get("dimensions", {})
    try:
        eval_res = evaluate_review_verdict(review, novel)
    except ValueError as exc:
        raise SystemExit(str(exc))

    # Evidence validation: check that issues include quotes and verify substring presence
    require_evidence = bool(novel.get("review_policy", {}).get("require_textual_evidence", True))
    unverified_quotes: List[str] = []
    missing_quotes = 0
    norm_prose = _normalize_quote_text(prose)
    for dim_name, dim_val in dims.items():
        if not isinstance(dim_val, dict):
            continue
        for issue in dim_val.get("issues") or []:
            if not isinstance(issue, dict):
                continue
            quote = (issue.get("quote") or "").strip()
            if not quote:
                missing_quotes += 1
            elif quote not in prose:
                norm_q = _normalize_quote_text(quote)
                if not norm_q or norm_q not in norm_prose:
                    unverified_quotes.append(f"{dim_name}: {quote[:60]}")

    if require_evidence and (missing_quotes > 0 or unverified_quotes):
        parts: List[str] = []
        if missing_quotes > 0:
            parts.append(f"{missing_quotes} issue(s) missing a direct 'quote'")
        if unverified_quotes:
            sample = "; ".join(unverified_quotes[:5])
            parts.append(f"{len(unverified_quotes)} unverified quote(s) not found in chapter ({sample})")
        raise SystemExit(
            f"Evidence-based review rejected: {' and '.join(parts)}."
        )

    overall = eval_res["overall_score"]
    computed_verdict = eval_res["computed_verdict"]
    requested_verdict = review.get("verdict")
    warnings: List[str] = []

    # Never allow arbitrary verdict_override inside untrusted review JSON
    review.pop("verdict_override", None)
    review.pop("verdict_enforcement_note", None)

    raw_override = getattr(args, "override_pass_reason", None)
    if raw_override is not None:
        override_reason = raw_override.strip()
        if not override_reason:
            raise SystemExit("--override-pass-reason must be a non-empty explanation.")
        verdict = "PASS"
        override_record = {
            "type": "FORCE_PASS",
            "reason": override_reason,
            "computed_verdict": computed_verdict,
            "failure_reasons": eval_res["failure_reasons"],
            "ts": utc_now(),
        }
        review["verdict_override"] = override_record
        append_jsonl(root / "meta/decisions.jsonl", {
            "ts": override_record["ts"],
            "type": "REVIEW_VERDICT_OVERRIDE",
            "chapter": ch_num,
            "overall_score": overall,
            "computed_verdict": computed_verdict,
            "final_verdict": "PASS",
            "failure_reasons": eval_res["failure_reasons"],
            "reason": override_reason,
        })
    else:
        # Engine enforces thresholds: PASS cannot bypass failing scores/high-severity issues,
        # while Editor may still downgrade a passing score to REVISE.
        if computed_verdict == "PASS" and requested_verdict == "REVISE":
            verdict = "REVISE"
        else:
            verdict = computed_verdict
            if requested_verdict == "PASS" and computed_verdict == "REVISE":
                note = f"Input verdict 'PASS' overridden to 'REVISE' by engine ({'; '.join(eval_res['failure_reasons'])})."
                review["verdict_enforcement_note"] = note
                warnings.append(note)

    review["chapter"] = ch_num
    review["overall_score"] = overall
    review["computed_verdict"] = computed_verdict
    review["verdict"] = verdict
    review["unverified_quotes"] = unverified_quotes
    review["reviewed_at"] = utc_now()

    rev_dest = root / "reviews" / f"{chapter_id(ch_num)}.json"
    atomic_write_json(rev_dest, review)

    append_jsonl(root / "meta/checkpoints.jsonl", {
        "ts": utc_now(),
        "event": "EDITOR_REVIEW",
        "chapter": ch_num,
        "overall_score": overall,
        "computed_verdict": computed_verdict,
        "verdict": verdict,
        "status": "ok",
    })

    print(json.dumps({
        "ok": True,
        "chapter": ch_num,
        "overall_score": overall,
        "computed_verdict": computed_verdict,
        "verdict": verdict,
        "warnings": warnings,
        "unverified_quotes": unverified_quotes,
        "next_route": compute_route(root),
    }, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Foreshadowing Ledger
# ---------------------------------------------------------------------------

def cmd_foreshadow(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    f_path = root / "foreshadow.json"
    data = read_json(f_path, {"items": []})
    items = data.get("items", [])

    if args.action == "list":
        filtered = [i for i in items if not args.status or i.get("status") == args.status]
        print(json.dumps({"ok": True, "count": len(filtered), "items": filtered}, ensure_ascii=False, indent=2))
        return

    if args.action == "add":
        new_id = args.id or f"FS-{len(items) + 1:03d}"
        entry = {
            "id": new_id,
            "title": args.title,
            "description": args.description or "",
            "planted_chapter": args.planted_chapter,
            "payoff_by_chapter": args.payoff_by,
            "status": "planted",
            "characters": [c.strip() for c in (args.characters or "").split(",") if c.strip()],
            "resolved_chapter": None,
            "updated_at": utc_now(),
        }
        items.append(entry)
        data["items"] = items
        atomic_write_json(f_path, data)
        print(json.dumps({"ok": True, "added": entry}, ensure_ascii=False, indent=2))
        return

    if args.action == "update":
        found = None
        for i in items:
            if i.get("id") == args.id:
                if args.status:
                    i["status"] = args.status
                if args.resolved_chapter is not None:
                    i["resolved_chapter"] = args.resolved_chapter
                if args.description:
                    i["description"] = args.description
                i["updated_at"] = utc_now()
                found = i
                break
        if not found:
            raise SystemExit(f"Foreshadowing item not found: {args.id}")
        atomic_write_json(f_path, data)
        print(json.dumps({"ok": True, "updated": found}, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# Manuscript Export
# ---------------------------------------------------------------------------

def cmd_export(args: argparse.Namespace) -> None:
    root = normalize_project(args.project)
    novel = read_json(root / "novel.json")
    outline = read_json(root / "outline.json", {})
    if not novel:
        raise SystemExit(f"No novel.json found in {root}")

    lang = novel.get("language", "en")
    ch_files = sorted((root / "chapters").glob("ch_*.md"))
    if not ch_files:
        raise SystemExit("No committed chapters found to export.")

    title = novel.get("title", "Untitled")
    lines: List[str] = []
    if args.format == "md":
        lines.append(f"# {title}\n")
        if novel.get("premise"):
            lines.append(f"> {novel['premise']}\n")
        lines.append("\n---\n")
    else:
        lines.append(f"{title.upper()}\n{'=' * len(title)}\n\n")

    total_words = 0
    seen_volumes = set()
    for cf in ch_files:
        m = re.search(r"ch_(\d+)\.md$", cf.name)
        ch_num = int(m.group(1)) if m else 0
        vol, arc, card = find_chapter_card(outline, ch_num)
        if vol and vol.get("volume") not in seen_volumes:
            seen_volumes.add(vol["volume"])
            v_label = f"Quyển {vol['volume']}: {vol.get('title', '')}" if lang == "vi" else f"Volume {vol['volume']}: {vol.get('title', '')}"
            if args.format == "md":
                lines.append(f"\n## {v_label}\n")
            else:
                lines.append(f"\n\n{v_label}\n{'-' * len(v_label)}\n")

        prose = cf.read_text(encoding="utf-8").strip()
        total_words += count_words(prose, lang)
        if args.format == "txt":
            prose = re.sub(r"^#+\s*", "", prose, flags=re.MULTILINE)
        lines.append(f"\n{prose}\n")

    ext = "md" if args.format == "md" else "txt"
    safe_slug = re.sub(r"[^\w\-]+", "_", title.lower()).strip("_") or "novel"
    out_path = Path(args.out).expanduser().resolve() if args.out else (root / "exports" / f"{safe_slug}.{ext}")
    atomic_write_text(out_path, "\n".join(lines).strip() + "\n")

    print(json.dumps({
        "ok": True,
        "exported_to": str(out_path),
        "chapters": len(ch_files),
        "total_words": total_words,
    }, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="novel_engine.py", description="ainovel Deterministic Engine")
    sub = p.add_subparsers(dest="command", required=True)

    # init
    sp = sub.add_parser("init", help="Initialize a new novel project")
    sp.add_argument("project", help="Path to novel project directory")
    sp.add_argument("--title", required=True)
    sp.add_argument("--premise", required=True)
    sp.add_argument("--lang", default="vi", choices=["vi", "en"])
    sp.add_argument("--genre", default="Fantasy")
    sp.add_argument("--tone", default=None)
    sp.add_argument("--pov", default=None)
    sp.add_argument("--tense", default=None)
    sp.add_argument("--target-chapters", type=int, default=60)
    sp.add_argument("--words-per-chapter", type=int, default=None)
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(func=cmd_init)

    # status
    sp = sub.add_parser("status", help="Inspect state and get deterministic next action")
    sp.add_argument("project")
    sp.set_defaults(func=cmd_status)

    # checkpoint
    sp = sub.add_parser("checkpoint", help="Record step-level checkpoint")
    sp.add_argument("project")
    sp.add_argument("--step", required=True, help="ARCHITECT_INIT|PLAN|DRAFT|CHECK|COMMIT|ADVANCE|STEER_RESOLVED|ROLL_ARC")
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--status", default="ok", choices=["ok", "failed"])
    sp.add_argument("--note", default="")
    sp.add_argument("--accept-with-debt", action="store_true", help="Explicitly accept a non-PASS chapter with repair debt when advancing")
    sp.set_defaults(func=cmd_checkpoint)

    # context
    sp = sub.add_parser("context", help="Build 3-tier adaptive context + 4D history packet")
    sp.add_argument("project")
    sp.add_argument("--chapter", type=int, required=True)
    sp.add_argument("--out", default=None, help="Optional file path to save context JSON")
    sp.set_defaults(func=cmd_context)

    # commit-chapter
    sp = sub.add_parser("commit-chapter", help="Atomically commit chapter prose + summary")
    sp.add_argument("project")
    sp.add_argument("--chapter", type=int, required=True)
    sp.add_argument("--file", required=True, help="Path to chapter markdown draft")
    sp.add_argument("--summary-json", required=True, help="Path to chapter summary JSON")
    sp.add_argument("--is-revision", action="store_true")
    sp.set_defaults(func=cmd_commit_chapter)

    # save-review
    sp = sub.add_parser("save-review", help="Validate and save 7-dimension evidence-based review")
    sp.add_argument("project")
    sp.add_argument("--chapter", type=int, required=True)
    sp.add_argument("--review-json", required=True)
    sp.add_argument(
        "--override-pass-reason",
        default=None,
        help="Auditable exception reason to force PASS despite failing thresholds (logged to meta/decisions.jsonl)",
    )
    sp.set_defaults(func=cmd_save_review)

    # steer
    sp = sub.add_parser("steer", help="Record user steering intervention for Arbiter triage")
    sp.add_argument("project")
    sp.add_argument("--instruction", required=True)
    sp.add_argument("--scope", default="chapter", choices=["chapter", "arc", "book"])
    sp.set_defaults(func=cmd_steer)

    # foreshadow
    sp = sub.add_parser("foreshadow", help="Manage foreshadowing ledger")
    sp.add_argument("project")
    sp.add_argument("action", choices=["list", "add", "update"])
    sp.add_argument("--id", default=None)
    sp.add_argument("--title", default="")
    sp.add_argument("--description", default="")
    sp.add_argument("--planted-chapter", type=int, default=1)
    sp.add_argument("--payoff-by", type=int, default=None)
    sp.add_argument("--resolved-chapter", type=int, default=None)
    sp.add_argument("--characters", default="")
    sp.add_argument("--status", default=None, choices=["planted", "active", "resolved", "abandoned"])
    sp.set_defaults(func=cmd_foreshadow)

    # export
    sp = sub.add_parser("export", help="Export full manuscript to Markdown or plain text")
    sp.add_argument("project")
    sp.add_argument("--format", default="md", choices=["md", "txt"])
    sp.add_argument("--out", default=None)
    sp.set_defaults(func=cmd_export)

    # check-prose
    sp = sub.add_parser("check-prose", help="Run deterministic English purity, anti-AI-slop, and quote checks")
    sp.add_argument("project")
    sp.add_argument("--file", default=None, help="Path to draft/chapter markdown file")
    sp.add_argument("--chapter", type=int, default=None, help="Chapter number to inspect (chapters/ch_NNN.md or drafts/ch_NNN_draft.md)")
    sp.add_argument("--lang", default=None, choices=["vi", "en"], help="Override project language")
    sp.add_argument("--strict", action="store_true", help="Exit non-zero on warnings as well as errors")
    sp.set_defaults(func=cmd_check_prose)

    return p


def _ensure_utf8_stdio() -> None:
    """Ensure stdout/stderr emit UTF-8 on non-UTF-8 locales (e.g. default Windows cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main() -> None:
    _ensure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
