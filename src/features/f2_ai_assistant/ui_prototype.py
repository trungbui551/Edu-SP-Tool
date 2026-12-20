"""Giao diện hoàn chỉnh cho Gói 2 — Hỏi AI theo vùng, Công thức & Đồ thị, Nhận diện chữ viết tay.

Tuân thủ Blue & White High-Contrast (SVG vector icons, ngôn ngữ trực diện, không emoji).
Mã đầu mục công việc: F2-01, F2-02, F2-03, F2-04, F2-05, F2-06.
"""

from __future__ import annotations

from datetime import datetime
import hashlib
from typing import Optional

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMimeData, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QWidget,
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


def place_window_near_rect(
    window: QWidget,
    target_rect: Optional[QRect],
    margin: int = 14,
    screen_padding: int = 12,
) -> None:
    """[F2-01] Căn vị trí popup sát cạnh vùng vừa khoanh, tránh che nội dung gốc và không tràn mép màn hình."""
    if target_rect is None or target_rect.isNull():
        return

    screen = QGuiApplication.screenAt(target_rect.center()) or QApplication.primaryScreen()
    if screen is None:
        return

    geo = screen.availableGeometry()
    w = max(window.width(), window.sizeHint().width())
    h = max(window.height(), window.sizeHint().height())

    min_x = geo.left() + screen_padding
    max_x = max(min_x, geo.right() - w - screen_padding)
    min_y = geo.top() + screen_padding
    max_y = max(min_y, geo.bottom() - h - screen_padding)

    def clamp_x(val: int) -> int:
        return max(min_x, min(val, max_x))

    def clamp_y(val: int) -> int:
        return max(min_y, min(val, max_y))

    # Ưu tiên đặt lần lượt: Phải -> Trái -> Dưới -> Trên vùng khoanh để không che nội dung gốc
    candidates = [
        # Phải
        (
            target_rect.right() + margin <= max_x,
            target_rect.right() + margin,
            clamp_y(target_rect.top()),
        ),
        # Trái
        (
            target_rect.left() - w - margin >= min_x,
            target_rect.left() - w - margin,
            clamp_y(target_rect.top()),
        ),
        # Dưới
        (
            target_rect.bottom() + margin <= max_y,
            clamp_x(target_rect.left()),
            target_rect.bottom() + margin,
        ),
        # Trên
        (
            target_rect.top() - h - margin >= min_y,
            clamp_x(target_rect.left()),
            target_rect.top() - h - margin,
        ),
    ]

    for fits, cx, cy in candidates:
        if fits:
            window.move(clamp_x(cx), clamp_y(cy))
            return

    # Phương án dự phòng khi vùng khoanh quá lớn: chọn phía còn khoảng trống rộng nhất và kẹp trong màn hình
    right_space = geo.right() - target_rect.right()
    left_space = target_rect.left() - geo.left()
    if right_space >= left_space:
        window.move(max_x, clamp_y(target_rect.top()))
    else:
        window.move(min_x, clamp_y(target_rect.top()))


def _hash_signature(*parts: object) -> str:
    joined = "\x1f".join(str(p) for p in parts)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()


def _asks_for_graph(text: str) -> bool:
    """Nhận ra câu hỏi tiếp kiểu "vẽ đồ thị", "vẽ giúp tôi đồ thị hàm này", "plot this"."""
    t = text.lower()
    return "đồ thị" in t or "do thi" in t or "plot" in t or "graph" in t


class VisionQAWindow(FloatingCardWindow):
    """Cửa sổ Hỏi AI từ vùng ảnh đã khoanh trên màn hình (hỗ trợ Follow-up Chat nhiều lượt)."""

    resnip_requested = Signal()
    # Gửi vùng đang khoanh sang cửa sổ Công thức và Đồ thị (cùng Gói 2)
    graph_requested = Signal(object)

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Hỏi AI theo vùng chọn",
            badge_text="Vision",
            width=480,
            height=580,
        )
        self.context = context
        self.qa_service = VisionQAService(context.ai_client)
        self._current_capture: Optional[CaptureResult] = None
        self._active_worker: Optional[AIWorkerThread] = None
        self._request_seq: int = 0
        self._last_prompt: str = ""
        self._last_pinned_signature: Optional[str] = None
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
        self.graph_btn = QPushButton("Vẽ đồ thị")
        self.graph_btn.setToolTip("Đọc công thức trong vùng đã khoanh và vẽ đồ thị y = f(x)")
        self.graph_btn.clicked.connect(self._on_graph_requested)

        quick_row.addWidget(self.analyze_btn)
        quick_row.addWidget(self.graph_btn)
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

    def _set_busy(self, busy: bool) -> None:
        """[F2-01] Khóa các nút gọi AI khi luồng nền đang chạy để chống bấm trùng."""
        for widget in (
            self.explain_btn,
            self.translate_btn,
            self.analyze_btn,
            self.graph_btn,
            self.send_btn,
            self.question_input,
            self.resnip_btn,
        ):
            widget.setEnabled(not busy)
        if busy:
            self.pin_session_btn.setEnabled(False)
        else:
            self._refresh_pin_button()

    def _current_result_signature(self) -> Optional[str]:
        if self._current_capture is None:
            return None
        md = self.result_view.get_markdown().strip()
        if not md:
            return None
        return _hash_signature(
            id(self._current_capture),
            self.qa_service.turn_count,
            md,
        )

    def _refresh_pin_button(self) -> None:
        sig = self._current_result_signature()
        already_pinned = sig is not None and sig == self._last_pinned_signature
        self.pin_session_btn.setEnabled(sig is not None and not already_pinned)
        self.pin_session_btn.setText("Đã ghim" if already_pinned else "Ghim vào buổi học")

    def load_capture(self, capture: CaptureResult, auto_explain: bool = True) -> None:
        self._request_seq += 1
        self._current_capture = capture
        self.qa_service.reset_history()
        self._last_prompt = ""
        self._last_pinned_signature = None
        self.result_view.set_markdown("", meta_info="Đã nhận vùng chọn mới")

        pixmap = pil_to_qpixmap(capture.pil_image)
        scaled = pixmap.scaled(
            420, 102, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.preview_label.setPixmap(scaled)
        place_window_near_rect(self, capture.rect)
        self.show()
        self.raise_()
        self._refresh_pin_button()

        if auto_explain:
            self._run_prompt(QUICK_PROMPTS["explain"], "Giải thích")

    def _on_send_custom(self) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            return
        text = self.question_input.text().strip()
        if not text:
            return
        self.question_input.clear()
        if _asks_for_graph(text):
            # Hỏi AI chỉ trả lời bằng chữ; yêu cầu vẽ đồ thị được chuyển sang cửa sổ Đồ thị
            self._on_graph_requested()
            return
        self._run_prompt(text, text)

    def _on_graph_requested(self) -> None:
        if self._current_capture is None:
            self.context.event_bus.toast_requested.emit("warning", "Hãy khoanh vùng có công thức trước khi vẽ đồ thị.")
            return
        self.graph_requested.emit(self._current_capture)

    def _run_prompt(self, prompt: str, display_label: str) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            return
        if self._current_capture is None:
            self.result_view.set_error("Chưa có ảnh vùng chọn. Hãy bấm 'Chọn vùng khác' trước.")
            return

        self._request_seq += 1
        seq = self._request_seq
        self._last_prompt = display_label
        self._set_busy(True)
        self.result_view.set_loading(f"Đang chạy: {display_label}...")

        worker = self.qa_service.build_worker(self._current_capture.base64_jpeg, prompt)
        self._active_worker = worker
        worker.finished_response.connect(
            lambda res, p=prompt, lbl=display_label, s=seq, w=worker: self._on_ai_done(p, lbl, res, s, w)
        )
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_ai_done(
        self,
        prompt: str,
        display_label: str,
        response: AIResponse,
        seq: int,
        worker: AIWorkerThread,
    ) -> None:
        if self._active_worker is worker:
            self._active_worker = None
        if seq != self._request_seq:
            return

        if response.ok:
            self.qa_service.record_turn(prompt, response, display_label=display_label)
            full_md = self.qa_service.render_history_markdown()
            meta = (
                f"Lượt {self.qa_service.turn_count}/{self.qa_service.max_turns}  |  "
                f"Trả lời trong {response.elapsed_seconds} giây"
            )
            self.result_view.set_markdown(full_md, meta_info=meta)
            # Cuộn xuống cuối để hiển thị ngay lượt trả lời mới nhất mà vẫn giữ nguyên lịch sử phía trên
            vbar = self.result_view.browser.verticalScrollBar()
            vbar.setValue(vbar.maximum())
        else:
            err_msg = response.error or "Không rõ nguyên nhân"
            if self.qa_service.turn_count > 0:
                preserved_md = self.qa_service.render_history_markdown(trailing_error=err_msg)
                self.result_view.set_markdown(preserved_md, meta_info="Không thể gọi AI cho lượt vừa gửi")
                vbar = self.result_view.browser.verticalScrollBar()
                vbar.setValue(vbar.maximum())
            else:
                self.result_view.set_error(err_msg)

        self._set_busy(False)

    def _on_pin_to_session(self) -> None:
        """[F2-04] Phát sự kiện lưu kết quả Q&A sang Feature 3 qua EventBus, chống ghim trùng."""
        if self._current_capture is None:
            self.context.event_bus.toast_requested.emit("warning", "Chưa có vùng ảnh để ghim.")
            return

        sig = self._current_result_signature()
        if sig is None:
            self.context.event_bus.toast_requested.emit("warning", "Chưa có nội dung phân tích để ghim.")
            return

        if sig == self._last_pinned_signature:
            self.context.event_bus.toast_requested.emit("warning", "Kết quả này đã được ghim vào buổi học.")
            return

        img_path = save_capture_to_file(
            self._current_capture,
            self.context.session_dir,
            prefix=f"qa_t{max(1, self.qa_service.turn_count)}",
        )
        item = SessionItem(
            title=f"{self._last_prompt[:44] or 'Slide chú thích'}",
            image_path=str(img_path),
            content_md=self.result_view.get_markdown(),
            source="vision_qa",
        )
        self._last_pinned_signature = sig
        self.context.event_bus.session_add_item.emit(item)
        self.context.event_bus.toast_requested.emit("success", "Đã ghim vào buổi học.")
        self._refresh_pin_button()

    def stop_worker(self) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            self._active_worker.wait(1500)


class HandwritingOCRWindow(FloatingCardWindow):
    """Cửa sổ Nhận diện chữ viết tay và dán văn bản sạch lên màn hình."""

    resnip_requested = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Nhận diện chữ viết tay",
            badge_text="OCR",
            width=450,
            height=460,
        )
        self.context = context
        self.ocr_service = HandwritingOCRService(context.ai_client)
        self._current_capture: Optional[CaptureResult] = None
        self._active_worker: Optional[AIWorkerThread] = None
        self._request_seq: int = 0
        self._build_ui()

    @property
    def selected_font_size(self) -> int:
        return int(self.font_size_spin.value())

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
        opt_row.setSpacing(8)
        opt_row.addWidget(QLabel("Cỡ chữ khi dán"))
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(10, 48)
        self.font_size_spin.setValue(16)
        self.font_size_spin.setSuffix(" pt")
        self.font_size_spin.valueChanged.connect(self._apply_font_size)
        opt_row.addWidget(self.font_size_spin)
        opt_row.addStretch()
        self.body_layout.addLayout(opt_row)

        self._apply_font_size(self.font_size_spin.value())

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

    def _apply_font_size(self, size: int) -> None:
        """[F2-05] Áp dụng cỡ chữ người dùng chọn trực tiếp lên khung soạn thảo OCR."""
        font = QFont(self.ocr_editor.font())
        font.setPointSize(max(10, min(48, int(size))))
        self.ocr_editor.setFont(font)

    def _set_busy(self, busy: bool) -> None:
        """[F2-01] Khóa nút thao tác khi luồng AI OCR đang chạy."""
        for widget in (self.resnip_btn, self.copy_btn, self.stamp_btn):
            widget.setEnabled(not busy)
        self.ocr_editor.setReadOnly(busy)

    def load_capture(self, capture: CaptureResult) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        self._request_seq += 1
        seq = self._request_seq
        self._current_capture = capture

        pixmap = pil_to_qpixmap(capture.pil_image)
        scaled = pixmap.scaled(
            390, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.preview_label.setPixmap(scaled)
        place_window_near_rect(self, capture.rect)
        self.show()
        self.raise_()

        self._set_busy(True)
        self.status_label.setText("Đang tiền xử lý ảnh và nhận diện chữ viết tay...")
        self.ocr_editor.setPlainText("")

        worker = self.ocr_service.build_ocr_worker(
            image_b64=capture.base64_jpeg,
            pil_image=capture.pil_image,
        )
        self._active_worker = worker
        worker.finished_response.connect(lambda res, s=seq, w=worker: self._on_ocr_done(res, s, w))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_ocr_done(self, response: AIResponse, seq: int, worker: AIWorkerThread) -> None:
        if self._active_worker is worker:
            self._active_worker = None
        if seq != self._request_seq:
            return

        if response.ok:
            self.status_label.setText(f"Đã nhận diện trong {response.elapsed_seconds} giây")
            self.ocr_editor.setPlainText(response.text)
        else:
            self.status_label.setText("Không thể nhận diện vùng ảnh này.")
            self.ocr_editor.setPlainText(response.error or "Lỗi không xác định")
        self._set_busy(False)

    def _on_copy(self) -> None:
        text = self.ocr_editor.toPlainText().strip()
        if text:
            QApplication.clipboard().setText(text)
            self.copy_btn.setText("Đã chép")
            QTimer.singleShot(1400, lambda: self.copy_btn.setText("Sao chép"))

    def _on_stamp(self) -> None:
        """[F2-05] Phát sự kiện dán văn bản sạch kèm khung kích thước theo cỡ chữ đã chọn."""
        text = self.ocr_editor.toPlainText().strip()
        if not text:
            self.context.event_bus.toast_requested.emit("warning", "Chưa có văn bản để dán lên màn hình.")
            return

        font_pt = self.selected_font_size
        line_count = max(1, text.count("\n") + 1)
        longest_line = max(len(line) for line in text.splitlines())
        est_width = max(160, int(longest_line * font_pt * 0.65) + 32)
        est_height = max(36, int(line_count * font_pt * 1.65) + 18)

        if self._current_capture is not None and not self._current_capture.rect.isNull():
            base = self._current_capture.rect
            target_rect = QRect(
                base.left(),
                base.top(),
                max(base.width(), est_width),
                max(base.height(), est_height),
            )
        else:
            target_rect = QRect(120, 120, est_width, est_height)

        self.context.event_bus.canvas_stamp_text.emit(text, target_rect)
        self.context.event_bus.toast_requested.emit(
            "success",
            f"Đã gửi văn bản dán lên màn hình (cỡ chữ {font_pt}pt).",
        )
        self.hide()

    def stop_worker(self) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            self._active_worker.wait(1500)


class FormulaGraphWindow(FloatingCardWindow):
    """Popup tức thời cho Công thức / Phương trình: Chú thích giải nhanh + Vẽ đồ thị trực tiếp."""

    resnip_requested = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Công thức và Đồ thị",
            badge_text="Math Graph",
            width=520,
            height=660,
        )
        self.context = context
        self.graph_service = FormulaGraphService(context.ai_client)
        self._current_capture: Optional[CaptureResult] = None
        self._active_worker: Optional[AIWorkerThread] = None
        self._request_seq: int = 0
        self._default_x_range: tuple[float, float] = (-5.0, 5.0)
        self._last_pinned_signature: Optional[str] = None
        self._build_ui()

    def _build_ui(self) -> None:
        # 1. Thanh nhập nhanh biểu thức y = f(x) hỗ trợ cú pháp tự nhiên
        expr_row = QHBoxLayout()
        expr_row.setSpacing(6)
        lbl = QLabel("y =")
        lbl.setObjectName("SectionLabel")
        self.expr_input = QLineEdit()
        self.expr_input.setPlaceholderText("VD: 2x^2 - 4x + 3, 2sin(x), (x-1)(x-3)")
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

        # 1b. [F2-06] Thanh nhập nhanh khoảng x_min, x_max và nút thu phóng nhanh
        range_row = QHBoxLayout()
        range_row.setSpacing(6)

        spin_style = (
            "QDoubleSpinBox { background-color: #F3F6FD; border: 1px solid #C2CCE8; "
            "border-radius: 10px; padding: 4px 26px 4px 8px; color: #0E133D; }"
            "QDoubleSpinBox:focus { background-color: #FFFFFF; border: 1.5px solid #3E4BF5; }"
        )

        xmin_lbl = QLabel("x từ")
        xmin_lbl.setObjectName("MutedLabel")
        self.xmin_spin = QDoubleSpinBox()
        self.xmin_spin.setRange(-1000.0, 999.0)
        self.xmin_spin.setDecimals(2)
        self.xmin_spin.setSingleStep(1.0)
        self.xmin_spin.setValue(-5.0)
        self.xmin_spin.setFixedWidth(84)
        self.xmin_spin.setStyleSheet(spin_style)
        self.xmin_spin.valueChanged.connect(self._on_range_changed)

        xmax_lbl = QLabel("đến")
        xmax_lbl.setObjectName("MutedLabel")
        self.xmax_spin = QDoubleSpinBox()
        self.xmax_spin.setRange(-999.0, 1000.0)
        self.xmax_spin.setDecimals(2)
        self.xmax_spin.setSingleStep(1.0)
        self.xmax_spin.setValue(5.0)
        self.xmax_spin.setFixedWidth(84)
        self.xmax_spin.setStyleSheet(spin_style)
        self.xmax_spin.valueChanged.connect(self._on_range_changed)

        self.zoom_in_btn = QPushButton("")
        self.zoom_in_btn.setIcon(svg_icon("plus", "#141B54", 14))
        self.zoom_in_btn.setIconSize(QSize(14, 14))
        self.zoom_in_btn.setFixedSize(32, 30)
        self.zoom_in_btn.setToolTip("Phóng to khoảng x")
        self.zoom_in_btn.clicked.connect(lambda: self._zoom_range(0.6))

        self.zoom_out_btn = QPushButton("")
        self.zoom_out_btn.setIcon(svg_icon("minus", "#141B54", 14))
        self.zoom_out_btn.setIconSize(QSize(14, 14))
        self.zoom_out_btn.setFixedSize(32, 30)
        self.zoom_out_btn.setToolTip("Thu nhỏ khoảng x")
        self.zoom_out_btn.clicked.connect(lambda: self._zoom_range(1.6))

        self.reset_range_btn = QPushButton("Đặt lại")
        self.reset_range_btn.setToolTip("Khôi phục khoảng x mặc định")
        self.reset_range_btn.clicked.connect(self._reset_range)

        range_row.addWidget(xmin_lbl)
        range_row.addWidget(self.xmin_spin)
        range_row.addWidget(xmax_lbl)
        range_row.addWidget(self.xmax_spin)
        range_row.addStretch()
        range_row.addWidget(self.zoom_in_btn)
        range_row.addWidget(self.zoom_out_btn)
        range_row.addWidget(self.reset_range_btn)

        # Sao chép ảnh đồ thị vào clipboard để dán vào Word/PowerPoint (tách riêng khỏi kéo thả lên màn hình)
        self.copy_graph_btn = QPushButton("Sao chép ảnh")
        self.copy_graph_btn.setIcon(svg_icon("copy", "#141B54", 14))
        self.copy_graph_btn.setIconSize(QSize(14, 14))
        self.copy_graph_btn.setToolTip("Sao chép ảnh đồ thị để dán vào Word, PowerPoint... (Ctrl+Shift+C)")
        self.copy_graph_btn.clicked.connect(self._on_copy_graph_image)
        range_row.addWidget(self.copy_graph_btn)
        self.copy_graph_shortcut = QShortcut(QKeySequence("Ctrl+Shift+C"), self)
        self.copy_graph_shortcut.activated.connect(self._on_copy_graph_image)
        self.body_layout.addLayout(range_row)

        # 2. Khung vẽ đồ thị hàm số tương tác
        self.plot_widget = MathPlotWidget()
        self.plot_widget.drag_dropped.connect(self._on_graph_dragged_out)
        self.body_layout.addWidget(self.plot_widget)

        # 3. Khung chú thích & phân tích công thức
        self.notes_view = MarkdownResultView("Khoanh vào phương trình trên đề Toán, bài báo hoặc chữ viết tay.")
        self.body_layout.addWidget(self.notes_view, stretch=1)

        # 4. Footer hành động
        self.resnip_btn = QPushButton("Chọn vùng khác")
        self.resnip_btn.setIcon(svg_icon("scan", "#141B54", 14))
        self.resnip_btn.setIconSize(QSize(14, 14))
        self.resnip_btn.clicked.connect(self.resnip_requested.emit)
        self.footer_layout.addWidget(self.resnip_btn)

        self.footer_layout.addStretch()

        self.pin_btn_footer = QPushButton("Ghim vào buổi học")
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

    def _set_busy(self, busy: bool) -> None:
        """[F2-01] Khóa các nút gọi AI & thao tác khi luồng phân tích đang chạy."""
        for widget in (
            self.expr_input,
            self.plot_btn,
            self.xmin_spin,
            self.xmax_spin,
            self.zoom_in_btn,
            self.zoom_out_btn,
            self.reset_range_btn,
            self.resnip_btn,
            self.stamp_graph_btn,
        ):
            widget.setEnabled(not busy)
        if busy:
            self.pin_btn_footer.setEnabled(False)
        else:
            self._refresh_pin_button()

    def _set_x_range_inputs(self, x_min: float, x_max: float) -> None:
        if x_min >= x_max:
            x_max = x_min + 1.0
        self.xmin_spin.blockSignals(True)
        self.xmax_spin.blockSignals(True)
        self.xmin_spin.setValue(max(-1000.0, min(999.0, float(x_min))))
        self.xmax_spin.setValue(max(-999.0, min(1000.0, float(x_max))))
        self.xmin_spin.blockSignals(False)
        self.xmax_spin.blockSignals(False)

    def _current_result_signature(self) -> Optional[str]:
        expr = self.expr_input.text().strip()
        md = self.notes_view.get_markdown().strip()
        if not expr and not md:
            return None
        return _hash_signature(
            id(self._current_capture),
            expr,
            round(self.xmin_spin.value(), 3),
            round(self.xmax_spin.value(), 3),
            md,
        )

    def _refresh_pin_button(self) -> None:
        sig = self._current_result_signature()
        already_pinned = sig is not None and sig == self._last_pinned_signature
        self.pin_btn_footer.setEnabled(sig is not None and not already_pinned)
        self.pin_btn_footer.setText("Đã ghim" if already_pinned else "Ghim vào buổi học")

    def load_capture(self, capture: CaptureResult) -> None:
        """Hiển thị Popup ngay sát cạnh vùng công thức vừa chọn và gọi AI phân tích + vẽ đồ thị."""
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        self._request_seq += 1
        seq = self._request_seq
        self._current_capture = capture
        self._last_pinned_signature = None
        place_window_near_rect(self, capture.rect)
        self.show()
        self.raise_()

        self._set_busy(True)
        self.notes_view.set_loading("Đang đọc công thức và dựng đồ thị...")
        worker = self.graph_service.build_worker(capture.base64_jpeg)
        self._active_worker = worker
        worker.finished_response.connect(lambda res, s=seq, w=worker: self._on_done(res, s, w))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_done(self, response: AIResponse, seq: int, worker: AIWorkerThread) -> None:
        if self._active_worker is worker:
            self._active_worker = None
        if seq != self._request_seq:
            return

        if not response.ok:
            self.notes_view.set_error(response.error or "Không đọc được công thức.")
            self._set_busy(False)
            return

        expr, x_min, x_max, md = parse_formula_response(response.text)
        self._default_x_range = (x_min, x_max)
        self._set_x_range_inputs(x_min, x_max)
        if expr:
            self.expr_input.setText(expr)
            self.plot_widget.plot(expr, x_min, x_max)
        meta = f"Trả lời trong {response.elapsed_seconds} giây"
        self.notes_view.set_markdown(md, meta_info=meta)
        self._set_busy(False)

    def _on_range_changed(self) -> None:
        x_min = self.xmin_spin.value()
        x_max = self.xmax_spin.value()
        if x_min >= x_max:
            self._set_x_range_inputs(x_min, x_min + 0.5)
            x_max = self.xmax_spin.value()
        expr = self.expr_input.text().strip()
        if expr:
            self.plot_widget.plot(expr, x_min, x_max)
        self._refresh_pin_button()

    def _zoom_range(self, factor: float) -> None:
        x_min = self.xmin_spin.value()
        x_max = self.xmax_spin.value()
        center = 0.5 * (x_min + x_max)
        half = max(0.25, min(500.0, 0.5 * (x_max - x_min) * factor))
        self._set_x_range_inputs(center - half, center + half)
        self._replot_from_input()

    def _reset_range(self) -> None:
        self._set_x_range_inputs(*self._default_x_range)
        self._replot_from_input()

    def _replot_from_input(self) -> None:
        expr = self.expr_input.text().strip()
        if not expr:
            return
        x_min = self.xmin_spin.value()
        x_max = self.xmax_spin.value()
        if x_min >= x_max:
            x_max = x_min + 1.0
            self._set_x_range_inputs(x_min, x_max)
        self.plot_widget.plot(expr, x_min, x_max)
        self._refresh_pin_button()

    def _on_stamp_graph(self) -> None:
        """[F2-06] Xuất ảnh đồ thị HiDPI sắc nét và phát canvas_stamp_pixmap qua EventBus."""
        if not self.plot_widget.expression and self.expr_input.text().strip():
            self._replot_from_input()
        if not self.plot_widget.expression:
            self.context.event_bus.toast_requested.emit("warning", "Hãy nhập hoặc khoanh một công thức trước khi dán đồ thị.")
            return
        if not self.plot_widget.can_plot():
            self.context.event_bus.toast_requested.emit(
                "warning", "Công thức chưa vẽ được đồ thị. Hãy sửa công thức hoặc khoảng x trước khi dán."
            )
            return

        # Ảnh "xóa phông": nền trong suốt nhưng giữ lưới, trục và nhãn tọa độ
        pixmap = self.plot_widget.render_to_pixmap(scale=2.0, transparent=True)
        target_rect = self._current_capture.rect if self._current_capture else None
        self.context.event_bus.canvas_stamp_pixmap.emit(pixmap, target_rect)
        self.context.event_bus.toast_requested.emit("success", "Đã dán đồ thị lên màn hình.")

    def _on_copy_graph_image(self) -> None:
        """Chép đồ thị vào clipboard: ảnh nền trắng (dán vào Word luôn rõ) kèm bản PNG nền trong suốt."""
        if not self.plot_widget.expression and self.expr_input.text().strip():
            self._replot_from_input()
        if not self.plot_widget.can_plot():
            self.context.event_bus.toast_requested.emit("warning", "Chưa có đồ thị hợp lệ để sao chép.")
            return
        transparent = self.plot_widget.render_to_pixmap(scale=2.0, transparent=True)
        white = QImage(transparent.size(), QImage.Format.Format_RGB32)
        white.fill(QColor("#FFFFFF"))
        painter = QPainter(white)
        painter.drawPixmap(0, 0, transparent)
        painter.end()

        png = QByteArray()
        buffer = QBuffer(png)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        transparent.toImage().save(buffer, "PNG")
        buffer.close()

        mime = QMimeData()
        mime.setImageData(white)          # định dạng ảnh chuẩn: Word, Paint, Zalo... đều nhận
        mime.setData("PNG", png)          # Office ưu tiên định dạng này, giữ được nền trong suốt
        mime.setData("image/png", png)
        QApplication.clipboard().setMimeData(mime)
        self.context.event_bus.toast_requested.emit("success", "Đã sao chép ảnh đồ thị. Mở Word và bấm Ctrl+V để dán.")

    def _on_graph_dragged_out(self, pixmap: QPixmap, top_left: QPoint) -> None:
        """Giảng viên kéo đồ thị ra ngoài cửa sổ và thả: dán đúng tại chỗ thả."""
        if not isinstance(pixmap, QPixmap) or pixmap.isNull():
            return
        target = QRect(top_left, pixmap.deviceIndependentSize().toSize())
        self.context.event_bus.canvas_stamp_pixmap.emit(pixmap, target)

    def _on_pin(self) -> None:
        """[F2-04] Ghim kết quả phân tích công thức kèm ảnh PNG đã lưu, chống ghim trùng."""
        sig = self._current_result_signature()
        if sig is None:
            self.context.event_bus.toast_requested.emit("warning", "Chưa có công thức hoặc kết quả để ghim.")
            return

        if sig == self._last_pinned_signature:
            self.context.event_bus.toast_requested.emit("warning", "Công thức này đã được ghim vào buổi học.")
            return

        typed_expr = self.expr_input.text().strip()
        if typed_expr and not self.plot_widget.can_plot(typed_expr):
            self.context.event_bus.toast_requested.emit(
                "warning", "Công thức chưa vẽ được đồ thị. Hãy sửa công thức trước khi ghim."
            )
            return

        if self._current_capture is not None:
            img_path = save_capture_to_file(self._current_capture, self.context.session_dir, prefix="math")
        else:
            self.context.session_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%H%M%S")
            img_path = self.context.session_dir / f"math_graph_{stamp}.png"
            self.plot_widget.render_to_pixmap(scale=2.0).save(str(img_path), "PNG")

        expr_text = self.expr_input.text().strip()
        title = f"Công thức: {expr_text or 'Phân tích toán học'}"
        md_content = self.notes_view.get_markdown().strip()
        if not md_content and expr_text:
            md_content = (
                f"### Đồ thị hàm số `y = {expr_text}`\n\n"
                f"- Khoảng khảo sát: `[{self.xmin_spin.value():g}, {self.xmax_spin.value():g}]`"
            )

        item = SessionItem(
            title=title[:48],
            image_path=str(img_path),
            content_md=md_content,
            source="vision_qa",
        )
        self._last_pinned_signature = sig
        self.context.event_bus.session_add_item.emit(item)
        self.context.event_bus.toast_requested.emit("success", "Đã ghim công thức vào buổi học.")
        self._refresh_pin_button()

    def stop_worker(self) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            self._active_worker.wait(1500)
