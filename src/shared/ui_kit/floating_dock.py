"""FloatingDockBar — Hỗ trợ cả chế độ Thanh dọc neo một bên màn hình & Thanh ngang."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.shared.ui_kit.icons import _PATHS, brand_logo_pixmap, svg_icon


class FloatingDockBar(QWidget):
    """Thanh công cụ nổi không viền, hỗ trợ hướng dọc (neo cạnh màn hình) hoặc ngang."""

    close_requested = Signal()

    def __init__(
        self,
        title: str = "Edu-SP-Tool",
        show_close: bool = True,
        orientation: str = "horizontal",  # "horizontal" | "vertical"
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.orientation = orientation
        self._is_vertical = orientation == "vertical"
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        # Qt chỉ hiện tooltip cho cửa sổ đang được chọn. Thanh nổi hầu như không bao giờ được chọn
        # (người dùng đang ở slide/lớp phủ), nên phải bật cờ này thì rê chuột mới thấy chú thích.
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)

        self._drag_offset: Optional[QPoint] = None
        self._collapsed = False
        self._buttons: dict[str, QPushButton] = {}
        self._content_widgets: list[QWidget] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)

        self.container = QWidget(self)
        self.container.setObjectName("FloatingDockContainer")
        outer.addWidget(self.container)

        if self._is_vertical:
            self.bar_layout: QBoxLayout = QVBoxLayout(self.container)
            self.bar_layout.setContentsMargins(7, 10, 7, 10)
            self.bar_layout.setSpacing(6)
        else:
            self.bar_layout = QHBoxLayout(self.container)
            self.bar_layout.setContentsMargins(10, 6, 8, 6)
            self.bar_layout.setSpacing(5)

        # Logo Edu-SP-Tool đặt trên nền tròn trắng sáng để màu logo nổi bật sắc nét trên Dock tối
        logo_size = 26 if self._is_vertical else 20
        badge_size = 34 if self._is_vertical else 26
        logo_lbl = QLabel()
        logo_lbl.setPixmap(brand_logo_pixmap(logo_size))
        logo_lbl.setFixedSize(badge_size, badge_size)
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Luôn kèm bộ chọn #objectName: stylesheet không có bộ chọn sẽ lan sang widget con VÀ tooltip
        # của chúng (tooltip kế thừa stylesheet của widget), làm tooltip mất nền hoặc sai màu.
        logo_lbl.setObjectName("DockLogo")
        logo_lbl.setStyleSheet(
            f"QLabel#DockLogo {{ background-color: #FFFFFF; border: 1px solid #C5CEE8; "
            f"border-radius: {badge_size // 2}px; padding: 2px; }}"
        )
        logo_lbl.setCursor(Qt.CursorShape.OpenHandCursor)
        logo_lbl.setToolTip(f"{title} (kéo để di chuyển)")
        self.bar_layout.addWidget(logo_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

        self.grip_label = QLabel(title.upper())
        self.grip_label.setObjectName("DockGrip")
        self.grip_label.setStyleSheet(
            "QLabel#DockGrip { font-weight: 700; color: #FFFFFF; padding: 0 6px 0 2px; font-size: 11px; "
            "letter-spacing: 1px; background: transparent; }"
        )
        self.grip_label.setCursor(Qt.CursorShape.OpenHandCursor)
        if not self._is_vertical:
            self.bar_layout.addWidget(self.grip_label)
        else:
            self.grip_label.hide()

        # Khu vực nút chức năng
        self.tools_container = QWidget(self.container)
        # Chỉ làm trong suốt chính khung chứa, không lan sang tooltip của các nút bên trong
        self.tools_container.setObjectName("DockToolsContainer")
        self.tools_container.setStyleSheet("QWidget#DockToolsContainer { background: transparent; }")
        if self._is_vertical:
            self.tools_layout: QBoxLayout = QVBoxLayout(self.tools_container)
            self.tools_layout.setContentsMargins(0, 2, 0, 2)
            self.tools_layout.setSpacing(6)
        else:
            self.tools_layout = QHBoxLayout(self.tools_container)
            self.tools_layout.setContentsMargins(0, 0, 0, 0)
            self.tools_layout.setSpacing(4)
        self.bar_layout.addWidget(self.tools_container)

        # Nút thu gọn / mở rộng
        self.collapse_btn = QPushButton("")
        self.collapse_btn.setProperty("variant", "header_ghost")
        self.collapse_btn.setIcon(svg_icon("minus", "#E2E7FF", 14))
        self.collapse_btn.setIconSize(QSize(14, 14))
        self.collapse_btn.setFixedSize(28, 28)
        self.collapse_btn.setToolTip("Thu gọn thanh công cụ")
        self.collapse_btn.clicked.connect(self.toggle_collapse)
        self.bar_layout.addWidget(self.collapse_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        if show_close:
            self.close_btn = QPushButton("")
            self.close_btn.setStyleSheet(
                "QPushButton { background-color: rgba(229, 83, 101, 0.22); border: 1px solid rgba(255, 160, 175, 0.55); border-radius: 14px; padding: 0px; }"
                "QPushButton:hover { background-color: #D92D47; border-color: #FFFFFF; }"
            )
            self.close_btn.setIcon(svg_icon("close", "#FFFFFF", 13))
            self.close_btn.setIconSize(QSize(13, 13))
            self.close_btn.setFixedSize(28, 28)
            self.close_btn.setToolTip("Đóng thanh công cụ")
            self.close_btn.clicked.connect(self.close_requested.emit)
            self.bar_layout.addWidget(self.close_btn, alignment=Qt.AlignmentFlag.AlignCenter)

    def add_action_button(
        self,
        action_id: str,
        label: str,
        icon_text: str = "",
        tooltip: str = "",
        callback: Optional[Callable[[], None]] = None,
        checkable: bool = False,
        shortcut: str = "",
    ) -> QPushButton:
        """Thêm nút chuẩn Dock; ở chế độ dọc hiển thị nút icon gọn + nhãn ngắn hoặc tooltip kèm phím tắt."""
        display_label = "" if (self._is_vertical and icon_text in _PATHS) else label
        btn = QPushButton(display_label)
        if icon_text in _PATHS:
            btn.setIcon(svg_icon(icon_text, "#FFFFFF", 16 if self._is_vertical else 15))
            btn.setIconSize(QSize(16, 16) if self._is_vertical else QSize(15, 15))
        elif icon_text:
            btn.setText(f"{icon_text} {label}".strip())

        if self._is_vertical:
            btn.setProperty("variant", "circle")
            btn.setFixedSize(36, 36)
            btn.setStyleSheet(
                "QPushButton { border-radius: 18px; padding: 0px; }"
            )
        else:
            btn.setProperty("variant", "dock")

        btn.setCheckable(checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)

        tip_parts = [label] if self._is_vertical and label else []
        if tooltip:
            tip_parts.append(tooltip)
        if shortcut:
            tip_parts.append(f"Phím tắt: {shortcut}")
        if tip_parts:
            btn.setToolTip("\n".join(tip_parts))

        if callback is not None:
            btn.clicked.connect(lambda _checked=False, cb=callback: cb())
        self.tools_layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignCenter if self._is_vertical else Qt.AlignmentFlag(0))
        self._buttons[action_id] = btn
        self.adjustSize()
        return btn

    def add_widget(self, widget: QWidget) -> None:
        self.tools_layout.addWidget(widget)
        self._content_widgets.append(widget)
        self.adjustSize()

    def add_separator(self) -> None:
        sep = QFrame()
        if self._is_vertical:
            sep.setFrameShape(QFrame.Shape.HLine)
            sep.setFixedWidth(24)
        else:
            sep.setFrameShape(QFrame.Shape.VLine)
            sep.setFixedHeight(18)
        self.tools_layout.addWidget(sep, alignment=Qt.AlignmentFlag.AlignCenter if self._is_vertical else Qt.AlignmentFlag(0))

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
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)
