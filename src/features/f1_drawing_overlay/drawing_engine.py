"""DrawingEngine — Lõi vẽ chú thích của Gói 1 (Drawing Overlay).

Mã đầu mục công việc: F1-02, F1-03, F1-04, F1-05.

Thiết kế:
- ``actions``: danh sách thao tác đang hiển thị (thứ tự vẽ từ dưới lên trên).
- ``undo_stack`` / ``redo_stack``: lịch sử lệnh (thêm nét, tẩy, xóa toàn bộ) để Undo/Redo
  hoạt động thống nhất với mọi loại thao tác.
- Nét laser không vào lịch sử: lưu riêng trong ``laser_strokes`` và tự mờ dần.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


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


LASER_COLOR = "#E0314B"
LASER_FADE_SECONDS = 1.5
STAMP_MARGIN = 16
FREEHAND_TOOLS = (ToolType.PEN, ToolType.HIGHLIGHTER, ToolType.LASER, ToolType.ERASER)
SHAPE_TOOLS = (ToolType.ARROW, ToolType.RECT, ToolType.ELLIPSE)


@dataclass(eq=False)
class DrawAction:
    """Một thao tác vẽ lưu trong Undo/Redo stack.

    ``eq=False`` để so sánh theo định danh đối tượng (cần cho thao tác tẩy & hoàn tác).
    """

    tool: ToolType
    color: str
    width: int
    points: list[QPointF] = field(default_factory=list)
    text: str = ""
    rect: Optional[QRect] = None
    pixmap: Optional[QPixmap] = None
    boxed: bool = False  # Khung chữ nền tối (dán từ OCR) hay chữ thường (công cụ Text)
    font_size: int = 18
    finished_at: Optional[float] = None  # Mốc thời gian nhả chuột (dùng cho laser)
    _path: Optional[QPainterPath] = field(default=None, repr=False)
    _bounds: Optional[QRectF] = field(default=None, repr=False)

    # ---------------------------------------------------------------- hình học
    def smooth_path(self) -> QPainterPath:
        """Đường cong mượt qua các trung điểm (quadratic) cho bút tự do."""
        if self._path is None:
            self._path = build_smooth_path(self.points)
        return self._path

    def invalidate(self) -> None:
        self._path = None
        self._bounds = None

    def bounds(self) -> QRectF:
        """Khung bao (đã cộng nửa độ dày nét) để lọc nhanh khi tẩy."""
        if self._bounds is not None:
            return self._bounds
        if self.rect is not None and self.tool in (ToolType.TEXT, ToolType.IMAGE):
            self._bounds = QRectF(self.rect)
            return self._bounds
        if not self.points:
            return QRectF()
        xs = [p.x() for p in self.points]
        ys = [p.y() for p in self.points]
        pad = effective_width(self) / 2 + (arrow_head_length(self.width) if self.tool == ToolType.ARROW else 0)
        self._bounds = QRectF(min(xs) - pad, min(ys) - pad, max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad)
        return self._bounds


@dataclass
class _HistoryEntry:
    """Một lệnh trong lịch sử. kind: "add" | "erase" | "clear"."""

    kind: str
    items: list[tuple[int, DrawAction]]


# ------------------------------------------------------------------ tiện ích hình học
def build_smooth_path(points: list[QPointF]) -> QPainterPath:
    path = QPainterPath()
    if not points:
        return path
    path.moveTo(points[0])
    if len(points) == 1:
        path.lineTo(points[0] + QPointF(0.01, 0.01))  # chấm tròn khi chỉ nhấp chuột
        return path
    if len(points) == 2:
        path.lineTo(points[1])
        return path
    for idx in range(1, len(points) - 1):
        cur, nxt = points[idx], points[idx + 1]
        mid = QPointF((cur.x() + nxt.x()) / 2, (cur.y() + nxt.y()) / 2)
        path.quadTo(cur, mid)
    path.lineTo(points[-1])
    return path


def effective_width(action: DrawAction) -> float:
    if action.tool == ToolType.HIGHLIGHTER:
        return max(16, action.width * 4)
    if action.tool == ToolType.LASER:
        return max(6.0, action.width * 1.5)
    return float(action.width)


def arrow_head_length(width: int) -> float:
    return max(14.0, width * 4.0)


def arrow_wings(start: QPointF, tip: QPointF, width: int) -> tuple[QPointF, QPointF]:
    """Hai cánh mũi tên đối xứng qua thân, góc mở 28 độ."""
    dx, dy = tip.x() - start.x(), tip.y() - start.y()
    length = math.hypot(dx, dy)
    head = min(arrow_head_length(width), max(length * 0.6, 6.0))
    angle = math.atan2(dy, dx)
    spread = math.radians(28)
    left = QPointF(tip.x() - head * math.cos(angle - spread), tip.y() - head * math.sin(angle - spread))
    right = QPointF(tip.x() - head * math.cos(angle + spread), tip.y() - head * math.sin(angle + spread))
    return left, right


def _dist_point_segment(p: QPointF, a: QPointF, b: QPointF) -> float:
    ax, ay, bx, by, px, py = a.x(), a.y(), b.x(), b.y(), p.x(), p.y()
    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _segments_intersect(a: QPointF, b: QPointF, c: QPointF, d: QPointF) -> bool:
    def cross(o: QPointF, p: QPointF, q: QPointF) -> float:
        return (p.x() - o.x()) * (q.y() - o.y()) - (p.y() - o.y()) * (q.x() - o.x())

    d1, d2 = cross(c, d, a), cross(c, d, b)
    d3, d4 = cross(a, b, c), cross(a, b, d)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def _dist_segment_segment(a: QPointF, b: QPointF, c: QPointF, d: QPointF) -> float:
    if _segments_intersect(a, b, c, d):
        return 0.0
    return min(
        _dist_point_segment(a, c, d),
        _dist_point_segment(b, c, d),
        _dist_point_segment(c, a, b),
        _dist_point_segment(d, a, b),
    )


def _ellipse_polygon(rect: QRectF, steps: int = 48) -> list[QPointF]:
    cx, cy = rect.center().x(), rect.center().y()
    rx, ry = rect.width() / 2, rect.height() / 2
    pts = [QPointF(cx + rx * math.cos(2 * math.pi * i / steps), cy + ry * math.sin(2 * math.pi * i / steps)) for i in range(steps)]
    pts.append(pts[0])
    return pts


def _rect_polygon(rect: QRectF) -> list[QPointF]:
    return [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft(), rect.topLeft()]


def action_outline(action: DrawAction) -> list[list[QPointF]]:
    """Danh sách các polyline mô tả hình dạng của nét để đo khoảng cách khi tẩy."""
    if not action.points:
        return []
    if action.tool == ToolType.RECT:
        return [_rect_polygon(QRectF(action.points[0], action.points[-1]).normalized())]
    if action.tool == ToolType.ELLIPSE:
        return [_ellipse_polygon(QRectF(action.points[0], action.points[-1]).normalized())]
    if action.tool == ToolType.ARROW:
        start, tip = action.points[0], action.points[-1]
        left, right = arrow_wings(start, tip, action.width)
        return [[start, tip], [left, tip, right]]
    return [action.points]


def shape_rect(action: DrawAction) -> QRectF:
    return QRectF(action.points[0], action.points[-1]).normalized()


class DrawingEngine:
    """Quản lý danh sách nét vẽ, lịch sử Undo/Redo, tẩy và hàm render bằng QPainter."""

    def __init__(self) -> None:
        self.current_tool: ToolType = ToolType.PEN
        self.current_color: str = "#E0314B"
        self.current_width: int = 4
        self.actions: list[DrawAction] = []
        self.undo_stack: list[_HistoryEntry] = []
        self.redo_stack: list[_HistoryEntry] = []
        self.laser_strokes: list[DrawAction] = []
        self._active_action: Optional[DrawAction] = None
        self._erased_in_stroke: list[tuple[int, DrawAction]] = []
        self._last_erase_pos: Optional[QPointF] = None

    # ------------------------------------------------------------ trạng thái
    @property
    def is_drawing(self) -> bool:
        return self._active_action is not None

    def can_undo(self) -> bool:
        return bool(self.undo_stack)

    def can_redo(self) -> bool:
        return bool(self.redo_stack)

    def eraser_radius(self) -> float:
        return max(10.0, self.current_width * 2.5)

    # ------------------------------------------------------------ nét vẽ chuột
    def begin_stroke(self, pos: QPointF) -> None:
        """Bắt đầu một nét vẽ mới khi nhấn chuột trái."""
        tool = self.current_tool
        if tool in (ToolType.TEXT, ToolType.IMAGE):
            return  # Văn bản do ô nhập trên lớp phủ xử lý, ảnh chỉ đến từ EventBus
        if tool == ToolType.ERASER:
            self._erased_in_stroke = []
            self._last_erase_pos = QPointF(pos)
            self._active_action = DrawAction(tool=tool, color="#FFFFFF", width=self.current_width, points=[QPointF(pos)])
            self._erase_at(QPointF(pos), QPointF(pos))
            return
        color = LASER_COLOR if tool == ToolType.LASER else self.current_color
        points = [QPointF(pos)]
        if tool in SHAPE_TOOLS:
            points.append(QPointF(pos))
        self._active_action = DrawAction(tool=tool, color=color, width=self.current_width, points=points)

    def update_stroke(self, pos: QPointF) -> None:
        """Cập nhật tọa độ khi kéo chuột (preview live cho hình & mũi tên)."""
        action = self._active_action
        if action is None:
            return
        pos = QPointF(pos)
        if action.tool == ToolType.ERASER:
            prev = self._last_erase_pos or pos
            self._erase_at(prev, pos)
            self._last_erase_pos = pos
            action.points = [pos]
            return
        if action.tool in SHAPE_TOOLS:
            action.points[-1] = pos
            action.invalidate()
            return
        last = action.points[-1]
        if abs(last.x() - pos.x()) + abs(last.y() - pos.y()) < 1.5:
            return  # Bỏ điểm quá sát để nét không răng cưa
        action.points.append(pos)
        action.invalidate()

    def end_stroke(self) -> None:
        """Kết thúc nét vẽ: lưu vào lịch sử, ghi lệnh tẩy, hoặc chuyển laser sang trạng thái mờ dần."""
        action = self._active_action
        self._active_action = None
        if action is None:
            return
        if action.tool == ToolType.ERASER:
            if self._erased_in_stroke:
                self._push_history(_HistoryEntry("erase", list(self._erased_in_stroke)))
            self._erased_in_stroke = []
            self._last_erase_pos = None
            return
        if action.tool == ToolType.LASER:
            action.finished_at = time.monotonic()
            self.laser_strokes.append(action)
            return
        if action.tool in SHAPE_TOOLS:
            p1, p2 = action.points[0], action.points[-1]
            if abs(p1.x() - p2.x()) < 3 and abs(p1.y() - p2.y()) < 3:
                return  # Nhấp chuột không kéo: bỏ qua hình rỗng
        self._commit_new(action)

    def cancel_stroke(self) -> None:
        """Hủy nét đang vẽ dở (ví dụ khi chuyển sang chế độ xuyên chuột)."""
        if self._active_action is not None and self._active_action.tool == ToolType.ERASER:
            self.end_stroke()
            return
        self._active_action = None

    # ------------------------------------------------------------ laser
    def has_live_laser(self) -> bool:
        return bool(self.laser_strokes) or (
            self._active_action is not None and self._active_action.tool == ToolType.LASER
        )

    def prune_lasers(self, now: Optional[float] = None) -> bool:
        """Loại bỏ nét laser đã mờ hết. Trả về True nếu vẫn còn laser cần vẽ."""
        now = time.monotonic() if now is None else now
        self.laser_strokes = [
            s for s in self.laser_strokes if s.finished_at is None or now - s.finished_at < LASER_FADE_SECONDS
        ]
        return self.has_live_laser()

    def clear_lasers(self) -> None:
        self.laser_strokes.clear()
        if self._active_action is not None and self._active_action.tool == ToolType.LASER:
            self._active_action = None

    # ------------------------------------------------------------ văn bản & stamp
    @staticmethod
    def text_font(size: int, boxed: bool) -> QFont:
        font = QFont("Segoe UI")
        font.setPixelSize(size)
        font.setWeight(QFont.Weight.DemiBold if boxed else QFont.Weight.Bold)
        return font

    def text_font_size(self) -> int:
        return 14 + self.current_width * 2

    def add_text(self, text: str, top_left: QPointF, bounds: Optional[QRect] = None) -> Optional[DrawAction]:
        """[F1-03] Lưu chữ gõ tại chỗ bằng công cụ Text vào lịch sử Undo."""
        text = text.strip()
        if not text:
            return None
        size = self.text_font_size()
        metrics = QFontMetrics(self.text_font(size, boxed=False))
        rect = QRect(top_left.toPoint(), metrics.size(0, text)).adjusted(0, 0, 6, 4)
        if bounds is not None:
            rect = self._clamp_rect(rect, bounds, margin=4)
        action = DrawAction(
            tool=ToolType.TEXT, color=self.current_color, width=self.current_width,
            text=text, rect=rect, boxed=False, font_size=size,
        )
        self._commit_new(action)
        return action

    def add_stamped_text(self, text: str, rect: Optional[QRect] = None, bounds: Optional[QRect] = None) -> DrawAction:
        """[F1-05] Dán khung chữ sạch (OCR từ F2) — tự xuống dòng, không tràn mép màn hình."""
        bounds = bounds or QRect(0, 0, 1280, 720)
        size = 18
        font = self.text_font(size, boxed=True)
        metrics = QFontMetrics(font)
        pad_x, pad_y = 16, 12
        max_text_w = max(160, min(720, bounds.width() - 2 * STAMP_MARGIN - 2 * pad_x))
        if rect is not None and rect.width() >= 160:
            max_text_w = min(max_text_w, max(rect.width() - 2 * pad_x, 160))
        flags = int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap)
        text_box = metrics.boundingRect(QRect(0, 0, max_text_w, 100000), flags, text)
        width = max(text_box.width(), 120) + 2 * pad_x
        height = max(text_box.height() + 2 * pad_y, rect.height() if rect is not None else 0, 48)
        height = min(height, bounds.height() - 2 * STAMP_MARGIN)
        if rect is not None:
            target = QRect(rect.topLeft(), QSize(width, height))
        else:
            target = QRect(0, 0, width, height)
            target.moveCenter(QPoint(bounds.center().x(), bounds.top() + bounds.height() // 3))
            target = self._avoid_overlap(target, bounds)
        target = self._clamp_rect(target, bounds)
        action = DrawAction(
            tool=ToolType.TEXT, color="#FFFFFF", width=self.current_width,
            text=text, rect=target, boxed=True, font_size=size,
        )
        self._commit_new(action)
        return action

    def add_stamped_pixmap(self, pixmap: QPixmap, rect: Optional[QRect] = None, bounds: Optional[QRect] = None) -> Optional[DrawAction]:
        """[F1-05] Dán ảnh đồ thị — giữ tỉ lệ, đủ lớn để đọc, căn trong màn hình."""
        if pixmap is None or pixmap.isNull():
            return None
        bounds = bounds or QRect(0, 0, 1280, 720)
        logical = pixmap.deviceIndependentSize()
        src_w, src_h = max(1.0, logical.width()), max(1.0, logical.height())

        if rect is not None and rect.width() > 0 and rect.height() > 0:
            box_w, box_h = float(rect.width()), float(rect.height())
        else:
            box_w, box_h = src_w, src_h
        # Ô đích tối thiểu 320x200 để đồ thị đọc được, tối đa 80% màn hình
        box_w = max(box_w, 320.0)
        box_h = max(box_h, 200.0)
        max_w = bounds.width() * 0.8
        max_h = bounds.height() * 0.8
        box_w, box_h = min(box_w, max_w), min(box_h, max_h)
        scale = min(box_w / src_w, box_h / src_h)
        draw_w, draw_h = max(1, round(src_w * scale)), max(1, round(src_h * scale))

        if rect is not None:
            target = QRect(rect.left(), rect.top(), draw_w, draw_h)
        else:
            target = QRect(0, 0, draw_w, draw_h)
            target.moveCenter(bounds.center())
            target = self._avoid_overlap(target, bounds)
        target = self._clamp_rect(target, bounds)
        action = DrawAction(
            tool=ToolType.IMAGE, color=self.current_color, width=self.current_width,
            rect=target, pixmap=pixmap,
        )
        self._commit_new(action)
        return action

    def _avoid_overlap(self, rect: QRect, bounds: QRect) -> QRect:
        """Stamp không kèm vị trí: dời xuống / sang phải để không đè lên stamp đang có."""
        stamps = [a.rect for a in self.actions if a.tool in (ToolType.TEXT, ToolType.IMAGE) and a.rect is not None]
        if not stamps:
            return rect
        candidate = QRect(rect)
        gap = 18
        for _ in range(24):
            clamped = self._clamp_rect(candidate, bounds)
            blocker = next((r for r in stamps if r.adjusted(-gap, -gap, gap, gap).intersects(clamped)), None)
            if blocker is None:
                return clamped
            # Ưu tiên đặt ngay dưới stamp đang chắn; hết chỗ thì chuyển sang cột bên phải
            below = QRect(clamped)
            below.moveTop(blocker.bottom() + gap)
            if below.bottom() <= bounds.bottom() - STAMP_MARGIN:
                candidate = below
            else:
                candidate = QRect(clamped)
                candidate.moveLeft(blocker.right() + gap)
                candidate.moveTop(bounds.top() + STAMP_MARGIN)
                if candidate.right() > bounds.right() - STAMP_MARGIN:
                    break
        return rect

    @staticmethod
    def _clamp_rect(rect: QRect, bounds: QRect, margin: int = STAMP_MARGIN) -> QRect:
        """Đẩy khung vào trong màn hình (và thu nhỏ nếu lớn hơn vùng hiển thị)."""
        area = bounds.adjusted(margin, margin, -margin, -margin)
        result = QRect(rect)
        if result.width() > area.width():
            result.setWidth(area.width())
        if result.height() > area.height():
            result.setHeight(area.height())
        x = min(max(result.left(), area.left()), area.right() - result.width() + 1)
        y = min(max(result.top(), area.top()), area.bottom() - result.height() + 1)
        result.moveTo(x, y)
        return result

    # ------------------------------------------------------------ tẩy
    def _hits(self, action: DrawAction, a: QPointF, b: QPointF, radius: float) -> bool:
        """Đường tẩy (đoạn a→b, bán kính radius) có chạm vào nét này không."""
        reach = radius + effective_width(action) / 2
        sweep = QRectF(a, b).normalized().adjusted(-reach, -reach, reach, reach)
        bounds = action.bounds()
        if not bounds.isValid() and not action.points:
            return False
        if action.tool in (ToolType.TEXT, ToolType.IMAGE) and action.rect is not None:
            area = QRectF(action.rect)
            if area.contains(a) or area.contains(b):
                return True
            return any(
                _dist_segment_segment(a, b, p, q) <= radius
                for p, q in zip(_rect_polygon(area), _rect_polygon(area)[1:])
            )
        if not sweep.intersects(bounds.adjusted(-1, -1, 1, 1)):
            return False
        for polyline in action_outline(action):
            if len(polyline) == 1:
                if _dist_point_segment(polyline[0], a, b) <= reach:
                    return True
                continue
            for p, q in zip(polyline, polyline[1:]):
                if _dist_segment_segment(a, b, p, q) <= reach:
                    return True
        return False

    def _erase_at(self, a: QPointF, b: QPointF) -> None:
        radius = self.eraser_radius()
        # Duyệt từ trên xuống để nét nằm trên cùng bị xóa trước; ghi lại vị trí để hoàn tác
        idx = len(self.actions) - 1
        while idx >= 0:
            action = self.actions[idx]
            if self._hits(action, a, b, radius):
                self.actions.pop(idx)
                self._erased_in_stroke.append((idx, action))
            idx -= 1

    def hit_test(self, pos: QPointF) -> Optional[DrawAction]:
        """Trả về nét trên cùng nằm dưới con trỏ (dùng cho kiểm thử / mở rộng)."""
        for action in reversed(self.actions):
            if self._hits(action, pos, pos, self.eraser_radius()):
                return action
        return None

    # ------------------------------------------------------------ lịch sử
    def _commit_new(self, action: DrawAction) -> None:
        self.actions.append(action)
        self._push_history(_HistoryEntry("add", [(len(self.actions) - 1, action)]))

    def _push_history(self, entry: _HistoryEntry) -> None:
        self.undo_stack.append(entry)
        self.redo_stack.clear()

    def _apply(self, entry: _HistoryEntry) -> None:
        if entry.kind == "add":
            for idx, action in entry.items:
                self.actions.insert(min(idx, len(self.actions)), action)
        elif entry.kind in ("erase", "clear"):
            for _idx, action in entry.items:
                if action in self.actions:
                    self.actions.remove(action)

    def _revert(self, entry: _HistoryEntry) -> None:
        if entry.kind == "add":
            for _idx, action in entry.items:
                if action in self.actions:
                    self.actions.remove(action)
        elif entry.kind in ("erase", "clear"):
            # Chèn lại theo thứ tự ngược với lúc xóa để khôi phục đúng lớp vẽ
            for idx, action in reversed(entry.items):
                self.actions.insert(min(idx, len(self.actions)), action)

    def undo(self) -> bool:
        """[F1-04] Hoàn tác thao tác gần nhất (vẽ, tẩy, dán hoặc xóa toàn bộ)."""
        if self._active_action is not None or not self.undo_stack:
            return False
        entry = self.undo_stack.pop()
        self._revert(entry)
        self.redo_stack.append(entry)
        return True

    def redo(self) -> bool:
        """[F1-04] Làm lại thao tác vừa hoàn tác."""
        if self._active_action is not None or not self.redo_stack:
            return False
        entry = self.redo_stack.pop()
        self._apply(entry)
        self.undo_stack.append(entry)
        return True

    def clear(self) -> bool:
        """[F1-04] Xóa toàn bộ nét vẽ (có thể Undo để lấy lại)."""
        self._active_action = None
        self.clear_lasers()
        if not self.actions:
            return False
        items = [(idx, action) for idx, action in enumerate(self.actions)]
        # Xóa từ cuối lên đầu để chỉ số ghi lại khớp khi khôi phục ngược
        items.reverse()
        self.actions.clear()
        self._push_history(_HistoryEntry("clear", items))
        return True

    def reset(self) -> None:
        """Xóa sạch cả lịch sử (dùng khi hủy plugin)."""
        self.actions.clear()
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.laser_strokes.clear()
        self._active_action = None

    # ------------------------------------------------------------ render
    def render(self, painter: QPainter, now: Optional[float] = None) -> None:
        """Vẽ toàn bộ nét đã lưu, nét đang kéo và laser đang mờ dần."""
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        for action in self.actions:
            self._render_action(painter, action)

        now = time.monotonic() if now is None else now
        for stroke in self.laser_strokes:
            age = now - (stroke.finished_at or now)
            opacity = max(0.0, 1.0 - age / LASER_FADE_SECONDS)
            if opacity > 0:
                self._render_laser(painter, stroke, opacity)

        active = self._active_action
        if active is not None and active.tool != ToolType.ERASER:
            if active.tool == ToolType.LASER:
                self._render_laser(painter, active, 1.0)
            else:
                self._render_action(painter, active)

    def _render_laser(self, painter: QPainter, action: DrawAction, opacity: float) -> None:
        path = action.smooth_path()
        painter.save()
        painter.setOpacity(opacity)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        base = effective_width(action)
        glow = QColor(LASER_COLOR)
        glow.setAlpha(60)
        painter.setPen(QPen(glow, base * 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
        painter.setPen(QPen(QColor(LASER_COLOR), base, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
        core = QColor("#FF8A9B")
        painter.setPen(QPen(core, max(1.2, base * 0.22), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
        painter.restore()

    def _render_action(self, painter: QPainter, action: DrawAction) -> None:
        if action.tool == ToolType.IMAGE and action.pixmap is not None and action.rect is not None:
            painter.save()
            if action.pixmap.hasAlphaChannel():
                # Ảnh nền trong suốt (đồ thị "xóa phông"): dán thẳng lên slide, không lót thẻ trắng
                painter.drawPixmap(QRectF(action.rect), action.pixmap, QRectF(action.pixmap.rect()))
                painter.restore()
                return
            frame = QRectF(action.rect).adjusted(-6, -6, 6, 6)
            painter.setPen(QPen(QColor("#9BA8D4"), 1.2))
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRoundedRect(frame, 10, 10)
            painter.drawPixmap(QRectF(action.rect), action.pixmap, QRectF(action.pixmap.rect()))
            painter.setPen(QPen(QColor("#3E4BF5"), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(frame, 10, 10)
            painter.restore()
            return

        if action.tool == ToolType.TEXT and action.rect is not None:
            painter.save()
            if action.boxed:
                painter.setBrush(QColor(11, 16, 72, 242))
                painter.setPen(QPen(QColor("#C7D0FF"), 1.5))
                painter.drawRoundedRect(QRectF(action.rect), 12, 12)
                painter.setPen(QColor("#FFFFFF"))
                painter.setFont(self.text_font(action.font_size, boxed=True))
                painter.drawText(
                    action.rect.adjusted(16, 12, -16, -12),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
                    action.text,
                )
            else:
                painter.setPen(QColor(action.color))
                painter.setFont(self.text_font(action.font_size, boxed=False))
                painter.drawText(action.rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, action.text)
            painter.restore()
            return

        if not action.points:
            return

        color = QColor(action.color)
        if action.tool == ToolType.HIGHLIGHTER:
            color.setAlpha(95)
        pen = QPen(color, effective_width(action), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.save()
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if action.tool == ToolType.RECT:
            painter.drawRect(shape_rect(action))
        elif action.tool == ToolType.ELLIPSE:
            painter.drawEllipse(shape_rect(action))
        elif action.tool == ToolType.ARROW:
            start, tip = action.points[0], action.points[-1]
            if math.hypot(tip.x() - start.x(), tip.y() - start.y()) >= 2:
                left, right = arrow_wings(start, tip, action.width)
                arrow = QPainterPath(start)
                arrow.lineTo(tip)
                arrow.moveTo(left)
                arrow.lineTo(tip)
                arrow.lineTo(right)
                painter.drawPath(arrow)
        else:
            painter.drawPath(action.smooth_path())
        painter.restore()
