"""Unit tests for the optional manual GitHub release update checker."""

import io
import json
import urllib.error

from src.core import update_checker


def test_version_comparison():
    assert update_checker.parse_version_tuple("v1.4.0") == (1, 4, 0)
    assert update_checker.is_newer_version("v1.5.0", "1.4.0")
    assert update_checker.is_newer_version("v1.4.1", "1.4.0")
    assert update_checker.is_newer_version("v2.0", "1.9.9")
    assert not update_checker.is_newer_version("v1.4.0", "1.4.0")
    assert not update_checker.is_newer_version("v1.3.9", "1.4.0")


def test_check_latest_release_update_available(monkeypatch):
    payload = json.dumps({
        "tag_name": "v2.0.0",
        "html_url": "https://github.com/Cyrus-Hackman/OmniTool-Studio/releases/tag/v2.0.0",
    }).encode("utf-8")

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    monkeypatch.setattr(update_checker.urllib.request, "urlopen", lambda *a, **kw: _FakeResp(payload))
    res = update_checker.check_latest_release(current_version="1.4.0")
    assert res.ok
    assert res.update_available
    assert res.latest_version == "v2.0.0"
    assert "v2.0.0" in res.message


def test_check_latest_release_up_to_date(monkeypatch):
    payload = json.dumps({"tag_name": "v1.4.0"}).encode("utf-8")

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    monkeypatch.setattr(update_checker.urllib.request, "urlopen", lambda *a, **kw: _FakeResp(payload))
    res = update_checker.check_latest_release(current_version="1.4.0")
    assert res.ok
    assert not res.update_available
    assert "up to date" in res.message.lower()


def test_check_latest_release_offline_error(monkeypatch):
    def _boom(*args, **kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(update_checker.urllib.request, "urlopen", _boom)
    res = update_checker.check_latest_release(current_version="1.4.0")
    assert not res.ok
    assert not res.update_available
    assert "offline" in res.message.lower()


def test_log_viewer_dialog_loads_tail(qtbot, tmp_path):
    from src.ui.views.settings_view import _LogViewerDialog

    log_file = tmp_path / "omnitool.log"
    log_file.write_text("\n".join(f"line {i}" for i in range(600)), encoding="utf-8")
    dlg = _LogViewerDialog(log_file)
    qtbot.addWidget(dlg)
    content = dlg._text.toPlainText()
    assert "line 599" in content
    assert "line 0" not in content  # capped to last 500 lines
