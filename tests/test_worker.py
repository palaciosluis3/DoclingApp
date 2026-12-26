"""Regresiones del punto de entrada que usa la GUI, sin iniciar una ventana."""
import tempfile
import unittest
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app import App
from converter_core import ConvertedDocument, LocalOptions
from gemini_visual import DEFAULT_MODEL, VisualUnavailable


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.emit = Mock()
        self.host = SimpleNamespace(
            stop_event=Event(), output_dir=self.out, _emit=self.emit,
            extract_pdfplumber_protocol=Mock(return_value=([
                {"path": "image.png", "anchor": "Contenido local", "page_num": 1}
            ], [])),
        )
        self.document = ConvertedDocument("Contenido local\n", pages={1})
        self.local = LocalOptions(accelerator="cpu")

    def run_worker(self, files, requested, visual):
        pdf = Mock()
        pdf.pages = [Mock()]
        with patch("app.build_converter"), patch("app.convert_pdf_blocks", return_value=self.document), \
             patch("pdfplumber.open") as open_pdf, patch("app.GeminiVisual", side_effect=visual) as factory:
            open_pdf.return_value.__enter__.return_value = pdf
            App._process_files(self.host, files, self.local, requested, "fake", DEFAULT_MODEL, 10)
            return factory

    def test_daily_quota_preserves_local_and_stops_repeated_calls(self):
        visual = Mock()
        visual.requests = 1
        visual.analyze.side_effect = VisualUnavailable("Cuota diaria agotada")
        self.run_worker(["a.pdf", "b.pdf"], True, [visual])
        self.assertEqual(visual.analyze.call_count, 1)
        self.assertEqual(visual.close.call_count, 1)
        for name in ("a.partial.md", "b.partial.md"):
            md = (self.out / name).read_text(encoding="utf-8")
            self.assertIn("Contenido local", md)
            self.assertIn("ADVERTENCIA DE ANÁLISIS VISUAL", md)
            self.assertIn("Cuota diaria agotada", md)

    def test_api_disabled_never_constructs_remote_client(self):
        factory = self.run_worker(["a.pdf"], False, AssertionError("no API"))
        factory.assert_not_called()
        self.assertEqual((self.out / "a.md").read_text(), "Contenido local\n")

    def test_visual_extraction_failure_preserves_local_markdown(self):
        visual = Mock()
        visual.requests = 0
        self.host.extract_pdfplumber_protocol.side_effect = OSError("fixture")
        self.run_worker(["a.pdf"], True, [visual])
        self.assertIn("Contenido local", (self.out / "a.partial.md").read_text())
        visual.analyze.assert_not_called()

    def test_real_pdfplumber_bitmap_crop(self):
        # Pillow crea un PDF sintético de una página, sin recursos externos.
        from PIL import Image
        pdf_path = self.out / "bitmap.pdf"
        Image.new("RGB", (180, 120), color="white").save(pdf_path, "PDF")
        target = self.out / "crops"
        target.mkdir()
        entries, errors = App.extract_pdfplumber_protocol(self.host, pdf_path, target, {1})
        self.assertFalse(errors, errors)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["page_num"], 1)
        with Image.open(entries[0]["path"]) as image:
            self.assertEqual(image.format, "PNG")


if __name__ == "__main__":
    unittest.main()
