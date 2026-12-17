"""GlobalHotkeyManager — Bắt phím tắt toàn cục để gọi nhanh Popup từ mọi cửa sổ.

Hỗ trợ gọi chức năng ngay khi đang mở PowerPoint, PDF bài báo, trình duyệt hoặc Zoom/Teams.
Tự động bỏ qua an toàn nếu hệ điều hành chưa cấp quyền lắng nghe bàn phím (macOS/Wayland).
"""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal


class GlobalHotkeyManager(QObject):
    """Lắng nghe tổ hợp phím tắt toàn cục và chuyển tiếp an toàn về luồng UI của Qt."""

    triggered = Signal(str)  # action_id

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._callbacks: dict[str, Callable[[], None]] = {}
        self._hotkeys_map: dict[str, str] = {}
        self._listener = None
        self.triggered.connect(self._dispatch_on_ui_thread)

    def register(self, action_id: str, shortcut: str, callback: Callable[[], None]) -> None:
        """Đăng ký 1 phím tắt toàn cục dạng 'Ctrl+Shift+G'."""
        if not shortcut:
            return
        self._callbacks[action_id] = callback
        self._hotkeys_map[self._to_pynput_combo(shortcut)] = action_id

    def start(self) -> bool:
        """Bắt đầu lắng nghe toàn cục; trả về False nếu môi trường không hỗ trợ."""
        if not self._hotkeys_map:
            return False
        try:
            from pynput import keyboard

            mapping = {
                combo: (lambda aid=action_id: self.triggered.emit(aid))
                for combo, action_id in self._hotkeys_map.items()
            }
            self._listener = keyboard.GlobalHotKeys(mapping)
            self._listener.start()
            return True
        except Exception:
            self._listener = None
            return False

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def _dispatch_on_ui_thread(self, action_id: str) -> None:
        cb = self._callbacks.get(action_id)
        if cb is not None:
            cb()

    @staticmethod
    def _to_pynput_combo(shortcut: str) -> str:
        """Chuyển 'Ctrl+Shift+G' thành định dạng '<ctrl>+<shift>+g' của pynput."""
        parts = [p.strip().lower() for p in shortcut.split("+") if p.strip()]
        converted: list[str] = []
        for p in parts:
            if p in ("ctrl", "control"):
                converted.append("<ctrl>")
            elif p == "shift":
                converted.append("<shift>")
            elif p == "alt":
                converted.append("<alt>")
            elif p in ("cmd", "meta", "super"):
                converted.append("<cmd>")
            else:
                converted.append(p)
        return "+".join(converted)
