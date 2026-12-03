"""Audio processing engine powered by FFmpeg, FFprobe, Mutagen, and SoundDevice."""

import re
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import humanize
import mutagen
from mutagen.easyid3 import EasyID3
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TALB, TCON, TDRC, TIT2, TPE1
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggvorbis import OggVorbis
import numpy as np

from src.core.ffmpeg_runner import FFmpegProcess, probe_media
from src.core.file_safety import validate_input_file
from src.core.logger import logger
from src.core.platform_utils import get_subprocess_creationflags
from src.core.queue_manager import JobContext


@dataclass
class AudioMetadata:
    title: str = ""
    artist: str = ""
    album: str = ""
    year: str = ""
    genre: str = ""
    duration: float = 0.0
    bitrate: int = 0
    sample_rate: int = 0
    channels: int = 0
    codec: str = ""
    cover_bytes: Optional[bytes] = None
    cover_mime: str = "image/jpeg"


def compute_waveform_peaks(path: str | Path, num_points: int = 360) -> List[float]:
    """
    Stream mono 8kHz PCM via FFmpeg and compute normalized peak amplitudes (0.0..1.0)
    without loading the whole decoded audio file into memory.
    """
    validate_input_file(path)
    info = probe_media(path)
    if not info.audio_streams:
        raise ValueError("No audio stream found in the selected file.")
    duration = max(info.duration, 0.1)
    sample_rate = 4000
    total_samples_est = max(1, int(duration * sample_rate))
    chunk_samples = max(1, total_samples_est // num_points)

    cmd = [
        "ffmpeg", "-hide_banner", "-v", "error",
        "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-f", "s16le", "pipe:1",
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=get_subprocess_creationflags(),
    )
    peaks: List[float] = []
    bytes_per_chunk = chunk_samples * 2  # int16
    assert proc.stdout is not None
    try:
        while True:
            buf = proc.stdout.read(bytes_per_chunk)
            if not buf:
                break
            # ensure even byte length
            usable = len(buf) - (len(buf) % 2)
            if usable <= 0:
                continue
            arr = np.frombuffer(buf[:usable], dtype=np.int16)
            peak = float(np.max(np.abs(arr))) / 32768.0
            peaks.append(min(1.0, peak))
    finally:
        if proc.stderr:
            try:
                proc.stderr.read()
            except Exception:
                pass
        proc.wait()

    if not peaks:
        return [0.0] * num_points
    # Resample list to exact num_points
    arr_p = np.interp(
        np.linspace(0, len(peaks) - 1, num_points),
        np.arange(len(peaks)),
        np.array(peaks, dtype=np.float32),
    )
    return arr_p.tolist()


def _audio_codec_args(fmt: str, bitrate: str = "192k", sample_rate: Optional[int] = None, channels: Optional[int] = None) -> List[str]:
    fmt = fmt.lower().lstrip(".")
    args: List[str] = []
    codec_map = {
        "mp3": ["-c:a", "libmp3lame", "-b:a", bitrate],
        "aac": ["-c:a", "aac", "-b:a", bitrate],
        "m4a": ["-c:a", "aac", "-b:a", bitrate],
        "ogg": ["-c:a", "libvorbis", "-b:a", bitrate],
        "opus": ["-c:a", "libopus", "-b:a", bitrate],
        "flac": ["-c:a", "flac"],
        "wav": ["-c:a", "pcm_s16le"],
    }
    args.extend(codec_map.get(fmt, ["-b:a", bitrate]))
    if sample_rate:
        args.extend(["-ar", str(sample_rate)])
    if channels:
        args.extend(["-ac", str(channels)])
    return args


def cut_audio(
    input_path: str,
    output_path: str,
    start_sec: float,
    end_sec: float,
    output_format: Optional[str] = None,
    stream_copy: bool = False,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    if end_sec <= start_sec:
        raise ValueError("End time must be greater than start time.")
    dur = end_sec - start_sec
    fmt = (output_format or Path(output_path).suffix.lstrip(".")).lower()

    args = ["-ss", f"{start_sec:.3f}", "-to", f"{end_sec:.3f}", "-i", input_path, "-vn"]
    if stream_copy and fmt == Path(input_path).suffix.lstrip(".").lower():
        args.extend(["-c:a", "copy"])
    else:
        args.extend(_audio_codec_args(fmt))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=dur, progress_cb=ctx.report if ctx else None)
    return f"Cut saved to {Path(output_path).name}"


def trim_remove_middle_audio(
    input_path: str,
    output_path: str,
    remove_start_sec: float,
    remove_end_sec: float,
    ctx: Optional[JobContext] = None,
) -> str:
    """Remove an unwanted middle section [remove_start_sec, remove_end_sec] with millisecond precision."""
    validate_input_file(input_path)
    info = probe_media(input_path)
    if remove_end_sec <= remove_start_sec:
        raise ValueError("Removal end time must be greater than start time.")
    if remove_start_sec <= 0.001 and remove_end_sec >= info.duration - 0.001:
        raise ValueError("Cannot remove the entire audio file.")

    fmt = Path(output_path).suffix.lstrip(".").lower()
    if remove_start_sec <= 0.001:
        return cut_audio(input_path, output_path, remove_end_sec, info.duration, fmt, False, ctx)
    if remove_end_sec >= info.duration - 0.001:
        return cut_audio(input_path, output_path, 0.0, remove_start_sec, fmt, False, ctx)

    fc = (
        f"[0:a]atrim=start=0:end={remove_start_sec:.3f},asetpts=PTS-STARTPTS[a0];"
        f"[0:a]atrim=start={remove_end_sec:.3f},asetpts=PTS-STARTPTS[a1];"
        f"[a0][a1]concat=n=2:v=0:a=1[out]"
    )
    args = ["-i", input_path, "-filter_complex", fc, "-map", "[out]"]
    args.extend(_audio_codec_args(fmt))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    kept_dur = max(0.1, info.duration - (remove_end_sec - remove_start_sec))
    proc.run(args, duration=kept_dur, progress_cb=ctx.report if ctx else None)
    return f"Removed section {remove_start_sec:.3f}s–{remove_end_sec:.3f}s -> {Path(output_path).name}"


def compress_audio(
    input_path: str,
    output_path: str,
    output_format: str = "mp3",
    bitrate: str = "128k",
    sample_rate: Optional[int] = None,
    channels: Optional[int] = None,
    ctx: Optional[JobContext] = None,
) -> str:
    p = validate_input_file(input_path)
    in_size = p.stat().st_size
    info = probe_media(input_path)

    args = ["-i", input_path, "-vn"]
    args.extend(_audio_codec_args(output_format, bitrate, sample_rate, channels))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)

    out_size = Path(output_path).stat().st_size
    saved_pct = ((in_size - out_size) / in_size * 100.0) if in_size > 0 else 0.0
    return (
        f"{humanize.naturalsize(in_size, binary=True)} → "
        f"{humanize.naturalsize(out_size, binary=True)} ({saved_pct:+.1f}%)"
    )


def convert_audio(
    input_path: str,
    output_path: str,
    output_format: str,
    bitrate: str = "192k",
    sample_rate: Optional[int] = None,
    channels: Optional[int] = None,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    info = probe_media(input_path)
    args = ["-i", input_path, "-vn"]
    args.extend(_audio_codec_args(output_format, bitrate, sample_rate, channels))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Converted to {output_format.upper()}: {Path(output_path).name}"


def merge_audio(
    input_paths: List[str],
    output_path: str,
    silence_sec: float = 0.0,
    output_format: str = "mp3",
    bitrate: str = "192k",
    ctx: Optional[JobContext] = None,
) -> str:
    if len(input_paths) < 2:
        raise ValueError("Select at least 2 audio files to merge.")
    total_dur = 0.0
    for p in input_paths:
        validate_input_file(p)
        total_dur += probe_media(p).duration

    args: List[str] = []
    for p in input_paths:
        args.extend(["-i", p])

    n = len(input_paths)
    filter_parts: List[str] = []
    concat_inputs: List[str] = []

    if silence_sec > 0.01:
        total_dur += silence_sec * (n - 1)
        for idx in range(n):
            filter_parts.append(f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]")
            concat_inputs.append(f"[a{idx}]")
            if idx < n - 1:
                filter_parts.append(
                    f"aevalsrc=0:channel_layout=stereo:sample_rate=44100:duration={silence_sec:.3f}[s{idx}]"
                )
                concat_inputs.append(f"[s{idx}]")
        seg_count = len(concat_inputs)
    else:
        for idx in range(n):
            filter_parts.append(f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]")
            concat_inputs.append(f"[a{idx}]")
        seg_count = n

    filter_parts.append(f"{''.join(concat_inputs)}concat=n={seg_count}:v=0:a=1[out]")
    args.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]"])
    args.extend(_audio_codec_args(output_format, bitrate))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=total_dur, progress_cb=ctx.report if ctx else None)
    return f"Merged {n} tracks -> {Path(output_path).name}"


def extract_audio_from_video(
    video_path: str,
    output_path: str,
    preserve_original: bool = True,
    target_format: str = "mp3",
    bitrate: str = "192k",
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(video_path)
    info = probe_media(video_path)
    if not info.audio_streams:
        raise RuntimeError("The selected video does not contain an audio stream.")

    args = ["-i", video_path, "-vn"]
    if preserve_original:
        args.extend(["-c:a", "copy"])
    else:
        args.extend(_audio_codec_args(target_format, bitrate))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Extracted audio -> {Path(output_path).name}"


def normalize_audio(
    input_path: str,
    output_path: str,
    mode: str = "lufs",
    target_lufs: float = -16.0,
    target_peak_db: float = -1.0,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    info = probe_media(input_path)
    fmt = Path(output_path).suffix.lstrip(".").lower()

    if mode == "lufs":
        args = [
            "-i", input_path, "-vn",
            "-af", f"loudnorm=I={target_lufs:.1f}:TP={target_peak_db:.1f}:LRA=11",
        ]
    else:
        # Peak normalization: detect max_volume first
        det = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", input_path, "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True, timeout=120,
            creationflags=get_subprocess_creationflags(),
        )
        m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", det.stderr)
        max_vol = float(m.group(1)) if m else 0.0
        gain = target_peak_db - max_vol
        args = ["-i", input_path, "-vn", "-af", f"volume={gain:.2f}dB"]

    args.extend(_audio_codec_args(fmt))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Normalized ({mode.upper()}) -> {Path(output_path).name}"


def change_audio_speed(
    input_path: str,
    output_path: str,
    speed: float,
    preserve_pitch: bool = True,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    if not (0.25 <= speed <= 4.0):
        raise ValueError("Speed must be between 0.25x and 4.0x.")
    info = probe_media(input_path)
    fmt = Path(output_path).suffix.lstrip(".").lower()

    if preserve_pitch:
        # atempo supports 0.5..2.0 per stage; chain filters for wider range
        factors = []
        rem = speed
        while rem > 2.0:
            factors.append(2.0)
            rem /= 2.0
        while rem < 0.5:
            factors.append(0.5)
            rem /= 0.5
        factors.append(rem)
        af = ",".join(f"atempo={f:.4f}" for f in factors)
    else:
        sr = int(info.primary_audio.get("sample_rate", 44100)) if info.primary_audio else 44100
        af = f"asetrate={int(sr * speed)},aresample={sr}"

    args = ["-i", input_path, "-vn", "-af", af]
    args.extend(_audio_codec_args(fmt))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    expected_dur = info.duration / speed if info.duration > 0 else 0.0
    proc.run(args, duration=expected_dur, progress_cb=ctx.report if ctx else None)
    return f"Speed {speed:.2f}x ({'pitch preserved' if preserve_pitch else 'pitch shifted'}) -> {Path(output_path).name}"


def remove_silence(
    input_path: str,
    output_path: str,
    threshold_db: float = -40.0,
    min_silence_sec: float = 0.5,
    ctx: Optional[JobContext] = None,
) -> str:
    validate_input_file(input_path)
    info = probe_media(input_path)
    fmt = Path(output_path).suffix.lstrip(".").lower()

    af = (
        f"silenceremove=start_periods=1:start_duration=0.1:start_threshold={threshold_db:.1f}dB:"
        f"stop_periods=-1:stop_duration={min_silence_sec:.2f}:stop_threshold={threshold_db:.1f}dB"
    )
    args = ["-i", input_path, "-vn", "-af", af]
    args.extend(_audio_codec_args(fmt))
    args.append(output_path)

    proc = FFmpegProcess()
    if ctx:
        ctx.attach_process(proc)
    proc.run(args, duration=info.duration, progress_cb=ctx.report if ctx else None)
    return f"Silence removed -> {Path(output_path).name}"


def read_audio_metadata(path: str) -> AudioMetadata:
    validate_input_file(path)
    info = probe_media(path)
    pa = info.primary_audio or {}
    meta = AudioMetadata(
        duration=info.duration,
        bitrate=int(pa.get("bit_rate") or info.bit_rate or 0),
        sample_rate=int(pa.get("sample_rate") or 0),
        channels=int(pa.get("channels") or 0),
        codec=pa.get("codec_name", ""),
    )

    m = mutagen.File(path)
    if m is None:
        return meta

    if isinstance(m, MP3) or path.lower().endswith(".mp3"):
        try:
            tags = EasyID3(path)
            meta.title = (tags.get("title") or [""])[0]
            meta.artist = (tags.get("artist") or [""])[0]
            meta.album = (tags.get("album") or [""])[0]
            meta.year = (tags.get("date") or [""])[0]
            meta.genre = (tags.get("genre") or [""])[0]
        except Exception:
            pass
        try:
            id3 = ID3(path)
            for frame in id3.getall("APIC"):
                meta.cover_bytes = frame.data
                meta.cover_mime = frame.mime
                break
        except Exception:
            pass
    elif isinstance(m, FLAC):
        meta.title = (m.get("title") or [""])[0]
        meta.artist = (m.get("artist") or [""])[0]
        meta.album = (m.get("album") or [""])[0]
        meta.year = (m.get("date") or [""])[0]
        meta.genre = (m.get("genre") or [""])[0]
        if m.pictures:
            meta.cover_bytes = m.pictures[0].data
            meta.cover_mime = m.pictures[0].mime
    elif isinstance(m, MP4):
        meta.title = (m.get("\xa9nam") or [""])[0]
        meta.artist = (m.get("\xa9ART") or [""])[0]
        meta.album = (m.get("\xa9alb") or [""])[0]
        meta.year = (m.get("\xa9day") or [""])[0]
        meta.genre = (m.get("\xa9gen") or [""])[0]
        covr = m.get("covr")
        if covr:
            meta.cover_bytes = bytes(covr[0])
    else:
        # Generic fallback via mutagen tags / ffprobe tags
        for k, attr in [("title", "title"), ("artist", "artist"), ("album", "album"), ("date", "year"), ("genre", "genre")]:
            val = m.get(k) or info.tags.get(k) or info.tags.get(k.upper())
            if isinstance(val, list):
                val = val[0]
            if val:
                setattr(meta, attr, str(val))
    return meta


def write_audio_metadata(
    path: str,
    title: str,
    artist: str,
    album: str,
    year: str,
    genre: str,
    cover_path: Optional[str] = None,
):
    """Write metadata directly to supported audio file formats (MP3, FLAC, M4A/MP4, OGG)."""
    validate_input_file(path)
    ext = Path(path).suffix.lower()

    cover_data: Optional[bytes] = None
    cover_mime = "image/jpeg"
    if cover_path:
        cp = validate_input_file(cover_path)
        cover_data = cp.read_bytes()
        if cp.suffix.lower() == ".png":
            cover_mime = "image/png"

    if ext == ".mp3":
        try:
            id3 = ID3(path)
        except Exception:
            id3 = ID3()
        id3.delall("TIT2")
        id3.delall("TPE1")
        id3.delall("TALB")
        id3.delall("TDRC")
        id3.delall("TCON")
        if title:
            id3.add(TIT2(encoding=3, text=title))
        if artist:
            id3.add(TPE1(encoding=3, text=artist))
        if album:
            id3.add(TALB(encoding=3, text=album))
        if year:
            id3.add(TDRC(encoding=3, text=year))
        if genre:
            id3.add(TCON(encoding=3, text=genre))
        if cover_data:
            id3.delall("APIC")
            id3.add(APIC(encoding=3, mime=cover_mime, type=3, desc="Cover", data=cover_data))
        id3.save(path)
    elif ext == ".flac":
        audio = FLAC(path)
        for tag_k, val in [("title", title), ("artist", artist), ("album", album), ("date", year), ("genre", genre)]:
            if val:
                audio[tag_k] = val
            else:
                audio.pop(tag_k, None)
        if cover_data:
            pic = Picture()
            pic.type = 3
            pic.mime = cover_mime
            pic.data = cover_data
            audio.clear_pictures()
            audio.add_picture(pic)
        audio.save()
    elif ext in (".m4a", ".mp4"):
        audio = MP4(path)
        audio["\xa9nam"] = [title] if title else []
        audio["\xa9ART"] = [artist] if artist else []
        audio["\xa9alb"] = [album] if album else []
        audio["\xa9day"] = [year] if year else []
        audio["\xa9gen"] = [genre] if genre else []
        if cover_data:
            fmt = MP4Cover.FORMAT_PNG if cover_mime == "image/png" else MP4Cover.FORMAT_JPEG
            audio["covr"] = [MP4Cover(cover_data, imageformat=fmt)]
        audio.save()
    elif ext == ".ogg":
        audio = OggVorbis(path)
        for tag_k, val in [("title", title), ("artist", artist), ("album", album), ("date", year), ("genre", genre)]:
            if val:
                audio[tag_k] = [val]
            else:
                audio.pop(tag_k, None)
        audio.save()
    else:
        raise ValueError(f"Direct metadata editing is supported for MP3, FLAC, M4A, and OGG (got {ext}).")


def list_input_devices() -> List[Tuple[int, str]]:
    """Return list of (device_index, device_name) for microphone recording."""
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        return [
            (idx, d["name"])
            for idx, d in enumerate(devices)
            if d.get("max_input_channels", 0) > 0
        ]
    except Exception as exc:
        logger.warning("Could not query audio input devices: %s", exc)
        return []


class MicrophoneRecorder:
    """Streaming microphone recorder writing directly to disk via soundfile."""

    def __init__(self):
        self._stream = None
        self._sf = None
        self._recording = False
        self._start_time = 0.0
        self._level = 0.0
        self._lock = threading.Lock()
        self._out_path = ""

    def start(self, output_path: str, device_index: Optional[int] = None, sample_rate: Optional[int] = None):
        import sounddevice as sd
        import soundfile as sf

        if sample_rate is None:
            try:
                dev_info = sd.query_devices(device_index, kind="input")
                sample_rate = int(dev_info.get("default_samplerate") or 44100)
            except Exception:
                sample_rate = 44100

        self._out_path = output_path
        self._sf = sf.SoundFile(output_path, mode="w", samplerate=sample_rate, channels=1, subtype="PCM_16")
        self._recording = True
        self._start_time = time.monotonic()

        def _cb(indata, frames, time_info, status):
            rms = float(np.sqrt(np.mean(indata ** 2)))
            with self._lock:
                if self._recording and self._sf is not None:
                    self._sf.write(indata)
                    self._level = min(1.0, rms * 5.0)

        try:
            self._stream = sd.InputStream(
                samplerate=sample_rate,
                device=device_index,
                channels=1,
                dtype="float32",
                callback=_cb,
            )
            self._stream.start()
        except Exception:
            self.stop()
            raise

    def stop(self) -> str:
        with self._lock:
            self._recording = False
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None
        with self._lock:
            if self._sf:
                try:
                    self._sf.close()
                finally:
                    self._sf = None
            self._level = 0.0
        return self._out_path

    def elapsed(self) -> float:
        return (time.monotonic() - self._start_time) if self._recording else 0.0

    def level(self) -> float:
        with self._lock:
            return self._level
