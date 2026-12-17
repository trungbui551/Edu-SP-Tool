"""App Registry — Khung nạp 3 Feature Plugins độc lập lên thanh FloatingDockBar chính.

Nhờ cơ chế nạp cô lập (fault isolation), nếu 1 chức năng đang sửa hoặc gặp lỗi,
các chức năng còn lại vẫn hoạt động bình thường.
"""

from __future__ import annotations

from typing import Type

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QLabel

from src.features.f1_drawing_overlay.plugin import DrawingOverlayPlugin
from src.features.f2_ai_assistant.plugin import AIAssistantPlugin
from src.features.f3_session_summary.plugin import SessionSummaryPlugin
from src.shared.ai_client import MultiProviderAIClient
from src.shared.contracts import AppContext, BaseFeaturePlugin, EventBus
from src.shared.hotkeys import GlobalHotkeyManager
from src.shared.ui_kit import FloatingDockBar

REGISTERED_PLUGINS: list[Type[BaseFeaturePlugin]] = [
    DrawingOverlayPlugin,
    AIAssistantPlugin,
    SessionSummaryPlugin,
]


class ToastNotification(QLabel):
    """Thông báo nhỏ gọn tự ẩn sau 2.8 giây ở góc trên bên phải màn hình."""

    COLORS = {
        "info": ("#0B0F54", "#98A4FF"),
        "success": ("#102D4B", "#7E8BFF"),
        "warning": ("#332512", "#E8A440"),
        "error": ("#3B1524", "#FF7B8E"),
    }

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, level: str, message: str) -> None:
        bg, border = self.COLORS.get(level, self.COLORS["info"])
        self.setText(f"  {message}  ")
        self.setStyleSheet(
            f"background-color: {bg}; color: #F8FAFC; border: 1px solid {border}; "
            "border-radius: 10px; padding: 10px 14px; font-weight: 600;"
        )
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 24, geo.top() + 24)
        self.show()
        self.raise_()
        self._timer.start(2800)


class AnnotaAppShell:
    """Bộ điều phối chính của ứng dụng AnnotaAI."""

    def __init__(self, app: QApplication) -> None:
        self.app = app
        self.event_bus = EventBus()
        self.ai_client = MultiProviderAIClient()
        self.context = AppContext(event_bus=self.event_bus, ai_client=self.ai_client)
        self.plugins: list[BaseFeaturePlugin] = []

        self.toast = ToastNotification()
        self.event_bus.toast_requested.connect(self.toast.show_message)

        # Thanh công cụ dọc neo sát mép phải màn hình, không che tiêu đề slide hay Zoom/Meet
        self.dock = FloatingDockBar(title="AnnotaAI", show_close=True, orientation="vertical")
        self.dock.close_requested.connect(self.shutdown)
        self.hotkeys = GlobalHotkeyManager()

    def start(self) -> None:
        """Khởi tạo và gắn toàn bộ các plugin đã đăng ký lên FloatingDockBar."""
        for idx, plugin_cls in enumerate(REGISTERED_PLUGINS):
            try:
                plugin = plugin_cls(self.context)
                plugin.setup()
                if idx > 0:
                    self.dock.add_separator()
                for spec in plugin.get_dock_actions():
                    self.dock.add_action_button(
                        action_id=spec.action_id,
                        label=spec.label,
                        icon_text=spec.icon_text,
                        tooltip=spec.tooltip,
                        callback=spec.callback,
                        checkable=spec.checkable,
                        shortcut=spec.shortcut,
                    )
                    if spec.shortcut:
                        self.hotkeys.register(spec.action_id, spec.shortcut, spec.callback)
                self.plugins.append(plugin)
            except Exception as exc:
                print(f"[AnnotaAI] Lỗi nạp plugin {plugin_cls.__name__}: {exc}")

        self.hotkeys.start()

        # Neo thanh dọc gọn sát cạnh phải, căn chính xác giữa chiều dọc màn hình
        self.dock.adjustSize()
        dock_size = self.dock.sizeHint()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.dock.move(
                geo.right() - dock_size.width() - 10,
                geo.center().y() - dock_size.height() // 2,
            )
        self.dock.show()
        self.event_bus.toast_requested.emit(
            "info",
            "AnnotaAI đã neo mép phải (Ctrl+Shift+A Hỏi AI, Ctrl+Shift+G Đồ thị).",
        )

    def shutdown(self) -> None:
        self.hotkeys.stop()
        for plugin in self.plugins:
            try:
                plugin.teardown()
            except Exception:
                pass
        self.dock.close()
        self.app.quit()
