import json
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from doc2video.core import compile_presentation, transform, validate
from doc2video.render import render_html, render_video


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "demo.md"
        self.source.write_text("# Example\nHello world. This is a test.\n", encoding="utf-8")
        self.pir = compile_presentation(self.source)

    def tearDown(self):
        self.tmp.cleanup()

    def test_source_coverage(self):
        validate(self.pir)
        broken = deepcopy(self.pir)
        broken["segments"][1]["source_text"] = "Invented."
        with self.assertRaises(ValueError):
            validate(broken)

    def test_long_paragraph_preserved(self):
        self.source.write_text(" ".join(str(i) for i in range(120)), encoding="utf-8")
        pir = compile_presentation(self.source, max_words=30)
        validate(pir)
        self.assertEqual(len(pir["segments"]), 4)

    def test_transform_preserves_source(self):
        patched = transform(self.pir, {"segments": {"s0002": {"narration": "New script."}}})
        self.assertEqual(self.pir["source"], patched["source"])
        self.assertEqual(patched["segments"][1]["narration"], "New script.")
        self.assertIsNone(patched["segments"][1]["timing"]["duration_estimate_seconds"])
        self.assertEqual(self.pir["segments"][1]["narration"], "Hello world. This is a test.")
        validate(patched)

    def test_language_requires_full_translation(self):
        with self.assertRaises(ValueError):
            transform(self.pir, {"target": {"language": "ja"}})
        result = transform(self.pir, {"target": {"language": "ja"}, "segments": {
            s["id"]: {"narration": "こんにちは", "title": "例", "body": "こんにちは"}
            for s in self.pir["segments"]}})
        self.assertEqual(result["target"]["language"], "ja")
        validate(result)

    def test_html_escape(self):
        patched = transform(self.pir, {"segments": {"s0001": {"body": "<script>alert(1)</script>"}}})
        out = self.root / "out.html"
        render_html(patched, out)
        self.assertIn("&lt;script&gt;", out.read_text())
        self.assertNotIn("<script>", out.read_text())

    def test_html_source(self):
        path = self.root / "blog.html"
        path.write_text("<nav>menu</nav><article><h1>Blog</h1><p>Actual story.</p></article><script>bad</script>")
        pir = compile_presentation(path)
        self.assertEqual([b["text"] for b in pir["source"]["blocks"]], ["Blog", "Actual story."])
        validate(pir)

    def test_docx(self):
        try:
            from docx import Document
        except ImportError:
            self.skipTest("python-docx not installed")
        path = self.root / "test.docx"
        d = Document(); d.add_heading("Topic", 1); d.add_paragraph("Document body."); d.save(path)
        p = compile_presentation(path); validate(p)
        self.assertEqual(p["segments"][1]["narration"], "Document body.")

    def test_pptx(self):
        try:
            from pptx import Presentation
        except ImportError:
            self.skipTest("python-pptx not installed")
        path = self.root / "test.pptx"
        deck = Presentation(); slide = deck.slides.add_slide(deck.slide_layouts[1]); slide.shapes.title.text = "Topic"; slide.placeholders[1].text = "Slide body."; deck.save(path)
        p = compile_presentation(path); validate(p)
        self.assertEqual(p["segments"][1]["narration"], "Slide body.")

    def test_pdf(self):
        try:
            import fitz
        except ImportError:
            self.skipTest("PyMuPDF not installed")
        path = self.root / "test.pdf"
        with fitz.open() as d:
            page = d.new_page(); page.insert_text((72,72), "PDF body."); d.save(path)
        p = compile_presentation(path); validate(p)
        self.assertEqual(p["segments"][0]["narration"], "PDF body.")

    def test_unsupported_avatar_fails(self):
        pir = transform(self.pir, {"target": {"avatar": "wayne"}})
        with self.assertRaises(ValueError):
            render_video(pir, self.root / "output.mp4")

    def test_unsupported_voice_fails(self):
        pir = transform(self.pir, {"target": {"voice": "wayne"}})
        with self.assertRaises(ValueError):
            render_video(pir, self.root / "output.mp4")


if __name__ == "__main__":
    unittest.main()
