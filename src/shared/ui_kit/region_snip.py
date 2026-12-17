"""RegionSnipOverlay — Lớp phủ kéo chọn vùng màn hình chuẩn HiDPI dùng chung."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from src.shared.capture import capture_region


class RegionSnipOverlay(QWidget):
    """Cho phép người dùng kéo chọn một khung chữ nhật trên màn hình rồi trả về CaptureResult."""

    region_captured = Signal(object)  # CaptureResult
    cancelled = Signal()

    def __init__(self, hint_text: str = "Kéo chuột chọn vùng cần chụp • Nhấn ESC để hủy") -> None:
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
        """Mở lớp phủ chọn vùng trên màn hình hiện tại chứa con trỏ chuột."""
        self._origin = None
        self._current = None
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        self.activateWindow()

    def _selection_rect(self) -> QRect:
        if self._origin is None or self._current is None:
            return QRect()
        return QRect(self._origin, self._current).normalized()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Nền tối mờ toàn màn hình, khoét lỗ trong suốt tại vùng đang chọn
        full_path = QPainterPath()
        full_path.addRect(self.rect())

        sel = self._selection_rect()
        if not sel.isNull() and sel.width() > 2 and sel.height() > 2:
            hole = QPainterPath()
            hole.addRect(sel)
            dim_path = full_path.subtracted(hole)
            painter.fillPath(dim_path, QColor(10, 15, 30, 135))

            # Viền sáng Indigo quanh vùng chọn
            pen = QPen(QColor("#818CF8"), 2)
            painter.setPen(pen)
            painter.drawRect(sel)

            # Nhãn kích thước vùng chọn
            size_label = f"{sel.width()} × {sel.height()} px"
            badge_rect = QRect(sel.left(), max(8, sel.top() - 28), 116, 22)
            painter.fillRect(badge_rect, QColor(15, 23, 42, 230))
            painter.setPen(QColor("#E0E7FF"))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, size_label)
        else:
            painter.fillPath(full_path, QColor(10, 15, 30, 120))

        # Banner hướng dẫn ở giữa phía trên
        banner = QRect((self.width() - 380) // 2, 24, 380, 34)
        painter.setBrush(QColor(15, 23, 42, 235))
        painter.setPen(QPen(QColor("#6366F1"), 1))
        painter.drawRoundedRect(banner, 10, 10)
        painter.setPen(QColor("#F8FAFC"))
        painter.drawText(banner, Qt.AlignmentFlag.AlignCenter, self._hint_text)

    def mousePressEvent(self, event: QMouseEvent) -> None:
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

            # Đợi 80ms để lớp phủ ẩn hoàn toàn trước khi chụp màn hình sạch
            QTimer.singleShot(80, lambda r=global_rect: self._finish_capture(r))

    def _finish_capture(self, global_rect: QRect) -> None:
        result = capture_region(global_rect)
        self.region_captured.emit(result)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            self.cancelled.emit()
        super().keyPressEvent(event)
