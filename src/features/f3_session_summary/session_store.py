"""SessionStore — Khung quản lý danh sách dấu mốc bài giảng cho Thành viên 3.

Mã đầu mục công việc liên quan: F3-01, F3-02, F3-06.
"""

from __future__ import annotations

from typing import Optional

from src.shared.contracts import SessionItem


class SessionStore:
    """Lưu trữ các dấu mốc (snapshot + kết quả AI + ghi chú) trong phiên giảng hiện tại."""

    def __init__(self) -> None:
        self.items: list[SessionItem] = []

    def add_item(self, item: SessionItem) -> None:
        """[F3-01, F3-02] Thêm 1 dấu mốc mới vào phiên."""
        self.items.append(item)

    def remove_item(self, item_id: str) -> None:
        """[F3-01] Xóa một dấu mốc theo item_id."""
        self.items = [it for it in self.items if it.item_id != item_id]

    def update_notes(self, item_id: str, notes: str) -> None:
        """[F3-01] Cập nhật ghi chú tay của giảng viên cho một dấu mốc."""
        for it in self.items:
            if it.item_id == item_id:
                it.notes = notes
                break

    def get_item(self, item_id: str) -> Optional[SessionItem]:
        for it in self.items:
            if it.item_id == item_id:
                return it
        return None

    def to_summary_payload(self) -> list[dict[str, str]]:
        """Chuẩn hóa danh sách thành dữ liệu đầu vào cho ai_client.summarize_session()."""
        return [
            {
                "title": it.title,
                "notes": it.notes,
                "content_md": it.content_md,
                "image_path": it.image_path,
                "created_at": it.created_at,
            }
            for it in self.items
        ]
