"""Điểm khởi chạy chính của ứng dụng Edu-SP-Tool (Đa nền tảng Windows / macOS / Linux)."""

from __future__ import annotations

import os
import sys

from PySide6.QtWidgets import QApplication

from app_registry import EduSPAppShell
from src.shared.ui_kit import apply_app_theme, brand_app_icon


def main() -> None:
    # Trên Linux Wayland, ưu tiên XWayland (xcb) để lớp phủ trong suốt & xuyên chuột hoạt động ổn định
    if sys.platform.startswith("linux") and "QT_QPA_PLATFORM" not in os.environ:
        if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland":
            os.environ["QT_QPA_PLATFORM"] = "xcb"

    app = QApplication(sys.argv)
    app.setApplicationName("Edu-SP-Tool")
    app.setWindowIcon(brand_app_icon())
    apply_app_theme(app)

    shell = EduSPAppShell(app)
    shell.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
