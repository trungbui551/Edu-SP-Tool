"""UI Prototype Showcase — Trình duyệt mẫu toàn bộ giao diện chuẩn của AnnotaAI.

Bố cục 2 cột trực quan:
- Cột trái: Danh sách điều hướng các màn hình mẫu & nút mở chế độ cửa sổ nổi thật.
- Cột phải: Hiển thị SẴN trực tiếp các giao diện mẫu (F1, F2, F3, UI Kit) cạnh nhau
            để cả nhóm xem tổng thể và bấm thử tương tác ngay lập tức.

Chạy lệnh từ thư mục gốc dự án:
    python -m prototypes.ui_showcase
"""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.features.f1_drawing_overlay.plugin import DrawingOverlayPlugin
from src.features.f1_drawing_overlay.ui_prototype import DrawingOverlayCanvas, DrawingSubToolbar
from src.features.f2_ai_assistant.ui_prototype import HandwritingOCRWindow, VisionQAWindow
from src.features.f3_session_summary.ui_prototype import SessionSummaryWindow, SettingsWindow
from src.shared.ai_client import MultiProviderAIClient
from src.shared.contracts import AppContext, EventBus, SessionItem
from src.shared.ui_kit import FloatingDockBar, RegionSnipOverlay, apply_app_theme


def _as_embedded_widget(win: QWidget) -> QWidget:
    """Chuyển cửa sổ nổi sang dạng widget nhúng để hiển thị trực tiếp bên phải Showcase."""
    win.setWindowFlags(Qt.WindowType.Widget)
    win.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
    return win


def _wrap_preview_block(title: str, subtitle: str, content_widget: QWidget) -> QFrame:
    """Khung trưng bày gọn gàng có tiêu đề phân biệt từng gói chức năng."""
    frame = QFrame()
    frame.setStyleSheet(
        "QFrame#PreviewBlock { background-color: #111827; border: 1px solid rgba(148,163,184,0.22); "
        "border-radius: 14px; }"
    )
    frame.setObjectName("PreviewBlock")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 14)
    layout.setSpacing(8)

    header = QHBoxLayout()
    lbl_title = QLabel(title)
    lbl_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #E0E7FF;")
    lbl_sub = QLabel(subtitle)
    lbl_sub.setStyleSheet("font-size: 11px; color: #94A3B8;")
    header.addWidget(lbl_title)
    header.addStretch()
    header.addWidget(lbl_sub)
    layout.addLayout(header)
    layout.addWidget(content_widget)
    return frame


class PrototypeShowcaseWindow(QMainWindow):
    """Cửa sổ trưng bày Prototype 2 cột: Menu bên trái + Giao diện mẫu hiện sẵn bên phải."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AnnotaAI — Prototype Giao Diện Mẫu (UI Kit v1)")
        self.resize(1320, 820)
        self.setStyleSheet("QMainWindow { background-color: #090E1A; }")

        self.bus = EventBus()
        self.ai_client = MultiProviderAIClient()
        self.ctx = AppContext(event_bus=self.bus, ai_client=self.ai_client)

        # Các đối tượng thực để test chế độ cửa sổ nổi ngoài màn hình
        self.live_f1_plugin = DrawingOverlayPlugin(self.ctx)
        self.live_f1_plugin.setup()
        self.live_snip = RegionSnipOverlay("Thử kéo chuột chọn vùng màn hình (UI Kit) • ESC để hủy")

        self._build_layout()

    def _build_layout(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        # ================== CỘT TRÁI: SIDEBAR ĐIỀU HƯỚNG ==================
        sidebar = QFrame()
        sidebar.setFixedWidth(270)
        sidebar.setStyleSheet(
            "QFrame { background-color: #0F172A; border: 1px solid rgba(148,163,184,0.24); border-radius: 14px; }"
        )
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 16, 14, 14)
        side_layout.setSpacing(10)

        brand = QLabel("🎨 AnnotaAI Prototype")
        brand.setStyleSheet("font-size: 16px; font-weight: 800; color: #F8FAFC; border: none;")
        side_layout.addWidget(brand)

        desc = QLabel("Toàn bộ giao diện mẫu chuẩn UI Kit được hiển thị sẵn bên phải. Chọn từng mục để soi chi tiết:")
        desc.setStyleSheet("font-size: 12px; color: #94A3B8; border: none;")
        desc.setWordWrap(True)
        side_layout.addWidget(desc)

        self.nav_list = QListWidget()
        nav_items = [
            "🧩 Tất cả giao diện (Tổng quan)",
            "🧭 Thanh Dock chính + Bảng vẽ (F1)",
            "🤖 Popup Hỏi AI — Vision Q&A (F2)",
            "✍️ Popup OCR Chữ viết tay (F2)",
            "📚 Phiên giảng & Tổng kết PDF (F3)",
            "⚙️ Cài đặt AI & Demo Mode (F3)",
        ]
        for text in nav_items:
            self.nav_list.addItem(QListWidgetItem(text))
        self.nav_list.setCurrentRow(0)
        self.nav_list.currentRowChanged.connect(self._on_nav_changed)
        side_layout.addWidget(self.nav_list, stretch=1)

        live_lbl = QLabel("Trải nghiệm cửa sổ nổi thật:")
        live_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #CBD5E1; border: none; margin-top: 4px;")
        side_layout.addWidget(live_lbl)

        btn_live_draw = QPushButton("✏️ Bật/Tắt Lớp phủ vẽ thật (F1)")
        btn_live_draw.setProperty("variant", "primary")
        btn_live_draw.clicked.connect(self.live_f1_plugin.toggle)
        side_layout.addWidget(btn_live_draw)

        btn_live_snip = QPushButton("✂️ Thử kéo khoanh vùng (UI Kit)")
        btn_live_snip.clicked.connect(self.live_snip.start_snip)
        side_layout.addWidget(btn_live_snip)

        main_layout.addWidget(sidebar)

        # ================== CỘT PHẢI: KHUNG HIỂN THỊ GIAO DIỆN MẪU ==================
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_overview_page())
        self.pages.addWidget(self._build_single_page("F1 — Thanh Dock & Bảng vẽ", self._make_docks_sample()))
        self.pages.addWidget(self._build_single_page("F2 — Popup Khoanh vùng Hỏi AI", self._make_qa_sample()))
        self.pages.addWidget(self._build_single_page("F2 — Popup OCR Chữ viết tay", self._make_ocr_sample()))
        self.pages.addWidget(self._build_single_page("F3 — Phiên giảng & Tổng kết PDF", self._make_summary_sample()))
        self.pages.addWidget(self._build_single_page("F3 — Cài đặt API & Demo Mode", self._make_settings_sample()))
        main_layout.addWidget(self.pages, stretch=1)

    def _on_nav_changed(self, idx: int) -> None:
        if 0 <= idx < self.pages.count():
            self.pages.setCurrentIndex(idx)

    # ---------- Các nhà máy tạo mẫu giao diện thật (tương tác được ngay) ----------
    def _make_docks_sample(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # 1. Thanh Dock chính của App Shell
        main_dock = FloatingDockBar(title="AnnotaAI", show_close=True)
        main_dock.add_action_button("f1", "Vẽ chú thích", "✏️", "Gói 1 — TV 1", checkable=True)
        main_dock.add_separator()
        main_dock.add_action_button("f2a", "Hỏi AI", "🤖", "Gói 2 — TV 2")
        main_dock.add_action_button("f2b", "OCR Viết tay", "✍️", "Gói 2 — TV 2")
        main_dock.add_separator()
        main_dock.add_action_button("f3a", "Tổng kết", "📚", "Gói 3 — TV 3")
        main_dock.add_action_button("f3b", "Cài đặt", "⚙️", "Gói 3 — TV 3")
        _as_embedded_widget(main_dock)

        # 2. Thanh công cụ vẽ chi tiết của F1
        dummy_canvas = DrawingOverlayCanvas()
        draw_bar = DrawingSubToolbar(dummy_canvas)
        _as_embedded_widget(draw_bar)

        lay.addWidget(QLabel("1) Thanh Floating Dock chính (App Shell):"))
        lay.addWidget(main_dock, alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(QLabel("2) Thanh công cụ vẽ phụ (Gói 1 — f1_drawing_overlay):"))
        lay.addWidget(draw_bar, alignment=Qt.AlignmentFlag.AlignLeft)
        return box

    def _make_qa_sample(self) -> QWidget:
        win = VisionQAWindow(self.ctx)
        win.result_view.set_markdown(
            "### 💡 Giải thích nhanh (Dữ liệu mẫu)\n\n"
            "- **Quicksort** hoạt động theo chiến lược *Chia để trị* với độ phức tạp trung bình `O(n log n)`.\n"
            "- Chọn phần tử chốt (*pivot*), phân hoạch 2 nửa nhỏ hơn và lớn hơn rồi đệ quy.\n"
            "- **Gợi ý giảng dạy:** Dùng bút Laser khoanh phần tử *pivot* trước khi chuyển sang bước phân hoạch.",
            meta_info="✅ Groq Vision (Prototype Sample) • 1.1s",
        )
        win.setMinimumHeight(500)
        return _as_embedded_widget(win)

    def _make_ocr_sample(self) -> QWidget:
        win = HandwritingOCRWindow(self.ctx)
        win.ocr_editor.setPlainText("∑ (xᵢ - x̄)² / n  →  Phương sai mẫu (Sample Variance)\nĐộ phức tạp: O(n log n)")
        win.status_label.setText("✅ Đã nhận diện chữ viết tay — sẵn sàng sửa & bấm 'Dán lên màn hình'")
        win.setMinimumHeight(440)
        return _as_embedded_widget(win)

    def _make_summary_sample(self) -> QWidget:
        win = SessionSummaryWindow(self.ctx)
        win.add_session_item(
            SessionItem(
                title="Slide 1: Kiến trúc Plugin 3 chức năng độc lập",
                image_path="",
                notes="Nhấn mạnh tách thư mục để 4 người không xung đột Git",
                source="vision_qa",
            )
        )
        win.add_session_item(
            SessionItem(
                title="Slide 2: Công thức đánh giá độ phức tạp",
                image_path="",
                notes="Đã OCR từ chữ viết tay và dán trực tiếp lên bảng trắng",
                source="manual",
            )
        )
        win.summary_view.set_markdown(
            "## Tổng kết buổi học (Mẫu)\n\n"
            "1. **Kiến trúc:** Tách UI Kit dùng chung + 3 module dọc độc lập.\n"
            "2. **Trải nghiệm AI:** Khoanh vùng giải thích ngay tại chỗ và OCR viết tay.\n"
            "3. **Câu hỏi ôn tập:** *Vì sao cần chế độ Xuyên chuột khi thuyết trình slide?*",
            meta_info="✅ Sẵn sàng xuất Markdown (.md) & PDF (.pdf)",
        )
        win.setMinimumHeight(540)
        return _as_embedded_widget(win)

    def _make_settings_sample(self) -> QWidget:
        win = SettingsWindow(self.ctx)
        win.setMinimumHeight(420)
        return _as_embedded_widget(win)

    # ---------- Các trang hiển thị bên phải ----------
    def _build_overview_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(4, 4, 10, 10)
        grid.setSpacing(14)

        # Hàng 1 (trải ngang 2 cột): Thanh Dock chính & Thanh công cụ vẽ F1
        grid.addWidget(
            _wrap_preview_block("🧭 App Shell & Gói 1 — Thanh Dock nổi & Bảng vẽ", "f1_drawing_overlay", self._make_docks_sample()),
            0, 0, 1, 2,
        )
        # Hàng 2: F2 Vision Q&A | F2 Handwriting OCR
        grid.addWidget(
            _wrap_preview_block("🤖 Gói 2 — Khoanh vùng Hỏi AI (Vision Q&A)", "f2_ai_assistant", self._make_qa_sample()),
            1, 0,
        )
        grid.addWidget(
            _wrap_preview_block("✍️ Gói 2 — OCR Chữ viết tay & Dán màn hình", "f2_ai_assistant", self._make_ocr_sample()),
            1, 1,
        )
        # Hàng 3: F3 Session Summary & PDF | F3 Settings Multi-Provider
        grid.addWidget(
            _wrap_preview_block("📚 Gói 3 — Phiên giảng, Tổng kết AI & Xuất PDF", "f3_session_summary", self._make_summary_sample()),
            2, 0,
        )
        grid.addWidget(
            _wrap_preview_block("⚙️ Gói 3 — Cài đặt AI (Groq/GitHub/OpenRouter)", "f3_session_summary", self._make_settings_sample()),
            2, 1,
        )

        scroll.setWidget(container)
        return scroll

    def _build_single_page(self, heading: str, widget: QWidget) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        wrapper = QWidget()
        lay = QVBoxLayout(wrapper)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.addWidget(_wrap_preview_block(heading, "Chế độ xem chi tiết (tương tác thử trực tiếp)", widget))
        lay.addStretch()
        scroll.setWidget(wrapper)
        return scroll


def main() -> None:
    app = QApplication(sys.argv)
    apply_app_theme(app)

    win = PrototypeShowcaseWindow()
    win.showNormal()
    win.raise_()
    win.activateWindow()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
