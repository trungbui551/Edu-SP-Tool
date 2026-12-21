"""Prototype Giao diện chuẩn cho Gói 3 — Phiên giảng, Tổng kết AI & Cài đặt.

Áp dụng triết lý Drafting Slate (SVG vector icons, ngôn ngữ trực diện, không emoji).
Thành viên 3 triển khai logic chi tiết theo các mã việc F3-01..F3-06.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional
from uuid import uuid4

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.features.f3_session_summary.session_store import SessionStore
from src.features.f3_session_summary.settings_manager import SettingsManager
from src.features.f3_session_summary.summary_exporter import SummaryExporter
from src.shared.ai_client import AIResponse, AIWorkerThread
from src.shared.capture import save_capture_to_file
from src.shared.contracts import AppContext, CaptureResult, SessionItem
from src.shared.ui_kit import FloatingCardWindow, MarkdownResultView, svg_icon


class SessionSummaryWindow(FloatingCardWindow):
    """Cửa sổ Quản lý Phiên giảng, Tổng kết AI và Xuất tài liệu Markdown/PDF."""

    quick_snapshot_requested = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Phiên giảng và Tổng kết",
            badge_text="0 dấu mốc",
            width=540,
            height=610,
        )
        self.context = context
        self.store = SessionStore(context.session_dir / "session.json")
        self.exporter = SummaryExporter(context.ai_client)
        self._active_worker: Optional[AIWorkerThread] = None
        self._build_ui()
        self._refresh_list()
        if self.store.load_error:
            if self.store.recovered_backup is not None:
                message = (
                    "Dữ liệu phiên giảng trước bị hỏng nên đã mở phiên mới. "
                    f"Bản cũ được giữ tại {self.store.recovered_backup.name}."
                )
            else:
                message = "Dữ liệu phiên giảng trước bị hỏng nên đã mở phiên mới."
            # Đợi App Shell hiện xong thông báo khởi động rồi mới báo, tránh bị ghi đè
            QTimer.singleShot(0, lambda msg=message: self.context.event_bus.toast_requested.emit("warning", msg))

    def _build_ui(self) -> None:
        top_row = QHBoxLayout()
        lbl = QLabel("Khung hình đã lưu trong buổi học")
        lbl.setObjectName("SectionLabel")
        top_row.addWidget(lbl)
        top_row.addStretch()

        self.snap_btn = QPushButton("Chụp dấu mốc")
        self.snap_btn.setProperty("variant", "primary")
        self.snap_btn.setIcon(svg_icon("camera", "#FFFFFF", 14))
        self.snap_btn.setIconSize(QSize(14, 14))
        self.snap_btn.clicked.connect(self.quick_snapshot_requested.emit)
        top_row.addWidget(self.snap_btn)

        self.clear_session_btn = QPushButton("Xóa toàn bộ phiên")
        self.clear_session_btn.setProperty("variant", "danger")
        self.clear_session_btn.setIcon(svg_icon("trash", "#B91C3C", 14))
        self.clear_session_btn.setIconSize(QSize(14, 14))
        self.clear_session_btn.clicked.connect(self._on_clear_session)
        top_row.addWidget(self.clear_session_btn)
        self.body_layout.addLayout(top_row)

        self.items_list = QListWidget()
        self.items_list.setFixedHeight(140)
        self.items_list.setIconSize(QSize(56, 44))
        self.items_list.currentRowChanged.connect(self._on_select_item)
        self.body_layout.addWidget(self.items_list)

        note_row = QHBoxLayout()
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Thêm ghi chú cho khung hình đang chọn...")
        self.note_input.textEdited.connect(self._on_note_edited)

        self.delete_btn = QPushButton("Xóa")
        self.delete_btn.setProperty("variant", "danger")
        self.delete_btn.setIcon(svg_icon("trash", "#B91C3C", 14))
        self.delete_btn.setIconSize(QSize(14, 14))
        self.delete_btn.clicked.connect(self._on_delete_selected)

        note_row.addWidget(self.note_input, stretch=1)
        note_row.addWidget(self.delete_btn)
        self.body_layout.addLayout(note_row)

        self.summarize_btn = QPushButton("Tạo bản tổng kết bài giảng")
        self.summarize_btn.setProperty("variant", "primary")
        self.summarize_btn.setIcon(svg_icon("book", "#FFFFFF", 14))
        self.summarize_btn.setIconSize(QSize(14, 14))
        self.summarize_btn.clicked.connect(self._on_summarize)
        self.body_layout.addWidget(self.summarize_btn)

        self.summary_view = MarkdownResultView("Lưu một vài dấu mốc slide rồi bấm 'Tạo bản tổng kết bài giảng'.")
        self.body_layout.addWidget(self.summary_view, stretch=1)

        self.export_md_btn = QPushButton("Xuất Markdown")
        self.export_md_btn.setIcon(svg_icon("download", "#141B54", 14))
        self.export_md_btn.setIconSize(QSize(14, 14))
        self.export_md_btn.clicked.connect(self._on_export_md)
        self.footer_layout.addWidget(self.export_md_btn)

        self.footer_layout.addStretch()

        self.export_pdf_btn = QPushButton("Xuất PDF")
        self.export_pdf_btn.setProperty("variant", "success")
        self.export_pdf_btn.setIcon(svg_icon("file", "#FFFFFF", 14))
        self.export_pdf_btn.setIconSize(QSize(14, 14))
        self.export_pdf_btn.clicked.connect(self._on_export_pdf)
        self.footer_layout.addWidget(self.export_pdf_btn)

    def add_session_item(self, item: SessionItem) -> None:
        try:
            added = self.store.add_item(item)
        except (OSError, ValueError) as exc:
            self.context.event_bus.toast_requested.emit("error", f"Không thể lưu dấu mốc: {exc}")
            return
        if added:
            self._refresh_list(selected_item_id=item.item_id)

    def add_capture_snapshot(self, capture: CaptureResult) -> None:
        item_id = uuid4().hex[:8]
        try:
            img_path = save_capture_to_file(capture, self.context.session_dir, prefix=f"snap_{item_id}")
        except OSError as exc:
            self.context.event_bus.toast_requested.emit("error", f"Không thể lưu ảnh chụp: {exc}")
            return
        item = SessionItem(
            title=f"Khung hình số {len(self.store.items) + 1}",
            image_path=str(img_path),
            source="manual",
            item_id=item_id,
        )
        self.add_session_item(item)
        self.show()
        self.raise_()

    def _refresh_list(self, selected_item_id: Optional[str] = None) -> None:
        if selected_item_id is None:
            selected_item_id = self._selected_item_id()
        self.items_list.clear()
        selected_row = -1
        for row, item in enumerate(self.store.items):
            tag = "[AI]" if item.source == "vision_qa" else "[Slide]"
            lw_item = QListWidgetItem(f"{tag} {item.created_at}  {item.title}")
            lw_item.setData(Qt.ItemDataRole.UserRole, item.item_id)
            image_path = Path(item.image_path) if item.image_path else None
            if image_path is not None and image_path.is_file():
                thumbnail = QPixmap(str(image_path))
                if not thumbnail.isNull():
                    thumbnail = thumbnail.scaled(
                        QSize(56, 44),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    lw_item.setIcon(QIcon(thumbnail))
            self.items_list.addItem(lw_item)
            if item.item_id == selected_item_id:
                selected_row = row
        if selected_row < 0 and self.store.items:
            selected_row = 0
        self.items_list.setCurrentRow(selected_row)
        if selected_row < 0:
            self.note_input.clear()
        self.set_badge(f"{len(self.store.items)} dấu mốc")

    def _selected_item_id(self) -> Optional[str]:
        current = self.items_list.currentItem()
        if current is None:
            return None
        return current.data(Qt.ItemDataRole.UserRole)

    def _on_select_item(self, _row: int) -> None:
        item_id = self._selected_item_id()
        item = self.store.get_item(item_id) if item_id else None
        self.note_input.setText(item.notes if item else "")

    def _on_note_edited(self, text: str) -> None:
        item_id = self._selected_item_id()
        if item_id:
            try:
                self.store.update_notes(item_id, text)
            except OSError as exc:
                self.context.event_bus.toast_requested.emit("error", f"Không thể lưu ghi chú: {exc}")

    def _on_delete_selected(self) -> None:
        item_id = self._selected_item_id()
        if item_id:
            try:
                self.store.remove_item(item_id)
            except OSError as exc:
                self.context.event_bus.toast_requested.emit("error", f"Không thể xóa dấu mốc: {exc}")
                return
            self._refresh_list()
            self.note_input.clear()

    def _on_clear_session(self) -> None:
        if not self.store.items:
            return
        answer = QMessageBox.question(
            self,
            "Xóa toàn bộ phiên",
            "Bạn có chắc muốn xóa tất cả dấu mốc và ghi chú của phiên này không?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.clear()
        except OSError as exc:
            self.context.event_bus.toast_requested.emit("error", f"Không thể xóa phiên: {exc}")
            return
        self._refresh_list()

    def _on_summarize(self) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            return
        if not self.store.items:
            QMessageBox.information(
                self,
                "Chưa có dấu mốc",
                "Hãy lưu ít nhất một dấu mốc trước khi tạo bản tổng kết.",
            )
            return

        payload = self.store.to_summary_payload()
        self.summary_view.set_loading("Đang tổng hợp nội dung bài giảng...")
        worker = self.exporter.build_summary_worker(payload)
        self._active_worker = worker
        self.summarize_btn.setEnabled(False)
        worker.finished_response.connect(self._on_summary_done)
        worker.finished.connect(lambda active_worker=worker: self._on_summary_worker_finished(active_worker))
        worker.start()

    def _on_summary_done(self, response: AIResponse) -> None:
        if response.ok:
            meta = f"Tạo trong {response.elapsed_seconds} giây"
            self.summary_view.set_markdown(response.text, meta_info=meta)
        else:
            self.summary_view.set_error(response.error or "Không rõ nguyên nhân")

    def _on_summary_worker_finished(self, worker: AIWorkerThread) -> None:
        if self._active_worker is worker:
            self._active_worker = None
            self.summarize_btn.setEnabled(True)

    def _on_export_md(self) -> None:
        md_text = self.summary_view.get_markdown()
        if not md_text:
            self.context.event_bus.toast_requested.emit("warning", "Hãy tạo bản tổng kết trước khi xuất.")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Lưu bản tổng kết Markdown", "tong_ket_bai_giang.md", "Markdown (*.md)")
        if file_path:
            try:
                self.exporter.export_markdown(md_text, self.store.items, Path(file_path))
            except (OSError, RuntimeError) as exc:
                self.context.event_bus.toast_requested.emit("error", f"Không thể xuất Markdown: {exc}")
                return
            self.context.event_bus.toast_requested.emit("success", f"Đã lưu {Path(file_path).name}")

    def _on_export_pdf(self) -> None:
        md_text = self.summary_view.get_markdown()
        if not md_text:
            self.context.event_bus.toast_requested.emit("warning", "Hãy tạo bản tổng kết trước khi xuất.")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Lưu bản tổng kết PDF", "tong_ket_bai_giang.pdf", "PDF (*.pdf)")
        if file_path:
            try:
                self.exporter.export_pdf(md_text, self.store.items, Path(file_path))
            except (OSError, RuntimeError) as exc:
                self.context.event_bus.toast_requested.emit("error", f"Không thể xuất PDF: {exc}")
                return
            self.context.event_bus.toast_requested.emit("success", f"Đã lưu {Path(file_path).name}")


class SettingsWindow(FloatingCardWindow):
    """Cửa sổ Cài đặt API (Groq, GitHub Models, OpenRouter) và chế độ dự phòng."""

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Cài đặt AI và Dự phòng",
            badge_text="API",
            width=600,
            height=720,
        )
        self.context = context
        self.manager = SettingsManager(context.ai_client)
        self._provider_inputs: dict[str, tuple[QLineEdit, QLineEdit, QPushButton, QPushButton, QLabel]] = {}
        self._test_workers: dict[str, AIWorkerThread] = {}
        self._build_ui()
        self._load_values()

    def _build_ui(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        settings_widget = QWidget()
        settings_layout = QVBoxLayout(settings_widget)
        settings_layout.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(settings_widget)
        self.body_layout.addWidget(scroll, stretch=1)

        row = QHBoxLayout()
        row.addWidget(QLabel("Nguồn AI ưu tiên"))
        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Groq", "groq")
        self.provider_combo.addItem("GitHub Models", "github_models")
        self.provider_combo.addItem("OpenRouter", "openrouter")
        row.addWidget(self.provider_combo, stretch=1)
        settings_layout.addLayout(row)

        # Link lấy khóa API đặt ngay dưới mỗi ô để người dùng không phải tự đi tìm
        key_links = {
            "groq": (
                "https://console.groq.com/keys",
                "Lấy khóa miễn phí tại console.groq.com/keys",
                "Đăng nhập, bấm Create API Key rồi dán khóa vào ô trên.",
            ),
            "github_models": (
                "https://github.com/settings/personal-access-tokens/new",
                "Tạo token tại github.com/settings/personal-access-tokens",
                "Ở mục Permissions, cấp quyền Models: Read-only.",
            ),
            "openrouter": (
                "https://openrouter.ai/settings/keys",
                "Lấy khóa miễn phí tại openrouter.ai/settings/keys",
                "Đăng nhập, bấm Create Key rồi dán khóa vào ô trên.",
            ),
        }

        for key, title in (
            ("groq", "Groq API Key"),
            ("github_models", "GitHub Token (PAT)"),
            ("openrouter", "OpenRouter API Key"),
        ):
            lbl = QLabel(title)
            lbl.setObjectName("SectionLabel")
            settings_layout.addWidget(lbl)

            p_row = QHBoxLayout()
            key_edit = QLineEdit()
            key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            key_edit.setPlaceholderText("Nhập khóa API...")

            reveal_btn = QPushButton("Hiện")
            reveal_btn.setProperty("variant", "secondary")
            reveal_btn.setFixedWidth(64)
            reveal_btn.clicked.connect(
                lambda _checked=False, edit=key_edit, button=reveal_btn: self._toggle_key_visibility(edit, button)
            )
            key_row = QHBoxLayout()
            key_row.addWidget(key_edit, stretch=1)
            key_row.addWidget(reveal_btn)
            settings_layout.addLayout(key_row)

            url, link_text, how_to = key_links[key]
            link_lbl = QLabel(
                f'<a href="{url}" style="color:#3E4BF5; text-decoration:none; font-weight:600;">'
                f"{link_text}</a>"
                f'<span style="color:#5D6794;"> — {how_to}</span>'
            )
            link_lbl.setObjectName("KeyLinkLabel")
            link_lbl.setTextFormat(Qt.TextFormat.RichText)
            link_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            link_lbl.setOpenExternalLinks(True)
            link_lbl.setWordWrap(True)
            link_lbl.setToolTip(f"Mở {url} trong trình duyệt")
            link_lbl.setStyleSheet("QLabel#KeyLinkLabel { font-size: 12px; padding: 0 2px 2px 4px; }")
            settings_layout.addWidget(link_lbl)

            model_edit = QLineEdit()
            model_edit.setPlaceholderText("Tên model")
            model_edit.setFixedWidth(300)

            p_row.addWidget(model_edit)
            test_btn = QPushButton("Kiểm tra kết nối")
            test_btn.setProperty("variant", "secondary")
            test_btn.clicked.connect(
                lambda _checked=False, provider=key, edit=key_edit, model=model_edit, button=test_btn:
                self._on_test_connection(provider, edit, model, button)
            )
            p_row.addWidget(test_btn)
            settings_layout.addLayout(p_row)

            status = QLabel("")
            status.setObjectName("MutedLabel")
            status.setWordWrap(True)
            settings_layout.addWidget(status)
            self._provider_inputs[key] = (key_edit, model_edit, reveal_btn, test_btn, status)

        self.mock_checkbox = QCheckBox("Dùng chế độ Demo ngoại tuyến (không cần mạng hay khóa API)")
        settings_layout.addWidget(self.mock_checkbox)

        hint = QLabel("Khi tắt chế độ ngoại tuyến, ứng dụng tự chuyển dự phòng lần lượt qua Groq, GitHub Models và OpenRouter.")
        hint.setObjectName("MutedLabel")
        hint.setWordWrap(True)
        settings_layout.addWidget(hint)

        shortcuts_box = QGroupBox("Phím tắt toàn cục")
        shortcuts_layout = QFormLayout(shortcuts_box)
        for shortcut, action in (
            ("Ctrl+Shift+D", "Vẽ chú thích"),
            ("Ctrl+Shift+A", "Hỏi đáp AI"),
            ("Ctrl+Shift+G", "Công thức và đồ thị"),
            ("Ctrl+Shift+O", "Nhận dạng chữ"),
            ("Ctrl+Shift+S", "Phiên giảng và tổng kết"),
        ):
            shortcuts_layout.addRow(QLabel(shortcut), QLabel(action))
        settings_layout.addWidget(shortcuts_box)
        settings_layout.addStretch()

        self.footer_layout.addStretch()
        self.save_btn = QPushButton("Lưu cài đặt")
        self.save_btn.setProperty("variant", "primary")
        self.save_btn.setIcon(svg_icon("check", "#FFFFFF", 14))
        self.save_btn.setIconSize(QSize(14, 14))
        self.save_btn.clicked.connect(self._on_save)
        self.footer_layout.addWidget(self.save_btn)

    def _load_values(self) -> None:
        cfg = self.manager.load()
        idx = self.provider_combo.findData(cfg.get("default_provider", "groq"))
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        self.mock_checkbox.setChecked(bool(cfg.get("mock_mode", True)))

        providers = cfg.get("providers", {})
        for key, (key_edit, model_edit, _reveal_btn, _test_btn, _status) in self._provider_inputs.items():
            pdata = providers.get(key, {})
            key_edit.setText(pdata.get("api_key", ""))
            model_edit.setText(pdata.get("model", ""))
            model_edit.setCursorPosition(0)

    @staticmethod
    def _toggle_key_visibility(key_edit: QLineEdit, button: QPushButton) -> None:
        visible = key_edit.echoMode() == QLineEdit.EchoMode.Password
        key_edit.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        button.setText("Ẩn" if visible else "Hiện")

    def _on_test_connection(
        self,
        provider: str,
        key_edit: QLineEdit,
        model_edit: QLineEdit,
        test_btn: QPushButton,
    ) -> None:
        existing_worker = self._test_workers.get(provider)
        if existing_worker is not None and existing_worker.isRunning():
            return

        _key, _model, _reveal, _test, status = self._provider_inputs[provider]
        status.setText("Đang kiểm tra kết nối...")
        test_btn.setEnabled(False)
        worker = AIWorkerThread(
            self.manager.test_connection,
            provider,
            key_edit.text(),
            model_edit.text(),
            self.mock_checkbox.isChecked(),
        )
        self._test_workers[provider] = worker
        worker.finished_response.connect(
            lambda response, provider_key=provider: self._on_test_connection_done(provider_key, response)
        )
        worker.finished.connect(
            lambda provider_key=provider, active_worker=worker:
            self._on_test_worker_finished(provider_key, active_worker)
        )
        worker.start()

    def _on_test_connection_done(self, provider: str, response: AIResponse) -> None:
        _key, _model, _reveal, _test, status = self._provider_inputs[provider]
        if response.ok:
            status.setText(f"Kết nối thành công: {response.provider_used} ({response.elapsed_seconds}s).")
            status.setStyleSheet("color: #147A58;")
        else:
            status.setText(response.error or "Không thể kết nối.")
            status.setStyleSheet("color: #B91C3C;")

    def _on_test_worker_finished(self, provider: str, worker: AIWorkerThread) -> None:
        if self._test_workers.get(provider) is worker:
            del self._test_workers[provider]
            self._provider_inputs[provider][3].setEnabled(True)

    def _on_save(self) -> None:
        provider_updates = {}
        for key, (key_edit, model_edit, _reveal_btn, _test_btn, _status) in self._provider_inputs.items():
            provider_updates[key] = {
                "api_key": key_edit.text().strip(),
                "model": model_edit.text().strip(),
            }
        try:
            self.manager.save(
                default_provider=self.provider_combo.currentData(),
                mock_mode=self.mock_checkbox.isChecked(),
                provider_updates=provider_updates,
            )
        except OSError as exc:
            self.context.event_bus.toast_requested.emit("error", f"Không thể lưu cài đặt AI: {exc}")
            return
        self.context.event_bus.toast_requested.emit("success", "Đã lưu cài đặt AI.")
        self.hide()
