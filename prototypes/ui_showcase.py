"""UI Prototype Showcase — Giao diện mẫu Blue & White High-Contrast (nền trắng, sáng tối rõ ràng)."""

from __future__ import annotations

import sys

from PySide6.QtCore import QSize, Qt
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
from src.shared.ui_kit import FloatingDockBar, RegionSnipOverlay, apply_app_theme, svg_icon


def _as_embedded_widget(win: QWidget) -> QWidget:
    """Chuyển cửa sổ nổi sang dạng widget nhúng để hiển thị trực tiếp bên phải Showcase."""
    win.setWindowFlags(Qt.WindowType.Widget)
    win.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
    return win


def _wrap_preview_block(title: str, module_tag: str, content_widget: QWidget) -> QFrame:
    """Khung trưng bày nền trắng tinh, viền rõ, tách bạch với nền xám xanh nhạt."""
    frame = QFrame()
    frame.setObjectName("PreviewBlock")
    frame.setStyleSheet(
        "QFrame#PreviewBlock { background-color: #FFFFFF; border: 1.5px solid #C5CEE8; border-radius: 16px; }"
    )
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 14, 16, 16)
    layout.setSpacing(10)

    header = QHBoxLayout()
    lbl_title = QLabel(title)
    lbl_title.setStyleSheet("font-size: 13.5px; font-weight: 700; color: #0B1048; background: transparent; border: none;")

    lbl_tag = QLabel(module_tag)
    lbl_tag.setStyleSheet(
        "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; font-weight: 600; "
        "color: #3E4BF5; background-color: #EEF1FF; border: 1px solid #CFD6FF; "
        "border-radius: 6px; padding: 2px 8px;"
    )
    header.addWidget(lbl_title)
    header.addStretch()
    header.addWidget(lbl_tag)
    layout.addLayout(header)
    layout.addWidget(content_widget)
    return frame


class PrototypeShowcaseWindow(QMainWindow):
    """Cửa sổ trưng bày Prototype 2 cột: nền trắng sáng kết hợp mảng tối xanh đêm sắc nét."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AnnotaAI Prototype (Blue & White)")
        self.resize(1380, 860)
        self.setStyleSheet("QMainWindow { background-color: #EDF1FA; }")

        self.bus = EventBus()
        self.ai_client = MultiProviderAIClient()
        self.ctx = AppContext(event_bus=self.bus, ai_client=self.ai_client)

        self.live_f1_plugin = DrawingOverlayPlugin(self.ctx)
        self.live_f1_plugin.setup()
        self.live_snip = RegionSnipOverlay("Kéo chuột để chọn vùng chụp (nhấn Esc để hủy)")

        self._nav_icons: list[str] = ["grid", "pen", "scan", "ocr", "book", "settings"]
        self._build_layout()

    def _build_layout(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(14)

        # ================== CỘT TRÁI: SIDEBAR SÁNG TỐI RÕ RÀNG ==================
        sidebar = QFrame()
        sidebar.setFixedWidth(262)
        sidebar.setStyleSheet(
            "QFrame#ShowcaseSidebar { background-color: #FFFFFF; border: 1.5px solid #C5CEE8; border-radius: 16px; }"
        )
        sidebar.setObjectName("ShowcaseSidebar")
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(0, 0, 0, 14)
        side_layout.setSpacing(12)

        # Khối đầu Sidebar màu xanh đêm đậm tạo điểm neo thị giác rõ ràng
        brand_header = QFrame()
        brand_header.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #080C3A, stop:1 #1A247A); "
            "border-top-left-radius: 14px; border-top-right-radius: 14px; border: none; }"
        )
        bh_lay = QVBoxLayout(brand_header)
        bh_lay.setContentsMargins(16, 16, 16, 14)
        bh_lay.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_logo = QLabel()
        brand_logo.setPixmap(svg_icon("brand_mark", "#8E9BFF", 22).pixmap(22, 22))
        brand_logo.setStyleSheet("border: none; background: transparent;")
        brand = QLabel("ANNOTA AI")
        brand.setStyleSheet(
            "font-size: 15px; font-weight: 800; color: #FFFFFF; letter-spacing: 1.4px; border: none; background: transparent;"
        )
        brand_row.addWidget(brand_logo)
        brand_row.addWidget(brand)
        brand_row.addStretch()
        bh_lay.addLayout(brand_row)

        desc = QLabel("Bộ giao diện mẫu dùng chung cho 3 gói chức năng.")
        desc.setStyleSheet("font-size: 12px; color: #C7D0FF; border: none; background: transparent;")
        desc.setWordWrap(True)
        bh_lay.addWidget(desc)
        side_layout.addWidget(brand_header)

        # Thân Sidebar nền trắng
        side_body = QWidget()
        sb_lay = QVBoxLayout(side_body)
        sb_lay.setContentsMargins(12, 0, 12, 0)
        sb_lay.setSpacing(10)

        self.nav_list = QListWidget()
        self.nav_list.setIconSize(QSize(15, 15))
        nav_labels = [
            "Tất cả màn hình",
            "Thanh Dock và Bảng vẽ (F1)",
            "Hỏi AI theo vùng chọn (F2)",
            "Nhận diện chữ viết tay (F2)",
            "Phiên giảng và Xuất PDF (F3)",
            "Cài đặt AI và Dự phòng (F3)",
        ]
        for icon_name, label in zip(self._nav_icons, nav_labels):
            item = QListWidgetItem(svg_icon(icon_name, "#1D255E", 15), label)
            self.nav_list.addItem(item)
        self.nav_list.currentRowChanged.connect(self._on_nav_changed)
        sb_lay.addWidget(self.nav_list, stretch=1)

        live_lbl = QLabel("Thử trực tiếp trên màn hình")
        live_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #0B1048; border: none; background: transparent;")
        sb_lay.addWidget(live_lbl)

        btn_live_draw = QPushButton("Mở lớp phủ vẽ thật (F1)")
        btn_live_draw.setProperty("variant", "primary")
        btn_live_draw.setIcon(svg_icon("pen", "#FFFFFF", 14))
        btn_live_draw.setIconSize(QSize(14, 14))
        btn_live_draw.clicked.connect(self.live_f1_plugin.toggle)
        sb_lay.addWidget(btn_live_draw)

        btn_live_snip = QPushButton("Thử kéo chọn vùng")
        btn_live_snip.setIcon(svg_icon("scan", "#141B54", 14))
        btn_live_snip.setIconSize(QSize(14, 14))
        btn_live_snip.clicked.connect(self.live_snip.start_snip)
        sb_lay.addWidget(btn_live_snip)

        side_layout.addWidget(side_body, stretch=1)
        main_layout.addWidget(sidebar)

        # ================== CỘT PHẢI: KHUNG TRƯNG BÀY ==================
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_overview_page())
        self.pages.addWidget(self._build_single_page("Thanh Dock và Bảng vẽ", "f1_drawing_overlay", self._make_docks_sample()))
        self.pages.addWidget(self._build_single_page("Hỏi AI theo vùng chọn", "f2_ai_assistant", self._make_qa_sample()))
        self.pages.addWidget(self._build_single_page("Nhận diện chữ viết tay", "f2_ai_assistant", self._make_ocr_sample()))
        self.pages.addWidget(self._build_single_page("Phiên giảng và Tổng kết PDF", "f3_session_summary", self._make_summary_sample()))
        self.pages.addWidget(self._build_single_page("Cài đặt AI và Dự phòng", "f3_session_summary", self._make_settings_sample()))
        main_layout.addWidget(self.pages, stretch=1)

        self.nav_list.setCurrentRow(0)

    def _on_nav_changed(self, idx: int) -> None:
        if 0 <= idx < self.pages.count():
            self.pages.setCurrentIndex(idx)
        for row, icon_name in enumerate(self._nav_icons):
            item = self.nav_list.item(row)
            if item is not None:
                color = "#FFFFFF" if row == idx else "#1D255E"
                item.setIcon(svg_icon(icon_name, color, 15))

    def _make_palette_strip(self) -> QWidget:
        strip = QWidget()
        row = QHBoxLayout(strip)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        swatches = [
            ("#FFFFFF", "Card"),
            ("#EDF1FA", "Page"),
            ("#C5CEE8", "Border"),
            ("#0B1048", "Midnight"),
            ("#3E4BF5", "Periwinkle"),
            ("#6B79FF", "Lavender"),
        ]
        for hex_code, name in swatches:
            pill = QFrame()
            pill.setStyleSheet(
                "QFrame { background-color: #F4F6FC; border: 1px solid #C5CEE8; border-radius: 14px; }"
            )
            p_lay = QHBoxLayout(pill)
            p_lay.setContentsMargins(10, 5, 12, 5)
            p_lay.setSpacing(7)

            dot = QFrame()
            dot.setFixedSize(12, 12)
            dot.setStyleSheet(f"background: {hex_code}; border: 1px solid #8E9AC9; border-radius: 6px;")

            txt = QLabel(f"{name}  {hex_code}")
            txt.setStyleSheet(
                "font-family: 'Cascadia Mono', Consolas, monospace; font-size: 11px; "
                "font-weight: 600; color: #0E133D; border: none; background: transparent;"
            )

            p_lay.addWidget(dot)
            p_lay.addWidget(txt)
            row.addWidget(pill)
        row.addStretch()
        return strip

    def _make_docks_sample(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        main_dock = FloatingDockBar(title="AnnotaAI", show_close=True)
        main_dock.add_action_button("f1", "Vẽ", "pen", "Gói 1", checkable=True)
        main_dock.add_separator()
        main_dock.add_action_button("f2a", "Hỏi AI", "scan", "Gói 2")
        main_dock.add_action_button("f2b", "Nhận diện chữ", "ocr", "Gói 2")
        main_dock.add_separator()
        main_dock.add_action_button("f3a", "Tổng kết", "book", "Gói 3")
        main_dock.add_action_button("f3b", "Cài đặt", "settings", "Gói 3")
        _as_embedded_widget(main_dock)

        dummy_canvas = DrawingOverlayCanvas()
        draw_bar = DrawingSubToolbar(dummy_canvas)
        _as_embedded_widget(draw_bar)

        lbl1 = QLabel("Thanh điều khiển chính (App Shell)")
        lbl1.setObjectName("MutedLabel")
        lbl2 = QLabel("Thanh công cụ vẽ chú thích (Gói 1)")
        lbl2.setObjectName("MutedLabel")

        lay.addWidget(lbl1)
        lay.addWidget(main_dock, alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(lbl2)
        lay.addWidget(draw_bar, alignment=Qt.AlignmentFlag.AlignLeft)
        return box

    def _make_qa_sample(self) -> QWidget:
        win = VisionQAWindow(self.ctx)
        win.result_view.set_markdown(
            "### Quicksort hoạt động như thế nào\n\n"
            "Thuật toán chọn một phần tử chốt (pivot), tách mảng thành hai phần nhỏ hơn và lớn hơn pivot, rồi lặp lại trên từng nửa.\n\n"
            "- Độ phức tạp trung bình: `O(n log n)`\n"
            "- Trường hợp xấu nhất khi mảng đã sắp xếp sẵn: `O(n²)`\n"
            "- Gợi ý giảng bài: khoanh trực tiếp vị trí pivot trước khi chuyển sang bước phân hoạch.",
            meta_info="Groq Vision (1.1s)",
        )
        win.setMinimumHeight(490)
        return _as_embedded_widget(win)

    def _make_ocr_sample(self) -> QWidget:
        win = HandwritingOCRWindow(self.ctx)
        win.ocr_editor.setPlainText("∑ (xᵢ - x̄)² / n  →  Phương sai mẫu\nĐộ phức tạp trung bình: O(n log n)")
        win.status_label.setText("Groq Vision (0.8s)")
        win.setMinimumHeight(440)
        return _as_embedded_widget(win)

    def _make_summary_sample(self) -> QWidget:
        win = SessionSummaryWindow(self.ctx)
        win.add_session_item(
            SessionItem(
                title="Kiến trúc Plugin tách 3 gói độc lập",
                image_path="",
                notes="Giúp 3 thành viên code song song không xung đột Git",
                source="vision_qa",
            )
        )
        win.add_session_item(
            SessionItem(
                title="Công thức đánh giá độ phức tạp thuật toán",
                image_path="",
                notes="Nhận diện từ chữ viết tay và dán trực tiếp lên bảng",
                source="manual",
            )
        )
        win.summary_view.set_markdown(
            "## Tổng kết buổi học\n\n"
            "1. Ứng dụng tách UI Kit dùng chung khỏi 3 thư mục chức năng độc lập.\n"
            "2. Giảng viên khoanh vùng để giải thích ngay trên slide và chuyển chữ viết tay thành văn bản in.\n"
            "3. Câu hỏi ôn tập: Khi nào cần bật chế độ xuyên chuột lúc trình chiếu?",
            meta_info="Sẵn sàng xuất Markdown hoặc PDF",
        )
        win.setMinimumHeight(530)
        return _as_embedded_widget(win)

    def _make_settings_sample(self) -> QWidget:
        win = SettingsWindow(self.ctx)
        win.setMinimumHeight(420)
        return _as_embedded_widget(win)

    def _build_overview_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(2, 2, 10, 10)
        grid.setSpacing(14)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        grid.addWidget(
            _wrap_preview_block("Bảng màu Blue & White High-Contrast", "tokens.py", self._make_palette_strip()),
            0, 0, 1, 2,
        )
        grid.addWidget(
            _wrap_preview_block("Thanh Dock chính và Bảng vẽ chú thích", "f1_drawing_overlay", self._make_docks_sample()),
            1, 0, 1, 2,
        )
        grid.addWidget(
            _wrap_preview_block("Hỏi AI theo vùng chọn", "f2_ai_assistant", self._make_qa_sample()),
            2, 0,
        )
        grid.addWidget(
            _wrap_preview_block("Nhận diện chữ viết tay và dán màn hình", "f2_ai_assistant", self._make_ocr_sample()),
            2, 1,
        )
        grid.addWidget(
            _wrap_preview_block("Phiên giảng, Tổng kết AI và Xuất PDF", "f3_session_summary", self._make_summary_sample()),
            3, 0,
        )
        grid.addWidget(
            _wrap_preview_block("Cài đặt API và Chế độ ngoại tuyến", "f3_session_summary", self._make_settings_sample()),
            3, 1,
        )

        scroll.setWidget(container)
        return scroll

    def _build_single_page(self, heading: str, module_tag: str, widget: QWidget) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        wrapper = QWidget()
        lay = QVBoxLayout(wrapper)
        lay.setContentsMargins(4, 4, 10, 10)
        lay.addWidget(_wrap_preview_block(heading, module_tag, widget))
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
