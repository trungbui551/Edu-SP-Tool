"""Thư viện Icon Vector SVG tinh xảo cho Edu-SP-Tool (thay thế hoàn toàn emoji).

Mọi icon tuân thủ một hệ thống hình học thống nhất:
viewBox 24x24, stroke-width 1.8, stroke-linecap round, stroke-linejoin round.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
LOGO_MARK_PATH = ASSETS_DIR / "logo_mark.png"
LOGO_FULL_PATH = ASSETS_DIR / "logo_full.png"

_PATHS: dict[str, str] = {
    "pen": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
    "cursor": '<path d="m4 4 7.07 17 2.51-7.39L21 11.07Z"/>',
    "highlighter": '<path d="m9 11-6 6v3h9l3-3"/><path d="m22 12-4.6 4.6a2 2 0 0 1-2.8 0l-5.2-5.2a2 2 0 0 1 0-2.8L14 4"/>',
    "laser": '<circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M4.9 4.9l2.8 2.8M16.3 16.3l2.8 2.8M19.1 4.9l-2.8 2.8M7.7 16.3l-2.8 2.8"/>',
    "arrow": '<path d="M7 17 17 7"/><path d="M8 7h9v9"/>',
    "rect": '<rect x="4" y="6" width="16" height="12" rx="1.5"/>',
    "ellipse": '<ellipse cx="12" cy="12" rx="8" ry="6"/>',
    "text": '<path d="M4 7V4h16v3"/><path d="M9 20h6"/><path d="M12 4v16"/>',
    "eraser": '<path d="m7 21-4.3-4.3a2 2 0 0 1 0-2.8l9.2-9.2a2 2 0 0 1 2.8 0l6.6 6.6a2 2 0 0 1 0 2.8L14 21Z"/><path d="M22 21H7"/><path d="m5 11 9 9"/>',
    "undo": '<path d="M3 7v6h6"/><path d="M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13"/>',
    "redo": '<path d="M21 7v6h-6"/><path d="M3 17a9 9 0 0 1 9-9 9 9 0 0 1 6 2.3L21 13"/>',
    "trash": '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>',
    "board": '<rect x="3" y="4" width="18" height="13" rx="1.5"/><path d="M8 21h8"/><path d="M12 17v4"/>',
    "spark": '<path d="M12 3v18"/><path d="M5.5 7.5 18.5 16.5"/><path d="M18.5 7.5 5.5 16.5"/>',
    "scan": '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M8 12h8"/>',
    "ocr": '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M9 15 12 8l3 7"/><path d="M10 13h4"/>',
    "book": '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 1.8.3h.1a1.6 1.6 0 0 0 .9-1.5V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8v.1a1.6 1.6 0 0 0 1.5.9H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1Z"/>',
    "camera": '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3Z"/><circle cx="12" cy="13" r="3"/>',
    "copy": '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "pin": '<path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V17h14v-1.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1Z"/>',
    "stamp": '<path d="M5 20h14"/><path d="M7 16h10l-1-4H8Z"/><path d="M10 12V7a2 2 0 1 1 4 0v5"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h5"/>',
    "close": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "minus": '<path d="M5 12h14"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "send": '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
    "graph": '<path d="M3 3v18h18"/><path d="M7 15c2-6 4-8 6-4s4 2 6-5"/>',
    "brand_mark": '<ellipse cx="12" cy="5.5" rx="1.6" ry="3.2" fill="currentColor" stroke="none"/><ellipse cx="12" cy="18.5" rx="1.6" ry="3.2" fill="currentColor" stroke="none"/><ellipse cx="5.5" cy="12" rx="3.2" ry="1.6" fill="currentColor" stroke="none"/><ellipse cx="18.5" cy="12" rx="3.2" ry="1.6" fill="currentColor" stroke="none"/><circle cx="7.4" cy="7.4" r="1.5" fill="currentColor" stroke="none"/><circle cx="16.6" cy="7.4" r="1.5" fill="currentColor" stroke="none"/><circle cx="7.4" cy="16.6" r="1.5" fill="currentColor" stroke="none"/><circle cx="16.6" cy="16.6" r="1.5" fill="currentColor" stroke="none"/>',
}


def svg_icon(name: str, color: str = "#E6EAFF", size: int = 16) -> QIcon:
    """Tạo QIcon vector sắc nét từ định nghĩa SVG nội bộ."""
    body = _PATHS.get(name, _PATHS["spark"]).replace("currentColor", color)
    svg_xml = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg_xml.encode("utf-8")))
    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return QIcon(pixmap)


def brand_logo_pixmap(size: int = 28) -> QPixmap:
    """Trả về QPixmap sắc nét (HiDPI 2x) của logo Edu-SP-Tool đã tách nền."""
    if LOGO_MARK_PATH.is_file():
        src = QPixmap(str(LOGO_MARK_PATH))
        if not src.isNull():
            scale = 2
            scaled = src.scaled(
                size * scale,
                size * scale,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled.setDevicePixelRatio(scale)
            return scaled
    return svg_icon("brand_mark", "#8A97FF", size).pixmap(size, size)


def brand_app_icon() -> QIcon:
    """Icon ứng dụng Edu-SP-Tool cho thanh Taskbar và tiêu đề cửa sổ."""
    if LOGO_MARK_PATH.is_file():
        return QIcon(str(LOGO_MARK_PATH))
    return svg_icon("brand_mark", "#3E4BF5", 32)
