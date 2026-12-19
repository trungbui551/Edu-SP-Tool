"""RegionSnipOverlay — Khung kéo chọn vùng màn hình chuẩn kỹ thuật Drafting Slate."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from src.shared.capture import capture_region


class RegionSnipOverlay(QWidget):
    """Lớp phủ kéo chọn vùng chữ nhật với thước đo pixel chính xác, trả về CaptureResult."""

    region_captured = Signal(object)  # CaptureResult
    cancelled = Signal()

    def __init__(self, hint_text: str = "Kéo chuột để chọn vùng chụp (Esc hoặc chuột phải để hủy)") -> None:
        super().__init__(None)
        self._hint_text = hint_text
        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def start_snip(self) -> None:
        self._origin = None
        self._current = None
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()  # để Esc hủy được ngay

    def _selection_rect(self) -> QRect:
        if self._origin is None or self._current is None:
            return QRect()
        return QRect(self._origin, self._current).normalized()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        full_path = QPainterPath()
        full_path.addRect(self.rect())

        sel = self._selection_rect()
        if not sel.isNull() and sel.width() > 2 and sel.height() > 2:
            hole = QPainterPath()
            hole.addRect(sel)
            dim_path = full_path.subtracted(hole)
            painter.fillPath(dim_path, QColor(2, 3, 46, 155))

            # Viền sáng Periwinkle + vạch góc trắng
            painter.setPen(QPen(QColor("#7E8BFF"), 1.6))
            painter.drawRect(sel)

            tick = 8
            painter.setPen(QPen(QColor("#FFFFFF"), 2))
            for cx, cy, dx, dy in (
                (sel.left(), sel.top(), tick, tick),
                (sel.right(), sel.top(), -tick, tick),
                (sel.left(), sel.bottom(), tick, -tick),
                (sel.right(), sel.bottom(), -tick, -tick),
            ):
                painter.drawLine(cx, cy, cx + dx, cy)
                painter.drawLine(cx, cy, cx, cy + dy)

            size_label = f"{sel.width()} x {sel.height()} px"
            badge_rect = QRect(sel.left(), max(8, sel.top() - 28), 116, 22)
            painter.fillRect(badge_rect, QColor(10, 14, 78, 240))
            painter.setPen(QPen(QColor("#C8D0FF"), 1))
            painter.drawRect(badge_rect)
            painter.setFont(QFont("Consolas", 10))
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, size_label)
        else:
            painter.fillPath(full_path, QColor(2, 3, 46, 138))

        banner = QRect((self.width() - 370) // 2, 24, 370, 36)
        painter.setBrush(QColor(12, 16, 86, 244))
        painter.setPen(QPen(QColor("#C8D0FF"), 1))
        painter.drawRoundedRect(banner, 18, 18)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(banner, Qt.AlignmentFlag.AlignCenter, self._hint_text)

    def cancel(self) -> None:
        """Thoát màn khoanh vùng (Esc hoặc chuột phải), trả màn hình lại cho người dùng."""
        self._origin = None
        self._current = None
        self.hide()
        self.cancelled.emit()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
            self._current = self._origin
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._origin is not None:
            self._current = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._origin is not None:
            self._current = event.position().toPoint()
            local_rect = self._selection_rect()
            global_top_left = self.mapToGlobal(local_rect.topLeft())
            global_rect = QRect(global_top_left, local_rect.size())
            self.hide()

            if global_rect.width() < 12 or global_rect.height() < 12:
                self.cancelled.emit()
                return

            QTimer.singleShot(80, lambda r=global_rect: self._finish_capture(r))

    def _finish_capture(self, global_rect: QRect) -> None:
        result = capture_region(global_rect)
        self.region_captured.emit(result)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()
            return
        super().keyPressEvent(event)
