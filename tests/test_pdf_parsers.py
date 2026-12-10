"""Tests for paper_to_skill.parsers.pdf.

Regression coverage for the Windows encoding bug: ``subprocess.run(...,
text=True)`` decodes child output with the locale codec (cp936/GBK on Chinese
Windows), so a UTF-8 ``pdftotext``/``pdfinfo`` output raised UnicodeDecodeError
in the reader thread and the backend was silently treated as unavailable.
"""
from types import SimpleNamespace

from paper_to_skill.parsers import pdf as pdf_parser


def test_pdftotext_decodes_utf8(monkeypatch):
    calls = {}

    def fake_run(cmd, **kwargs):
        calls.update(kwargs)
        if kwargs.get("encoding") != "utf-8":
            raise UnicodeDecodeError("gbk", b"\x97", 0, 1, "illegal multibyte sequence")
        return SimpleNamespace(returncode=0, stdout="line1 — line2")

    monkeypatch.setattr(pdf_parser.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(pdf_parser.subprocess, "run", fake_run)

    assert pdf_parser.extract_with_pdftotext("paper.pdf") == "line1 — line2"
    assert calls["encoding"] == "utf-8"
    assert calls["errors"] == "replace"
    assert calls["text"] is True


def test_pdftotext_unavailable_returns_none(monkeypatch):
    monkeypatch.setattr(pdf_parser.shutil, "which", lambda name: None)
    assert pdf_parser.extract_with_pdftotext("paper.pdf") is None


def test_pdftotext_failure_returns_none(monkeypatch):
    monkeypatch.setattr(pdf_parser.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(
        pdf_parser.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=""),
    )
    assert pdf_parser.extract_with_pdftotext("paper.pdf") is None


def test_pdftotext_undecodable_output_warns(monkeypatch, capsys):
    monkeypatch.setattr(pdf_parser.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(
        pdf_parser.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=None),
    )
    assert pdf_parser.extract_with_pdftotext("paper.pdf") is None
    assert "no decodable output" in capsys.readouterr().err


def test_pdfinfo_decodes_utf8_and_reads_pages(monkeypatch):
    calls = {}

    def fake_run(cmd, **kwargs):
        calls.update(kwargs)
        return SimpleNamespace(returncode=0, stdout="Title: X\nPages: 7\n")

    monkeypatch.setattr(pdf_parser.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(pdf_parser.subprocess, "run", fake_run)

    assert pdf_parser.count_pages("paper.pdf") == 7
    assert calls["encoding"] == "utf-8"
    assert calls["errors"] == "replace"


def test_pdftotext_prefers_reading_order_for_cjk(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if "-layout" in cmd:
            return SimpleNamespace(returncode=0, stdout="中文内容" * 200)
        return SimpleNamespace(returncode=0, stdout="reading-order 中文内容" * 100)

    monkeypatch.setattr(pdf_parser.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(pdf_parser.subprocess, "run", fake_run)

    result = pdf_parser.extract_with_pdftotext("paper.pdf")
    assert result.startswith("reading-order")
    assert len(calls) >= 2
