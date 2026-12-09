#!/usr/bin/env python3
"""
Build validated Flow2API batch jobs (.jsonl) from prompts.json.

Supports BOTH Clean 3-Tier Studio Layout (02_cast/refs, 02_cast/locations,
03_episodes/ep_NNN/script/prompts.json -> .build/out/jobs.jsonl) and Legacy Flat Layout.
Validates every image and video job against the exact Flow2API model registry before
writing jobs.jsonl (catching retired models, bad aspect/size/duration, or invalid ref counts).

Usage:
  python3 make_jobs.py <ep_dir> [--only s03,s07] [--variants] [--model gemini-3.1-flash-image] [--size 1K]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow2api_client import (
    ALL_MODELS,
    IMAGE_MODELS,
    VIDEO_MODELS,
    Flow2APIValidationError,
    get_model_kind,
    validate_and_build_payload,
)
from layout import EpisodePaths, resolve_episode


def resolve_ref_path(E: EpisodePaths, ref: str) -> str:
    if ref.startswith(("https://", "http://", "data:")):
        return ref
    candidates = [
        Path(ref),
        E.root / ref,
        E.cast_dir / ref,
        E.refs_dir / ref,
        E.locations_dir / ref,
        E.props_dir / ref,
        E.img_dir / ref,
    ]
    for c in candidates:
        if c.exists() and c.is_file():
            return str(c.resolve())
    raise Flow2APIValidationError(f"Không tìm thấy ảnh tham chiếu '{ref}' trong {E.cast_dir} hoặc {E.root}")


def find_shot_image(E: EpisodePaths, name: str) -> str:
    for ext in (".jpg", ".png", ".webp", ".jpeg"):
        p = E.img_dir / f"{name}{ext}"
        if p.exists():
            return str(p.resolve())
    raise Flow2APIValidationError(f"Ảnh gốc '{name}' chưa tồn tại trong {E.img_dir}")


def build_jobs(
    E: EpisodePaths,
    *,
    only: Optional[set] = None,
    variants: bool = False,
    default_model: str = "gemini-3.1-flash-image",
    default_size: str = "1K",
    default_aspect: Optional[str] = None,
) -> List[dict]:
    pr = json.loads(E.prompts_json.read_text(encoding="utf-8"))
    aspect_fallback = default_aspect or pr.get("aspect", "9:16")
    jobs: List[dict] = []

    if variants:
        for v in pr.get("variants", []):
            if only and v["of"] not in only and v.get("name") not in only:
                continue
            model = v.get("model", default_model)
            aspect = v.get("aspect", aspect_fallback)
            size = v.get("size", default_size)
            ref_path = find_shot_image(E, v["of"])
            prompt = pr.get("edit", "") + v["change"]
            # Contract validation (dry check; does not send network requests)
            validate_and_build_payload(
                model=model,
                prompt=prompt,
                aspect_ratio=aspect,
                image_size=size,
                refs=[ref_path],
            )
            jobs.append({
                "kind": "image",
                "prompt": prompt,
                "model": model,
                "aspect": aspect,
                "size": size,
                "ref": [ref_path],
                "out": str(E.img_dir),
                "name": v.get("name", v["of"] + "b"),
            })
        return jobs

    for s in pr.get("shots", []):
        if only and s["name"] not in only:
            continue
        model = s.get("model", default_model)
        kind = get_model_kind(model)
        aspect = s.get("aspect", aspect_fallback)
        refs = [resolve_ref_path(E, r) for r in s.get("refs", [])]
        prompt = pr.get("style", "") + s["scene"]

        if kind == "image":
            size = s.get("size", default_size)
            validate_and_build_payload(
                model=model,
                prompt=prompt,
                aspect_ratio=aspect,
                image_size=size,
                refs=refs,
            )
            jobs.append({
                "kind": "image",
                "prompt": prompt,
                "model": model,
                "aspect": aspect,
                "size": size,
                "ref": refs,
                "out": str(E.img_dir),
                "name": s["name"],
            })
        else:
            mode = s.get("mode", VIDEO_MODELS[model]["defaultMode"])
            dur = s.get("duration", VIDEO_MODELS[model]["modeDefaults"][mode]["durationSeconds"])
            source_id = s.get("source_media_id")
            validate_and_build_payload(
                model=model,
                prompt=prompt,
                aspect_ratio=aspect,
                mode=mode,
                duration_seconds=dur,
                refs=refs,
                source_media_id=source_id,
            )
            job = {
                "kind": "video",
                "prompt": prompt,
                "model": model,
                "mode": mode,
                "aspect": aspect,
                "duration": int(dur),
                "ref": refs,
                "out": str(E.clips_dir),
                "name": s["name"],
            }
            if source_id:
                job["source_media_id"] = source_id
            jobs.append(job)

    return jobs


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate validated Flow2API batch jobs.jsonl from prompts.json")
    ap.add_argument("project", help="Episode directory (3-tier or flat)")
    ap.add_argument("--only", default="", help="Comma-separated shot names to include")
    ap.add_argument("--variants", action="store_true", help="Generate variant edit jobs instead of base shots")
    ap.add_argument("--model", default="gemini-3.1-flash-image", help=f"Default model ({', '.join(ALL_MODELS.keys())})")
    ap.add_argument("--size", default="1K", help="Default image size (1K, 2K, 4K)")
    ap.add_argument("--aspect", default=None, help="Override aspect ratio")
    args = ap.parse_args()

    E = resolve_episode(args.project)
    only = set(x.strip() for x in args.only.split(",") if x.strip()) or None
    jobs = build_jobs(
        E,
        only=only,
        variants=args.variants,
        default_model=args.model,
        default_size=args.size,
        default_aspect=args.aspect,
    )
    out = E.out_dir / ("jobs-variants.jsonl" if args.variants else "jobs.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(j, ensure_ascii=False) for j in jobs) + ("\n" if jobs else ""), encoding="utf-8")
    print(f"{len(jobs)} validated paid generations -> {out}")


if __name__ == "__main__":
    main()
