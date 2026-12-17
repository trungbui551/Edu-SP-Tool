"""Chạy & kiểm thử độc lập Gói 1 (Thành viên 1) không cần chờ Gói 2 & Gói 3.

Chạy lệnh từ thư mục gốc dự án:
    python -m src.features.f1_drawing_overlay.standalone
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from src.features.f1_drawing_overlay.plugin import DrawingOverlayPlugin
from src.shared.ai_client import MultiProviderAIClient
from src.shared.contracts import AppContext, EventBus
from src.shared.ui_kit import apply_app_theme


def main() -> None:
    app = QApplication(sys.argv)
    apply_app_theme(app)

    bus = EventBus()
    ctx = AppContext(event_bus=bus, ai_client=MultiProviderAIClient())
    plugin = DrawingOverlayPlugin(ctx)
    plugin.setup()
    plugin.activate()

    # Nút kiểm thử nhanh sự kiện F1-05 (nhận dán chữ OCR từ EventBus)
    if plugin.toolbar is not None:
        plugin.toolbar.add_separator()
        plugin.toolbar.add_action_button(
            action_id="test_stamp",
            label="Test OCR Stamp",
            icon_text="🧪",
            tooltip="Giả lập sự kiện nhận text từ Feature 2 để kiểm thử F1-05",
            callback=lambda: bus.canvas_stamp_text.emit(
                "E = m·c²  (Dữ liệu test F1-05)", QRect(260, 200, 380, 64)
            ),
        )
        plugin.toolbar.close_requested.connect(app.quit)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
