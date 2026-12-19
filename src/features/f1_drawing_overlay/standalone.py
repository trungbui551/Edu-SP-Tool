"""Chạy & kiểm thử độc lập Gói 1 (Thành viên 1) không cần chờ Gói 2 & Gói 3.

Chạy lệnh từ thư mục gốc dự án:
    python -m src.features.f1_drawing_overlay.standalone

Thanh công cụ có thêm 2 nút giả lập sự kiện EventBus từ Gói 2:
- "Stamp chữ": phát ``canvas_stamp_text`` (xen kẽ vị trí bình thường và sát mép phải dưới).
- "Stamp đồ thị": phát ``canvas_stamp_pixmap`` với ảnh đồ thị HiDPI vẽ sẵn.
"""

from __future__ import annotations

import itertools
import math
import sys
from typing import Optional

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from src.features.f1_drawing_overlay.plugin import DrawingOverlayPlugin
from src.shared.ai_client import MultiProviderAIClient
from src.shared.contracts import AppContext, EventBus
from src.shared.ui_kit import apply_app_theme

SAMPLE_TEXTS = [
    "E = m·c²  (Dữ liệu test F1-05)",
    "Định lý Pythagore: a² + b² = c². Áp dụng cho mọi tam giác vuông với c là cạnh huyền.",
]


def build_sample_graph(width: int = 360, height: int = 220, dpr: float = 2.0) -> QPixmap:
    """Vẽ đồ thị y = sin(x) và y = 0.5x mẫu ở độ phân giải HiDPI để kiểm thử độ sắc nét."""
    pixmap = QPixmap(int(width * dpr), int(height * dpr))
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(QColor("#FFFFFF"))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    plot = QRectF(36, 18, width - 52, height - 48)
    x_min, x_max, y_min, y_max = -5.0, 5.0, -2.5, 2.5

    def to_px(x: float, y: float) -> QPointF:
        return QPointF(
            plot.left() + (x - x_min) / (x_max - x_min) * plot.width(),
            plot.bottom() - (y - y_min) / (y_max - y_min) * plot.height(),
        )

    painter.setPen(QPen(QColor("#EEF2FA"), 1))
    for gx in range(-5, 6):
        painter.drawLine(to_px(gx, y_min), to_px(gx, y_max))
    for gy in range(-2, 3):
        painter.drawLine(to_px(x_min, gy), to_px(x_max, gy))

    painter.setPen(QPen(QColor("#364073"), 1.4))
    painter.drawLine(to_px(x_min, 0), to_px(x_max, 0))
    painter.drawLine(to_px(0, y_min), to_px(0, y_max))

    for color, func in (("#3E4BF5", math.sin), ("#E0314B", lambda v: 0.5 * v)):
        path = QPainterPath()
        steps = 240
        for i in range(steps + 1):
            x = x_min + (x_max - x_min) * i / steps
            y = max(y_min, min(y_max, func(x)))
            pt = to_px(x, y)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        painter.setPen(QPen(QColor(color), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(path)

    font = QFont("Segoe UI")
    font.setPixelSize(12)
    font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(font)
    painter.setPen(QColor("#0E133D"))
    painter.drawText(QRectF(8, height - 24, width - 16, 20), Qt.AlignmentFlag.AlignCenter, "y = sin(x)   và   y = 0.5x")
    painter.end()
    return pixmap


def _test_rects() -> itertools.cycle:
    """Xen kẽ: vị trí thông thường, sát mép phải dưới (kiểm tra tự căn không tràn), không có rect."""
    screen = QGuiApplication.primaryScreen()
    geo = screen.geometry() if screen is not None else QRect(0, 0, 1280, 720)
    rects: list[Optional[QRect]] = [
        QRect(geo.left() + 260, geo.top() + 200, 380, 64),
        QRect(geo.right() - 120, geo.bottom() - 60, 300, 120),
        None,
    ]
    return itertools.cycle(rects)


def main() -> None:
    app = QApplication(sys.argv)
    apply_app_theme(app)

    bus = EventBus()
    ctx = AppContext(event_bus=bus, ai_client=MultiProviderAIClient())
    plugin = DrawingOverlayPlugin(ctx)
    plugin.setup()

    text_rects = _test_rects()
    graph_rects = _test_rects()
    texts = itertools.cycle(SAMPLE_TEXTS)

    if plugin.toolbar is not None:
        plugin.toolbar.add_separator()
        plugin.toolbar.add_action_button(
            action_id="test_stamp_text",
            label="Stamp chữ",
            icon_text="ocr",
            tooltip="Giả lập sự kiện canvas_stamp_text từ Gói 2 để kiểm thử F1-05",
            callback=lambda: bus.canvas_stamp_text.emit(next(texts), next(text_rects)),
        )
        plugin.toolbar.add_action_button(
            action_id="test_stamp_graph",
            label="Stamp đồ thị",
            icon_text="graph",
            tooltip="Giả lập sự kiện canvas_stamp_pixmap từ Gói 2 để kiểm thử F1-05",
            callback=lambda: bus.canvas_stamp_pixmap.emit(build_sample_graph(), next(graph_rects)),
        )
        plugin.toolbar.close_requested.connect(app.quit)

    bus.toast_requested.connect(lambda level, msg: print(f"[toast:{level}] {msg}"))
    app.aboutToQuit.connect(plugin.teardown)

    plugin.activate()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
