import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from gemini_visual import (
    DEFAULT_MODEL, GeminiVisual, VisualCancelled, VisualImageError,
    VisualUnavailable, validate_rpm,
)


class ApiError(Exception):
    def __init__(self, code, details=None):
        self.code = code
        self.details = details
        self.message = ""


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.cancelled = False
    def __call__(self):
        return self.now
    def is_set(self):
        return self.cancelled
    def wait(self, seconds):
        self.now += seconds
        return self.cancelled


def response(text="Gráfico: 100", finish="STOP"):
    return SimpleNamespace(text=text, candidates=[SimpleNamespace(finish_reason=finish)])


class GeminiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "image.png"
        self.path.write_bytes(b"fake image bytes")
        self.client = Mock()
        self.clock = FakeTime()
        self.visual = GeminiVisual("", DEFAULT_MODEL, 10, client=self.client, clock=self.clock)
        self.request = self.client.models.generate_content
        self.log = Mock()

    def analyze(self):
        return self.visual.analyze(self.path, self.clock, self.log)

    def test_default_model_and_duplicate_cache(self):
        self.request.return_value = response()
        self.assertEqual(self.analyze(), "Gráfico: 100")
        self.assertEqual(self.analyze(), "Gráfico: 100")
        self.assertEqual(self.request.call_count, 1)
        self.assertEqual(self.request.call_args.kwargs["model"], "gemini-3.5-flash-lite")
        self.assertEqual(self.visual.requests, 1)

    def test_transient_429_respects_retry_delay_and_rate(self):
        self.request.side_effect = [
            ApiError(429, {"details": [{"retryDelay": "12s"}]}),
            response(),
        ]
        self.assertEqual(self.analyze(), "Gráfico: 100")
        self.assertEqual(self.request.call_count, 2)
        self.assertGreaterEqual(self.clock.now, 12)

    def test_daily_429_fails_without_retry(self):
        self.request.side_effect = ApiError(429, {"quotaId": "GenerateRequestsPerDayPerProject"})
        with self.assertRaisesRegex(VisualUnavailable, "Cuota diaria"):
            self.analyze()
        self.assertEqual(self.request.call_count, 1)

    def test_persistent_429_bounded(self):
        self.request.side_effect = ApiError(429, {"details": []})
        with self.assertRaisesRegex(VisualUnavailable, "429"):
            self.analyze()
        self.assertEqual(self.request.call_count, 3)

    def test_long_retry_after_does_not_retry_early(self):
        self.request.side_effect = ApiError(429, {"retryDelay": "120s"})
        with self.assertRaises(VisualUnavailable):
            self.analyze()
        self.assertEqual(self.request.call_count, 1)
        self.assertEqual(self.clock.now, 0)

    def test_unavailable_model_no_fallback(self):
        self.request.side_effect = ApiError(404)
        with self.assertRaisesRegex(VisualUnavailable, "Modelo no disponible"):
            self.analyze()
        self.assertEqual(self.request.call_count, 1)
        self.assertEqual(self.request.call_args.kwargs["model"], DEFAULT_MODEL)

    def test_blocked_response_never_cached(self):
        self.request.side_effect = [response(finish="MAX_TOKENS"), response()]
        with self.assertRaises(VisualImageError):
            self.analyze()
        self.assertEqual(self.analyze(), "Gráfico: 100")
        self.assertEqual(self.request.call_count, 2)

    def test_cancel_before_request(self):
        self.clock.cancelled = True
        with self.assertRaises(VisualCancelled):
            self.analyze()
        self.request.assert_not_called()

    def test_pace_distinct_images(self):
        self.request.return_value = response()
        self.analyze()
        self.path.write_bytes(b"another fake image")
        self.analyze()
        self.assertGreaterEqual(self.clock.now, 6)

    def test_rate_validation(self):
        for invalid in ("0", "61", "abc"):
            with self.assertRaises(ValueError):
                validate_rpm(invalid)


if __name__ == "__main__":
    unittest.main()
