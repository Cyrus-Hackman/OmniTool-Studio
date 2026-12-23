"""Universal & bulk document conversion engine (LibreOffice headless + pure-Python fallbacks)."""

import csv
import html
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pymupdf as fitz

from src.core.constants import (
    SUPPORTED_IMAGE,
    SUPPORTED_OFFICE_TEXT,
    SUPPORTED_PDF,
    SUPPORTED_PRESENTATION,
    SUPPORTED_SPREADSHEET,
)
from src.core.file_safety import resolve_safe_output, validate_input_file
from src.core.logger import logger
from src.core.platform_utils import get_subprocess_creationflags
from src.core.queue_manager import JobContext
from src.tools.pdf import engine as pdf_engine


# Explicit LibreOffice output filter names prevent hangs (e.g., bare `--convert-to txt`).
_LO_FILTERS: Dict[str, str] = {
    "pdf": "pdf",
    "docx": "docx",
    "odt": "odt",
    "rtf": "rtf",
    "txt": "txt:Text",
    "html": "html",
    "xlsx": "xlsx",
    "ods": "ods",
    "csv": "csv",
    "pptx": "pptx",
    "odp": "odp",
}

_OFFICE_TEXT_TARGETS = ["pdf", "docx", "odt", "rtf", "txt", "html"]
_SPREADSHEET_TARGETS = ["pdf", "xlsx", "ods", "csv", "html"]
_PRESENTATION_TARGETS = ["pdf", "pptx", "odp"]
_PDF_TARGETS = ["docx", "odt", "txt", "png"]
_IMAGE_TARGETS = ["pdf"]


@dataclass
class BulkConversionResult:
    """Summary of a bulk document conversion run."""
    total: int
    succeeded: int = 0
    outputs: List[str] = field(default_factory=list)
    failures: List[Tuple[str, str]] = field(default_factory=list)  # (filename, reason)

    def summary(self, target_format: str) -> str:
        fmt = target_format.upper().lstrip(".")
        if not self.failures:
            return f"Converted {self.succeeded}/{self.total} document(s) to {fmt}"
        fail_preview = "; ".join(f"{name}: {err[:80]}" for name, err in self.failures[:3])
        extra = f" (+{len(self.failures) - 3} more)" if len(self.failures) > 3 else ""
        return f"Converted {self.succeeded}/{self.total} to {fmt} ({len(self.failures)} failed: {fail_preview}{extra})"


def find_libreoffice() -> Optional[str]:
    """Return full path to LibreOffice (`soffice`/`libreoffice`) if installed."""
    return shutil.which("soffice") or shutil.which("libreoffice")


def compatible_targets_for(ext: str) -> List[str]:
    """Return technically valid output format names for a given source extension."""
    e = ext.lower() if ext.startswith(".") else f".{ext.lower()}"
    if e in SUPPORTED_PDF:
        return list(_PDF_TARGETS)
    if e in SUPPORTED_OFFICE_TEXT:
        return list(_OFFICE_TEXT_TARGETS)
    if e in SUPPORTED_SPREADSHEET:
        return list(_SPREADSHEET_TARGETS)
    if e in SUPPORTED_PRESENTATION:
        return list(_PRESENTATION_TARGETS)
    if e in SUPPORTED_IMAGE:
        return list(_IMAGE_TARGETS)
    return []


def is_conversion_supported(input_ext: str, target_format: str) -> bool:
    """Return True if converting input_ext -> target_format is supported."""
    fmt = target_format.lower().lstrip(".")
    return fmt in compatible_targets_for(input_ext)


def _norm_fmt(target_format: str) -> str:
    fmt = target_format.lower().lstrip(".")
    if fmt == "htm":
        return "html"
    return fmt


def _html_to_plain_text(raw_html: str) -> str:
    class _Stripper(HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts: List[str] = []
            self._skip = False

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style"):
                self._skip = True
            elif tag in ("p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
                self.parts.append("\n")

        def handle_endtag(self, tag):
            if tag in ("script", "style"):
                self._skip = False
            elif tag in ("p", "div", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
                self.parts.append("\n")

        def handle_data(self, data):
            if not self._skip:
                self.parts.append(data)

    parser = _Stripper()
    parser.feed(raw_html)
    text = "".join(parser.parts)
    lines = [line.rstrip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _inline_md_to_html(text: str) -> str:
    esc = html.escape(text)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", esc)
    return esc


def _markdown_to_html(md_text: str, title: str = "") -> str:
    body: List[str] = []
    in_code = False
    in_list = False
    for raw_line in md_text.splitlines():
        if raw_line.strip().startswith("```"):
            if in_list:
                body.append("</ul>")
                in_list = False
            if in_code:
                body.append("</code></pre>")
                in_code = False
            else:
                body.append("<pre style='background:#f3f4f6;padding:8px;'><code>")
                in_code = True
            continue
        if in_code:
            body.append(html.escape(raw_line) + "\n")
            continue
        stripped = raw_line.strip()
        if not stripped:
            if in_list:
                body.append("</ul>")
                in_list = False
            continue
        m_h = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m_h:
            if in_list:
                body.append("</ul>")
                in_list = False
            lvl = len(m_h.group(1))
            body.append(f"<h{lvl}>{_inline_md_to_html(m_h.group(2))}</h{lvl}>")
            continue
        if re.match(r"^[-*+]\s+", stripped):
            if not in_list:
                body.append("<ul>")
                in_list = True
            item = re.sub(r"^[-*+]\s+", "", stripped)
            body.append(f"<li>{_inline_md_to_html(item)}</li>")
            continue
        if in_list:
            body.append("</ul>")
            in_list = False
        body.append(f"<p>{_inline_md_to_html(stripped)}</p>")

    if in_list:
        body.append("</ul>")
    if in_code:
        body.append("</code></pre>")
    safe_title = html.escape(title or "Document")
    return (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{safe_title}</title>"
        "<style>body{font-family:sans-serif;font-size:10.5pt;line-height:1.45;color:#111;}"
        "h1,h2,h3{color:#111827;margin-top:14pt;}pre{white-space:pre-wrap;}</style></head>"
        f"<body>{''.join(body)}</body></html>"
    )


def _docx_to_text_and_html(src_path: Path) -> Tuple[str, str]:
    import docx

    wd = docx.Document(str(src_path))
    txt_lines: List[str] = []
    html_parts: List[str] = []

    for para in wd.paragraphs:
        t = para.text
        if not t.strip():
            txt_lines.append("")
            continue
        txt_lines.append(t)
        style_name = (para.style.name if para.style else "").lower()
        if style_name.startswith("heading"):
            m = re.search(r"(\d+)", style_name)
            lvl = max(1, min(6, int(m.group(1)))) if m else 2
            html_parts.append(f"<h{lvl}>{html.escape(t)}</h{lvl}>")
        else:
            runs_html = []
            for r in para.runs:
                seg = html.escape(r.text)
                if r.bold:
                    seg = f"<strong>{seg}</strong>"
                if r.italic:
                    seg = f"<em>{seg}</em>"
                runs_html.append(seg)
            html_parts.append(f"<p>{''.join(runs_html) if runs_html else html.escape(t)}</p>")

    for tbl in wd.tables:
        html_parts.append("<table border='1' cellspacing='0' cellpadding='4' style='border-collapse:collapse;width:100%;margin:8pt 0;'>")
        for r_idx, row in enumerate(tbl.rows):
            cells = [c.text.strip() for c in row.cells]
            txt_lines.append("\t".join(cells))
            tag = "th" if r_idx == 0 else "td"
            html_parts.append("<tr>" + "".join(f"<{tag}>{html.escape(c)}</{tag}>" for c in cells) + "</tr>")
        html_parts.append("</table>")

    plain = "\n".join(txt_lines).strip()
    doc_html = (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(src_path.stem)}</title>"
        "<style>body{font-family:sans-serif;font-size:10.5pt;line-height:1.45;color:#111;}"
        "th{background:#f3f4f6;text-align:left;}</style></head>"
        f"<body>{''.join(html_parts)}</body></html>"
    )
    return plain, doc_html


def _csv_to_html(src_path: Path) -> str:
    rows_html: List[str] = []
    with open(src_path, "r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f)
        for r_idx, row in enumerate(reader):
            tag = "th" if r_idx == 0 else "td"
            rows_html.append("<tr>" + "".join(f"<{tag}>{html.escape(cell)}</{tag}>" for cell in row) + "</tr>")
    return (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(src_path.stem)}</title>"
        "<style>body{font-family:sans-serif;font-size:9pt;}table{border-collapse:collapse;width:100%;}"
        "th,td{border:1px solid #cbd5e1;padding:4px 6px;text-align:left;}th{background:#f1f5f9;}</style></head>"
        f"<body><table>{''.join(rows_html)}</table></body></html>"
    )


def _render_html_to_pdf(html_content: str, output_path: Path) -> None:
    """Render HTML content to a paginated A4 PDF using PyMuPDF Story (no LibreOffice needed)."""
    story = fitz.Story(html=html_content)
    writer = fitz.DocumentWriter(str(output_path))
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (48, 48, -48, -48)
    try:
        more = 1
        while more:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev)
            writer.end_page()
    finally:
        writer.close()


def _write_text_to_docx(text: str, output_path: Path, title: str = "") -> None:
    import docx

    wd = docx.Document()
    if title:
        wd.add_heading(title, level=1)
    for raw_line in text.splitlines():
        if raw_line.strip().startswith("#"):
            m = re.match(r"^(#{1,6})\s+(.*)$", raw_line.strip())
            if m:
                wd.add_heading(m.group(2), level=min(6, len(m.group(1))))
                continue
        wd.add_paragraph(raw_line)
    wd.save(str(output_path))


def _can_use_pure_python(src_ext: str, fmt: str) -> bool:
    """Return True if a pure-Python fallback exists for src_ext -> fmt."""
    if src_ext == ".docx" and fmt in ("txt", "html", "pdf"):
        return True
    if src_ext in (".txt", ".md") and fmt in ("txt", "html", "pdf", "docx"):
        return True
    if src_ext in (".html", ".htm") and fmt in ("txt", "html", "pdf", "docx"):
        return True
    if src_ext == ".csv" and fmt in ("txt", "html", "pdf", "csv"):
        return True
    return False


def _convert_pure_python(src_path: Path, output_path: Path, fmt: str) -> None:
    """Convert supported text/markup/DOCX/CSV documents without requiring LibreOffice."""
    ext = src_path.suffix.lower()

    if ext == ".docx":
        plain, doc_html = _docx_to_text_and_html(src_path)
        if fmt == "txt":
            output_path.write_text(plain, encoding="utf-8")
        elif fmt == "html":
            output_path.write_text(doc_html, encoding="utf-8")
        elif fmt == "pdf":
            _render_html_to_pdf(doc_html, output_path)
        return

    if ext in (".txt", ".md"):
        raw = src_path.read_text(encoding="utf-8", errors="replace")
        if fmt == "txt":
            output_path.write_text(raw, encoding="utf-8")
        elif fmt == "html":
            content = _markdown_to_html(raw, src_path.stem) if ext == ".md" else (
                f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(src_path.stem)}</title></head>"
                f"<body><pre style='font-family:sans-serif;white-space:pre-wrap;'>{html.escape(raw)}</pre></body></html>"
            )
            output_path.write_text(content, encoding="utf-8")
        elif fmt == "pdf":
            content = _markdown_to_html(raw, src_path.stem) if ext == ".md" else (
                f"<!DOCTYPE html><html><head><meta charset='utf-8'></head>"
                f"<body><pre style='font-family:monospace;font-size:9.5pt;white-space:pre-wrap;'>{html.escape(raw)}</pre></body></html>"
            )
            _render_html_to_pdf(content, output_path)
        elif fmt == "docx":
            _write_text_to_docx(raw, output_path)
        return

    if ext in (".html", ".htm"):
        raw = src_path.read_text(encoding="utf-8", errors="replace")
        if fmt == "html":
            output_path.write_text(raw, encoding="utf-8")
        elif fmt == "txt":
            output_path.write_text(_html_to_plain_text(raw), encoding="utf-8")
        elif fmt == "pdf":
            _render_html_to_pdf(raw, output_path)
        elif fmt == "docx":
            _write_text_to_docx(_html_to_plain_text(raw), output_path)
        return

    if ext == ".csv":
        if fmt == "csv":
            shutil.copy2(src_path, output_path)
        elif fmt == "txt":
            output_path.write_text(src_path.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
        elif fmt == "html":
            output_path.write_text(_csv_to_html(src_path), encoding="utf-8")
        elif fmt == "pdf":
            _render_html_to_pdf(_csv_to_html(src_path), output_path)
        return

    raise RuntimeError(
        f"Converting {ext} → {fmt.upper()} requires LibreOffice ('soffice'), which was not found in PATH."
    )


def _run_libreoffice_batch(
    soffice: str,
    files: List[Path],
    target_format: str,
    out_dir: Path,
    profile_dir: Path,
    infilter: Optional[str] = None,
    timeout: int = 90,
) -> subprocess.CompletedProcess:
    """Invoke LibreOffice headless on one or more files using an isolated profile directory."""
    lo_filter = _LO_FILTERS.get(target_format, target_format)
    profile_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        soffice,
        "--headless",
        "--norestore",
        "--nofirststartwizard",
        f"-env:UserInstallation={profile_dir.as_uri()}",
    ]
    if infilter:
        cmd.append(f"--infilter={infilter}")
    cmd.extend(["--convert-to", lo_filter, "--outdir", str(out_dir)])
    cmd.extend(str(f) for f in files)
    logger.info("Running LibreOffice batch (%d file(s) -> %s)", len(files), target_format)
    return subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        check=False,
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=get_subprocess_creationflags(),
    )


def _move_lo_output(lo_out_dir: Path, src_stem: str, target_format: str, dest_path: Path) -> bool:
    """Locate the converted file produced by LibreOffice and move it to dest_path."""
    expected = lo_out_dir / f"{src_stem}.{target_format}"
    if expected.exists():
        shutil.move(str(expected), str(dest_path))
        return True
    # Case-insensitive / alternate extension match (e.g. .htm vs .html)
    candidates = [
        p for p in lo_out_dir.iterdir()
        if p.is_file() and p.stem == src_stem
    ]
    if candidates:
        shutil.move(str(candidates[0]), str(dest_path))
        return True
    return False


def convert_document(
    input_path: str,
    output_path: str,
    target_format: str,
    *,
    pdf_layout_mode: str = "exact",
    use_ocr: bool = False,
    ctx: Optional[JobContext] = None,
) -> str:
    """Convert a single document to target_format using the best available engine."""
    in_p = validate_input_file(input_path)
    ext = in_p.suffix.lower()
    fmt = _norm_fmt(target_format)
    out_p = Path(output_path)

    if not is_conversion_supported(ext, fmt):
        allowed = ", ".join(f.upper() for f in compatible_targets_for(ext)) or "none"
        raise ValueError(f"Cannot convert {ext} → {fmt.upper()}. Supported targets for {ext}: {allowed}.")

    # Specialized PDF / Image engines
    if ext in SUPPORTED_PDF:
        if fmt == "docx":
            return pdf_engine.pdf_to_word(
                str(in_p), str(out_p), use_ocr_if_scanned=use_ocr, layout_mode=pdf_layout_mode, ctx=ctx
            )
        if fmt == "png":
            return pdf_engine.pdf_to_images(str(in_p), str(out_p))
        if fmt == "txt":
            return pdf_engine.extract_text_to_file(str(in_p), str(out_p), use_ocr_if_scanned=use_ocr)
        if fmt == "odt":
            soffice = find_libreoffice()
            if not soffice:
                raise RuntimeError("PDF → ODT requires LibreOffice ('soffice'), which was not found in PATH.")
            with tempfile.TemporaryDirectory(prefix="omnitool_doc_") as tmpdir:
                td = Path(tmpdir)
                lo_out = td / "out"
                res = _run_libreoffice_batch(
                    soffice, [in_p], "odt", lo_out, td / "profile", infilter="writer_pdf_import"
                )
                if not _move_lo_output(lo_out, in_p.stem, "odt", out_p):
                    err = (res.stderr or res.stdout or "").strip()
                    raise RuntimeError(f"LibreOffice failed to convert PDF → ODT: {err}")
            return f"Converted PDF → ODT -> {out_p.name}"

    if ext in SUPPORTED_IMAGE and fmt == "pdf":
        return pdf_engine.images_to_pdf([str(in_p)], str(out_p))

    # Prefer pure-Python for plain-text extraction (instant and avoids LibreOffice table->TXT hangs)
    if fmt == "txt" and _can_use_pure_python(ext, fmt):
        _convert_pure_python(in_p, out_p, fmt)
        return f"Converted {in_p.name} → {out_p.name}"

    # Prefer LibreOffice for rich Office layout fidelity when installed (except pure .md which LO lacks)
    soffice = find_libreoffice()
    if soffice and ext != ".md":
        with tempfile.TemporaryDirectory(prefix="omnitool_doc_") as tmpdir:
            td = Path(tmpdir)
            lo_out = td / "out"
            res = _run_libreoffice_batch(soffice, [in_p], fmt, lo_out, td / "profile")
            if res.returncode == 0 and _move_lo_output(lo_out, in_p.stem, fmt, out_p):
                return f"Converted {in_p.name} → {out_p.name}"
            if not _can_use_pure_python(ext, fmt):
                err = (res.stderr or res.stdout or "").strip()
                raise RuntimeError(f"LibreOffice conversion failed for {in_p.name} (exit {res.returncode}): {err}")
            logger.warning("LibreOffice failed for %s; trying pure-Python fallback.", in_p.name)

    if _can_use_pure_python(ext, fmt):
        _convert_pure_python(in_p, out_p, fmt)
        return f"Converted {in_p.name} → {out_p.name}"

    raise RuntimeError(
        f"Converting {ext} → {fmt.upper()} requires LibreOffice ('soffice'). Install LibreOffice and try again."
    )


def bulk_convert_documents(
    input_paths: List[str],
    output_dir: str,
    target_format: str,
    *,
    pdf_layout_mode: str = "exact",
    use_ocr: bool = False,
    ctx: Optional[JobContext] = None,
) -> BulkConversionResult:
    """
    Convert many documents in one go (e.g., 10+ DOCX/PPTX/XLSX/ODT/PDF/MD/TXT/HTML files).
    Uses a single shared LibreOffice profile for Office batches so conversions run many times faster,
    isolating per-file failures so valid files always complete.
    """
    if not input_paths:
        raise ValueError("Add at least one document to convert.")

    fmt = _norm_fmt(target_format)
    out_dir_p = Path(output_dir)
    out_dir_p.mkdir(parents=True, exist_ok=True)
    result = BulkConversionResult(total=len(input_paths))
    soffice = find_libreoffice()

    # Validate inputs and separate LibreOffice-batchable files from specialized/pure-Python files
    lo_batch: List[Path] = []
    individual: List[Path] = []
    active_outs: set = set()

    for raw in input_paths:
        try:
            in_p = validate_input_file(raw)
        except Exception as exc:
            result.failures.append((Path(raw).name, str(exc)))
            continue
        ext = in_p.suffix.lower()
        if not is_conversion_supported(ext, fmt):
            allowed = ", ".join(f.upper() for f in compatible_targets_for(ext)) or "none"
            result.failures.append((in_p.name, f"Incompatible target {fmt.upper()} (valid: {allowed})"))
            continue
        if fmt == "txt" and _can_use_pure_python(ext, fmt):
            individual.append(in_p)
        elif soffice and ext not in SUPPORTED_PDF and ext not in SUPPORTED_IMAGE and ext != ".md":
            lo_batch.append(in_p)
        else:
            individual.append(in_p)

    done = len(result.failures)
    total = len(input_paths)

    def _report(label: str):
        if ctx:
            pct = (done / max(1, total)) * 100.0
            ctx.report(min(99.0, pct), label, "--:--")

    # 1. Fast shared-profile LibreOffice batch conversion (stage unique stems to prevent clashes)
    if lo_batch and soffice:
        if ctx:
            ctx.check_cancelled()
        _report(f"Batch converting {len(lo_batch)} Office doc(s) via LibreOffice…")
        with tempfile.TemporaryDirectory(prefix="omnitool_lobatch_") as tmpdir:
            td = Path(tmpdir)
            stage_in = td / "in"
            lo_out = td / "out"
            prof = td / "profile"
            stage_in.mkdir(parents=True, exist_ok=True)
            lo_out.mkdir(parents=True, exist_ok=True)

            staged_pairs: List[Tuple[Path, Path]] = []  # (orig_path, staged_path)
            for idx, orig in enumerate(lo_batch):
                staged = stage_in / f"{idx:04d}_{orig.name}"
                shutil.copy2(orig, staged)
                staged_pairs.append((orig, staged))

            # Single warm LibreOffice invocation handles all compatible files rapidly
            try:
                _run_libreoffice_batch(
                    soffice,
                    [s for _, s in staged_pairs],
                    fmt,
                    lo_out,
                    prof,
                    timeout=max(120, 30 * len(staged_pairs)),
                )
            except Exception as exc:
                logger.warning("Shared LibreOffice batch error (%s); retrying per file.", exc)

            for orig, staged in staged_pairs:
                if ctx:
                    ctx.check_cancelled()
                dest = resolve_safe_output(orig, out_dir_p, f"{orig.stem}.{fmt}", active_outputs=active_outs)
                active_outs.add(str(dest.resolve()))
                if _move_lo_output(lo_out, staged.stem, fmt, dest):
                    result.succeeded += 1
                    result.outputs.append(str(dest))
                else:
                    # Retry failed file individually in the warm profile, then pure-Python fallback
                    recovered = False
                    try:
                        retry_out = td / f"retry_{staged.stem}"
                        res = _run_libreoffice_batch(soffice, [staged], fmt, retry_out, prof, timeout=90)
                        if res.returncode == 0 and _move_lo_output(retry_out, staged.stem, fmt, dest):
                            recovered = True
                    except Exception:
                        pass
                    if not recovered and _can_use_pure_python(orig.suffix.lower(), fmt):
                        try:
                            _convert_pure_python(orig, dest, fmt)
                            recovered = True
                        except Exception as fb_exc:
                            result.failures.append((orig.name, str(fb_exc)))
                    if recovered:
                        result.succeeded += 1
                        result.outputs.append(str(dest))
                    elif not any(fn == orig.name for fn, _ in result.failures):
                        result.failures.append((orig.name, f"LibreOffice could not convert {orig.name} → {fmt.upper()}"))
                done += 1
                _report(f"{done}/{total} docs")

    # 2. Convert remaining PDF / Image / Markdown / pure-Python docs individually
    for orig in individual:
        if ctx:
            ctx.check_cancelled()
        try:
            if orig.suffix.lower() in SUPPORTED_PDF and fmt == "png":
                dest = out_dir_p / f"{orig.stem}_pages"
                suffix = 2
                while str(dest.resolve()) in active_outs or dest.exists():
                    dest = out_dir_p / f"{orig.stem}_pages ({suffix})"
                    suffix += 1
                active_outs.add(str(dest.resolve()))
                pdf_engine.pdf_to_images(str(orig), str(dest))
                result.succeeded += 1
                result.outputs.append(str(dest))
            else:
                dest = resolve_safe_output(orig, out_dir_p, f"{orig.stem}.{fmt}", active_outputs=active_outs)
                active_outs.add(str(dest.resolve()))
                convert_document(
                    str(orig),
                    str(dest),
                    fmt,
                    pdf_layout_mode=pdf_layout_mode,
                    use_ocr=use_ocr,
                    ctx=None,  # keep outer batch progress smooth
                )
                result.succeeded += 1
                result.outputs.append(str(dest))
        except Exception as exc:
            result.failures.append((orig.name, str(exc)))
        done += 1
        _report(f"{done}/{total} docs")

    if ctx:
        ctx.report(100.0, "Done", "00:00")
    return result
