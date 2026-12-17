"""MarkdownResultView — Khung hiển thị kết quả AI Markdown kèm Loading & Copy."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)


class MarkdownResultView(QWidget):
    """Widget chuẩn hiển thị phản hồi Markdown từ AI (dùng trong F2 & F3)."""

    def __init__(
        self,
        placeholder: str = "Kết quả từ AI sẽ hiển thị tại đây...",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._raw_markdown = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # Thanh trạng thái + nút Copy
        top_bar = QHBoxLayout()
        self.status_label = QLabel(placeholder)
        self.status_label.setObjectName("MutedLabel")
        top_bar.addWidget(self.status_label)
        top_bar.addStretch()

        self.copy_btn = QPushButton("📋 Sao chép")
        self.copy_btn.setProperty("variant", "ghost")
        self.copy_btn.clicked.connect(self._copy_text)
        self.copy_btn.setEnabled(False)
        top_bar.addWidget(self.copy_btn)
        layout.addLayout(top_bar)

        # Thanh loading animation
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # Indeterminate
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        # Khung hiển thị Markdown
        self.browser = QTextBrowser()
        self.browser.setObjectName("MarkdownBrowser")
        self.browser.setOpenExternalLinks(True)
        self.browser.setPlaceholderText(placeholder)
        layout.addWidget(self.browser, stretch=1)

    def set_loading(self, message: str = "AI đang phân tích nội dung...") -> None:
        self.status_label.setText(f"⏳ {message}")
        self.progress.setVisible(True)
        self.copy_btn.setEnabled(False)

    def set_markdown(self, md_text: str, meta_info: str = "") -> None:
        self.progress.setVisible(False)
        self._raw_markdown = md_text
        self.browser.setMarkdown(md_text)
        self.status_label.setText(meta_info or "✅ Đã hoàn tất")
        self.copy_btn.setEnabled(bool(md_text.strip()))

    def set_error(self, error_message: str) -> None:
        self.progress.setVisible(False)
        self._raw_markdown = ""
        self.status_label.setText("⚠️ Không thể xử lý yêu cầu")
        self.browser.setMarkdown(f"### ⚠️ Đã xảy ra lỗi\n\n```\n{error_message}\n```")
        self.copy_btn.setEnabled(False)

    def get_markdown(self) -> str:
        return self._raw_markdown

    def _copy_text(self) -> None:
        if not self._raw_markdown:
            return
        QApplication.clipboard().setText(self._raw_markdown)
        self.copy_btn.setText("✅ Đã chép!")
        QTimer.singleShot(1500, lambda: self.copy_btn.setText("📋 Sao chép"))
