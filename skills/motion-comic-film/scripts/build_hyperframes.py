#!/usr/bin/env python3
"""
HyperFrames Exporter for motion-comic-film V2.

Converts a motion-comic project (`project.json`, `shots.json`, `timing.json`,
`cues.json`, `img/`, `clips/`, `out/mix.wav`) into a standalone HyperFrames
HTML/CSS/GSAP studio project at `<project>/hyperframes/`.

Supports:
  - Hybrid shots: static stills (`img/<name>.jpg`) AND AI video clips (`"video": "clips/<name>.mp4"`, e.g. Omni 1.2 Flash / Veo 3.1 / Dreamina)
  - GSAP Ken Burns motion (`kb`), impact camera shake (`shake`), lightning/sword flash (`flash`), cross-dissolves
  - Rain & mist CSS/Canvas atmosphere layers
  - Timed animated subtitles (`cues.json`)
  - Live browser studio preview (`npx hyperframes preview`) & render (`npx hyperframes render`)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List


HTML_TEMPLATE = """<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <title>{title} — HyperFrames Studio</title>
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: {w}px; height: {h}px; overflow: hidden; background: #050608; font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif; }}
    #stage {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; background: #000; }}
    .shot {{ position: absolute; inset: 0; opacity: 0; overflow: hidden; will-change: opacity, transform; }}
    .shot img, .shot video {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; transform-origin: center center; will-change: transform; }}
    #vignette {{ position: absolute; inset: 0; pointer-events: none; background: linear-gradient(to bottom, rgba(0,0,0,0.28) 0%, rgba(0,0,0,0) 20%, rgba(0,0,0,0) 68%, rgba(0,0,0,0.88) 100%); }}
    #flash {{ position: absolute; inset: 0; background: #fff; opacity: 0; pointer-events: none; mix-blend-mode: screen; }}
    #subtitles {{ position: absolute; left: 56px; right: 56px; bottom: 86px; text-align: center; pointer-events: none; }}
    #sub-text {{
      display: inline-block; padding: 14px 24px; border-radius: 14px;
      color: #fff; font-size: 46px; font-weight: 700; line-height: 1.32;
      text-shadow: 0 3px 14px rgba(0,0,0,0.95), 0 0 4px rgba(0,0,0,0.9);
      background: rgba(6, 8, 14, 0.42); backdrop-filter: blur(4px);
      opacity: 0; transform: translateY(8px);
    }}
  </style>
</head>
<body>
  <div id="stage">
    <div id="shots-layer"></div>
    <div id="vignette"></div>
    <div id="flash"></div>
    <div id="subtitles"><span id="sub-text"></span></div>
  </div>
  <script>
    const DATA = {data_json};
    const layer = document.getElementById('shots-layer');
    const flashEl = document.getElementById('flash');
    const subEl = document.getElementById('sub-text');

    const tl = gsap.timeline({{ paused: true }});

    DATA.shots.forEach((s, idx) => {{
      const wrap = document.createElement('div');
      wrap.className = 'shot';
      let media;
      if (s.video) {{
        media = document.createElement('video');
        media.src = '../' + s.video;
        media.muted = true;
        media.playsInline = true;
      }} else {{
        media = document.createElement('img');
        media.src = '../img/hi/' + s.img + '.jpg';
      }}
      wrap.appendChild(media);
      layer.appendChild(wrap);

      const dur = Math.max(0.5, s.t1 - s.t0);
      const [x0, y0, z0, x1, y1, z1] = s.kb || [0.5, 0.5, 1.0, 0.5, 0.45, 1.12];
      const tx0 = (0.5 - x0) * 180, ty0 = (0.5 - y0) * 260;
      const tx1 = (0.5 - x1) * 180, ty1 = (0.5 - y1) * 260;

      tl.to(wrap, {{ opacity: 1, duration: idx === 0 ? 0.25 : 0.45, ease: 'power1.out' }}, s.t0);
      tl.fromTo(media, {{ scale: z0, x: tx0, y: ty0 }}, {{ scale: z1, x: tx1, y: ty1, duration: dur, ease: 'none' }}, s.t0);
      if (s.shake) {{
        const amp = Math.round(14 * s.shake);
        tl.to(wrap, {{ x: amp, y: -amp * 0.6, duration: 0.06, repeat: 7, yoyo: true, ease: 'power2.inOut' }}, s.t0 + 0.15);
        tl.set(wrap, {{ x: 0, y: 0 }}, s.t0 + 0.7);
      }}
      if (s.flash) {{
        tl.fromTo(flashEl, {{ opacity: Math.min(0.85, s.flash) }}, {{ opacity: 0, duration: 0.45, ease: 'power2.out' }}, s.t0 + 0.05);
      }}
      if (idx < DATA.shots.length - 1) {{
        tl.to(wrap, {{ opacity: 0, duration: 0.35 }}, s.t1);
      }}
    }});

    DATA.cues.forEach((c) => {{
      const d = Math.max(0.4, c.t1 - c.t0);
      tl.call(() => {{ subEl.textContent = c.text; }}, null, c.t0);
      tl.to(subEl, {{ opacity: 1, y: 0, duration: 0.18, ease: 'power2.out' }}, c.t0);
      tl.to(subEl, {{ opacity: 0, y: 6, duration: 0.18, ease: 'power2.in' }}, c.t0 + d - 0.18);
    }});

    // HyperFrames deterministic seek hook
    window.__HYPERFRAMES__ = {{
      duration: DATA.dur,
      fps: 24,
      width: {w},
      height: {h},
      seek(t) {{
        tl.time(t, false);
        document.querySelectorAll('video').forEach((v) => {{
          const s = DATA.shots.find((x) => x.video && v.src.endsWith(x.video));
          if (s && t >= s.t0 && t <= s.t1) {{
            try {{ v.currentTime = Math.max(0, t - s.t0); }} catch (e) {{}}
          }}
        }});
      }}
    }};
    window.__HYPERFRAMES__.seek(0);
  </script>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Build HyperFrames HTML/CSS/GSAP studio project from motion-comic-film")
    ap.add_argument("project", help="Path to motion-comic project directory")
    args = ap.parse_args()

    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from layout import resolve_episode
    E = resolve_episode(args.project)
    cfg = json.loads(E.project_json.read_text(encoding="utf-8"))
    tm = json.loads(E.timing_json.read_text(encoding="utf-8"))
    cues = json.loads(E.cues_json.read_text(encoding="utf-8"))
    raw_shots = json.loads(E.shots_json.read_text(encoding="utf-8"))

    dur = float(tm["dur"])
    lines_tm = tm["lines"]
    resolved_shots: List[Dict[str, Any]] = []
    for i, s in enumerate(raw_shots):
        t0 = float(s["t"]) if "t" in s else float(lines_tm[s["line"]]["t"])
        if i == 0:
            t0 = 0.0
        resolved_shots.append({**s, "t0": round(t0, 3)})
    for i, s in enumerate(resolved_shots):
        s["t1"] = resolved_shots[i + 1]["t0"] if i + 1 < len(resolved_shots) else round(dur, 3)

    w, h = cfg.get("size", [1080, 1920])
    hf_dir = E.hyperframes_dir
    hf_dir.mkdir(parents=True, exist_ok=True)

    payload = {"dur": dur, "shots": resolved_shots, "cues": cues}
    html = HTML_TEMPLATE.format(
        title=cfg.get("title", "Motion Comic"),
        w=w,
        h=h,
        data_json=json.dumps(payload, ensure_ascii=False),
    )
    if E.is_tiered:
        html = html.replace("'../img/hi/'", "'../hi/'").replace("'../' + s.video", "'../../' + s.video")
    (hf_dir / "index.html").write_text(html, encoding="utf-8")
    (hf_dir / "hyperframes.json").write_text(json.dumps({
        "entry": "index.html",
        "width": w,
        "height": h,
        "fps": 24,
        "duration": dur,
        "audio": "../out/mix.wav",
        "output": "../../film_hyperframes.mp4" if E.is_tiered else "../film_hyperframes.mp4",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "ok": True,
        "hyperframes_dir": str(hf_dir),
        "shots": len(resolved_shots),
        "duration": dur,
        "commands": [
            f"cd {hf_dir} && npx hyperframes preview",
            f"cd {hf_dir} && npx hyperframes render",
        ],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
