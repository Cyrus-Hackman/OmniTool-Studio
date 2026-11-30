"""Global toast helper so any view can emit toast notifications cleanly."""

from typing import Optional
from PySide6.QtCore import QObject, Signal


class ToastBus(QObject):
    toast_requested = Signal(str, str)  # message, kind ('info'|'success'|'warning'|'error')

    _instance: Optional["ToastBus"] = None

    @classmethod
    def instance(cls) -> "ToastBus":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def notify(cls, message: str, kind: str = "info"):
        cls.instance().toast_requested.emit(message, kind)
