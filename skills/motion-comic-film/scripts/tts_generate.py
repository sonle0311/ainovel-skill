#!/usr/bin/env python3
"""
Multi-Provider, Multi-Speaker TTS Generator for motion-comic-film V2.

Reads `<project>/lines.json` (optional `"speaker"` key per line) and optional
`<project>/voices.json`, generates `<project>/voice/<id>.wav` (48kHz mono WAV,
silence-trimmed) ready for `timeline.py`.

Supported providers (`--provider`):
  - auto       : Picks best available: vieneu -> qwen3-mlx -> edge -> macos
  - vieneu     : VieNeu-TTS (pnnbao97/VieNeu-TTS) local Python SDK or HTTP server
  - qwen3-mlx  : Qwen3-TTS Apple Silicon MLX (kapi2800/qwen3-tts-apple-silicon) or HTTP server
  - edge       : Microsoft Neural TTS via `edge-tts` (vi-VN-NamMinhNeural / HoaiMyNeural)
  - macos      : Built-in macOS `say` (offline zero-deps) + ffmpeg per-speaker pitch/tempo shaping

Example `<project>/voices.json`:
{
  "default_speaker": "narrator",
  "speakers": {
    "narrator":     {"vieneu_ref": "voices/narrator.wav", "qwen_prompt": "Deep calm storyteller", "edge_voice": "vi-VN-NamMinhNeural", "macos_voice": "Linh", "rate": 182, "pitch_semitones": -1.5},
    "tham_tich":    {"vieneu_ref": "voices/hero.wav",     "qwen_prompt": "Young resolute male",   "edge_voice": "vi-VN-NamMinhNeural", "macos_voice": "Linh", "rate": 178, "pitch_semitones": -3.0},
    "to_van_ngung": {"vieneu_ref": "voices/female.wav",   "qwen_prompt": "Soft trembling female", "edge_voice": "vi-VN-HoaiMyNeural",  "macos_voice": "Linh", "rate": 172, "pitch_semitones": 1.2},
    "lang_uyen":    {"vieneu_ref": "voices/villain.wav",  "qwen_prompt": "Cold regal elder male", "edge_voice": "vi-VN-NamMinhNeural", "macos_voice": "Linh", "rate": 168, "pitch_semitones": -4.5},
    "kiem_linh":    {"vieneu_ref": "voices/spirit.wav",   "qwen_prompt": "Ancient raspy whisper", "edge_voice": "vi-VN-NamMinhNeural", "macos_voice": "Linh", "rate": 165, "pitch_semitones": -5.5, "reverb": true}
  }
}
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional


def has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def find_vieneu_python() -> Optional[Path]:
    import os
    candidates = []
    if os.environ.get("VIENEU_PYTHON"):
        candidates.append(Path(os.environ["VIENEU_PYTHON"]).expanduser())
    candidates.append(Path.home() / ".local/share/ainovel-tts/.venv/bin/python")
    candidates.append(Path.home() / ".local/share/ainovel-tts/.venv/Scripts/python.exe")
    for p in candidates:
        if p.exists() and p.resolve() != Path(sys.executable).resolve():
            return p
    return None


def detect_episode_language(E: Any, explicit: Optional[str] = None) -> str:
    if explicit and explicit.lower() in ("vi", "en"):
        return explicit.lower()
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


def detect_provider(preferred: str, api_url: Optional[str], lang: str = "vi") -> str:
    if preferred != "auto":
        return preferred
    if api_url:
        return "vieneu" if lang == "vi" else "qwen3-mlx"
    # VieNeu-TTS is Vietnamese-focused; for English episodes prefer Qwen3-MLX -> Edge Neural -> macOS
    if lang == "vi" and (has_module("vieneu") or find_vieneu_python() is not None):
        return "vieneu"
    if has_module("mlx_audio") or has_module("qwen_tts"):
        return "qwen3-mlx"
    if shutil.which("edge-tts") or has_module("edge_tts"):
        return "edge"
    if shutil.which("say"):
        return "macos"
    raise SystemExit("No TTS provider available. Install `edge-tts` (EN/VI), `vieneu` (VI), or `qwen3-tts-apple-silicon`.")


def normalize_wav(src: Path, dst: Path, pitch_semitones: float = 0.0, reverb: bool = False) -> None:
    """Converts audio to 48kHz mono WAV, trims silence, and applies optional character voice shaping."""
    filters = []
    if abs(pitch_semitones) > 0.05:
        factor = 2 ** (pitch_semitones / 12.0)
        # Resample to 48kHz FIRST so asetrate preserves natural speaking speed across 22.05k/24k/48k inputs
        filters.append(f"aresample=48000,asetrate=48000*{factor:.5f},aresample=48000,atempo={1.0 / factor:.5f}")
    if reverb:
        filters.append("aecho=0.8:0.7:45|90:0.35|0.22")
    filters.append(
        "silenceremove=start_periods=1:start_threshold=-45dB:"
        "stop_periods=-1:stop_duration=0.14:stop_threshold=-45dB"
    )
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y", "-i", str(src),
        "-af", ",".join(filters),
        "-ar", "48000", "-ac", "1", str(dst),
    ], check=True)


def synth_vieneu(text: str, out_raw: Path, spk_cfg: Dict[str, Any], api_url: Optional[str]) -> None:
    if api_url:
        payload = json.dumps({
            "text": text,
            "ref_audio": spk_cfg.get("vieneu_ref"),
            "ref_text": spk_cfg.get("vieneu_ref_text", ""),
        }).encode("utf-8")
        req = urllib.request.Request(api_url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            out_raw.write_bytes(resp.read())
        return

    from vieneu import Vieneu  # type: ignore
    tts = getattr(synth_vieneu, "_engine", None)
    if tts is None:
        tts = Vieneu()
        setattr(synth_vieneu, "_engine", tts)
    ref_audio = spk_cfg.get("vieneu_ref")
    ref_text = spk_cfg.get("vieneu_ref_text")
    voice_name = spk_cfg.get("vieneu_voice") or "Ngọc Huyền"
    kwargs: Dict[str, Any] = {
        "text": text,
        "temperature": float(spk_cfg.get("temperature", 0.8)),
        "top_k": int(spk_cfg.get("top_k", 25)),
        "top_p": float(spk_cfg.get("top_p", 0.95)),
    }
    if ref_audio and Path(ref_audio).exists():
        kwargs["ref_audio"] = str(ref_audio)
        if ref_text:
            kwargs["ref_text"] = ref_text
    elif voice_name:
        if hasattr(tts, "get_preset_voice"):
            try:
                kwargs["voice"] = tts.get_preset_voice(voice_name)
            except Exception:
                print(f"[tts] preset voice '{voice_name}' not found; falling back to 'Ngọc Huyền'", file=sys.stderr)
                kwargs["voice"] = tts.get_preset_voice("Ngọc Huyền")
        else:
            kwargs["voice"] = voice_name
    audio = tts.infer(**kwargs)
    tts.save(audio, str(out_raw))


def synth_qwen3_mlx(text: str, out_raw: Path, spk_cfg: Dict[str, Any], api_url: Optional[str]) -> None:
    if api_url:
        payload = json.dumps({
            "text": text,
            "voice_prompt": spk_cfg.get("qwen_prompt", "Calm dramatic storyteller"),
            "ref_audio": spk_cfg.get("qwen_ref"),
        }).encode("utf-8")
        req = urllib.request.Request(api_url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as resp:
            out_raw.write_bytes(resp.read())
        return

    # Local MLX CLI / Python integration
    cli = shutil.which("mlx_audio.tts.generate") or shutil.which("qwen3-tts")
    if cli:
        cmd = [cli, "--text", text, "--output", str(out_raw)]
        if spk_cfg.get("qwen_prompt"):
            cmd += ["--instruct", spk_cfg["qwen_prompt"]]
        subprocess.run(cmd, check=True)
        return
    raise SystemExit(
        "Qwen3-TTS MLX not found in PATH. Clone https://github.com/kapi2800/qwen3-tts-apple-silicon "
        "or pass --api-url pointing to your local Qwen3-TTS server."
    )


def synth_edge(text: str, out_raw: Path, spk_cfg: Dict[str, Any], lang: str = "vi") -> None:
    import time
    default_voice = "en-US-AndrewMultilingualNeural" if lang == "en" else "vi-VN-NamMinhNeural"
    voice = spk_cfg.get("edge_voice", default_voice)
    rate = spk_cfg.get("edge_rate", "+0%")
    pitch = spk_cfg.get("edge_pitch", "+0Hz")
    cmd = ["edge-tts", "--voice", voice, f"--rate={rate}", f"--pitch={pitch}", "--text", text, "--write-media", str(out_raw)]
    last_err = None
    for attempt in range(4):
        try:
            subprocess.run(cmd, check=True)
            time.sleep(0.4)
            return
        except subprocess.CalledProcessError as e:
            last_err = e
            time.sleep(1.5 * (attempt + 1))
    raise last_err  # type: ignore[misc]


def synth_macos(text: str, out_raw: Path, spk_cfg: Dict[str, Any], lang: str = "vi") -> None:
    default_voice = "Daniel" if lang == "en" else "Linh"
    voice = spk_cfg.get("macos_voice", default_voice)
    rate = str(spk_cfg.get("rate", 175 if lang == "en" else 182))
    subprocess.run(["say", "-v", voice, "-r", rate, "-o", str(out_raw), text], check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Multi-provider TTS generator for motion-comic-film")
    ap.add_argument("project", help="Path to motion-comic project directory")
    ap.add_argument("--provider", default="auto", choices=["auto", "vieneu", "qwen3-mlx", "edge", "macos"])
    ap.add_argument("--lang", default=None, choices=["vi", "en"], help="Override episode language (auto-detected from project.json / novel.json)")
    ap.add_argument("--api-url", default=None, help="Optional local HTTP endpoint for VieNeu-TTS or Qwen3-TTS server")
    ap.add_argument("--force", action="store_true", help="Regenerate existing voice/<id>.wav files")
    ap.add_argument("--only", default="", help="Comma-separated line IDs to synthesize (implies force for those lines)")
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from layout import resolve_episode
    E = resolve_episode(args.project)
    lines_path = E.lines_json
    if not lines_path.exists():
        raise SystemExit(f"Missing {lines_path}")

    lines = json.loads(lines_path.read_text(encoding="utf-8"))
    voices_cfg = json.loads(E.voices_json.read_text(encoding="utf-8")) if E.voices_json.exists() else {}
    voice_mode = str(voices_cfg.get("voice_mode", "single")).lower()
    default_spk = voices_cfg.get("default_speaker", "narrator")
    speakers = voices_cfg.get("speakers", {})

    lang = detect_episode_language(E, args.lang)
    provider = detect_provider(args.provider, args.api_url, lang=lang)
    # Auto-delegate to dedicated VieNeu venv if system python lacks `vieneu`
    if provider == "vieneu" and not args.api_url and not has_module("vieneu"):
        vpy = find_vieneu_python()
        if vpy is not None:
            res = subprocess.run([str(vpy), str(Path(__file__).resolve()), *sys.argv[1:]])
            sys.exit(res.returncode)
    E.voice_dir.mkdir(parents=True, exist_ok=True)
    E.out_dir.mkdir(parents=True, exist_ok=True)

    only_ids = {x.strip() for x in args.only.split(",") if x.strip()}
    generated = 0
    skipped = 0
    for item in lines:
        lid = item["id"]
        if only_ids and lid not in only_ids:
            skipped += 1
            continue
        wav = E.voice_dir / f"{lid}.wav"
        if wav.exists() and not args.force and not only_ids:
            skipped += 1
            continue

        spk_name = default_spk if voice_mode == "single" else item.get("speaker", default_spk)
        spk_cfg = speakers.get(spk_name) or speakers.get(default_spk, {})
        ext = ".aiff" if provider == "macos" else (".mp3" if provider == "edge" else ".wav")
        raw = E.out_dir / f".tts_raw_{lid}{ext}"

        if provider == "vieneu":
            synth_vieneu(item["text"], raw, spk_cfg, args.api_url)
        elif provider == "qwen3-mlx":
            synth_qwen3_mlx(item["text"], raw, spk_cfg, args.api_url)
        elif provider == "edge":
            synth_edge(item["text"], raw, spk_cfg, lang=lang)
        else:
            synth_macos(item["text"], raw, spk_cfg, lang=lang)

        pitch = float(spk_cfg.get("pitch_semitones", spk_cfg.get("pitch", 0.0)))
        reverb = bool(spk_cfg.get("reverb", False))
        normalize_wav(raw, wav, pitch_semitones=pitch, reverb=reverb)
        raw.unlink(missing_ok=True)
        generated += 1

    print(json.dumps({
        "ok": True,
        "language": lang,
        "provider": provider,
        "generated": generated,
        "skipped": skipped,
        "total_lines": len(lines),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
