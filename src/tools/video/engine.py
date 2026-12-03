"""Video processing engine built on FFmpeg, FFprobe, and OpenCV."""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import humanize

from src.core.ffmpeg_runner import (
    FFmpegProcess,
    detect_working_hw_encoders,
    get_available_encoders,
    get_vaapi_device,
    probe_media,
)
from src.core.file_safety import managed_temp_dir, validate_input_file
from src.core.logger import logger
from src.core.queue_manager import JobContext


def available_video_codecs() -> Dict[str, List[str]]:
    """Return supported software and hardware encoders grouped by codec family."""
    encs = get_available_encoders()
    hw = detect_working_hw_encoders()

    families: Dict[str, List[str]] = {
        "h264": [],
        "hevc": [],
        "av1": [],
    }
    if "libx264" in encs:
        families["h264"].append("libx264")
    families["h264"].extend(hw.get("h264", []))

    if "libx265" in encs:
        families["hevc"].append("libx265")
    families["hevc"].extend(hw.get("hevc", []))

    for av1_sw in ("libsvtav1", "libaom-av1", "librav1e"):
        if av1_sw in encs:
            families["av1"].append(av1_sw)
    families["av1"].extend(hw.get("av1", []))
    return families


def _container_video_audio_args(
    output_path: str,
    crf: int = 20,
    preset: str = "fast",
    audio_codec: str = "copy",
) -> List[str]:
    """Return container-compatible video/audio encoding args for general video transforms."""
    ext = Path(output_path).suffix.lower()
    if ext == ".webm":
        return ["-c:v", "libvpx-vp9", "-crf", str(crf), "-b:v", "0", "-pix_fmt", "yuv420p", "-c:a", "libopus", "-b:a", "128k"]
    if ext == ".ogv":
        return ["-c:v", "libtheora", "-q:v", "7", "-c:a", "libvorbis", "-q:a", "4"]
    ac_args = ["-c:a", "copy"] if audio_codec == "copy" else ["-c:a", audio_codec, "-b:a", "192k"]
    return ["-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-pix_fmt", "yuv420p", *ac_args]


def _lossless_audio_codec(output_ext: str, info) -> str:
    """Choose a lossless or container-safe audio codec for true-lossless mode."""
    ext = output_ext.lower()
    pa = info.primary_audio or {}
    in_codec = (pa.get("codec_name") or "").lower()
    if ext == ".mkv":
        return "flac"
    if ext in (".mp4", ".mov", ".m4v"):
        return "copy" if in_codec in ("aac", "alac", "mp3") else "alac"
    if ext == ".avi":
        return "copy" if in_codec in ("pcm_s16le", "mp3") else "pcm_s16le"
    return "copy"


def estimate_compressed_size(
    duration: float,
    crf: int,
    codec_family: str,
    orig_size: int,
    audio_kbps: int = 128,
    scale_ratio: float = 1.0,
    orig_bitrate_bps: int = 0,
) -> Optional[int]:
    """Heuristic size estimate based on duration, CRF, codec efficiency, scale, and source bitrate."""
    if duration <= 0 or orig_size <= 0:
        return None
    # Reference bitrate: blend 1080p baseline with actual source bitrate when known
    src_kbps = (orig_bitrate_bps / 1000.0) if orig_bitrate_bps > 0 else (orig_size * 8.0) / (duration * 1000.0)
    ref_kbps = min(max(450.0, src_kbps * 0.9), 3600.0) * max(0.15, scale_ratio)
    codec_mult = {"h264": 1.0, "hevc": 0.68, "av1": 0.52}.get(codec_family, 1.0)
    crf_diff = crf - 23
    video_kbps = ref_kbps * codec_mult * (2.0 ** (-crf_diff / 6.0))
    total_kbps = max(64.0, video_kbps + audio_kbps)
    est = int((total_kbps * 1000 / 8.0) * duration)
    return min(orig_size * 3, max(10_000, est))


def compress_video(
    input_path: str,
    output_path: str,
    mode: str = "lossy",  # "lossy" | "visually_lossless" | "true_lossless"
    codec_family: str = "h264",  # "h264" | "hevc" | "av1" | "ffv1"
    crf: int = 23,
    preset: str = "medium",
    target_res: Optional[Tuple[int, int]] = None,  # (w, h) - never upscales
    target_fps: Optional[float] = None,  # None keeps original fps
    audio_bitrate: str = "128k",
    use_hw: bool = False,
    ctx: Optional[JobContext] = None,
) -> str:
    """Compress video with strict safety guarantees (no silent upscaling or FPS alteration)."""
    in_p = validate_input_file(input_path)
    in_size = in_p.stat().st_size
    info = probe_media(in_p)
    if not info.video_streams:
        raise ValueError("No video stream found in the selected file.")

    encs = get_available_encoders()
    hw = detect_working_hw_encoders()
    out_ext = Path(output_path).suffix.lower()

    args: List[str] = ["-i", str(in_p)]
    vf_filters: List[str] = []
    scaled_even = False

    # Never upscale automatically; match bounding box orientation for portrait vs landscape
    if target_res and info.width > 0 and info.height > 0:
        tw, th = target_res
        if (info.height > info.width) != (th > tw):
            tw, th = th, tw
        if tw < info.width or th < info.height:
            # Preserve aspect ratio & ensure even dimensions for YUV420p
            vf_filters.append(
                f"scale='min({tw},iw)':'min({th},ih)':force_original_aspect_ratio=decrease,"
                "scale=trunc(iw/2)*2:trunc(ih/2)*2"
            )
            scaled_even = True

    if target_fps and target_fps > 0 and (info.fps <= 0 or target_fps < info.fps):
        vf_filters.append(f"fps={target_fps:g}")

    if mode == "true_lossless":
        used_hw = False
        # Genuinely mathematically lossless encoding
        if codec_family == "hevc" and "libx265" in encs:
            args.extend(["-c:v", "libx265", "-x265-params", "lossless=1", "-preset", preset])
        elif codec_family == "av1" and "libaom-av1" in encs:
            args.extend(["-c:v", "libaom-av1", "-lossless", "1", "-crf", "0", "-cpu-used", "4"])
        elif codec_family == "ffv1" and "ffv1" in encs:
            args.extend(["-c:v", "ffv1", "-level", "3"])
        else:
            args.extend(["-c:v", "libx264", "-crf", "0", "-preset", "veryslow" if preset == "slow" else preset])
        if info.audio_streams:
            args.extend(["-c:a", _lossless_audio_codec(out_ext, info)])
    else:
        # Visually Lossless or Lossy Compression
        if mode == "visually_lossless":
            eff_crf = 17 if codec_family == "h264" else (19 if codec_family == "hevc" else 22)
            eff_preset = "slow" if preset in ("medium", "fast") else preset
        else:
            eff_crf = crf
            eff_preset = preset

        selected_hw = None
        if use_hw and hw.get(codec_family):
            selected_hw = hw[codec_family][0]
        used_hw = bool(selected_hw)

        if not scaled_even:
            vf_filters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")

        if selected_hw:
            if "vaapi" in selected_hw:
                vaapi_dev = get_vaapi_device() or "/dev/dri/renderD128"
                args = [
                    "-vaapi_device", vaapi_dev,
                    "-i", str(in_p),
                ]
                vf_filters.append("format=nv12,hwupload")
                args.extend(["-c:v", selected_hw, "-qp", str(eff_crf)])
            elif "nvenc" in selected_hw:
                nv_preset = "p5"
                args.extend(["-c:v", selected_hw, "-preset", nv_preset, "-cq", str(eff_crf), "-pix_fmt", "yuv420p"])
            elif "qsv" in selected_hw:
                args.extend(["-c:v", selected_hw, "-global_quality", str(eff_crf), "-preset", "medium"])
            else:
                args.extend(["-c:v", selected_hw, "-pix_fmt", "yuv420p"])
        else:
            # Software fallback / CPU encoding
            used_hw = False
            if codec_family == "hevc" and "libx265" in encs:
                args.extend([
                    "-c:v", "libx265", "-crf", str(eff_crf), "-preset", eff_preset,
                    "-pix_fmt", "yuv420p", "-tag:v", "hvc1",
                ])
            elif codec_family == "av1":
                if "libsvtav1" in encs:
                    args.extend(["-c:v", "libsvtav1", "-crf", str(eff_crf), "-preset", "6", "-pix_fmt", "yuv420p"])
                elif "libaom-av1" in encs:
                    args.extend(["-c:v", "libaom-av1", "-crf", str(eff_crf), "-b:v", "0", "-cpu-used", "4", "-pix_fmt", "yuv420p"])
                else:
                    raise RuntimeError("No AV1 encoder (libsvtav1 or libaom-av1) found in local FFmpeg.")
            else:
                args.extend(["-c:v", "libx264", "-crf", str(eff_crf), "-preset", eff_preset, "-pix_fmt", "yuv420p"])

        if info.audio_streams:
            if out_ext == ".webm":
                args.extend(["-c:a", "libopus", "-b:a", audio_bitrate])
            else:
                args.extend(["-c:a", "aac", "-b:a", audio_bitrate])

    # Map primary video (excluding attached_pic cover art) and optional audio; strip subtitles/timecode data
    args.extend(["-map", "0:V:0", "-map", "0:a?", "-sn", "-dn"])

    if vf_filters:
        args.extend(["-vf", ",".join(vf_filters)])

    if out_ext in (".mp4", ".mov", ".m4v"):
        args.extend(["-movflags", "+faststart"])
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    try:
        proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    except RuntimeError as hw_err:
        if used_hw:
            logger.warning("Hardware encoding failed (%s); falling back to CPU encoding.", hw_err)
            return compress_video(
                input_path, output_path, mode, codec_family, crf, preset,
                target_res, target_fps, audio_bitrate, use_hw=False, ctx=ctx,
            )
        raise

    out_size = Path(output_path).stat().st_size
    pct = ((in_size - out_size) / in_size * 100.0) if in_size > 0 else 0.0
    return (
        f"{humanize.naturalsize(in_size, binary=True)} → "
        f"{humanize.naturalsize(out_size, binary=True)} ({pct:+.1f}%)"
    )


def cut_video(
    input_path: str,
    output_path: str,
    start_sec: float,
    end_sec: float,
    accurate_reencode: bool = False,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    if end_sec <= start_sec:
        raise ValueError("End time must be greater than start time.")
    dur = end_sec - start_sec

    if accurate_reencode:
        args = [
            "-ss", f"{start_sec:.3f}",
            "-i", input_path,
            "-t", f"{dur:.3f}",
            "-map", "0:V:0?", "-map", "0:a?", "-sn", "-dn",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        ]
        args.extend(_container_video_audio_args(output_path, crf=18, preset="fast", audio_codec="aac"))
        if Path(output_path).suffix.lower() in (".mp4", ".mov", ".m4v"):
            args.extend(["-movflags", "+faststart"])
        args.append(output_path)
    else:
        args = [
            "-ss", f"{start_sec:.3f}",
            "-i", input_path,
            "-t", f"{dur:.3f}",
            "-map", "0:V:0?", "-map", "0:a?", "-sn", "-dn",
            "-c", "copy", "-avoid_negative_ts", "make_zero",
            output_path,
        ]

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=dur, progress_cb=ctx.report if ctx else None)
    return f"Video cut saved -> {Path(output_path).name}"


def check_merge_compatibility(paths: List[str]) -> Tuple[bool, str]:
    """Inspect multiple clips to determine if stream-copy concat is safe or re-encoding is required."""
    if len(paths) < 2:
        return False, "Select at least 2 video clips."
    infos = [probe_media(p) for p in paths]
    ref_v = infos[0].primary_video or {}
    ref_res = (infos[0].width, infos[0].height)
    ref_codec = ref_v.get("codec_name")
    ref_fps = round(infos[0].fps, 2)

    mismatches = []
    for idx, inf in enumerate(infos[1:], start=2):
        pv = inf.primary_video or {}
        if (inf.width, inf.height) != ref_res:
            mismatches.append(f"Clip {idx} resolution {inf.width}x{inf.height} ≠ {ref_res[0]}x{ref_res[1]}")
        if pv.get("codec_name") != ref_codec:
            mismatches.append(f"Clip {idx} codec {pv.get('codec_name')} ≠ {ref_codec}")
        if abs(round(inf.fps, 2) - ref_fps) > 0.5:
            mismatches.append(f"Clip {idx} FPS {inf.fps:.2f} ≠ {ref_fps:.2f}")

    if mismatches:
        return False, "Mismatch detected (auto-normalize & re-encode recommended): " + "; ".join(mismatches[:3])
    return True, f"All {len(paths)} clips match ({ref_res[0]}x{ref_res[1]}, {ref_codec}, {ref_fps} fps). Fast copy supported!"


def merge_videos(
    paths: List[str],
    output_path: str,
    reencode_normalize: bool = True,
    target_width: int = 1920,
    target_height: int = 1080,
    ctx: Optional[JobContext] = None,
) -> str:
    if len(paths) < 2:
        raise ValueError("Select at least 2 videos to merge.")
    infos = [probe_media(p) for p in paths]
    total_dur = sum(i.duration for i in infos)

    if not reencode_normalize:
        with managed_temp_dir("vidmerge_") as tmp:
            list_file = tmp / "concat.txt"
            lines = []
            for p in paths:
                safe_p = str(Path(p).resolve()).replace("'", "'\\''")
                lines.append(f"file '{safe_p}'")
            list_file.write_text("\n".join(lines), encoding="utf-8")
            args = ["-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", output_path]
            proc = FFmpegProcess()
            if ctx:
                ctx.attach_process(proc)
            proc.run(args, duration=total_dur, progress_cb=ctx.report if ctx else None)
    else:
        # Normalize resolution, SAR, pixel format, and audio via filter_complex
        tw = target_width or (infos[0].width or 1280)
        th = target_height or (infos[0].height or 720)
        args: List[str] = []
        for p in paths:
            args.extend(["-i", p])

        filter_parts = []
        concat_tags = []
        has_all_audio = all(bool(i.audio_streams) for i in infos)
        for idx, _inf in enumerate(infos):
            filter_parts.append(
                f"[{idx}:v]scale={tw}:{th}:force_original_aspect_ratio=decrease,"
                f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{idx}]"
            )
            if has_all_audio:
                filter_parts.append(
                    f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]"
                )
                concat_tags.append(f"[v{idx}][a{idx}]")
            else:
                concat_tags.append(f"[v{idx}]")

        a_flag = 1 if has_all_audio else 0
        filter_parts.append(f"{''.join(concat_tags)}concat=n={len(paths)}:v=1:a={a_flag}[outv]{'[outa]' if a_flag else ''}")
        args.extend(["-filter_complex", ";".join(filter_parts), "-map", "[outv]"])
        if a_flag:
            args.extend(["-map", "[outa]", "-c:a", "aac", "-b:a", "192k"])
        args.extend(["-c:v", "libx264", "-crf", "20", "-preset", "fast", output_path])

        proc = FFmpegProcess()
        if ctx:
            ctx.attach_process(proc)
        proc.run(args, duration=total_dur, progress_cb=ctx.report if ctx else None)

    return f"Merged {len(paths)} videos -> {Path(output_path).name}"


def convert_video(
    input_path: str,
    output_path: str,
    vcodec: str = "libx264",
    acodec: str = "aac",
    crf: int = 22,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    info = probe_media(input_path)
    out_ext = Path(output_path).suffix.lower()
    args = ["-i", input_path, "-map", "0:V:0?", "-map", "0:a?", "-sn", "-dn"]

    if vcodec == "copy":
        args.extend(["-c:v", "copy"])
    elif vcodec == "libvpx-vp9":
        args.extend(["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libvpx-vp9", "-crf", str(crf), "-b:v", "0", "-pix_fmt", "yuv420p"])
    else:
        args.extend(["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", vcodec, "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p"])

    if info.audio_streams:
        if acodec == "copy":
            args.extend(["-c:a", "copy"])
        else:
            eff_ac = "libopus" if (out_ext == ".webm" and acodec not in ("libopus", "libvorbis")) else acodec
            args.extend(["-c:a", eff_ac, "-b:a", "192k"])

    if out_ext in (".mp4", ".mov", ".m4v"):
        args.extend(["-movflags", "+faststart"])
    args.append(output_path)
    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Converted -> {Path(output_path).name}"


def video_to_gif(
    input_path: str,
    output_path: str,
    start_sec: float,
    end_sec: float,
    width: int = 480,
    fps: int = 12,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    if end_sec <= start_sec:
        raise ValueError("End time must be greater than start time.")
    dur = end_sec - start_sec

    with managed_temp_dir("gif_") as tmp:
        palette = tmp / "palette.png"
        vf_base = f"fps={fps},scale={width}:-1:flags=lanczos"
        p1 = FFmpegProcess()
        if ctx:
            ctx.attach_process(p1)
        p1.run(
            ["-ss", f"{start_sec:.3f}", "-t", f"{dur:.3f}", "-i", input_path,
             "-vf", f"{vf_base},palettegen", str(palette)],
            duration=dur,
        )
        p2 = FFmpegProcess()
        if ctx:
            ctx.attach_process(p2)
        p2.run(
            ["-ss", f"{start_sec:.3f}", "-t", f"{dur:.3f}", "-i", input_path, "-i", str(palette),
             "-lavfi", f"{vf_base}[x];[x][1:v]paletteuse", output_path],
            duration=dur,
            progress_cb=ctx.report if ctx else None,
        )
    return f"Created GIF -> {Path(output_path).name}"


def rotate_flip_video(
    input_path: str,
    output_path: str,
    rotation_deg: int = 0,  # 0, 90, 180, 270
    flip_h: bool = False,
    flip_v: bool = False,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    info = probe_media(input_path)
    filters = []
    if rotation_deg == 90:
        filters.append("transpose=1")
    elif rotation_deg == 180:
        filters.append("transpose=1,transpose=1")
    elif rotation_deg == 270:
        filters.append("transpose=2")
    if flip_h:
        filters.append("hflip")
    if flip_v:
        filters.append("vflip")
    if not filters:
        raise ValueError("Choose at least one rotation or flip option.")

    filters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
    args = [
        "-i", input_path, "-map", "0:V:0?", "-map", "0:a?", "-sn", "-dn",
        "-vf", ",".join(filters),
    ]
    args.extend(_container_video_audio_args(output_path, crf=18, preset="fast"))
    args.append(output_path)
    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Rotated/Flipped -> {Path(output_path).name}"


def resize_video(
    input_path: str,
    output_path: str,
    width: int,
    height: int,
    keep_aspect: bool = True,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    info = probe_media(input_path)
    if keep_aspect:
        vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2"
    else:
        w_even = width - (width % 2)
        h_even = height - (height % 2)
        vf = f"scale={max(2, w_even)}:{max(2, h_even)}"

    args = [
        "-i", input_path, "-map", "0:V:0?", "-map", "0:a?", "-sn", "-dn",
        "-vf", vf,
    ]
    args.extend(_container_video_audio_args(output_path, crf=20, preset="fast"))
    args.append(output_path)
    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Resized -> {Path(output_path).name}"


def capture_screenshot(input_path: str, output_path: str, timestamp_sec: float) -> str:
    validate_input_file(input_path)
    proc = FFmpegProcess()
    proc.run(["-ss", f"{timestamp_sec:.3f}", "-i", input_path, "-frames:v", "1", "-q:v", "2", output_path])
    return f"Screenshot saved -> {Path(output_path).name}"


def generate_thumbnail_sheet(
    input_path: str,
    output_path: str,
    cols: int = 4,
    rows: int = 3,
    thumb_width: int = 320,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    info = probe_media(input_path)
    total_thumbs = max(1, cols * rows)
    dur = max(0.5, info.duration)
    fps_expr = f"{total_thumbs}/{dur:.4f}"
    vf = f"fps={fps_expr},scale={thumb_width}:-1,tile={cols}x{rows}"

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(["-i", input_path, "-vf", vf, "-frames:v", "1", output_path], duration=dur, progress_cb=ctx.report if ctx else None)
    return f"Thumbnail sheet ({cols}x{rows}) saved -> {Path(output_path).name}"


def extract_subtitles(video_path: str, output_path: str, stream_index: int = 0) -> str:
    validate_input_file(video_path)
    info = probe_media(video_path)
    if not info.subtitle_streams:
        raise RuntimeError("No embedded subtitle stream found in this video.")
    proc = FFmpegProcess()
    proc.run(["-i", video_path, "-map", f"0:s:{stream_index}", output_path])
    return f"Subtitles extracted -> {Path(output_path).name}"


def add_subtitles_to_video(
    video_path: str,
    subtitle_path: str,
    output_path: str,
    burn_in: bool = False,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(video_path)
    validate_input_file(subtitle_path)
    info = probe_media(video_path)

    if burn_in:
        esc_sub = str(Path(subtitle_path).resolve()).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        args = [
            "-i", video_path,
            "-map", "0:V:0?", "-map", "0:a?", "-sn", "-dn",
            "-vf", f"subtitles='{esc_sub}',scale=trunc(iw/2)*2:trunc(ih/2)*2",
        ]
        args.extend(_container_video_audio_args(output_path, crf=20, preset="fast"))
        args.append(output_path)
    else:
        sub_codec = "mov_text" if Path(output_path).suffix.lower() == ".mp4" else "srt"
        args = [
            "-i", video_path, "-i", subtitle_path,
            "-c", "copy", "-c:s", sub_codec, output_path,
        ]

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Subtitles added -> {Path(output_path).name}"


def convert_subtitle(sub_path: str, output_path: str) -> str:
    validate_input_file(sub_path)
    proc = FFmpegProcess()
    proc.run(["-i", sub_path, output_path])
    return f"Converted subtitle -> {Path(output_path).name}"


def watermark_video(
    video_path: str,
    output_path: str,
    text: str = "",
    image_path: str = "",
    position: str = "bottom-right",  # top-left, top-right, bottom-left, bottom-right, center
    opacity: float = 0.75,
    font_size: int = 32,
    image_scale_px: int = 160,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(video_path)
    info = probe_media(video_path)
    margin = 20

    pos_overlay = {
        "top-left": f"{margin}:{margin}",
        "top-right": f"W-w-{margin}:{margin}",
        "bottom-left": f"{margin}:H-h-{margin}",
        "bottom-right": f"W-w-{margin}:H-h-{margin}",
        "center": "(W-w)/2:(H-h)/2",
    }.get(position, f"W-w-{margin}:H-h-{margin}")

    pos_text = {
        "top-left": f"x={margin}:y={margin}",
        "top-right": f"x=w-tw-{margin}:y={margin}",
        "bottom-left": f"x={margin}:y=h-th-{margin}",
        "bottom-right": f"x=w-tw-{margin}:y=h-th-{margin}",
        "center": "x=(w-tw)/2:y=(h-th)/2",
    }.get(position, f"x=w-tw-{margin}:y=h-th-{margin}")

    if image_path:
        validate_input_file(image_path)
        fc = (
            f"[1:v]scale={image_scale_px}:-1,format=rgba,"
            f"colorchannelmixer=aa={opacity:.2f}[wm];"
            f"[0:v]scale=trunc(iw/2)*2:trunc(ih/2)*2[base];"
            f"[base][wm]overlay={pos_overlay}[outv]"
        )
        args = [
            "-i", video_path, "-i", image_path,
            "-filter_complex", fc, "-map", "[outv]", "-map", "0:a?",
        ]
        args.extend(_container_video_audio_args(output_path, crf=20, preset="fast"))
        args.append(output_path)
    elif text.strip():
        safe_txt = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
        vf = (
            f"scale=trunc(iw/2)*2:trunc(ih/2)*2,"
            f"drawtext=text='{safe_txt}':fontsize={font_size}:"
            f"fontcolor=white@{opacity:.2f}:{pos_text}:shadowcolor=black@0.5:shadowx=2:shadowy=2"
        )
        args = [
            "-i", video_path, "-map", "0:V:0?", "-map", "0:a?", "-sn", "-dn",
            "-vf", vf,
        ]
        args.extend(_container_video_audio_args(output_path, crf=20, preset="fast"))
        args.append(output_path)
    else:
        raise ValueError("Provide watermark text or select a watermark image.")

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Watermarked -> {Path(output_path).name}"
