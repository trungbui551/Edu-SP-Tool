"""Module chụp màn hình đa nền tảng chuẩn HiDPI/Retina cho Edu-SP-Tool.

Dùng QScreen.grabWindow() tích hợp sẵn trong PySide6 để tự động đồng bộ tỷ lệ DPI
trên Windows (125%/150%), macOS (Retina) và Linux X11, tránh lệch tọa độ.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Optional

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice, QRect
from PySide6.QtGui import QGuiApplication, QImage, QPixmap

from src.shared.contracts import CaptureResult


def qpixmap_to_pil(pixmap: QPixmap) -> Image.Image:
    """Chuyển đổi QPixmap sang PIL.Image (RGB)."""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.ReadWrite)
    pixmap.save(buffer, "PNG")
    pil_img = Image.open(io.BytesIO(buffer.data().data()))
    return pil_img.convert("RGB")


def pil_to_qpixmap(pil_img: Image.Image) -> QPixmap:
    """Chuyển đổi PIL.Image sang QPixmap để hiển thị trên Qt Widget."""
    rgb_img = pil_img.convert("RGB")
    data = rgb_img.tobytes("raw", "RGB")
    qimg = QImage(
        data,
        rgb_img.width,
        rgb_img.height,
        rgb_img.width * 3,
        QImage.Format.Format_RGB888,
    )
    return QPixmap.fromImage(qimg.copy())


def encode_image_base64_jpeg(
    pil_img: Image.Image,
    max_edge: int = 1280,
    quality: int = 82,
) -> str:
    """Resize tối ưu và mã hóa Base64 JPEG để gửi Vision API nhanh, tiết kiệm token."""
    img = pil_img.convert("RGB").copy()
    img.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def capture_region(rect: QRect) -> CaptureResult:
    """Chụp chính xác vùng màn hình ứng với tọa độ logic QRect."""
    normalized = rect.normalized()
    screen = QGuiApplication.screenAt(normalized.center()) or QGuiApplication.primaryScreen()
    if screen is None:
        raise RuntimeError("Không tìm thấy màn hình để chụp ảnh.")

    screen_geo = screen.geometry()
    local_x = normalized.x() - screen_geo.x()
    local_y = normalized.y() - screen_geo.y()

    pixmap = screen.grabWindow(
        0,
        local_x,
        local_y,
        max(1, normalized.width()),
        max(1, normalized.height()),
    )
    pil_img = qpixmap_to_pil(pixmap)
    b64 = encode_image_base64_jpeg(pil_img)
    return CaptureResult(
        rect=normalized,
        pil_image=pil_img,
        base64_jpeg=b64,
        width=pil_img.width,
        height=pil_img.height,
    )


def capture_full_screen(screen_index: int = 0) -> CaptureResult:
    """Chụp toàn bộ màn hình theo chỉ số (mặc định màn hình chính)."""
    screens = QGuiApplication.screens()
    if not screens:
        raise RuntimeError("Không phát hiện màn hình nào.")
    screen = screens[min(screen_index, len(screens) - 1)]
    geo = screen.geometry()
    pixmap = screen.grabWindow(0)
    pil_img = qpixmap_to_pil(pixmap)
    b64 = encode_image_base64_jpeg(pil_img)
    return CaptureResult(
        rect=geo,
        pil_image=pil_img,
        base64_jpeg=b64,
        width=pil_img.width,
        height=pil_img.height,
    )


def save_capture_to_file(capture: CaptureResult, output_dir: Path, prefix: str = "snap") -> Path:
    """Lưu ảnh chụp ra file PNG để dùng trong Session Gallery và xuất PDF."""
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_time = capture.timestamp.replace(":", "")
    file_path = output_dir / f"{prefix}_{safe_time}_{capture.width}x{capture.height}.png"
    capture.pil_image.save(file_path, format="PNG")
    return file_path
