"""MathGraphService & MathPlotWidget — Phân tích công thức và vẽ đồ thị 2D trực tiếp.

Mã đầu mục công việc liên quan: F2-07 (Thành viên 2).
Dùng AST whitelist + QPainter thuần để vẽ tức thì (<5ms) mà không cần cài matplotlib/numpy.
"""

from __future__ import annotations

import ast
import math
import operator
from typing import Optional

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from src.shared.ai_client import AIWorkerThread, MultiProviderAIClient

_SAFE_FUNCS = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "sqrt": math.sqrt,
    "abs": abs,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "ln": math.log,
    "floor": math.floor,
    "ceil": math.ceil,
}
_SAFE_CONSTS = {"pi": math.pi, "e": math.e}
_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}
_SAFE_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def safe_eval_math(expression: str, x_value: float) -> Optional[float]:
    """Đánh giá an toàn biểu thức f(x) bằng cây AST (chặn hoàn toàn mã độc)."""
    expr = expression.strip().replace("^", "**")
    if expr.lower().startswith("y="):
        expr = expr[2:].strip()
    elif expr.lower().startswith("y ="):
        expr = expr[3:].strip()
    if not expr or expr.upper() == "NONE":
        return None

    try:
        tree = ast.parse(expr, mode="eval")
        val = _eval_node(tree.body, x_value)
        if val is None or not math.isfinite(val) or abs(val) > 1e6:
            return None
        return float(val)
    except Exception:
        return None


def _eval_node(node: ast.AST, x_val: float) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id == "x":
            return x_val
        if node.id in _SAFE_CONSTS:
            return _SAFE_CONSTS[node.id]
        raise ValueError(f"Biến không hợp lệ: {node.id}")
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
        return _SAFE_BINOPS[type(node.op)](_eval_node(node.left, x_val), _eval_node(node.right, x_val))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
        return _SAFE_UNARYOPS[type(node.op)](_eval_node(node.operand, x_val))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        args = [_eval_node(a, x_val) for a in node.args]
        return float(_SAFE_FUNCS[node.func.id](*args))
    raise ValueError("Biểu thức không được hỗ trợ")


def parse_formula_response(raw_text: str) -> tuple[str, float, float, str]:
    """Tách EXPRESSION, X_RANGE và phần chú thích Markdown từ phản hồi của AI."""
    expr = ""
    x_min, x_max = -5.0, 5.0
    lines = raw_text.splitlines()
    body_start = 0

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.upper().startswith("EXPRESSION:"):
            expr = stripped.split(":", 1)[1].strip()
        elif stripped.upper().startswith("X_RANGE:"):
            raw_range = stripped.split(":", 1)[1].strip()
            parts = [p.strip() for p in raw_range.split(",")]
            if len(parts) == 2:
                try:
                    x_min, x_max = float(parts[0]), float(parts[1])
                except ValueError:
                    pass
        elif stripped == "---":
            body_start = idx + 1
            break

    explanation_md = "\n".join(lines[body_start:]).strip() if body_start else raw_text.strip()
    if expr.upper() == "NONE":
        expr = ""
    return expr, x_min, x_max, explanation_md


class FormulaGraphService:
    """Đóng gói lời gọi AI phân tích công thức và sinh đồ thị chạy nền."""

    def __init__(self, ai_client: MultiProviderAIClient) -> None:
        self.ai_client = ai_client

    def build_worker(self, image_b64: str) -> AIWorkerThread:
        return AIWorkerThread(self.ai_client.analyze_formula_and_graph, image_b64=image_b64)


class MathPlotWidget(QWidget):
    """Khung vẽ đồ thị hàm số y = f(x) sắc nét theo chuẩn Blue & White High-Contrast."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.expression: str = ""
        self.x_min: float = -5.0
        self.x_max: float = 5.0
        self.setMinimumHeight(210)

    def plot(self, expression: str, x_min: float = -5.0, x_max: float = 5.0) -> None:
        self.expression = expression.strip()
        self.x_min = min(x_min, x_max - 0.5)
        self.x_max = max(x_max, x_min + 0.5)
        self.update()

    def render_to_pixmap(self) -> QPixmap:
        """Xuất khung đồ thị thành QPixmap sắc nét để dán thẳng lên màn hình giảng dạy."""
        pixmap = QPixmap(self.size())
        pixmap.fill(QColor("#FFFFFF"))
        self.render(pixmap)
        return pixmap

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.setBrush(QColor("#FFFFFF"))
        painter.setPen(QPen(QColor("#C5CEE8"), 1.2))
        painter.drawRoundedRect(rect, 12, 12)

        plot_rect = rect.adjusted(38, 18, -18, -28)
        if plot_rect.width() < 40 or plot_rect.height() < 40:
            return

        if not self.expression:
            painter.setPen(QColor("#5D6794"))
            painter.drawText(
                plot_rect,
                Qt.AlignmentFlag.AlignCenter,
                "Nhập hàm số y = f(x) hoặc khoanh vùng công thức để vẽ đồ thị.",
            )
            return

        # Lấy mẫu 260 điểm để tính miền y tự động và đường cong mượt
        samples = 260
        pts: list[Optional[tuple[float, float]]] = []
        valid_ys: list[float] = []
        for i in range(samples + 1):
            x = self.x_min + (self.x_max - self.x_min) * (i / samples)
            y = safe_eval_math(self.expression, x)
            if y is not None and abs(y) < 1e4:
                pts.append((x, y))
                valid_ys.append(y)
            else:
                pts.append(None)

        if not valid_ys:
            painter.setPen(QColor("#B91C3C"))
            painter.drawText(plot_rect, Qt.AlignmentFlag.AlignCenter, f"Không thể vẽ biểu thức: {self.expression}")
            return

        y_min, y_max = min(valid_ys), max(valid_ys)
        if abs(y_max - y_min) < 1e-4:
            y_min -= 2.0
            y_max += 2.0
        pad = (y_max - y_min) * 0.16
        y_min = min(y_min - pad, -0.5)
        y_max = max(y_max + pad, 0.5)

        def to_screen(x: float, y: float) -> QPointF:
            sx = plot_rect.left() + (x - self.x_min) / (self.x_max - self.x_min) * plot_rect.width()
            sy = plot_rect.bottom() - (y - y_min) / (y_max - y_min) * plot_rect.height()
            return QPointF(sx, sy)

        # 1. Vẽ lưới tọa độ mảnh
        painter.setPen(QPen(QColor("#E7ECF8"), 1))
        for k in range(1, 6):
            gx = plot_rect.left() + plot_rect.width() * (k / 6)
            gy = plot_rect.top() + plot_rect.height() * (k / 6)
            painter.drawLine(QPointF(gx, plot_rect.top()), QPointF(gx, plot_rect.bottom()))
            painter.drawLine(QPointF(plot_rect.left(), gy), QPointF(plot_rect.right(), gy))

        # 2. Vẽ trục tọa độ Ox và Oy màu xanh đêm đậm
        painter.setPen(QPen(QColor("#0B1048"), 1.5))
        if self.x_min <= 0 <= self.x_max:
            x0 = to_screen(0, 0).x()
            painter.drawLine(QPointF(x0, plot_rect.top()), QPointF(x0, plot_rect.bottom()))
        if y_min <= 0 <= y_max:
            y0 = to_screen(0, 0).y()
            painter.drawLine(QPointF(plot_rect.left(), y0), QPointF(plot_rect.right(), y0))

        # Nhãn biên tọa độ gọn gàng
        painter.setFont(QFont("Consolas", 8))
        painter.setPen(QColor("#55608D"))
        painter.drawText(QRect(plot_rect.left() - 2, plot_rect.bottom() + 4, 48, 16), Qt.AlignmentFlag.AlignLeft, f"{self.x_min:g}")
        painter.drawText(QRect(plot_rect.right() - 46, plot_rect.bottom() + 4, 48, 16), Qt.AlignmentFlag.AlignRight, f"{self.x_max:g}")
        painter.drawText(QRect(4, plot_rect.top() - 4, 30, 16), Qt.AlignmentFlag.AlignRight, f"{y_max:.1f}")
        painter.drawText(QRect(4, plot_rect.bottom() - 12, 30, 16), Qt.AlignmentFlag.AlignRight, f"{y_min:.1f}")

        # 3. Vẽ đường cong hàm số y = f(x) màu xanh Periwinkle sắc nét
        path = QPainterPath()
        started = False
        roots: list[tuple[float, float]] = []
        prev_valid: Optional[tuple[float, float]] = None

        for item in pts:
            if item is None:
                started = False
                prev_valid = None
                continue
            x, y = item
            p = to_screen(x, y)
            if not started:
                path.moveTo(p)
                started = True
            else:
                path.lineTo(p)

            # Phát hiện giao điểm với trục Ox (nghiệm gần đúng)
            if prev_valid is not None:
                px, py = prev_valid
                if py == 0 or (py * y < 0):
                    rx = px - py * (x - px) / (y - py) if (y - py) != 0 else x
                    roots.append((rx, 0.0))
            prev_valid = (x, y)

        painter.setPen(QPen(QColor("#3E4BF5"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # 4. Đánh dấu chấm đỏ tại các nghiệm trên trục hoành
        painter.setBrush(QColor("#E0314B"))
        painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
        for rx, ry in roots[:6]:
            rp = to_screen(rx, ry)
            painter.drawEllipse(rp, 4.2, 4.2)

        # Nhãn biểu thức ở góc trên phải
        badge = QRect(plot_rect.right() - 165, plot_rect.top() + 2, 162, 22)
        painter.setBrush(QColor("#EEF1FF"))
        painter.setPen(QPen(QColor("#C5CEE8"), 1))
        painter.drawRoundedRect(badge, 6, 6)
        painter.setPen(QColor("#0B1048"))
        painter.setFont(QFont("Consolas", 9, QFont.Weight.DemiBold))
        painter.drawText(badge.adjusted(6, 0, -6, 0), Qt.AlignmentFlag.AlignCenter, f"y = {self.expression}")
