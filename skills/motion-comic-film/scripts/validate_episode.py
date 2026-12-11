#!/usr/bin/env python3
"""
Zero-cost Pre-Flight Consistency & Schema Validator for motion-comic-film episodes.

Run BEFORE paid image generation (`make_jobs.py` / `flow2api_client.py batch`) and BEFORE `render.mjs`.
Catches:
  1. `shots.json` <-> `stage/index.html` schema bugs (missing `line` IDs, broken `alt`/`shakeAt`/`flashAt`, missing images).
  2. Missing Tri-Ref files (`02_cast/refs/`, `02_cast/locations/`, `02_cast/props/`).
  3. Intra-Chapter Stage Drift: flags a HARD ERROR if a character switches to `<slug>__stageNN_*.jpg`
     and a later non-flashback shot accidentally reverts to Stage 1 `<slug>.jpg` or an earlier stage!
  4. Missing ref attachment warnings when a shot `scene` explicitly names a cast/location/prop asset on disk.
  5. Unmapped speakers in `lines.json` vs `voices.json` and missing voice WAV files (`--check-media`).

Usage:
  python3 validate_episode.py <ep_dir> [--check-media] [--strict] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import EpisodePaths, resolve_episode

STAGE_RE = re.compile(r"^([a-z0-9_]+)__stage(\d+)(?:_[a-z0-9_]+)?$", re.IGNORECASE)
VIETNAMESE_DIACRITIC_RE = re.compile(
    r"[ăâđêôơưĂÂĐÊÔƠƯàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
    r"ÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ]"
)


def _detect_language(E: EpisodePaths) -> str:
    if E.project_json.exists():
        try:
            proj = json.loads(E.project_json.read_text(encoding="utf-8"))
            lang = str(proj.get("language", "")).strip().lower()
            if lang in ("vi", "en"):
                return lang
        except Exception:
            pass
    if E.novel_dir and (E.novel_dir / "novel.json").exists():
        try:
            novel = json.loads((E.novel_dir / "novel.json").read_text(encoding="utf-8"))
            lang = str(novel.get("language", "")).strip().lower()
            if lang in ("vi", "en"):
                return lang
        except Exception:
            pass
    return "vi"


def _slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "_", norm.lower()).strip("_")


def _parse_stage_stem(stem: str) -> Tuple[str, int]:
    """Return (base_character_slug, stage_number). Stage 1 is returned for base `<slug>`."""
    m = STAGE_RE.match(stem)
    if m:
        return m.group(1).lower(), int(m.group(2))
    return stem.lower(), 1


def _resolve_ref(E: EpisodePaths, ref: str) -> Optional[Path]:
    if ref.startswith(("https://", "http://", "data:")):
        return Path(ref)
    for c in (
        Path(ref),
        E.root / ref,
        E.cast_dir / ref,
        E.refs_dir / ref,
        E.locations_dir / ref,
        E.props_dir / ref,
        E.img_dir / ref,
    ):
        if c.exists() and c.is_file():
            return c.resolve()
    return None


def _has_image(img_dir: Path, name: str) -> bool:
    return any((img_dir / f"{name}{ext}").exists() for ext in (".jpg", ".jpeg", ".png", ".webp"))


def _has_voice(voice_dir: Path, lid: str) -> bool:
    return any((voice_dir / f"{lid}{ext}").exists() for ext in (".wav", ".mp3", ".m4a", ".flac"))


def _extract_asset_keywords(E: EpisodePaths) -> Dict[str, Dict[str, List[str]]]:
    """Build keyword->asset_stem maps for refs/, locations/, and props/ present on disk."""
    out: Dict[str, Dict[str, List[str]]] = {"refs": {}, "locations": {}, "props": {}}
    # Pull character names from 01_novel/characters.json when available
    char_names_by_slug: Dict[str, List[str]] = {}
    if E.novel_dir and (E.novel_dir / "characters.json").exists():
        try:
            cdata = json.loads((E.novel_dir / "characters.json").read_text(encoding="utf-8"))
            for c in cdata.get("characters", []):
                cname = (c.get("name") or "").strip()
                if cname:
                    slug = _slugify(cname)
                    char_names_by_slug.setdefault(slug, []).append(cname.lower())
        except Exception:
            pass

    for bucket, d in (("refs", E.refs_dir), ("locations", E.locations_dir), ("props", E.props_dir)):
        if not d.exists():
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file() or f.name.startswith(".") or f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                continue
            base_slug, _ = _parse_stage_stem(f.stem)
            kws = set(out[bucket].get(base_slug, []))
            kws.add(base_slug.replace("_", " "))
            for cn in char_names_by_slug.get(base_slug, []):
                kws.add(cn)
            out[bucket][base_slug] = sorted(k for k in kws if len(k) >= 4)
    return out


def validate_episode(
    ep_dir: str | Path,
    *,
    check_media: bool = False,
) -> Dict[str, Any]:
    E = resolve_episode(ep_dir)
    lang = _detect_language(E)
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    def err(code: str, msg: str, **extra: Any) -> None:
        errors.append({"code": code, "message": msg, **extra})

    def warn(code: str, msg: str, **extra: Any) -> None:
        warnings.append({"code": code, "message": msg, **extra})

    # 1. lines.json + voices.json
    line_ids: set[str] = set()
    lines: List[Dict[str, Any]] = []
    if not E.lines_json.exists():
        err("MISSING_LINES", f"Missing {E.lines_json}")
    else:
        lines = json.loads(E.lines_json.read_text(encoding="utf-8"))
        voices_cfg = json.loads(E.voices_json.read_text(encoding="utf-8")) if E.voices_json.exists() else {}
        voice_mode = str(voices_cfg.get("voice_mode", "single")).lower()
        mapped_speakers = set((voices_cfg.get("speakers") or {}).keys())
        for l in lines:
            lid = str(l.get("id", ""))
            if not lid:
                err("LINE_NO_ID", "Found entry in lines.json without 'id'")
                continue
            if lid in line_ids:
                err("DUPLICATE_LINE_ID", f"Duplicate line id '{lid}' in lines.json", line=lid)
            line_ids.add(lid)
            if not str(l.get("text", "")).strip():
                err("EMPTY_LINE_TEXT", f"Line '{lid}' has empty text", line=lid)
            elif lang == "en":
                ltxt = str(l.get("text", ""))
                if VIETNAMESE_DIACRITIC_RE.search(ltxt):
                    err(
                        "VIETNAMESE_LEAK_IN_EN_LINE",
                        f"English episode line '{lid}' contains Vietnamese diacritics: {ltxt[:80]}",
                        line=lid,
                    )
                if len(ltxt) > 280:
                    warn(
                        "LONG_EN_LINE_FOR_TTS",
                        f"English line '{lid}' is {len(ltxt)} chars (>280); split for cleaner TTS pacing and subtitles.",
                        line=lid,
                    )
            spk = l.get("speaker")
            if voice_mode != "single" and spk and mapped_speakers and spk not in mapped_speakers:
                warn("UNMAPPED_SPEAKER", f"Line '{lid}' speaker '{spk}' is not configured in {E.voices_json.name}", line=lid, speaker=spk)
            if check_media and not _has_voice(E.voice_dir, lid):
                err("MISSING_VOICE", f"Missing voice audio for line '{lid}' in {E.voice_dir}", line=lid)

        # English TTS voice & metadata sanity checks
        if lang == "en":
            speakers_cfg = voices_cfg.get("speakers") or {}
            for spk_key, scfg in speakers_cfg.items():
                if not isinstance(scfg, dict):
                    continue
                edge_v = str(scfg.get("edge_voice", ""))
                if edge_v.lower().startswith("vi-vn"):
                    err(
                        "TTS_VOICE_LANG_MISMATCH",
                        f"English episode speaker '{spk_key}' uses Vietnamese Edge voice '{edge_v}'. Set an 'en-*' voice.",
                        speaker=spk_key,
                    )
                elif scfg.get("vieneu_voice") and not any(
                    scfg.get(k) for k in ("kokoro_voice", "kitten_voice", "kitten_ref", "edge_voice", "qwen_prompt", "macos_voice")
                ):
                    err(
                        "TTS_VOICE_LANG_MISMATCH",
                        f"English episode speaker '{spk_key}' only configures Vietnamese VieNeu voice '{scfg.get('vieneu_voice')}'.",
                        speaker=spk_key,
                    )

            if E.project_json.exists():
                try:
                    proj_data = json.loads(E.project_json.read_text(encoding="utf-8"))
                    meta_fields: List[Tuple[str, str]] = [
                        ("title", str(proj_data.get("title", ""))),
                        ("nextEpisode", str(proj_data.get("nextEpisode", ""))),
                    ]
                    for idx_ec, ec in enumerate(proj_data.get("endCard") or []):
                        meta_fields.append((f"endCard[{idx_ec}]", str(ec)))
                    for sk, sv in (proj_data.get("speakerLabels") or {}).items():
                        meta_fields.append((f"speakerLabels.{sk}", str(sv)))
                    for fname, fval in meta_fields:
                        if fval and (VIETNAMESE_DIACRITIC_RE.search(fval) or re.search(r"\b(TẬP|CHƯƠNG|HẾT TẬP)\b", fval, re.IGNORECASE)):
                            err(
                                "VIETNAMESE_LEAK_IN_EN_META",
                                f"English project.json field '{fname}' contains Vietnamese text: {fval!r}",
                                field=fname,
                            )
                except Exception:
                    pass

            thumb_cfg_path = E.script_dir / "thumbnails.json"
            if thumb_cfg_path.exists():
                try:
                    tdata = json.loads(thumb_cfg_path.read_text(encoding="utf-8"))
                    for tkey in ("hook", "episodeBadge", "subtitle", "seriesTitle"):
                        tval = str(tdata.get(tkey, ""))
                        if tval and (VIETNAMESE_DIACRITIC_RE.search(tval) or re.search(r"\b(TẬP|CHƯƠNG)\b", tval, re.IGNORECASE)):
                            err(
                                "VIETNAMESE_LEAK_IN_EN_THUMBNAIL",
                                f"English thumbnails.json field '{tkey}' contains Vietnamese text: {tval!r}",
                                field=tkey,
                            )
                except Exception:
                    pass

    # 2. shots.json schema validation
    shots: List[Dict[str, Any]] = []
    if not E.shots_json.exists():
        err("MISSING_SHOTS", f"Missing {E.shots_json}")
    else:
        shots = json.loads(E.shots_json.read_text(encoding="utf-8"))
        for idx, s in enumerate(shots):
            img = s.get("img")
            lid = s.get("line")
            if not img:
                err("SHOT_NO_IMG", f"Shot index {idx} missing 'img'")
            if lid and line_ids and lid not in line_ids:
                err("SHOT_BAD_LINE", f"Shot '{img}' references unknown line '{lid}'", shot=img, line=lid)
            if s.get("shakeAt") and line_ids and s["shakeAt"] not in line_ids:
                err("SHOT_BAD_SHAKE_AT", f"Shot '{img}' shakeAt references unknown line '{s['shakeAt']}'", shot=img)
            if s.get("flashAt") and line_ids and s["flashAt"] not in line_ids:
                err("SHOT_BAD_FLASH_AT", f"Shot '{img}' flashAt references unknown line '{s['flashAt']}'", shot=img)
            alt = s.get("alt")
            alt_img: Optional[str] = None
            if alt is not None:
                if isinstance(alt, str):
                    alt_img = alt
                elif isinstance(alt, dict) and alt.get("img"):
                    alt_img = str(alt["img"])
                    if alt.get("at") and line_ids and alt["at"] not in line_ids:
                        err("ALT_BAD_LINE", f"Shot '{img}' alt.at references unknown line '{alt['at']}'", shot=img)
                else:
                    err("SHOT_BAD_ALT", f"Shot '{img}' has invalid 'alt' value: {alt!r}", shot=img)

            if check_media and img:
                if not _has_image(E.img_dir, img):
                    err("MISSING_SHOT_IMAGE", f"Missing image '{img}' in {E.img_dir}", shot=img)
                if alt_img and not _has_image(E.img_dir, alt_img):
                    err("MISSING_ALT_IMAGE", f"Missing pose variant image '{alt_img}' in {E.img_dir}", shot=img, alt=alt_img)

    # 3. prompts.json: Tri-Ref existence + Intra-Chapter Stage Drift + missing ref hints
    prompts_shots: List[Dict[str, Any]] = []
    if E.prompts_json.exists():
        pdata = json.loads(E.prompts_json.read_text(encoding="utf-8"))
        prompts_shots = pdata.get("shots") or []
        shot_names = {s.get("name") for s in prompts_shots if s.get("name")}
        asset_kws = _extract_asset_keywords(E)

        # Index all available higher-stage sheets on disk so we can detect unused stage switches
        # e.g. tham_tich__stage02_abyss_bloodbone -> keywords {'abyss', 'blood', 'bone', 'bloodbone', ...}
        stage_sheets_on_disk: Dict[str, List[Tuple[int, str, set[str]]]] = {}
        if E.refs_dir.exists():
            for f in sorted(E.refs_dir.iterdir()):
                if not f.is_file() or f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                    continue
                m_st = STAGE_RE.match(f.stem)
                if not m_st:
                    continue
                b_slug = m_st.group(1).lower()
                st_num = int(m_st.group(2))
                raw_label = f.stem.split(f"__stage{m_st.group(2)}", 1)[-1].strip("_")
                label_tokens = {tok for tok in re.split(r"[^a-z0-9]+", raw_label.lower()) if len(tok) >= 3}
                # Expand compound tokens like bloodbone -> blood, bone; ashcloak -> ash, cloak
                for sub in ("blood", "bone", "abyss", "mask", "masked", "cloak", "ash", "torn", "tattered", "wounded", "injured", "gaunt", "scar", "armor", "elder", "senior"):
                    if sub in raw_label.lower():
                        label_tokens.add(sub)
                stage_sheets_on_disk.setdefault(b_slug, []).append((st_num, f.stem, label_tokens))

        # Track highest active character stage per base slug in chronological shot order
        active_stage: Dict[str, Tuple[int, str, str]] = {}  # base_slug -> (stage_num, shot_name, stem)

        for ps in prompts_shots:
            sname = ps.get("name", "?")
            sline = ps.get("line", "")
            scene_low = str(ps.get("scene", "")).lower()
            scene_ascii = _slugify(scene_low).replace("_", " ")
            refs = ps.get("refs") or []
            is_flashback = bool(ps.get("flashback") or ps.get("allow_stage_revert")) or any(
                k in scene_low for k in ("flashback", "hồi ức", "mười năm trước", "years ago", "years earlier", "memory", "remembered")
            )

            resolved_stems: Dict[str, set[str]] = {"refs": set(), "locations": set(), "props": set()}
            for r in refs:
                rp = _resolve_ref(E, r)
                if rp is None:
                    err("MISSING_REF_FILE", f"Shot '{sname}' ref '{r}' does not exist on disk", shot=sname, ref=r)
                    continue
                if str(r).startswith(("https://", "http://", "data:")):
                    continue
                parent_name = rp.parent.name
                stem = rp.stem
                if parent_name == "refs":
                    base_slug, stage_num = _parse_stage_stem(stem)
                    resolved_stems["refs"].add(base_slug)
                    prev = active_stage.get(base_slug)
                    if prev is None:
                        active_stage[base_slug] = (stage_num, sname, stem)
                    else:
                        prev_stage, prev_shot, prev_stem = prev
                        if stage_num > prev_stage:
                            active_stage[base_slug] = (stage_num, sname, stem)
                        elif stage_num < prev_stage and not is_flashback:
                            err(
                                "STAGE_DRIFT",
                                f"Shot '{sname}' (line {sline}) reverted '{base_slug}' to Stage {stage_num} ('{stem}') "
                                f"after '{prev_shot}' already switched to Stage {prev_stage} ('{prev_stem}'). "
                                f"Use '{prev_stem}' or mark shot with \"flashback\": true.",
                                shot=sname,
                                line=sline,
                                character=base_slug,
                                expected_ref=prev_stem,
                                actual_ref=stem,
                            )
                    # Check if a higher-stage ref exists on disk and the scene text matches its stage keywords
                    if not is_flashback and base_slug in stage_sheets_on_disk:
                        for st_num, st_stem, kws in stage_sheets_on_disk[base_slug]:
                            if st_num > stage_num and kws:
                                hits = sorted(k for k in kws if k in scene_low or k in scene_ascii)
                                if len(hits) >= 2 or (len(hits) == 1 and hits[0] in ("abyss", "masked", "cloak", "gaunt", "tattered", "wounded")):
                                    warn(
                                        "STAGE_MISMATCH_HINT",
                                        f"Shot '{sname}' (line {sline}) uses Stage {stage_num} '{stem}', "
                                        f"but scene matches Stage {st_num} '{st_stem}' cues {hits}.",
                                        shot=sname,
                                        line=sline,
                                        character=base_slug,
                                        suggested_ref=st_stem,
                                        matched_cues=hits,
                                    )
                elif parent_name == "locations":
                    resolved_stems["locations"].add(stem.lower())
                elif parent_name == "props":
                    resolved_stems["props"].add(stem.lower())

            # Warn when scene text explicitly names an on-disk ref/location/prop without attaching it
            for bucket in ("refs", "locations", "props"):
                for base_slug, kws in asset_kws[bucket].items():
                    if base_slug in resolved_stems[bucket]:
                        continue
                    for kw in kws:
                        if kw in scene_low or kw in scene_ascii:
                            warn(
                                f"MISSING_{bucket[:-1].upper()}_REF",
                                f"Shot '{sname}' mentions '{kw}' but does not attach 02_cast/{bucket}/{base_slug}.*",
                                shot=sname,
                                bucket=bucket,
                                asset=base_slug,
                            )
                            break

        # Validate variants
        seen_variants: set[str] = set()
        for v in pdata.get("variants") or []:
            v_of = v.get("of", "")
            v_name = v.get("name", f"{v_of}b")
            if v_of and v_of not in shot_names:
                err("VARIANT_UNKNOWN_SHOT", f"Variant '{v_name}' targets unknown base shot '{v_of}'", variant=v_name, of=v_of)
            if v_name in seen_variants:
                err("VARIANT_DUPLICATE", f"Duplicate variant name '{v_name}'", variant=v_name)
            seen_variants.add(v_name)

    return {
        "ok": len(errors) == 0,
        "episode": str(E.root),
        "language": lang,
        "tiered": E.is_tiered,
        "counts": {
            "lines": len(lines),
            "shots": len(shots),
            "prompts": len(prompts_shots),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        "errors": errors,
        "warnings": warnings,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Pre-flight consistency & schema validator for motion-comic-film")
    ap.add_argument("project", help="Episode directory")
    ap.add_argument("--check-media", action="store_true", help="Also verify voice WAVs and shot/variant image files exist")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on warnings too")
    ap.add_argument("--json", action="store_true", help="Output JSON report")
    args = ap.parse_args()

    report = validate_episode(args.project, check_media=args.check_media)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        c = report["counts"]
        status = "PASS" if report["ok"] else "FAIL"
        print(f"[{status}] {report['episode']} — lines={c['lines']}, shots={c['shots']}, errors={c['errors']}, warnings={c['warnings']}")
        for e in report["errors"]:
            print(f"  ERROR [{e['code']}]: {e['message']}")
        for w in report["warnings"]:
            print(f"  WARN  [{w['code']}]: {w['message']}")

    if not report["ok"] or (args.strict and report["warnings"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
