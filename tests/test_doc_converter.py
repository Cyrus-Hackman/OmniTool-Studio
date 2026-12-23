"""Tests for universal and bulk document conversion (LibreOffice + pure-Python fallbacks)."""

from pathlib import Path

import docx
import pymupdf as fitz
import pytest

from src.tools.pdf import doc_converter


def _make_docx(path: Path, title: str, body: str) -> Path:
    doc = docx.Document()
    doc.add_heading(title, level=1)
    doc.add_paragraph(body)
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Key"
    table.rows[0].cells[1].text = "Value"
    table.rows[1].cells[0].text = "Status"
    table.rows[1].cells[1].text = "OK"
    doc.save(str(path))
    return path


def _make_pdf(path: Path, text: str) -> Path:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=14)
    doc.save(str(path))
    doc.close()
    return path


def test_compatibility_matrix():
    assert doc_converter.is_conversion_supported(".docx", "pdf")
    assert doc_converter.is_conversion_supported(".pptx", "pdf")
    assert doc_converter.is_conversion_supported(".xlsx", "csv")
    assert doc_converter.is_conversion_supported(".pdf", "docx")
    assert doc_converter.is_conversion_supported(".pdf", "odt")
    assert doc_converter.is_conversion_supported(".png", "pdf")
    # Invalid combinations must never be reported as supported
    assert not doc_converter.is_conversion_supported(".pptx", "csv")
    assert not doc_converter.is_conversion_supported(".xlsx", "docx")
    assert not doc_converter.is_conversion_supported(".pdf", "pptx")
    assert "pdf" in doc_converter.compatible_targets_for(".md")


def test_pure_python_single_conversions(tmp_path: Path, monkeypatch):
    # Force pure-Python fallbacks even when LibreOffice is installed
    monkeypatch.setattr(doc_converter, "find_libreoffice", lambda: None)

    src_docx = _make_docx(tmp_path / "memo.docx", "Quarterly Memo", "Hello pure Python.")
    out_pdf = tmp_path / "memo.pdf"
    doc_converter.convert_document(str(src_docx), str(out_pdf), "pdf")
    assert out_pdf.exists() and out_pdf.stat().st_size > 0
    with fitz.open(str(out_pdf)) as pdf:
        assert "Quarterly Memo" in pdf[0].get_text()

    out_txt = tmp_path / "memo.txt"
    doc_converter.convert_document(str(src_docx), str(out_txt), "txt")
    assert "Hello pure Python." in out_txt.read_text(encoding="utf-8")

    out_html = tmp_path / "memo.html"
    doc_converter.convert_document(str(src_docx), str(out_html), "html")
    assert "<strong>" in out_html.read_text(encoding="utf-8") or "Quarterly Memo" in out_html.read_text(encoding="utf-8")

    src_md = tmp_path / "notes.md"
    src_md.write_text("# Heading\n\n- Item **one**\n- Item *two*\n", encoding="utf-8")
    md_pdf = tmp_path / "notes.pdf"
    md_docx = tmp_path / "notes.docx"
    md_html = tmp_path / "notes.html"
    doc_converter.convert_document(str(src_md), str(md_pdf), "pdf")
    doc_converter.convert_document(str(src_md), str(md_docx), "docx")
    doc_converter.convert_document(str(src_md), str(md_html), "html")
    assert md_pdf.exists() and md_pdf.stat().st_size > 0
    assert md_docx.exists() and "Heading" in "\n".join(p.text for p in docx.Document(str(md_docx)).paragraphs)
    assert "<li>" in md_html.read_text(encoding="utf-8")

    src_html = tmp_path / "page.html"
    src_html.write_text("<html><body><h1>Title</h1><p>Body text</p><script>ignore()</script></body></html>", encoding="utf-8")
    html_txt = tmp_path / "page.txt"
    html_pdf = tmp_path / "page.pdf"
    doc_converter.convert_document(str(src_html), str(html_txt), "txt")
    doc_converter.convert_document(str(src_html), str(html_pdf), "pdf")
    extracted = html_txt.read_text(encoding="utf-8")
    assert "Title" in extracted and "Body text" in extracted and "ignore()" not in extracted
    assert html_pdf.exists() and html_pdf.stat().st_size > 0

    src_csv = tmp_path / "data.csv"
    src_csv.write_text("Name,Score\nAlice,95\nBob,88\n", encoding="utf-8")
    csv_html = tmp_path / "data.html"
    csv_pdf = tmp_path / "data.pdf"
    doc_converter.convert_document(str(src_csv), str(csv_html), "html")
    doc_converter.convert_document(str(src_csv), str(csv_pdf), "pdf")
    assert "<table>" in csv_html.read_text(encoding="utf-8")
    assert csv_pdf.exists() and csv_pdf.stat().st_size > 0

    # Unsupported without LibreOffice gives clear error
    fake_pptx = tmp_path / "slides.pptx"
    fake_pptx.write_bytes(b"not a real pptx")
    with pytest.raises(RuntimeError, match="LibreOffice"):
        doc_converter.convert_document(str(fake_pptx), str(tmp_path / "slides.pdf"), "pdf")


def test_bulk_convert_10_docs_and_error_isolation(tmp_path: Path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    paths = [
        str(_make_docx(in_dir / f"report_{i:02d}.docx", f"Report {i}", f"Content block {i}"))
        for i in range(1, 11)
    ]
    # Add one missing path to confirm error isolation doesn't abort the batch
    paths.append(str(in_dir / "missing_doc.docx"))

    res = doc_converter.bulk_convert_documents(paths, str(out_dir), "pdf")
    assert res.total == 11
    assert res.succeeded == 10
    assert len(res.outputs) == 10
    assert len(res.failures) == 1
    for out_p in res.outputs:
        assert Path(out_p).exists() and Path(out_p).stat().st_size > 0
    assert "10/11" in res.summary("pdf")


def test_bulk_convert_mixed_and_collision_safety(tmp_path: Path):
    in_a = tmp_path / "a"
    in_b = tmp_path / "b"
    out_dir = tmp_path / "out"
    in_a.mkdir()
    in_b.mkdir()

    d1 = _make_docx(in_a / "same.docx", "From A", "Alpha")
    d2 = _make_docx(in_b / "same.docx", "From B", "Beta")
    md = tmp_path / "readme.md"
    md.write_text("# Mixed Batch\n\nParagraph text.", encoding="utf-8")
    txt = tmp_path / "plain.txt"
    txt.write_text("Plain text entry", encoding="utf-8")

    res = doc_converter.bulk_convert_documents(
        [str(d1), str(d2), str(md), str(txt)], str(out_dir), "pdf"
    )
    assert res.succeeded == 4
    assert not res.failures
    # Both same-stem DOCX files must be preserved with distinct output names
    assert len(set(res.outputs)) == 4
    for out_p in res.outputs:
        assert Path(out_p).exists() and Path(out_p).stat().st_size > 0


@pytest.mark.skipif(
    not doc_converter.find_libreoffice(),
    reason="LibreOffice (soffice) not installed in PATH",
)
def test_libreoffice_formats_and_pdf_to_odt(tmp_path: Path):
    src_docx = _make_docx(tmp_path / "office.docx", "LibreOffice Test", "Testing ODT/RTF/TXT/HTML.")
    for fmt in ("odt", "rtf", "txt", "html"):
        out_p = tmp_path / f"office.{fmt}"
        doc_converter.convert_document(str(src_docx), str(out_p), fmt)
        assert out_p.exists() and out_p.stat().st_size > 0

    src_pdf = _make_pdf(tmp_path / "source.pdf", "PDF to ODT Check")
    out_odt = tmp_path / "source.odt"
    doc_converter.convert_document(str(src_pdf), str(out_odt), "odt")
    assert out_odt.exists() and out_odt.stat().st_size > 0


def test_bulk_doc_converter_widget_ui(qtbot, tmp_path: Path):
    from src.tools.pdf.doc_converter_widget import BulkDocConverterWidget

    w = BulkDocConverterWidget()
    qtbot.addWidget(w)

    d = _make_docx(tmp_path / "a.docx", "A", "Alpha")
    p = _make_pdf(tmp_path / "b.pdf", "Beta")
    w.add_files([str(d), str(p)])
    assert len(w._files) == 2
    assert "2 file(s)" in w._count_lbl.text()

    # Dynamic targets must include PDF and DOCX, never unsupported like PPTX for PDF+DOCX mix
    codes = [w._target_cb.itemData(i) for i in range(w._target_cb.count())]
    assert "pdf" in codes
    assert "docx" in codes
    assert "pptx" not in codes
    assert "xlsx" not in codes
