"""Bộ UI Kit dùng chung cho Edu-SP-Tool theo triết lý Drafting Slate."""

from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.shared.ui_kit.floating_card import FloatingCardWindow
from src.shared.ui_kit.floating_dock import FloatingDockBar
from src.shared.ui_kit.icons import brand_app_icon, brand_logo_pixmap, svg_icon
from src.shared.ui_kit.markdown_view import MarkdownResultView
from src.shared.ui_kit.region_snip import RegionSnipOverlay

THEME_PATH = Path(__file__).resolve().parent / "theme.qss"


def apply_app_theme(app: QApplication) -> None:
    """Áp dụng bảng kiểu thống nhất cho toàn ứng dụng."""
    if THEME_PATH.exists():
        qss = THEME_PATH.read_text(encoding="utf-8")
        assets = (THEME_PATH.parent / "assets").as_posix()
        app.setStyleSheet(qss.replace("{ASSETS}", assets))


__all__ = [
    "FloatingCardWindow",
    "FloatingDockBar",
    "MarkdownResultView",
    "RegionSnipOverlay",
    "apply_app_theme",
    "brand_app_icon",
    "brand_logo_pixmap",
    "svg_icon",
]
