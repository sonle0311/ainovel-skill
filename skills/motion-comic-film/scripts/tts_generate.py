#!/usr/bin/env python3
"""
Multi-Provider, Multi-Speaker TTS Generator for motion-comic-film V2.

Reads `<project>/lines.json` (optional `"speaker"` key per line) and optional
`<project>/voices.json`, generates `<project>/voice/<id>.wav` (48kHz mono WAV,
silence-trimmed) ready for `timeline.py`.

Supported providers (`--provider`):
  - auto       : Picks best available (respects voices.json "provider"; VI: vieneu -> qwen3-mlx -> edge -> macos; EN: kokoro -> kitten -> qwen3-mlx -> edge -> macos)
  - vieneu     : VieNeu-TTS (pnnbao97/VieNeu-TTS) local Python SDK or HTTP server (Vietnamese)
  - kokoro     : Kokoro-82M ONNX (`kokoro-onnx`) fast offline CPU/GPU English storytelling TTS (~3x real-time on CPU)
  - kitten     : Kitten-TTS 2 1.7B (`kitten_tts_cpp` fast C++ built-in/prepared voices + `kittenml` zero-shot cloning & emotion tags)
  - qwen3-mlx  : Qwen3-TTS Apple Silicon MLX (kapi2800/qwen3-tts-apple-silicon) or HTTP server
  - edge       : Microsoft Neural TTS via `edge-tts` (vi-VN / en-US / en-GB Neural voices)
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


def find_kitten_python() -> Optional[Path]:
    import os
    candidates = []
    if os.environ.get("KITTEN_PYTHON"):
        candidates.append(Path(os.environ["KITTEN_PYTHON"]).expanduser())
    candidates.append(Path.home() / ".local/share/ainovel-tts/.venv-kitten/Scripts/python.exe")
    candidates.append(Path.home() / ".local/share/ainovel-tts/.venv-kitten/bin/python")
    for p in candidates:
        if p.exists() and p.resolve() != Path(sys.executable).resolve():
            return p
    return None


def kitten_cache_dir() -> Path:
    import os
    if os.environ.get("KITTEN_CACHE_DIR"):
        return Path(os.environ["KITTEN_CACHE_DIR"]).expanduser()
    return Path.home() / ".local/share/ainovel-tts/kitten-cache"


def find_kokoro_models() -> Optional[tuple[Path, Path]]:
    """Locate Kokoro-82M ONNX model + voices bundle from KOKORO_MODEL_DIR or ~/.local/share/ainovel-tts/kokoro."""
    import os
    roots = []
    if os.environ.get("KOKORO_MODEL_DIR"):
        roots.append(Path(os.environ["KOKORO_MODEL_DIR"]).expanduser())
    roots.append(Path.home() / ".local/share/ainovel-tts/kokoro")
    for root in roots:
        if not root.is_dir():
            continue
        voices = root / "voices-v1.0.bin"
        if not voices.exists():
            continue
        for model_name in ("kokoro-v1.0.onnx", "kokoro-v1.0.fp16.onnx", "kokoro-v1.0.int8.onnx"):
            model = root / model_name
            if model.exists():
                return model, voices
    return None


def kokoro_lang_for_voice(voice: str, explicit: Optional[str] = None) -> str:
    if explicit and explicit.strip():
        return explicit.strip().lower()
    primary = voice.split("+", 1)[0].split(":", 1)[0].strip().lower()
    if primary.startswith(("bm_", "bf_")):
        return "en-gb"
    if primary.startswith(("am_", "af_")):
        return "en-us"
    return "en-us"


def detect_provider(preferred: str, api_url: Optional[str], lang: str = "vi") -> str:
    if preferred != "auto":
        return preferred
    if api_url:
        return "vieneu" if lang == "vi" else "qwen3-mlx"
    # VieNeu-TTS is Vietnamese-focused; for English episodes prefer Kokoro-82M -> Kitten-TTS 2 -> Qwen3-MLX -> Edge Neural -> macOS
    if lang == "vi" and (has_module("vieneu") or find_vieneu_python() is not None):
        return "vieneu"
    if lang == "en" and has_module("kokoro_onnx") and find_kokoro_models() is not None:
        return "kokoro"
    if lang == "en" and (has_module("kitten_tts_cpp") or has_module("kittenml") or find_kitten_python() is not None):
        return "kitten"
    if has_module("mlx_audio") or has_module("qwen_tts"):
        return "qwen3-mlx"
    if shutil.which("edge-tts") or has_module("edge_tts"):
        return "edge"
    if shutil.which("say"):
        return "macos"
    raise SystemExit("No TTS provider available. Install `kokoro-onnx` / `kittenml` (EN), `edge-tts` (EN/VI), `vieneu` (VI), or `qwen3-tts-apple-silicon`.")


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


def synth_kokoro(text: str, out_raw: Path, spk_cfg: Dict[str, Any]) -> None:
    models = find_kokoro_models()
    if models is None:
        raise SystemExit(
            "Kokoro ONNX model files not found. Download kokoro-v1.0.onnx + voices-v1.0.bin into "
            "~/.local/share/ainovel-tts/kokoro/ (or set KOKORO_MODEL_DIR)."
        )
    model_path, voices_path = models
    from kokoro_onnx import Kokoro  # type: ignore

    tts = getattr(synth_kokoro, "_engine", None)
    if tts is None:
        tts = Kokoro(str(model_path), str(voices_path))
        setattr(synth_kokoro, "_engine", tts)

    voice_spec = str(spk_cfg.get("kokoro_voice") or "bm_george").strip()
    speed = float(spk_cfg.get("kokoro_speed", 0.94))
    klang = kokoro_lang_for_voice(voice_spec, spk_cfg.get("kokoro_lang"))

    # Support optional weighted voice blending: e.g. "bm_george:0.65+am_onyx:0.35"
    voice_arg: Any = voice_spec
    if "+" in voice_spec:
        parts = [p.strip() for p in voice_spec.split("+") if p.strip()]
        blended = None
        total_w = 0.0
        for part in parts:
            if ":" in part:
                vname, w_str = part.split(":", 1)
                w = float(w_str)
            else:
                vname, w = part, 1.0
            vec = tts.get_voice_style(vname.strip())
            blended = vec * w if blended is None else (blended + vec * w)
            total_w += w
        if blended is not None and total_w > 0:
            voice_arg = blended / total_w

    samples, sample_rate = tts.create(text, voice=voice_arg, speed=speed, lang=klang)
    try:
        import soundfile as sf  # type: ignore

        sf.write(str(out_raw), samples, sample_rate)
    except ImportError:
        import wave
        import numpy as np  # type: ignore

        pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)
        with wave.open(str(out_raw), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(int(sample_rate))
            wf.writeframes(pcm.tobytes())


def synth_kitten(text: str, out_raw: Path, spk_cfg: Dict[str, Any], base_dir: Optional[Path] = None) -> None:
    """Synthesize English/multilingual audio with Kitten-TTS 2 (1.7B).

    - Uses `kittenml.KittenTTS("KittenML/kitten-tts-2")` when `kitten_ref` points to a raw audio clip for zero-shot cloning.
    - Uses fast C++ `kitten_tts_cpp.KittenTTS` when using any built-in or prepared voice (`kitten_voice`, e.g. Frank/Victor/Laurence).
    """
    import os
    emotion = str(spk_cfg.get("kitten_emotion", "")).strip()
    spoken_text = text.strip()
    if emotion and not spoken_text.startswith("["):
        spoken_text = f"[{emotion}] {spoken_text}"

    preset = str(spk_cfg.get("kitten_preset", "expressive"))
    ref_raw = spk_cfg.get("kitten_ref")
    ref_path: Optional[Path] = None
    if ref_raw:
        cand = Path(str(ref_raw)).expanduser()
        if not cand.is_absolute() and base_dir is not None:
            cand = (base_dir / cand).resolve()
        if cand.exists():
            ref_path = cand
        else:
            raise SystemExit(f"Kitten-TTS 2 reference audio not found: {cand}")

    # Mode 1: Raw WAV zero-shot voice cloning via kittenml (PyTorch)
    if ref_path is not None:
        import soundfile as sf  # type: ignore
        from kittenml import KittenTTS as PyKittenTTS  # type: ignore

        weights = str(spk_cfg.get("kitten_weights", "emb4"))
        cache_key = f"py:{weights}"
        engines = getattr(synth_kitten, "_engines", {})
        tts = engines.get(cache_key)
        if tts is None:
            tts = PyKittenTTS("KittenML/kitten-tts-2", cache_dir=str(kitten_cache_dir()), weights=weights)
            engines[cache_key] = tts
            setattr(synth_kitten, "_engines", engines)

        kwargs: Dict[str, Any] = {"reference": str(ref_path), "preset": preset}
        ref_text = str(spk_cfg.get("kitten_ref_text", "")).strip()
        if ref_text:
            kwargs["reference_text"] = ref_text
        audio = tts.generate(spoken_text, **kwargs)
        sf.write(str(out_raw), audio, tts.sample_rate)
        return

    # Mode 2: Fast C++ CPU inference via kitten_tts_cpp (built-in or prepared cloned voice)
    voice = str(spk_cfg.get("kitten_voice") or "Frank").strip()
    decoder = str(spk_cfg.get("kitten_decoder") or "student_w4").strip()
    threads = int(spk_cfg.get("kitten_threads") or max(4, min(8, os.cpu_count() or 8)))
    if has_module("kitten_tts_cpp"):
        from kitten_tts_cpp import KittenTTS as CppKittenTTS  # type: ignore

        cache_key = f"cpp:{decoder}:{threads}"
        engines = getattr(synth_kitten, "_engines", {})
        tts = engines.get(cache_key)
        if tts is None:
            cdir = kitten_cache_dir()
            cdir.mkdir(parents=True, exist_ok=True)
            tts = CppKittenTTS("KittenML/kitten-tts-2", cache_dir=str(cdir), decoder=decoder, threads=threads)
            engines[cache_key] = tts
            setattr(synth_kitten, "_engines", engines)
        tts.generate_to_file(spoken_text, str(out_raw), voice=voice, preset=preset)
        return

    # Fallback: kittenml built-in voice
    import soundfile as sf  # type: ignore
    from kittenml import KittenTTS as PyKittenTTS  # type: ignore

    weights = str(spk_cfg.get("kitten_weights", "emb4"))
    engines = getattr(synth_kitten, "_engines", {})
    tts = engines.get(f"py:{weights}")
    if tts is None:
        tts = PyKittenTTS("KittenML/kitten-tts-2", cache_dir=str(kitten_cache_dir()), weights=weights)
        engines[f"py:{weights}"] = tts
        setattr(synth_kitten, "_engines", engines)
    audio = tts.generate(spoken_text, voice=voice, preset=preset)
    sf.write(str(out_raw), audio, tts.sample_rate)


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
    ap.add_argument("--provider", default="auto", choices=["auto", "vieneu", "kokoro", "kitten", "qwen3-mlx", "edge", "macos"])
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
    preferred = args.provider
    if preferred == "auto" and isinstance(voices_cfg.get("provider"), str) and voices_cfg["provider"].strip():
        preferred = voices_cfg["provider"].strip().lower()
    provider = detect_provider(preferred, args.api_url, lang=lang)
    # Auto-delegate to dedicated VieNeu or Kitten venv if current python lacks the package
    if provider == "vieneu" and not args.api_url and not has_module("vieneu"):
        vpy = find_vieneu_python()
        if vpy is not None:
            res = subprocess.run([str(vpy), str(Path(__file__).resolve()), *sys.argv[1:]])
            sys.exit(res.returncode)
    if provider == "kitten" and not (has_module("kitten_tts_cpp") or has_module("kittenml")):
        kpy = find_kitten_python()
        if kpy is not None:
            res = subprocess.run([str(kpy), str(Path(__file__).resolve()), *sys.argv[1:]])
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
        elif provider == "kokoro":
            synth_kokoro(item["text"], raw, spk_cfg)
        elif provider == "kitten":
            synth_kitten(item["text"], raw, spk_cfg, base_dir=E.cast_dir)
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
