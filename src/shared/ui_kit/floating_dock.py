"""FloatingDockBar — Thanh dụng cụ nổi chuẩn Drafting Slate (SVG icons, không emoji)."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.shared.ui_kit.icons import _PATHS, svg_icon


class FloatingDockBar(QWidget):
    """Thanh dụng cụ nổi không viền, kéo thả tự do bằng tay nắm, thu gọn gọn gàng."""

    close_requested = Signal()

    def __init__(
        self,
        title: str = "AnnotaAI",
        show_close: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._drag_offset: Optional[QPoint] = None
        self._collapsed = False
        self._buttons: dict[str, QPushButton] = {}
        self._content_widgets: list[QWidget] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)

        self.container = QWidget(self)
        self.container.setObjectName("FloatingDockContainer")
        outer.addWidget(self.container)

        self.bar_layout = QHBoxLayout(self.container)
        self.bar_layout.setContentsMargins(10, 6, 8, 6)
        self.bar_layout.setSpacing(5)

        # Logo hoa 8 cánh màu periwinkle giống mẫu Canva + tên thanh dụng cụ
        logo_lbl = QLabel()
        logo_lbl.setPixmap(svg_icon("brand_mark", "#8A97FF", 18).pixmap(18, 18))
        logo_lbl.setStyleSheet("border: none; background: transparent;")
        self.bar_layout.addWidget(logo_lbl)

        self.grip_label = QLabel(title.upper())
        self.grip_label.setStyleSheet(
            "font-weight: 700; color: #FFFFFF; padding: 0 8px 0 2px; font-size: 11.5px; letter-spacing: 1px;"
        )
        self.grip_label.setCursor(Qt.CursorShape.OpenHandCursor)
        self.bar_layout.addWidget(self.grip_label)

        # Khu vực nút chức năng
        self.tools_container = QWidget(self.container)
        self.tools_layout = QHBoxLayout(self.tools_container)
        self.tools_layout.setContentsMargins(0, 0, 0, 0)
        self.tools_layout.setSpacing(4)
        self.bar_layout.addWidget(self.tools_container)

        # Nút thu gọn / mở rộng dùng SVG
        self.collapse_btn = QPushButton("")
        self.collapse_btn.setProperty("variant", "header_ghost")
        self.collapse_btn.setIcon(svg_icon("minus", "#E2E7FF", 14))
        self.collapse_btn.setIconSize(QSize(14, 14))
        self.collapse_btn.setFixedSize(26, 26)
        self.collapse_btn.setToolTip("Thu gọn thanh công cụ")
        self.collapse_btn.clicked.connect(self.toggle_collapse)
        self.bar_layout.addWidget(self.collapse_btn)

        if show_close:
            self.close_btn = QPushButton("")
            self.close_btn.setStyleSheet(
                "QPushButton { background-color: rgba(229, 83, 101, 0.22); border: 1px solid rgba(255, 160, 175, 0.55); border-radius: 13px; padding: 0px; }"
                "QPushButton:hover { background-color: #D92D47; border-color: #FFFFFF; }"
            )
            self.close_btn.setIcon(svg_icon("close", "#FFFFFF", 13))
            self.close_btn.setIconSize(QSize(13, 13))
            self.close_btn.setFixedSize(26, 26)
            self.close_btn.setToolTip("Đóng thanh công cụ")
            self.close_btn.clicked.connect(self.close_requested.emit)
            self.bar_layout.addWidget(self.close_btn)

    def add_action_button(
        self,
        action_id: str,
        label: str,
        icon_text: str = "",
        tooltip: str = "",
        callback: Optional[Callable[[], None]] = None,
        checkable: bool = False,
    ) -> QPushButton:
        """Thêm nút chuẩn Dock; tự nhận diện tên icon SVG (vd: 'pen', 'scan', 'book')."""
        btn = QPushButton(label)
        if icon_text in _PATHS:
            btn.setIcon(svg_icon(icon_text, "#DCE2E8", 15))
            btn.setIconSize(QSize(15, 15))
        elif icon_text:
            btn.setText(f"{icon_text} {label}".strip())

        btn.setProperty("variant", "dock")
        btn.setCheckable(checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            btn.setToolTip(tooltip)
        if callback is not None:
            btn.clicked.connect(lambda _checked=False, cb=callback: cb())
        self.tools_layout.addWidget(btn)
        self._buttons[action_id] = btn
        self.adjustSize()
        return btn

    def add_widget(self, widget: QWidget) -> None:
        self.tools_layout.addWidget(widget)
        self._content_widgets.append(widget)
        self.adjustSize()

    def add_separator(self) -> None:
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFixedHeight(18)
        self.tools_layout.addWidget(sep)

    def get_button(self, action_id: str) -> Optional[QPushButton]:
        return self._buttons.get(action_id)

    def toggle_collapse(self) -> None:
        self._collapsed = not self._collapsed
        self.tools_container.setVisible(not self._collapsed)
        icon_name = "plus" if self._collapsed else "minus"
        self.collapse_btn.setIcon(svg_icon(icon_name, "#E2E7FF", 14))
        self.adjustSize()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.grip_label.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        self.grip_label.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)
