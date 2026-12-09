#!/usr/bin/env python3
"""
Visual Production Dashboard (`STUDIO_BOARD.html`) for motion-comic-film.

Solves folder clutter & blind generation by rendering a single self-contained
HTML board showing:
  1. Cast Gallery: every character from characters.json / CHARACTER-DOSSIER.md,
     their refs/<slug>.png|.jpg status (READY vs MISSING), voice preset, and xưng hô.
  2. Storyboard Grid: every shot in shots.json / prompts.json with 9:16 preview,
     narration lines, speaker, SFX, camera/weather effects, and DONE/MISSING badge.
  3. Final Video Preview: plays the latest film.mp4 directly in the browser.

Usage:
  python3 studio_board.py <film_dir>
"""

from __future__ import annotations

import argparse
import html
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "_", norm.lower()).strip("_") or "char"


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def find_media(base_dir: Path, stem: str, exts=(".jpg", ".png", ".webp", ".jpeg")) -> Optional[str]:
    for ext in exts:
        p = base_dir / f"{stem}{ext}"
        if p.exists():
            return p.name
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate STUDIO_BOARD.html visual tracker")
    ap.add_argument("film_dir", help="Path to motion-comic project directory")
    args = ap.parse_args()

    import os, sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from layout import resolve_episode
    E = resolve_episode(args.film_dir)
    P = E.root
    cfg = read_json(E.project_json, {})
    lines = read_json(E.lines_json, [])
    shots = read_json(E.shots_json, [])
    prompts_cfg = read_json(E.prompts_json, {})
    voices_cfg = read_json(E.voices_json, {})
    sfx_prompts = read_json(E.sfx_prompts_json, [])
    timing = read_json(E.timing_json, {})

    # Load novel characters.json if linked via project.json -> source_novel or 01_novel
    novel_chars: List[Dict[str, Any]] = []
    address_matrix: List[Dict[str, Any]] = []
    src_novel = cfg.get("source_novel")
    char_candidates = [Path(src_novel) / "characters.json"] if src_novel else []
    if E.novel_dir:
        char_candidates.append(E.novel_dir / "characters.json")
    char_candidates += [P.parent.parent / "01_novel" / "characters.json", P.parent.parent / "characters.json", P.parent / "characters.json"]
    for cp in char_candidates:
        if cp.exists():
            cdata = read_json(cp, {})
            novel_chars = cdata.get("characters", [])
            address_matrix = cdata.get("address_matrix", [])
            if novel_chars:
                break

    if not novel_chars and E.refs_dir.exists():
        for rf in sorted(E.refs_dir.glob("*")):
            if rf.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                novel_chars.append({"name": rf.stem.replace("_", " ").title(), "role": "cast"})

    refs_rel = os.path.relpath(E.refs_dir, P).replace("\\", "/")
    locs_rel = os.path.relpath(E.locations_dir, P).replace("\\", "/")
    props_rel = os.path.relpath(E.props_dir, P).replace("\\", "/")
    brand_rel = os.path.relpath(E.brand_dir, P).replace("\\", "/")
    thumbs_rel = os.path.relpath(E.thumbnails_dir, P).replace("\\", "/")
    img_rel = os.path.relpath(E.img_dir, P).replace("\\", "/")
    brand_cfg = read_json(E.brand_json, {})

    # Map lines by id & index
    line_ids = [l["id"] for l in lines]
    lines_by_id = {l["id"]: l for l in lines}
    prompts_by_name = {s.get("name"): s for s in prompts_cfg.get("shots", [])}
    sfx_by_line: Dict[str, List[str]] = {}
    for sx in sfx_prompts:
        sfx_by_line.setdefault(str(sx.get("at", "")), []).append(sx.get("name", "sfx"))

    # Build Cast Cards HTML
    speakers_map = voices_cfg.get("speakers", {})
    cast_cards: List[str] = []
    ready_refs = 0
    for c in novel_chars:
        name = c.get("name", "Unknown")
        slug = slugify(name)
        ref_file = find_media(E.refs_dir, slug)
        if ref_file:
            ready_refs += 1
            img_html = f'<img src="{html.escape(refs_rel)}/{html.escape(ref_file)}" alt="{html.escape(name)}" />'
            badge = '<span class="badge ok">REF READY</span>'
        else:
            img_html = '<div class="missing">Chưa gen ảnh Ref<br/><code>' + html.escape(refs_rel) + '/' + html.escape(slug) + '.jpg</code></div>'
            badge = '<span class="badge warn">MISSING REF</span>'

        spk = speakers_map.get(slug, {})
        voice_label = spk.get("vieneu_voice") or spk.get("edge_voice") or spk.get("qwen_prompt") or "Chưa gán giọng"
        role = c.get("role", "")
        desire = c.get("desire", "")
        cast_cards.append(f"""
        <div class="card">
          <div class="thumb">{img_html}{badge}</div>
          <div class="meta">
            <h3>{html.escape(name)}</h3>
            <div class="tags"><span class="tag">{html.escape(role)}</span><span class="tag voice">🎙 {html.escape(str(voice_label))}</span></div>
            <p class="desc">{html.escape(desire[:160])}</p>
          </div>
        </div>""")

        # Also show any Stage Variant sheets (<slug>__stage*.jpg|.png)
        if E.refs_dir.exists():
            for vf in sorted(E.refs_dir.glob(f"{slug}__stage*")):
                if vf.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                    stage_label = vf.stem.split("__", 1)[1].replace("_", " ").title()
                    cast_cards.append(f"""
        <div class="card">
          <div class="thumb aspect-16-9"><img src="{html.escape(refs_rel)}/{html.escape(vf.name)}" alt="{html.escape(name)} — {html.escape(stage_label)}" /><span class="badge ok">STAGE REF</span></div>
          <div class="meta">
            <h3>{html.escape(name)} · {html.escape(stage_label)}</h3>
            <div class="tags"><span class="tag fx">Stage Variant</span><span class="tag">5-Panel Sheet</span></div>
          </div>
        </div>""")

    # Build Location Concept Sheet Cards HTML (02_cast/locations/*.jpg|.png)
    loc_cards: List[str] = []
    if E.locations_dir.exists():
        for lf in sorted(E.locations_dir.glob("*")):
            if lf.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                loc_title = lf.stem.replace("_", " ").title()
                loc_cards.append(f"""
        <div class="card">
          <div class="thumb aspect-16-9"><img src="{html.escape(locs_rel)}/{html.escape(lf.name)}" alt="{html.escape(loc_title)}" /><span class="badge ok">LOCATION REF</span></div>
          <div class="meta">
            <h3>{html.escape(loc_title)}</h3>
            <div class="tags"><span class="tag fx">16:9 · 4-Angle Sheet</span></div>
          </div>
        </div>""")

    # Build Hero Prop Concept Sheet Cards HTML (02_cast/props/*.jpg|.png)
    prop_cards: List[str] = []
    if E.props_dir.exists():
        for pf in sorted(E.props_dir.glob("*")):
            if pf.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                prop_title = pf.stem.replace("_", " ").title()
                prop_cards.append(f"""
        <div class="card">
          <div class="thumb aspect-16-9"><img src="{html.escape(props_rel)}/{html.escape(pf.name)}" alt="{html.escape(prop_title)}" /><span class="badge ok">PROP REF</span></div>
          <div class="meta">
            <h3>{html.escape(prop_title)}</h3>
            <div class="tags"><span class="tag sfx">16:9 · Hero Prop Sheet</span></div>
          </div>
        </div>""")

    # Build Storyboard Shot Cards HTML
    shot_cards: List[str] = []
    ready_shots = 0
    unique_imgs = set()
    for idx, s in enumerate(shots):
        img_name = s.get("img", f"s{idx+1:02d}")
        unique_imgs.add(img_name)
        start_line = s.get("line", "")
        next_line = shots[idx + 1].get("line", "") if idx + 1 < len(shots) else None

        # Collect narration lines covered by this shot
        shot_lines: List[Dict[str, Any]] = []
        if start_line in line_ids:
            i0 = line_ids.index(start_line)
            i1 = line_ids.index(next_line) if (next_line and next_line in line_ids) else len(lines)
            shot_lines = lines[i0:i1]

        found = find_media(E.img_dir, img_name)
        if found:
            ready_shots += 1
            img_html = f'<img src="{html.escape(img_rel)}/{html.escape(found)}" alt="{html.escape(img_name)}" />'
            badge = '<span class="badge ok">READY</span>'
        else:
            img_html = f'<div class="missing">Chưa gen ảnh<br/><code>{html.escape(img_rel)}/{html.escape(img_name)}.jpg</code></div>'
            badge = '<span class="badge err">MISSING</span>'

        # Effects & SFX tags
        fx_tags = []
        for k in ("rain", "mist", "embers", "flick", "flash", "flashAt", "shakeAt", "video"):
            if s.get(k):
                fx_tags.append(f'<span class="tag fx">{html.escape(k)}</span>')
        for l in shot_lines:
            for sxn in sfx_by_line.get(l["id"], []):
                fx_tags.append(f'<span class="tag sfx">🔊 {html.escape(sxn)}</span>')

        text_html = "".join(
            f'<div class="line"><span class="lid">{html.escape(l["id"])}</span> '
            f'<span class="spk">{html.escape(l.get("speaker", "narrator"))}</span>: '
            f'{html.escape(l["text"])}</div>'
            for l in shot_lines
        )
        prompt_desc = (prompts_by_name.get(img_name) or {}).get("scene", "")
        prompt_html = f'<details><summary>Prompt</summary><p>{html.escape(prompt_desc)}</p></details>' if prompt_desc else ""

        shot_cards.append(f"""
        <div class="card shot-card">
          <div class="thumb aspect-9-16">{img_html}<span class="shot-num">#{idx+1:02d} · {html.escape(img_name)}</span>{badge}</div>
          <div class="meta">
            <div class="tags">{"".join(fx_tags) or '<span class="tag">Ken Burns</span>'}</div>
            <div class="lines">{text_html}</div>
            {prompt_html}
          </div>
        </div>""")

    # Video player section
    video_file = "film.mp4" if (P / "film.mp4").exists() else None
    if not video_file:
        mp4s = sorted(P.glob("film*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True)
        video_file = mp4s[0].name if mp4s else None

    video_html = (
        f'<video controls playsinline src="{html.escape(video_file)}" style="max-height:560px;border-radius:14px;background:#000;"></video>'
        f'<p class="sub">File hiện tại: <code>{html.escape(video_file)}</code></p>'
        if video_file
        else '<p class="sub">Chưa render <code>film.mp4</code>.</p>'
    )

    # Xưng hô table
    xh_rows = "".join(
        f"<tr><td>{html.escape(r.get('speaker',''))}</td><td>{html.escape(r.get('listener',''))}</td>"
        f"<td><strong>{html.escape(r.get('self_pronoun',''))}</strong></td>"
        f"<td><strong>{html.escape(r.get('target_pronoun',''))}</strong></td>"
        f"<td>{html.escape(r.get('context',''))}</td></tr>"
        for r in address_matrix
    )
    xh_section = (
        f'<section><h2>Ma trận Xưng Hô Tiếng Việt</h2><table><thead><tr><th>Người nói</th><th>Người nghe</th><th>Tự xưng</th><th>Gọi đối phương</th><th>Bối cảnh</th></tr></thead><tbody>{xh_rows}</tbody></table></section>'
        if xh_rows else ""
    )

    # Build Thumbnails HTML (16:9 YouTube & 9:16 TikTok/Shorts)
    thumb_cards: List[str] = []
    for t_file, t_label, t_cls in (
        ("thumb_16x9.jpg", "YouTube Thumbnail (16:9 · 1280×720)", "aspect-16-9"),
        ("thumb_9x16.jpg", "TikTok / Shorts Poster (9:16 · 1080×1920)", "aspect-9-16"),
    ):
        tf = E.thumbnails_dir / t_file
        if tf.exists():
            thumb_cards.append(f"""
        <div class="card">
          <div class="thumb {t_cls}"><img src="{html.escape(thumbs_rel)}/{html.escape(t_file)}" alt="{html.escape(t_label)}" /><span class="badge ok">READY</span></div>
          <div class="meta"><h3>{html.escape(t_label)}</h3><div class="tags"><span class="tag fx">{html.escape(t_file)}</span></div></div>
        </div>""")

    brand_header_html = ""
    if brand_cfg or E.logo_png.exists():
        b_logo = f'<img src="{html.escape(brand_rel)}/logo.png" alt="Logo" style="width:44px;height:44px;object-fit:contain;border-radius:8px;background:#0e111a;padding:3px;border:1px solid var(--border);" />' if E.logo_png.exists() else ""
        b_name = html.escape(brand_cfg.get("channel_name", ""))
        b_handle = html.escape(brand_cfg.get("handle", ""))
        brand_header_html = f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">{b_logo}<div><div style="font-weight:700;color:#e5c17b;letter-spacing:1.2px;font-size:13px;text-transform:uppercase;">{b_name}</div><div style="font-size:12px;color:var(--muted);">{b_handle}</div></div></div>'

    dur_sec = timing.get("dur", 0)
    sec_per_img = round(dur_sec / max(1, len(unique_imgs)), 1) if dur_sec else 0

    page = f"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <title>{html.escape(cfg.get('title', P.name))} — Studio Board</title>
  <style>
    :root {{ --bg:#0b0d14; --card:#141826; --border:#242b42; --text:#e8ecf5; --muted:#9aa3b8; --accent:#7c5cff; --ok:#22c55e; --warn:#f59e0b; --err:#ef4444; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; padding:28px; background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }}
    header {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:16px; border-bottom:1px solid var(--border); padding-bottom:18px; margin-bottom:26px; }}
    h1 {{ margin:0; font-size:24px; }}
    .sub {{ color:var(--muted); margin:6px 0 0; font-size:14px; }}
    .stats {{ display:flex; gap:12px; flex-wrap:wrap; }}
    .stat {{ background:var(--card); border:1px solid var(--border); padding:10px 14px; border-radius:10px; font-size:13px; }}
    .stat b {{ font-size:17px; color:#fff; display:block; }}
    section {{ margin-bottom:36px; }}
    h2 {{ font-size:18px; margin:0 0 14px; border-left:4px solid var(--accent); padding-left:10px; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(230px, 1fr)); gap:16px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; overflow:hidden; display:flex; flex-direction:column; }}
    .thumb {{ position:relative; background:#090b10; aspect-ratio:3/4; display:flex; align-items:center; justify-content:center; overflow:hidden; }}
    .thumb.aspect-9-16 {{ aspect-ratio:9/16; }}
    .thumb.aspect-16-9 {{ aspect-ratio:16/9; }}
    .thumb img {{ width:100%; height:100%; object-fit:cover; }}
    .missing {{ text-align:center; color:var(--muted); font-size:12px; padding:16px; }}
    .badge {{ position:absolute; top:8px; right:8px; font-size:10px; font-weight:700; padding:3px 7px; border-radius:6px; letter-spacing:.4px; }}
    .badge.ok {{ background:rgba(34,197,94,.2); color:#86efac; border:1px solid rgba(34,197,94,.45); }}
    .badge.warn {{ background:rgba(245,158,11,.2); color:#fcd34d; border:1px solid rgba(245,158,11,.45); }}
    .badge.err {{ background:rgba(239,68,68,.2); color:#fca5a5; border:1px solid rgba(239,68,68,.45); }}
    .shot-num {{ position:absolute; top:8px; left:8px; background:rgba(0,0,0,.7); color:#fff; font-size:11px; font-weight:600; padding:3px 8px; border-radius:6px; }}
    .meta {{ padding:12px; flex:1; display:flex; flex-direction:column; gap:8px; }}
    .meta h3 {{ margin:0; font-size:15px; }}
    .desc {{ margin:0; font-size:12px; color:var(--muted); line-height:1.45; }}
    .tags {{ display:flex; flex-wrap:wrap; gap:5px; }}
    .tag {{ font-size:11px; background:#1e2438; color:#cbd5e1; padding:2px 7px; border-radius:6px; }}
    .tag.voice {{ background:rgba(124,92,255,.22); color:#c4b5fd; }}
    .tag.fx {{ background:rgba(56,189,248,.18); color:#7dd3fc; }}
    .tag.sfx {{ background:rgba(245,158,11,.18); color:#fcd34d; }}
    .lines {{ font-size:12px; line-height:1.45; display:flex; flex-direction:column; gap:5px; }}
    .lid {{ color:var(--muted); font-family:monospace; }}
    .spk {{ color:#a78bfa; font-weight:600; }}
    details {{ font-size:11px; color:var(--muted); margin-top:auto; }}
    table {{ width:100%; border-collapse:collapse; background:var(--card); border-radius:10px; overflow:hidden; font-size:13px; }}
    th, td {{ padding:10px 12px; border-bottom:1px solid var(--border); text-align:left; }}
    th {{ background:#1a2033; color:#cbd5e1; }}
    .video-wrap {{ display:flex; flex-direction:column; align-items:flex-start; gap:8px; }}
    .f2a-panel {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:18px; display:grid; grid-template-columns:1fr 1fr; gap:18px; }}
    @media (max-width: 820px) {{ .f2a-panel {{ grid-template-columns:1fr; }} }}
    .f2a-row {{ display:flex; flex-direction:column; gap:5px; margin-bottom:10px; }}
    .f2a-row label {{ font-size:12px; color:var(--muted); font-weight:600; }}
    .f2a-row select, .f2a-row input, .f2a-row textarea {{ background:#0d101b; color:var(--text); border:1px solid var(--border); border-radius:8px; padding:8px 10px; font-size:13px; }}
    .f2a-grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
    .f2a-err {{ background:rgba(239,68,68,.14); border:1px solid rgba(239,68,68,.45); color:#fecaca; padding:8px 10px; border-radius:8px; font-size:12px; display:none; }}
    .f2a-note {{ font-size:12px; color:var(--muted); line-height:1.45; }}
    .f2a-pre {{ background:#090b12; border:1px solid var(--border); border-radius:8px; padding:12px; font-size:12px; overflow:auto; max-height:280px; margin:0; color:#cbd5e1; }}
  </style>
</head>
<body>
  <header>
    <div>
      {brand_header_html}
      <h1>{html.escape(cfg.get('title', P.name))}</h1>
      <p class="sub">Thư mục dự án: <code>{html.escape(str(P))}</code></p>
    </div>
    <div class="stats">
      <div class="stat"><b>{ready_refs}/{len(novel_chars)}</b>Cast Refs</div>
      <div class="stat"><b>{len(loc_cards)}</b>Location Sheets</div>
      <div class="stat"><b>{len(prop_cards)}</b>Prop Sheets</div>
      <div class="stat"><b>{len(thumb_cards)}/2</b>Thumbnails</div>
      <div class="stat"><b>{ready_shots}/{len(shots)} ({len(unique_imgs)} ảnh riêng)</b>Storyboard</div>
      <div class="stat"><b>{dur_sec:.1f}s (~{sec_per_img}s/ảnh)</b>Thời lượng</div>
      <div class="stat"><b>{len(lines)} câu · {len(sfx_prompts)} SFX</b>Âm thanh</div>
    </div>
  </header>

  <section>
    <h2>1. Video Thành Phẩm &amp; Thumbnails (16:9 &amp; 9:16)</h2>
    <div class="video-wrap">{video_html}</div>
    {f'<div class="grid" style="margin-top:18px;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));">{"".join(thumb_cards)}</div>' if thumb_cards else ''}
  </section>

  <section>
    <h2>2. Bảng Nhân Vật (5-Panel Cast Sheets, Stage Variants & Giọng Đọc)</h2>
    <div class="grid">{"".join(cast_cards) or '<p class="sub">Chưa có dữ liệu nhân vật.</p>'}</div>
  </section>

  {f'<section><h2>2b. Bối Cảnh Chuẩn (16:9 Multi-Angle Location Sheets)</h2><div class="grid">{"".join(loc_cards)}</div></section>' if loc_cards else ''}

  {f'<section><h2>2c. Đạo Cụ Chủ Chốt (16:9 Hero Prop Sheets)</h2><div class="grid">{"".join(prop_cards)}</div></section>' if prop_cards else ''}

  {xh_section}

  <section>
    <h2>3. Bảng Phân Cảnh Storyboard ({len(shots)} Cảnh — Khớp Thoại & SFX)</h2>
    <div class="grid">{"".join(shot_cards)}</div>
  </section>

  <section>
    <h2>4. Flow2API Media Studio (Cấu hình hợp đồng chuẩn · Không chứa API Key)</h2>
    <div class="f2a-panel">
      <div>
        <div class="f2a-grid2">
          <div class="f2a-row">
            <label for="f2a-kind">Loại Media</label>
            <select id="f2a-kind">
              <option value="image">Ảnh (Image Generation / Edit)</option>
              <option value="video">Video (Veo / Omni)</option>
            </select>
          </div>
          <div class="f2a-row">
            <label for="f2a-model">Dòng Model ngắn</label>
            <select id="f2a-model"></select>
          </div>
        </div>
        <div class="f2a-grid2">
          <div class="f2a-row" id="f2a-mode-wrap" style="display:none;">
            <label for="f2a-mode">Chế độ Video (mode)</label>
            <select id="f2a-mode"></select>
          </div>
          <div class="f2a-row">
            <label for="f2a-aspect">Tỉ lệ khung hình (aspectRatio)</label>
            <select id="f2a-aspect"></select>
          </div>
          <div class="f2a-row" id="f2a-size-wrap">
            <label for="f2a-size">Kích thước ảnh (imageSize)</label>
            <select id="f2a-size"></select>
          </div>
          <div class="f2a-row" id="f2a-dur-wrap" style="display:none;">
            <label for="f2a-dur">Thời lượng Video (durationSeconds)</label>
            <select id="f2a-dur"></select>
          </div>
        </div>
        <div class="f2a-row">
          <label for="f2a-prompt">Prompt tạo nội dung</label>
          <textarea id="f2a-prompt" rows="2" placeholder="Nhập prompt tiếng Anh rõ ánh sáng, góc máy và nhân vật..."></textarea>
        </div>
        <div class="f2a-grid2">
          <div class="f2a-row">
            <label for="f2a-refs">Số ảnh tham chiếu đính kèm (đúng thứ tự đầu/cuối cho I2V)</label>
            <input id="f2a-refs" type="number" min="0" max="10" value="0" />
          </div>
          <div class="f2a-row" id="f2a-ext-wrap" style="display:none;">
            <label for="f2a-ext">Source Media ID (data-media-id từ stream)</label>
            <input id="f2a-ext" type="text" placeholder="Chưa có data-media-id đã lưu" />
          </div>
        </div>
        <div id="f2a-err" class="f2a-err"></div>
        <p class="f2a-note">
          🔒 <b>Bảo mật:</b> <code>FLOW2API_API_KEY</code> chỉ nằm ở backend/server (<code>~/.config/flow2api/env</code> hoặc biến môi trường), không bao giờ nhúng vào trình duyệt.<br/>
          ⚠️ <b>Hủy tác vụ:</b> Đóng request hoặc <code>DELETE /v1/jobs/{{id}}</code> chỉ ngừng chờ và giải phóng slot phía ứng dụng, không bảo đảm hủy tác vụ đã gửi lên upstream Flow.
        </p>
      </div>
      <div>
        <label style="font-size:12px;color:var(--muted);font-weight:600;display:block;margin-bottom:6px;">Payload OpenAI-compatible chuẩn (POST /v1/chat/completions hoặc /v1/jobs)</label>
        <pre id="f2a-out" class="f2a-pre"></pre>
        <div id="f2a-preview" style="margin-top:10px;"></div>
      </div>
    </div>
  </section>

  <script>
  (() => {{
    const REGISTRY = {{
      image: {{
        "gemini-3.0-pro-image":       {{ aspects: ["16:9","9:16","1:1","4:3","3:4"], sizes: ["1K","2K","4K"], defaults: {{ aspectRatio:"16:9", imageSize:"1K" }} }},
        "gemini-3.1-flash-image":     {{ aspects: ["16:9","9:16","1:1","4:3","3:4"], sizes: ["1K","2K","4K"], defaults: {{ aspectRatio:"16:9", imageSize:"1K" }} }},
        "gemini-3.1-flash-lite-image":{{ aspects: ["16:9","9:16","1:1","4:3","3:4"], sizes: ["1K","2K","4K"], defaults: {{ aspectRatio:"16:9", imageSize:"1K" }} }}
      }},
      video: {{
        "veo-3.1-lite": {{
          defaultMode: "t2v",
          modeDefaults: {{ t2v:{{d:8,a:"16:9"}}, i2v:{{d:4,a:"16:9"}}, r2v:{{d:8,a:"16:9"}} }},
          rows: [
            {{ mode:"t2v", aspects:["16:9","9:16"], durations:[4,6,8], minRefs:0, maxRefs:0, ext:false }},
            {{ mode:"i2v", aspects:["16:9","9:16"], durations:[4,6],   minRefs:1, maxRefs:2, ext:false }},
            {{ mode:"r2v", aspects:["16:9","9:16"], durations:[8],     minRefs:1, maxRefs:3, ext:false }}
          ]
        }},
        "veo-3.1-lite-lower-priority": {{
          defaultMode: "t2v",
          modeDefaults: {{ t2v:{{d:8,a:"16:9"}}, i2v:{{d:4,a:"16:9"}}, r2v:{{d:8,a:"16:9"}} }},
          rows: [
            {{ mode:"t2v", aspects:["16:9","9:16"], durations:[4,6,8], minRefs:0, maxRefs:0, ext:false }},
            {{ mode:"i2v", aspects:["16:9","9:16"], durations:[4,6],   minRefs:1, maxRefs:2, ext:false }},
            {{ mode:"r2v", aspects:["16:9","9:16"], durations:[8],     minRefs:1, maxRefs:3, ext:false }}
          ]
        }},
        "omni-1.2-flash": {{
          defaultMode: "auto",
          modeDefaults: {{ auto:{{d:8,a:"16:9"}}, i2v:{{d:8,a:"16:9"}}, extend:{{d:8,a:"16:9"}}, edit:{{d:8,a:"16:9"}} }},
          rows: [
            {{ mode:"i2v",    aspects:["16:9","9:16"], durations:[3,4,5,6,7,8,9,10], minRefs:1, maxRefs:2, ext:false }},
            {{ mode:"i2v",    aspects:["16:9","9:16"], durations:[11,12,13,14,15],   minRefs:1, maxRefs:1, ext:false }},
            {{ mode:"auto",   aspects:["16:9","9:16"], durations:[3,4,5,6,7,8,9,10,11,12,13,14,15], minRefs:0, maxRefs:10, ext:false }},
            {{ mode:"extend", aspects:["16:9","9:16"], durations:[3,4,5,6,7,8,9,10], minRefs:0, maxRefs:0, ext:true }},
            {{ mode:"edit",   aspects:["16:9","9:16"], durations:[3,4,5,6,7,8,9,10,11,12,13,14,15], minRefs:0, maxRefs:0, ext:true }}
          ]
        }}
      }}
    }};

    const el = id => document.getElementById(id);
    const kindEl = el("f2a-kind"), modelEl = el("f2a-model"), modeEl = el("f2a-mode"),
          aspectEl = el("f2a-aspect"), sizeEl = el("f2a-size"), durEl = el("f2a-dur"),
          promptEl = el("f2a-prompt"), refsEl = el("f2a-refs"), extEl = el("f2a-ext"),
          errEl = el("f2a-err"), outEl = el("f2a-out");

    function setOptions(sel, items, selected) {{
      sel.replaceChildren();
      for (const it of items) {{
        const opt = document.createElement("option");
        opt.value = String(it.value ?? it);
        opt.textContent = String(it.label ?? it);
        if (it.disabled) opt.disabled = true;
        if (String(opt.value) === String(selected)) opt.selected = true;
        sel.appendChild(opt);
      }}
    }}

    function syncModels() {{
      const k = kindEl.value;
      const models = Object.keys(REGISTRY[k]);
      setOptions(modelEl, models, models[0]);
      el("f2a-mode-wrap").style.display = k === "video" ? "flex" : "none";
      el("f2a-dur-wrap").style.display = k === "video" ? "flex" : "none";
      el("f2a-size-wrap").style.display = k === "image" ? "flex" : "none";
      syncModeAndParams();
    }}

    function syncModeAndParams() {{
      const k = kindEl.value, m = modelEl.value;
      if (k === "image") {{
        const spec = REGISTRY.image[m];
        setOptions(aspectEl, spec.aspects, spec.defaults.aspectRatio);
        setOptions(sizeEl, spec.sizes, spec.defaults.imageSize);
        el("f2a-ext-wrap").style.display = "none";
      }} else {{
        const spec = REGISTRY.video[m];
        const hasExtId = extEl.value.trim().length > 0;
        const modes = Object.keys(spec.modeDefaults).map(md => ({{
          value: md,
          label: (md === "extend" || md === "edit") && !hasExtId ? md + " (cần data-media-id)" : md
        }}));
        const curMode = spec.modeDefaults[modeEl.value] ? modeEl.value : spec.defaultMode;
        setOptions(modeEl, modes, curMode);
        syncVideoDeps();
      }}
      renderPayload();
    }}

    function syncVideoDeps() {{
      const spec = REGISTRY.video[modelEl.value];
      const md = modeEl.value;
      const rows = spec.rows.filter(r => r.mode === md);
      const aspects = [...new Set(rows.flatMap(r => r.aspects))];
      const durs = [...new Set(rows.flatMap(r => r.durations))];
      const def = spec.modeDefaults[md];
      setOptions(aspectEl, aspects, def.a);
      setOptions(durEl, durs.map(d => ({{ value: d, label: d + "s" }})), def.d);
      el("f2a-ext-wrap").style.display = rows.some(r => r.ext) ? "flex" : "none";
    }}

    function renderPayload() {{
      const k = kindEl.value, m = modelEl.value, prompt = promptEl.value.trim() || "A cinematic dark-fantasy Xianxia scene.";
      const nRefs = Math.max(0, parseInt(refsEl.value || "0", 10));
      let err = "";
      let payload;
      if (k === "image") {{
        payload = {{
          model: m,
          messages: [{{ role: "user", content: nRefs > 0 ? [{{ type:"text", text: prompt }}, ...Array.from({{length:nRefs}}, (_,i) => ({{ type:"image_url", image_url:{{ url: "data:image/png;base64,<ref_" + (i+1) + ">" }} }}))] : prompt }}],
          stream: true,
          generationConfig: {{ imageConfig: {{ aspectRatio: aspectEl.value, imageSize: sizeEl.value }} }}
        }};
      }} else {{
        const spec = REGISTRY.video[m];
        const md = modeEl.value, dur = parseInt(durEl.value, 10);
        const row = spec.rows.find(r => r.mode === md && r.durations.includes(dur));
        if (!row) err = "Tổ hợp mode/thời lượng không có trong bảng đăng ký.";
        else if (nRefs < row.minRefs || nRefs > row.maxRefs) err = `${{m}} mode=${{md}} (${{dur}}s) yêu cầu ${{row.minRefs}}–${{row.maxRefs}} ảnh tham chiếu (đang chọn ${{nRefs}}).`;
        else if (row.ext && !extEl.value.trim()) err = "Chế độ extend/edit bị vô hiệu hóa khi chưa có source data-media-id hợp lệ từ kết quả stream.";

        const parts = [{{ type: "text", text: prompt }}];
        if (row && row.ext && extEl.value.trim()) parts.push({{ type: "image_url", image_url: {{ url: "extend://" + extEl.value.trim().replace(/^extend:\\/\\//, "") }} }});
        for (let i = 0; i < nRefs; i++) parts.push({{ type: "image_url", image_url: {{ url: "data:image/png;base64,<frame_" + (i+1) + ">" }} }});
        payload = {{
          model: m,
          messages: [{{ role: "user", content: parts.length > 1 ? parts : prompt }}],
          stream: true,
          generationConfig: {{ videoConfig: {{ durationSeconds: dur, aspectRatio: aspectEl.value, mode: md }} }}
        }};
      }}
      errEl.style.display = err ? "block" : "none";
      errEl.textContent = err;
      outEl.textContent = JSON.stringify(payload, null, 2);
    }}

    kindEl.addEventListener("change", syncModels);
    modelEl.addEventListener("change", syncModeAndParams);
    modeEl.addEventListener("change", () => {{ syncVideoDeps(); renderPayload(); }});
    aspectEl.addEventListener("change", renderPayload);
    sizeEl.addEventListener("change", renderPayload);
    durEl.addEventListener("change", renderPayload);
    promptEl.addEventListener("input", renderPayload);
    refsEl.addEventListener("input", renderPayload);
    extEl.addEventListener("input", renderPayload);
    syncModels();
  }})();
  </script>
</body>
</html>
"""
    out = P / "STUDIO_BOARD.html"
    out.write_text(page, encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "board": str(out),
        "cast_refs_ready": f"{ready_refs}/{len(novel_chars)}",
        "shots_ready": f"{ready_shots}/{len(shots)}",
        "unique_images": len(unique_imgs),
        "sec_per_unique_image": sec_per_img,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
