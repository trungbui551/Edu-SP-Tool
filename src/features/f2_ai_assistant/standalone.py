"""Chạy & kiểm thử độc lập Gói 2 (Thành viên 2) không cần chờ Gói 1 & Gói 3.

Chạy lệnh từ thư mục gốc dự án:
    python -m src.features.f2_ai_assistant.standalone
"""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from src.features.f2_ai_assistant.plugin import AIAssistantPlugin
from src.shared.ai_client import MultiProviderAIClient
from src.shared.contracts import AppContext, EventBus
from src.shared.ui_kit import FloatingDockBar, apply_app_theme


def main() -> None:
    app = QApplication(sys.argv)
    apply_app_theme(app)

    bus = EventBus()
    ctx = AppContext(event_bus=bus, ai_client=MultiProviderAIClient())
    plugin = AIAssistantPlugin(ctx)
    plugin.setup()

    # Giữ tham chiếu nhãn nổi tạm khi test nút "Dán lên màn hình" ở chế độ độc lập
    sticky_labels: list[QLabel] = []

    def _preview_stamp(text: str, rect) -> None:
        lbl = QLabel(f"✨ [Standalone Stamp]\n{text}")
        lbl.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        lbl.setStyleSheet(
            "background-color: rgba(15,23,42,235); color: #F8FAFC; border: 2px solid #818CF8; "
            "border-radius: 10px; padding: 10px 14px; font-size: 14px; font-weight: 600;"
        )
        lbl.adjustSize()
        if rect is not None:
            lbl.move(rect.topLeft())
        lbl.show()
        sticky_labels.append(lbl)

    bus.canvas_stamp_text.connect(_preview_stamp)
    bus.session_add_item.connect(lambda item: print(f"[Standalone F2] Đã phát session_add_item: {item.title}"))

    dock = FloatingDockBar(title="F2 Test — AI Vision & OCR", show_close=True)
    for spec in plugin.get_dock_actions():
        dock.add_action_button(
            action_id=spec.action_id,
            label=spec.label,
            icon_text=spec.icon_text,
            tooltip=spec.tooltip,
            callback=spec.callback,
        )
    dock.close_requested.connect(app.quit)
    dock.move(240, 40)
    dock.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
