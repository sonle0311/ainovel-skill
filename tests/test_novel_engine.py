#!/usr/bin/env python3
"""Unit tests for ainovel deterministic engine (novel_engine.py):
  - Deterministic PASS/REVISE verdict enforcement & auditable overrides
  - Strict evidence-based quote verification (missing & fabricated quotes)
  - Chapter & Arc lifecycle routing (review before arc summary, revision invalidation,
    stale summary exclusion from context, stuck Arbiter accept-with-debt, book completion)
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

ENGINE = Path(__file__).resolve().parents[1] / "skills" / "ainovel" / "scripts" / "novel_engine.py"

DIMS = [
    "setting_consistency",
    "character_behavior",
    "pacing",
    "narrative_coherence",
    "foreshadowing",
    "hooks",
    "aesthetic_quality",
]


def run_engine(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ENGINE), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def make_review_payload(
    *,
    chapter: int = 1,
    verdict: Optional[str] = "PASS",
    score: float = 8.5,
    dim_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    dims: Dict[str, Any] = {}
    for d in DIMS:
        dims[d] = {"score": score, "notes": "ok", "issues": []}
    if dim_overrides:
        for k, v in dim_overrides.items():
            dims[k] = v
    payload: Dict[str, Any] = {
        "chapter": chapter,
        "strengths": ["Solid pacing."],
        "dimensions": dims,
        "revision_priorities": [],
    }
    if verdict is not None:
        payload["verdict"] = verdict
    if extra:
        payload.update(extra)
    return payload


class _EngineTestBase(unittest.TestCase):
    def _init_project(
        self,
        td: str,
        *,
        target_chapters: int = 4,
        arc1_chapters: List[int] = [1, 2],
        arc2_chapters: List[int] = [],
        require_evidence: bool = True,
    ) -> Path:
        proj = Path(td) / "demo_novel"
        res = run_engine(
            "init",
            str(proj),
            "--title",
            "Huyết Thề Thử Nghiệm",
            "--premise",
            "Một kiếm khách tìm lại sự thật sau biến cố.",
            "--lang",
            "vi",
            "--target-chapters",
            str(target_chapters),
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        if not require_evidence:
            cfg = json.loads((proj / "novel.json").read_text(encoding="utf-8"))
            cfg["review_policy"]["require_textual_evidence"] = False
            (proj / "novel.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

        (proj / "world.json").write_text(
            json.dumps({"logline": "x", "setting_summary": "Thế giới kiếm hiệp u tối."}, ensure_ascii=False),
            encoding="utf-8",
        )
        (proj / "characters.json").write_text(
            json.dumps(
                {
                    "characters": [{"name": "Thẩm Tịch", "role": "protagonist"}],
                    "relationships": [],
                    "address_matrix": [],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        arcs: List[Dict[str, Any]] = [
            {
                "arc": 1,
                "title": "Khởi đầu",
                "chapter_range": [min(arc1_chapters), max(arc1_chapters)],
                "chapters": [
                    {"chapter": c, "title": f"Chương {c}", "characters": ["Thẩm Tịch"]}
                    for c in arc1_chapters
                ],
            }
        ]
        if arc2_chapters or target_chapters > max(arc1_chapters):
            arcs.append(
                {
                    "arc": 2,
                    "title": "Diễn biến",
                    "chapter_range": [max(arc1_chapters) + 1, target_chapters],
                    "chapters": [
                        {"chapter": c, "title": f"Chương {c}", "characters": ["Thẩm Tịch"]}
                        for c in arc2_chapters
                    ],
                }
            )
        (proj / "outline.json").write_text(
            json.dumps(
                {
                    "compass": {"central_conflict": "Báo thù", "theme": "Công lý"},
                    "volumes": [{"volume": 1, "title": "Quyển 1", "arcs": arcs}],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return proj

    def _commit_chapter(
        self,
        proj: Path,
        ch: int,
        prose: str = "# Chương\n\n“Trời mưa rất to ngoài hiên đá,” Thẩm Tịch nói khẽ.\n",
        *,
        is_revision: bool = False,
    ) -> Dict[str, Any]:
        draft = proj / "drafts" / f"ch_{ch:03d}_draft.md"
        summary = proj / "drafts" / f"ch_{ch:03d}_summary.json"
        draft.write_text(prose, encoding="utf-8")
        summary.write_text(
            json.dumps(
                {
                    "chapter": ch,
                    "title": f"Chương {ch}",
                    "summary": f"Tóm tắt chương {ch}.",
                    "characters_present": ["Thẩm Tịch"],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        cmd = [
            "commit-chapter",
            str(proj),
            "--chapter",
            str(ch),
            "--file",
            str(draft),
            "--summary-json",
            str(summary),
        ]
        if is_revision:
            cmd.append("--is-revision")
        res = run_engine(*cmd)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)

    def _save_review(
        self,
        proj: Path,
        ch: int,
        payload: Dict[str, Any],
        *,
        override_reason: Optional[str] = None,
        expect_ok: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        rev_path = proj / "drafts" / f"ch_{ch:03d}_review.json"
        rev_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        cmd = ["save-review", str(proj), "--chapter", str(ch), "--review-json", str(rev_path)]
        if override_reason is not None:
            cmd.extend(["--override-pass-reason", override_reason])
        res = run_engine(*cmd)
        if expect_ok:
            self.assertEqual(res.returncode, 0, res.stderr)
        else:
            self.assertNotEqual(res.returncode, 0, f"Expected failure, got stdout={res.stdout}")
        return res

    def _status(self, proj: Path) -> Dict[str, Any]:
        res = run_engine("status", str(proj))
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)


class TestReviewVerdictEnforcement(_EngineTestBase):
    def test_low_scores_cannot_bypass_with_pass_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td)
            self._commit_chapter(proj, 1)
            payload = make_review_payload(chapter=1, verdict="PASS", score=1.0)
            res = self._save_review(proj, 1, payload)
            out = json.loads(res.stdout)
            self.assertEqual(out["overall_score"], 1.0)
            self.assertEqual(out["computed_verdict"], "REVISE")
            self.assertEqual(out["verdict"], "REVISE")
            self.assertTrue(out["warnings"])
            self.assertEqual(out["next_route"]["next_action"], "WRITER_REVISE")

    def test_single_low_dimension_blocks_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td)
            self._commit_chapter(proj, 1)
            payload = make_review_payload(
                chapter=1,
                verdict="PASS",
                score=9.0,
                dim_overrides={"pacing": {"score": 5.5, "notes": "too slow", "issues": []}},
            )
            out = json.loads(self._save_review(proj, 1, payload).stdout)
            self.assertGreaterEqual(out["overall_score"], 7.5)
            self.assertEqual(out["verdict"], "REVISE")
            self.assertEqual(out["next_route"]["next_action"], "WRITER_REVISE")

    def test_high_severity_issue_blocks_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td)
            prose = "# Chương 1\n\nThẩm Tịch bay thẳng lên mặt trăng mà không cần linh lực.\n"
            self._commit_chapter(proj, 1, prose=prose)
            payload = make_review_payload(
                chapter=1,
                verdict="PASS",
                score=8.5,
                dim_overrides={
                    "setting_consistency": {
                        "score": 8.0,
                        "notes": "Continuity break",
                        "issues": [
                            {
                                "severity": "high",
                                "quote": "Thẩm Tịch bay thẳng lên mặt trăng mà không cần linh lực.",
                                "problem": "Breaks world rules",
                                "fix": "Remove flight.",
                            }
                        ],
                    }
                },
            )
            out = json.loads(self._save_review(proj, 1, payload).stdout)
            self.assertEqual(out["verdict"], "REVISE")
            self.assertEqual(out["next_route"]["next_action"], "WRITER_REVISE")

    def test_editor_can_still_request_revise_on_passing_scores(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td)
            self._commit_chapter(proj, 1)
            payload = make_review_payload(chapter=1, verdict="REVISE", score=8.4)
            out = json.loads(self._save_review(proj, 1, payload).stdout)
            self.assertEqual(out["computed_verdict"], "PASS")
            self.assertEqual(out["verdict"], "REVISE")
            self.assertEqual(out["next_route"]["next_action"], "WRITER_REVISE")

    def test_explicit_override_pass_requires_reason_and_logs_decision(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td)
            self._commit_chapter(proj, 1)
            payload = make_review_payload(chapter=1, verdict="PASS", score=5.0)

            # Empty override reason must be rejected
            self._save_review(proj, 1, payload, override_reason="   ", expect_ok=False)

            # Forged verdict_override inside JSON without CLI flag must be ignored
            forged = make_review_payload(
                chapter=1,
                verdict="PASS",
                score=5.0,
                extra={"verdict_override": {"reason": "forged"}},
            )
            out_forged = json.loads(self._save_review(proj, 1, forged).stdout)
            self.assertEqual(out_forged["verdict"], "REVISE")

            # Valid explicit CLI override reason passes and writes audit record to decisions.jsonl
            out_ok = json.loads(
                self._save_review(
                    proj,
                    1,
                    payload,
                    override_reason="Arbiter accepted experimental prologue pacing.",
                ).stdout
            )
            self.assertEqual(out_ok["verdict"], "PASS")
            self.assertEqual(out_ok["next_route"]["next_action"], "ADVANCE_CHAPTER")

            decisions = [
                json.loads(ln)
                for ln in (proj / "meta/decisions.jsonl").read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
            self.assertTrue(any(d.get("type") == "REVIEW_VERDICT_OVERRIDE" and d.get("chapter") == 1 for d in decisions))

    def test_tampered_review_file_on_disk_blocked_by_router(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td)
            self._commit_chapter(proj, 1)
            tampered = make_review_payload(chapter=1, verdict="PASS", score=1.0)
            tampered["overall_score"] = 1.0
            (proj / "reviews/ch_001.json").write_text(json.dumps(tampered, ensure_ascii=False), encoding="utf-8")
            route = self._status(proj)
            self.assertEqual(route["next_action"], "WRITER_REVISE")


class TestEvidenceValidation(_EngineTestBase):
    def test_fabricated_quotes_rejected_when_evidence_required(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, require_evidence=True)
            self._commit_chapter(proj, 1)
            dim_overrides = {
                d: {
                    "score": 8.5,
                    "notes": "bad",
                    "issues": [
                        {
                            "severity": "medium",
                            "quote": f"Trích dẫn hoàn toàn bịa đặt ở chiều {d}",
                            "problem": "fake",
                            "fix": "none",
                        }
                    ],
                }
                for d in DIMS
            }
            payload = make_review_payload(chapter=1, verdict="PASS", score=8.5, dim_overrides=dim_overrides)
            res = self._save_review(proj, 1, payload, expect_ok=False)
            self.assertIn("unverified quote(s)", res.stderr)
            self.assertFalse((proj / "reviews/ch_001.json").exists())

    def test_missing_quote_rejected_when_evidence_required(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, require_evidence=True)
            self._commit_chapter(proj, 1)
            payload = make_review_payload(
                chapter=1,
                verdict="PASS",
                score=8.5,
                dim_overrides={
                    "hooks": {
                        "score": 8.0,
                        "notes": "weak hook",
                        "issues": [{"severity": "low", "quote": "   ", "problem": "p", "fix": "f"}],
                    }
                },
            )
            res = self._save_review(proj, 1, payload, expect_ok=False)
            self.assertIn("missing a direct 'quote'", res.stderr)
            self.assertFalse((proj / "reviews/ch_001.json").exists())

    def test_normalized_vietnamese_and_smart_quotes_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, require_evidence=True)
            prose = "# Chương 1\n\n“Trời mưa rất to\nngoài hiên đá,” Thẩm Tịch nói khẽ.\n"
            self._commit_chapter(proj, 1, prose=prose)
            # NFD diacritics + straight ASCII quotes + collapsed newline
            nfd_quote = unicodedata.normalize("NFD", '"Trời mưa rất to ngoài hiên đá," Thẩm Tịch nói khẽ.')
            payload = make_review_payload(
                chapter=1,
                verdict="PASS",
                score=8.5,
                dim_overrides={
                    "aesthetic_quality": {
                        "score": 8.2,
                        "notes": "minor phrasing note",
                        "issues": [
                            {
                                "severity": "low",
                                "quote": nfd_quote,
                                "problem": "Slightly flat",
                                "fix": "Sharpen verb",
                            }
                        ],
                    }
                },
            )
            out = json.loads(self._save_review(proj, 1, payload).stdout)
            self.assertEqual(out["verdict"], "PASS")
            self.assertEqual(out["unverified_quotes"], [])

    def test_unverified_quotes_allowed_only_when_policy_disables_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, require_evidence=False)
            self._commit_chapter(proj, 1)
            payload = make_review_payload(
                chapter=1,
                verdict="PASS",
                score=8.5,
                dim_overrides={
                    "hooks": {
                        "score": 8.0,
                        "notes": "n",
                        "issues": [{"severity": "low", "quote": "Câu không có trong chương", "problem": "p", "fix": "f"}],
                    }
                },
            )
            out = json.loads(self._save_review(proj, 1, payload).stdout)
            self.assertEqual(out["verdict"], "PASS")
            self.assertEqual(len(out["unverified_quotes"]), 1)


class TestChapterAndArcLifecycle(_EngineTestBase):
    def test_arc_summary_runs_only_after_last_chapter_passes_review(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, target_chapters=4, arc1_chapters=[1, 2], arc2_chapters=[])

            # Chapter 1: commit -> review PASS -> advance to ch 2
            self.assertEqual(self._commit_chapter(proj, 1)["next_route"]["next_action"], "EDITOR_REVIEW")
            out1 = json.loads(self._save_review(proj, 1, make_review_payload(chapter=1, score=8.5)).stdout)
            self.assertEqual(out1["next_route"]["next_action"], "ADVANCE_CHAPTER")
            self.assertEqual(run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", "2").returncode, 0)

            # Chapter 2 (Arc 1 finale): MUST route to EDITOR_REVIEW before EDITOR_ARC_SUMMARY!
            commit2 = self._commit_chapter(proj, 2)
            self.assertEqual(commit2["next_route"]["next_action"], "EDITOR_REVIEW")
            self.assertEqual(commit2["next_route"]["chapter"], 2)

            # Chapter 2 fails review -> WRITER_REVISE (still NOT EDITOR_ARC_SUMMARY)
            rev2_fail = json.loads(self._save_review(proj, 2, make_review_payload(chapter=2, verdict="REVISE", score=6.5)).stdout)
            self.assertEqual(rev2_fail["next_route"]["next_action"], "WRITER_REVISE")

            # Chapter 2 revised -> EDITOR_REVIEW again
            commit2_rev = self._commit_chapter(proj, 2, prose="# Chương 2 (sửa)\n\nKết thúc mới rõ ràng hơn.\n", is_revision=True)
            self.assertEqual(commit2_rev["next_route"]["next_action"], "EDITOR_REVIEW")

            # Chapter 2 passes review -> ADVANCE_CHAPTER -> after ADVANCE, EDITOR_ARC_SUMMARY!
            rev2_pass = json.loads(self._save_review(proj, 2, make_review_payload(chapter=2, verdict="PASS", score=8.6)).stdout)
            self.assertEqual(rev2_pass["next_route"]["next_action"], "ADVANCE_CHAPTER")
            adv = run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", "3")
            self.assertEqual(adv.returncode, 0, adv.stderr)
            route_after_adv = json.loads(adv.stdout)["route"]
            self.assertEqual(route_after_adv["next_action"], "EDITOR_ARC_SUMMARY")
            self.assertEqual(route_after_adv["arc_id"], "vol_01_arc_01")
            self.assertFalse(route_after_adv["is_refresh"])

            # Writing arc summary unlocks ARCHITECT_ROLL_ARC for chapter 3
            (proj / "summaries/arcs/vol_01_arc_01.json").write_text(
                json.dumps({"volume": 1, "arc": 1, "summary": "Tóm tắt Arc 1 chuẩn."}, ensure_ascii=False),
                encoding="utf-8",
            )
            self.assertEqual(self._status(proj)["next_action"], "ARCHITECT_ROLL_ARC")

    def test_revising_source_chapter_invalidates_arc_summary_and_excludes_from_context(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, target_chapters=4, arc1_chapters=[1, 2], arc2_chapters=[3, 4])

            # Finish Arc 1 cleanly and write arc summary
            for ch in (1, 2):
                self._commit_chapter(proj, ch)
                self._save_review(proj, ch, make_review_payload(chapter=ch, score=8.5))
                run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", str(ch + 1))

            arc_sum_path = proj / "summaries/arcs/vol_01_arc_01.json"
            arc_sum_path.write_text(
                json.dumps({"volume": 1, "arc": 1, "summary": "Kết thúc cũ trước khi sửa."}, ensure_ascii=False),
                encoding="utf-8",
            )
            self.assertEqual(self._status(proj)["next_action"], "WRITER_PLAN")

            # Now revise chapter 2 (source chapter of Arc 1)
            commit_rev = self._commit_chapter(
                proj,
                2,
                prose="# Chương 2 (bản mới)\n\nNhân vật rẽ sang hướng hoàn toàn khác.\n",
                is_revision=True,
            )
            self.assertIn("vol_01_arc_01", commit_rev["invalidated_summaries"])
            self.assertEqual(commit_rev["next_route"]["next_action"], "EDITOR_REVIEW")

            # Existing arc summary is marked stale, and context for chapter 3 excludes it
            stale_data = json.loads(arc_sum_path.read_text(encoding="utf-8"))
            self.assertTrue(stale_data["stale"])
            self.assertEqual(stale_data["stale_chapters"], [2])

            ctx_res = run_engine("context", str(proj), "--chapter", "3")
            self.assertEqual(ctx_res.returncode, 0, ctx_res.stderr)
            ctx = json.loads(ctx_res.stdout)
            self.assertEqual(ctx["tier_2_arc_summaries"], [])
            self.assertEqual(ctx["stale_arc_summaries_excluded"], ["vol_01_arc_01"])

            # Re-review ch 2 PASS -> ADVANCE to ch 3 -> router MUST demand arc summary refresh!
            self._save_review(proj, 2, make_review_payload(chapter=2, score=8.8))
            adv = json.loads(run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", "3").stdout)
            self.assertEqual(adv["route"]["next_action"], "EDITOR_ARC_SUMMARY")
            self.assertTrue(adv["route"]["is_refresh"])
            self.assertEqual(adv["route"]["stale_chapters"], [2])

            # Refresh arc summary -> unblocks ch 3 and restores Tier 2 context
            arc_sum_path.write_text(
                json.dumps({"volume": 1, "arc": 1, "summary": "Kết thúc mới sau khi sửa."}, ensure_ascii=False),
                encoding="utf-8",
            )
            self.assertEqual(self._status(proj)["next_action"], "WRITER_PLAN")
            ctx2 = json.loads(run_engine("context", str(proj), "--chapter", "3").stdout)
            self.assertEqual(len(ctx2["tier_2_arc_summaries"]), 1)
            self.assertNotIn("stale_arc_summaries_excluded", ctx2)

    def test_stuck_arc_finale_accepted_with_debt_allows_arc_summary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, target_chapters=4, arc1_chapters=[1, 2], arc2_chapters=[])
            self._commit_chapter(proj, 1)
            self._save_review(proj, 1, make_review_payload(chapter=1, score=8.5))
            run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", "2")

            # Ch 2 fails review 3 times (hits max_revisions_per_chapter = 2)
            self._commit_chapter(proj, 2)
            self._save_review(proj, 2, make_review_payload(chapter=2, score=6.5))
            self._commit_chapter(proj, 2, is_revision=True)
            self._save_review(proj, 2, make_review_payload(chapter=2, score=6.6))
            self._commit_chapter(proj, 2, is_revision=True)
            out_stuck = json.loads(self._save_review(proj, 2, make_review_payload(chapter=2, score=6.7)).stdout)
            self.assertEqual(out_stuck["next_route"]["next_action"], "ARBITER_RESOLVE_STUCK")

            # Arbiter accepts with debt via ADVANCE -> unblocks EDITOR_ARC_SUMMARY (no deadlock)
            adv = json.loads(
                run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", "3", "--note", "Accept with debt").stdout
            )
            self.assertIn(2, adv["progress"]["accepted_with_debt_chapters"])
            self.assertEqual(adv["route"]["next_action"], "EDITOR_ARC_SUMMARY")

    def test_final_arc_summary_runs_before_book_completed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, target_chapters=2, arc1_chapters=[1, 2], arc2_chapters=[])
            for ch in (1, 2):
                self._commit_chapter(proj, ch)
                self._save_review(proj, ch, make_review_payload(chapter=ch, score=8.5))
                run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", str(ch + 1))

            self.assertEqual(self._status(proj)["next_action"], "EDITOR_ARC_SUMMARY")
            (proj / "summaries/arcs/vol_01_arc_01.json").write_text(
                json.dumps({"volume": 1, "arc": 1, "summary": "Tóm tắt cuối sách."}, ensure_ascii=False),
                encoding="utf-8",
            )
            self.assertEqual(self._status(proj)["next_action"], "COMPLETED")

    def test_manual_advance_past_unreviewed_chapter_blocked_before_arc_summary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_project(td, target_chapters=4, arc1_chapters=[1, 2], arc2_chapters=[])
            self._commit_chapter(proj, 1)
            self._save_review(proj, 1, make_review_payload(chapter=1, score=8.5))
            run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", "2")

            # Commit ch 2 without reviewing, then manually force ADVANCE to ch 3
            self._commit_chapter(proj, 2)
            adv = json.loads(run_engine("checkpoint", str(proj), "--step", "ADVANCE", "--chapter", "3").stdout)
            self.assertEqual(adv["route"]["next_action"], "EDITOR_REVIEW")
            self.assertEqual(adv["route"]["chapter"], 2)


class TestEnglishProseChecker(_EngineTestBase):
    def _init_en_project(self, td: str) -> Path:
        proj = Path(td) / "en_dark_fantasy"
        res = run_engine(
            "init",
            str(proj),
            "--title",
            "Ashblade Oath",
            "--premise",
            "A stripped sword prodigy survives the abyss and climbs back for vengeance.",
            "--lang",
            "en",
            "--genre",
            "Dark Progression Fantasy",
            "--target-chapters",
            "4",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        (proj / "world.json").write_text(
            json.dumps({"logline": "x", "setting_summary": "A grimdark realm of shattered sword sects."}),
            encoding="utf-8",
        )
        (proj / "characters.json").write_text(
            json.dumps({"characters": [{"name": "Kael", "role": "protagonist"}], "relationships": []}),
            encoding="utf-8",
        )
        (proj / "outline.json").write_text(
            json.dumps({
                "compass": {"central_conflict": "Revenge", "theme": "Cost of power"},
                "volumes": [{
                    "volume": 1,
                    "title": "Volume 1",
                    "arcs": [{
                        "arc": 1,
                        "title": "The Pit",
                        "chapter_range": [1, 2],
                        "chapters": [{"chapter": 1, "title": "Broken Core", "characters": ["Kael"]}],
                    }],
                }],
            }),
            encoding="utf-8",
        )
        return proj

    def test_check_prose_passes_clean_english_and_flags_vietnamese_leak_and_slop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = self._init_en_project(td)
            clean_draft = proj / "drafts" / "ch_001_clean.md"
            clean_draft.write_text(
                "# Chapter 1: Broken Core\n\n"
                "Rain hammered the basalt steps. Kael gripped the cracked hilt until blood slicked his palm.\n\n"
                '"Drop the sword," Vance said.\n',
                encoding="utf-8",
            )
            res_ok = run_engine("check-prose", str(proj), "--file", str(clean_draft), "--strict")
            self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)
            out_ok = json.loads(res_ok.stdout)
            self.assertTrue(out_ok["ok"])
            self.assertEqual(out_ok["ai_slop_hits"], [])
            self.assertEqual(out_ok["vietnamese_leaks"], [])

            bad_draft = proj / "drafts" / "ch_001_bad.md"
            bad_draft.write_text(
                "# Chapter 1: Broken Core\n\n"
                "A shiver ran down his spine in the palpable tension of the ethereal tapestry.\n\n"
                "Kael whispered: \"Chén trà này có độc.\"\n\n"
                "\"Unclosed quote line.\n",
                encoding="utf-8",
            )
            res_bad = run_engine("check-prose", str(proj), "--file", str(bad_draft))
            self.assertNotEqual(res_bad.returncode, 0)
            out_bad = json.loads(res_bad.stdout)
            self.assertFalse(out_bad["ok"])
            self.assertTrue(out_bad["vietnamese_leaks"])
            self.assertGreaterEqual(len(out_bad["ai_slop_hits"]), 3)
            self.assertTrue(out_bad["unbalanced_quote_lines"])

            # commit-chapter automatically attaches english_quality report for lang=en
            sum_file = proj / "drafts" / "ch_001_summary.json"
            sum_file.write_text(
                json.dumps({"chapter": 1, "title": "Broken Core", "summary": "Kael survives.", "characters_present": ["Kael"]}),
                encoding="utf-8",
            )
            res_commit = run_engine(
                "commit-chapter", str(proj), "--chapter", "1", "--file", str(bad_draft), "--summary-json", str(sum_file)
            )
            self.assertEqual(res_commit.returncode, 0, res_commit.stderr)
            committed = json.loads(res_commit.stdout)
            self.assertIn("english_quality", committed)
            self.assertFalse(committed["english_quality"]["ok"])


if __name__ == "__main__":
    unittest.main()
