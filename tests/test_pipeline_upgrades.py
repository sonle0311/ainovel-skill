#!/usr/bin/env python3
"""Unit tests for motion-comic-film pipeline upgrades:
  - Speaker attribution (`chapter_to_motion_comic.detect_speaker` / `split_prose_to_lines`)
  - Pre-flight consistency & Stage Drift validator (`validate_episode.py`)
  - Audio sidechain ducking & multi-mood music cues (`mix.build_filter_graph`)
  - Stage HTML shorthand `alt`/`shake`/`crimsonFlash`/speaker subtitle support
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "motion-comic-film" / "scripts"
STAGE_HTML = Path(__file__).resolve().parent.parent / "skills" / "motion-comic-film" / "stage" / "index.html"
sys.path.insert(0, str(SCRIPTS_DIR))

import chapter_to_motion_comic as cmc
import make_thumbnails as mt
import merge_episodes as me
import mix
import tts_generate as tg
import validate_episode as ve


SAMPLE_CHARACTERS = {
    "characters": [
        {"name": "Thẩm Tịch", "aliases": ["Đại sư huynh"], "role": "protagonist", "desire": "Báo thù"},
        {"name": "Lăng Uyên", "aliases": ["Lăng chưởng môn", "Sư tôn"], "role": "antagonist", "desire": "Cướp cốt"},
        {"name": "Tô Vãn Ngưng", "aliases": ["Vãn Ngưng", "Tô sư muội"], "role": "deuteragonist", "desire": "Nàng muốn giữ gia tộc"},
        {"name": "Lục Trầm", "aliases": ["Lục sư đệ"], "role": "antagonist", "desire": "Đoạt vị"},
    ],
    "address_matrix": [
        {"speaker": "Lăng Uyên", "listener": "Thẩm Tịch", "self_pronoun": "vi sư / bổn tọa", "target_pronoun": "ngươi"},
        {"speaker": "Tô Vãn Ngưng", "listener": "Thẩm Tịch", "self_pronoun": "muội", "target_pronoun": "Thẩm sư huynh"},
    ],
}


class TestSpeakerAttribution(unittest.TestCase):
    def test_vietnamese_dialogue_attribution(self):
        prose = (
            "# Chương 1: Thử nghiệm\n\n"
            "“Thẩm sư huynh.”\n\n"
            "Giọng nói quen thuộc vang lên sau lưng. Tô Vãn Ngưng bước tới.\n\n"
            "“Ngoài đàn gió lớn lắm,” nàng khẽ cúi mắt. “Muội pha sẵn chén trà.”\n\n"
            "“Tay muội lạnh quá,” Thẩm Tịch đặt chén xuống khay, chỉnh trâm trên tóc nàng.\n\n"
            "Lăng Uyên trầm giọng:\n\n"
            "“Thẩm Tịch, mười năm qua vi sư đối đãi với ngươi thế nào?”\n\n"
            "Thẩm Tịch ngẩng đầu: “Ân tái tạo, đệ tử khắc ghi. Không rõ sư tôn hỏi vậy là có ý gì?”\n\n"
            "“Vậy vì cớ gì ngươi bán bản đồ?”\n\n"
            "“Đủ rồi!”\n\n"
            "Tiếng quát của Lăng Uyên chấn động quảng trường.\n\n"
            "Một giọng nói cổ xưa vang thẳng vào thức hải:\n\n"
            "“Giao kèo không, tiểu tử?”\n"
        )
        lines = cmc.split_prose_to_lines(prose, characters=SAMPLE_CHARACTERS, mode="full")
        by_substr = lambda sub: next(l["speaker"] for l in lines if sub in l["text"])

        self.assertEqual(by_substr("Thẩm sư huynh."), "to_van_ngung")
        self.assertEqual(by_substr("Ngoài đàn gió lớn lắm"), "to_van_ngung")
        self.assertEqual(by_substr("Tay muội lạnh quá"), "tham_tich")
        self.assertEqual(by_substr("vi sư đối đãi"), "lang_uyen")
        self.assertEqual(by_substr("Ân tái tạo"), "tham_tich")
        self.assertEqual(by_substr("Vậy vì cớ gì ngươi bán bản đồ"), "lang_uyen")
        self.assertEqual(by_substr("Đủ rồi!"), "lang_uyen")
        self.assertEqual(by_substr("Giao kèo không"), "kiem_linh")

    def test_english_dialogue_attribution(self):
        en_chars = {
            "characters": [
                {"name": "Kael Vance", "aliases": ["Kael"], "role": "protagonist", "desire": "Reclaim his shattered core"},
                {"name": "Lord Malakor", "aliases": ["Malakor", "High Elder"], "role": "antagonist", "desire": "Rule the citadel"},
                {"name": "Lyra Shade", "aliases": ["Lyra"], "role": "deuteragonist", "desire": "She wants to protect her sister"},
            ]
        }
        prose = (
            "# Chapter 1: The Pit\n\n"
            "Kael glared at Malakor: \"You stole everything I built.\"\n\n"
            "\"You were too weak to keep it,\" Malakor sneered.\n\n"
            "\"Hold the gate,\" she whispered, pulling the dagger free.\n\n"
            "\"Enough!\"\n\n"
            "Malakor's voice cracked across the courtyard.\n\n"
            "An ancient voice echoed inside his skull:\n\n"
            "\"Swear the blood oath, boy.\"\n"
        )
        lines = cmc.split_prose_to_lines(prose, characters=en_chars, mode="full")
        by_substr = lambda sub: next(l["speaker"] for l in lines if sub in l["text"])

        self.assertEqual(by_substr("You stole everything"), "kael_vance")
        self.assertEqual(by_substr("You were too weak"), "lord_malakor")
        self.assertEqual(by_substr("Hold the gate"), "lyra_shade")
        self.assertEqual(by_substr("Enough!"), "lord_malakor")
        self.assertEqual(by_substr("Swear the blood oath"), "kiem_linh")


class TestValidateEpisode(unittest.TestCase):
    def _make_episode(self, tmp: Path) -> Path:
        cast = tmp / "02_cast"
        (cast / "refs").mkdir(parents=True)
        (cast / "locations").mkdir(parents=True)
        (cast / "props").mkdir(parents=True)
        (cast / "refs" / "tham_tich.jpg").write_bytes(b"fake")
        (cast / "refs" / "tham_tich__stage02_abyss_bloodbone.jpg").write_bytes(b"fake")
        (cast / "locations" / "tang_kiem_uyen.jpg").write_bytes(b"fake")
        (cast / "props" / "thanh_lien_kiem_cot.jpg").write_bytes(b"fake")
        (cast / "voices.json").write_text(json.dumps({"speakers": {"narrator": {}, "tham_tich": {}}}), encoding="utf-8")

        ep = tmp / "03_episodes" / "ep_001"
        (ep / "script").mkdir(parents=True)
        (ep / "media" / "img").mkdir(parents=True)
        (ep / "media" / "voice").mkdir(parents=True)
        (ep / ".build").mkdir(parents=True)
        (ep / "script" / "lines.json").write_text(
            json.dumps([
                {"id": "001", "speaker": "narrator", "text": "Line one"},
                {"id": "002", "speaker": "tham_tich", "text": "Line two"},
                {"id": "003", "speaker": "tham_tich", "text": "Line three"},
            ]),
            encoding="utf-8",
        )
        (ep / "script" / "shots.json").write_text(
            json.dumps([
                {"img": "s01", "line": "001"},
                {"img": "s02", "line": "002", "alt": "s02b", "shake": True},
                {"img": "s03", "line": "003"},
            ]),
            encoding="utf-8",
        )
        return ep

    def test_detects_stage_drift_error_and_allows_flashback(self):
        with tempfile.TemporaryDirectory() as td:
            ep = self._make_episode(Path(td))
            (ep / "script" / "prompts.json").write_text(
                json.dumps({
                    "shots": [
                        {"name": "s01", "line": "001", "refs": ["refs/tham_tich.jpg"], "scene": "Clean hero"},
                        {"name": "s02", "line": "002", "refs": ["refs/tham_tich__stage02_abyss_bloodbone.jpg"], "scene": "Abyss blood"},
                        {"name": "s03", "line": "003", "refs": ["refs/tham_tich.jpg"], "scene": "Still in abyss"},
                    ]
                }),
                encoding="utf-8",
            )
            rep = ve.validate_episode(ep)
            self.assertFalse(rep["ok"])
            codes = [e["code"] for e in rep["errors"]]
            self.assertIn("STAGE_DRIFT", codes)

            # Marking s03 as flashback clears the STAGE_DRIFT error
            pdata = json.loads((ep / "script" / "prompts.json").read_text(encoding="utf-8"))
            pdata["shots"][2]["flashback"] = True
            (ep / "script" / "prompts.json").write_text(json.dumps(pdata), encoding="utf-8")
            rep2 = ve.validate_episode(ep)
            self.assertTrue(rep2["ok"])

    def test_detects_missing_media_and_stage_mismatch_hint(self):
        with tempfile.TemporaryDirectory() as td:
            ep = self._make_episode(Path(td))
            (ep / "script" / "prompts.json").write_text(
                json.dumps({
                    "shots": [
                        {"name": "s01", "line": "001", "refs": ["refs/tham_tich.jpg"], "scene": "Hero in abyss with blood and bone"},
                    ]
                }),
                encoding="utf-8",
            )
            rep = ve.validate_episode(ep, check_media=True)
            self.assertFalse(rep["ok"])
            err_codes = {e["code"] for e in rep["errors"]}
            warn_codes = {w["code"] for w in rep["warnings"]}
            self.assertIn("MISSING_SHOT_IMAGE", err_codes)
            self.assertIn("MISSING_ALT_IMAGE", err_codes)
            self.assertIn("MISSING_VOICE", err_codes)
            self.assertIn("STAGE_MISMATCH_HINT", warn_codes)

    def test_single_voice_mode_allows_character_speaker_tags_without_warning(self):
        with tempfile.TemporaryDirectory() as td:
            ep = self._make_episode(Path(td))
            (ep.parent.parent / "02_cast" / "voices.json").write_text(
                json.dumps({"voice_mode": "single", "default_speaker": "narrator", "speakers": {"narrator": {"vieneu_voice": "Ngọc Huyền"}}}),
                encoding="utf-8",
            )
            (ep / "script" / "prompts.json").write_text(json.dumps({"shots": []}), encoding="utf-8")
            rep = ve.validate_episode(ep)
            self.assertTrue(rep["ok"])
            self.assertNotIn("UNMAPPED_SPEAKER", {w["code"] for w in rep["warnings"]})


class TestMixFilterGraph(unittest.TestCase):
    def test_sidechain_ducking_default_on(self):
        ins, flt = mix.build_filter_graph(
            dur=120.0,
            voice_path=Path("voice.wav"),
            music="music.wav",
            amb="rain.wav",
            duck=True,
        )
        fc = ";".join(flt)
        self.assertIn("asplit=2[v_mix][v_sc]", fc)
        self.assertIn("[mus_raw][v_sc]sidechaincompress=", fc)
        self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=9", fc)
        self.assertIn("-stream_loop", ins)

    def test_multi_mood_music_cues(self):
        tm = {"dur": 90.0, "lines": {"001": {"t": 0.3, "d": 3.0}, "010": {"t": 45.0, "d": 4.0}}}
        ins, flt = mix.build_filter_graph(
            dur=90.0,
            voice_path=Path("voice.wav"),
            music_cues=[
                {"file": "calm.wav", "from": "001", "to": "010", "db": -22, "fade": 2.0},
                {"file": "battle.wav", "from": "010", "to": 90.0, "db": -20, "fade": 1.5},
            ],
            tm=tm,
            duck=True,
        )
        fc = ";".join(flt)
        self.assertIn("[mc0]", fc)
        self.assertIn("[mc1]", fc)
        self.assertIn("[mc0][mc1]amix=inputs=2:normalize=0[mus_raw]", fc)
        self.assertIn("sidechaincompress=", fc)


class TestStageHtmlContracts(unittest.TestCase):
    def test_stage_supports_shorthand_alt_shake_and_speakers(self):
        html = STAGE_HTML.read_text(encoding="utf-8")
        self.assertIn("normAlt", html)
        self.assertIn("typeof s.alt === 'string'", html)
        self.assertIn("s.shake ? s.t0", html)
        self.assertIn("crimsonFlash", html)
        self.assertIn("speakerLabels", html)
        self.assertIn("speaker: spk", html)
        self.assertIn("drawWatermark", html)
        self.assertIn("drawMicroIntro", html)
        self.assertIn("brand/brand.json", html)


class TestThumbnailsAndBranding(unittest.TestCase):
    def test_build_thumbnail_jobs_validates_both_aspects(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "02_cast" / "refs").mkdir(parents=True)
            (root / "02_cast" / "refs" / "hero.jpg").write_bytes(b"\xff\xd8\xff\xe0fake")
            ep = root / "03_episodes" / "ep_001"
            (ep / "script").mkdir(parents=True)
            (ep / "script" / "project.json").write_text(
                json.dumps({"title": "Huyết Thề Táng Kiếm — Chén Trà Mưa Đêm", "source_chapter": 1}),
                encoding="utf-8",
            )
            E = mt.resolve_episode(ep)
            meta, jobs = mt.build_thumbnail_jobs(
                E,
                hook="BỊ MÓC\nKIẾM CỐT!",
                refs=["refs/hero.jpg"],
            )
            self.assertEqual(meta["episodeBadge"], "TẬP 01")
            self.assertEqual(meta["seriesTitle"], "Huyết Thề Táng Kiếm")
            self.assertEqual(len(jobs), 2)
            self.assertEqual({j["aspect"] for j in jobs}, {"16:9", "9:16"})
            self.assertTrue(all(len(j["ref"]) == 1 for j in jobs))
            self.assertTrue(all("STRICTLY NO text" in j["prompt"] for j in jobs))

    def test_prep_transparent_logo_keys_black_background(self):
        import shutil, subprocess
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg not installed")
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "raw.jpg"
            dst = Path(td) / "logo.png"
            subprocess.run(
                [
                    "ffmpeg", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=black:s=128x128:d=0.1",
                    "-vf", "drawbox=x=44:y=44:w=40:h=40:color=red@1.0:t=fill",
                    "-frames:v", "1", str(src),
                ],
                check=True,
            )
            mt.prep_transparent_logo(src, dst, size=64)
            self.assertTrue(dst.exists())
            self.assertGreater(dst.stat().st_size, 100)


class TestMultiChapterMerger(unittest.TestCase):
    def test_prep_chapters_disables_middle_intros_and_outros(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for ch in (1, 2, 3):
                ep = root / "03_episodes" / f"ep_{ch:03d}"
                (ep / "script").mkdir(parents=True)
                (ep / "script" / "project.json").write_text(
                    json.dumps({"title": f"Huyết Thề Táng Kiếm — Chương {ch}", "source_chapter": ch}),
                    encoding="utf-8",
                )
            me.prep_chapters_for_bundle(
                root,
                [1, 2, 3],
                episode_num=1,
                episode_title="Bị Móc Kiếm Cốt & Huyết Thề",
                next_episode="Tập 02 — Bóng Ma Trở Về",
                aspect="16:9",
            )
            p1 = json.loads((root / "03_episodes/ep_001/script/project.json").read_text(encoding="utf-8"))
            p2 = json.loads((root / "03_episodes/ep_002/script/project.json").read_text(encoding="utf-8"))
            p3 = json.loads((root / "03_episodes/ep_003/script/project.json").read_text(encoding="utf-8"))

            self.assertEqual(p1["size"], [1920, 1080])
            self.assertFalse(p1["disableIntro"])
            self.assertTrue(p1["disableOutro"])
            self.assertTrue(p2["disableIntro"])
            self.assertTrue(p2["disableOutro"])
            self.assertTrue(p3["disableIntro"])
            self.assertFalse(p3["disableOutro"])
            self.assertEqual(p3["nextEpisode"], "Tập 02 — Bóng Ma Trở Về")

    def test_upload_pack_formats_youtube_timestamps(self):
        self.assertEqual(me.format_yt_timestamp(0), "00:00")
        self.assertEqual(me.format_yt_timestamp(436.7), "07:17")
        self.assertEqual(me.format_yt_timestamp(3725), "1:02:05")
        md = me.build_upload_pack_markdown(
            series_title="Huyết Thề Táng Kiếm",
            channel_name="Linh Họa Các",
            handle="@linhhoacac",
            episode_num=1,
            episode_title="Bị Móc Kiếm Cốt",
            chapters=[(1, "Chén Trà Mưa Đêm", 0.0), (2, "Khế Ước Dưới Mộ Kiếm", 438.0)],
            total_dur=1820.0,
            video_path=Path("YT_EP01_16x9.mp4"),
            thumb_16x9=Path("thumb_16x9.jpg"),
            thumb_9x16=None,
            next_episode="Tập 02",
        )
        self.assertIn("00:00 Chương 1: Chén Trà Mưa Đêm", md)
        self.assertIn("07:18 Chương 2: Khế Ước Dưới Mộ Kiếm", md)
        self.assertIn("#LinhHoaCac", md)

    def test_english_merger_thumbnails_validation_and_tts(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "01_novel").mkdir(parents=True)
            (root / "01_novel" / "novel.json").write_text(
                json.dumps({"title": "Ashblade Oath", "language": "en"}),
                encoding="utf-8",
            )
            (root / "02_cast" / "refs").mkdir(parents=True)
            (root / "02_cast" / "refs" / "kael.jpg").write_bytes(b"\xff\xd8\xff\xe0fake")
            (root / "02_cast" / "voices.json").write_text(
                json.dumps({"voice_mode": "single", "default_speaker": "narrator", "speakers": {"narrator": {"edge_voice": "vi-VN-NamMinhNeural"}}}),
                encoding="utf-8",
            )
            ep = root / "03_episodes" / "ep_001"
            (ep / "script").mkdir(parents=True)
            (ep / "media" / "img").mkdir(parents=True)
            (ep / "media" / "voice").mkdir(parents=True)
            (ep / "script" / "project.json").write_text(
                json.dumps({"title": "Ashblade Oath — Broken Core", "language": "en", "source_chapter": 1}),
                encoding="utf-8",
            )
            (ep / "script" / "lines.json").write_text(
                json.dumps([
                    {"id": "001", "speaker": "narrator", "text": "Rain fell over the ruined keep."},
                    {"id": "002", "speaker": "narrator", "text": "Lẫn tiếng Việt vào tập tiếng Anh."},
                ]),
                encoding="utf-8",
            )
            (ep / "script" / "shots.json").write_text(
                json.dumps([{"img": "s01", "line": "001"}]),
                encoding="utf-8",
            )
            (ep / "script" / "prompts.json").write_text(json.dumps({"shots": []}), encoding="utf-8")

            # Validator catches Vietnamese leak and Vietnamese TTS voice mismatch on English episode
            rep = ve.validate_episode(ep)
            self.assertEqual(rep["language"], "en")
            self.assertFalse(rep["ok"])
            codes = {e["code"] for e in rep["errors"]}
            self.assertIn("VIETNAMESE_LEAK_IN_EN_LINE", codes)
            self.assertIn("TTS_VOICE_LANG_MISMATCH", codes)

            # English thumbnails default to EP 01 and support omitting badge
            E = mt.resolve_episode(ep)
            meta_en, jobs_en = mt.build_thumbnail_jobs(E, hook="STRIPPED OF\nHIS CORE!", refs=["refs/kael.jpg"])
            self.assertEqual(meta_en["episodeBadge"], "EP 01")
            self.assertIn("dark progression fantasy", jobs_en[0]["prompt"].lower())
            meta_nobadge, _ = mt.build_thumbnail_jobs(E, hook="HE STOLE\nA GOD'S BLADE", episode_badge="", refs=["refs/kael.jpg"])
            self.assertEqual(meta_nobadge["episodeBadge"], "")

            # English prep_chapters & upload pack
            me.prep_chapters_for_bundle(root, [1], episode_num=1, episode_title="Cast Out to Die, He Claimed a Forbidden Blade", aspect="16:9")
            p1 = json.loads((ep / "script" / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(p1["endCard"][0], "END OF EPISODE 01")
            md_en = me.build_upload_pack_markdown(
                series_title="Ashblade Oath",
                channel_name="Obsidian Ink Tales",
                handle="@obsidianinktales",
                episode_num=1,
                episode_title="Cast Out to Die, He Claimed a Forbidden Blade",
                chapters=[(1, "Broken Core", 0.0), (2, "The Abyss Pact", 615.0)],
                total_dur=1920.0,
                video_path=Path("YT_EP01_16x9.mp4"),
                thumb_16x9=Path("thumb_16x9.jpg"),
                thumb_9x16=None,
                next_episode="Episode 02 — Return to the Citadel",
                lang="en",
            )
            self.assertIn("00:00 Chapter 1: Broken Core", md_en)
            self.assertIn("10:15 Chapter 2: The Abyss Pact", md_en)
            self.assertIn("#DarkFantasy #ProgressionFantasy", md_en)

            # English auto TTS skips Vietnamese-only VieNeu provider and prefers Kokoro -> Kitten when available
            orig_has_mod = tg.has_module
            orig_which = tg.shutil.which
            orig_kokoro_models = tg.find_kokoro_models
            orig_kitten_py = tg.find_kitten_python
            try:
                tg.has_module = lambda name: name in ("vieneu", "edge_tts")
                tg.shutil.which = lambda name: None
                tg.find_kokoro_models = lambda: None
                tg.find_kitten_python = lambda: None
                self.assertEqual(tg.detect_provider("auto", None, lang="vi"), "vieneu")
                self.assertEqual(tg.detect_provider("auto", None, lang="en"), "edge")

                tg.has_module = lambda name: name in ("vieneu", "kokoro_onnx", "edge_tts")
                tg.find_kokoro_models = lambda: (Path("kokoro-v1.0.onnx"), Path("voices-v1.0.bin"))
                self.assertEqual(tg.detect_provider("auto", None, lang="en"), "kokoro")
                self.assertEqual(tg.detect_provider("auto", None, lang="vi"), "vieneu")

                tg.find_kokoro_models = lambda: None
                tg.has_module = lambda name: name in ("vieneu", "kitten_tts_cpp", "edge_tts")
                self.assertEqual(tg.detect_provider("auto", None, lang="en"), "kitten")
                self.assertEqual(tg.detect_provider("kitten", None, lang="en"), "kitten")
                self.assertEqual(tg.kokoro_lang_for_voice("bm_george"), "en-gb")
                self.assertEqual(tg.kokoro_lang_for_voice("am_onyx"), "en-us")
                self.assertEqual(tg.kokoro_lang_for_voice("bm_george:0.65+am_onyx:0.35"), "en-gb")
            finally:
                tg.has_module = orig_has_mod
                tg.shutil.which = orig_which
                tg.find_kokoro_models = orig_kokoro_models
                tg.find_kitten_python = orig_kitten_py


if __name__ == "__main__":
    unittest.main()
