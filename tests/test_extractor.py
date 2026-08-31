"""Tests for paper_to_skill.extractor module."""
import tempfile
from pathlib import Path
from unittest import mock

import pytest

from paper_to_skill.exceptions import ExtractionError
from paper_to_skill.extractor import extract_single_file


class TestExtractSingleFileErrors:
    def test_file_not_found(self):
        with pytest.raises(ExtractionError, match="File not found"):
            extract_single_file(
                Path("/nonexistent/path/paper.pdf"), "text", "no"
            )

    def test_unsupported_format(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"hello")
            tmp_path = f.name
        try:
            with pytest.raises(ExtractionError, match="Unsupported format"):
                extract_single_file(Path(tmp_path), "text", "no")
        finally:
            Path(tmp_path).unlink()

    def test_corrupt_pdf_no_extractor(self):
        """Corrupt PDF with install_mode=no should raise ExtractionError
        when no extractor can read it."""
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(b"this is not a valid pdf")
            tmp_path = f.name
        try:
            with pytest.raises(ExtractionError):
                extract_single_file(Path(tmp_path), "text", "no")
        finally:
            Path(tmp_path).unlink()


class TestMagicByteSniffing:
    """Verify that files with wrong extensions are sniffed for PDF magic bytes."""

    def test_wrong_extension_with_pdf_header(self):
        """A file named .dat but containing %PDF should be accepted as PDF."""
        with tempfile.NamedTemporaryFile(suffix=".dat", delete=False) as f:
            # Minimal valid PDF header
            f.write(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
                    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
                    b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<<>>>>endobj\n"
                    b"xref\n0 4\n0000000000 65535 f\n0000000009 00000 n\n"
                    b"0000000058 00000 n\n0000000115 00000 n\n"
                    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n206\n%%EOF")
            tmp_path = f.name
        try:
            with mock.patch("paper_to_skill.extractor.prepare_dependencies"):
                try:
                    extract_single_file(Path(tmp_path), "text", "no")
                except ExtractionError as e:
                    # Only acceptable if it's an extraction failure, not a format error
                    assert "Unsupported format" not in str(e)
        finally:
            Path(tmp_path).unlink()

    def test_wrong_extension_without_pdf_header(self):
        """A file named .xyz without PDF header should still be rejected."""
        with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
            f.write(b"this is not a pdf file at all")
            tmp_path = f.name
        try:
            with mock.patch("paper_to_skill.extractor.prepare_dependencies"):
                with pytest.raises(ExtractionError, match="Unsupported format"):
                    extract_single_file(Path(tmp_path), "text", "no")
        finally:
            Path(tmp_path).unlink()


class TestEmptyVsMissingSemantics:
    """A successful extraction of a text-less PDF must NOT cascade into the
    next backend, and must NOT be reported as 'no extractor installed'."""

    def _pdf(self, tmp_path):
        p = Path(tmp_path) / "paper.pdf"
        p.write_bytes(b"%PDF-1.4\n...not really parsed, extractors are mocked...")
        return p

    def test_empty_result_from_first_backend_succeeds(self, tmp_path):
        pdf = self._pdf(tmp_path)
        with mock.patch("paper_to_skill.extractor.prepare_dependencies"), \
             mock.patch("paper_to_skill.extractor.extract_with_pdftotext", return_value=""), \
             mock.patch("paper_to_skill.extractor.extract_with_pypdf") as pypdf, \
             mock.patch("paper_to_skill.extractor.count_pages", return_value=1):
            res = extract_single_file(pdf, "text", "no")
        assert res["extraction_method"] == "pdftotext"
        assert res["text"] == ""
        pypdf.assert_not_called()  # no cascade past a successful empty extraction

    def test_all_backends_missing_still_raises(self, tmp_path):
        pdf = self._pdf(tmp_path)
        with mock.patch("paper_to_skill.extractor.prepare_dependencies"), \
             mock.patch("paper_to_skill.extractor.extract_with_pdftotext", return_value=None), \
             mock.patch("paper_to_skill.extractor.extract_with_pypdf", return_value=None), \
             mock.patch("paper_to_skill.extractor.extract_with_pdfminer", return_value=None):
            with pytest.raises(ExtractionError, match="Install one of"):
                extract_single_file(pdf, "text", "no")

    def test_second_backend_used_when_first_missing(self, tmp_path):
        pdf = self._pdf(tmp_path)
        with mock.patch("paper_to_skill.extractor.prepare_dependencies"), \
             mock.patch("paper_to_skill.extractor.extract_with_pdftotext", return_value=None), \
             mock.patch("paper_to_skill.extractor.extract_with_pypdf", return_value="   "), \
             mock.patch("paper_to_skill.extractor.extract_with_pdfminer") as pdfminer, \
             mock.patch("paper_to_skill.extractor.count_pages", return_value=1):
            res = extract_single_file(pdf, "text", "no")
        assert res["extraction_method"] == "pypdf"
        pdfminer.assert_not_called()

    def test_technical_empty_docling_result_does_not_fall_back(self, tmp_path):
        pdf = self._pdf(tmp_path)
        with mock.patch("paper_to_skill.extractor.prepare_dependencies"), \
             mock.patch("paper_to_skill.extractor.extract_with_docling", return_value=""), \
             mock.patch("paper_to_skill.extractor.extract_with_pdftotext") as pdftotext, \
             mock.patch("paper_to_skill.extractor.count_pages", return_value=1):
            res = extract_single_file(pdf, "technical", "no")
        assert res["extraction_method"] == "docling"
        pdftotext.assert_not_called()
