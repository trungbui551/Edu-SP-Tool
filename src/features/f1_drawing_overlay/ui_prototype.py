"""Giao diện Gói 1 — Lớp phủ vẽ chú thích & Thanh công cụ vẽ.

Áp dụng phong cách Blue & White High-Contrast (SVG vector icons, hairline, không emoji).
Mã đầu mục: F1-01 (xuyên chuột), F1-03 (laser, chữ tại chỗ), F1-04 (undo/redo/nền), F1-05 (stamp).
"""

from __future__ import annotations

import sys
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QGuiApplication,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import QApplication, QButtonGroup, QLineEdit, QPushButton, QSlider, QWidget

from src.features.f1_drawing_overlay.drawing_engine import DrawingEngine, ToolType
from src.shared.ui_kit import FloatingDockBar, svg_icon
from src.shared.ui_kit.tokens import DRAWING_PALETTE

LASER_TICK_MS = 30


def _install_history_shortcuts(widget: QWidget, undo: Callable[[], None], redo: Callable[[], None]) -> None:
    """Gắn Ctrl+Z / Ctrl+Y (và Ctrl+Shift+Z) cho một cửa sổ (lớp phủ hoặc thanh công cụ)."""
    for seq, slot in (("Ctrl+Z", undo), ("Ctrl+Y", redo), ("Ctrl+Shift+Z", redo)):
        shortcut = QShortcut(QKeySequence(seq), widget)
        shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        shortcut.activated.connect(slot)


class _InlineTextEditor(QLineEdit):
    """Ô nhập chữ gọn đặt tại vị trí click: Enter xác nhận, Esc hủy, mất focus thì xác nhận."""

    committed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._closing = False
        self.setPlaceholderText("Nhập chữ, Enter để dán")
        self.setFrame(False)
        self.hide()

    def open_at(self, pos: QPoint, color: str, pixel_size: int) -> None:
        self._closing = False
        self.clear()
        self.setStyleSheet(
            "QLineEdit {"
            f" background-color: rgba(255, 255, 255, 235); color: {color};"
            " border: 1.5px solid #3E4BF5; border-radius: 6px; padding: 2px 6px;"
            f" font-size: {pixel_size}px; font-weight: 700;"
            " selection-background-color: #C7D0FF; selection-color: #0E133D; }"
        )
        height = pixel_size + 14
        self.setFixedSize(max(240, pixel_size * 14), height)
        parent = self.parentWidget()
        x, y = pos.x() - 7, pos.y() - 3
        if parent is not None:
            x = max(4, min(x, parent.width() - self.width() - 4))
            y = max(4, min(y, parent.height() - self.height() - 4))
        self.move(x, y)
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.MouseFocusReason)

    @property
    def is_open(self) -> bool:
        return self.isVisible() and not self._closing

    def commit(self) -> None:
        if not self.is_open:
            return
        self._closing = True
        text = self.text()
        self.hide()
        self.committed.emit(text)

    def cancel(self) -> None:
        if not self.is_open:
            return
        self._closing = True
        self.hide()
        self.cancelled.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.commit()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        # Popup (menu chuột phải) cũng làm mất focus — không xác nhận trong trường hợp đó
        if event.reason() != Qt.FocusReason.PopupFocusReason:
            self.commit()


class DrawingOverlayCanvas(QWidget):
    """Lớp phủ trong suốt toàn màn hình để vẽ chú thích trực tiếp lên mọi cửa sổ."""

    click_through_changed = Signal(bool)
    history_changed = Signal()

    def __init__(self) -> None:
        super().__init__(None)
        self.engine = DrawingEngine()
        self._click_through = False
        self._whiteboard_mode: str = "transparent"  # "transparent" | "white" | "dark"
        self._hover_pos: Optional[QPointF] = None
        self._text_anchor: Optional[QPointF] = None
        self._companions: list[QWidget] = []

        self.setWindowFlags(self._base_flags())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self._fit_to_primary_screen()

        self._laser_timer = QTimer(self)
        self._laser_timer.setInterval(LASER_TICK_MS)
        self._laser_timer.timeout.connect(self._on_laser_tick)

        self._text_editor = _InlineTextEditor(self)
        self._text_editor.committed.connect(self._on_text_committed)
        self._text_editor.cancelled.connect(self._on_text_cancelled)

        _install_history_shortcuts(self, self.undo, self.redo)
        self._apply_cursor()

    # ------------------------------------------------------------ cửa sổ & z-order
    @staticmethod
    def _base_flags() -> Qt.WindowType:
        return (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )

    def _fit_to_primary_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            # Chừa thanh taskbar: lớp phủ đang ở chế độ Vẽ nhận mọi cú bấm, nếu che cả taskbar
            # người dùng sẽ không chuyển được sang ứng dụng khác và tưởng máy bị treo.
            self.setGeometry(screen.availableGeometry())

    def add_companion(self, widget: QWidget) -> None:
        """Đăng ký cửa sổ (thanh công cụ) luôn phải nằm trên lớp phủ để thao tác được."""
        if widget not in self._companions:
            self._companions.append(widget)

    def raise_companions(self) -> None:
        """Đưa mọi cửa sổ khác của ứng dụng lên trên lớp phủ toàn màn hình.

        Lớp phủ cũng là cửa sổ "luôn trên cùng" nên khi hiện ra sẽ đè lên thanh Dock chính
        (nút Thoát, AI, Tổng kết...) và các thẻ nổi đang mở, khiến chúng không bấm được.
        Thanh công cụ vẽ (companion) được nâng sau cùng để luôn nằm trên hết.
        """
        for widget in QApplication.topLevelWidgets():
            if widget is self or widget in self._companions or not widget.isVisible():
                continue
            if widget.windowType() in (Qt.WindowType.ToolTip, Qt.WindowType.Popup):
                continue
            widget.raise_()
        for widget in self._companions:
            if widget.isVisible():
                widget.raise_()

    def event(self, event: QEvent) -> bool:
        # Windows/macOS/X11 đều đẩy cửa sổ vừa được kích hoạt lên trên cùng. Lớp phủ phủ kín màn hình
        # nên mỗi lần nó được kích hoạt (bấm vào sau khi bấm thanh công cụ, mở ô gõ chữ...) nó sẽ đè
        # lên thanh công cụ vẽ, Dock chính và các thẻ nổi -> mọi cú bấm rơi vào lớp phủ. Vì vậy phải
        # nâng các cửa sổ đó lại NGAY mỗi lần lớp phủ được kích hoạt, không chỉ lúc mới hiện.
        handled = super().event(event)
        if event.type() == QEvent.Type.WindowActivate:
            self.raise_companions()
        return handled

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Hiện lại lớp phủ có thể đè lên thanh công cụ: nâng thanh công cụ ngay sau vòng sự kiện
        QTimer.singleShot(0, self.raise_companions)
        if self.engine.has_live_laser():
            self._laser_timer.start()

    def hideEvent(self, event) -> None:
        self._text_editor.commit()
        self.engine.cancel_stroke()
        self._stop_laser()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        self._text_editor.commit()
        self._stop_laser()
        super().closeEvent(event)

    @property
    def click_through(self) -> bool:
        return self._click_through

    @property
    def whiteboard_mode(self) -> str:
        return self._whiteboard_mode

    def set_click_through(self, enabled: bool) -> None:
        """[F1-01] Bật/tắt chế độ xuyên chuột để tương tác slide bên dưới mà vẫn giữ nét vẽ.

        - Windows: WindowTransparentForInput -> WS_EX_TRANSPARENT | WS_EX_LAYERED.
        - macOS: -> NSWindow.ignoresMouseEvents.
        - Linux X11: -> vùng input shape rỗng (XShape).
        Đổi cờ cửa sổ khiến Qt tạo lại native window, nên phải khôi phục hình học, hiện lại
        và nâng thanh công cụ (cửa sổ khác, không xuyên chuột) lên trên cùng.
        """
        enabled = bool(enabled)
        if enabled == self._click_through:
            return
        self._text_editor.commit()
        self.engine.cancel_stroke()
        self._hover_pos = None
        self._click_through = enabled

        was_visible = self.isVisible()
        geometry = self.geometry()
        flags = self._base_flags()
        if enabled:
            flags |= Qt.WindowType.WindowTransparentForInput
            if sys.platform.startswith("win") or sys.platform == "darwin":
                flags |= Qt.WindowType.WindowDoesNotAcceptFocus
        # Đặt thuộc tính TRƯỚC khi đổi cờ: Qt tự gộp WindowTransparentForInput vào cờ cửa sổ
        # nếu WA_TransparentForMouseEvents còn bật, khiến lớp phủ kẹt ở chế độ xuyên chuột.
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, enabled)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, enabled)
        self.setWindowFlags(flags)
        self.setGeometry(geometry)
        self._apply_cursor()
        if was_visible:
            self.show()
            if not enabled:
                self.activateWindow()
            self.raise_companions()
        self.update()
        self.click_through_changed.emit(enabled)

    def toggle_whiteboard(self) -> str:
        """[F1-04] Chuyển vòng giữa nền Trong suốt -> Bảng trắng -> Bảng đen."""
        order = ["transparent", "white", "dark"]
        return self.set_whiteboard(order[(order.index(self._whiteboard_mode) + 1) % len(order)])

    def set_whiteboard(self, mode: str) -> str:
        if mode not in ("transparent", "white", "dark"):
            mode = "transparent"
        self._whiteboard_mode = mode
        self.update()
        return mode

    # ------------------------------------------------------------ công cụ
    def set_tool(self, tool: ToolType) -> None:
        self._text_editor.commit()
        self.engine.cancel_stroke()
        self.engine.current_tool = tool
        self._apply_cursor()
        self.update()

    def set_color(self, hex_color: str) -> None:
        self.engine.current_color = hex_color

    def set_width(self, value: int) -> None:
        self.engine.current_width = int(value)
        self.update()

    def _apply_cursor(self) -> None:
        tool = self.engine.current_tool
        if self._click_through:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        elif tool == ToolType.TEXT:
            self.setCursor(Qt.CursorShape.IBeamCursor)
        elif tool == ToolType.ERASER:
            self.setCursor(Qt.CursorShape.BlankCursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)

    # ------------------------------------------------------------ stamp F1-05
    def _to_local(self, rect: Optional[QRect]) -> Optional[QRect]:
        """Tọa độ từ F2 là tọa độ toàn cục của màn hình -> đổi sang tọa độ lớp phủ."""
        if rect is None or not isinstance(rect, QRect) or rect.isNull():
            return None
        return rect.translated(-self.geometry().topLeft())

    def stamp_text(self, text: str, rect: Optional[QRect] = None) -> None:
        """[F1-05] Dán văn bản sạch từ OCR lên lớp phủ."""
        if not text or not text.strip():
            return
        self.engine.add_stamped_text(text.strip(), self._to_local(rect), self.rect())
        self._after_history_change()
        if not self.isVisible():
            self.show()

    def stamp_pixmap(self, pixmap: QPixmap, rect: Optional[QRect] = None) -> None:
        """[F1-05] Dán ảnh đồ thị hàm số từ F2 lên lớp phủ."""
        if not isinstance(pixmap, QPixmap) or pixmap.isNull():
            return
        self.engine.add_stamped_pixmap(pixmap, self._to_local(rect), self.rect())
        self._after_history_change()
        if not self.isVisible():
            self.show()

    # ------------------------------------------------------------ lịch sử F1-04
    def _after_history_change(self) -> None:
        self.update()
        self.history_changed.emit()

    def undo(self) -> None:
        if self._text_editor.is_open:
            self._text_editor.cancel()
            return
        if self.engine.undo():
            self._after_history_change()

    def redo(self) -> None:
        if self.engine.redo():
            self._after_history_change()

    def clear_all(self) -> None:
        self._text_editor.cancel()
        self.engine.clear()
        self._stop_laser()
        self._after_history_change()

    # ------------------------------------------------------------ laser F1-03
    def _ensure_laser_timer(self) -> None:
        if not self._laser_timer.isActive() and self.isVisible():
            self._laser_timer.start()

    def _stop_laser(self) -> None:
        self._laser_timer.stop()
        self.engine.clear_lasers()

    def _on_laser_tick(self) -> None:
        if not self.engine.prune_lasers():
            self._laser_timer.stop()
        self.update()

    # ------------------------------------------------------------ chữ tại chỗ F1-03
    def _open_text_editor(self, pos: QPointF) -> None:
        self._text_anchor = QPointF(pos)
        self.activateWindow()
        self._text_editor.open_at(pos.toPoint(), self.engine.current_color, self.engine.text_font_size())

    def _on_text_committed(self, text: str) -> None:
        anchor = self._text_anchor
        self._text_anchor = None
        if anchor is not None and self.engine.add_text(text, anchor, self.rect()) is not None:
            self._after_history_change()
        self.setFocus()

    def _on_text_cancelled(self) -> None:
        self._text_anchor = None
        self.setFocus()
        self.update()

    # ------------------------------------------------------------ vẽ
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        if self._whiteboard_mode == "white":
            painter.fillRect(self.rect(), QColor(248, 250, 252, 248))
        elif self._whiteboard_mode == "dark":
            painter.fillRect(self.rect(), QColor(20, 23, 26, 246))
        elif not self._click_through:
            # Alpha 1 để hệ điều hành vẫn chuyển sự kiện chuột vào lớp phủ khi đang vẽ
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))

        self.engine.render(painter)

        if (
            not self._click_through
            and self.engine.current_tool == ToolType.ERASER
            and self._hover_pos is not None
        ):
            radius = self.engine.eraser_radius()
            ring = QColor("#0B1048") if self._whiteboard_mode == "white" else QColor("#FFFFFF")
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QColor(62, 75, 245, 40))
            painter.setPen(QPen(QColor("#3E4BF5"), 2.0))
            painter.drawEllipse(self._hover_pos, radius, radius)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring, 1.0))
            painter.drawEllipse(self._hover_pos, radius - 2, radius - 2)
        painter.end()

    def release_mouse(self) -> None:
        """Lối thoát an toàn: chuyển sang Xuyên chuột để trả chuột cho máy, vẫn giữ nét vẽ."""
        self.set_click_through(True)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._click_through:
            return
        if event.button() == Qt.MouseButton.RightButton:
            if self.engine.is_drawing:
                self.engine.cancel_stroke()
            self.release_mouse()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        if self._text_editor.is_open:
            self._text_editor.commit()
            return  # Click ra ngoài ô chữ chỉ để xác nhận, tránh mở ô mới ngoài ý muốn
        if self.engine.current_tool == ToolType.TEXT:
            self._open_text_editor(pos)
            return
        self.engine.begin_stroke(pos)
        if self.engine.current_tool == ToolType.LASER:
            self._ensure_laser_timer()
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._click_through:
            return
        if self.engine.current_tool == ToolType.ERASER:
            self._hover_pos = event.position()
        if event.buttons() & Qt.MouseButton.LeftButton and self.engine.is_drawing:
            self.engine.update_stroke(event.position())
            self.update()
        elif self.engine.current_tool == ToolType.ERASER:
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._click_through or event.button() != Qt.MouseButton.LeftButton:
            return
        if self.engine.is_drawing:
            tool = self.engine.current_tool
            self.engine.end_stroke()
            if tool == ToolType.LASER:
                self._ensure_laser_timer()
            else:
                self.history_changed.emit()
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover_pos = None
        self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            if self.engine.is_drawing:
                self.engine.cancel_stroke()
                self.update()
            else:
                self.release_mouse()
            return
        super().keyPressEvent(event)


class DrawingSubToolbar(FloatingDockBar):
    """Thanh dụng cụ vẽ kế thừa từ FloatingDockBar với toàn bộ icon SVG sắc nét."""

    mode_changed = Signal(bool)

    def __init__(self, canvas: DrawingOverlayCanvas) -> None:
        super().__init__(title="Bảng vẽ", show_close=True)
        self.canvas = canvas
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(True)
        self._tool_buttons: dict[ToolType, QPushButton] = {}
        self._swatches: dict[str, QPushButton] = {}
        self._build_controls()
        self.canvas.add_companion(self)
        self.canvas.click_through_changed.connect(self._sync_draw_mode)
        self.canvas.history_changed.connect(self._sync_history_buttons)
        _install_history_shortcuts(self, self.canvas.undo, self.canvas.redo)
        # Esc phải trả chuột về máy cả khi bàn phím đang ở thanh công cụ (vừa bấm chọn Tẩy, màu...)
        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.setContext(Qt.ShortcutContext.WindowShortcut)
        esc.activated.connect(self.canvas.release_mouse)
        self._sync_history_buttons()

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
            (ToolType.LASER, "laser", "Bút laser (tự mờ sau 1.5 giây)"),
            (ToolType.ARROW, "arrow", "Mũi tên"),
            (ToolType.RECT, "rect", "Khung chữ nhật"),
            (ToolType.ELLIPSE, "ellipse", "Hình elip"),
            (ToolType.TEXT, "text", "Gõ chữ (Enter xác nhận, Esc hủy)"),
            (ToolType.ERASER, "eraser", "Tẩy nét, hình, khung chữ"),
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
            self._tool_buttons[tool_type] = btn
            if tool_type == self.canvas.engine.current_tool:
                btn.setChecked(True)

        self.add_separator()

        for hex_color, name in DRAWING_PALETTE:
            swatch = QPushButton("")
            swatch.setFixedSize(18, 18)
            swatch.setToolTip(name)
            swatch.setCursor(Qt.CursorShape.PointingHandCursor)
            swatch.clicked.connect(lambda _checked=False, c=hex_color: self._select_color(c))
            self._swatches[hex_color] = swatch
            self.add_widget(swatch)
        self._refresh_swatches()

        self.width_slider = QSlider(Qt.Orientation.Horizontal)
        self.width_slider.setRange(2, 16)
        self.width_slider.setValue(self.canvas.engine.current_width)
        self.width_slider.setFixedWidth(48)
        self.width_slider.setToolTip("Độ dày nét vẽ")
        self.width_slider.valueChanged.connect(self._select_width)
        self.add_widget(self.width_slider)

        self.add_separator()

        for aid, ic, tip, cb in (
            ("undo", "undo", "Hoàn tác (Ctrl+Z)", self.canvas.undo),
            ("redo", "redo", "Làm lại (Ctrl+Y)", self.canvas.redo),
            ("clear", "trash", "Xóa toàn bộ nét vẽ (Ctrl+Z để lấy lại)", self.canvas.clear_all),
        ):
            b = self.add_action_button(aid, "", ic, tip, cb)
            b.setProperty("variant", "circle")
            b.setFixedSize(28, 28)

        self.wb_btn = self.add_action_button(
            "whiteboard", "Bảng", "board", "Đổi nền Trong suốt, Bảng trắng hoặc Bảng đen", self._on_whiteboard
        )

    # ------------------------------------------------------------ vị trí trên màn hình
    def _target_screen_geometry(self) -> QRect:
        screen = self.screen() if self.isVisible() else None
        screen = screen or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else QRect(0, 0, 1280, 720)

    def fit_to_screen(self, center_bottom: bool = False) -> None:
        """Tính lại kích thước theo nội dung và giữ thanh công cụ nằm trọn trong màn hình."""
        layout = self.layout()
        if layout is not None:
            layout.activate()
        size = self.sizeHint().expandedTo(self.minimumSizeHint())
        self.resize(size)
        geo = self._target_screen_geometry()
        if center_bottom:
            x = geo.center().x() - size.width() // 2
            y = geo.bottom() - size.height() - 28
        else:
            x, y = self.x(), self.y()
        x = max(geo.left(), min(x, geo.right() - size.width() + 1))
        y = max(geo.top(), min(y, geo.bottom() - size.height() + 1))
        self.move(x, y)

    def schedule_fit_to_screen(self) -> None:
        """Đổi chữ trên nút chỉ cập nhật bố cục ở vòng sự kiện sau: căn lại ngay và thêm một lần nữa."""
        self.fit_to_screen()
        QTimer.singleShot(0, self.fit_to_screen)

    # ------------------------------------------------------------ chế độ vẽ / xuyên chuột
    def set_drawing_mode(self, is_drawing: bool) -> None:
        self.canvas.set_click_through(not is_drawing)
        self._sync_draw_mode(not is_drawing)

    def _on_toggle_draw_mode(self) -> None:
        self.set_drawing_mode(self.draw_toggle_btn.isChecked())

    def _sync_draw_mode(self, click_through: bool) -> None:
        is_drawing = not click_through
        changed = self.draw_toggle_btn.property("_drawing") != is_drawing
        self.draw_toggle_btn.blockSignals(True)
        self.draw_toggle_btn.setChecked(is_drawing)
        self.draw_toggle_btn.blockSignals(False)
        self.draw_toggle_btn.setText("Vẽ" if is_drawing else "Xuyên chuột")
        self.draw_toggle_btn.setIcon(svg_icon("pen" if is_drawing else "cursor", "#FFFFFF", 15))
        self.draw_toggle_btn.setIconSize(QSize(15, 15))
        self.schedule_fit_to_screen()
        self.raise_()
        if changed:
            self.draw_toggle_btn.setProperty("_drawing", is_drawing)
            self.mode_changed.emit(is_drawing)

    # ------------------------------------------------------------ công cụ, màu, độ dày
    def _select_tool(self, tool: ToolType) -> None:
        self.canvas.set_tool(tool)
        btn = self._tool_buttons.get(tool)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)
        if self.canvas.click_through:
            # Chọn công cụ vẽ khi đang xuyên chuột: tự quay lại chế độ Vẽ
            self.set_drawing_mode(True)

    def _select_color(self, hex_color: str) -> None:
        self.canvas.set_color(hex_color)
        self._refresh_swatches()

    def _refresh_swatches(self) -> None:
        current = self.canvas.engine.current_color.upper()
        for hex_color, swatch in self._swatches.items():
            active = hex_color.upper() == current
            border = "2px solid #FFFFFF" if active else "1.5px solid rgba(220,226,255,0.55)"
            swatch.setStyleSheet(
                f"QPushButton {{ background-color: {hex_color}; border: {border}; border-radius: 9px; padding: 0; }}"
                "QPushButton:hover { border: 2px solid #C7D0FF; }"
            )

    def _select_width(self, value: int) -> None:
        self.canvas.set_width(value)

    def _sync_history_buttons(self) -> None:
        for aid, enabled in (("undo", self.canvas.engine.can_undo()), ("redo", self.canvas.engine.can_redo())):
            btn = self.get_button(aid)
            if btn is not None:
                btn.setEnabled(enabled)

    def _on_whiteboard(self) -> None:
        mode = self.canvas.toggle_whiteboard()
        labels = {
            "transparent": "Bảng",
            "white": "Nền tối",
            "dark": "Trong suốt",
        }
        self.wb_btn.setText(labels[mode])
        self.schedule_fit_to_screen()
        self.raise_()
