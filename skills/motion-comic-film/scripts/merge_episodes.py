#!/usr/bin/env python3
"""
Long-Form Multi-Chapter Episode Merger & YouTube Upload Pack Builder (16:9 Cinema Standard).

Workflow:
  1. Prepare chapter configs for seamless bundling (no duplicate intros/outros in the middle):
       python3 merge_episodes.py <series_dir> --chapters 1,2,3 --episode-num 1 \
         --episode-title "Bị Móc Kiếm Cốt & Huyết Thề Dưới Đáy Vực" \
         --next-episode "Tập 02 — Bóng Ma Trở Về & Lễ Thành Đạo" \
         --aspect 16:9 --prep-chapters
  2. Render each chapter independently (`ep_001/film.mp4`, `ep_002/film.mp4`, `ep_003/film.mp4`).
  3. Merge seamlessly with 3.2s cinematic Chapter Intertitle Cards + resonant gong transitions
     and generate exact YouTube Chapter timestamps + `YT_EP01_upload_pack.md`:
       python3 merge_episodes.py <series_dir> --chapters 1,2,3 --episode-num 1 \
         --episode-title "Bị Móc Kiếm Cốt & Huyết Thề Dưới Đáy Vực" \
         --next-episode "Tập 02 — Bóng Ma Trở Về & Lễ Thành Đạo" --merge
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layout import resolve_episode


def format_yt_timestamp(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def ffprobe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return float(out)


def read_json(path: Path, default: Any = None) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def detect_series_language(series_root: Path, explicit: str | None = None, chapters: List[int] | None = None) -> str:
    if explicit and explicit.lower() in ("vi", "en"):
        return explicit.lower()
    novel = read_json(series_root / "01_novel" / "novel.json", {})
    lang = str(novel.get("language", "")).strip().lower()
    if lang in ("vi", "en"):
        return lang
    for ch in (chapters or [1]):
        proj = read_json(series_root / "03_episodes" / f"ep_{ch:03d}" / "script" / "project.json", {})
        plang = str(proj.get("language", "")).strip().lower()
        if plang in ("vi", "en"):
            return plang
    return "vi"


def chapter_title_from_series(series_root: Path, ch_num: int, *, lang: str | None = None) -> Tuple[str, str]:
    """Return (series_title, chapter_title) from 01_novel or 03_episodes/ep_NNN/script/project.json."""
    resolved_lang = detect_series_language(series_root, lang, [ch_num])
    novel = read_json(series_root / "01_novel" / "novel.json", {})
    series_title = novel.get("title", "")
    ch_sum = read_json(series_root / "01_novel" / "summaries" / "chapters" / f"ch_{ch_num:03d}.json", {})
    ch_title = ch_sum.get("title", "")
    proj = read_json(series_root / "03_episodes" / f"ep_{ch_num:03d}" / "script" / "project.json", {})
    if not series_title or not ch_title:
        parts = [p.strip() for p in proj.get("title", "").split("—", 1)]
        if not series_title and parts:
            series_title = parts[0]
        if not ch_title and len(parts) > 1:
            ch_title = parts[1]
    fallback_ch = f"Chapter {ch_num}" if resolved_lang == "en" else f"Chương {ch_num}"
    return series_title or series_root.name, ch_title or fallback_ch


def prep_chapters_for_bundle(
    series_root: Path,
    chapters: List[int],
    *,
    episode_num: int,
    episode_title: str,
    next_episode: str = "",
    aspect: str = "16:9",
    lang: str | None = None,
) -> List[Path]:
    """Configure each chapter's project.json cleanly so intermediate chapters fade out without duplicate Outros."""
    resolved_lang = detect_series_language(series_root, lang, chapters)
    size = [1920, 1080] if aspect == "16:9" else [1080, 1920]
    updated: List[Path] = []
    for idx, ch_num in enumerate(chapters):
        ep_dir = series_root / "03_episodes" / f"ep_{ch_num:03d}"
        E = resolve_episode(ep_dir)
        proj = read_json(E.project_json, {})
        series_title, ch_title = chapter_title_from_series(series_root, ch_num, lang=resolved_lang)

        is_first = idx == 0
        is_last = idx == len(chapters) - 1

        proj["aspect"] = aspect
        proj["size"] = size
        proj["language"] = resolved_lang
        proj["source_chapter"] = ch_num
        proj["bundle_episode"] = episode_num
        proj["disableIntro"] = not is_first
        proj["disableOutro"] = not is_last
        proj["tail"] = 7.0 if is_last else 1.8
        if is_last:
            end_label = f"END OF EPISODE {episode_num:02d}" if resolved_lang == "en" else f"HẾT TẬP {episode_num:02d}"
            proj["endCard"] = [end_label, episode_title or ch_title]
            if next_episode:
                proj["nextEpisode"] = next_episode
        else:
            proj.pop("nextEpisode", None)

        E.script_dir.mkdir(parents=True, exist_ok=True)
        E.project_json.write_text(json.dumps(proj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        updated.append(E.project_json)
    return updated


def render_intertitle_clip(
    *,
    series_root: Path,
    ch_num: int,
    out_mp4: Path,
    out_jpg: Path,
    width: int = 1920,
    height: int = 1080,
    dur: float = 3.2,
    fps: int = 24,
    lang: str | None = None,
) -> Path:
    """Render a 3.2s cinematic Chapter Intertitle Card video with subtle bronze temple gong transition."""
    resolved_lang = detect_series_language(series_root, lang, [ch_num])
    series_title, ch_title = chapter_title_from_series(series_root, ch_num, lang=resolved_lang)
    brand = read_json(series_root / "02_cast" / "brand" / "brand.json", {})
    logo = series_root / "02_cast" / "brand" / "logo.png"

    spec = {
        "outImage": str(out_jpg.resolve()),
        "width": width,
        "height": height,
        "chapterLabel": f"CHAPTER {ch_num:02d}" if resolved_lang == "en" else f"CHƯƠNG {ch_num:02d}",
        "chapterTitle": ch_title,
        "seriesTitle": series_title,
        "channelName": brand.get("channel_name", ""),
        "logoPath": str(logo.resolve()) if logo.exists() else "",
        "accentColor": brand.get("accent_color", "#c82622"),
        "goldColor": brand.get("gold_color", "#e5c17b"),
    }
    renderer = Path(__file__).resolve().parent / "render_intertitle.mjs"
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump(spec, tf, ensure_ascii=False, indent=2)
        tf_path = Path(tf.name)
    try:
        subprocess.run(["node", str(renderer), str(tf_path)], check=True)
    finally:
        tf_path.unlink(missing_ok=True)

    # Synthesize gentle warm low bronze bell / cinematic swell + fade-in/out video card
    gong_expr = (
        "0.22*sin(2*PI*110*t)*exp(-1.25*t) + "
        "0.14*sin(2*PI*165*t)*exp(-1.55*t) + "
        "0.08*sin(2*PI*220*t)*exp(-2.10*t) + "
        "0.04*sin(2*PI*330*t)*exp(-2.80*t)"
    )
    fade_out_v = max(0.2, dur - 0.55)
    fade_out_a = max(0.2, dur - 0.65)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-loglevel", "error", "-y",
            "-loop", "1", "-framerate", str(fps), "-t", f"{dur:.2f}", "-i", str(out_jpg),
            "-f", "lavfi", "-t", f"{dur:.2f}", "-i", f"aevalsrc='{gong_expr}|({gong_expr})':s=48000:c=stereo",
            "-vf", f"scale={width}:{height}:flags=lanczos,fade=t=in:st=0:d=0.5,fade=t=out:st={fade_out_v:.2f}:d=0.55,format=yuv420p",
            "-af", f"afade=t=in:st=0:d=0.18,afade=t=out:st={fade_out_a:.2f}:d=0.65,volume=-8dB,aformat=sample_rates=48000:channel_layouts=stereo",
            "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", str(fps), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k", "-shortest",
            str(out_mp4),
        ],
        check=True,
    )
    return out_mp4


def build_upload_pack_markdown(
    *,
    series_title: str,
    channel_name: str,
    handle: str,
    episode_num: int,
    episode_title: str,
    chapters: List[Tuple[int, str, float]],  # (ch_num, ch_title, start_sec)
    total_dur: float,
    video_path: Path,
    thumb_16x9: Path | None,
    thumb_9x16: Path | None,
    next_episode: str = "",
    lang: str = "vi",
) -> str:
    tag_slug = "".join(w.capitalize() for w in series_title.split())
    channel_tag = "".join(w.capitalize() for w in channel_name.split()) or "MotionComic"

    if lang == "en":
        ch_range = f"Chapters {chapters[0][0]}–{chapters[-1][0]}" if len(chapters) > 1 else f"Chapter {chapters[0][0]}"
        # Story-hook-first title for higher CTR on English YouTube feeds
        yt_title = f"{episode_title} | {series_title} ({ch_range}) — Dark Progression Fantasy"
        ts_lines = "\n".join(f"{format_yt_timestamp(t0)} Chapter {num}: {title}" for num, title, t0 in chapters)
        next_line = f"\n👉 Up Next: **{next_episode}**\n" if next_episode else ""
        return f"""# YouTube Upload Pack — {series_title} · Episode {episode_num:02d}

- **Video (16:9 Full HD):** `{video_path}` ({format_yt_timestamp(total_dur)})
- **Widescreen Thumbnail (YouTube 16:9):** `{thumb_16x9 or '(not generated)'}`
- **Vertical Poster (Shorts/TikTok 9:16):** `{thumb_9x16 or '(not generated)'}`

## Suggested High-CTR YouTube Title
```text
{yt_title}
```

## Description & Chapters (Copy-Paste into YouTube Studio)
```text
⚔️ {episode_title} — {series_title.upper()} ({ch_range})
An original Dark Progression Fantasy Motion Comic by {channel_name} ({handle}).

⏱ CHAPTERS:
{ts_lines}
{next_line}
📌 Original illustrated dark fantasy story with consistent character art, immersive narration, and cinematic sound design.
👉 Subscribe to {channel_name} and turn on notifications for the next chapter!

#{channel_tag} #DarkFantasy #ProgressionFantasy #MotionComic #FantasyAudiobook #LitRPG #{tag_slug}
```

## Tags
```text
dark fantasy audiobook, progression fantasy, fantasy story, motion comic, original fantasy, dark fantasy lore, grimdark fantasy, litrpg audiobook, {series_title}, {channel_name}
```
"""

    ch_range = f"Chương {chapters[0][0]}–{chapters[-1][0]}" if len(chapters) > 1 else f"Chương {chapters[0][0]}"
    yt_title = f"[{series_title}] Tập {episode_num:02d}: {episode_title} ({ch_range}) | {channel_name}"
    ts_lines = "\n".join(f"{format_yt_timestamp(t0)} Chương {num}: {title}" for num, title, t0 in chapters)
    next_line = f"\n👉 Đón xem tiếp: **{next_episode}**\n" if next_episode else ""

    return f"""# YouTube Upload Pack — {series_title} · Tập {episode_num:02d}

- **Video (16:9 Full HD):** `{video_path}` ({format_yt_timestamp(total_dur)})
- **Thumbnail Ngang (YouTube 16:9):** `{thumb_16x9 or '(chưa tạo)'}`
- **Poster Dọc (Shorts/TikTok 9:16):** `{thumb_9x16 or '(chưa tạo)'}`

## Tiêu đề YouTube gợi ý
```text
{yt_title}
```

## Mô tả & Mốc Chương (YouTube Chapters — Copy dán trực tiếp)
```text
🔥 {series_title.upper()} — TẬP {episode_num:02d}: {episode_title} ({ch_range})
Trình chiếu độc quyền trên {channel_name} ({handle}) — Nơi từng nét mực thức tỉnh thành linh hồn.

⏱ MỤC LỤC CHƯƠNG:
{ts_lines}
{next_line}
📌 Truyện tranh động (Motion Comic) sáng tác độc bản tiếng Việt, thiết kế nhân vật – bối cảnh – đạo cụ đồng bộ, giọng kể truyền cảm cùng âm thanh điện ảnh.
👉 Hãy Đăng Ký kênh {channel_name} và bật chuông thông báo để đón xem hồi tiếp theo!

#LinhHoaCac #TruyenTranhDong #MotionComic #TuTien #KiemHiep #HuyenHuyen #{tag_slug}
```

## Từ khóa (Tags)
```text
{channel_name}, {series_title}, {series_title} tập {episode_num}, truyện tranh động, motion comic tiếng việt, truyện tu tiên, truyện kiếm hiệp, huyền huyễn, truyện audio dài tập, hoạt hình 2D Việt Nam
```
"""


def merge_chapters(
    series_root: Path,
    chapters: List[int],
    *,
    episode_num: int,
    episode_title: str,
    next_episode: str = "",
    out_path: Path,
    aspect: str = "16:9",
    intertitle_dur: float = 3.2,
    lang: str | None = None,
) -> Dict[str, Any]:
    resolved_lang = detect_series_language(series_root, lang, chapters)
    width, height = (1920, 1080) if aspect == "16:9" else (1080, 1920)
    series_title, first_ch_title = chapter_title_from_series(series_root, chapters[0], lang=resolved_lang)
    brand = read_json(series_root / "02_cast" / "brand" / "brand.json", {})
    default_ch_name = "Dark Ink Chronicles" if resolved_lang == "en" else "Linh Họa Các"
    default_handle = "@darkinkchronicles" if resolved_lang == "en" else "@linhhoacac"
    channel_name = brand.get("channel_name", default_ch_name)
    handle = brand.get("handle", default_handle)

    work_dir = series_root / "04_exports" / f".merge_ep{episode_num:02d}"
    work_dir.mkdir(parents=True, exist_ok=True)

    segments: List[Path] = []
    chapter_timestamps: List[Tuple[int, str, float]] = []
    cursor = 0.0

    for idx, ch_num in enumerate(chapters):
        ep_video = series_root / "03_episodes" / f"ep_{ch_num:03d}" / "film.mp4"
        if not ep_video.exists():
            raise SystemExit(f"Missing rendered chapter video: {ep_video}")
        _, ch_title = chapter_title_from_series(series_root, ch_num, lang=resolved_lang)

        if idx > 0:
            card_jpg = work_dir / f"intertitle_ch{ch_num:03d}.jpg"
            card_mp4 = work_dir / f"intertitle_ch{ch_num:03d}.mp4"
            render_intertitle_clip(
                series_root=series_root,
                ch_num=ch_num,
                out_mp4=card_mp4,
                out_jpg=card_jpg,
                width=width,
                height=height,
                dur=intertitle_dur,
                lang=resolved_lang,
            )
            chapter_timestamps.append((ch_num, ch_title, cursor))
            segments.append(card_mp4)
            cursor += ffprobe_duration(card_mp4)
        else:
            chapter_timestamps.append((ch_num, ch_title, 0.0))

        segments.append(ep_video)
        cursor += ffprobe_duration(ep_video)

    # Concatenate with uniform video/audio stream parameters for 100% glitch-free YouTube playback
    out_path.parent.mkdir(parents=True, exist_ok=True)
    concat_inputs: List[str] = []
    flt_parts: List[str] = []
    concat_refs: List[str] = []
    for i, seg in enumerate(segments):
        concat_inputs += ["-i", str(seg)]
        flt_parts.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps=24,format=yuv420p,setsar=1[v{i}]"
        )
        flt_parts.append(
            f"[{i}:a]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo[a{i}]"
        )
        concat_refs.append(f"[v{i}][a{i}]")
    flt_parts.append("".join(concat_refs) + f"concat=n={len(segments)}:v=1:a=1[vout][aout]")

    subprocess.run(
        [
            "ffmpeg", "-loglevel", "error", "-y",
            *concat_inputs,
            "-filter_complex", ";".join(flt_parts),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
            str(out_path),
        ],
        check=True,
    )

    total_dur = ffprobe_duration(out_path)
    first_ep_thumbs = series_root / "03_episodes" / f"ep_{chapters[0]:03d}" / "media" / "thumbnails"
    t16 = first_ep_thumbs / "thumb_16x9.jpg"
    t9 = first_ep_thumbs / "thumb_9x16.jpg"
    pack_path = out_path.with_name(f"YT_EP{episode_num:02d}_upload_pack.md")
    pack_md = build_upload_pack_markdown(
        series_title=series_title,
        channel_name=channel_name,
        handle=handle,
        episode_num=episode_num,
        episode_title=episode_title or first_ch_title,
        chapters=chapter_timestamps,
        total_dur=total_dur,
        video_path=out_path,
        thumb_16x9=t16 if t16.exists() else None,
        thumb_9x16=t9 if t9.exists() else None,
        next_episode=next_episode,
        lang=resolved_lang,
    )
    pack_path.write_text(pack_md, encoding="utf-8")

    return {
        "ok": True,
        "video": str(out_path),
        "upload_pack": str(pack_path),
        "duration_sec": round(total_dur, 2),
        "duration_hms": format_yt_timestamp(total_dur),
        "chapters": [
            {"chapter": n, "title": t, "timestamp": format_yt_timestamp(ts)}
            for n, t, ts in chapter_timestamps
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Merge multiple rendered chapters into a 30+ min 16:9 YouTube episode")
    ap.add_argument("series_dir", help="Path to series root (containing 01_novel, 02_cast, 03_episodes, 04_exports)")
    ap.add_argument("--chapters", required=True, help="Comma-separated chapter numbers, e.g. 1,2,3")
    ap.add_argument("--episode-num", type=int, required=True, help="Merged YouTube episode number (e.g. 1)")
    ap.add_argument("--episode-title", default="", help="Display title for the merged episode")
    ap.add_argument("--next-episode", default="", help="Teaser title for next episode in Outro")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"], help="Target video aspect (default 16:9)")
    ap.add_argument("--lang", default=None, choices=["vi", "en"], help="Override series language (auto-detected from novel.json)")
    ap.add_argument("--prep-chapters", action="store_true", help="Configure each chapter's project.json for seamless bundling")
    ap.add_argument("--merge", action="store_true", help="Concatenate rendered chapter videos with Chapter Intertitle Cards")
    ap.add_argument("--intertitle-preview", type=int, default=0, help="Render a single preview intertitle card for chapter N")
    ap.add_argument("--out", default="", help="Output MP4 path (default: 04_exports/YT_EPNN_16x9.mp4)")
    args = ap.parse_args()

    series_root = Path(args.series_dir).expanduser().resolve()
    chapters = [int(x.strip()) for x in args.chapters.split(",") if x.strip()]
    if not chapters:
        raise SystemExit("Provide at least one chapter number via --chapters")

    if args.intertitle_preview:
        w, h = (1920, 1080) if args.aspect == "16:9" else (1080, 1920)
        work = series_root / "04_exports" / ".preview"
        jpg = work / f"intertitle_ch{args.intertitle_preview:03d}.jpg"
        mp4 = work / f"intertitle_ch{args.intertitle_preview:03d}.mp4"
        render_intertitle_clip(series_root=series_root, ch_num=args.intertitle_preview, out_mp4=mp4, out_jpg=jpg, width=w, height=h, lang=args.lang)
        print(json.dumps({"ok": True, "preview_jpg": str(jpg), "preview_mp4": str(mp4)}, ensure_ascii=False, indent=2))
        return

    if args.prep_chapters:
        updated = prep_chapters_for_bundle(
            series_root,
            chapters,
            episode_num=args.episode_num,
            episode_title=args.episode_title,
            next_episode=args.next_episode,
            aspect=args.aspect,
            lang=args.lang,
        )
        print(json.dumps({"ok": True, "prepped": [str(p) for p in updated]}, ensure_ascii=False, indent=2))

    if args.merge:
        suffix = "16x9" if args.aspect == "16:9" else "9x16"
        out_path = Path(args.out).expanduser().resolve() if args.out else (series_root / "04_exports" / f"YT_EP{args.episode_num:02d}_{suffix}.mp4")
        res = merge_chapters(
            series_root,
            chapters,
            episode_num=args.episode_num,
            episode_title=args.episode_title,
            next_episode=args.next_episode,
            out_path=out_path,
            aspect=args.aspect,
            lang=args.lang,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
