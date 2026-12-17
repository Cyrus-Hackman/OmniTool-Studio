"""PDF & Document processing engine powered by PyMuPDF (fitz), pypdf, pdf2docx, Pillow, and Tesseract OCR."""

import html
import io
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

import pymupdf as fitz  # PyMuPDF
import humanize
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

from src.core.file_safety import validate_input_file
from src.core.platform_utils import get_subprocess_creationflags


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


def parse_custom_page_ranges(spec: str, max_pages: int) -> List[Tuple[int, int]]:
    """Parse comma-separated 1-based inclusive ranges, rejecting overlaps and invalid pages."""
    spec = (spec or "").strip()
    if not spec:
        raise ValueError("Enter one or more page ranges, for example 1-5, 6-10.")
    if max_pages < 1:
        raise ValueError("The source PDF has no pages.")

    ranges: List[Tuple[int, int]] = []
    used_pages = set()
    for raw in spec.split(","):
        part = raw.strip()
        if not part:
            raise ValueError("Page ranges cannot contain blank entries.")
        match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
        if not match:
            raise ValueError(f"Invalid page range '{part}'. Use ranges such as 1-5, 6-10.")
        start, end = map(int, match.groups())
        if start < 1 or end < 1:
            raise ValueError("Page numbers must be positive integers starting at 1.")
        if start > end:
            raise ValueError(f"Range {start}-{end} is reversed.")
        if end > max_pages:
            raise ValueError(f"Page {end} is outside the PDF page count ({max_pages}).")
        pages = set(range(start, end + 1))
        duplicates = sorted(used_pages & pages)
        if duplicates:
            raise ValueError(f"Duplicate page(s) in ranges: {', '.join(map(str, duplicates))}.")
        used_pages.update(pages)
        ranges.append((start, end))
    return ranges


def custom_split_filename(source_name: str, start: int, end: int) -> str:
    """Build a descriptive PDF name from a source filename and inclusive range."""
    return f"{Path(source_name).stem}-pages-{start}-{end}.pdf"


def split_pdf_ranges(
    input_path: str,
    output_dir: str,
    page_ranges: List[Tuple[int, int]],
    overwrite: bool = False,
    progress=None,
) -> List[str]:
    """Export custom 1-based inclusive ranges as separate PDFs, preserving source objects."""
    p = validate_input_file(input_path, [".pdf"])
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(p))
    created: List[str] = []
    try:
        if doc.needs_pass:
            raise ValueError("This PDF is password-protected. Unlock it before splitting.")
        ranges = parse_custom_page_ranges(", ".join(f"{a}-{b}" for a, b in page_ranges), doc.page_count)
        for index, (start, end) in enumerate(ranges):
            out_path = out_dir / custom_split_filename(p.name, start, end)
            if not overwrite:
                base = out_path
                suffix = 2
                while out_path.exists():
                    out_path = base.with_name(f"{base.stem} ({suffix}){base.suffix}")
                    suffix += 1
            chunk = fitz.open()
            try:
                chunk.insert_pdf(doc, from_page=start - 1, to_page=end - 1, links=True, annots=True)
                metadata = doc.metadata or {}
                if metadata:
                    chunk.set_metadata(metadata)
                chunk.save(str(out_path), deflate=True)
            finally:
                chunk.close()
            created.append(str(out_path))
            if progress:
                progress((index + 1) * 100.0 / len(ranges))
    finally:
        doc.close()
    return created


def inspect_pdf(path: str) -> Dict:
    p = validate_input_file(path, [".pdf"])
    doc = fitz.open(str(p))
    try:
        if doc.needs_pass:
            raise ValueError("This PDF is password-protected. Unlock it before inspecting or splitting.")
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


_EMU_PER_PT = 12700
_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def is_libreoffice_available() -> bool:
    """Return True if LibreOffice (soffice/libreoffice) is available in PATH."""
    return bool(shutil.which("soffice") or shutil.which("libreoffice"))


def _clean_xml_text(text: str) -> str:
    return _XML_CTRL_RE.sub("", text or "")


def _normalize_pdf_font(font_name: str) -> str:
    """Strip PDF subset prefixes/style suffixes and map standard PDF fonts to Word equivalents."""
    name = (font_name or "Arial").split("+")[-1].split(",")[0].strip()
    name = re.sub(
        r"[-_]?(BoldItalic|BoldOblique|Bold|Italic|Oblique|Regular|Medium|Light|PSMT|MT|PS)$",
        "",
        name,
        flags=re.IGNORECASE,
    )
    low = name.lower()
    if low.startswith("helvetica") or low == "helv":
        return "Arial"
    if low.startswith("times") or low in ("tiro", "tibo", "tiit"):
        return "Times New Roman"
    if low.startswith("courier") or low.startswith("cour"):
        return "Courier New"
    return name or "Arial"


def _build_ocr_pdf(src_path: Path, indices: List[int], out_pdf: Path, ctx=None) -> None:
    """Reconstruct an axis-aligned searchable PDF for scanned pages using Tesseract OCR."""
    import pytesseract

    src_doc = fitz.open(str(src_path))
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

            out_page = ocr_doc.new_page(width=rect.width, height=rect.height)
            for words in lines_map.values():
                x = min(w[0] for w in words) * sx
                top = min(w[1] for w in words) * sy
                h = max(w[3] for w in words) * sy
                fontsize = max(6.0, min(72.0, h * 0.85))
                baseline_y = top + fontsize
                line_str = " ".join(w[4] for w in words)
                out_page.insert_text((x, baseline_y), line_str, fontsize=fontsize)
        ocr_doc.save(str(out_pdf))
    finally:
        ocr_doc.close()
        src_doc.close()


def _group_block_lines(lines: List[Dict]) -> List[List[Dict]]:
    """
    Split a PyMuPDF text block into coherent visual textboxes so aligned multi-line
    paragraphs stay in one textbox while separate columns/cells remain independent.
    """
    groups: List[List[Dict]] = []
    for line in lines:
        spans = [s for s in line.get("spans", []) if _clean_xml_text(s.get("text", ""))]
        if not spans:
            continue
        lx0, ly0, _lx1, ly1 = line["bbox"]
        max_sz = max(float(s.get("size", 11.0)) for s in spans)
        if not groups:
            groups.append([line])
            continue
        prev = groups[-1][-1]
        px0, _py0, _px1, py1 = prev["bbox"]
        v_gap = ly0 - py1
        if abs(lx0 - px0) <= 6.0 and -max_sz * 0.35 <= v_gap <= max_sz * 0.85:
            groups[-1].append(line)
        else:
            groups.append([line])
    return groups


def _convert_pdf_exact_layout(
    source_pdf: str,
    target_indices: List[int],
    out_p: Path,
    base_pct: float = 10.0,
    ctx=None,
) -> None:
    """
    Convert PDF pages to .docx preserving 1:1 visual layout:
    - Renders each page's non-text layer (vectors, borders, shading, images) as a background image.
    - Places every text group inside a transparent, borderless DrawingML anchored textbox
      at exact (x, y) page coordinates with original font, size, style, and color.
    """
    import docx
    from docx.enum.section import WD_ORIENT, WD_SECTION
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    from docx.shared import Pt

    src = fitz.open(source_pdf)
    wd = docx.Document()
    shape_id = 1
    total_pages = max(1, len(target_indices))

    try:
        for step, page_idx in enumerate(target_indices, start=1):
            if ctx is not None:
                ctx.check_cancelled()
                pct = base_pct + ((step - 1) / total_pages) * (90.0 - base_pct)
                ctx.report(pct, f"Rendering page {step}/{total_pages}")

            page = src[page_idx]
            rect = page.rect
            w_pt, h_pt = float(rect.width), float(rect.height)

            sec = wd.sections[0] if step == 1 else wd.add_section(WD_SECTION.NEW_PAGE)
            sec.orientation = WD_ORIENT.LANDSCAPE if w_pt > h_pt else WD_ORIENT.PORTRAIT
            sec.page_width = Pt(w_pt)
            sec.page_height = Pt(h_pt)
            sec.top_margin = Pt(0)
            sec.bottom_margin = Pt(0)
            sec.left_margin = Pt(0)
            sec.right_margin = Pt(0)
            sec.header_distance = Pt(0)
            sec.footer_distance = Pt(0)

            tdict = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)

            # Create text-free background PNG preserving vectors, fills, borders, and images
            bg_doc = fitz.open()
            try:
                bg_doc.insert_pdf(src, from_page=page_idx, to_page=page_idx)
                bg_pg = bg_doc[0]
                for blk in bg_pg.get_text("blocks"):
                    if len(blk) < 7 or blk[6] == 0:
                        bg_pg.add_redact_annot(fitz.Rect(blk[:4]), fill=None)
                bg_pg.apply_redactions(
                    images=fitz.PDF_REDACT_IMAGE_NONE,
                    graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                )
                pix = bg_pg.get_pixmap(dpi=150, alpha=False)
                bg_bytes = pix.tobytes("png")
            finally:
                bg_doc.close()

            p_el = wd.add_paragraph()
            p_el.paragraph_format.space_before = Pt(0)
            p_el.paragraph_format.space_after = Pt(0)
            anchor_run = p_el.add_run()
            anchor_run.font.size = Pt(1)

            r_id, _ = wd.part.get_or_add_image(io.BytesIO(bg_bytes))
            cx = int(w_pt * _EMU_PER_PT)
            cy = int(h_pt * _EMU_PER_PT)
            bg_anchor = parse_xml(
                f'<w:r {nsdecls("w", "wp", "r", "a", "pic")}>'
                f'<w:drawing>'
                f'<wp:anchor behindDoc="1" distT="0" distB="0" distL="0" distR="0" '
                f'simplePos="0" locked="1" layoutInCell="1" allowOverlap="1" relativeHeight="1">'
                f'<wp:simplePos x="0" y="0"/>'
                f'<wp:positionH relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionH>'
                f'<wp:positionV relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionV>'
                f'<wp:extent cx="{cx}" cy="{cy}"/>'
                f'<wp:effectExtent l="0" t="0" r="0" b="0"/>'
                f'<wp:wrapNone/>'
                f'<wp:docPr id="{shape_id}" name="PageBg{step}"/>'
                f'<wp:cNvGraphicFramePr/>'
                f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:pic>'
                f'<pic:nvPicPr><pic:cNvPr id="{shape_id}" name="PageBg{step}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill><a:blip r:embed="{r_id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
                f'</pic:pic></a:graphicData></a:graphic></wp:anchor></w:drawing></w:r>'
            )
            shape_id += 1
            p_el._p.append(bg_anchor)

            for block in tdict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for group in _group_block_lines(block.get("lines", [])):
                    gx0 = min(ln["bbox"][0] for ln in group)
                    gy0 = min(ln["bbox"][1] for ln in group)
                    gx1 = max(ln["bbox"][2] for ln in group)
                    gy1 = max(ln["bbox"][3] for ln in group)
                    bw = max(16.0, (gx1 - gx0) + 16.0)
                    bh = max(12.0, (gy1 - gy0) + 6.0)
                    x_emu = max(0, int(gx0 * _EMU_PER_PT))
                    y_emu = max(0, int(gy0 * _EMU_PER_PT))
                    w_emu = int(bw * _EMU_PER_PT)
                    h_emu = int(bh * _EMU_PER_PT)

                    tx_paras = []
                    for ln in group:
                        runs_xml = []
                        for sp in ln.get("spans", []):
                            txt = _clean_xml_text(sp.get("text", ""))
                            if not txt:
                                continue
                            sz_half = max(4, int(round(float(sp.get("size", 11.0)) * 2)))
                            flags = int(sp.get("flags", 0))
                            raw_font = sp.get("font", "")
                            bold = bool(flags & 16) or ("bold" in raw_font.lower())
                            italic = bool(flags & 2) or (
                                "italic" in raw_font.lower() or "oblique" in raw_font.lower()
                            )
                            col = int(sp.get("color", 0)) & 0xFFFFFF
                            hex_col = f"{col:06X}"
                            fname = html.escape(_normalize_pdf_font(raw_font))
                            esc_txt = html.escape(txt)
                            b_tag = "<w:b/>" if bold else ""
                            i_tag = "<w:i/>" if italic else ""
                            runs_xml.append(
                                f"<w:r><w:rPr>{b_tag}{i_tag}"
                                f'<w:rFonts w:ascii="{fname}" w:hAnsi="{fname}" w:cs="{fname}"/>'
                                f'<w:color w:val="{hex_col}"/>'
                                f'<w:sz w:val="{sz_half}"/><w:szCs w:val="{sz_half}"/>'
                                f'</w:rPr><w:t xml:space="preserve">{esc_txt}</w:t></w:r>'
                            )
                        if runs_xml:
                            tx_paras.append(
                                '<w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>'
                                + "".join(runs_xml)
                                + "</w:p>"
                            )
                    if not tx_paras:
                        continue

                    tb_xml = parse_xml(
                        f'<w:r {nsdecls("w", "wp", "a")} '
                        f'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
                        f'<w:drawing>'
                        f'<wp:anchor behindDoc="0" distT="0" distB="0" distL="0" distR="0" '
                        f'simplePos="0" locked="0" layoutInCell="1" allowOverlap="1" '
                        f'relativeHeight="{shape_id + 10}">'
                        f'<wp:simplePos x="0" y="0"/>'
                        f'<wp:positionH relativeFrom="page"><wp:posOffset>{x_emu}</wp:posOffset></wp:positionH>'
                        f'<wp:positionV relativeFrom="page"><wp:posOffset>{y_emu}</wp:posOffset></wp:positionV>'
                        f'<wp:extent cx="{w_emu}" cy="{h_emu}"/>'
                        f'<wp:effectExtent l="0" t="0" r="0" b="0"/>'
                        f'<wp:wrapNone/>'
                        f'<wp:docPr id="{shape_id}" name="TextBox{shape_id}"/>'
                        f'<a:graphic><a:graphicData '
                        f'uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
                        f'<wps:wsp><wps:cNvSpPr txBox="1"/><wps:spPr>'
                        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{w_emu}" cy="{h_emu}"/></a:xfrm>'
                        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                        f'<a:noFill/><a:ln w="0"><a:noFill/></a:ln>'
                        f'</wps:spPr><wps:txbx><w:txbxContent>{"".join(tx_paras)}</w:txbxContent></wps:txbx>'
                        f'<wps:bodyPr wrap="none" lIns="0" rIns="0" tIns="0" bIns="0" anchor="t">'
                        f'<a:noAutofit/></wps:bodyPr></wps:wsp></a:graphicData></a:graphic>'
                        f'</wp:anchor></w:drawing></w:r>'
                    )
                    shape_id += 1
                    p_el._p.append(tb_xml)
    finally:
        src.close()

    if ctx is not None:
        ctx.check_cancelled()
        ctx.report(92.0, "Saving Word document...")
    wd.save(str(out_p))


def _convert_pdf_libreoffice(
    source_pdf: str,
    target_indices: List[int],
    total_src_pages: int,
    out_p: Path,
    tmpdir: str,
    base_pct: float = 10.0,
    ctx=None,
) -> None:
    """Convert PDF to .docx using LibreOffice's writer_pdf_import filter."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError(
            "LibreOffice ('soffice') is not installed or not in PATH. "
            "Use 'Exact Page Layout' mode instead."
        )

    src_for_lo = Path(source_pdf)
    if target_indices != list(range(total_src_pages)):
        subset_pdf = Path(tmpdir) / f"{src_for_lo.stem}_subset.pdf"
        sdoc = fitz.open(str(src_for_lo))
        odoc = fitz.open()
        try:
            for idx in target_indices:
                odoc.insert_pdf(sdoc, from_page=idx, to_page=idx)
            odoc.save(str(subset_pdf))
        finally:
            odoc.close()
            sdoc.close()
        src_for_lo = subset_pdf

    if ctx is not None:
        ctx.check_cancelled()
        ctx.report(max(base_pct, 30.0), "Converting with LibreOffice...")

    lo_profile = (Path(tmpdir) / "lo_profile").as_uri()
    lo_out_dir = Path(tmpdir) / "lo_out"
    lo_out_dir.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [
            soffice,
            "--headless",
            f"-env:UserInstallation={lo_profile}",
            "--infilter=writer_pdf_import",
            "--convert-to",
            "docx",
            "--outdir",
            str(lo_out_dir),
            str(src_for_lo),
        ],
        check=False,
        capture_output=True,
        text=True,
        creationflags=get_subprocess_creationflags(),
    )
    generated = lo_out_dir / f"{src_for_lo.stem}.docx"
    if res.returncode != 0 or not generated.exists():
        err = (res.stderr or res.stdout or "").strip()
        raise RuntimeError(f"LibreOffice PDF import failed (exit {res.returncode}): {err}")

    if ctx is not None:
        ctx.check_cancelled()
        ctx.report(92.0, "Saving Word document...")
    shutil.move(str(generated), str(out_p))


def _convert_pdf_flowing(
    source_pdf: str,
    target_indices: List[int],
    out_p: Path,
    base_pct: float = 10.0,
    ctx=None,
) -> None:
    """Convert PDF to reflowable Word paragraphs & tables via pdf2docx."""
    from pdf2docx import Converter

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


def pdf_to_word(
    input_path: str,
    output_path: str,
    page_spec: str = "all",
    use_ocr_if_scanned: bool = False,
    layout_mode: str = "exact",
    ctx=None,
) -> str:
    """
    Convert a PDF into a Word (.docx) document.

    layout_mode:
      - 'exact': Visual 1:1 page layout with clean non-text background + editable anchored textboxes.
      - 'libreoffice': LibreOffice Writer PDF importer (native shapes & frames).
      - 'flowing': Reflowable paragraphs & tables powered by pdf2docx.
    """
    if layout_mode not in ("exact", "libreoffice", "flowing"):
        raise ValueError(f"Unsupported PDF-to-Word layout mode: {layout_mode!r}")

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
        total_src_pages = doc.page_count
        indices = parse_page_ranges(page_spec, total_src_pages)
        sample_indices = indices[:5]
        text_chars = sum(len(doc[i].get_text("text").strip()) for i in sample_indices)
        is_scanned = len(indices) > 0 and text_chars < 20
    finally:
        doc.close()

    used_ocr = False
    with tempfile.TemporaryDirectory() as tmpdir:
        source_pdf = str(p)
        target_indices: List[int] = indices
        src_page_count = total_src_pages
        base_pct = 10.0

        if is_scanned and use_ocr_if_scanned:
            used_ocr = True
            ocr_pdf_path = Path(tmpdir) / f"{p.stem}_ocr.pdf"
            _build_ocr_pdf(p, indices, ocr_pdf_path, ctx=ctx)
            source_pdf = str(ocr_pdf_path)
            target_indices = list(range(len(indices)))
            src_page_count = len(indices)
            base_pct = 50.0

        if layout_mode == "exact":
            _convert_pdf_exact_layout(source_pdf, target_indices, out_p, base_pct=base_pct, ctx=ctx)
        elif layout_mode == "libreoffice":
            _convert_pdf_libreoffice(
                source_pdf,
                target_indices,
                src_page_count,
                out_p,
                tmpdir=tmpdir,
                base_pct=base_pct,
                ctx=ctx,
            )
        else:
            _convert_pdf_flowing(source_pdf, target_indices, out_p, base_pct=base_pct, ctx=ctx)

    if ctx is not None:
        ctx.report(100.0, "Done")

    ocr_note = " (with OCR)" if used_ocr else ""
    return f"Converted {len(indices)} page(s) to Word{ocr_note} -> {out_p.name}"
