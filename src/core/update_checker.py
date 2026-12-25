"""Optional, strictly manual GitHub release update checker.

Never invoked automatically at startup so OmniTool Studio remains 100% offline-first.
"""

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Tuple

from src.core.constants import APP_NAME, APP_REPO, APP_VERSION

_LATEST_API_URL = "https://api.github.com/repos/Cyrus-Hackman/OmniTool-Studio/releases/latest"


@dataclass
class UpdateCheckResult:
    """Result of checking GitHub Releases for a newer version."""
    ok: bool
    current_version: str
    latest_version: str = ""
    update_available: bool = False
    release_url: str = f"{APP_REPO}/releases"
    message: str = ""


def parse_version_tuple(version_str: str) -> Tuple[int, ...]:
    """Parse a tag or version string like 'v1.4.2' into a comparable integer tuple."""
    cleaned = version_str.strip().lstrip("vV")
    nums = re.findall(r"\d+", cleaned)
    return tuple(int(n) for n in nums) if nums else (0,)


def is_newer_version(latest: str, current: str) -> bool:
    """Return True if `latest` represents a strictly newer version than `current`."""
    lt = parse_version_tuple(latest)
    ct = parse_version_tuple(current)
    max_len = max(len(lt), len(ct))
    lt_pad = lt + (0,) * (max_len - len(lt))
    ct_pad = ct + (0,) * (max_len - len(ct))
    return lt_pad > ct_pad


def check_latest_release(
    current_version: str = APP_VERSION,
    api_url: str = _LATEST_API_URL,
    timeout: float = 8.0,
) -> UpdateCheckResult:
    """Query GitHub's latest release endpoint once (only when triggered by the user)."""
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{APP_NAME}/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return UpdateCheckResult(
            ok=False,
            current_version=current_version,
            message=f"Could not check releases (HTTP {exc.code}).",
        )
    except Exception as exc:
        return UpdateCheckResult(
            ok=False,
            current_version=current_version,
            message=f"Offline or unreachable: {exc}",
        )

    tag = str(data.get("tag_name") or "").strip()
    html_url = str(data.get("html_url") or f"{APP_REPO}/releases").strip()
    if not tag:
        return UpdateCheckResult(
            ok=False,
            current_version=current_version,
            release_url=html_url,
            message="No published release tag found.",
        )

    newer = is_newer_version(tag, current_version)
    if newer:
        msg = f"Update available: {tag} (you have v{current_version})."
    else:
        msg = f"You're up to date (v{current_version})."
    return UpdateCheckResult(
        ok=True,
        current_version=current_version,
        latest_version=tag,
        update_available=newer,
        release_url=html_url,
        message=msg,
    )
