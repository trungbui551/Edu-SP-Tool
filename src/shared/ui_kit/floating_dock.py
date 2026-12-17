"""FloatingDockBar — Thanh công cụ nổi hình viên thuốc dùng chung cho App Shell & F1."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class FloatingDockBar(QWidget):
    """Thanh công cụ nổi không viền, kéo thả tự do, hỗ trợ thu gọn thành nút tròn."""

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
        outer.setContentsMargins(6, 6, 6, 6)

        self.container = QWidget(self)
        self.container.setObjectName("FloatingDockContainer")
        outer.addWidget(self.container)

        self.bar_layout = QHBoxLayout(self.container)
        self.bar_layout.setContentsMargins(10, 6, 10, 6)
        self.bar_layout.setSpacing(6)

        # Tay nắm kéo thả thanh Dock
        self.grip_label = QLabel(f"⋮⋮ {title}")
        self.grip_label.setStyleSheet(
            "font-weight: 700; color: #A5B4FC; padding: 0 6px 0 2px; font-size: 12px;"
        )
        self.grip_label.setCursor(Qt.CursorShape.OpenHandCursor)
        self.bar_layout.addWidget(self.grip_label)

        # Khu vực chứa các nút chức năng
        self.tools_container = QWidget(self.container)
        self.tools_layout = QHBoxLayout(self.tools_container)
        self.tools_layout.setContentsMargins(0, 0, 0, 0)
        self.tools_layout.setSpacing(6)
        self.bar_layout.addWidget(self.tools_container)

        # Nút thu gọn / mở rộng
        self.collapse_btn = QPushButton("−")
        self.collapse_btn.setProperty("variant", "ghost")
        self.collapse_btn.setFixedSize(28, 28)
        self.collapse_btn.setToolTip("Thu gọn / Mở rộng thanh công cụ")
        self.collapse_btn.clicked.connect(self.toggle_collapse)
        self.bar_layout.addWidget(self.collapse_btn)

        if show_close:
            self.close_btn = QPushButton("✕")
            self.close_btn.setProperty("variant", "danger")
            self.close_btn.setFixedSize(28, 28)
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
        """Thêm một nút chuẩn giao diện Dock."""
        text = f"{icon_text} {label}".strip() if icon_text else label
        btn = QPushButton(text)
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
        """Thêm widget tùy chỉnh (vd: chọn màu, slider độ dày) vào thanh Dock."""
        self.tools_layout.addWidget(widget)
        self._content_widgets.append(widget)
        self.adjustSize()

    def add_separator(self) -> None:
        """Thêm vạch ngăn cách tinh gọn giữa các nhóm nút."""
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFixedHeight(20)
        self.tools_layout.addWidget(sep)

    def get_button(self, action_id: str) -> Optional[QPushButton]:
        return self._buttons.get(action_id)

    def toggle_collapse(self) -> None:
        self._collapsed = not self._collapsed
        self.tools_container.setVisible(not self._collapsed)
        self.collapse_btn.setText("+" if self._collapsed else "−")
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
