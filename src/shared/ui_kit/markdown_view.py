"""MarkdownResultView — Khung hiển thị nội dung Markdown sạch, trực diện, không emoji."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, QTimer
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

from src.shared.ui_kit.icons import svg_icon
from src.shared.ui_kit.math_text import latex_to_unicode_markdown


class MarkdownResultView(QWidget):
    """Widget chuẩn hiển thị phản hồi Markdown từ AI cho F2 và F3."""

    def __init__(
        self,
        placeholder: str = "Kết quả phân tích sẽ hiển thị tại đây.",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._raw_markdown = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        top_bar = QHBoxLayout()
        self.status_label = QLabel(placeholder)
        self.status_label.setObjectName("MutedLabel")
        top_bar.addWidget(self.status_label)
        top_bar.addStretch()

        self.copy_btn = QPushButton("Sao chép")
        self.copy_btn.setProperty("variant", "ghost")
        self.copy_btn.setIcon(svg_icon("copy", "#1A247A", 14))
        self.copy_btn.setIconSize(QSize(14, 14))
        self.copy_btn.clicked.connect(self._copy_text)
        self.copy_btn.setEnabled(False)
        top_bar.addWidget(self.copy_btn)
        layout.addLayout(top_bar)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        self.browser = QTextBrowser()
        self.browser.setObjectName("MarkdownBrowser")
        self.browser.setOpenExternalLinks(True)
        self.browser.setPlaceholderText(placeholder)
        layout.addWidget(self.browser, stretch=1)

    def set_loading(self, message: str = "Đang xử lý yêu cầu...") -> None:
        self.status_label.setText(message)
        self.progress.setVisible(True)
        self.copy_btn.setEnabled(False)

    def set_markdown(self, md_text: str, meta_info: str = "") -> None:
        self.progress.setVisible(False)
        # AI hay viết công thức bằng LaTeX ($x^2$, \\frac...) mà QTextBrowser không dựng được:
        # đổi sang ký hiệu Unicode (x², a/b, √, π...) cho cả phần hiển thị, sao chép và ghim vào phiên.
        md_text = latex_to_unicode_markdown(md_text)
        self._raw_markdown = md_text
        self.browser.setMarkdown(md_text)
        self.status_label.setText(meta_info or "Đã xong")
        self.copy_btn.setEnabled(bool(md_text.strip()))

    def set_error(self, error_message: str) -> None:
        self.progress.setVisible(False)
        self._raw_markdown = ""
        self.status_label.setText("Không thể gọi AI")
        self.browser.setMarkdown(f"### Lỗi kết nối\n\n```\n{error_message}\n```")
        self.copy_btn.setEnabled(False)

    def get_markdown(self) -> str:
        return self._raw_markdown

    def _copy_text(self) -> None:
        if not self._raw_markdown:
            return
        QApplication.clipboard().setText(self._raw_markdown)
        self.copy_btn.setIcon(svg_icon("check", "#147A58", 14))
        self.copy_btn.setText("Đã chép")
        QTimer.singleShot(1400, self._restore_copy_btn)

    def _restore_copy_btn(self) -> None:
        self.copy_btn.setIcon(svg_icon("copy", "#1A247A", 14))
        self.copy_btn.setText("Sao chép")
