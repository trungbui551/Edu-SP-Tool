"""Plugin đăng ký Gói 1 (Drawing Overlay) vào App Shell chính."""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication, QPixmap

from src.features.f1_drawing_overlay.ui_prototype import DrawingOverlayCanvas, DrawingSubToolbar
from src.shared.contracts import AppContext, BaseFeaturePlugin, DockActionSpec


class DrawingOverlayPlugin(BaseFeaturePlugin):
    feature_id = "f1_drawing_overlay"
    display_name = "Vẽ chú thích"

    def __init__(self, context: AppContext) -> None:
        super().__init__(context)
        self.canvas: DrawingOverlayCanvas | None = None
        self.toolbar: DrawingSubToolbar | None = None
        self._active = False
        self._toolbar_placed = False

    def setup(self) -> None:
        self.canvas = DrawingOverlayCanvas()
        self.toolbar = DrawingSubToolbar(self.canvas)
        self.toolbar.close_requested.connect(self.deactivate)
        self.toolbar.mode_changed.connect(self.context.event_bus.overlay_drawing_toggled.emit)
        self.context.event_bus.canvas_stamp_text.connect(self._on_stamp_text)
        self.context.event_bus.canvas_stamp_pixmap.connect(self._on_stamp_pixmap)

    def get_dock_actions(self) -> list[DockActionSpec]:
        return [
            DockActionSpec(
                action_id="toggle_drawing",
                label="Vẽ",
                icon_text="pen",
                tooltip="Bật hoặc tắt lớp phủ vẽ chú thích trên màn hình",
                callback=self.toggle,
                checkable=True,
                shortcut="Ctrl+Shift+D",
            )
        ]

    def toggle(self) -> None:
        if self._active:
            self.deactivate()
        else:
            self.activate()

    def activate(self) -> None:
        if self.canvas is None or self.toolbar is None:
            return
        first_show = not self._active and not self._toolbar_placed
        self._active = True
        self.toolbar.adjustSize()
        if first_show:
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                geo = screen.availableGeometry()
                self.toolbar.move(
                    geo.center().x() - self.toolbar.width() // 2,
                    geo.bottom() - self.toolbar.height() - 28,
                )
            self._toolbar_placed = True
        # Lớp phủ hiện trước, thanh công cụ hiện sau để luôn nằm trên và bấm được
        self.canvas.show()
        self.toolbar.show()
        self.toolbar.raise_()

    def deactivate(self) -> None:
        self._active = False
        if self.toolbar is not None:
            self.toolbar.hide()
        if self.canvas is not None:
            self.canvas.hide()

    def _ensure_visible_for_stamp(self) -> None:
        """Dán khi lớp phủ đang tắt: bật cả lớp phủ lẫn thanh công cụ để có thể Undo/Tẩy ngay."""
        if not self._active:
            self.activate()

    def _on_stamp_text(self, text: str, rect) -> None:
        if self.canvas is None or not isinstance(text, str) or not text.strip():
            return
        self._ensure_visible_for_stamp()
        self.canvas.stamp_text(text, rect if isinstance(rect, QRect) else None)
        self.context.event_bus.toast_requested.emit("success", "Đã dán nội dung lên lớp phủ.")

    def _on_stamp_pixmap(self, pixmap, rect) -> None:
        if self.canvas is None or not isinstance(pixmap, QPixmap) or pixmap.isNull():
            return
        self._ensure_visible_for_stamp()
        self.canvas.stamp_pixmap(pixmap, rect if isinstance(rect, QRect) else None)
        self.context.event_bus.toast_requested.emit("success", "Đã dán đồ thị lên lớp phủ.")

    def teardown(self) -> None:
        self.deactivate()
        if self.toolbar is not None:
            self.toolbar.close()
        if self.canvas is not None:
            self.canvas.close()
