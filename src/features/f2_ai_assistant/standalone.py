"""Chạy & kiểm thử độc lập Gói 2 (Thành viên 2) không cần chờ Gói 1 & Gói 3.

Hỗ trợ kiểm thử đầy đủ cả 3 luồng:
  1. Hỏi AI theo vùng (Follow-up Chat nhiều lượt + Ghim buổi học)
  2. Công thức & Đồ thị (Chuẩn hóa cú pháp tự nhiên + Dán đồ thị ảnh nổi)
  3. Nhận diện chữ viết tay OCR (Tiền xử lý Pillow + Dán văn bản theo cỡ chữ)

Chạy lệnh từ thư mục gốc dự án:
    python -m src.features.f2_ai_assistant.standalone
"""

from __future__ import annotations

import sys
from typing import Optional

from PIL import Image, ImageDraw
from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import QFont, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.features.f2_ai_assistant.plugin import AIAssistantPlugin
from src.features.f2_ai_assistant.ui_prototype import place_window_near_rect
from src.shared.ai_client import MultiProviderAIClient
from src.shared.capture import encode_image_base64_jpeg
from src.shared.contracts import AppContext, CaptureResult, EventBus, SessionItem
from src.shared.ui_kit import FloatingCardWindow, FloatingDockBar, apply_app_theme, svg_icon


class _StampPreviewCard(FloatingCardWindow):
    """Cửa sổ nổi mô phỏng vùng đã dán (văn bản hoặc ảnh đồ thị) trong chế độ chạy độc lập."""

    def __init__(
        self,
        title: str,
        badge: str,
        width: int,
        height: int,
    ) -> None:
        super().__init__(title=title, badge_text=badge, width=width, height=height)
        self.footer_widget.setVisible(False)


class _StandaloneToast(QLabel):
    """Thông báo nổi gọn nhẹ chuẩn Blue & White High-Contrast cho chế độ kiểm thử độc lập."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, level: str, message: str) -> None:
        palette = {
            "success": ("#0B1048", "#FFFFFF", "#3E4BF5"),
            "warning": ("#FFF8EB", "#7C4A03", "#E5B25D"),
            "error": ("#FFF1F3", "#9F1239", "#E58C9B"),
            "info": ("#FFFFFF", "#0E133D", "#B8C3E6"),
        }
        bg, fg, border = palette.get(level, palette["info"])
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1.5px solid {border}; "
            "border-radius: 14px; padding: 9px 16px; font-weight: 600;"
        )
        self.setText(message)
        self.adjustSize()

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            x = geo.center().x() - self.width() // 2
            y = geo.bottom() - self.height() - 32
            self.move(x, y)

        self.show()
        self.raise_()
        self._timer.start(2400)


def _create_sample_capture(label_text: str, rect: QRect) -> CaptureResult:
    """Tạo ảnh mẫu gọn gàng để kiểm thử nhanh không cần khoanh tay mỗi lần chạy."""
    img = Image.new("RGB", (440, 140), "#F6F8FE")
    draw = ImageDraw.Draw(img)
    draw.rectangle([6, 6, 433, 133], outline="#3E4BF5", width=2)
    draw.text((22, 26), "AnnotaAI — Mau kiem thu doc lap F2", fill="#0B1048")
    draw.text((22, 68), label_text, fill="#1E293B")
    return CaptureResult(
        rect=rect,
        pil_image=img,
        base64_jpeg=encode_image_base64_jpeg(img),
        width=img.width,
        height=img.height,
    )


def main() -> None:
    app = QApplication(sys.argv)
    apply_app_theme(app)

    bus = EventBus()
    ctx = AppContext(event_bus=bus, ai_client=MultiProviderAIClient())
    plugin = AIAssistantPlugin(ctx)
    plugin.setup()

    # Giữ tham chiếu các cửa sổ preview nổi (Text Stamp & Graph Pixmap Stamp) để không bị thu gom rác
    preview_windows: list[QWidget] = []
    toast = _StandaloneToast()

    def _clamp_to_screen(widget: QWidget, target_rect: Optional[QRect]) -> None:
        if target_rect is not None and not target_rect.isNull():
            place_window_near_rect(widget, target_rect)
            return
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            widget.move(geo.center().x() - widget.width() // 2, geo.center().y() - widget.height() // 2)

    def _preview_stamp_text(text: str, rect: Optional[QRect]) -> None:
        font_pt = plugin.ocr_window.selected_font_size if plugin.ocr_window is not None else 16
        card = _StampPreviewCard(
            title="Văn bản đã dán",
            badge=f"OCR {font_pt}pt",
            width=420,
            height=180,
        )
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        font = QFont(lbl.font())
        font.setPointSize(font_pt)
        font.setWeight(QFont.Weight.DemiBold)
        lbl.setFont(font)
        lbl.setStyleSheet(
            "background-color: #F6F8FE; color: #0B1048; border: 1px solid #C5CEE8; "
            "border-radius: 10px; padding: 12px 14px;"
        )
        card.body_layout.addWidget(lbl)
        card.adjustSize()
        card.resize(max(340, min(560, card.width())), max(135, min(320, card.height())))
        _clamp_to_screen(card, rect)
        card.show()
        card.raise_()
        preview_windows.append(card)
        print(f"[Standalone F2] Đã nhận canvas_stamp_text ({font_pt}pt): {text}")

    def _preview_stamp_pixmap(pixmap: QPixmap, rect: Optional[QRect]) -> None:
        if pixmap is None or pixmap.isNull():
            return
        dpr = max(1.0, pixmap.devicePixelRatio())
        logical_w = int(round(pixmap.width() / dpr))
        logical_h = int(round(pixmap.height() / dpr))

        card = _StampPreviewCard(
            title="Đồ thị đã dán lên màn hình",
            badge="Graph Stamp",
            width=max(420, min(640, logical_w + 36)),
            height=max(260, min(460, logical_h + 76)),
        )
        img_label = QLabel()
        img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_label.setPixmap(pixmap)
        card.body_layout.addWidget(img_label)

        close_row = QHBoxLayout()
        close_row.addStretch()
        dismiss_btn = QPushButton("Đóng bản xem trước")
        dismiss_btn.setIcon(svg_icon("close", "#141B54", 13))
        dismiss_btn.setIconSize(QSize(13, 13))
        dismiss_btn.clicked.connect(card.close)
        close_row.addWidget(dismiss_btn)
        card.body_layout.addLayout(close_row)

        _clamp_to_screen(card, rect)
        card.show()
        card.raise_()
        preview_windows.append(card)
        print(
            f"[Standalone F2] Đã nhận canvas_stamp_pixmap: "
            f"{pixmap.width()}x{pixmap.height()}px (dpr={dpr:g})"
        )

    def _on_session_item(item: SessionItem) -> None:
        print(f"[Standalone F2] Đã phát session_add_item: {item.title} | ảnh={item.image_path}")
        toast.show_message("success", f"Đã ghi nhận dấu mốc: {item.title}")

    bus.canvas_stamp_text.connect(_preview_stamp_text)
    bus.canvas_stamp_pixmap.connect(_preview_stamp_pixmap)
    bus.session_add_item.connect(_on_session_item)
    bus.toast_requested.connect(toast.show_message)

    def _quick_demo_graph() -> None:
        """Mở nhanh luồng Công thức & Đồ thị với vùng chụp mẫu (Mock Mode)."""
        if plugin.graph_window is not None:
            sample = _create_sample_capture("y = 2x^2 - 4x + 3", QRect(120, 140, 320, 110))
            plugin.graph_window.load_capture(sample)

    def _quick_demo_qa() -> None:
        """Mở nhanh luồng Hỏi AI với vùng chụp mẫu (Mock Mode)."""
        if plugin.qa_window is not None:
            sample = _create_sample_capture("QuickSort: O(n log n) trung binh", QRect(120, 160, 360, 120))
            plugin.qa_window.load_capture(sample, auto_explain=True)

    def _quick_demo_ocr() -> None:
        """Mở nhanh luồng OCR chữ viết tay với vùng chụp mẫu (Mock Mode)."""
        if plugin.ocr_window is not None:
            sample = _create_sample_capture("E = m*c^2 | O(n log n)", QRect(140, 200, 320, 100))
            plugin.ocr_window.load_capture(sample)

    dock = FloatingDockBar(title="F2 Test: Trợ lý AI, Đồ thị & OCR", show_close=True)
    for spec in plugin.get_dock_actions():
        dock.add_action_button(
            action_id=spec.action_id,
            label=spec.label,
            icon_text=spec.icon_text,
            tooltip=spec.tooltip,
            callback=spec.callback,
        )

    dock.add_separator()
    dock.add_action_button(
        action_id="demo_qa",
        label="Mẫu AI",
        icon_text="spark",
        tooltip="Nạp nhanh ảnh mẫu để kiểm thử luồng Hỏi AI nhiều lượt",
        callback=_quick_demo_qa,
    )
    dock.add_action_button(
        action_id="demo_graph",
        label="Mẫu Đồ thị",
        icon_text="graph",
        tooltip="Nạp nhanh phương trình mẫu để kiểm thử đồ thị và dán lên màn hình",
        callback=_quick_demo_graph,
    )
    dock.add_action_button(
        action_id="demo_ocr",
        label="Mẫu OCR",
        icon_text="ocr",
        tooltip="Nạp nhanh ảnh mẫu để kiểm thử tiền xử lý OCR và dán chữ",
        callback=_quick_demo_ocr,
    )

    def _shutdown() -> None:
        plugin.teardown()
        for w in preview_windows:
            w.close()
        app.quit()

    dock.close_requested.connect(_shutdown)
    dock.move(140, 36)
    dock.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
