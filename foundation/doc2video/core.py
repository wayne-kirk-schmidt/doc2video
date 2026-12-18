"""Source adapters and a deterministic, extractive presentation compiler."""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path


class ArticleParser(HTMLParser):
    """Minimal HTML reader. Scripts and navigation are deliberately excluded."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ignored = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "nav", "footer", "header", "aside", "noscript"}:
            self.ignored += 1
        if not self.ignored and tag in {"p", "li", "h1", "h2", "h3", "h4", "br"}:
            self.parts.append("\n" + ("## " if tag.startswith("h") else ""))

    def handle_endtag(self, tag):
        if tag in {"script", "style", "nav", "footer", "header", "aside", "noscript"}:
            self.ignored = max(0, self.ignored - 1)
        if not self.ignored and tag in {"p", "li", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def read_source(path: Path) -> list[dict]:
    """Normalize supported files into source blocks with stable locators."""
    suffix = path.suffix.lower()
    blocks = []

    def add(text, locator, heading=False):
        clean = " ".join(text.split())
        if clean:
            blocks.append({"id": f"b{len(blocks)+1:04d}", "locator": locator,
                           "text": clean, "heading": heading})

    if suffix in {".md", ".txt", ".html", ".htm"}:
        text = path.read_text(encoding="utf-8-sig")
        if suffix in {".html", ".htm"}:
            parser = ArticleParser()
            parser.feed(text)
            text = "".join(parser.parts)
        for i, line in enumerate(text.splitlines(), 1):
            if line.strip():
                heading = bool(re.match(r"^\s*#{1,6}\s+", line))
                add(re.sub(r"^\s*(?:#{1,6}\s+|[-*+]\s+)", "", line), f"line:{i}", heading)
    elif suffix == ".docx":
        from docx import Document
        from docx.oxml.ns import qn
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        document = Document(path)
        for i, child in enumerate(document.element.body, 1):
            if child.tag == qn("w:p"):
                p = Paragraph(child, document)
                add(p.text, f"body:{i}", p.style.name.startswith("Heading") or p.style.name == "Title")
            elif child.tag == qn("w:tbl"):
                for j, row in enumerate(Table(child, document).rows, 1):
                    add("; ".join(cell.text for cell in row.cells), f"body:{i}/row:{j}")
    elif suffix == ".pptx":
        from pptx import Presentation
        for i, slide in enumerate(Presentation(path).slides, 1):
            title = slide.shapes.title
            if title is not None:
                add(title.text, f"slide:{i}/title", True)
            for j, shape in enumerate(slide.shapes, 1):
                if title is not None and shape.shape_id == title.shape_id:
                    continue
                if shape.has_text_frame:
                    for k, p in enumerate(shape.text_frame.paragraphs, 1):
                        add(p.text, f"slide:{i}/shape:{j}/paragraph:{k}")
                if shape.has_table:
                    for k, row in enumerate(shape.table.rows, 1):
                        add("; ".join(c.text for c in row.cells), f"slide:{i}/shape:{j}/row:{k}")
            if slide.has_notes_slide:
                add(slide.notes_slide.notes_text_frame.text, f"slide:{i}/notes")
    elif suffix == ".pdf":
        import fitz
        with fitz.open(path) as document:
            for i, page in enumerate(document, 1):
                for j, block in enumerate(page.get_text("blocks", sort=True), 1):
                    if block[6] == 0:
                        add(block[4], f"page:{i}/block:{j}")
    else:
        raise ValueError(f"Unsupported source: {suffix}")
    if not blocks:
        raise ValueError("No text extracted. Scanned files need an OCR adapter.")
    return blocks


def compile_presentation(path: Path, language="en", max_words=55) -> dict:
    """Retain all extracted content; group it into narration-sized segments."""
    if max_words < 10 or max_words > 100:
        raise ValueError("max_words must be between 10 and 100")
    blocks = read_source(path)
    title = next((b["text"] for b in blocks if b["heading"]), path.stem.replace("_", " "))
    segments = []
    for block in blocks:
        words = block["text"].split()
        # Split all text rather than silently truncating long paragraphs.
        for start in range(0, len(words), max_words):
            part = " ".join(words[start:start+max_words])
            if block["heading"]:
                title = block["text"]
            n = len(segments) + 1
            segments.append({"id": f"s{n:04d}", "sources": [block["id"]],
                "source_text": part, "narration": part,
                "slide": {"title": title, "body": "" if block["heading"] and start == 0 and len(words) <= max_words else part},
                "delivery": {"tone": "neutral", "gesture": None},
                "timing": {"duration_estimate_seconds": round(max(2, len(part.split()) / 2.2), 2)}})
    return {"schema_version": "0.1.0", "title": next((b["text"] for b in blocks if b["heading"]), path.stem),
        "source": {"filename": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "blocks": blocks},
        "target": {"language": language, "voice": "baseline", "avatar": None},
        "transforms": [], "segments": segments}


def validate(pir: dict) -> None:
    """Validate IDs, source coverage, source fidelity and basic contract shape."""
    if pir.get("schema_version") != "0.1.0":
        raise ValueError("Unsupported PIR schema version")
    source = pir["source"]
    blocks = source["blocks"]
    block_ids = [b["id"] for b in blocks]
    if not blocks or len(block_ids) != len(set(block_ids)):
        raise ValueError("Source blocks must be nonempty with unique IDs")
    segments = pir["segments"]
    ids = [s["id"] for s in segments]
    if not segments or len(ids) != len(set(ids)):
        raise ValueError("Segments must be nonempty with unique IDs")
    coverage = {i: [] for i in block_ids}
    observed = []
    for seg in segments:
        if len(seg["sources"]) != 1 or seg["sources"][0] not in coverage:
            raise ValueError(f"Invalid source reference: {seg['id']}")
        ref = seg["sources"][0]
        if not observed or observed[-1] != ref:
            observed.append(ref)
        coverage[ref].append(seg["source_text"])
        for value in (seg["narration"], seg["slide"]["title"], seg["slide"]["body"]):
            if not isinstance(value, str):
                raise ValueError("Narration and slide fields must be strings")
        if not seg["narration"].strip():
            raise ValueError("Empty narration")
    if observed != block_ids:
        raise ValueError("Source order changed")
    for block in blocks:
        if " ".join(coverage[block["id"]]) != block["text"]:
            raise ValueError(f"Lost or altered original source: {block['id']}")
    if not isinstance(pir["target"]["language"], str) or not pir["target"]["language"]:
        raise ValueError("Target language must be nonempty")


def transform(pir: dict, patch: dict) -> dict:
    """Apply explicit, reviewed transformations; preserve extracted source."""
    validate(pir)
    result = deepcopy(pir)
    if set(patch) - {"target", "segments", "reason"}:
        raise ValueError("Unknown transformation field")
    target = patch.get("target", {})
    changes = patch.get("segments", {})
    if set(target) - {"language", "voice", "avatar"}:
        raise ValueError("Unknown target field")
    if target.get("language", pir["target"]["language"]) != pir["target"]["language"]:
        if set(changes) != {s["id"] for s in pir["segments"]} or any(
            not {"narration", "title", "body"} <= set(c) for c in changes.values()
        ):
            raise ValueError("Language changes require translated narration and slide text for every segment")
    result["target"].update(target)
    segments = {s["id"]: s for s in result["segments"]}
    for sid, change in changes.items():
        if sid not in segments or set(change) - {"narration", "title", "body"}:
            raise ValueError(f"Invalid segment patch: {sid}")
        seg = segments[sid]
        if "narration" in change:
            seg["narration"] = change["narration"]
            seg["timing"]["duration_estimate_seconds"] = None
        for key in ("title", "body"):
            if key in change:
                seg["slide"][key] = change[key]
    result["transforms"].append(deepcopy(patch))
    validate(result)
    return result


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
