"""Hợp đồng giao tiếp (Contracts) & EventBus dùng chung giữa App Shell và 3 chức năng.

QUY TẮC:
- Chỉ Nhóm trưởng chỉnh sửa file này.
- Các thư mục trong src/features/ KHÔNG import chéo nhau, chỉ giao tiếp qua EventBus.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
import uuid

from PySide6.QtCore import QObject, QRect, Signal
from src.shared.paths import data_root


@dataclass
class CaptureResult:
    """Kết quả chuẩn sau khi người dùng khoanh vùng hoặc chụp màn hình."""

    rect: QRect
    pil_image: Any  # PIL.Image.Image
    base64_jpeg: str
    width: int
    height: int
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


@dataclass
class SessionItem:
    """Một dấu mốc bài giảng (ảnh chụp + nội dung AI / ghi chú) để tổng kết cuối buổi."""

    title: str
    image_path: str
    content_md: str = ""
    notes: str = ""
    source: str = "manual"  # "manual" | "vision_qa" | "ocr"
    item_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


@dataclass
class DockActionSpec:
    """Mô tả một nút bấm mà Feature muốn gắn lên thanh FloatingDockBar chính."""

    action_id: str
    label: str
    icon_text: str
    tooltip: str
    callback: Any
    checkable: bool = False
    shortcut: str = ""


class EventBus(QObject):
    """Kênh tín hiệu trung gian giúp 3 chức năng tương tác lỏng mà không phụ thuộc nhau."""

    # f2 (OCR) phát ra -> f1 (Drawing Overlay) lắng nghe để dán chữ sạch lên màn hình
    canvas_stamp_text = Signal(str, object)  # (text: str, rect: Optional[QRect])

    # f2 (Công thức & Đồ thị) phát ra -> f1 lắng nghe để dán ảnh đồ thị/hình minh họa lên màn hình
    canvas_stamp_pixmap = Signal(object, object)  # (pixmap: QPixmap, rect: Optional[QRect])

    # f2 (Vision Q&A / OCR) phát ra -> f3 (Session Summary) lắng nghe để lưu vào phiên giảng
    session_add_item = Signal(object)  # (item: SessionItem)

    # f1 phát ra khi đổi giữa chế độ Vẽ và Xuyên chuột
    overlay_drawing_toggled = Signal(bool)

    # Bất kỳ feature nào phát ra để hiển thị thông báo nổi gọn nhẹ (level: info|success|warning|error)
    toast_requested = Signal(str, str)


class AppContext:
    """Ngữ cảnh dùng chung được tiêm (inject) vào mỗi Feature Plugin."""

    def __init__(
        self,
        event_bus: EventBus,
        ai_client: Any,
        project_root: Optional[Path] = None,
    ) -> None:
        self.event_bus = event_bus
        self.ai_client = ai_client
        self.project_root = project_root or data_root()
        self.session_dir = self.project_root / ".edusp_session"
        legacy_dir = self.project_root / ".annota_session"  # tên thư mục phiên trước khi đổi tên ứng dụng
        if legacy_dir.is_dir() and not self.session_dir.exists():
            try:
                legacy_dir.rename(self.session_dir)
            except OSError:
                pass
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.user_settings_path = self.project_root / "config" / "user_settings.json"


class BaseFeaturePlugin(ABC):
    """Lớp cơ sở bắt buộc cho mỗi chức năng trong src/features/."""

    feature_id: str = ""
    display_name: str = ""

    def __init__(self, context: AppContext) -> None:
        self.context = context

    @abstractmethod
    def get_dock_actions(self) -> list[DockActionSpec]:
        """Trả về danh sách các nút sẽ hiển thị trên FloatingDockBar chính."""

    def setup(self) -> None:
        """Khởi tạo tài nguyên / lắng nghe EventBus khi App Shell nạp plugin."""

    def teardown(self) -> None:
        """Dọn dẹp tài nguyên khi đóng ứng dụng."""
