#!/usr/bin/env python3
"""
Shared path resolver supporting BOTH:
  - Clean 3-Tier Studio Layout:
      <series>/01_novel/
      <series>/02_cast/          (CHARACTER-DOSSIER.md, voices.json, refs/, locations/, props/)
      <series>/03_episodes/ep_NNN/
          ├── STUDIO_BOARD.html
          ├── film.mp4
          ├── script/            (project.json, lines.json, shots.json, prompts.json, sfx_prompts.json)
          ├── media/             (img/, clips/, voice/, sfx/)
          └── .build/            (index.html, fonts.css, timing.json, cues.json, sfx.json, hi/, hyperframes/, out/)
  - Legacy Flat Layout (backward compatible when script/ & .build/ do not exist).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class EpisodePaths:
    root: Path
    is_tiered: bool
    script_dir: Path
    media_dir: Path
    build_dir: Path
    img_dir: Path
    hi_dir: Path
    clips_dir: Path
    voice_dir: Path
    sfx_dir: Path
    out_dir: Path
    hyperframes_dir: Path
    cast_dir: Path
    refs_dir: Path
    locations_dir: Path
    props_dir: Path
    brand_dir: Path
    thumbnails_dir: Path
    novel_dir: Optional[Path]

    @property
    def project_json(self) -> Path: return self.script_dir / "project.json"
    @property
    def lines_json(self) -> Path: return self.script_dir / "lines.json"
    @property
    def shots_json(self) -> Path: return self.script_dir / "shots.json"
    @property
    def prompts_json(self) -> Path: return self.script_dir / "prompts.json"
    @property
    def sfx_prompts_json(self) -> Path: return self.script_dir / "sfx_prompts.json"
    @property
    def brand_json(self) -> Path: return self.brand_dir / "brand.json"
    @property
    def logo_png(self) -> Path: return self.brand_dir / "logo.png"
    @property
    def voices_json(self) -> Path:
        ep_v = self.script_dir / "voices.json"
        if ep_v.exists():
            return ep_v
        shared_v = self.cast_dir / "voices.json"
        return shared_v if shared_v.exists() else ep_v

    @property
    def timing_json(self) -> Path: return self.build_dir / "timing.json"
    @property
    def cues_json(self) -> Path: return self.build_dir / "cues.json"
    @property
    def sfx_json(self) -> Path: return self.build_dir / "sfx.json"
    @property
    def stage_html(self) -> Path: return self.build_dir / "index.html"


def resolve_episode(ep_dir: str | Path, force_tiered: bool = False) -> EpisodePaths:
    P = Path(ep_dir).expanduser().resolve()
    tiered = force_tiered or (P / "script").exists() or (P / ".build").exists()

    series_root = P.parent.parent if P.parent.name == "03_episodes" else None
    novel_dir: Optional[Path] = None
    if series_root and (series_root / "01_novel").exists():
        novel_dir = series_root / "01_novel"
    elif (P.parent.parent / "novel.json").exists():
        novel_dir = P.parent.parent

    if tiered:
        cast_dir = (series_root / "02_cast") if series_root else (P / "02_cast")
        return EpisodePaths(
            root=P,
            is_tiered=True,
            script_dir=P / "script",
            media_dir=P / "media",
            build_dir=P / ".build",
            img_dir=P / "media" / "img",
            hi_dir=P / ".build" / "hi",
            clips_dir=P / "media" / "clips",
            voice_dir=P / "media" / "voice",
            sfx_dir=P / "media" / "sfx",
            out_dir=P / ".build" / "out",
            hyperframes_dir=P / ".build" / "hyperframes",
            cast_dir=cast_dir,
            refs_dir=cast_dir / "refs",
            locations_dir=cast_dir / "locations",
            props_dir=cast_dir / "props",
            brand_dir=cast_dir / "brand",
            thumbnails_dir=P / "media" / "thumbnails",
            novel_dir=novel_dir,
        )

    return EpisodePaths(
        root=P,
        is_tiered=False,
        script_dir=P,
        media_dir=P,
        build_dir=P,
        img_dir=P / "img",
        hi_dir=P / "img" / "hi",
        clips_dir=P / "clips",
        voice_dir=P / "voice",
        sfx_dir=P / "sfx",
        out_dir=P / "out",
        hyperframes_dir=P / "hyperframes",
        cast_dir=P,
        refs_dir=P / "refs",
        locations_dir=P / "locations",
        props_dir=P / "props",
        brand_dir=P / "brand",
        thumbnails_dir=P / "thumbnails",
        novel_dir=novel_dir,
    )
