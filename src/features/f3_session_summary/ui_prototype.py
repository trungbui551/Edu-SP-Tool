"""Prototype Giao diện chuẩn cho Gói 3 — Session Summary & Settings Window.

Kế thừa 100% từ FloatingCardWindow & MarkdownResultView (src/shared/ui_kit).
Thành viên 3 triển khai logic chi tiết theo các mã việc F3-01..F3-06.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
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
    QWidget,
)

from src.features.f3_session_summary.session_store import SessionStore
from src.features.f3_session_summary.settings_manager import SettingsManager
from src.features.f3_session_summary.summary_exporter import SummaryExporter
from src.shared.ai_client import AIResponse, AIWorkerThread
from src.shared.capture import save_capture_to_file
from src.shared.contracts import AppContext, CaptureResult, SessionItem
from src.shared.ui_kit import FloatingCardWindow, MarkdownResultView


class SessionSummaryWindow(FloatingCardWindow):
    """Cửa sổ Quản lý Phiên giảng, AI Tổng kết & Xuất PDF/Markdown."""

    quick_snapshot_requested = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="📚 Phiên Giảng & Tổng Kết Bài Học",
            badge_text="0 dấu mốc",
            width=540,
            height=620,
        )
        self.context = context
        self.store = SessionStore()
        self.exporter = SummaryExporter(context.ai_client)
        self._active_worker: Optional[AIWorkerThread] = None
        self._build_ui()

    def _build_ui(self) -> None:
        # 1. Thanh hành động trên cùng của danh sách dấu mốc
        top_row = QHBoxLayout()
        lbl = QLabel("Danh sách khung hình & ghi chú đã lưu:")
        lbl.setObjectName("SectionLabel")
        top_row.addWidget(lbl)
        top_row.addStretch()

        self.snap_btn = QPushButton("📸 Chụp dấu mốc nhanh")
        self.snap_btn.setProperty("variant", "primary")
        self.snap_btn.clicked.connect(self.quick_snapshot_requested.emit)
        top_row.addWidget(self.snap_btn)
        self.body_layout.addLayout(top_row)

        # 2. Danh sách các SessionItem
        self.items_list = QListWidget()
        self.items_list.setFixedHeight(150)
        self.items_list.currentRowChanged.connect(self._on_select_item)
        self.body_layout.addWidget(self.items_list)

        # 3. Ô ghi chú nhanh + nút xóa mục đang chọn
        note_row = QHBoxLayout()
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Thêm ghi chú giảng viên cho mục đang chọn...")
        self.note_input.textEdited.connect(self._on_note_edited)

        self.delete_btn = QPushButton("🗑️ Xóa mục")
        self.delete_btn.setProperty("variant", "danger")
        self.delete_btn.clicked.connect(self._on_delete_selected)

        note_row.addWidget(self.note_input, stretch=1)
        note_row.addWidget(self.delete_btn)
        self.body_layout.addLayout(note_row)

        # 4. Nút gọi AI Tổng kết toàn buổi học
        self.summarize_btn = QPushButton("✨ Tổng kết Bài giảng bằng AI")
        self.summarize_btn.setProperty("variant", "primary")
        self.summarize_btn.clicked.connect(self._on_summarize)
        self.body_layout.addWidget(self.summarize_btn)

        # 5. Khung xem trước bản Tổng kết Markdown
        self.summary_view = MarkdownResultView("Lưu vài dấu mốc slide rồi bấm 'Tổng kết Bài giảng bằng AI'...")
        self.body_layout.addWidget(self.summary_view, stretch=1)

        # 6. Footer xuất file
        self.export_md_btn = QPushButton("⬇️ Xuất Markdown (.md)")
        self.export_md_btn.clicked.connect(self._on_export_md)
        self.footer_layout.addWidget(self.export_md_btn)

        self.footer_layout.addStretch()

        self.export_pdf_btn = QPushButton("📄 Xuất PDF (.pdf)")
        self.export_pdf_btn.setProperty("variant", "success")
        self.export_pdf_btn.clicked.connect(self._on_export_pdf)
        self.footer_layout.addWidget(self.export_pdf_btn)

    def add_session_item(self, item: SessionItem) -> None:
        self.store.add_item(item)
        self._refresh_list()

    def add_capture_snapshot(self, capture: CaptureResult) -> None:
        img_path = save_capture_to_file(capture, self.context.session_dir, prefix="snap")
        item = SessionItem(
            title=f"Dấu mốc slide #{len(self.store.items) + 1}",
            image_path=str(img_path),
            source="manual",
        )
        self.add_session_item(item)
        self.show()
        self.raise_()

    def _refresh_list(self) -> None:
        self.items_list.clear()
        for it in self.store.items:
            tag = "🤖" if it.source == "vision_qa" else "📸"
            lw_item = QListWidgetItem(f"{tag} [{it.created_at}] {it.title}")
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
        self.summary_view.set_loading("AI đang tổng hợp tài liệu bài giảng...")
        self._active_worker = self.exporter.build_summary_worker(payload)
        self._active_worker.finished_response.connect(self._on_summary_done)
        self._active_worker.start()

    def _on_summary_done(self, response: AIResponse) -> None:
        if response.ok:
            meta = f"✅ {response.provider_used} • {response.elapsed_seconds}s"
            self.summary_view.set_markdown(response.text, meta_info=meta)
        else:
            self.summary_view.set_error(response.error or "Không rõ nguyên nhân")

    def _on_export_md(self) -> None:
        md_text = self.summary_view.get_markdown()
        if not md_text:
            self.context.event_bus.toast_requested.emit("warning", "Hãy bấm 'Tổng kết bằng AI' trước khi xuất!")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Lưu bản tổng kết Markdown", "tong_ket_bai_giang.md", "Markdown (*.md)")
        if file_path:
            self.exporter.export_markdown(md_text, self.store.items, Path(file_path))
            self.context.event_bus.toast_requested.emit("success", f"Đã xuất Markdown: {Path(file_path).name}")

    def _on_export_pdf(self) -> None:
        md_text = self.summary_view.get_markdown()
        if not md_text:
            self.context.event_bus.toast_requested.emit("warning", "Hãy bấm 'Tổng kết bằng AI' trước khi xuất!")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Lưu bản tổng kết PDF", "tong_ket_bai_giang.pdf", "PDF (*.pdf)")
        if file_path:
            self.exporter.export_pdf(md_text, self.store.items, Path(file_path))
            self.context.event_bus.toast_requested.emit("success", f"Đã xuất PDF: {Path(file_path).name}")


class SettingsWindow(FloatingCardWindow):
    """Cửa sổ Cài đặt API Key (Groq / GitHub Models / OpenRouter) & Demo Cache Mode."""

    def __init__(self, context: AppContext) -> None:
        super().__init__(
            title="⚙️ Cài Đặt AI & Dự Phòng",
            badge_text="Multi-Provider",
            width=460,
            height=430,
        )
        self.context = context
        self.manager = SettingsManager(context.ai_client)
        self._provider_inputs: dict[str, tuple[QLineEdit, QLineEdit]] = {}
        self._build_ui()
        self._load_values()

    def _build_ui(self) -> None:
        # 1. Chọn Provider ưu tiên
        row = QHBoxLayout()
        row.addWidget(QLabel("Provider ưu tiên:"))
        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Groq Vision (Miễn phí - Siêu nhanh)", "groq")
        self.provider_combo.addItem("GitHub Models (Miễn phí - Ổn định)", "github_models")
        self.provider_combo.addItem("OpenRouter Free (Dự phòng)", "openrouter")
        row.addWidget(self.provider_combo, stretch=1)
        self.body_layout.addLayout(row)

        # 2. Ô nhập API Key & Model cho từng provider
        for key, title in (
            ("groq", "Groq API Key:"),
            ("github_models", "GitHub Token (PAT):"),
            ("openrouter", "OpenRouter API Key:"),
        ):
            lbl = QLabel(title)
            lbl.setObjectName("SectionLabel")
            self.body_layout.addWidget(lbl)

            p_row = QHBoxLayout()
            key_edit = QLineEdit()
            key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            key_edit.setPlaceholderText(f"Dán API Key cho {key}...")

            model_edit = QLineEdit()
            model_edit.setPlaceholderText("Tên model Vision")
            model_edit.setFixedWidth(185)

            p_row.addWidget(key_edit, stretch=1)
            p_row.addWidget(model_edit)
            self.body_layout.addLayout(p_row)
            self._provider_inputs[key] = (key_edit, model_edit)

        # 3. Công tắc Mock / Demo Cache Mode
        self.mock_checkbox = QCheckBox("Bật chế độ Demo / Mock Mode (chạy không cần mạng & không tốn API)")
        self.body_layout.addWidget(self.mock_checkbox)

        hint = QLabel("Mẹo: Khi tắt Mock Mode, hệ thống tự động fallback Groq → GitHub Models → OpenRouter.")
        hint.setObjectName("MutedLabel")
        hint.setWordWrap(True)
        self.body_layout.addWidget(hint)
        self.body_layout.addStretch()

        # 4. Nút Lưu
        self.footer_layout.addStretch()
        self.save_btn = QPushButton("💾 Lưu cài đặt")
        self.save_btn.setProperty("variant", "primary")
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
        self.context.event_bus.toast_requested.emit("success", "Đã lưu cấu hình AI thành công!")
        self.hide()
