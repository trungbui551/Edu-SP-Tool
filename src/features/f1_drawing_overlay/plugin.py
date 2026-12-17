"""Plugin đăng ký Gói 1 (Drawing Overlay) vào App Shell chính."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication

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

    def setup(self) -> None:
        self.canvas = DrawingOverlayCanvas()
        self.toolbar = DrawingSubToolbar(self.canvas)
        self.toolbar.close_requested.connect(self.deactivate)
        self.toolbar.mode_changed.connect(self.context.event_bus.overlay_drawing_toggled.emit)

        # Lắng nghe sự kiện dán text OCR từ Feature 2
        self.context.event_bus.canvas_stamp_text.connect(self._on_stamp_text)

    def get_dock_actions(self) -> list[DockActionSpec]:
        return [
            DockActionSpec(
                action_id="toggle_drawing",
                label="Vẽ chú thích",
                icon_text="✏️",
                tooltip="Bật / tắt lớp phủ vẽ chú thích trực tiếp lên màn hình",
                callback=self.toggle,
                checkable=True,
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
        self._active = True
        self.canvas.show()
        self.toolbar.show()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.toolbar.move(
                geo.center().x() - self.toolbar.width() // 2,
                geo.bottom() - self.toolbar.height() - 28,
            )
        self.toolbar.raise_()

    def deactivate(self) -> None:
        self._active = False
        if self.toolbar is not None:
            self.toolbar.hide()
        if self.canvas is not None:
            self.canvas.hide()

    def _on_stamp_text(self, text: str, rect) -> None:
        if self.canvas is not None:
            self.canvas.stamp_text(text, rect)
            self.context.event_bus.toast_requested.emit("success", "Đã dán nội dung OCR lên lớp phủ!")

    def teardown(self) -> None:
        self.deactivate()
