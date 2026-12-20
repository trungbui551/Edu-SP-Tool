"""Chạy & kiểm thử độc lập Gói 3 (Thành viên 3) không cần chờ Gói 1 & Gói 2.

Chạy lệnh từ thư mục gốc dự án:
    python -m src.features.f3_session_summary.standalone
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from src.features.f3_session_summary.plugin import SessionSummaryPlugin
from src.shared.ai_client import MultiProviderAIClient
from src.shared.contracts import AppContext, EventBus, SessionItem
from src.shared.ui_kit import FloatingDockBar, apply_app_theme


def main() -> None:
    app = QApplication(sys.argv)
    apply_app_theme(app)

    bus = EventBus()
    ctx = AppContext(event_bus=bus, ai_client=MultiProviderAIClient())
    plugin = SessionSummaryPlugin(ctx)
    plugin.setup()

    bus.toast_requested.connect(lambda level, msg: print(f"[Standalone F3 - {level}] {msg}"))

    dock = FloatingDockBar(title="F3 Test — Summary & Settings", show_close=True)
    for spec in plugin.get_dock_actions():
        dock.add_action_button(
            action_id=spec.action_id,
            label=spec.label,
            icon_text=spec.icon_text,
            tooltip=spec.tooltip,
            callback=spec.callback,
        )

    # Nút nạp nhanh dữ liệu giả để test Tổng kết & Xuất PDF không cần chờ F2
    dock.add_separator()
    dock.add_action_button(
        action_id="seed_mock",
        label="Nạp mục mẫu",
        icon_text="spark",
        tooltip="Thêm nhanh 1 dấu mốc giả lập sự kiện từ F2",
        callback=lambda: bus.session_add_item.emit(
            SessionItem(
                title="Slide Kiến trúc Hệ thống (Dữ liệu mẫu)",
                image_path="",
                content_md="- Kiến trúc Plugin tách 3 module độc lập.\n- Giao tiếp lỏng qua EventBus.",
                notes="Nhấn mạnh lợi ích giảm xung đột Git khi làm việc nhóm.",
                source="vision_qa",
            )
        ),
    )

    dock.close_requested.connect(app.quit)
    dock.move(240, 40)
    dock.show()
    plugin.open_summary()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
