"""PDF & Document processing engine powered by PyMuPDF (fitz), pypdf, pdf2docx, Pillow, and Tesseract OCR."""

import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pymupdf as fitz  # PyMuPDF
import humanize
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

from src.core.file_safety import validate_input_file


def parse_page_ranges(spec: str, max_pages: int) -> List[int]:
    """Parse 1-based page specification like '1,3,5-8' into sorted unique 0-based indices."""
    spec = (spec or "").strip()
    if not spec or spec.lower() == "all":
        return list(range(max_pages))
    pages = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start = max(1, int(a.strip()))
            end = min(max_pages, int(b.strip()))
            for p in range(start, end + 1):
                pages.add(p - 1)
        else:
            p = int(part)
            if 1 <= p <= max_pages:
                pages.add(p - 1)
    if not pages:
        raise ValueError(f"No valid pages in range '{spec}' (document has {max_pages} pages).")
    return sorted(pages)


def inspect_pdf(path: str) -> Dict:
    p = validate_input_file(path, [".pdf"])
    doc = fitz.open(str(p))
    try:
        meta = doc.metadata or {}
        page_count = doc.page_count
        sample_pages = min(page_count, 5)
        text_chars = sum(len(doc[i].get_text().strip()) for i in range(sample_pages))
        likely_scanned = page_count > 0 and text_chars < 20
        return {
            "path": str(p),
            "name": p.name,
            "size_bytes": p.stat().st_size,
            "pages": page_count,
            "encrypted": doc.is_encrypted,
            "likely_scanned": likely_scanned,
            "metadata": meta,
        }
    finally:
        doc.close()


def merge_pdfs(input_paths: List[str], output_path: str) -> str:
    if len(input_paths) < 2:
        raise ValueError("Select at least 2 PDF files to merge.")
    out_doc = fitz.open()
    try:
        for p in input_paths:
            validate_input_file(p, [".pdf"])
            src = fitz.open(p)
            try:
                out_doc.insert_pdf(src)
            finally:
                src.close()
        out_doc.save(output_path, garbage=3, deflate=True)
    finally:
        out_doc.close()
    return f"Merged {len(input_paths)} PDFs -> {Path(output_path).name}"


def split_pdf(input_path: str, output_dir: str, pages_per_chunk: int = 1) -> str:
    p = validate_input_file(input_path, [".pdf"])
    out_d = Path(output_dir)
    out_d.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(p))
    created = 0
    try:
        for start in range(0, doc.page_count, max(1, pages_per_chunk)):
            end = min(doc.page_count - 1, start + pages_per_chunk - 1)
            chunk = fitz.open()
            chunk.insert_pdf(doc, from_page=start, to_page=end)
            out_file = out_d / f"{p.stem}_p{start + 1}-{end + 1}.pdf"
            chunk.save(str(out_file), deflate=True)
            chunk.close()
            created += 1
    finally:
        doc.close()
    return f"Split into {created} PDF file(s) in {out_d.name}"


def extract_pdf_pages(input_path: str, output_path: str, page_spec: str) -> str:
    p = validate_input_file(input_path, [".pdf"])
    doc = fitz.open(str(p))
    try:
        indices = parse_page_ranges(page_spec, doc.page_count)
        out_doc = fitz.open()
        for idx in indices:
            out_doc.insert_pdf(doc, from_page=idx, to_page=idx)
        out_doc.save(output_path, garbage=3, deflate=True)
        out_doc.close()
    finally:
        doc.close()
    return f"Extracted {len(indices)} page(s) -> {Path(output_path).name}"


def rotate_pdf_pages(input_path: str, output_path: str, degrees: int, page_spec: str = "all") -> str:
    p = validate_input_file(input_path, [".pdf"])
    reader = PdfReader(str(p))
    writer = PdfWriter()
    indices = set(parse_page_ranges(page_spec, len(reader.pages)))
    for i, page in enumerate(reader.pages):
        if i in indices:
            page.rotate(degrees)
        writer.add_page(page)
    with open(output_path, "wb") as f:
        writer.write(f)
    return f"Rotated {len(indices)} page(s) by {degrees}° -> {Path(output_path).name}"


def compress_pdf(input_path: str, output_path: str, level: str = "medium") -> str:
    """Compress PDF by deduplicating objects, deflating streams, and optionally downsampling images."""
    p = validate_input_file(input_path, [".pdf"])
    in_size = p.stat().st_size
    doc = fitz.open(str(p))
    try:
        if level in ("medium", "high"):
            dpi = 110 if level == "high" else 150
            qual = 60 if level == "high" else 78
            # Downsample embedded images when high/medium compression requested
            seen_xrefs = set()
            for page in doc:
                for img_info in page.get_images(full=True):
                    xref = img_info[0]
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    try:
                        base_img = doc.extract_image(xref)
                        w, h = base_img.get("width", 0), base_img.get("height", 0)
                        if w > dpi * 8 or h > dpi * 11 or base_img.get("ext") == "png":
                            pix = fitz.Pixmap(doc, xref)
                            if pix.n - pix.alpha > 3:
                                pix = fitz.Pixmap(fitz.csRGB, pix)
                            pil = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                            max_dim = 1200 if level == "high" else 1800
                            pil.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
                            import io
                            buf = io.BytesIO()
                            pil.save(buf, format="JPEG", quality=qual, optimize=True)
                            page.replace_image(xref, stream=buf.getvalue())
                    except Exception:
                        pass
        doc.save(output_path, garbage=4, deflate=True, clean=True)
    finally:
        doc.close()

    out_size = Path(output_path).stat().st_size
    pct = ((in_size - out_size) / in_size * 100.0) if in_size > 0 else 0.0
    return (
        f"{humanize.naturalsize(in_size, binary=True)} → "
        f"{humanize.naturalsize(out_size, binary=True)} ({pct:+.1f}%)"
    )


def images_to_pdf(image_paths: List[str], output_path: str) -> str:
    if not image_paths:
        raise ValueError("Select at least one image.")
    pil_imgs = []
    try:
        for p in image_paths:
            validate_input_file(p)
            with Image.open(p) as raw:
                im = ImageOps.exif_transpose(raw)
                if im.mode in ("RGBA", "LA", "P"):
                    im = im.convert("RGB")
                else:
                    im = im.copy()
                pil_imgs.append(im)
        first, rest = pil_imgs[0], pil_imgs[1:]
        first.save(output_path, "PDF", resolution=100.0, save_all=True, append_images=rest)
    finally:
        for im in pil_imgs:
            im.close()
    return f"Created PDF ({len(image_paths)} pages) -> {Path(output_path).name}"


def pdf_to_images(input_path: str, output_dir: str, dpi: int = 150) -> str:
    p = validate_input_file(input_path, [".pdf"])
    out_d = Path(output_dir)
    out_d.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(p))
    try:
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            pix.save(str(out_d / f"{p.stem}_page_{i + 1}.png"))
        count = doc.page_count
    finally:
        doc.close()
    return f"Exported {count} PNG page(s) to {out_d.name}"


def extract_text_from_pdf(input_path: str, use_ocr_if_scanned: bool = False) -> Tuple[str, bool]:
    """
    Extract text from PDF. Returns (text, is_scanned_notice).
    If selectable text is empty, sets is_scanned_notice=True and optionally runs offline Tesseract OCR.
    """
    p = validate_input_file(input_path, [".pdf"])
    doc = fitz.open(str(p))
    try:
        chunks = [page.get_text("text").strip() for page in doc]
        joined = "\n\n".join(c for c in chunks if c)
        is_scanned = len(joined) < 20 and doc.page_count > 0

        if is_scanned and use_ocr_if_scanned:
            import pytesseract
            ocr_pages = []
            for idx, page in enumerate(doc):
                pix = page.get_pixmap(dpi=200)
                mode = "RGBA" if pix.alpha else "RGB"
                im = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
                txt = pytesseract.image_to_string(im)
                ocr_pages.append(f"--- Page {idx + 1} (OCR) ---\n{txt.strip()}")
            return "\n\n".join(ocr_pages), True

        return joined, is_scanned
    finally:
        doc.close()


def extract_text_to_file(input_path: str, output_path: str, use_ocr_if_scanned: bool = False) -> str:
    text, is_scanned = extract_text_from_pdf(input_path, use_ocr_if_scanned=use_ocr_if_scanned)
    if is_scanned and not use_ocr_if_scanned:
        text = "[NOTICE: This PDF appears to be a scanned/image-only document and requires OCR to extract text.]\n\n" + text
    Path(output_path).write_text(text, encoding="utf-8")
    return f"Extracted text -> {Path(output_path).name}"


def pdf_to_word(
    input_path: str,
    output_path: str,
    page_spec: str = "all",
    use_ocr_if_scanned: bool = False,
    ctx=None,
) -> str:
    """
    Convert a PDF into a layout-preserving Word (.docx) document using pdf2docx.
    Preserves paragraphs, headings, fonts, colors, tables/borders, columns, and images.
    When selected pages are scanned (image-only) and use_ocr_if_scanned=True, runs
    offline Tesseract OCR first to reconstruct an editable layout-preserved .docx.
    """
    from pdf2docx import Converter

    p = validate_input_file(input_path, [".pdf"])
    out_p = Path(output_path)
    if out_p.suffix.lower() != ".docx":
        out_p = out_p.with_suffix(".docx")
    out_p.parent.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(str(p))
    try:
        if doc.needs_pass or doc.is_encrypted:
            raise ValueError(
                f"'{p.name}' is encrypted/password-protected and cannot be converted to Word."
            )
        indices = parse_page_ranges(page_spec, doc.page_count)
        sample_indices = indices[:5]
        text_chars = sum(len(doc[i].get_text("text").strip()) for i in sample_indices)
        is_scanned = len(indices) > 0 and text_chars < 20
    finally:
        doc.close()

    used_ocr = False
    with tempfile.TemporaryDirectory() as tmpdir:
        source_pdf = str(p)
        target_indices: List[int] = indices
        base_pct = 10.0

        if is_scanned and use_ocr_if_scanned:
            import pytesseract

            used_ocr = True
            ocr_pdf_path = Path(tmpdir) / f"{p.stem}_ocr.pdf"
            src_doc = fitz.open(str(p))
            ocr_doc = fitz.open()
            try:
                total_ocr = max(1, len(indices))
                for step, page_idx in enumerate(indices, start=1):
                    if ctx is not None:
                        ctx.check_cancelled()
                        ctx.report(
                            (step - 1) / total_ocr * 45.0,
                            f"OCR page {step}/{total_ocr}",
                        )
                    page = src_doc[page_idx]
                    if len(page.get_text("text").strip()) >= 20:
                        ocr_doc.insert_pdf(src_doc, from_page=page_idx, to_page=page_idx)
                        continue

                    rect = page.rect
                    pix = page.get_pixmap(dpi=200)
                    mode = "RGBA" if pix.alpha else "RGB"
                    im = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
                    sx = rect.width / max(1, pix.width)
                    sy = rect.height / max(1, pix.height)

                    data = pytesseract.image_to_data(im, output_type=pytesseract.Output.DICT)
                    lines_map: Dict[Tuple[int, int, int], List[Tuple[int, int, int, int, str]]] = {}
                    for idx_w, raw_word in enumerate(data.get("text", [])):
                        word = (raw_word or "").strip()
                        if not word:
                            continue
                        key = (
                            int(data["block_num"][idx_w]),
                            int(data["par_num"][idx_w]),
                            int(data["line_num"][idx_w]),
                        )
                        lines_map.setdefault(key, []).append((
                            int(data["left"][idx_w]),
                            int(data["top"][idx_w]),
                            int(data["width"][idx_w]),
                            int(data["height"][idx_w]),
                            word,
                        ))

                    # Emit axis-aligned text at original page coordinates so pdf2docx
                    # preserves layout without dropping slightly skewed OCR baselines.
                    out_page = ocr_doc.new_page(width=rect.width, height=rect.height)
                    for words in lines_map.values():
                        x = min(w[0] for w in words) * sx
                        top = min(w[1] for w in words) * sy
                        h = max(w[3] for w in words) * sy
                        fontsize = max(6.0, min(72.0, h * 0.85))
                        baseline_y = top + fontsize
                        line_str = " ".join(w[4] for w in words)
                        out_page.insert_text((x, baseline_y), line_str, fontsize=fontsize)
                ocr_doc.save(str(ocr_pdf_path))
            finally:
                ocr_doc.close()
                src_doc.close()

            source_pdf = str(ocr_pdf_path)
            target_indices = list(range(len(indices)))
            base_pct = 50.0

        cv = Converter(source_pdf)
        try:
            settings = cv.default_settings
            settings.update({
                "multi_processing": False,
                "ocr": 0,
                "ignore_page_error": True,
            })
            if ctx is not None:
                ctx.check_cancelled()
                ctx.report(base_pct, "Analyzing PDF layout...")

            cv.load_pages(pages=target_indices).parse_document(**settings)
            active_pages = [pg for pg in cv._pages if not pg.skip_parsing]
            total_pages = max(1, len(active_pages))
            for i, pg in enumerate(active_pages, start=1):
                if ctx is not None:
                    ctx.check_cancelled()
                try:
                    pg.parse(**settings)
                except Exception:
                    if not settings.get("ignore_page_error", True):
                        raise
                if ctx is not None:
                    pct = base_pct + (i / total_pages) * (90.0 - base_pct)
                    ctx.report(pct, f"Converting page {i}/{total_pages}")

            if ctx is not None:
                ctx.check_cancelled()
                ctx.report(92.0, "Saving Word document...")
            cv.make_docx(str(out_p), **settings)
        finally:
            cv.close()

    if ctx is not None:
        ctx.report(100.0, "Done")

    ocr_note = " (with OCR)" if used_ocr else ""
    return f"Converted {len(indices)} page(s) to Word{ocr_note} -> {out_p.name}"
