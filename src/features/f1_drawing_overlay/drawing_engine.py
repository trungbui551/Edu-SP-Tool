"""DrawingEngine — Khung lõi vẽ chú thích cho Thành viên 1 triển khai.

Mã đầu mục công việc liên quan: F1-02, F1-03, F1-04, F1-05.
Nhóm trưởng đã tạo sẵn cấu trúc dữ liệu mẫu & vẽ bút cơ bản để Prototype hoạt động ngay.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap


class ToolType(str, Enum):
    PEN = "pen"
    HIGHLIGHTER = "highlighter"
    LASER = "laser"
    ARROW = "arrow"
    RECT = "rect"
    ELLIPSE = "ellipse"
    TEXT = "text"
    IMAGE = "image"
    ERASER = "eraser"


@dataclass
class DrawAction:
    """Một thao tác vẽ lưu trong Undo/Redo stack."""

    tool: ToolType
    color: str
    width: int
    points: list[QPointF] = field(default_factory=list)
    text: str = ""
    rect: Optional[QRect] = None
    pixmap: Optional[QPixmap] = None


class DrawingEngine:
    """Quản lý danh sách nét vẽ, Undo/Redo và hàm render bằng QPainter."""

    def __init__(self) -> None:
        self.current_tool: ToolType = ToolType.PEN
        self.current_color: str = "#EF4444"
        self.current_width: int = 4
        self.actions: list[DrawAction] = []
        self.redo_stack: list[DrawAction] = []
        self._active_action: Optional[DrawAction] = None

    def begin_stroke(self, pos: QPointF) -> None:
        """Bắt đầu một nét vẽ mới khi nhấn chuột trái."""
        self.redo_stack.clear()
        self._active_action = DrawAction(
            tool=self.current_tool,
            color=self.current_color,
            width=self.current_width,
            points=[pos],
        )

    def update_stroke(self, pos: QPointF) -> None:
        """Cập nhật tọa độ khi kéo chuột."""
        if self._active_action is None:
            return
        self._active_action.points.append(pos)

    def end_stroke(self) -> None:
        """Kết thúc nét vẽ và đẩy vào lịch sử Undo."""
        if self._active_action is None:
            return
        # TODO [F1-03]: Nếu tool == ToolType.LASER, gắn timestamp để tự mờ dần sau ~1.5 giây
        # TODO [F1-02]: Nếu tool == ToolType.ERASER, xóa các nét vẽ giao với nét tẩy thay vì lưu nét mới
        self.actions.append(self._active_action)
        self._active_action = None

    def add_stamped_text(self, text: str, rect: Optional[QRect] = None) -> None:
        """[F1-05] Dán văn bản sạch (nhận từ OCR F2 qua EventBus) lên lớp phủ."""
        target = rect or QRect(220, 180, 420, 72)
        self.redo_stack.clear()
        self.actions.append(
            DrawAction(
                tool=ToolType.TEXT,
                color=self.current_color,
                width=self.current_width,
                text=text,
                rect=target,
            )
        )

    def add_stamped_pixmap(self, pixmap: QPixmap, rect: Optional[QRect] = None) -> None:
        """[F1-05] Dán ảnh đồ thị/hình minh họa (nhận từ F2 qua EventBus) lên lớp phủ."""
        target = rect or QRect(240, 160, pixmap.width(), pixmap.height())
        if target.width() < 260 or target.height() < 160:
            target = QRect(target.left(), target.top(), max(320, pixmap.width()), max(200, pixmap.height()))
        self.redo_stack.clear()
        self.actions.append(
            DrawAction(
                tool=ToolType.IMAGE,
                color=self.current_color,
                width=self.current_width,
                rect=target,
                pixmap=pixmap,
            )
        )

    def undo(self) -> None:
        """[F1-04] Hoàn tác thao tác gần nhất."""
        if self.actions:
            self.redo_stack.append(self.actions.pop())

    def redo(self) -> None:
        """[F1-04] Làm lại thao tác vừa hoàn tác."""
        if self.redo_stack:
            self.actions.append(self.redo_stack.pop())

    def clear(self) -> None:
        """[F1-04] Xóa toàn bộ nét vẽ hiện tại."""
        self.actions.clear()
        self.redo_stack.clear()
        self._active_action = None

    def render(self, painter: QPainter) -> None:
        """Vẽ toàn bộ các nét đã lưu và nét đang kéo."""
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        all_items = list(self.actions)
        if self._active_action is not None:
            all_items.append(self._active_action)

        for action in all_items:
            self._render_action(painter, action)

    def _render_action(self, painter: QPainter, action: DrawAction) -> None:
        if action.tool == ToolType.IMAGE and action.pixmap is not None and action.rect is not None:
            painter.save()
            painter.drawPixmap(action.rect, action.pixmap)
            painter.setPen(QPen(QColor("#3E4BF5"), 1.5))
            painter.drawRoundedRect(action.rect, 10, 10)
            painter.restore()
            return

        if action.tool == ToolType.TEXT and action.rect is not None:
            # Khung chữ in sạch khi dán từ OCR hoặc công cụ Text
            painter.save()
            painter.setBrush(QColor(10, 14, 78, 242))
            painter.setPen(QPen(QColor("#C8D0FF"), 1.5))
            painter.drawRoundedRect(action.rect, 12, 12)
            painter.setPen(QColor("#FFFFFF"))
            font = QFont("Segoe UI", 14, QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.drawText(
                action.rect.adjusted(12, 8, -12, -8),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
                action.text,
            )
            painter.restore()
            return

        if len(action.points) < 2:
            return

        color = QColor(action.color)
        width = action.width
        if action.tool == ToolType.HIGHLIGHTER:
            color.setAlpha(95)
            width = max(16, action.width * 4)

        pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        # TODO [F1-03]: Bổ sung logic vẽ chuẩn cho ARROW (đầu mũi tên), RECT, ELLIPSE, LASER (mờ dần)
        if action.tool == ToolType.RECT:
            p1, p2 = action.points[0], action.points[-1]
            painter.drawRect(QRect(p1.toPoint(), p2.toPoint()).normalized())
        elif action.tool == ToolType.ELLIPSE:
            p1, p2 = action.points[0], action.points[-1]
            painter.drawEllipse(QRect(p1.toPoint(), p2.toPoint()).normalized())
        else:
            for idx in range(len(action.points) - 1):
                painter.drawLine(action.points[idx], action.points[idx + 1])
