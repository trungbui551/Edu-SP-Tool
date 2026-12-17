"""UI Prototype Showcase — Trình duyệt mẫu toàn bộ giao diện chuẩn của AnnotaAI.

Dùng để Nhóm trưởng giới thiệu & thống nhất diện mạo mẫu với 3 thành viên trước khi
các thành viên bắt đầu triển khai logic vào từng thư mục f1, f2, f3.

Chạy lệnh từ thư mục gốc dự án:
    python -m prototypes.ui_showcase
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from src.features.f1_drawing_overlay.plugin import DrawingOverlayPlugin
from src.features.f2_ai_assistant.ui_prototype import HandwritingOCRWindow, VisionQAWindow
from src.features.f3_session_summary.ui_prototype import SessionSummaryWindow, SettingsWindow
from src.shared.ai_client import MultiProviderAIClient
from src.shared.contracts import AppContext, EventBus, SessionItem
from src.shared.ui_kit import FloatingCardWindow, RegionSnipOverlay, apply_app_theme


class PrototypeShowcaseHub(FloatingCardWindow):
    """Bảng điều khiển mở nhanh toàn bộ các màn hình Prototype để cả nhóm đối chiếu."""

    def __init__(self) -> None:
        super().__init__(
            title="🎨 AnnotaAI — Prototype Giao Diện Mẫu",
            badge_text="UI Kit v1",
            width=430,
            height=470,
        )
        self.bus = EventBus()
        self.ai_client = MultiProviderAIClient()
        self.ctx = AppContext(event_bus=self.bus, ai_client=self.ai_client)

        # Khởi tạo trước tất cả màn hình mẫu của 3 chức năng
        self.f1_plugin = DrawingOverlayPlugin(self.ctx)
        self.f1_plugin.setup()

        self.qa_win = VisionQAWindow(self.ctx)
        self.qa_win.result_view.set_markdown(
            "### Giải thích mẫu (Prototype UI)\n\n"
            "- **Thuật toán Quicksort** có độ phức tạp trung bình `O(n log n)`.\n"
            "- Chia mảng dựa trên phần tử chốt (*pivot*) và đệ quy 2 nửa.\n"
            "- **Mẹo giảng dạy:** Vẽ mũi tên minh họa vị trí *pivot* ngay trên slide.",
            meta_info="✅ Groq Vision (Prototype Sample) • 1.1s",
        )

        self.ocr_win = HandwritingOCRWindow(self.ctx)
        self.ocr_win.ocr_editor.setPlainText("∑ (xᵢ - x̄)² / n  →  Phương sai mẫu (Sample Variance)")
        self.ocr_win.status_label.setText("✅ Mẫu kết quả OCR sẵn sàng chỉnh sửa & dán lên màn hình")

        self.summary_win = SessionSummaryWindow(self.ctx)
        self.summary_win.add_session_item(
            SessionItem(
                title="Slide 1: Tổng quan Kiến trúc Plugin",
                image_path="",
                notes="Nhấn mạnh 3 module độc lập không phụ thuộc nhau",
                source="vision_qa",
            )
        )
        self.summary_win.add_session_item(
            SessionItem(
                title="Slide 2: Công thức tính Độ phức tạp",
                image_path="",
                notes="Đã OCR và dán trực tiếp lên bảng trắng",
                source="manual",
            )
        )

        self.settings_win = SettingsWindow(self.ctx)
        self.snip_overlay = RegionSnipOverlay("Thử kéo chuột chọn vùng màn hình (UI Kit) • ESC để hủy")

        self._build_hub()

    def _build_hub(self) -> None:
        intro = QLabel(
            "Bấm từng nút bên dưới để xem giao diện chuẩn của từng chức năng. "
            "Cả 3 thành viên triển khai logic trực tiếp trên các khung này để đồng bộ 100% UI."
        )
        intro.setObjectName("MutedLabel")
        intro.setWordWrap(True)
        self.body_layout.addWidget(intro)

        buttons = [
            ("✏️ [F1] Bật / Tắt Lớp phủ & Bảng vẽ mẫu", "primary", self.f1_plugin.toggle),
            ("🤖 [F2] Mở Popup Khoanh vùng Hỏi AI (Vision Q&A)", "", self._open_qa),
            ("✍️ [F2] Mở Popup OCR Chữ viết tay", "", self._open_ocr),
            ("📚 [F3] Mở Cửa sổ Phiên giảng & Tổng kết PDF", "", self._open_summary),
            ("⚙️ [F3] Mở Cửa sổ Cài đặt API & Demo Mode", "", self._open_settings),
            ("✂️ [UI Kit] Thử Lớp phủ kéo chọn vùng (RegionSnipOverlay)", "", self.snip_overlay.start_snip),
        ]

        for label, variant, handler in buttons:
            btn = QPushButton(label)
            if variant:
                btn.setProperty("variant", variant)
            btn.clicked.connect(handler)
            self.body_layout.addWidget(btn)

        self.body_layout.addStretch()

        quit_btn = QPushButton("Đóng Prototype Showcase")
        quit_btn.setProperty("variant", "danger")
        quit_btn.clicked.connect(QApplication.instance().quit)
        self.footer_layout.addStretch()
        self.footer_layout.addWidget(quit_btn)

    def _open_qa(self) -> None:
        self.qa_win.move(self.x() + 450, self.y())
        self.qa_win.show()
        self.qa_win.raise_()

    def _open_ocr(self) -> None:
        self.ocr_win.move(self.x() + 470, self.y() + 40)
        self.ocr_win.show()
        self.ocr_win.raise_()

    def _open_summary(self) -> None:
        self.summary_win.move(self.x() + 490, self.y() + 20)
        self.summary_win.show()
        self.summary_win.raise_()

    def _open_settings(self) -> None:
        self.settings_win.move(self.x() + 510, self.y() + 60)
        self.settings_win.show()
        self.settings_win.raise_()


def main() -> None:
    app = QApplication(sys.argv)
    apply_app_theme(app)

    hub = PrototypeShowcaseHub()
    hub.move(80, 90)
    hub.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
