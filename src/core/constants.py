"""Application-wide constants."""

APP_NAME = "OmniTool Studio"
APP_VERSION = "1.5.0"
APP_AUTHOR = "Cyrus Hackman"
APP_EMAIL = "cyrusapenteng11@gmail.com"
APP_GITHUB = "https://github.com/Cyrus-Hackman"
APP_REPO = "https://github.com/Cyrus-Hackman/OmniTool-Studio"
APP_ID = "omnitool-studio"

SUPPORTED_AUDIO        = [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".opus", ".wma", ".aiff", ".ape"]
SUPPORTED_VIDEO        = [".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v", ".ts", ".3gp", ".ogv"]
SUPPORTED_IMAGE        = [".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".gif", ".ico", ".heic"]
SUPPORTED_PDF          = [".pdf"]
SUPPORTED_OFFICE_TEXT  = [".docx", ".doc", ".odt", ".rtf", ".txt", ".md", ".html", ".htm"]
SUPPORTED_SPREADSHEET  = [".xlsx", ".xls", ".ods", ".csv"]
SUPPORTED_PRESENTATION = [".pptx", ".ppt", ".odp"]
SUPPORTED_DOCS         = (
    SUPPORTED_PDF
    + SUPPORTED_OFFICE_TEXT
    + SUPPORTED_SPREADSHEET
    + SUPPORTED_PRESENTATION
)
SUPPORTED_ARCHIVE      = [".zip", ".7z", ".tar", ".gz", ".bz2", ".xz", ".rar"]

AUDIO_FORMATS       = ["mp3", "wav", "flac", "aac", "ogg", "m4a", "opus"]
VIDEO_FORMATS       = ["mp4", "mkv", "mov", "avi", "webm", "flv"]
IMAGE_FORMATS       = ["jpg", "png", "webp", "bmp", "tiff"]
DOC_TARGET_FORMATS  = ["pdf", "docx", "odt", "rtf", "txt", "html", "xlsx", "ods", "csv", "pptx", "odp", "png"]
ARCHIVE_FORMATS     = ["zip", "7z", "tar.gz", "tar.bz2", "tar.xz", "tar"]

VIDEO_RESOLUTIONS = {
    "Original": None,
    "4K (3840×2160)": (3840, 2160),
    "1080p (1920×1080)": (1920, 1080),
    "720p (1280×720)": (1280, 720),
    "480p (854×480)": (854, 480),
    "360p (640×360)": (640, 360),
}

AUDIO_SAMPLE_RATES = [8000, 11025, 16000, 22050, 32000, 44100, 48000, 96000]
AUDIO_BITRATES     = ["32k", "64k", "96k", "128k", "160k", "192k", "224k", "256k", "320k"]

H264_PRESETS = ["ultrafast", "superfast", "veryfast", "faster", "fast",
                "medium", "slow", "slower", "veryslow"]
CRF_RANGE    = (0, 51)   # H.264 / H.265
AV1_CRF      = (0, 63)

SIDEBAR_WIDTH     = 220
HEADER_HEIGHT     = 56
MIN_WINDOW_WIDTH  = 1100
MIN_WINDOW_HEIGHT = 700
