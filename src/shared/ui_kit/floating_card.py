"""FloatingCardWindow — Cửa sổ công cụ nổi chuẩn Drafting Slate (hairline, SVG icons)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.shared.ui_kit.icons import svg_icon


class FloatingCardWindow(QWidget):
    """Cửa sổ thẻ nổi không viền, luôn trên cùng, kéo thả bằng thanh tiêu đề."""

    def __init__(
        self,
        title: str,
        badge_text: str = "",
        width: int = 460,
        height: int = 540,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._pinned = True
        self._drag_offset: Optional[QPoint] = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        # Hiện tooltip cả khi thẻ nổi không phải cửa sổ đang được chọn
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.resize(width, height)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)

        self.container = QWidget(self)
        self.container.setObjectName("FloatingCardContainer")
        outer.addWidget(self.container)

        root_layout = QVBoxLayout(self.container)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Thanh tiêu đề gọn, dứt khoát
        self.header = QWidget(self.container)
        self.header.setObjectName("CardHeader")
        self.header.setFixedHeight(42)
        self.header.setCursor(Qt.CursorShape.OpenHandCursor)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(14, 6, 10, 6)
        header_layout.setSpacing(8)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("CardTitle")
        header_layout.addWidget(self.title_label)

        self.badge_label = QLabel(badge_text)
        self.badge_label.setObjectName("CardBadge")
        self.badge_label.setVisible(bool(badge_text))
        header_layout.addWidget(self.badge_label)

        header_layout.addStretch()

        self.pin_btn = QPushButton("")
        self.pin_btn.setProperty("variant", "header_ghost")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setChecked(True)
        self.pin_btn.setIcon(svg_icon("pin", "#98A4FF", 14))
        self.pin_btn.setIconSize(QSize(14, 14))
        self.pin_btn.setFixedSize(26, 26)
        self.pin_btn.setToolTip("Giữ cửa sổ luôn nổi trên cùng")
        self.pin_btn.clicked.connect(self._toggle_pin)
        header_layout.addWidget(self.pin_btn)

        self.close_btn = QPushButton("")
        self.close_btn.setProperty("variant", "header_ghost")
        self.close_btn.setIcon(svg_icon("close", "#FFFFFF", 14))
        self.close_btn.setIconSize(QSize(14, 14))
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setToolTip("Đóng cửa sổ")
        self.close_btn.clicked.connect(self.hide)
        header_layout.addWidget(self.close_btn)

        root_layout.addWidget(self.header)

        # Vùng nội dung chính
        self.body_widget = QWidget(self.container)
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setContentsMargins(14, 12, 14, 10)
        self.body_layout.setSpacing(10)
        root_layout.addWidget(self.body_widget, stretch=1)

        # Thanh nút hành động dưới đáy
        self.footer_widget = QWidget(self.container)
        self.footer_layout = QHBoxLayout(self.footer_widget)
        self.footer_layout.setContentsMargins(14, 6, 14, 12)
        self.footer_layout.setSpacing(8)
        root_layout.addWidget(self.footer_widget)

    def set_badge(self, text: str) -> None:
        self.badge_label.setText(text)
        self.badge_label.setVisible(bool(text))

    def _toggle_pin(self) -> None:
        self._pinned = self.pin_btn.isChecked()
        color = "#98A4FF" if self._pinned else "#8B95C9"
        self.pin_btn.setIcon(svg_icon("pin", color, 14))
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self._pinned)
        if was_visible:
            self.show()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 48:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.header.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        self.header.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)
