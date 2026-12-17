"""Prototype Giao diện chuẩn cho Gói 1 — Lớp phủ & Thanh công cụ vẽ chú thích.

Áp dụng triết lý Drafting Slate (SVG vector icons, hairline, không emoji).
Thành viên 1 hoàn thiện các phần đánh dấu TODO [F1-01..F1-05] trong đây và drawing_engine.py.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QMouseEvent, QPainter, QShortcut
from PySide6.QtWidgets import QButtonGroup, QPushButton, QSlider, QWidget

from src.features.f1_drawing_overlay.drawing_engine import DrawingEngine, ToolType
from src.shared.ui_kit import FloatingDockBar, svg_icon
from src.shared.ui_kit.tokens import DRAWING_PALETTE


class DrawingOverlayCanvas(QWidget):
    """Lớp phủ trong suốt toàn màn hình để vẽ chú thích trực tiếp lên mọi cửa sổ."""

    def __init__(self) -> None:
        super().__init__(None)
        self.engine = DrawingEngine()
        self._click_through = False
        self._whiteboard_mode: str = "transparent"  # "transparent" | "white" | "dark"

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._fit_to_primary_screen()

        QShortcut(QKeySequence("Ctrl+Z"), self, activated=self.undo)
        QShortcut(QKeySequence("Ctrl+Y"), self, activated=self.redo)

    def _fit_to_primary_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())

    def set_click_through(self, enabled: bool) -> None:
        """[F1-01] Bật/tắt chế độ xuyên chuột để tương tác slide bên dưới mà vẫn giữ nét vẽ."""
        self._click_through = enabled
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, enabled)
        # TODO [F1-01]: Kiểm thử và tinh chỉnh thêm cho macOS / Linux X11 nếu cần giữ z-order
        if was_visible:
            self.hide()
            self.show()

    def toggle_whiteboard(self) -> str:
        """[F1-04] Chuyển vòng giữa nền Trong suốt -> Bảng trắng -> Bảng đen."""
        order = ["transparent", "white", "dark"]
        self._whiteboard_mode = order[(order.index(self._whiteboard_mode) + 1) % len(order)]
        self.update()
        return self._whiteboard_mode

    def stamp_text(self, text: str, rect: Optional[QRect] = None) -> None:
        """[F1-05] Dán văn bản sạch từ OCR lên lớp phủ."""
        self.engine.add_stamped_text(text, rect)
        if not self.isVisible():
            self.show()
        self.update()

    def stamp_pixmap(self, pixmap, rect: Optional[QRect] = None) -> None:
        """[F1-05] Dán ảnh đồ thị hàm số từ F2 lên lớp phủ."""
        self.engine.add_stamped_pixmap(pixmap, rect)
        if not self.isVisible():
            self.show()
        self.update()

    def undo(self) -> None:
        self.engine.undo()
        self.update()

    def redo(self) -> None:
        self.engine.redo()
        self.update()

    def clear_all(self) -> None:
        self.engine.clear()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        if self._whiteboard_mode == "white":
            painter.fillRect(self.rect(), QColor(248, 250, 252, 248))
        elif self._whiteboard_mode == "dark":
            painter.fillRect(self.rect(), QColor(20, 23, 26, 246))
        elif not self._click_through:
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))

        self.engine.render(painter)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if not self._click_through and event.button() == Qt.MouseButton.LeftButton:
            self.engine.begin_stroke(event.position())
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._click_through and event.buttons() & Qt.MouseButton.LeftButton:
            self.engine.update_stroke(event.position())
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if not self._click_through and event.button() == Qt.MouseButton.LeftButton:
            self.engine.end_stroke()
            self.update()


class DrawingSubToolbar(FloatingDockBar):
    """Thanh dụng cụ vẽ kế thừa từ FloatingDockBar với toàn bộ icon SVG sắc nét."""

    mode_changed = Signal(bool)

    def __init__(self, canvas: DrawingOverlayCanvas) -> None:
        super().__init__(title="Bảng vẽ", show_close=True)
        self.canvas = canvas
        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(True)
        self._build_controls()

    def _build_controls(self) -> None:
        self.draw_toggle_btn = self.add_action_button(
            action_id="draw_mode",
            label="Vẽ",
            icon_text="pen",
            tooltip="Chuyển giữa chế độ Vẽ và Xuyên chuột để thao tác slide",
            callback=self._on_toggle_draw_mode,
            checkable=True,
        )
        self.draw_toggle_btn.setChecked(True)
        self.add_separator()

        tools = [
            (ToolType.PEN, "pen", "Bút vẽ tự do"),
            (ToolType.HIGHLIGHTER, "highlighter", "Bút dạ quang"),
            (ToolType.LASER, "laser", "Bút laser tự mờ (TODO F1-03)"),
            (ToolType.ARROW, "arrow", "Mũi tên (TODO F1-03)"),
            (ToolType.RECT, "rect", "Khung chữ nhật"),
            (ToolType.ELLIPSE, "ellipse", "Hình elip"),
            (ToolType.TEXT, "text", "Gõ chữ (TODO F1-03)"),
            (ToolType.ERASER, "eraser", "Tẩy nét (TODO F1-02)"),
        ]
        for idx, (tool_type, icon_name, tip) in enumerate(tools):
            btn = self.add_action_button(
                action_id=f"tool_{tool_type.value}",
                label="",
                icon_text=icon_name,
                tooltip=tip,
                callback=lambda t=tool_type: self._select_tool(t),
                checkable=True,
            )
            btn.setProperty("variant", "circle")
            btn.setFixedSize(28, 28)
            self._tool_group.addButton(btn, idx)
            if tool_type == ToolType.PEN:
                btn.setChecked(True)

        self.add_separator()

        for hex_color, name in DRAWING_PALETTE:
            swatch = QPushButton("")
            swatch.setFixedSize(18, 18)
            swatch.setToolTip(name)
            swatch.setCursor(Qt.CursorShape.PointingHandCursor)
            swatch.setStyleSheet(
                f"background-color: {hex_color}; border: 1.5px solid rgba(220,226,255,0.75); border-radius: 9px; padding: 0;"
            )
            swatch.clicked.connect(lambda _checked=False, c=hex_color: self._select_color(c))
            self.add_widget(swatch)

        self.width_slider = QSlider(Qt.Orientation.Horizontal)
        self.width_slider.setRange(2, 16)
        self.width_slider.setValue(4)
        self.width_slider.setFixedWidth(48)
        self.width_slider.setToolTip("Độ dày nét vẽ")
        self.width_slider.valueChanged.connect(self._select_width)
        self.add_widget(self.width_slider)

        self.add_separator()

        for aid, ic, tip, cb in (
            ("undo", "undo", "Hoàn tác (Ctrl+Z)", self.canvas.undo),
            ("redo", "redo", "Làm lại (Ctrl+Y)", self.canvas.redo),
            ("clear", "trash", "Xóa toàn bộ nét vẽ", self.canvas.clear_all),
        ):
            b = self.add_action_button(aid, "", ic, tip, cb)
            b.setProperty("variant", "circle")
            b.setFixedSize(28, 28)

        self.wb_btn = self.add_action_button(
            "whiteboard", "Bảng", "board", "Đổi nền Trong suốt, Bảng trắng hoặc Bảng đen", self._on_whiteboard
        )

    def _on_toggle_draw_mode(self) -> None:
        is_drawing = self.draw_toggle_btn.isChecked()
        self.draw_toggle_btn.setText("Vẽ" if is_drawing else "Xuyên chuột")
        self.draw_toggle_btn.setIcon(svg_icon("pen" if is_drawing else "cursor", "#FFFFFF" if is_drawing else "#DCE2E8", 15))
        self.draw_toggle_btn.setIconSize(QSize(15, 15))
        self.canvas.set_click_through(not is_drawing)
        self.mode_changed.emit(is_drawing)

    def _select_tool(self, tool: ToolType) -> None:
        self.canvas.engine.current_tool = tool

    def _select_color(self, hex_color: str) -> None:
        self.canvas.engine.current_color = hex_color

    def _select_width(self, value: int) -> None:
        self.canvas.engine.current_width = value

    def _on_whiteboard(self) -> None:
        mode = self.canvas.toggle_whiteboard()
        labels = {
            "transparent": "Bảng",
            "white": "Nền tối",
            "dark": "Trong suốt",
        }
        self.wb_btn.setText(labels[mode])
