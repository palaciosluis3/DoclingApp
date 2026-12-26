import tempfile
import unittest
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

from converter_core import (
    apply_anchored_insertion,
    convert_docx,
    convert_pdf_blocks,
    page_range_label,
    write_unique_markdown,
)


def conversion(pages, markdown="contenido", status="success", errors=None):
    return SimpleNamespace(
        pages=[SimpleNamespace(page_no=p) for p in pages],
        status=SimpleNamespace(value=status),
        errors=errors or [],
        document=SimpleNamespace(export_to_markdown=lambda: markdown),
    )


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.stop = Event()
        self.log = Mock()
        self.progress = Mock()
        self.converter = Mock()

    def run_pdf(self, count):
        return convert_pdf_blocks(
            self.converter, Path("sample.pdf"), count, self.stop, self.log, self.progress
        )

    def test_block_boundary_and_page_guard(self):
        self.converter.convert.side_effect = [
            conversion(range(1, 11), "Bloque A"),
            conversion([11, 12], "Bloque B"),
        ]
        r = self.run_pdf(12)
        self.assertFalse(r.incomplete)
        self.assertEqual(r.pages, set(range(1, 13)))
        self.assertEqual(r.markdown.strip(), "Bloque A\n\nBloque B")
        self.assertEqual(
            [c.kwargs["page_range"] for c in self.converter.convert.call_args_list],
            [(1, 10), (11, 12)],
        )
        self.assertIs(self.converter.convert.call_args.kwargs["raises_on_error"], False)

    def test_real_progress_uses_completed_count_not_absolute_page(self):
        def convert(_, **kwargs):
            kwargs["progress_callback"](SimpleNamespace(
                kind="page_completed", page_no=7, completed_pages=1, success=True
            ))
            return conversion(range(1, 11))
        self.converter.convert.side_effect = convert
        self.run_pdf(10)
        self.assertIn(unittest.mock.call(0.1), self.progress.call_args_list)

    def test_missing_pages_mark_partial_even_if_status_success(self):
        self.converter.convert.return_value = conversion([1, 3])
        r = self.run_pdf(4)
        self.assertTrue(r.incomplete)
        self.assertEqual(r.pages, {1, 3})
        self.assertIn("páginas 2, 4 faltantes", r.markdown)

    def test_partial_status_no_missing_pages(self):
        self.converter.convert.return_value = conversion([1], status="partial_success")
        self.assertTrue(self.run_pdf(1).incomplete)

    def test_empty_markdown_is_not_success(self):
        self.converter.convert.return_value = conversion([1], markdown="")
        r = self.run_pdf(1)
        self.assertTrue(r.incomplete)
        self.assertIn("sin contenido", r.markdown)

    def test_error_does_not_drop_remaining_blocks(self):
        self.converter.convert.side_effect = [RuntimeError("fixture"), conversion([11], "última")]
        r = self.run_pdf(11)
        self.assertTrue(r.incomplete)
        self.assertIn("páginas 1 a 10 faltantes", r.markdown)
        self.assertIn("última", r.markdown)

    def test_initialization_failure_does_not_repeat_model_loading(self):
        def convert(*args, **kwargs):
            kwargs["progress_callback"](SimpleNamespace(kind="phase_started", phase="initialize"))
            raise RuntimeError("simulated unavailable model")
        self.converter.convert.side_effect = convert
        r = self.run_pdf(12)
        self.assertTrue(r.incomplete)
        self.assertIn("páginas 11 a 12 sin procesar", r.markdown)
        self.assertEqual(self.converter.convert.call_count, 1)

    def test_cancel_after_block_keeps_completed_pages(self):
        def convert(*args, **kwargs):
            self.stop.set()
            return conversion(range(1, 11))
        self.converter.convert.side_effect = convert
        r = self.run_pdf(12)
        self.assertTrue(r.cancelled)
        self.assertTrue(r.incomplete)
        self.assertIn("páginas 11 a 12 sin procesar", r.markdown)
        self.assertEqual(self.converter.convert.call_count, 1)

    def test_docx_checks_status(self):
        self.converter.convert.return_value = conversion([], "Word", status="failure")
        r = convert_docx(self.converter, Path("word.docx"), self.stop, self.log)
        self.assertTrue(r.incomplete)
        self.assertIn("ADVERTENCIA", r.markdown)

    def test_page_range_label(self):
        self.assertEqual(page_range_label([5, 2, 3, 5, 8]), "2 a 3, 5, 8")
        self.assertEqual(page_range_label([]), "")

    def test_safe_output_and_partial_suffix(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            p1 = write_unique_markdown(directory, Path("x.pdf"), "original")
            p2 = write_unique_markdown(directory, Path("x.docx"), "nuevo")
            p3 = write_unique_markdown(directory, Path("x.pdf"), "advertencia", incomplete=True)
            self.assertEqual(p1.name, "x.md")
            self.assertEqual(p2.name, "x_2.md")
            self.assertEqual(p3.name, "x.partial.md")
            self.assertEqual(p1.read_text(encoding="utf-8"), "original")
            self.assertFalse(list(directory.glob("*.tmp")))

    def test_ambiguous_anchor_is_not_inserted_in_wrong_place(self):
        md = "Misma línea en índice\n\nTexto\nMisma línea en índice"
        result = apply_anchored_insertion(md, [
            {"anchor": "Misma línea en índice", "description": "Figura", "page_num": 9}
        ])
        self.assertTrue(result.startswith(md))
        self.assertIn("NO ANCLADOS", result)
        self.assertIn("Pág. 9", result)

    def test_unique_anchor_and_multiline_caption(self):
        md = "Primera línea\nSegunda línea\nOtro párrafo"
        result = apply_anchored_insertion(md, [
            {"anchor": "Primera línea\nSegunda línea", "description": "Uno\nDos", "page_num": 1}
        ])
        self.assertLess(result.index("FIGURA"), result.index("Otro párrafo"))
        self.assertIn("> Dos", result)
        self.assertNotIn("NO ANCLADOS", result)


if __name__ == "__main__":
    unittest.main()
