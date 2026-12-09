#!/usr/bin/env python3
"""Mix voice with optional ambience, music (single or multi-mood cues), and timed sound effects, then mux onto picture.

  mix.py <project> [--amb rain.wav] [--music bed.wav] [--music-cues music_cues.json]
                   [--amb-db -26] [--music-db -24] [--no-duck] [--clean]
                   [--video out/video.mp4] [--final film.mp4]

Features:
  - Voice cleanup: gentle 85 Hz high-pass + 220 Hz de-mud EQ.
  - Automatic sidechain ducking (default ON, disable with `--no-duck`): lowers music bed ~4 dB
    smoothly under narration/dialogue and swells back up during dramatic `brk: 2` pauses.
  - Multi-mood music cues (`--music-cues` or auto-loaded `script/music_cues.json`):
      [{"file": "media/sfx/calm.wav", "from": "001", "to": "015", "db": -22, "fade": 2.0}, ...]
  - Timed SFX from `.build/sfx.json` (or `sfx.json`):
      [{"file": "sfx/knock.wav", "at": "015", "dt": 2.3, "db": -6}]
  - Master: -14 LUFS, true peak -1.5 dBFS (`ffmpeg -i film.mp4 -af ebur128=peak=true -f null -`).
  - `--clean`: deletes heavy intermediate `.build/out/video.mp4` and `.build/out/mix.wav` after `film.mp4` is written.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
from typing import Any, List, Tuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from layout import resolve_episode


def _resolve_time(val: Any, tm: dict, fallback: float) -> float:
    if val is None:
        return fallback
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str) and val in tm.get("lines", {}):
        return float(tm["lines"][val]["t"])
    return float(val)


def _resolve_audio_path(E, P: pathlib.Path, rel: str) -> pathlib.Path:
    for c in (pathlib.Path(rel), P / rel, E.sfx_dir / pathlib.Path(rel).name, E.media_dir / rel):
        if c.exists():
            return c
    return P / rel


def build_filter_graph(
    *,
    dur: float,
    voice_path: pathlib.Path,
    amb: str | None = None,
    amb_db: float = -26.0,
    music: str | None = None,
    music_db: float = -24.0,
    music_cues: List[dict] | None = None,
    sfx_list: List[dict] | None = None,
    tm: dict | None = None,
    duck: bool = True,
    duck_threshold: float = 0.03,
    duck_ratio: float = 3.5,
    resolve_path=None,
) -> Tuple[List[str], List[str]]:
    """Build ffmpeg inputs & filter_complex string list (pure function for easy unit testing)."""
    tm = tm or {"dur": dur, "lines": {}}
    ins: List[str] = ["-i", str(voice_path)]
    flt: List[str] = []
    mixin: List[str] = []
    n = 1

    has_music = bool(music or (music_cues and len(music_cues) > 0))
    if duck and has_music:
        flt.append("[0]highpass=f=85,equalizer=f=220:t=q:w=1.0:g=-2.5,aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[v_mix][v_sc]")
        mixin.append("[v_mix]")
    else:
        flt.append("[0]highpass=f=85,equalizer=f=220:t=q:w=1.0:g=-2.5,aformat=sample_rates=48000:channel_layouts=stereo[v_mix]")
        mixin.append("[v_mix]")

    if amb:
        ins += ["-stream_loop", "-1", "-i", str(amb)]
        fade_out_st = max(0.0, dur - 3.0)
        flt.append(
            f"[{n}]atrim=0:{dur},aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={amb_db}dB,afade=t=in:d=1.5,afade=t=out:st={fade_out_st:.3f}:d=3[amb]"
        )
        mixin.append("[amb]")
        n += 1

    if music_cues:
        cue_tags: List[str] = []
        for idx, cue in enumerate(music_cues):
            c_path = resolve_path(cue["file"]) if resolve_path else pathlib.Path(cue["file"])
            t0 = max(0.0, _resolve_time(cue.get("from"), tm, 0.0))
            t1 = min(dur, _resolve_time(cue.get("to"), tm, dur))
            seg_dur = max(0.2, t1 - t0)
            fade = min(float(cue.get("fade", 2.0)), seg_dur / 2.2)
            db = float(cue.get("db", music_db))
            delay_ms = int(t0 * 1000)
            ins += ["-stream_loop", "-1", "-i", str(c_path)]
            flt.append(
                f"[{n}]atrim=0:{seg_dur:.3f},asetpts=PTS-STARTPTS,"
                f"aformat=sample_rates=48000:channel_layouts=stereo,volume={db}dB,"
                f"afade=t=in:d={fade:.2f},afade=t=out:st={max(0.0, seg_dur - fade):.3f}:d={fade:.2f},"
                f"adelay={delay_ms}:all=1[mc{idx}]"
            )
            cue_tags.append(f"[mc{idx}]")
            n += 1
        if len(cue_tags) == 1:
            mus_raw = cue_tags[0]
        else:
            flt.append("".join(cue_tags) + f"amix=inputs={len(cue_tags)}:normalize=0[mus_raw]")
            mus_raw = "[mus_raw]"
    elif music:
        ins += ["-stream_loop", "-1", "-i", str(music)]
        fade_out_st = max(0.0, dur - 3.0)
        flt.append(
            f"[{n}]atrim=0:{dur},aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={music_db}dB,afade=t=in:d=1.5,afade=t=out:st={fade_out_st:.3f}:d=3[mus_raw]"
        )
        mus_raw = "[mus_raw]"
        n += 1
    else:
        mus_raw = ""

    if mus_raw:
        if duck:
            flt.append(
                f"{mus_raw}[v_sc]sidechaincompress="
                f"threshold={duck_threshold}:ratio={duck_ratio}:attack=45:release=420:makeup=1[mus]"
            )
            mixin.append("[mus]")
        else:
            mixin.append(mus_raw)

    for k, e in enumerate(sfx_list or []):
        at = _resolve_time(e.get("at"), tm, 0.0) + float(e.get("dt", 0.0))
        sf_path = resolve_path(e["file"]) if resolve_path else pathlib.Path(e["file"])
        ins += ["-i", str(sf_path)]
        flt.append(
            f"[{n}]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={e.get('db', -6)}dB,adelay={int(max(0.0, at) * 1000)}:all=1[s{k}]"
        )
        mixin.append(f"[s{k}]")
        n += 1

    flt.append(
        "".join(mixin)
        + f"amix=inputs={len(mixin)}:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,"
        + "aformat=sample_rates=48000:channel_layouts=stereo[o]"
    )
    return ins, flt


def main() -> None:
    ap = argparse.ArgumentParser(description="Mix narration, sidechain-ducked music, ambience, and SFX onto video")
    ap.add_argument("project")
    ap.add_argument("--amb")
    ap.add_argument("--music")
    ap.add_argument("--music-cues", default=None, help="Optional JSON file with multi-mood music cue segments")
    ap.add_argument("--amb-db", type=float, default=-26)
    ap.add_argument("--music-db", type=float, default=-24)
    ap.add_argument("--no-duck", action="store_true", help="Disable sidechain ducking of music under voice")
    ap.add_argument("--clean", action="store_true", help="Remove heavy temp video.mp4 & mix.wav after final mux")
    ap.add_argument("--video", default=None)
    ap.add_argument("--final", default="film.mp4")
    a = ap.parse_args()

    E = resolve_episode(a.project)
    P = E.root
    tm = json.loads(E.timing_json.read_text(encoding="utf-8"))
    D = float(tm["dur"])

    cues_path = pathlib.Path(a.music_cues) if a.music_cues else (E.script_dir / "music_cues.json")
    music_cues = json.loads(cues_path.read_text(encoding="utf-8")) if cues_path.exists() else None
    sfx = json.loads(E.sfx_json.read_text(encoding="utf-8")) if E.sfx_json.exists() else []

    ins, flt = build_filter_graph(
        dur=D,
        voice_path=E.out_dir / "voice.wav",
        amb=a.amb,
        amb_db=a.amb_db,
        music=a.music,
        music_db=a.music_db,
        music_cues=music_cues,
        sfx_list=sfx,
        tm=tm,
        duck=not a.no_duck,
        resolve_path=lambda rel: _resolve_audio_path(E, P, rel),
    )

    mixf = E.out_dir / "mix.wav"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y"]
        + ins
        + ["-filter_complex", ";".join(flt), "-map", "[o]", "-t", str(D), str(mixf)],
        check=True,
    )

    v = (P / a.video) if a.video else (E.out_dir / "video.mp4")
    final_path = P / a.final
    if v.exists():
        subprocess.run(
            [
                "ffmpeg", "-loglevel", "error", "-y",
                "-i", str(v), "-i", str(mixf),
                "-map", "0:v", "-map", "1:a",
                "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "256k", "-shortest", str(final_path),
            ],
            check=True,
        )
        print("wrote", final_path)
        if a.clean and final_path.exists() and final_path.stat().st_size > 0:
            v.unlink(missing_ok=True)
            mixf.unlink(missing_ok=True)
            print("cleaned intermediate", v.name, "and", mixf.name)
    else:
        print("wrote", mixf, "(no picture yet)")


if __name__ == "__main__":
    main()
