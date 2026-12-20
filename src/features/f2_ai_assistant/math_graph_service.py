"""MathGraphService & MathPlotWidget — Phân tích công thức và vẽ đồ thị 2D trực tiếp.

Mã đầu mục công việc liên quan: F2-06 (Thành viên 2).
Dùng AST whitelist + QPainter thuần để vẽ tức thì (<5ms) mà không cần cài matplotlib/numpy.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from typing import Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QWidget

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

_SUPERSCRIPT_MAP = str.maketrans(
    {
        "⁰": "0",
        "¹": "1",
        "²": "2",
        "³": "3",
        "⁴": "4",
        "⁵": "5",
        "⁶": "6",
        "⁷": "7",
        "⁸": "8",
        "⁹": "9",
        "⁻": "-",
        "⁺": "+",
    }
)

_FUNC_NAMES_SORTED = sorted(_SAFE_FUNCS.keys(), key=len, reverse=True)
_TOKEN_PATTERN = re.compile(
    r"\s*(?:"
    r"(?P<num>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)"
    r"|(?P<func>" + "|".join(re.escape(name) for name in _FUNC_NAMES_SORTED) + r")(?=\s*\()"
    r"|(?P<const>pi)"
    r"|(?P<var>[xe])"
    r"|(?P<ident>[A-Za-z_][A-Za-z0-9_]*)"
    r"|(?P<op>\*\*|[+\-*/%^(),])"
    r"|(?P<other>.)"
    r")",
    re.IGNORECASE,
)

_AST_CACHE: dict[str, Optional[ast.Expression]] = {}
_AST_CACHE_MAX = 128


def _replace_unicode_superscripts(expr: str) -> str:
    """Chuyển các số mũ Unicode như x², (x+1)³, x⁻² thành cú pháp **."""

    def _sub(match: re.Match[str]) -> str:
        raw_exp = match.group(0).translate(_SUPERSCRIPT_MAP)
        if raw_exp.startswith("-") or raw_exp.startswith("+") or len(raw_exp) > 1:
            return f"**({raw_exp})"
        return f"**{raw_exp}"

    return re.sub(r"[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+", _sub, expr)


def _replace_absolute_bars(expr: str) -> str:
    """Chuyển cặp dấu giá trị tuyệt đối đơn giản |...| thành abs(...)."""
    if "|" not in expr:
        return expr
    out: list[str] = []
    opened = False
    for ch in expr:
        if ch == "|":
            if not opened:
                out.append("abs(")
                opened = True
            else:
                out.append(")")
                opened = False
        else:
            out.append(ch)
    if opened:
        # Không cân đối -> giữ nguyên chuỗi gốc
        return expr
    return "".join(out)


def normalize_math_expression(expression: str) -> str:
    """Chuẩn hóa biểu thức toán học tự nhiên sang cú pháp Python an toàn cho AST.

    Ví dụ:
      - `y = 2x^2 - 4x + 3` -> `2*x**2 - 4*x + 3`
      - `f(x) = 2sin(x) + cos(2x)` -> `2*sin(x) + cos(2*x)`
      - `(x - 1)(x - 3)` -> `(x - 1)*(x - 3)`
      - `x² - 4x + 3` -> `x**2 - 4*x + 3`
      - `√(x + 1)` -> `sqrt(x + 1)`
    """
    expr = (expression or "").strip()
    if not expr:
        return ""

    # Bỏ tiền tố y = ..., f(x) = ..., g(x) = ...
    expr = re.sub(r"^(?:y|[a-zA-Z]\s*\(\s*x\s*\))\s*=\s*", "", expr)
    if not expr or expr.upper() == "NONE":
        return ""

    # Chuẩn hóa ký tự toán học Unicode phổ biến
    expr = (
        expr.replace("−", "-")
        .replace("–", "-")
        .replace("—", "-")
        .replace("×", "*")
        .replace("·", "*")
        .replace("∙", "*")
        .replace("÷", "/")
        .replace("π", "pi")
        .replace("Π", "pi")
        .replace("[", "(")
        .replace("]", ")")
    )
    expr = _replace_unicode_superscripts(expr)
    # Ký hiệu căn bậc hai Unicode: √(...) hoặc √x hoặc √2
    expr = re.sub(r"√\s*\(", "sqrt(", expr)
    expr = re.sub(r"√\s*([A-Za-z0-9_.]+)", r"sqrt(\1)", expr)
    expr = _replace_absolute_bars(expr)
    expr = expr.replace("^", "**")

    # Tách token và chèn dấu nhân ẩn (*) chính xác giữa các cặp hợp lệ
    tokens: list[tuple[str, str]] = []
    for match in _TOKEN_PATTERN.finditer(expr):
        kind = match.lastgroup or "other"
        value = match.group(kind)
        if kind == "ident":
            low = value.lower()
            if low in _SAFE_FUNCS:
                kind, value = "func", low
            elif low in _SAFE_CONSTS:
                kind, value = "const", low
            elif low == "x":
                kind, value = "var", "x"
        elif kind in ("func", "const", "var"):
            value = value.lower()
        tokens.append((kind, value))

    if not tokens:
        return ""

    left_mult_kinds = {"num", "var", "const"}
    right_mult_kinds = {"num", "var", "const", "func", "ident"}

    rebuilt: list[str] = []
    prev_kind = ""
    prev_val = ""
    for kind, value in tokens:
        need_mult = False
        if prev_kind:
            left_ok = prev_kind in left_mult_kinds or prev_val == ")"
            right_ok = kind in right_mult_kinds or value == "("
            # Không chèn * ngay sau tên hàm (ví dụ sin(x))
            if left_ok and right_ok and prev_kind != "func":
                need_mult = True
        if need_mult:
            rebuilt.append("*")
        rebuilt.append(value)
        prev_kind, prev_val = kind, value

    return "".join(rebuilt)


def _get_compiled_ast(expression: str) -> Optional[ast.Expression]:
    normalized = normalize_math_expression(expression)
    if not normalized:
        return None
    if normalized in _AST_CACHE:
        return _AST_CACHE[normalized]
    try:
        tree = ast.parse(normalized, mode="eval")
        # Kiểm tra trước cấu trúc node để chặn biểu thức không hợp lệ ngay từ đầu
        _validate_ast(tree.body)
    except Exception:
        tree = None
    if len(_AST_CACHE) >= _AST_CACHE_MAX:
        _AST_CACHE.clear()
    _AST_CACHE[normalized] = tree
    return tree


def _validate_ast(node: ast.AST) -> None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return
    if isinstance(node, ast.Name):
        if node.id == "x" or node.id in _SAFE_CONSTS:
            return
        raise ValueError(f"Biến không hợp lệ: {node.id}")
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
        _validate_ast(node.left)
        _validate_ast(node.right)
        return
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
        _validate_ast(node.operand)
        return
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        for arg in node.args:
            _validate_ast(arg)
        if node.keywords:
            raise ValueError("Không hỗ trợ tham số từ khóa")
        return
    raise ValueError("Biểu thức không được hỗ trợ")


def safe_eval_math(expression: str, x_value: float) -> Optional[float]:
    """Đánh giá an toàn biểu thức f(x) bằng cây AST (hỗ trợ chuẩn hóa cú pháp tự nhiên)."""
    tree = _get_compiled_ast(expression)
    if tree is None:
        return None
    try:
        val = _eval_node(tree.body, x_value)
        if val is None or isinstance(val, complex) or not math.isfinite(val) or abs(val) > 1e6:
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
        left = _eval_node(node.left, x_val)
        right = _eval_node(node.right, x_val)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Số mũ quá lớn")
        res = _SAFE_BINOPS[type(node.op)](left, right)
        if isinstance(res, complex):
            raise ValueError("Kết quả số phức")
        return float(res)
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
    if x_min >= x_max:
        x_min, x_max = -5.0, 5.0
    return expr, x_min, x_max, explanation_md


def _fmt_coord(value: float) -> str:
    """Định dạng gọn số tọa độ trên đồ thị (tránh -0 và đuôi .00 thừa)."""
    if abs(value) < 5e-3:
        return "0"
    rounded = round(value, 2)
    if abs(rounded - round(rounded)) < 1e-6:
        return str(int(round(rounded)))
    return f"{rounded:.2f}".rstrip("0").rstrip(".")


def find_roots_and_extrema(
    expression: str,
    x_min: float,
    x_max: float,
    samples: int = 320,
) -> tuple[list[tuple[float, float]], list[tuple[float, float, str]]]:
    """Tìm và tinh chỉnh tọa độ nghiệm (giao Ox) và cực trị địa phương (CĐ/CT) trên [x_min, x_max]."""
    tree = _get_compiled_ast(expression)
    if tree is None or x_max <= x_min:
        return [], []

    def eval_fn(x: float) -> Optional[float]:
        try:
            v = _eval_node(tree.body, x)
            if isinstance(v, complex) or not math.isfinite(v) or abs(v) > 1e4:
                return None
            return float(v)
        except Exception:
            return None

    pts: list[Optional[tuple[float, float]]] = []
    valid_ys: list[float] = []
    for i in range(samples + 1):
        x = x_min + (x_max - x_min) * (i / samples)
        y = eval_fn(x)
        if y is not None:
            pts.append((x, y))
            valid_ys.append(y)
        else:
            pts.append(None)

    if len(valid_ys) < 3:
        return [], []

    y_span = max(max(valid_ys) - min(valid_ys), 1.0)
    x_span = x_max - x_min
    min_sep = x_span * 0.035

    roots: list[tuple[float, float]] = []
    extrema: list[tuple[float, float, str]] = []

    # 1. Tìm nghiệm (giao trục Ox) + tinh chỉnh bằng chia đôi (bisection)
    for i in range(1, len(pts)):
        p0, p1 = pts[i - 1], pts[i]
        if p0 is None or p1 is None:
            continue
        x0, y0 = p0
        x1, y1 = p1
        # Bỏ qua bước nhảy tiệm cận đứng
        if abs(y1 - y0) > y_span * 0.65:
            continue
        rx: Optional[float] = None
        if abs(y0) < 1e-6:
            rx = x0
        elif y0 * y1 < 0:
            lo, hi = x0, x1
            ylo = y0
            for _ in range(16):
                mid = 0.5 * (lo + hi)
                ym = eval_fn(mid)
                if ym is None:
                    break
                if abs(ym) < 1e-7:
                    lo = hi = mid
                    break
                if ylo * ym <= 0:
                    hi = mid
                else:
                    lo = mid
                    ylo = ym
            rx = 0.5 * (lo + hi)
            ym_check = eval_fn(rx)
            if ym_check is None or abs(ym_check) > max(0.25, y_span * 0.05):
                rx = None
        elif i == len(pts) - 1 and abs(y1) < 1e-6:
            rx = x1

        if rx is not None:
            if not any(abs(rx - ex) < min_sep for ex, _ in roots):
                roots.append((rx, 0.0))

    # 2. Tìm cực trị địa phương (CĐ / CT) + tinh chỉnh bằng tìm kiếm tỷ lệ vàng
    phi = (math.sqrt(5.0) - 1.0) / 2.0
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
        if p0 is None or p1 is None or p2 is None:
            continue
        x0, y0 = p0
        x1, y1 = p1
        x2, y2 = p2
        if max(abs(y1 - y0), abs(y2 - y1)) > y_span * 0.45:
            continue

        is_max = (y1 > y0 and y1 >= y2) and (y1 - min(y0, y2) > 1e-9)
        is_min = (y1 < y0 and y1 <= y2) and (max(y0, y2) - y1 > 1e-9)
        if not (is_max or is_min):
            continue

        # Tinh chỉnh trên [x0, x2]
        a, b = x0, x2
        for _ in range(16):
            c = b - phi * (b - a)
            d = a + phi * (b - a)
            yc = eval_fn(c)
            yd = eval_fn(d)
            if yc is None or yd is None:
                break
            if is_max:
                if yc > yd:
                    b = d
                else:
                    a = c
            else:
                if yc < yd:
                    b = d
                else:
                    a = c

        ex = 0.5 * (a + b)
        ey = eval_fn(ex)
        if ey is None:
            continue
        kind = "CĐ" if is_max else "CT"
        if not any(abs(ex - ox) < min_sep for ox, _, _ in extrema):
            extrema.append((ex, ey, kind))

    return roots[:6], extrema[:6]


class FormulaGraphService:
    """Đóng gói lời gọi AI phân tích công thức và sinh đồ thị chạy nền."""

    def __init__(self, ai_client: MultiProviderAIClient) -> None:
        self.ai_client = ai_client

    def build_worker(self, image_b64: str) -> AIWorkerThread:
        return AIWorkerThread(self.ai_client.analyze_formula_and_graph, image_b64=image_b64)


def _nice_step(span: float, target_lines: int = 6) -> float:
    """Bước lưới "tròn" (1, 2, 2.5, 5 × 10^k) để vạch rơi đúng các tọa độ dễ đọc."""
    if span <= 0 or not math.isfinite(span):
        return 1.0
    raw = span / max(1, target_lines)
    mag = 10 ** math.floor(math.log10(raw))
    for mult in (1.0, 2.0, 2.5, 5.0, 10.0):
        if raw <= mult * mag:
            return mult * mag
    return 10.0 * mag


def _grid_values(lo: float, hi: float, step: float) -> list[float]:
    first = math.ceil(lo / step - 1e-9) * step
    values: list[float] = []
    v = first
    while v <= hi + 1e-9 and len(values) < 60:
        values.append(0.0 if abs(v) < step * 1e-6 else v)
        v += step
    return values


class _DragGhost(QLabel):
    """Ảnh đồ thị mờ đi theo con trỏ khi giảng viên kéo đồ thị ra màn hình."""

    def __init__(self, pixmap: QPixmap) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet("QLabel { background: transparent; border: 2px dashed #3E4BF5; border-radius: 8px; }")
        self.setPixmap(pixmap)
        self.setWindowOpacity(0.78)
        self.resize(pixmap.deviceIndependentSize().toSize())


class MathPlotWidget(QWidget):
    """Khung vẽ đồ thị hàm số y = f(x) sắc nét theo chuẩn Blue & White High-Contrast."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.expression: str = ""
        self.x_min: float = -5.0
        self.x_max: float = 5.0
        self._last_roots: list[tuple[float, float]] = []
        self._last_extrema: list[tuple[float, float, str]] = []
        self.setMinimumHeight(230)
        # Kéo đồ thị ra ngoài cửa sổ để dán lên màn hình (ảnh nền trong suốt, giữ lưới tọa độ)
        self._press_pos: Optional[QPoint] = None
        self._drag_ghost: Optional[_DragGhost] = None
        self._drag_pixmap: Optional[QPixmap] = None
        self._drag_hotspot = QPoint(0, 0)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Kéo đồ thị ra màn hình rồi thả để dán (nền trong suốt, giữ lưới tọa độ)")

    def plot(self, expression: str, x_min: float = -5.0, x_max: float = 5.0) -> None:
        self.expression = expression.strip()
        if x_min >= x_max:
            x_max = x_min + 1.0
        self.x_min = float(x_min)
        self.x_max = float(x_max)
        self.update()

    def can_plot(self, expression: Optional[str] = None) -> bool:
        """Biểu thức phân tích được và có ít nhất một điểm hữu hạn trong khoảng x hiện tại."""
        expr = (self.expression if expression is None else expression).strip()
        if not expr:
            return False
        tree = _get_compiled_ast(expr)
        if tree is None:
            return False
        samples = 64
        for i in range(samples + 1):
            x = self.x_min + (self.x_max - self.x_min) * (i / samples)
            try:
                val = _eval_node(tree.body, x)
            except Exception:
                continue
            if not isinstance(val, complex) and math.isfinite(val) and abs(val) < 1e4:
                return True
        return False

    def render_to_pixmap(self, scale: float = 2.0, transparent: bool = False) -> QPixmap:
        """Xuất khung đồ thị thành QPixmap sắc nét (HiDPI 2x).

        transparent=True: bỏ nền trắng và khung thẻ (ảnh "xóa phông") để dán đè lên slide, vẫn giữ lưới,
        trục, nhãn tọa độ; các nét có viền sáng mảnh để đọc được trên cả slide nền sáng lẫn nền tối.
        """
        w = max(self.width(), 460)
        h = max(self.height(), 240)
        scale = max(1.0, float(scale))
        pixmap = QPixmap(int(round(w * scale)), int(round(h * scale)))
        pixmap.setDevicePixelRatio(scale)
        pixmap.fill(Qt.GlobalColor.transparent if transparent else QColor("#FFFFFF"))

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self._paint_graph(painter, QRect(0, 0, w, h), transparent=transparent)
        painter.end()
        return pixmap

    # ------------------------------------------------------------ kéo đồ thị ra màn hình
    # Phát (ảnh nền trong suốt, góc trên-trái toàn cục nơi thả) khi thả chuột bên ngoài cửa sổ đồ thị
    drag_dropped = Signal(object, object)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.can_plot():
            self._press_pos = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._press_pos is None:
            return super().mouseMoveEvent(event)
        pos = event.position().toPoint()
        if self._drag_ghost is None:
            if (pos - self._press_pos).manhattanLength() < QApplication.startDragDistance():
                return
            pixmap = self.render_to_pixmap(scale=2.0, transparent=True)
            size = pixmap.deviceIndependentSize()
            # Giữ đúng điểm đang cầm trên đồ thị dưới con trỏ (tỉ lệ ảnh xuất có thể lớn hơn widget)
            fx = self._press_pos.x() / max(1, self.width())
            fy = self._press_pos.y() / max(1, self.height())
            self._drag_hotspot = QPoint(int(size.width() * fx), int(size.height() * fy))
            self._drag_pixmap = pixmap
            self._drag_ghost = _DragGhost(pixmap)
            self._drag_ghost.show()
        self._drag_ghost.move(event.globalPosition().toPoint() - self._drag_hotspot)

    def mouseReleaseEvent(self, event) -> None:
        ghost, pixmap = self._drag_ghost, self._drag_pixmap
        self._press_pos = None
        self._drag_ghost = None
        self._drag_pixmap = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if ghost is None or pixmap is None:
            return super().mouseReleaseEvent(event)
        ghost.hide()
        ghost.deleteLater()
        global_pos = event.globalPosition().toPoint()
        # Thả lại bên trong cửa sổ đồ thị = hủy kéo
        if self.window().frameGeometry().contains(global_pos):
            return
        self.drag_dropped.emit(pixmap, global_pos - self._drag_hotspot)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self._paint_graph(painter, self.rect())
        painter.end()

    def _paint_graph(self, painter: QPainter, target_rect: QRect, transparent: bool = False) -> None:
        rect = target_rect.adjusted(1, 1, -1, -1)
        if not transparent:
            painter.setBrush(QColor("#FFFFFF"))
            painter.setPen(QPen(QColor("#C5CEE8"), 1.2))
            painter.drawRoundedRect(rect, 12, 12)

        plot_rect = rect.adjusted(42, 20, -18, -30)
        if plot_rect.width() < 40 or plot_rect.height() < 40:
            return

        if not self.expression:
            self._last_roots = []
            self._last_extrema = []
            painter.setPen(QColor("#5D6794"))
            painter.drawText(
                plot_rect,
                Qt.AlignmentFlag.AlignCenter,
                "Nhập hàm số y = f(x) hoặc khoanh vùng công thức để vẽ đồ thị.",
            )
            return

        tree = _get_compiled_ast(self.expression)
        if tree is None:
            self._last_roots = []
            self._last_extrema = []
            painter.setPen(QColor("#B91C3C"))
            painter.drawText(
                plot_rect,
                Qt.AlignmentFlag.AlignCenter,
                f"Không thể phân tích biểu thức: {self.expression}",
            )
            return

        # Lấy mẫu 320 điểm để tính miền y tự động và đường cong mượt
        samples = 320
        pts: list[Optional[tuple[float, float]]] = []
        valid_ys: list[float] = []
        for i in range(samples + 1):
            x = self.x_min + (self.x_max - self.x_min) * (i / samples)
            try:
                val = _eval_node(tree.body, x)
                if not isinstance(val, complex) and math.isfinite(val) and abs(val) < 1e4:
                    pts.append((x, float(val)))
                    valid_ys.append(float(val))
                else:
                    pts.append(None)
            except Exception:
                pts.append(None)

        if not valid_ys:
            self._last_roots = []
            self._last_extrema = []
            painter.setPen(QColor("#B91C3C"))
            painter.drawText(
                plot_rect,
                Qt.AlignmentFlag.AlignCenter,
                f"Không thể vẽ biểu thức trên [{_fmt_coord(self.x_min)}, {_fmt_coord(self.x_max)}]",
            )
            return

        # Cắt ngoại lai cực trị quá lớn (như tiệm cận đứng của tan(x), 1/x) bằng phân vị để đồ thị dễ nhìn
        sorted_ys = sorted(valid_ys)
        n_ys = len(sorted_ys)
        if n_ys >= 20:
            q02 = sorted_ys[int(n_ys * 0.02)]
            q98 = sorted_ys[int(n_ys * 0.98)]
            if (sorted_ys[-1] - sorted_ys[0]) > max(20.0, (q98 - q02) * 4.0):
                y_min, y_max = q02, q98
            else:
                y_min, y_max = sorted_ys[0], sorted_ys[-1]
        else:
            y_min, y_max = sorted_ys[0], sorted_ys[-1]

        if abs(y_max - y_min) < 1e-4:
            y_min -= 2.0
            y_max += 2.0
        pad = (y_max - y_min) * 0.20
        y_min = min(y_min - pad, -0.5)
        y_max = max(y_max + pad, 0.5)
        y_span = y_max - y_min

        def to_screen(x: float, y: float) -> QPointF:
            sx = plot_rect.left() + (x - self.x_min) / (self.x_max - self.x_min) * plot_rect.width()
            sy = plot_rect.bottom() - (y - y_min) / y_span * plot_rect.height()
            return QPointF(sx, sy)

        # Viền sáng dưới nét khi xuất nền trong suốt: nét vẫn rõ trên slide trắng lẫn slide tối
        halo = QColor(255, 255, 255, 190)

        def stroke_line(p1: QPointF, p2: QPointF, color: QColor, width: float, with_halo: bool = True) -> None:
            if transparent and with_halo:
                painter.setPen(QPen(halo, width + 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(p1, p2)
            painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(p1, p2)

        # 1. Lưới tọa độ theo bước số tròn (1, 2, 5...) để đọc tọa độ trực tiếp trên đồ thị
        x_step = _nice_step(self.x_max - self.x_min, 8)
        y_step = _nice_step(y_span, 6)
        x_ticks = _grid_values(self.x_min, self.x_max, x_step)
        y_ticks = _grid_values(y_min, y_max, y_step)
        grid_color = QColor(140, 152, 205, 165) if transparent else QColor("#E3E8F6")
        grid_width = 1.0
        for gx_val in x_ticks:
            gx = to_screen(gx_val, 0).x()
            stroke_line(QPointF(gx, plot_rect.top()), QPointF(gx, plot_rect.bottom()), grid_color, grid_width, False)
        for gy_val in y_ticks:
            gy = to_screen(0, gy_val).y()
            stroke_line(QPointF(plot_rect.left(), gy), QPointF(plot_rect.right(), gy), grid_color, grid_width, False)

        # 2. Vẽ trục tọa độ Ox và Oy màu xanh đêm đậm
        axis_color = QColor("#0B1048")
        if self.x_min <= 0 <= self.x_max:
            x0 = to_screen(0, 0).x()
            stroke_line(QPointF(x0, plot_rect.top()), QPointF(x0, plot_rect.bottom()), axis_color, 1.6)
        if y_min <= 0 <= y_max:
            y0 = to_screen(0, 0).y()
            stroke_line(QPointF(plot_rect.left(), y0), QPointF(plot_rect.right(), y0), axis_color, 1.6)

        # Số trên các vạch lưới: trục x ở lề dưới, trục y ở lề trái
        tick_font = QFont("Consolas", 8)
        painter.setFont(tick_font)
        fm_tick = QFontMetricsF(tick_font)

        def tick_text(rect_f: QRectF, text: str, align: Qt.AlignmentFlag) -> None:
            if transparent:
                tw = fm_tick.horizontalAdvance(text) + 6.0
                if align & Qt.AlignmentFlag.AlignRight:
                    bg = QRectF(rect_f.right() - tw, rect_f.top() + 1, tw, rect_f.height() - 2)
                else:
                    bg = QRectF(rect_f.center().x() - tw / 2, rect_f.top() + 1, tw, rect_f.height() - 2)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 215))
                painter.drawRoundedRect(bg, 3, 3)
            painter.setPen(QColor("#3A4478"))
            painter.drawText(rect_f, align, text)

        last_right = -1e9
        for gx_val in x_ticks:
            gx = to_screen(gx_val, 0).x()
            label = _fmt_coord(gx_val)
            w_lbl = fm_tick.horizontalAdvance(label) + 8.0
            if gx - w_lbl / 2 <= last_right:
                continue
            tick_text(QRectF(gx - 30, plot_rect.bottom() + 5, 60, 15), label, Qt.AlignmentFlag.AlignHCenter)
            last_right = gx + w_lbl / 2
        for gy_val in y_ticks:
            gy = to_screen(0, gy_val).y()
            tick_text(QRectF(plot_rect.left() - 41, gy - 8, 37, 16), _fmt_coord(gy_val),
                      Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        # 3. Vẽ đường cong hàm số y = f(x) trong vùng clip plot_rect (ngắt nét tại tiệm cận đứng)
        painter.save()
        painter.setClipRect(plot_rect)
        path = QPainterPath()
        started = False
        prev_y: Optional[float] = None
        jump_limit = y_span * 1.15

        for item in pts:
            if item is None:
                started = False
                prev_y = None
                continue
            x, y = item
            if y < y_min - y_span * 2.0 or y > y_max + y_span * 2.0:
                started = False
                prev_y = None
                continue
            if prev_y is not None and abs(y - prev_y) > jump_limit:
                started = False
            p = to_screen(x, y)
            if not started:
                path.moveTo(p)
                started = True
            else:
                path.lineTo(p)
            prev_y = y

        if transparent:
            painter.setPen(QPen(halo, 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        painter.setPen(
            QPen(
                QColor("#3E4BF5"),
                2.5,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.restore()

        # Nhãn biểu thức ở góc trên phải
        badge_font = QFont("Consolas", 8.5, QFont.Weight.DemiBold)
        painter.setFont(badge_font)
        badge_text = f"y = {self.expression}"
        fm_badge = QFontMetricsF(badge_font)
        badge_w = min(plot_rect.width() * 0.65, max(110.0, fm_badge.horizontalAdvance(badge_text) + 18.0))
        badge_rect = QRectF(plot_rect.right() - badge_w - 2, plot_rect.top() + 2, badge_w, 22)

        # 4. Tìm và đánh dấu điểm nghiệm + cực trị kèm nhãn tọa độ nhỏ chống chồng lấn
        roots, extrema = find_roots_and_extrema(self.expression, self.x_min, self.x_max, samples=samples)
        self._last_roots = roots
        self._last_extrema = extrema

        # Dự trữ vùng các chấm nghiệm & cực trị trước để nhãn tọa độ không bao giờ đè lên điểm
        root_screen_pts: list[tuple[QPointF, float]] = []
        for rx, ry in roots:
            rp = to_screen(rx, ry)
            if plot_rect.contains(rp.toPoint()):
                root_screen_pts.append((rp, rx))

        extrema_screen_pts: list[tuple[QPointF, float, float, str]] = []
        for ex, ey, kind in extrema:
            if y_min <= ey <= y_max:
                ep = to_screen(ex, ey)
                if plot_rect.contains(ep.toPoint()):
                    extrema_screen_pts.append((ep, ex, ey, kind))

        placed_rects: list[QRectF] = [badge_rect.adjusted(-4, -4, 4, 4)]
        for rp, _ in root_screen_pts:
            placed_rects.append(QRectF(rp.x() - 7.5, rp.y() - 7.5, 15.0, 15.0))
        for ep, _, _, _ in extrema_screen_pts:
            placed_rects.append(QRectF(ep.x() - 7.5, ep.y() - 7.5, 15.0, 15.0))

        label_font = QFont("Consolas", 7.8, QFont.Weight.DemiBold)
        fm_label = QFontMetricsF(label_font)

        def draw_point_label(
            pt: QPointF,
            text: str,
            text_color: str,
            border_color: str,
            prefer: str = "top_right",
        ) -> None:
            tw = fm_label.horizontalAdvance(text) + 10.0
            th = 16.0
            top_center = QPointF(pt.x() - tw / 2, pt.y() - th - 9)
            bottom_center = QPointF(pt.x() - tw / 2, pt.y() + 9)
            top_right = QPointF(pt.x() + 8, pt.y() - th - 6)
            bottom_right = QPointF(pt.x() + 8, pt.y() + 7)
            top_left = QPointF(pt.x() - tw - 8, pt.y() - th - 6)
            bottom_left = QPointF(pt.x() - tw - 8, pt.y() + 7)

            if prefer == "above":
                candidates = [top_center, top_right, top_left, bottom_center, bottom_right, bottom_left]
            elif prefer == "below":
                candidates = [bottom_center, bottom_right, bottom_left, top_center, top_right, top_left]
            else:
                candidates = [top_right, bottom_right, top_left, bottom_left, top_center, bottom_center]

            chosen: Optional[QRectF] = None
            for pos in candidates:
                cx = max(plot_rect.left() + 2.0, min(pos.x(), plot_rect.right() - tw - 2.0))
                cy = max(plot_rect.top() + 2.0, min(pos.y(), plot_rect.bottom() - th - 2.0))
                cand = QRectF(cx, cy, tw, th)
                if not any(cand.intersects(r) for r in placed_rects):
                    chosen = cand
                    break
            if chosen is None:
                return

            placed_rects.append(chosen.adjusted(-2, -2, 2, 2))
            painter.setFont(label_font)
            painter.setBrush(QColor(255, 255, 255, 236))
            painter.setPen(QPen(QColor(border_color), 1.0))
            painter.drawRoundedRect(chosen, 5, 5)
            painter.setPen(QColor(text_color))
            painter.drawText(chosen, Qt.AlignmentFlag.AlignCenter, text)

        # 5. Chiếu các điểm quan trọng xuống hai trục bằng nét đứt và ghi giá trị ngay trên trục số
        #    (nghiệm, cực trị, giao điểm với trục tung) để người học đọc tọa độ trực tiếp.
        axis_y = to_screen(0, 0).y() if y_min <= 0 <= y_max else plot_rect.bottom()
        axis_x = to_screen(0, 0).x() if self.x_min <= 0 <= self.x_max else plot_rect.left()

        y_intercept_pt: Optional[QPointF] = None
        y_intercept_val: Optional[float] = None
        if self.x_min <= 0 <= self.x_max:
            try:
                v0 = _eval_node(tree.body, 0.0)
                if not isinstance(v0, complex) and math.isfinite(v0) and y_min <= v0 <= y_max:
                    y_intercept_val = float(v0)
                    y_intercept_pt = to_screen(0.0, y_intercept_val)
            except Exception:
                y_intercept_pt = None
        if (
            y_intercept_pt is not None
            and y_intercept_val is not None
            and abs(y_intercept_val) < 1e-9
            and any(abs(rx) < 1e-6 for _, rx in root_screen_pts)
        ):
            y_intercept_pt = None  # trùng gốc tọa độ với một nghiệm: đã có nhãn
        if y_intercept_pt is not None and any(abs(ex) < 1e-6 for _, ex, _, _ in extrema_screen_pts):
            y_intercept_pt = None  # trùng với điểm cực trị nằm trên trục tung
        if y_intercept_pt is not None:
            placed_rects.append(QRectF(y_intercept_pt.x() - 7.5, y_intercept_pt.y() - 7.5, 15.0, 15.0))

        axis_font = QFont("Consolas", 8, QFont.Weight.Bold)
        fm_axis = QFontMetricsF(axis_font)
        # Nền trong suốt: nét đứt sáng hơn một chút để thấy được trên cả slide sáng lẫn tối
        dash_pen = QPen(QColor("#8C98D8") if transparent else QColor("#6F7BC4"), 1.4 if transparent else 1.2)
        dash_pen.setStyle(Qt.PenStyle.CustomDashLine)
        dash_pen.setDashPattern([4.0, 3.0])

        def dashed(p1: QPointF, p2: QPointF) -> None:
            painter.setPen(dash_pen)
            painter.drawLine(p1, p2)

        axis_labels: list[tuple[QRectF, str, str]] = []
        used_x: list[float] = []
        used_y: list[float] = []

        def free(r: QRectF) -> bool:
            return not any(r.intersects(o.adjusted(-2, -2, 2, 2)) for o, _t, _c in axis_labels)

        def axis_value_x(px: float, sx: float, point_below: bool, color: str) -> None:
            """Giá trị hoành độ ghi trên trục Ox, phía đối diện với điểm để không đè lên nét đứt."""
            if any(abs(px - u) < 1e-6 for u in used_x):
                return
            text = _fmt_coord(px)
            tw, th = fm_axis.horizontalAdvance(text) + 10.0, 16.0
            above, below = axis_y - th - 4, axis_y + 4
            cands = []
            for top in ((above, below) if point_below else (below, above)):
                top = max(plot_rect.top() + 1.0, min(top, plot_rect.bottom() + 12.0))
                for dx in (0.0, tw * 0.6, -tw * 0.6):
                    cands.append(QRectF(sx - tw / 2 + dx, top, tw, th))
            r = next((c for c in cands if free(c)), cands[0])
            used_x.append(px)
            axis_labels.append((r, text, color))

        def axis_value_y(py: float, sy: float, point_left: bool, color: str) -> None:
            """Giá trị tung độ ghi trên trục Oy, phía đối diện với điểm."""
            if any(abs(py - u) < 1e-6 for u in used_y):
                return
            text = _fmt_coord(py)
            tw, th = fm_axis.horizontalAdvance(text) + 10.0, 16.0
            right_side, left_side = axis_x + 4, axis_x - tw - 4
            cands = []
            for left in ((right_side, left_side) if point_left else (left_side, right_side)):
                left = max(plot_rect.left() - 40.0, min(left, plot_rect.right() - tw - 1.0))
                for dy in (0.0, -th * 0.7, th * 0.7):
                    cands.append(QRectF(left, sy - th / 2 + dy, tw, th))
            r = next((c for c in cands if free(c)), cands[0])
            used_y.append(py)
            axis_labels.append((r, text, color))

        painter.save()
        painter.setClipRect(QRectF(rect))
        for ep, ex, ey, _kind in extrema_screen_pts:
            if abs(ey) > 1e-9:
                dashed(ep, QPointF(ep.x(), axis_y))
            if abs(ex) > 1e-9:
                dashed(ep, QPointF(axis_x, ep.y()))
            axis_value_x(ex, ep.x(), ey < 0, "#1A247A")
            axis_value_y(ey, ep.y(), ex < 0, "#1A247A")
        for rp, rx in root_screen_pts:
            axis_value_x(rx, rp.x(), True, "#B91C3C")
        if y_intercept_pt is not None and y_intercept_val is not None:
            axis_value_y(y_intercept_val, y_intercept_pt.y(), False, "#147A58")
        painter.restore()

        # Nhãn giá trị trên trục được đặt trước để nhãn của điểm tự né, không chồng lên nhau
        for r, _t, _c in axis_labels:
            placed_rects.append(r.adjusted(-2, -2, 2, 2))
        painter.setFont(axis_font)
        for r, text, color in axis_labels:
            painter.setBrush(QColor(255, 255, 255, 240))
            painter.setPen(QPen(QColor(color), 1.1))
            painter.drawRoundedRect(r, 4, 4)
            painter.setPen(QColor(color))
            painter.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

        # Vẽ nhãn trước rồi vẽ chấm điểm sau để chấm điểm luôn nổi rõ trên cùng

        for ep, ex, ey, kind in extrema_screen_pts:
            pref = "above" if kind == "CĐ" else "below"
            draw_point_label(ep, kind, "#0B1048", "#AEBBE6", prefer=pref)

        # Vẽ chấm nghiệm trên trục hoành (đỏ sáng)
        for rp, _ in root_screen_pts:
            painter.setBrush(QColor("#E0314B"))
            painter.setPen(QPen(QColor("#FFFFFF"), 1.6))
            painter.drawEllipse(rp, 4.4, 4.4)

        # Vẽ chấm cực trị địa phương (xanh đêm viền trắng)
        for ep, _, _, _ in extrema_screen_pts:
            painter.setBrush(QColor("#0B1048"))
            painter.setPen(QPen(QColor("#FFFFFF"), 1.6))
            painter.drawEllipse(ep, 4.4, 4.4)

        # Chấm giao điểm với trục tung (xanh lá viền trắng)
        if y_intercept_pt is not None:
            painter.setBrush(QColor("#147A58"))
            painter.setPen(QPen(QColor("#FFFFFF"), 1.6))
            painter.drawEllipse(y_intercept_pt, 4.0, 4.0)

        # Vẽ huy hiệu biểu thức sau cùng để luôn sắc nét trên cùng
        painter.setFont(badge_font)
        painter.setBrush(QColor("#EEF1FF"))
        painter.setPen(QPen(QColor("#C5CEE8"), 1))
        painter.drawRoundedRect(badge_rect, 6, 6)
        painter.setPen(QColor("#0B1048"))
        elided = fm_badge.elidedText(badge_text, Qt.TextElideMode.ElideRight, badge_rect.width() - 12)
        painter.drawText(badge_rect.adjusted(6, 0, -6, 0), Qt.AlignmentFlag.AlignCenter, elided)
