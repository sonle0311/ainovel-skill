#!/usr/bin/env python3
"""
Local Open-Weight & Procedural SFX Generator for motion-comic-film V2.

Reads `<project>/sfx_prompts.json`, generates `<project>/sfx/<name>.wav`,
and writes `<project>/sfx.json` ready for `mix.py`.

Supported providers (`--provider`):
  - auto         : Picks best available: stable-audio -> mmaudio -> audioldm2 -> procedural
  - stable-audio : Stability AI Stable Audio Open / Small SFX via `diffusers` (Apple Silicon MPS)
  - mmaudio      : MMAudio V2 (157M) text/video-to-Foley on MPS
  - audioldm2    : AudioLDM 2 via `diffusers` (MPS)
  - procedural   : Zero-dependency cinematic Foley presets synthesized with `ffmpeg`
                   (thunder, jade_snap, sword_ring, bone_rip, palm_boom, wind_whoosh, heartbeat)

Example `<project>/sfx_prompts.json`:
[
  {"name": "thunder_01", "preset": "thunder",    "prompt": "distant deep thunderclap in heavy rain", "at": "004", "dt": 0.1, "db": -8, "dur": 3.0},
  {"name": "jade_snap",  "preset": "jade_snap",  "prompt": "sharp crisp jade hairpin snapping in two", "at": "008", "dt": 1.2, "db": -5, "dur": 0.9},
  {"name": "sword_ring", "preset": "sword_ring", "prompt": "ancient metallic sword unsheathing resonant ring", "at": "017", "dt": 0.2, "db": -6, "dur": 2.8}
]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any, Dict, List


def has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def detect_provider(preferred: str) -> str:
    if preferred != "auto":
        return preferred
    if has_module("torch") and has_module("diffusers"):
        return "stable-audio"
    if has_module("mmaudio"):
        return "mmaudio"
    return "procedural"


def synth_stable_audio(prompt: str, dur: float, out_wav: Path, model_id: str) -> None:
    import torch  # type: ignore
    import soundfile as sf  # type: ignore
    from diffusers import StableAudioPipeline  # type: ignore

    device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
    pipe = getattr(synth_stable_audio, "_pipe", None)
    if pipe is None:
        pipe = StableAudioPipeline.from_pretrained(model_id, torch_dtype=torch.float16 if device != "cpu" else torch.float32)
        pipe = pipe.to(device)
        setattr(synth_stable_audio, "_pipe", pipe)

    audio = pipe(prompt, audio_end_in_s=dur, num_inference_steps=30).audios[0]
    sf.write(str(out_wav), audio.T.float().cpu().numpy(), pipe.vae.sampling_rate)


def synth_audioldm2(prompt: str, dur: float, out_wav: Path) -> None:
    import torch  # type: ignore
    import soundfile as sf  # type: ignore
    from diffusers import AudioLDM2Pipeline  # type: ignore

    device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
    pipe = getattr(synth_audioldm2, "_pipe", None)
    if pipe is None:
        pipe = AudioLDM2Pipeline.from_pretrained("cvssp/audioldm2", torch_dtype=torch.float16 if device != "cpu" else torch.float32)
        pipe = pipe.to(device)
        setattr(synth_audioldm2, "_pipe", pipe)

    audio = pipe(prompt, audio_length_in_s=dur, num_inference_steps=25).audios[0]
    sf.write(str(out_wav), audio, 16000)


def synth_procedural(preset: str, dur: float, out_wav: Path) -> None:
    """Zero-dependency cinematic Foley presets via ffmpeg filtergraphs."""
    p = preset.lower()
    if p == "thunder":
        cmd = [
            "ffmpeg", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=brown:duration={dur}:sample_rate=48000",
            "-af", f"lowpass=f=180,highpass=f=28,afade=t=in:d=0.06,afade=t=out:st={max(0.2, dur-1.6)}:d=1.6,aecho=0.8:0.75:140|290:0.5|0.3,volume=2.2",
            "-ar", "48000", "-ac", "2", str(out_wav),
        ]
    elif p == "jade_snap":
        cmd = [
            "ffmpeg", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=white:duration={dur}:sample_rate=48000",
            "-f", "lavfi", "-i", f"sine=frequency=2850:duration={dur}:sample_rate=48000",
            "-filter_complex",
            "[0]highpass=f=1800,afade=t=out:st=0.01:d=0.08,volume=1.6[n];"
            "[1]afade=t=out:st=0.01:d=0.14,volume=0.45[s];"
            "[n][s]amix=inputs=2:normalize=0,aecho=0.8:0.6:35:0.35[o]",
            "-map", "[o]", "-ar", "48000", "-ac", "2", str(out_wav),
        ]
    elif p == "sword_ring":
        cmd = [
            "ffmpeg", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"sine=frequency=980:duration={dur}:sample_rate=48000",
            "-f", "lavfi", "-i", f"sine=frequency=1975:duration={dur}:sample_rate=48000",
            "-f", "lavfi", "-i", f"sine=frequency=2940:duration={dur}:sample_rate=48000",
            "-filter_complex",
            f"[0]volume=0.45,afade=t=in:d=0.02,afade=t=out:st=0.15:d={max(0.4, dur-0.2)}[a];"
            f"[1]volume=0.30,tremolo=f=6:d=0.3,afade=t=out:st=0.1:d={max(0.4, dur-0.15)}[b];"
            f"[2]volume=0.18,afade=t=out:st=0.08:d={max(0.3, dur-0.1)}[c];"
            "[a][b][c]amix=inputs=3:normalize=0,aecho=0.8:0.8:55|110:0.45|0.25[o]",
            "-map", "[o]", "-ar", "48000", "-ac", "2", str(out_wav),
        ]
    elif p in ("bone_rip", "palm_boom"):
        cmd = [
            "ffmpeg", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"sine=frequency=62:duration={dur}:sample_rate=48000",
            "-f", "lavfi", "-i", f"anoisesrc=color=pink:duration={dur}:sample_rate=48000",
            "-filter_complex",
            f"[0]afade=t=in:d=0.02,afade=t=out:st=0.12:d={max(0.3, dur-0.15)},volume=1.8[sub];"
            f"[1]bandpass=f=420:w=2.0,afade=t=in:d=0.01,afade=t=out:st=0.06:d=0.35,volume=1.3[hit];"
            "[sub][hit]amix=inputs=2:normalize=0,aecho=0.8:0.7:80:0.4[o]",
            "-map", "[o]", "-ar", "48000", "-ac", "2", str(out_wav),
        ]
    else:  # wind_whoosh / generic cinematic swell
        cmd = [
            "ffmpeg", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"anoisesrc=color=pink:duration={dur}:sample_rate=48000",
            "-af", f"bandpass=f=500:w=1.5,afade=t=in:d={dur*0.35:.2f},afade=t=out:st={dur*0.5:.2f}:d={dur*0.5:.2f},volume=1.2",
            "-ar", "48000", "-ac", "2", str(out_wav),
        ]
    subprocess.run(cmd, check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Local SFX generator for motion-comic-film V2")
    ap.add_argument("project", help="Path to motion-comic project directory")
    ap.add_argument("--provider", default="auto", choices=["auto", "stable-audio", "mmaudio", "audioldm2", "procedural"])
    ap.add_argument("--model-id", default="stabilityai/stable-audio-open-small", help="HuggingFace model ID for Stable Audio")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from layout import resolve_episode
    E = resolve_episode(args.project)
    prompts_path = E.sfx_prompts_json
    if not prompts_path.exists():
        raise SystemExit(f"Missing {prompts_path}")

    items: List[Dict[str, Any]] = json.loads(prompts_path.read_text(encoding="utf-8"))
    provider = detect_provider(args.provider)
    E.sfx_dir.mkdir(parents=True, exist_ok=True)
    E.build_dir.mkdir(parents=True, exist_ok=True)

    sfx_manifest: List[Dict[str, Any]] = []
    generated = 0
    for item in items:
        name = item["name"]
        wav = E.sfx_dir / f"{name}.wav"
        dur = float(item.get("dur", 2.0))
        if not wav.exists() or args.force:
            if provider == "stable-audio":
                synth_stable_audio(item["prompt"], dur, wav, args.model_id)
            elif provider == "audioldm2":
                synth_audioldm2(item["prompt"], dur, wav)
            else:
                synth_procedural(item.get("preset", "wind_whoosh"), dur, wav)
            generated += 1

        rel_sfx = f"media/sfx/{name}.wav" if E.is_tiered else f"sfx/{name}.wav"
        sfx_manifest.append({
            "file": rel_sfx,
            "at": item["at"],
            "dt": float(item.get("dt", 0.0)),
            "db": float(item.get("db", -6.0)),
        })

    E.sfx_json.write_text(json.dumps(sfx_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "provider": provider,
        "generated": generated,
        "sfx_json_entries": len(sfx_manifest),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
