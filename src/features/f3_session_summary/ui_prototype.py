"""Prototype Giao diện chuẩn cho Gói 3 — Phiên giảng, Tổng kết AI & Cài đặt.

Áp dụng triết lý Drafting Slate (SVG vector icons, ngôn ngữ trực diện, không emoji).
Thành viên 3 triển khai logic chi tiết theo các mã việc F3-01..F3-06.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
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
        self.store = SessionStore()
        self.exporter = SummaryExporter(context.ai_client)
        self._active_worker: Optional[AIWorkerThread] = None
        self._build_ui()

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
        self.body_layout.addLayout(top_row)

        self.items_list = QListWidget()
        self.items_list.setFixedHeight(140)
        self.items_list.currentRowChanged.connect(self._on_select_item)
        self.body_layout.addWidget(self.items_list)

        note_row = QHBoxLayout()
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Thêm ghi chú cho khung hình đang chọn...")
        self.note_input.textEdited.connect(self._on_note_edited)

        self.delete_btn = QPushButton("Xóa")
        self.delete_btn.setProperty("variant", "danger")
        self.delete_btn.setIcon(svg_icon("trash", "#F2A29B", 14))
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
        self.export_md_btn.setIcon(svg_icon("download", "#DCE2E8", 14))
        self.export_md_btn.setIconSize(QSize(14, 14))
        self.export_md_btn.clicked.connect(self._on_export_md)
        self.footer_layout.addWidget(self.export_md_btn)

        self.footer_layout.addStretch()

        self.export_pdf_btn = QPushButton("Xuất PDF")
        self.export_pdf_btn.setProperty("variant", "success")
        self.export_pdf_btn.setIcon(svg_icon("file", "#F0FFF4", 14))
        self.export_pdf_btn.setIconSize(QSize(14, 14))
        self.export_pdf_btn.clicked.connect(self._on_export_pdf)
        self.footer_layout.addWidget(self.export_pdf_btn)

    def add_session_item(self, item: SessionItem) -> None:
        self.store.add_item(item)
        self._refresh_list()

    def add_capture_snapshot(self, capture: CaptureResult) -> None:
        img_path = save_capture_to_file(capture, self.context.session_dir, prefix="snap")
        item = SessionItem(
            title=f"Khung hình số {len(self.store.items) + 1}",
            image_path=str(img_path),
            source="manual",
        )
        self.add_session_item(item)
        self.show()
        self.raise_()

    def _refresh_list(self) -> None:
        self.items_list.clear()
        for it in self.store.items:
            tag = "[AI]" if it.source == "vision_qa" else "[Slide]"
            lw_item = QListWidgetItem(f"{tag} {it.created_at}  {it.title}")
            lw_item.setData(Qt.ItemDataRole.UserRole, it.item_id)
            self.items_list.addItem(lw_item)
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
            self.store.update_notes(item_id, text)

    def _on_delete_selected(self) -> None:
        item_id = self._selected_item_id()
        if item_id:
            self.store.remove_item(item_id)
            self._refresh_list()
            self.note_input.clear()

    def _on_summarize(self) -> None:
        payload = self.store.to_summary_payload()
        self.summary_view.set_loading("Đang tổng hợp nội dung bài giảng...")
        self._active_worker = self.exporter.build_summary_worker(payload)
        self._active_worker.finished_response.connect(self._on_summary_done)
        self._active_worker.start()

    def _on_summary_done(self, response: AIResponse) -> None:
        if response.ok:
            meta = f"{response.provider_used} ({response.elapsed_seconds}s)"
            self.summary_view.set_markdown(response.text, meta_info=meta)
        else:
            self.summary_view.set_error(response.error or "Không rõ nguyên nhân")

    def _on_export_md(self) -> None:
        md_text = self.summary_view.get_markdown()
        if not md_text:
            self.context.event_bus.toast_requested.emit("warning", "Hãy tạo bản tổng kết trước khi xuất.")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Lưu bản tổng kết Markdown", "tong_ket_bai_giang.md", "Markdown (*.md)")
        if file_path:
            self.exporter.export_markdown(md_text, self.store.items, Path(file_path))
            self.context.event_bus.toast_requested.emit("success", f"Đã lưu {Path(file_path).name}")

    def _on_export_pdf(self) -> None:
        md_text = self.summary_view.get_markdown()
        if not md_text:
            self.context.event_bus.toast_requested.emit("warning", "Hãy tạo bản tổng kết trước khi xuất.")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Lưu bản tổng kết PDF", "tong_ket_bai_giang.pdf", "PDF (*.pdf)")
        if file_path:
            self.exporter.export_pdf(md_text, self.store.items, Path(file_path))
            self.context.event_bus.toast_requested.emit("success", f"Đã lưu {Path(file_path).name}")


class SettingsWindow(FloatingCardWindow):
    """Cửa sổ Cài đặt API (Groq, GitHub Models, OpenRouter) và chế độ dự phòng."""

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="Cài đặt AI và Dự phòng",
            badge_text="API",
            width=460,
            height=420,
        )
        self.context = context
        self.manager = SettingsManager(context.ai_client)
        self._provider_inputs: dict[str, tuple[QLineEdit, QLineEdit]] = {}
        self._build_ui()
        self._load_values()

    def _build_ui(self) -> None:
        row = QHBoxLayout()
        row.addWidget(QLabel("Nguồn AI ưu tiên"))
        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Groq Vision (miễn phí, phản hồi nhanh)", "groq")
        self.provider_combo.addItem("GitHub Models (miễn phí, ổn định)", "github_models")
        self.provider_combo.addItem("OpenRouter Free (dự phòng)", "openrouter")
        row.addWidget(self.provider_combo, stretch=1)
        self.body_layout.addLayout(row)

        for key, title in (
            ("groq", "Groq API Key"),
            ("github_models", "GitHub Token (PAT)"),
            ("openrouter", "OpenRouter API Key"),
        ):
            lbl = QLabel(title)
            lbl.setObjectName("SectionLabel")
            self.body_layout.addWidget(lbl)

            p_row = QHBoxLayout()
            key_edit = QLineEdit()
            key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            key_edit.setPlaceholderText("Nhập khóa API...")

            model_edit = QLineEdit()
            model_edit.setPlaceholderText("Tên model")
            model_edit.setFixedWidth(250)

            p_row.addWidget(key_edit, stretch=1)
            p_row.addWidget(model_edit)
            self.body_layout.addLayout(p_row)
            self._provider_inputs[key] = (key_edit, model_edit)

        self.mock_checkbox = QCheckBox("Dùng chế độ Demo ngoại tuyến (không cần mạng hay khóa API)")
        self.body_layout.addWidget(self.mock_checkbox)

        hint = QLabel("Khi tắt chế độ ngoại tuyến, ứng dụng tự chuyển dự phòng lần lượt qua Groq, GitHub Models và OpenRouter.")
        hint.setObjectName("MutedLabel")
        hint.setWordWrap(True)
        self.body_layout.addWidget(hint)
        self.body_layout.addStretch()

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
        for key, (key_edit, model_edit) in self._provider_inputs.items():
            pdata = providers.get(key, {})
            key_edit.setText(pdata.get("api_key", ""))
            model_edit.setText(pdata.get("model", ""))
            model_edit.setCursorPosition(0)

    def _on_save(self) -> None:
        provider_updates = {}
        for key, (key_edit, model_edit) in self._provider_inputs.items():
            provider_updates[key] = {
                "api_key": key_edit.text().strip(),
                "model": model_edit.text().strip(),
            }
        self.manager.save(
            default_provider=self.provider_combo.currentData(),
            mock_mode=self.mock_checkbox.isChecked(),
            provider_updates=provider_updates,
        )
        self.context.event_bus.toast_requested.emit("success", "Đã lưu cài đặt AI.")
        self.hide()
