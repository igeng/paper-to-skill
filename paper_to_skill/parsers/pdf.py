from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

# Han, Hiragana, Katakana and Hangul blocks. CJK text in two-column PDFs is
# often unreadable when pdftotext preserves the physical layout, so for CJK
# documents the reading-order output is preferred.
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]")


def _run_pdftotext(pdf_path: str, mode_args: list[str]) -> str | None:
    result = subprocess.run(
        ["pdftotext", *mode_args, pdf_path, "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if result.returncode != 0:
        return None
    if result.stdout is None:
        print("  [warn] pdftotext produced no decodable output", file=sys.stderr)
        return None
    return result.stdout


def _has_significant_cjk(text: str) -> bool:
    if not text:
        return False
    cjk_chars = len(_CJK_RE.findall(text))
    non_space = len(re.sub(r"\s", "", text))
    return cjk_chars >= 50 and cjk_chars / max(1, non_space) >= 0.05


def extract_with_pdftotext(pdf_path: str) -> str | None:
    """Return extracted text on success (possibly "" for text-less PDFs),
    or None when the backend is unavailable / fails.

    Two-column CJK PDFs are read in reading order (no ``-layout``) because
    layout-preserving output interleaves the columns; non-CJK documents keep
    the previous ``-layout`` behavior.
    """
    if not shutil.which("pdftotext"):
        return None
    try:
        pdf_path = os.path.abspath(pdf_path)
        layout_text = _run_pdftotext(pdf_path, ["-layout"])
        if layout_text is None:
            return None
        if _has_significant_cjk(layout_text):
            reading_order = _run_pdftotext(pdf_path, ["-raw"])
            if reading_order is not None:
                print(
                    "  [info] CJK content detected; using reading-order pdftotext output",
                    file=sys.stderr,
                )
                return reading_order
        return layout_text
    except Exception as e:
        print(f"  [warn] extract_with_pdftotext failed: {type(e).__name__}: {e}", file=sys.stderr)
    return None


def extract_with_pypdf(pdf_path: str) -> str | None:
    try:
        import pypdf
        text_parts = []
        with open(pdf_path, "rb") as f:
            reader = pypdf.PdfReader(f)
            for page in reader.pages:
                try:
                    text_parts.append(page.extract_text() or "")
                except Exception:
                    text_parts.append("")
        return "\n".join(text_parts)
    except ImportError:
        return None
    except Exception as e:
        print(f"  [warn] extract_with_pypdf failed: {type(e).__name__}: {e}", file=sys.stderr)
        return None


def extract_with_pdfminer(pdf_path: str) -> str | None:
    try:
        from pdfminer.high_level import extract_text
        return extract_text(pdf_path)
    except ImportError:
        return None
    except Exception as e:
        print(f"  [warn] extract_with_pdfminer failed: {type(e).__name__}: {e}", file=sys.stderr)
        return None


def extract_with_docling(pdf_path: str) -> str | None:
    """Layout-aware extraction using Docling. Best for technical papers with tables, formulas, and figures."""
    try:
        from docling.document_converter import DocumentConverter
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.datamodel.base_models import InputFormat
        from docling.document_converter import PdfFormatOption

        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = False
        pipeline_options.do_table_structure = True

        converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)
            }
        )
        result = converter.convert(pdf_path)
        return result.document.export_to_markdown()
    except ImportError:
        return None
    except Exception as e:
        print(f"  [warn] extract_with_docling failed: {type(e).__name__}: {e}", file=sys.stderr)
        return None


def count_pages(pdf_path: str) -> int:
    if shutil.which("pdfinfo"):
        try:
            pdf_path = os.path.abspath(pdf_path)
            result = subprocess.run(
                ["pdfinfo", pdf_path],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            for line in (result.stdout or "").splitlines():
                if line.startswith("Pages:"):
                    return int(line.split(":")[1].strip())
        except Exception:
            pass
    try:
        import pypdf
        with open(pdf_path, "rb") as f:
            return len(pypdf.PdfReader(f).pages)
    except Exception:
        return 0
