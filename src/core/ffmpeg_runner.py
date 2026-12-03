"""FFmpeg and FFprobe runner with real-time progress parsing and hardware acceleration detection."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional

import psutil

from src.core.logger import logger
from src.core.platform_utils import get_subprocess_creationflags
from src.core.settings import Settings


@dataclass
class MediaInfo:
    path: str
    format_name: str
    duration: float
    size_bytes: int
    bit_rate: int
    video_streams: List[Dict]
    audio_streams: List[Dict]
    subtitle_streams: List[Dict]
    tags: Dict[str, str]
    raw: Dict

    @property
    def primary_video(self) -> Optional[Dict]:
        return self.video_streams[0] if self.video_streams else None

    @property
    def primary_audio(self) -> Optional[Dict]:
        return self.audio_streams[0] if self.audio_streams else None

    @property
    def width(self) -> int:
        v = self.primary_video
        return int(v.get("width", 0)) if v else 0

    @property
    def height(self) -> int:
        v = self.primary_video
        return int(v.get("height", 0)) if v else 0

    @property
    def fps(self) -> float:
        v = self.primary_video
        if not v:
            return 0.0
        rate = v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1"
        try:
            num, den = rate.split("/")
            den_f = float(den)
            return float(num) / den_f if den_f > 0 else 0.0
        except Exception:
            return 0.0


def probe_media(path: str | Path) -> MediaInfo:
    """Run ffprobe and parse streams, format, duration, and tags."""
    p = str(path)
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        p,
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=get_subprocess_creationflags(),
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {p}: {res.stderr.strip() or 'Unknown error'}")
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid ffprobe output for {p}: {exc}") from exc

    fmt = data.get("format", {})
    streams = data.get("streams", [])
    video_streams = [s for s in streams if s.get("codec_type") == "video" and s.get("codec_name") != "mjpeg"]
    # Keep attached_pic separate; if no non-mjpeg video stream, check if it's truly video
    if not video_streams:
        video_streams = [
            s for s in streams
            if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
        ]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    sub_streams = [s for s in streams if s.get("codec_type") == "subtitle"]

    duration = 0.0
    try:
        duration = float(fmt.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration <= 0.0:
        for st in streams:
            try:
                sd = float(st.get("duration") or 0.0)
                if sd > duration:
                    duration = sd
            except (TypeError, ValueError):
                pass

    size_bytes = 0
    try:
        size_bytes = int(fmt.get("size") or os.path.getsize(p))
    except Exception:
        pass

    bit_rate = 0
    try:
        bit_rate = int(fmt.get("bit_rate") or 0)
    except (TypeError, ValueError):
        pass

    return MediaInfo(
        path=p,
        format_name=fmt.get("format_name", ""),
        duration=duration,
        size_bytes=size_bytes,
        bit_rate=bit_rate,
        video_streams=video_streams,
        audio_streams=audio_streams,
        subtitle_streams=sub_streams,
        tags=fmt.get("tags", {}),
        raw=data,
    )


_ENCODER_CACHE: Optional[set] = None
_HW_ENCODER_CACHE: Optional[Dict[str, List[str]]] = None


def get_vaapi_device() -> Optional[str]:
    """Return the first readable/writable /dev/dri/renderD* node, if any."""
    dri = Path("/dev/dri")
    if not dri.exists():
        return None
    for node in sorted(dri.glob("renderD*")):
        if os.access(node, os.R_OK | os.W_OK):
            return str(node)
    return None


def _probe_hw_encoder(enc_name: str, vaapi_dev: Optional[str] = None) -> bool:
    """Verify with a tiny 1-frame null encode that a candidate HW encoder actually works."""
    if "vaapi" in enc_name:
        if not vaapi_dev:
            return False
        cmd = [
            "ffmpeg", "-hide_banner", "-v", "error",
            "-vaapi_device", vaapi_dev,
            "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
            "-vf", "format=nv12,hwupload",
            "-frames:v", "1", "-c:v", enc_name, "-f", "null", "-",
        ]
    else:
        cmd = [
            "ffmpeg", "-hide_banner", "-v", "error",
            "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
            "-frames:v", "1", "-c:v", enc_name, "-f", "null", "-",
        ]
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=get_subprocess_creationflags(),
        )
        return res.returncode == 0
    except Exception:
        return False


def get_available_encoders() -> set:
    """Return the set of encoder names supported by local ffmpeg."""
    global _ENCODER_CACHE
    if _ENCODER_CACHE is not None:
        return _ENCODER_CACHE
    encoders = set()
    try:
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=get_subprocess_creationflags(),
        )
        for line in res.stdout.splitlines():
            m = re.match(r"^\s*[VAS\.]{6}\s+(\S+)", line)
            if m:
                encoders.add(m.group(1))
    except Exception as exc:
        logger.warning("Failed to query ffmpeg encoders: %s", exc)
    _ENCODER_CACHE = encoders
    return encoders


def detect_working_hw_encoders() -> Dict[str, List[str]]:
    """
    Detect hardware encoders actually usable on this machine by probing a tiny 1-frame encode
    for drivers present on the system (cached for the session).
    """
    global _HW_ENCODER_CACHE
    if _HW_ENCODER_CACHE is not None:
        return {k: list(v) for k, v in _HW_ENCODER_CACHE.items()}

    encoders = get_available_encoders()
    result: Dict[str, List[str]] = {"h264": [], "hevc": [], "av1": []}
    candidates: Dict[str, List[str]] = {"h264": [], "hevc": [], "av1": []}
    vaapi_dev: Optional[str] = None

    if sys.platform == "win32":
        sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        has_nvidia = (sys32 / "nvcuda.dll").exists() or bool(shutil.which("nvidia-smi"))
        if has_nvidia:
            candidates["h264"].append("h264_nvenc")
            candidates["hevc"].append("hevc_nvenc")
            candidates["av1"].append("av1_nvenc")
        if (sys32 / "amfrt64.dll").exists():
            candidates["h264"].append("h264_amf")
            candidates["hevc"].append("hevc_amf")
        if (sys32 / "libmfxhw64.dll").exists():
            candidates["h264"].append("h264_qsv")
            candidates["hevc"].append("hevc_qsv")
    else:
        vaapi_dev = get_vaapi_device()
        has_nvidia = Path("/dev/nvidia0").exists() or Path("/dev/nvidiactl").exists()
        if has_nvidia:
            candidates["h264"].append("h264_nvenc")
            candidates["hevc"].append("hevc_nvenc")
            candidates["av1"].append("av1_nvenc")
        if vaapi_dev:
            candidates["h264"].extend(["h264_vaapi", "h264_qsv"])
            candidates["hevc"].extend(["hevc_vaapi", "hevc_qsv"])
            candidates["av1"].append("av1_vaapi")

    for fam, enc_list in candidates.items():
        for enc in enc_list:
            if enc in encoders and _probe_hw_encoder(enc, vaapi_dev=vaapi_dev):
                result[fam].append(enc)

    _HW_ENCODER_CACHE = result
    return {k: list(v) for k, v in result.items()}


class FFmpegProcess:
    """
    Wrapper around an FFmpeg subprocess supporting progress callbacks,
    pause/resume (SIGSTOP/SIGCONT), and clean cancellation.
    """

    def __init__(self):
        self._proc: Optional[subprocess.Popen] = None
        self._cancelled = False
        self._paused = False
        self._lock = threading.Lock()

    def run(
        self,
        args: List[str],
        duration: float = 0.0,
        progress_cb: Optional[Callable[[float, str, str], None]] = None,
        overwrite: bool = True,
    ) -> int:
        """
        Execute ffmpeg with `args` (excluding 'ffmpeg' itself).
        `progress_cb(percent: 0..100, speed: str, eta: str)` is called periodically.
        Raises RuntimeError on failure or cancellation.
        """
        threads = Settings().get_int("cpu_threads", os.cpu_count() or 4)
        cmd = ["ffmpeg", "-hide_banner", "-y" if overwrite else "-n", "-threads", str(threads)]
        cmd.extend(args)
        cmd.extend(["-progress", "pipe:1", "-nostats"])

        logger.info("Running FFmpeg: %s", " ".join(cmd))
        stderr_lines: List[str] = []

        with self._lock:
            self._cancelled = False
            self._paused = False
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                creationflags=get_subprocess_creationflags(),
            )

        def _read_stderr():
            assert self._proc and self._proc.stderr
            for line in self._proc.stderr:
                stderr_lines.append(line.rstrip())
                if len(stderr_lines) > 200:
                    stderr_lines.pop(0)

        err_thread = threading.Thread(target=_read_stderr, daemon=True)
        err_thread.start()

        out_time_us = 0
        speed_str = ""
        start_wall = time.monotonic()

        assert self._proc and self._proc.stdout
        try:
            for raw_line in self._proc.stdout:
                if self._cancelled:
                    break
                line = raw_line.strip()
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k == "out_time_us":
                    try:
                        out_time_us = int(v)
                    except ValueError:
                        pass
                elif k == "speed":
                    speed_str = v.strip()
                elif k == "progress":
                    pct = 0.0
                    eta_str = "--:--"
                    if duration > 0 and out_time_us > 0:
                        elapsed_media = out_time_us / 1_000_000.0
                        pct = min(99.5, max(0.0, (elapsed_media / duration) * 100.0))
                        # Estimate ETA
                        wall_elapsed = time.monotonic() - start_wall
                        if pct > 1.0 and wall_elapsed > 0.5:
                            rem = wall_elapsed * (100.0 - pct) / pct
                            eta_str = _format_eta(rem)
                    if v == "end":
                        pct = 100.0
                        eta_str = "00:00"
                    if progress_cb:
                        progress_cb(pct, speed_str or "—", eta_str)
        finally:
            rc = self._proc.wait()
            err_thread.join(timeout=2)

        if self._cancelled:
            raise InterruptedError("Operation cancelled by user.")

        if rc != 0:
            tail = "\n".join(stderr_lines[-12:])
            logger.error("FFmpeg failed (rc=%d):\n%s", rc, tail)
            raise RuntimeError(f"FFmpeg error (exit code {rc}):\n{tail}")

        if progress_cb:
            progress_cb(100.0, speed_str or "Done", "00:00")
        return rc

    def pause(self):
        with self._lock:
            if self._proc and self._proc.poll() is None and not self._paused:
                if hasattr(signal, "SIGSTOP"):
                    os.kill(self._proc.pid, signal.SIGSTOP)
                else:
                    psutil.Process(self._proc.pid).suspend()
                self._paused = True

    def resume(self):
        with self._lock:
            if self._proc and self._proc.poll() is None and self._paused:
                if hasattr(signal, "SIGCONT"):
                    os.kill(self._proc.pid, signal.SIGCONT)
                else:
                    psutil.Process(self._proc.pid).resume()
                self._paused = False

    def cancel(self):
        with self._lock:
            self._cancelled = True
            if self._proc and self._proc.poll() is None:
                if self._paused:
                    try:
                        if hasattr(signal, "SIGCONT"):
                            os.kill(self._proc.pid, signal.SIGCONT)
                        else:
                            psutil.Process(self._proc.pid).resume()
                    except (ProcessLookupError, psutil.NoSuchProcess):
                        pass
                    self._paused = False
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                except Exception:
                    pass


def _format_eta(seconds: float) -> str:
    s = max(0, int(seconds))
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"
