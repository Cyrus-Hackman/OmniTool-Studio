"""Automated integration tests for OmniTool Studio engines and MainWindow."""

from pathlib import Path
import shutil
import subprocess

import pymupdf as fitz
from PIL import Image
import pytest

from src.core.deps import run_all_checks
from src.core.ffmpeg_runner import probe_media
from src.core.file_safety import FileSafetyError, resolve_safe_output, validate_input_file
from src.tools.audio import engine as audio_engine
from src.tools.files import archive_engine
from src.tools.image import engine as img_engine
from src.tools.pdf import engine as pdf_engine
from src.tools.utils import engine as util_engine
from src.tools.video import engine as video_engine


@pytest.fixture
def sample_media(tmp_path: Path):
    """Generate real tiny audio, video, image, and PDF fixtures using FFmpeg, Pillow, and PyMuPDF."""
    wav = tmp_path / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5", str(wav)],
        check=True, capture_output=True,
    )

    mp4 = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc=duration=1.5:size=320x240:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(mp4),
        ],
        check=True, capture_output=True,
    )

    img = tmp_path / "pic.png"
    Image.new("RGB", (200, 120), color=(40, 120, 220)).save(img)

    pdf = tmp_path / "doc.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "OmniTool Studio Test Document Page 1")
    page2 = doc.new_page()
    page2.insert_text((72, 72), "OmniTool Studio Test Document Page 2")
    doc.save(str(pdf))
    doc.close()

    return {"wav": wav, "mp4": mp4, "img": img, "pdf": pdf, "dir": tmp_path}


def test_dependencies_present():
    checks = run_all_checks()
    assert checks["ffmpeg"].available
    assert checks["ffprobe"].available
    assert checks["Pillow"].available
    assert checks["PyMuPDF"].available
    assert checks["pdf2docx"].available
    assert checks["python-docx"].available


def test_file_safety_never_overwrites_source(tmp_path: Path):
    src = tmp_path / "file.txt"
    src.write_text("hello")
    out = resolve_safe_output(src, tmp_path, "file.txt", policy="overwrite")
    assert out.resolve() != src.resolve()
    # None input_path must be accepted safely (e.g., audio recorder / new archive)
    out_none = resolve_safe_output(None, tmp_path, "rec.wav")
    assert out_none.name == "rec.wav"
    with pytest.raises(FileSafetyError):
        validate_input_file(tmp_path)  # directory rejected when file expected


def test_resolve_safe_output_empty_string_uses_settings(tmp_path: Path, monkeypatch):
    """Empty-string output_dir must NOT resolve to CWD — it must fall back to Settings."""
    from src.core.settings import Settings
    # Point the Settings singleton to tmp_path as the output_dir
    monkeypatch.setattr(Settings(), "_defaults",
                        {**Settings()._defaults, "output_dir": str(tmp_path)})
    # Temporarily override the DB value too
    Settings().set("output_dir", str(tmp_path))
    try:
        # Passing "" (what FilePickerRow returns when empty) must NOT go to CWD
        result = resolve_safe_output(None, "", "output.mp3")
        assert result.parent.resolve() == tmp_path.resolve(), (
            f"Expected output in {tmp_path}, got {result.parent}"
        )
        # Passing None behaves the same way
        result2 = resolve_safe_output(None, None, "output2.mp3")
        assert result2.parent.resolve() == tmp_path.resolve()
    finally:
        # Restore default so other tests are unaffected
        Settings().set("output_dir", str(Path.home() / "OmniTool-Output"))


def test_audio_cut_compress_waveform(sample_media):
    wav = sample_media["wav"]
    d = sample_media["dir"]

    peaks = audio_engine.compute_waveform_peaks(wav, num_points=40)
    assert len(peaks) == 40
    assert max(peaks) > 0.1

    cut_out = d / "cut.mp3"
    audio_engine.cut_audio(str(wav), str(cut_out), 0.2, 1.0, "mp3")
    assert cut_out.exists()
    info = probe_media(cut_out)
    assert 0.5 < info.duration < 1.1

    comp_out = d / "comp.opus"
    audio_engine.compress_audio(str(wav), str(comp_out), "opus", "48k", channels=1)
    assert comp_out.exists()


def test_video_compress_cut_gif(sample_media):
    mp4 = sample_media["mp4"]
    d = sample_media["dir"]

    comp = d / "comp.mp4"
    video_engine.compress_video(str(mp4), str(comp), mode="visually_lossless", codec_family="h264")
    assert comp.exists()
    info = probe_media(comp)
    assert info.width == 320 and info.height == 240  # never upscaled

    cut = d / "vcut.mp4"
    video_engine.cut_video(str(mp4), str(cut), 0.2, 1.0, accurate_reencode=True)
    assert cut.exists()

    gif = d / "out.gif"
    video_engine.video_to_gif(str(mp4), str(gif), 0.0, 1.0, width=160, fps=8)
    assert gif.exists() and gif.stat().st_size > 0


def test_image_process_and_inspect(sample_media):
    img = sample_media["img"]
    d = sample_media["dir"]
    out = d / "out.webp"
    img_engine.process_image(
        str(img), str(out), target_fmt="webp", quality=80,
        resize=(100, 60), watermark_text="TEST", strip_exif=True,
    )
    assert out.exists()
    meta = img_engine.inspect_image(str(out))
    assert meta["width"] == 100 and meta["height"] == 60


def test_archive_zip_and_7z(sample_media):
    d = sample_media["dir"]
    zip_p = d / "bundle.zip"
    archive_engine.compress_archive([str(sample_media["img"])], str(zip_p), fmt="zip")
    entries = archive_engine.list_archive_contents(str(zip_p))
    assert any(e.name == "pic.png" for e in entries)

    ext_dir = d / "unz"
    archive_engine.extract_archive(str(zip_p), str(ext_dir))
    assert (ext_dir / "pic.png").exists()

    sz_p = d / "bundle.7z"
    archive_engine.compress_archive([str(sample_media["img"])], str(sz_p), fmt="7z")
    assert sz_p.exists()


def test_pdf_operations(sample_media):
    pdf = sample_media["pdf"]
    d = sample_media["dir"]

    txt, scanned = pdf_engine.extract_text_from_pdf(str(pdf))
    assert "OmniTool Studio" in txt
    assert not scanned

    extracted = d / "page2.pdf"
    pdf_engine.extract_pdf_pages(str(pdf), str(extracted), "2")
    assert pdf_engine.inspect_pdf(str(extracted))["pages"] == 1

    comp = d / "comp.pdf"
    pdf_engine.compress_pdf(str(pdf), str(comp), "medium")
    assert comp.exists()


def _extract_docx_all_text(docx_path: Path) -> str:
    import xml.etree.ElementTree as ET
    import zipfile

    with zipfile.ZipFile(str(docx_path)) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    return "\n".join(
        el.text
        for el in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")
        if el.text
    )


def test_pdf_to_word_layout_and_pages(tmp_path: Path):
    import docx

    # 1. Native PDF with heading, paragraph, bordered table cell, embedded image, and 2 pages
    src_pdf = tmp_path / "layout_sample.pdf"
    img_path = tmp_path / "embed.png"
    Image.new("RGB", (120, 60), color=(30, 144, 255)).save(img_path)

    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Quarterly Report Title", fontsize=18)
    p1.insert_text((72, 110), "This paragraph preserves font layout.", fontsize=11)
    p1.draw_rect(fitz.Rect(72, 130, 320, 175))
    p1.insert_text((82, 156), "Table Cell Value", fontsize=11)
    p1.insert_image(fitz.Rect(72, 200, 192, 260), filename=str(img_path))

    p2 = doc.new_page()
    p2.insert_text((72, 72), "Second Page Summary", fontsize=14)
    doc.save(str(src_pdf))
    doc.close()

    # Exact Page Layout (default)
    exact_docx = tmp_path / "layout_exact.docx"
    msg = pdf_engine.pdf_to_word(str(src_pdf), str(exact_docx))
    assert exact_docx.exists()
    assert "2 page(s)" in msg
    wd_exact = docx.Document(str(exact_docx))
    assert len(wd_exact.sections) == 2
    exact_text = _extract_docx_all_text(exact_docx)
    assert "Quarterly Report Title" in exact_text
    assert "This paragraph preserves font layout." in exact_text
    assert "Table Cell Value" in exact_text
    assert "Second Page Summary" in exact_text

    # Exact Page Layout with page range ("2" only)
    p2_exact_docx = tmp_path / "page2_exact.docx"
    msg_p2_exact = pdf_engine.pdf_to_word(str(src_pdf), str(p2_exact_docx), page_spec="2")
    assert p2_exact_docx.exists()
    assert "1 page(s)" in msg_p2_exact
    p2_exact_text = _extract_docx_all_text(p2_exact_docx)
    assert "Second Page Summary" in p2_exact_text
    assert "Quarterly Report Title" not in p2_exact_text

    # Flowing Document mode (pdf2docx)
    full_docx = tmp_path / "layout_flowing.docx"
    msg_flow = pdf_engine.pdf_to_word(str(src_pdf), str(full_docx), layout_mode="flowing")
    assert full_docx.exists()
    assert "2 page(s)" in msg_flow
    wd = docx.Document(str(full_docx))
    all_text = "\n".join(
        [p.text for p in wd.paragraphs]
        + [cell.text for tbl in wd.tables for row in tbl.rows for cell in row.cells]
    )
    assert "Quarterly Report Title" in all_text
    assert "This paragraph preserves font layout." in all_text
    assert "Table Cell Value" in all_text
    assert "Second Page Summary" in all_text
    assert len(wd.tables) >= 1
    assert len(wd.inline_shapes) >= 1


@pytest.mark.skipif(
    shutil.which("tesseract") is None,
    reason="Tesseract OCR binary not installed in PATH",
)
def test_pdf_to_word_scanned_ocr(tmp_path: Path):
    from PIL import ImageDraw

    # Scanned image-only PDF with OCR fallback enabled
    scan_im = Image.new("RGB", (900, 300), "white")
    draw = ImageDraw.Draw(scan_im)
    draw.text((40, 60), "Scanned Report 2026", fill="black", font_size=36)
    scan_pdf = tmp_path / "scanned.pdf"
    scan_im.save(scan_pdf, "PDF")

    ocr_docx = tmp_path / "scanned_ocr.docx"
    ocr_msg = pdf_engine.pdf_to_word(str(scan_pdf), str(ocr_docx), use_ocr_if_scanned=True)
    assert ocr_docx.exists()
    assert "with OCR" in ocr_msg
    ocr_text = _extract_docx_all_text(ocr_docx)
    assert "Scanned" in ocr_text and "Report" in ocr_text


@pytest.mark.skipif(
    not pdf_engine.is_libreoffice_available(),
    reason="LibreOffice (soffice) not installed in PATH",
)
def test_pdf_to_word_libreoffice_mode(tmp_path: Path):
    src_pdf = tmp_path / "lo_sample.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "LibreOffice Layout Check", fontsize=16)
    doc.save(str(src_pdf))
    doc.close()

    lo_docx = tmp_path / "lo_sample.docx"
    msg = pdf_engine.pdf_to_word(str(src_pdf), str(lo_docx), layout_mode="libreoffice")
    assert lo_docx.exists()
    assert "1 page(s)" in msg
    assert "LibreOffice Layout Check" in _extract_docx_all_text(lo_docx)


def test_utilities_checksum_duplicates_qr(sample_media):
    d = sample_media["dir"]
    f1 = d / "a.bin"
    f2 = d / "b.bin"
    f1.write_bytes(b"duplicate payload" * 100)
    f2.write_bytes(b"duplicate payload" * 100)

    hashes = util_engine.compute_all_checksums(f1)
    assert len(hashes["SHA256"]) == 64

    dups = util_engine.find_duplicate_files(str(d))
    assert any(len(paths) == 2 for _, _, paths in dups)

    qr_png = d / "qr.png"
    util_engine.generate_qr_png("https://omnitool.local", str(qr_png))
    assert qr_png.exists()

    # Split and join
    split_dir = d / "parts"
    parts = util_engine.split_file(str(f1), str(split_dir), chunk_mb=1)
    assert len(parts) == 1
    rejoined = d / "rejoined.bin"
    util_engine.join_split_files([str(p) for p in parts], str(rejoined))
    assert rejoined.read_bytes() == f1.read_bytes()

    # Batch rename
    pairs = util_engine.preview_batch_rename([str(f1)], prefix="pre_", use_numbering=True)
    assert pairs[0][1].name == "pre_a_001.bin"
    assert util_engine.apply_batch_rename(pairs) == 1
    assert (d / "pre_a_001.bin").exists()


def test_audio_merge_normalize_speed_and_video_merge(sample_media):
    wav = sample_media["wav"]
    mp4 = sample_media["mp4"]
    d = sample_media["dir"]

    merged_a = d / "merged.mp3"
    audio_engine.merge_audio([str(wav), str(wav)], str(merged_a), silence_sec=0.2, output_format="mp3")
    assert merged_a.exists()
    assert probe_media(merged_a).duration > 2.5

    norm_a = d / "norm.wav"
    audio_engine.normalize_audio(str(wav), str(norm_a), mode="peak")
    assert norm_a.exists()

    fast_a = d / "fast.wav"
    audio_engine.change_audio_speed(str(wav), str(fast_a), speed=1.5, preserve_pitch=True)
    assert fast_a.exists()
    assert probe_media(fast_a).duration < 1.2

    ok, _msg = video_engine.check_merge_compatibility([str(mp4), str(mp4)])
    assert ok
    merged_v = d / "merged.mp4"
    video_engine.merge_videos([str(mp4), str(mp4)], str(merged_v), reencode_normalize=False)
    assert merged_v.exists()
    assert probe_media(merged_v).duration > 2.5


def test_processing_queue_execution(qtbot, sample_media):
    from src.core.queue_manager import JobStatus, ProcessingQueue

    q = ProcessingQueue.instance()
    d = sample_media["dir"]
    out_img = d / "queued_out.jpg"

    with qtbot.waitSignal(q.job_finished, timeout=10000) as blocker:
        jid = q.enqueue(
            "Queue Test Image", "Image Tools", str(sample_media["img"]), str(out_img),
            lambda ctx: img_engine.process_image(str(sample_media["img"]), str(out_img), "jpg", 80),
        )
    done_id, success, _msg = blocker.args
    assert done_id == jid
    assert success is True
    assert q.get_job(jid).status == JobStatus.COMPLETED
    assert out_img.exists()


def test_mainwindow_instantiates(qtbot):
    from src.ui.main_window import MainWindow
    win = MainWindow()
    qtbot.addWidget(win)
    win.navigate_to("audio")
    win.navigate_to("video")
    win.navigate_to("image")
    win.navigate_to("archive")
    win.navigate_to("converter")
    win.navigate_to("pdf")
    tab_titles = [win._pdf_view.tabs.tabText(i) for i in range(win._pdf_view.tabs.count())]
    assert "PDF → Word (.docx)" in tab_titles
    assert "Convert Docs (Bulk)" in tab_titles
    win.navigate_to("file_manager")
    win.navigate_to("utilities")
    win.navigate_to("queue")
    win.navigate_to("history")
    win.navigate_to("settings")
    win.navigate_to("dashboard")
    assert win.windowTitle().startswith("OmniTool Studio")


def test_exif_transpose_does_not_keep_stale_orientation(tmp_path: Path):
    src = tmp_path / "orient6.jpg"
    im = Image.new("RGB", (40, 20), "red")
    exif = im.getexif()
    exif[274] = 6  # Rotate 90 CW
    im.save(src, format="JPEG", exif=exif.tobytes())

    out = tmp_path / "fixed.jpg"
    img_engine.process_image(str(src), str(out), strip_exif=False)
    with Image.open(out) as res:
        assert res.size == (20, 40)
        assert res.getexif().get(274) is None


def test_zip_slip_sibling_prefix_blocked(tmp_path: Path):
    import zipfile
    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../out_evil/pwn.txt", "bad")
    dest = tmp_path / "out"
    with pytest.raises(RuntimeError, match="Unsafe archive path"):
        archive_engine.extract_archive(str(evil_zip), str(dest))


def test_settings_thread_safety():
    import threading
    from src.core.settings import Settings

    s = Settings()
    errors = []

    def _worker(tid: int):
        try:
            for i in range(10):
                s.add_history("ThreadTest", f"in_{tid}_{i}", f"out_{tid}_{i}", "Completed", "ok")
                _ = s.get_history(limit=5)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(t,)) for t in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors


def test_platform_utils_and_magic_fallback(tmp_path: Path, monkeypatch):
    from src.core import platform_utils

    uid = platform_utils.current_user_id()
    assert uid and "/" not in uid and "\\" not in uid
    flags = platform_utils.get_subprocess_creationflags()
    assert isinstance(flags, int)

    # Simulate Windows fallback when python-magic is unavailable
    img = tmp_path / "sample.png"
    Image.new("RGB", (10, 10), "blue").save(img)
    monkeypatch.setattr(util_engine, "magic", None)
    meta = util_engine.inspect_generic_metadata(str(img))
    assert meta["MIME Type"] == "image/png"
    assert "10 × 10 px" in meta["Dimensions"]


def test_video_compress_odd_dims_portrait_true_lossless_and_webm(tmp_path: Path):
    import subprocess
    from src.core.ffmpeg_runner import detect_working_hw_encoders

    # 1. Odd-dimension MKV with Opus audio -> MP4 H.264 compression & True Lossless
    odd_mkv = tmp_path / "odd.mkv"
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=182x242:rate=24:duration=1.0",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1.0",
        "-vf", "crop=181:241:0:0", "-c:v", "libx264", "-pix_fmt", "yuv444p", "-c:a", "libopus", str(odd_mkv)
    ], check=True, capture_output=True)

    comp_mp4 = tmp_path / "odd_comp.mp4"
    video_engine.compress_video(str(odd_mkv), str(comp_mp4), mode="lossy", codec_family="h264", crf=26)
    info = probe_media(comp_mp4)
    assert info.width % 2 == 0 and info.height % 2 == 0

    lossless_mp4 = tmp_path / "lossless.mp4"
    video_engine.compress_video(str(odd_mkv), str(lossless_mp4), mode="true_lossless", codec_family="h264")
    assert lossless_mp4.exists() and lossless_mp4.stat().st_size > 0

    # 2. Portrait video downscale with landscape preset (1280x720) must preserve portrait orientation
    portrait = tmp_path / "portrait.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=24:duration=0.8",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(portrait)
    ], check=True, capture_output=True)
    portrait_out = tmp_path / "portrait_scaled.mp4"
    video_engine.compress_video(
        str(portrait), str(portrait_out), mode="lossy", codec_family="h264",
        target_res=(480, 240),  # landscape bounding box -> oriented to 240x480 for portrait
    )
    p_info = probe_media(portrait_out)
    assert p_info.height > p_info.width
    assert p_info.height <= 480

    # 3. WebM rotation uses VP9/Opus cleanly instead of crashing on libx264
    webm_in = tmp_path / "clip.webm"
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=15:duration=0.5",
        "-c:v", "libvpx-vp9", "-deadline", "realtime", str(webm_in)
    ], check=True, capture_output=True)
    webm_rot = tmp_path / "clip_rot.webm"
    video_engine.rotate_flip_video(str(webm_in), str(webm_rot), rotation_deg=90)
    r_info = probe_media(webm_rot)
    assert r_info.width == 120 and r_info.height == 160

    # 4. HW encoder detection never returns broken/unusable encoders
    hw = detect_working_hw_encoders()
    assert isinstance(hw, dict) and set(hw.keys()) == {"h264", "hevc", "av1"}
