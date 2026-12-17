"""Focused coverage for custom PDF page range splitting."""

from pathlib import Path

import pymupdf as fitz
import pytest

from src.tools.pdf import engine as pdf_engine


def test_parse_custom_page_ranges():
    assert pdf_engine.parse_custom_page_ranges("1-5, 6-10, 11-14, 15-20", 20) == [
        (1, 5), (6, 10), (11, 14), (15, 20),
    ]


@pytest.mark.parametrize("spec", [
    "", "   ", "1-2, ,4-5", "one-3", "0-2", "4-2", "1-21", "1-3, 3-5", "1-2, 2-2", "1",
])
def test_parse_custom_page_ranges_rejects_invalid_input(spec):
    with pytest.raises(ValueError):
        pdf_engine.parse_custom_page_ranges(spec, 20)


def test_custom_split_filename():
    assert pdf_engine.custom_split_filename("quarterly.report.pdf", 6, 10) == "quarterly.report-pages-6-10.pdf"


def test_split_pdf_ranges_preserves_pages_metadata_and_adds_collision_suffix(tmp_path: Path):
    source = tmp_path / "document.pdf"
    doc = fitz.open()
    for i in range(20):
        page = doc.new_page(width=420 + i, height=600 + i)
        page.insert_text((72, 72), f"Source page {i + 1}")
        if i == 0:
            page.insert_link({
                "kind": fitz.LINK_URI,
                "from": fitz.Rect(70, 60, 180, 80),
                "uri": "https://example.com/",
            })
    doc.set_metadata({"title": "Custom split fixture", "author": "OmniTool test"})
    doc.save(str(source))
    doc.close()

    ranges = pdf_engine.parse_custom_page_ranges("1-5, 6-10, 11-14, 15-20", 20)
    progress = []
    outputs = pdf_engine.split_pdf_ranges(
        str(source), str(tmp_path / "out"), ranges, progress=progress.append,
    )

    assert [Path(p).name for p in outputs] == [
        "document-pages-1-5.pdf", "document-pages-6-10.pdf",
        "document-pages-11-14.pdf", "document-pages-15-20.pdf",
    ]
    assert progress == [25.0, 50.0, 75.0, 100.0]
    first = fitz.open(outputs[0])
    assert first.page_count == 5
    assert "Source page 1" in first[0].get_text()
    assert first[0].rect.width == 420 and first[0].rect.height == 600
    assert first[0].get_links()[0]["uri"] == "https://example.com/"
    assert first.metadata["title"] == "Custom split fixture"
    first.close()

    repeated = pdf_engine.split_pdf_ranges(str(source), str(tmp_path / "out"), [(1, 5)])
    assert Path(repeated[0]).name == "document-pages-1-5 (2).pdf"

    overwrite = pdf_engine.split_pdf_ranges(
        str(source), str(tmp_path / "out"), [(1, 5)], overwrite=True,
    )
    assert Path(overwrite[0]).name == "document-pages-1-5.pdf"


def test_split_pdf_ranges_rejects_password_protected_pdf(tmp_path: Path):
    source = tmp_path / "locked.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(str(source), encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret")
    doc.close()

    with pytest.raises(ValueError, match="password-protected"):
        pdf_engine.split_pdf_ranges(str(source), str(tmp_path / "out"), [(1, 1)])
