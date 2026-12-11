#!/usr/bin/env python3
"""
Two-Layer Thumbnail & Channel Logo Production Tool for motion-comic-film.

  Layer 1 (AI Key Art — Clean, Tri-Ref Locked, ZERO AI Text):
    python3 make_thumbnails.py <ep_dir> --gen-jobs [--hook "BỊ MÓC\\nKIẾM CỐT!"] [--subtitle "..."] [--refs r1,r2]
    -> writes `<ep_dir>/script/thumbnails.json` and `.build/out/jobs-thumbnails.jsonl`
       containing 2 validated Flow2API jobs (`thumb_16x9_raw` + `thumb_9x16_raw`).

  Layer 2 (Zero-Cost Crisp Vietnamese Typography + Brand Emblem Overlay):
    python3 make_thumbnails.py <ep_dir> --compose
    -> composites `media/thumbnails/thumb_16x9.jpg` (1280x720 YouTube HD, safe-zone aware)
       and `media/thumbnails/thumb_9x16.jpg` (1080x1920 TikTok/Shorts/Reels HD, safe-zone aware).

  Brand Logo Prep (Key Black Background -> Transparent PNG Emblem):
    python3 make_thumbnails.py <ep_dir> --prep-logo <raw_logo.jpg>
    -> writes clean anti-aliased transparent `02_cast/brand/logo.png` (512x512).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow2api_client import validate_and_build_payload
from layout import EpisodePaths, resolve_episode
from make_jobs import resolve_ref_path

THUMB_STYLE_16X9 = (
    "Ultra-dramatic 16:9 widescreen YouTube motion-comic key-art thumbnail illustration, "
    "high-craft East-Asian dark xianxia manhua ink-and-cel style matching the reference sheets. "
    "COMPOSITION RULE: Place the main character(s) and hero glowing prop prominently on the RIGHT 55% of the frame, "
    "with dramatic dark stormy atmospheric negative space on the LEFT 42% so a title can sit cleanly on the left. "
    "Intense rim lighting, high visual contrast, expressive emotion, crisp ink lines. "
    "STRICTLY NO text, NO letters, NO numbers, NO logos, NO UI, NO watermarks.\nKey Art Scene: "
)

THUMB_STYLE_9X16 = (
    "Ultra-dramatic 9:16 vertical TikTok / YouTube Shorts motion-comic poster key-art illustration, "
    "high-craft East-Asian dark xianxia manhua ink-and-cel style matching the reference sheets. "
    "COMPOSITION RULE: Center the character's intense expressive face and glowing hero prop in the UPPER-MIDDLE band (18%-62% from top), "
    "keeping the top 15% and lower 32% darker and atmospheric so a vertical title and episode badge remain crystal-clear. "
    "Intense rim lighting, dramatic rain/embers, high contrast, crisp ink lines. "
    "STRICTLY NO text, NO letters, NO numbers, NO logos, NO UI, NO watermarks.\nKey Art Scene: "
)


THUMB_STYLE_16X9_EN = (
    "Ultra-dramatic 16:9 widescreen YouTube dark progression fantasy motion-comic key-art thumbnail illustration, "
    "high-craft atmospheric graphic-novel ink-and-cel style matching the reference sheets. "
    "COMPOSITION RULE: Place the main character(s) and hero glowing prop prominently on the RIGHT 55% of the frame, "
    "with dramatic dark stormy atmospheric negative space on the LEFT 42% so a bold headline sits cleanly on the left. "
    "Intense rim lighting, high visual contrast, expressive emotion, crisp ink lines. "
    "STRICTLY NO text, NO letters, NO numbers, NO logos, NO UI, NO watermarks.\nKey Art Scene: "
)

THUMB_STYLE_9X16_EN = (
    "Ultra-dramatic 9:16 vertical TikTok / YouTube Shorts dark progression fantasy motion-comic poster key-art illustration, "
    "high-craft atmospheric graphic-novel ink-and-cel style matching the reference sheets. "
    "COMPOSITION RULE: Center the character's intense expressive face and glowing hero prop in the UPPER-MIDDLE band (18%-62% from top), "
    "keeping the top 15% and lower 32% darker and atmospheric so a vertical title remains crystal-clear. "
    "Intense rim lighting, dramatic rain/embers, high contrast, crisp ink lines. "
    "STRICTLY NO text, NO letters, NO numbers, NO logos, NO UI, NO watermarks.\nKey Art Scene: "
)


def _episode_lang(E: EpisodePaths, proj: Dict[str, Any]) -> str:
    plang = str(proj.get("language", "")).strip().lower()
    if plang in ("vi", "en"):
        return plang
    if E.novel_dir and (E.novel_dir / "novel.json").exists():
        try:
            n = json.loads((E.novel_dir / "novel.json").read_text(encoding="utf-8"))
            nlang = str(n.get("language", "")).strip().lower()
            if nlang in ("vi", "en"):
                return nlang
        except Exception:
            pass
    return "vi"


def prep_transparent_logo(src_path: Path, dst_png: Path, size: int = 512) -> Path:
    """Convert a generated dark/black-background emblem into a clean transparent PNG watermark."""
    dst_png.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image, ImageFilter

        im = Image.open(src_path).convert("RGBA")
        w, h = im.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        im = im.crop((left, top, left + side, top + side)).resize((size, size), Image.Resampling.LANCZOS)

        px = im.load()
        for y in range(size):
            for x in range(size):
                r, g, b, _ = px[x, y]
                lum = max(r, g, b)
                sat = max(r, g, b) - min(r, g, b)
                score = lum + sat * 0.5
                if score <= 24:
                    a = 0
                elif score < 62:
                    a = int((score - 24) / (62 - 24) * 255)
                else:
                    a = 255
                px[x, y] = (r, g, b, a)

        r_ch, g_ch, b_ch, a_ch = im.split()
        a_ch = a_ch.filter(ImageFilter.GaussianBlur(0.6))
        im = Image.merge("RGBA", (r_ch, g_ch, b_ch, a_ch))
        im.save(dst_png, format="PNG")
        return dst_png
    except ImportError:
        # Zero-dependency ffmpeg fallback: center-square crop -> scale -> colorkey pure black
        vf = (
            f"crop=min(iw\\,ih):min(iw\\,ih),scale={size}:{size}:flags=lanczos,"
            "format=rgba,colorkey=0x000000:0.14:0.10"
        )
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-i", str(src_path), "-vf", vf, "-frames:v", "1", str(dst_png)],
            check=True,
        )
        return dst_png


def load_brand(E: EpisodePaths) -> Dict[str, Any]:
    if E.brand_json.exists():
        return json.loads(E.brand_json.read_text(encoding="utf-8"))
    return {}


def build_thumbnail_jobs(
    E: EpisodePaths,
    *,
    hook: str,
    subtitle: str = "",
    episode_badge: Optional[str] = None,
    scene_16x9: Optional[str] = None,
    scene_9x16: Optional[str] = None,
    refs: Optional[List[str]] = None,
    model: str = "gemini-3.1-flash-image",
    size: str = "1K",
) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    proj = json.loads(E.project_json.read_text(encoding="utf-8")) if E.project_json.exists() else {}
    lang = _episode_lang(E, proj)
    raw_title = proj.get("title", "UNTITLED")
    parts = [p.strip() for p in raw_title.split("—", 1)]
    series_title = parts[0]
    ep_sub = subtitle or (parts[1] if len(parts) > 1 else "")
    ch_num = int(proj.get("source_chapter", 1) or 1)
    default_badge = f"EP {ch_num:02d}" if lang == "en" else f"TẬP {ch_num:02d}"
    badge = default_badge if episode_badge is None else episode_badge

    resolved_refs = [resolve_ref_path(E, r) for r in (refs or [])]
    default_scene = (
        f"Climactic dramatic key visual for {series_title} ({ep_sub}). "
        f"Preserve exact faces, outfits, and hero props from the attached reference sheets."
    )
    sc16 = scene_16x9 or default_scene
    sc9 = scene_9x16 or sc16

    p16 = (THUMB_STYLE_16X9_EN if lang == "en" else THUMB_STYLE_16X9) + sc16
    p9 = (THUMB_STYLE_9X16_EN if lang == "en" else THUMB_STYLE_9X16) + sc9

    # Validate both jobs against exact Flow2API model registry contract
    validate_and_build_payload(model=model, prompt=p16, aspect_ratio="16:9", image_size=size, refs=resolved_refs)
    validate_and_build_payload(model=model, prompt=p9, aspect_ratio="9:16", image_size=size, refs=resolved_refs)

    E.thumbnails_dir.mkdir(parents=True, exist_ok=True)
    jobs = [
        {
            "kind": "image",
            "prompt": p16,
            "model": model,
            "aspect": "16:9",
            "size": size,
            "ref": resolved_refs,
            "out": str(E.thumbnails_dir),
            "name": "thumb_16x9_raw",
        },
        {
            "kind": "image",
            "prompt": p9,
            "model": model,
            "aspect": "9:16",
            "size": size,
            "ref": resolved_refs,
            "out": str(E.thumbnails_dir),
            "name": "thumb_9x16_raw",
        },
    ]

    meta = {
        "seriesTitle": series_title,
        "episodeBadge": badge,
        "hook": hook,
        "subtitle": ep_sub,
        "refs": refs or [],
        "scene_16x9": sc16,
        "scene_9x16": sc9,
    }
    return meta, jobs


def compose_thumbnails(E: EpisodePaths) -> List[Path]:
    cfg_path = E.script_dir / "thumbnails.json"
    if not cfg_path.exists():
        raise SystemExit(f"Missing {cfg_path}. Run with --gen-jobs first.")
    meta = json.loads(cfg_path.read_text(encoding="utf-8"))
    brand = load_brand(E)
    composer = Path(__file__).resolve().parent / "compose_thumbnail.mjs"
    outputs: List[Path] = []

    for aspect, raw_stem, out_name in (
        ("16:9", "thumb_16x9_raw", "thumb_16x9.jpg"),
        ("9:16", "thumb_9x16_raw", "thumb_9x16.jpg"),
    ):
        raw_file = None
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            cand = E.thumbnails_dir / f"{raw_stem}{ext}"
            if cand.exists():
                raw_file = cand
                break
        if raw_file is None:
            print(f"[skip] missing raw key art {E.thumbnails_dir / raw_stem}.*", file=sys.stderr)
            continue

        out_file = E.thumbnails_dir / out_name
        spec = {
            "rawImage": str(raw_file.resolve()),
            "outImage": str(out_file.resolve()),
            "aspect": aspect,
            "seriesTitle": meta.get("seriesTitle", ""),
            "episodeBadge": meta.get("episodeBadge", ""),
            "hook": meta.get("hook", ""),
            "subtitle": meta.get("subtitle", ""),
            "channelName": brand.get("channel_name", ""),
            "handle": brand.get("handle", ""),
            "logoPath": str(E.logo_png.resolve()) if E.logo_png.exists() else "",
            "accentColor": brand.get("accent_color", "#c82622"),
            "goldColor": brand.get("gold_color", "#e5c17b"),
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(spec, tf, ensure_ascii=False, indent=2)
            tf_path = Path(tf.name)
        try:
            subprocess.run(["node", str(composer), str(tf_path)], check=True)
            outputs.append(out_file)
        finally:
            tf_path.unlink(missing_ok=True)
    return outputs


def main() -> None:
    ap = argparse.ArgumentParser(description="Two-layer 16:9 & 9:16 Thumbnail & Brand Logo pipeline")
    ap.add_argument("project", help="Episode directory")
    ap.add_argument("--gen-jobs", action="store_true", help="Write script/thumbnails.json and .build/out/jobs-thumbnails.jsonl")
    ap.add_argument("--compose", action="store_true", help="Overlay crisp Vietnamese typography + brand emblem onto raw key art")
    ap.add_argument("--prep-logo", default="", help="Key black background from a generated logo image -> 02_cast/brand/logo.png")
    ap.add_argument("--hook", default="", help="Short punchy 2-5 word headline (use \\n for line break)")
    ap.add_argument("--subtitle", default="", help="Optional episode subtitle line")
    ap.add_argument("--badge", default=None, help="Episode badge (default: EP NN for EN, TẬP NN for VI; pass empty string '' or --no-badge to omit)")
    ap.add_argument("--no-badge", action="store_true", help="Omit episode badge from thumbnail (recommended for higher CTR with new viewers)")
    ap.add_argument("--scene-16x9", default="", help="Key art visual prompt for 16:9 YouTube thumbnail")
    ap.add_argument("--scene-9x16", default="", help="Key art visual prompt for 9:16 vertical thumbnail")
    ap.add_argument("--refs", default="", help="Comma-separated ref files (refs/, locations/, props/)")
    ap.add_argument("--model", default="gemini-3.1-flash-image", help="Flow2API image model")
    ap.add_argument("--size", default="1K", help="Image size (1K, 2K, 4K)")
    args = ap.parse_args()

    E = resolve_episode(args.project)

    if args.prep_logo:
        dst = prep_transparent_logo(Path(args.prep_logo).expanduser().resolve(), E.logo_png)
        print(f"wrote transparent brand logo -> {dst}")

    if args.gen_jobs:
        proj = json.loads(E.project_json.read_text(encoding="utf-8")) if E.project_json.exists() else {}
        lang = _episode_lang(E, proj)
        default_hook = "THE OATH BEGINS" if lang == "en" else "KHỞI ĐẦU HUYẾT THỀ"
        hook_text = args.hook.replace("\\n", "\n") if args.hook else default_hook
        ref_list = [x.strip() for x in args.refs.split(",") if x.strip()]
        badge_val = "" if args.no_badge else args.badge
        meta, jobs = build_thumbnail_jobs(
            E,
            hook=hook_text,
            subtitle=args.subtitle,
            episode_badge=badge_val,
            scene_16x9=args.scene_16x9 or None,
            scene_9x16=args.scene_9x16 or None,
            refs=ref_list,
            model=args.model,
            size=args.size,
        )
        E.script_dir.mkdir(parents=True, exist_ok=True)
        (E.script_dir / "thumbnails.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        E.out_dir.mkdir(parents=True, exist_ok=True)
        jobs_path = E.out_dir / "jobs-thumbnails.jsonl"
        jobs_path.write_text("\n".join(json.dumps(j, ensure_ascii=False) for j in jobs) + "\n", encoding="utf-8")
        print(f"{len(jobs)} validated thumbnail key-art jobs -> {jobs_path}")

    if args.compose:
        outs = compose_thumbnails(E)
        print(json.dumps({"ok": len(outs) > 0, "thumbnails": [str(p) for p in outs]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
