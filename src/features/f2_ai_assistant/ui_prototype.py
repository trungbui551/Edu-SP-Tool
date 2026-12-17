"""Prototype Giao diện chuẩn cho Gói 2 — Hỏi AI theo vùng & Nhận diện chữ viết tay.

Áp dụng triết lý Drafting Slate (SVG vector icons, ngôn ngữ trực diện, không emoji).
Thành viên 2 triển khai logic vào qa_service.py, ocr_service.py và các TODO [F2-01..F2-06].
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
)

from src.features.f2_ai_assistant.math_graph_service import (
    FormulaGraphService,
    MathPlotWidget,
    parse_formula_response,
)
from src.features.f2_ai_assistant.ocr_service import HandwritingOCRService
from src.features.f2_ai_assistant.qa_service import QUICK_PROMPTS, VisionQAService
from src.shared.ai_client import AIResponse, AIWorkerThread
from src.shared.capture import pil_to_qpixmap, save_capture_to_file
from src.shared.contracts import AppContext, CaptureResult, SessionItem
from src.shared.ui_kit import FloatingCardWindow, MarkdownResultView, svg_icon


class VisionQAWindow(FloatingCardWindow):
    """Cửa sổ Hỏi AI từ vùng ảnh đã khoanh trên màn hình."""

    resnip_requested = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Hỏi AI theo vùng chọn",
            badge_text="Vision",
            width=480,
            height=560,
        )
        self.context = context
        self.qa_service = VisionQAService(context.ai_client)
        self._current_capture: Optional[CaptureResult] = None
        self._active_worker: Optional[AIWorkerThread] = None
        self._last_prompt: str = ""
        self._build_ui()

    def _build_ui(self) -> None:
        self.preview_label = QLabel("Kéo chọn một vùng trên màn hình để bắt đầu phân tích.")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setFixedHeight(112)
        self.preview_label.setStyleSheet(
            "background-color: #F2F5FC; border: 1.5px dashed #9CA9D6; "
            "border-radius: 12px; color: #4A5587; padding: 8px;"
        )
        self.body_layout.addWidget(self.preview_label)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(6)
        self.explain_btn = QPushButton("Giải thích")
        self.explain_btn.setProperty("variant", "primary")
        self.explain_btn.clicked.connect(lambda: self._run_prompt(QUICK_PROMPTS["explain"], "Giải thích"))

        self.translate_btn = QPushButton("Dịch tiếng Việt")
        self.translate_btn.clicked.connect(lambda: self._run_prompt(QUICK_PROMPTS["translate"], "Dịch tiếng Việt"))

        self.analyze_btn = QPushButton("Phân tích code")
        self.analyze_btn.clicked.connect(lambda: self._run_prompt(QUICK_PROMPTS["analyze"], "Phân tích code"))

        quick_row.addWidget(self.explain_btn)
        quick_row.addWidget(self.translate_btn)
        quick_row.addWidget(self.analyze_btn)
        self.body_layout.addLayout(quick_row)

        self.result_view = MarkdownResultView("Chọn một tác vụ phía trên hoặc nhập câu hỏi.")
        self.body_layout.addWidget(self.result_view, stretch=1)

        followup_row = QHBoxLayout()
        followup_row.setSpacing(6)
        self.question_input = QLineEdit()
        self.question_input.setPlaceholderText("Hỏi tiếp về vùng ảnh này...")
        self.question_input.returnPressed.connect(self._on_send_custom)

        self.send_btn = QPushButton("Gửi")
        self.send_btn.setProperty("variant", "primary")
        self.send_btn.setIcon(svg_icon("send", "#FFFFFF", 14))
        self.send_btn.setIconSize(QSize(14, 14))
        self.send_btn.clicked.connect(self._on_send_custom)

        followup_row.addWidget(self.question_input, stretch=1)
        followup_row.addWidget(self.send_btn)
        self.body_layout.addLayout(followup_row)

        self.resnip_btn = QPushButton("Chọn vùng khác")
        self.resnip_btn.setIcon(svg_icon("scan", "#141B54", 14))
        self.resnip_btn.setIconSize(QSize(14, 14))
        self.resnip_btn.clicked.connect(self.resnip_requested.emit)
        self.footer_layout.addWidget(self.resnip_btn)

        self.footer_layout.addStretch()

        self.pin_session_btn = QPushButton("Ghim vào buổi học")
        self.pin_session_btn.setProperty("variant", "success")
        self.pin_session_btn.setIcon(svg_icon("pin", "#FFFFFF", 14))
        self.pin_session_btn.setIconSize(QSize(14, 14))
        self.pin_session_btn.clicked.connect(self._on_pin_to_session)
        self.footer_layout.addWidget(self.pin_session_btn)

    def load_capture(self, capture: CaptureResult, auto_explain: bool = True) -> None:
        self._current_capture = capture
        self.qa_service.reset_history()
        pixmap = pil_to_qpixmap(capture.pil_image)
        scaled = pixmap.scaled(
            420, 102, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.preview_label.setPixmap(scaled)
        self.show()
        self.raise_()
        if auto_explain:
            self._run_prompt(QUICK_PROMPTS["explain"], "Giải thích")

    def _on_send_custom(self) -> None:
        text = self.question_input.text().strip()
        if not text:
            return
        self.question_input.clear()
        self._run_prompt(text, text)

    def _run_prompt(self, prompt: str, display_label: str) -> None:
        if self._current_capture is None:
            self.result_view.set_error("Chưa có ảnh vùng chọn. Hãy bấm 'Chọn vùng khác' trước.")
            return

        self._last_prompt = display_label
        self.result_view.set_loading(f"Đang chạy: {display_label}...")
        self._active_worker = self.qa_service.build_worker(self._current_capture.base64_jpeg, prompt)
        self._active_worker.finished_response.connect(lambda res, p=prompt: self._on_ai_done(p, res))
        self._active_worker.start()

    def _on_ai_done(self, prompt: str, response: AIResponse) -> None:
        if response.ok:
            self.qa_service.record_turn(prompt, response)
            meta = f"{response.provider_used} ({response.elapsed_seconds}s)"
            self.result_view.set_markdown(response.text, meta_info=meta)
        else:
            self.result_view.set_error(response.error or "Không rõ nguyên nhân")

    def _on_pin_to_session(self) -> None:
        """[F2-04] Phát sự kiện lưu kết quả Q&A sang Feature 3 qua EventBus."""
        if self._current_capture is None:
            return
        img_path = save_capture_to_file(self._current_capture, self.context.session_dir, prefix="qa")
        item = SessionItem(
            title=f"{self._last_prompt[:44] or 'Slide chú thích'}",
            image_path=str(img_path),
            content_md=self.result_view.get_markdown(),
            source="vision_qa",
        )
        self.context.event_bus.session_add_item.emit(item)
        self.context.event_bus.toast_requested.emit("success", "Đã ghim vào buổi học.")
        self.pin_session_btn.setText("Đã ghim")
        QTimer.singleShot(1400, lambda: self.pin_session_btn.setText("Ghim vào buổi học"))


class HandwritingOCRWindow(FloatingCardWindow):
    """Cửa sổ Nhận diện chữ viết tay và dán văn bản sạch lên màn hình."""

    resnip_requested = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Nhận diện chữ viết tay",
            badge_text="OCR",
            width=450,
            height=450,
        )
        self.context = context
        self.ocr_service = HandwritingOCRService(context.ai_client)
        self._current_capture: Optional[CaptureResult] = None
        self._active_worker: Optional[AIWorkerThread] = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.preview_label = QLabel("Khoanh vùng chữ viết tay hoặc công thức để chuyển thành văn bản.")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setFixedHeight(104)
        self.preview_label.setStyleSheet(
            "background-color: #F2F5FC; border: 1.5px dashed #9CA9D6; "
            "border-radius: 12px; color: #4A5587; padding: 8px;"
        )
        self.body_layout.addWidget(self.preview_label)

        self.status_label = QLabel("Sẵn sàng nhận diện.")
        self.status_label.setObjectName("MutedLabel")
        self.body_layout.addWidget(self.status_label)

        self.ocr_editor = QPlainTextEdit()
        self.ocr_editor.setPlaceholderText("Văn bản sau khi nhận diện sẽ xuất hiện ở đây để chỉnh sửa.")
        self.body_layout.addWidget(self.ocr_editor, stretch=1)

        opt_row = QHBoxLayout()
        opt_row.addWidget(QLabel("Cỡ chữ khi dán"))
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(10, 48)
        self.font_size_spin.setValue(16)
        opt_row.addWidget(self.font_size_spin)
        opt_row.addStretch()
        self.body_layout.addLayout(opt_row)

        self.resnip_btn = QPushButton("Khoanh lại")
        self.resnip_btn.setIcon(svg_icon("scan", "#141B54", 14))
        self.resnip_btn.setIconSize(QSize(14, 14))
        self.resnip_btn.clicked.connect(self.resnip_requested.emit)
        self.footer_layout.addWidget(self.resnip_btn)

        self.footer_layout.addStretch()

        self.copy_btn = QPushButton("Sao chép")
        self.copy_btn.setIcon(svg_icon("copy", "#141B54", 14))
        self.copy_btn.setIconSize(QSize(14, 14))
        self.copy_btn.clicked.connect(self._on_copy)
        self.footer_layout.addWidget(self.copy_btn)

        self.stamp_btn = QPushButton("Dán lên màn hình")
        self.stamp_btn.setProperty("variant", "primary")
        self.stamp_btn.setIcon(svg_icon("stamp", "#FFFFFF", 14))
        self.stamp_btn.setIconSize(QSize(14, 14))
        self.stamp_btn.clicked.connect(self._on_stamp)
        self.footer_layout.addWidget(self.stamp_btn)

    def load_capture(self, capture: CaptureResult) -> None:
        self._current_capture = capture
        pixmap = pil_to_qpixmap(capture.pil_image)
        scaled = pixmap.scaled(
            390, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.preview_label.setPixmap(scaled)
        self.show()
        self.raise_()

        self.status_label.setText("Đang nhận diện chữ viết tay...")
        self.ocr_editor.setPlainText("")
        self._active_worker = self.ocr_service.build_ocr_worker(capture.base64_jpeg)
        self._active_worker.finished_response.connect(self._on_ocr_done)
        self._active_worker.start()

    def _on_ocr_done(self, response: AIResponse) -> None:
        if response.ok:
            self.status_label.setText(f"{response.provider_used} ({response.elapsed_seconds}s)")
            self.ocr_editor.setPlainText(response.text)
        else:
            self.status_label.setText("Không thể nhận diện vùng ảnh này.")
            self.ocr_editor.setPlainText(response.error or "Lỗi không xác định")

    def _on_copy(self) -> None:
        text = self.ocr_editor.toPlainText().strip()
        if text:
            QApplication.clipboard().setText(text)
            self.copy_btn.setText("Đã chép")
            QTimer.singleShot(1400, lambda: self.copy_btn.setText("Sao chép"))

    def _on_stamp(self) -> None:
        """[F2-06] Phát sự kiện dán văn bản sạch lên lớp phủ (Feature 1 tự lắng nghe)."""
        text = self.ocr_editor.toPlainText().strip()
        if not text:
            return
        target_rect = self._current_capture.rect if self._current_capture else None
        self.context.event_bus.canvas_stamp_text.emit(text, target_rect)
        self.hide()


class FormulaGraphWindow(FloatingCardWindow):
    """Popup tức thời cho Công thức / Phương trình: Chú thích giải nhanh + Vẽ đồ thị trực tiếp."""

    resnip_requested = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Công thức và Đồ thị",
            badge_text="Math Graph",
            width=500,
            height=620,
        )
        self.context = context
        self.graph_service = FormulaGraphService(context.ai_client)
        self._current_capture: Optional[CaptureResult] = None
        self._active_worker: Optional[AIWorkerThread] = None
        self._build_ui()

    def _build_ui(self) -> None:
        # 1. Thanh nhập nhanh biểu thức y = f(x) để vẽ lại ngay tức thì
        expr_row = QHBoxLayout()
        expr_row.setSpacing(6)
        lbl = QLabel("y =")
        lbl.setObjectName("SectionLabel")
        self.expr_input = QLineEdit()
        self.expr_input.setPlaceholderText("Ví dụ: x**2 - 4*x + 3 hoặc sin(x)")
        self.expr_input.returnPressed.connect(self._replot_from_input)

        self.plot_btn = QPushButton("Vẽ đồ thị")
        self.plot_btn.setProperty("variant", "primary")
        self.plot_btn.setIcon(svg_icon("graph", "#FFFFFF", 14))
        self.plot_btn.setIconSize(QSize(14, 14))
        self.plot_btn.clicked.connect(self._replot_from_input)

        expr_row.addWidget(lbl)
        expr_row.addWidget(self.expr_input, stretch=1)
        expr_row.addWidget(self.plot_btn)
        self.body_layout.addLayout(expr_row)

        # 2. Khung vẽ đồ thị hàm số tương tác
        self.plot_widget = MathPlotWidget()
        self.body_layout.addWidget(self.plot_widget)

        # 3. Khung chú thích & phân tích công thức (cho cả người dạy & người học)
        self.notes_view = MarkdownResultView("Khoanh vào phương trình trên đề Toán, bài báo hoặc chữ viết tay.")
        self.body_layout.addWidget(self.notes_view, stretch=1)

        # 4. Footer hành động
        self.resnip_btn = QPushButton("Chọn vùng khác")
        self.resnip_btn.setIcon(svg_icon("scan", "#141B54", 14))
        self.resnip_btn.setIconSize(QSize(14, 14))
        self.resnip_btn.clicked.connect(self.resnip_requested.emit)
        self.footer_layout.addWidget(self.resnip_btn)

        self.footer_layout.addStretch()

        self.pin_btn_footer = QPushButton("Ghim buổi học")
        self.pin_btn_footer.setIcon(svg_icon("pin", "#141B54", 14))
        self.pin_btn_footer.setIconSize(QSize(14, 14))
        self.pin_btn_footer.clicked.connect(self._on_pin)
        self.footer_layout.addWidget(self.pin_btn_footer)

        self.stamp_graph_btn = QPushButton("Dán đồ thị lên màn hình")
        self.stamp_graph_btn.setProperty("variant", "success")
        self.stamp_graph_btn.setIcon(svg_icon("stamp", "#FFFFFF", 14))
        self.stamp_graph_btn.setIconSize(QSize(14, 14))
        self.stamp_graph_btn.clicked.connect(self._on_stamp_graph)
        self.footer_layout.addWidget(self.stamp_graph_btn)

    def load_capture(self, capture: CaptureResult) -> None:
        """Hiển thị Popup ngay cạnh vùng công thức vừa chọn và gọi AI phân tích + vẽ đồ thị."""
        self._current_capture = capture
        self._place_near_rect(capture.rect)
        self.show()
        self.raise_()

        self.notes_view.set_loading("Đang đọc công thức và dựng đồ thị...")
        self._active_worker = self.graph_service.build_worker(capture.base64_jpeg)
        self._active_worker.finished_response.connect(self._on_done)
        self._active_worker.start()

    def _place_near_rect(self, target_rect) -> None:
        screen = QApplication.primaryScreen()
        if screen is None or target_rect is None:
            return
        geo = screen.availableGeometry()
        x = target_rect.right() + 14
        if x + self.width() > geo.right():
            x = max(geo.left() + 12, target_rect.left() - self.width() - 14)
        y = max(geo.top() + 16, min(target_rect.top(), geo.bottom() - self.height() - 16))
        self.move(x, y)

    def _on_done(self, response: AIResponse) -> None:
        if not response.ok:
            self.notes_view.set_error(response.error or "Không đọc được công thức.")
            return
        expr, x_min, x_max, md = parse_formula_response(response.text)
        if expr:
            self.expr_input.setText(expr)
            self.plot_widget.plot(expr, x_min, x_max)
        meta = f"{response.provider_used} ({response.elapsed_seconds}s)"
        self.notes_view.set_markdown(md, meta_info=meta)

    def _replot_from_input(self) -> None:
        expr = self.expr_input.text().strip()
        if expr:
            self.plot_widget.plot(expr, -5.0, 5.0)

    def _on_stamp_graph(self) -> None:
        pixmap = self.plot_widget.render_to_pixmap()
        target_rect = self._current_capture.rect if self._current_capture else None
        self.context.event_bus.canvas_stamp_pixmap.emit(pixmap, target_rect)
        self.context.event_bus.toast_requested.emit("success", "Đã dán đồ thị lên màn hình.")

    def _on_pin(self) -> None:
        if self._current_capture is None:
            return
        img_path = save_capture_to_file(self._current_capture, self.context.session_dir, prefix="math")
        title = f"Công thức: {self.expr_input.text().strip() or 'Phân tích toán học'}"
        item = SessionItem(
            title=title[:48],
            image_path=str(img_path),
            content_md=self.notes_view.get_markdown(),
            source="vision_qa",
        )
        self.context.event_bus.session_add_item.emit(item)
        self.context.event_bus.toast_requested.emit("success", "Đã ghim công thức vào buổi học.")
