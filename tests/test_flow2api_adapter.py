#!/usr/bin/env python3
"""
Mock & fixture test suite for ainovel-skill Flow2API integration.
Zero paid network calls — all HTTP/SSE responses are mocked locally.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skills" / "motion-comic-film" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import flow2api_client as f2a
import layout
import make_jobs
import studio_board


class FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200, headers: dict | None = None, chunk_size: int = 0) -> None:
        self._buf = io.BytesIO(body)
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}
        self._chunk_size = chunk_size

    def read(self, n: int = -1) -> bytes:
        if self._chunk_size and (n < 0 or n > self._chunk_size):
            n = self._chunk_size
        return self._buf.read(n)


def make_http_error(code: int, payload: dict, headers: dict | None = None) -> urllib.error.HTTPError:
    raw = json.dumps(payload).encode("utf-8")
    return urllib.error.HTTPError(
        url="http://localhost:8000/v1/test",
        code=code,
        msg="Error",
        hdrs=headers or {},
        fp=io.BytesIO(raw),
    )


class TestFlow2APIConfigAndSecurity(unittest.TestCase):
    def test_proxy_prefix_preserved_and_v1_stripped(self) -> None:
        cfg = f2a.Flow2APIConfig(base_url="https://proxy.example.com/flow-prefix", api_key="sk-live-secret-9999")
        self.assertEqual(cfg.url("/v1/models"), "https://proxy.example.com/flow-prefix/v1/models")
        self.assertEqual(cfg.url("/v1beta/models"), "https://proxy.example.com/flow-prefix/v1beta/models")
        self.assertEqual(cfg.validate(require_key=True), [])

    def test_placeholder_key_rejected_and_secrets_masked(self) -> None:
        cfg = f2a.Flow2APIConfig(base_url="http://localhost:8000", api_key="REPLACE_WITH_SERVER_API_KEY")
        issues = cfg.validate(require_key=True)
        self.assertTrue(any("FLOW2API_API_KEY" in i for i in issues))
        summary = cfg.public_summary()
        self.assertFalse(summary["api_key_configured"])
        self.assertEqual(summary["api_key_masked"], "<placeholder>")

        leaked = f2a.sanitize_log_text("Authorization: Bearer sk-very-secret-12345 ?key=abc", secret="sk-very-secret-12345")
        self.assertNotIn("sk-very-secret-12345", leaked)
        self.assertNotIn("?key=abc", leaked)


class TestModelRegistryAndValidation(unittest.TestCase):
    def test_image_defaults_and_payload(self) -> None:
        for m in ("gemini-3.0-pro-image", "gemini-3.1-flash-image", "gemini-3.1-flash-lite-image"):
            p = f2a.validate_and_build_payload(model=m, prompt="A red bicycle beside a lake")
            self.assertEqual(p["model"], m)
            self.assertEqual(p["generationConfig"]["imageConfig"], {"aspectRatio": "16:9", "imageSize": "1K"})
            self.assertNotIn("videoConfig", p["generationConfig"])

    def test_retired_models_rejected(self) -> None:
        for retired in ("omni-1.1-flash", "veo-3.1-fast", "veo-3.1-quality"):
            with self.assertRaises(f2a.Flow2APIValidationError):
                f2a.validate_and_build_payload(model=retired, prompt="test")

    def test_video_exact_row_rules(self) -> None:
        # Valid veo-3.1-lite t2v
        p = f2a.validate_and_build_payload(model="veo-3.1-lite", prompt="Lake pan", mode="t2v", duration_seconds=6, aspect_ratio="9:16")
        self.assertEqual(p["generationConfig"]["videoConfig"], {"durationSeconds": 6, "aspectRatio": "9:16", "mode": "t2v"})
        self.assertNotIn("imageConfig", p["generationConfig"])

        # Invalid: veo-3.1-lite i2v duration 8s (only 4,6 allowed)
        with self.assertRaises(f2a.Flow2APIValidationError):
            f2a.validate_and_build_payload(model="veo-3.1-lite", prompt="x", mode="i2v", duration_seconds=8, refs=["https://example.com/a.png"])

        # Invalid: veo-3.1-lite t2v with ref image
        with self.assertRaises(f2a.Flow2APIValidationError):
            f2a.validate_and_build_payload(model="veo-3.1-lite", prompt="x", mode="t2v", duration_seconds=8, refs=["https://example.com/a.png"])

        # Invalid: omni-1.2-flash i2v 12s with 2 refs (11-15s allows max 1 ref)
        with self.assertRaises(f2a.Flow2APIValidationError):
            f2a.validate_and_build_payload(
                model="omni-1.2-flash",
                prompt="x",
                mode="i2v",
                duration_seconds=12,
                refs=["https://example.com/a.png", "https://example.com/b.png"],
            )

        # Valid: omni-1.2-flash i2v 10s with 2 refs (3-10s allows 1-2 refs)
        p2 = f2a.validate_and_build_payload(
            model="omni-1.2-flash",
            prompt="Transition",
            mode="i2v",
            duration_seconds=10,
            refs=["https://example.com/a.png", "https://example.com/b.png"],
        )
        self.assertEqual(len(p2["messages"][0]["content"]), 3)

        # Invalid: extend without source_media_id
        with self.assertRaises(f2a.Flow2APIValidationError):
            f2a.validate_and_build_payload(model="omni-1.2-flash", prompt="Continue", mode="extend", duration_seconds=4)

        # Valid: extend with data-media-id
        p3 = f2a.validate_and_build_payload(
            model="omni-1.2-flash",
            prompt="Continue",
            mode="extend",
            duration_seconds=4,
            source_media_id="media_abc123",
        )
        self.assertEqual(p3["messages"][0]["content"][1]["image_url"]["url"], "extend://media_abc123")

        # Invalid: float durationSeconds (must be int)
        with self.assertRaises(f2a.Flow2APIValidationError):
            f2a.validate_and_build_payload(model="omni-1.2-flash", prompt="x", mode="auto", duration_seconds=8.0)  # type: ignore[arg-type]

    def test_local_image_attachment_encoding_and_mime_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            png = Path(td) / "ref.png"
            png.write_bytes(b"\x89PNG\r\n\x1a\nfakebytes")
            uri = f2a.encode_image_attachment(str(png))
            self.assertTrue(uri.startswith("data:image/png;base64,"))

            bad = Path(td) / "script.txt"
            bad.write_text("not an image", encoding="utf-8")
            with self.assertRaises(f2a.Flow2APIValidationError):
                f2a.encode_image_attachment(str(bad))


class TestSSEAndSafeMediaParser(unittest.TestCase):
    def test_chunked_crlf_utf8_sse_separates_progress_and_captures_media_id(self) -> None:
        frames = (
            'data: {"choices":[{"delta":{"reasoning_content":"Đang tạo khung hình..."}}]}\r\n\r\n'
            'data: {"choices":[{"delta":{"content":"```html\\n<video src=\\"/cache/out.mp4\\" data-media-id=\\"vid_987\\"></video>\\n```"}}]}\r\n\r\n'
            'data: [DONE]\r\n\r\n'
        ).encode("utf-8")
        # Split into tiny 7-byte chunks to break multibyte UTF-8 & CRLF boundaries
        chunks = [frames[i : i + 7] for i in range(0, len(frames), 7)]
        seen_progress: list[str] = []
        res = f2a.parse_sse_chunks(chunks, on_progress=seen_progress.append)
        self.assertTrue(res.saw_done)
        self.assertEqual(seen_progress, ["Đang tạo khung hình..."])

        media = f2a.parse_safe_media(res.final_content, service_root="http://localhost:8000")
        self.assertEqual(media.kind, "video")
        self.assertEqual(media.url, "http://localhost:8000/cache/out.mp4")
        self.assertEqual(media.media_id, "vid_987")

    def test_sse_in_stream_error_and_missing_done(self) -> None:
        err_stream = [b'data: {"error":{"message":"Queue timeout","status_code":429,"code":"server_busy","retry_after":10}}\n\n']
        with self.assertRaises(f2a.Flow2APIError) as ctx:
            f2a.parse_sse_chunks(err_stream)
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertTrue(ctx.exception.retryable)

        no_done = [b'data: {"choices":[{"delta":{"content":"![img](http://localhost:8000/a.png)"}}]}\n\n']
        with self.assertRaises(f2a.Flow2APIError):
            f2a.parse_sse_chunks(no_done)

    def test_safe_media_blocks_untrusted_origin_and_xss(self) -> None:
        with self.assertRaises(f2a.Flow2APIError):
            f2a.parse_safe_media("![x](https://evil.example.com/a.png)", service_root="http://localhost:8000")
        with self.assertRaises(f2a.Flow2APIError):
            f2a.parse_safe_media("![x](javascript:alert(1))", service_root="http://localhost:8000")
        ok = f2a.parse_safe_media(
            "![x](https://cdn.trusted.com/a.png)",
            service_root="http://localhost:8000",
            allowed_origins=("https://cdn.trusted.com",),
        )
        self.assertEqual(ok.url, "https://cdn.trusted.com/a.png")


class TestClientDiscoveryJobsAndRetries(unittest.TestCase):
    def test_discovery_and_403_no_retry(self) -> None:
        calls: list[str] = []

        def opener(req, timeout):
            calls.append(req.full_url)
            if req.full_url.endswith("/v1/models"):
                return FakeHTTPResponse(json.dumps({"data": [{"id": "gemini-3.1-flash-image"}, {"id": "omni-1.2-flash"}]}).encode())
            if req.full_url.endswith("/v1/models/aliases"):
                return FakeHTTPResponse(json.dumps({"gemini-3.1-flash-image": "image"}).encode())
            raise make_http_error(403, {"error": {"message": "Forbidden", "code": "model_not_allowed"}})

        client = f2a.Flow2APIClient(
            f2a.Flow2APIConfig(base_url="http://localhost:8000", api_key="sk-test-valid-key"),
            opener=opener,
            sleep_fn=lambda _: None,
        )
        disc = client.discover_models(max_retries=2)
        self.assertTrue(disc["ok"])
        self.assertIn("omni-1.2-flash", disc["models"])
        # /v1beta/models returned 403 -> must NOT retry (only 1 call)
        self.assertEqual(calls.count("http://localhost:8000/v1beta/models"), 1)

    def test_async_job_429_retry_poll_and_cancel_caveat(self) -> None:
        state = {"submit_calls": 0, "poll_calls": 0}
        sleeps: list[float] = []

        def opener(req, timeout):
            if req.method == "POST" and req.full_url.endswith("/v1/jobs"):
                state["submit_calls"] += 1
                if state["submit_calls"] == 1:
                    raise make_http_error(429, {"error": {"code": "server_busy", "retry_after": 2}}, headers={"Retry-After": "2"})
                return FakeHTTPResponse(json.dumps({"id": "job_001", "status": "queued"}).encode(), status=202, headers={"Retry-After": "1"})
            if req.method == "GET" and req.full_url.endswith("/v1/jobs/job_001"):
                state["poll_calls"] += 1
                if state["poll_calls"] == 1:
                    return FakeHTTPResponse(json.dumps({"id": "job_001", "status": "running"}).encode(), headers={"Retry-After": "1"})
                return FakeHTTPResponse(json.dumps({"id": "job_001", "status": "succeeded", "output_url": "http://localhost:8000/cache/a.png"}).encode())
            if req.method == "DELETE" and req.full_url.endswith("/v1/jobs/job_001"):
                return FakeHTTPResponse(json.dumps({"id": "job_001", "status": "canceled"}).encode())
            raise AssertionError(f"Unexpected request: {req.method} {req.full_url}")

        client = f2a.Flow2APIClient(
            f2a.Flow2APIConfig(base_url="http://localhost:8000", api_key="sk-test-valid-key", pacing_ms=0),
            opener=opener,
            sleep_fn=sleeps.append,
        )
        payload = f2a.validate_and_build_payload(model="gemini-3.1-flash-image", prompt="Test")
        job = client.submit_job(payload, idempotency_key="test-idem-001")
        self.assertEqual(state["submit_calls"], 2)
        self.assertEqual(job["id"], "job_001")
        done = client.poll_job("job_001")
        self.assertEqual(done["status"], "succeeded")
        canceled = client.cancel_job("job_001")
        self.assertIn("upstream_caveat", canceled)

    def test_credit_budget_exceeded_never_retries(self) -> None:
        calls = {"n": 0}

        def opener(req, timeout):
            calls["n"] += 1
            raise make_http_error(429, {"error": {"code": "credit_budget_exceeded", "message": "Monthly budget exhausted"}}, headers={"Retry-After": "86400"})

        client = f2a.Flow2APIClient(
            f2a.Flow2APIConfig(base_url="http://localhost:8000", api_key="sk-test-valid-key", pacing_ms=0),
            opener=opener,
            sleep_fn=lambda _: None,
        )
        payload = f2a.validate_and_build_payload(model="gemini-3.1-flash-image", prompt="Test")
        with self.assertRaises(f2a.Flow2APIError) as ctx:
            client.submit_job(payload, idempotency_key="budget-test-1")
        self.assertEqual(ctx.exception.code, "credit_budget_exceeded")
        self.assertFalse(ctx.exception.retryable)
        self.assertEqual(calls["n"], 1)


class TestMakeJobsAndStudioBoardIntegration(unittest.TestCase):
    def test_make_jobs_3_tier_resolves_cast_and_location_refs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            series = Path(td) / "demo-series"
            (series / "02_cast" / "refs").mkdir(parents=True)
            (series / "02_cast" / "locations").mkdir(parents=True)
            (series / "02_cast" / "refs" / "hero.png").write_bytes(b"\x89PNG\r\n\x1a\nabc")
            (series / "02_cast" / "locations" / "plaza.png").write_bytes(b"\x89PNG\r\n\x1a\ndef")

            ep = series / "03_episodes" / "ep_001"
            (ep / "script").mkdir(parents=True)
            (ep / "media" / "img").mkdir(parents=True)
            (ep / ".build" / "out").mkdir(parents=True)
            (ep / "script" / "prompts.json").write_text(json.dumps({
                "aspect": "9:16",
                "style": "Dark fantasy ink. ",
                "shots": [
                    {"name": "s01", "scene": "Hero in plaza", "refs": ["refs/hero.png", "locations/plaza.png"]},
                    {"name": "s02", "model": "omni-1.2-flash", "mode": "i2v", "duration": 5, "scene": "Slow push in", "refs": ["refs/hero.png"]},
                ],
            }), encoding="utf-8")

            E = layout.resolve_episode(ep)
            jobs = make_jobs.build_jobs(E)
            self.assertEqual(len(jobs), 2)
            self.assertEqual(jobs[0]["kind"], "image")
            self.assertEqual(len(jobs[0]["ref"]), 2)
            self.assertEqual(jobs[1]["kind"], "video")
            self.assertEqual(jobs[1]["duration"], 5)

            # Verify STUDIO_BOARD.html renders cleanly with Flow2API configurator and no secrets
            (ep / "script" / "project.json").write_text(json.dumps({"title": "Demo Ep 1"}), encoding="utf-8")
            (ep / "script" / "lines.json").write_text(json.dumps([{"id": "001", "speaker": "narrator", "text": "Mở màn"}]), encoding="utf-8")
            (ep / "script" / "shots.json").write_text(json.dumps([{"img": "s01", "line": "001"}]), encoding="utf-8")
            old_argv = sys.argv
            try:
                sys.argv = ["studio_board.py", str(ep)]
                studio_board.main()
            finally:
                sys.argv = old_argv
            html_text = (ep / "STUDIO_BOARD.html").read_text(encoding="utf-8")
            self.assertIn("Flow2API Media Studio", html_text)
            self.assertIn("omni-1.2-flash", html_text)
            self.assertNotIn("sk-", html_text)


if __name__ == "__main__":
    unittest.main()
