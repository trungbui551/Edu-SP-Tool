"""SessionStore — Khung quản lý danh sách dấu mốc bài giảng cho Thành viên 3.

Mã đầu mục công việc liên quan: F3-01, F3-02, F3-06.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.shared.contracts import SessionItem


class SessionStore:
    """Lưu trữ các dấu mốc (snapshot + kết quả AI + ghi chú) trong phiên giảng hiện tại."""

    def __init__(self, storage_path: Optional[Path] = None) -> None:
        self.storage_path = storage_path
        # Khi file phiên hỏng: đường dẫn bản sao lưu file hỏng (None nếu không cất được) và lý do
        self.recovered_backup: Optional[Path] = None
        self.load_error: Optional[str] = None
        try:
            self.items = self._load_items()
        except ValueError as exc:
            # File phiên hỏng (tắt máy giữa chừng, sửa tay...) không được làm sập cả Gói 3:
            # cất file hỏng sang bên cạnh để còn khôi phục, rồi bắt đầu một phiên trống.
            self.items = []
            self.load_error = str(exc)
            self.recovered_backup = self._quarantine_corrupt_file()

    def _quarantine_corrupt_file(self) -> Optional[Path]:
        """Đổi tên file phiên hỏng thành session.corrupt-<thời gian>.json, không xoá dữ liệu."""
        if self.storage_path is None or not self.storage_path.exists():
            return None
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = self.storage_path.with_name(f"{self.storage_path.stem}.corrupt-{stamp}{self.storage_path.suffix}")
        try:
            self.storage_path.replace(backup)
        except OSError:
            return None
        return backup

    def _load_items(self) -> list[SessionItem]:
        if self.storage_path is None or not self.storage_path.exists():
            return []

        try:
            data = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Không thể đọc dữ liệu phiên giảng: {exc}") from exc

        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise ValueError(f"Dữ liệu phiên giảng không hợp lệ: {self.storage_path}")

        items: list[SessionItem] = []
        for index, value in enumerate(data["items"], start=1):
            if not isinstance(value, dict):
                raise ValueError(f"Dấu mốc thứ {index} trong phiên giảng không hợp lệ.")
            if not isinstance(value.get("title"), str) or not isinstance(value.get("item_id"), str):
                raise ValueError(f"Dấu mốc thứ {index} trong phiên giảng thiếu dữ liệu hợp lệ.")
            for field in ("image_path", "content_md", "notes", "source", "created_at"):
                if field in value and not isinstance(value[field], str):
                    raise ValueError(f"Dấu mốc thứ {index} có trường '{field}' không hợp lệ.")
            try:
                item = SessionItem(
                    title=value["title"],
                    image_path=value.get("image_path", ""),
                    content_md=value.get("content_md", ""),
                    notes=value.get("notes", ""),
                    source=value.get("source", "manual"),
                    item_id=value["item_id"],
                    created_at=value.get("created_at", ""),
                )
            except (KeyError, TypeError) as exc:
                raise ValueError(f"Dấu mốc thứ {index} trong phiên giảng thiếu dữ liệu hợp lệ.") from exc
            items.append(item)
        return items

    def _save(self) -> None:
        if self.storage_path is None:
            return

        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "items": [
                {
                    "title": item.title,
                    "image_path": item.image_path,
                    "content_md": item.content_md,
                    "notes": item.notes,
                    "source": item.source,
                    "item_id": item.item_id,
                    "created_at": item.created_at,
                }
                for item in self.items
            ]
        }
        temporary_path = self.storage_path.with_suffix(self.storage_path.suffix + ".tmp")
        temporary_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary_path.replace(self.storage_path)

    def add_item(self, item: SessionItem) -> bool:
        """[F3-01, F3-02] Thêm 1 dấu mốc mới vào phiên."""
        if self.get_item(item.item_id) is not None:
            return False
        self.items.append(item)
        try:
            self._save()
        except OSError:
            self.items.pop()
            raise
        return True

    def remove_item(self, item_id: str) -> None:
        """[F3-01] Xóa một dấu mốc theo item_id."""
        updated_items = [it for it in self.items if it.item_id != item_id]
        if len(updated_items) != len(self.items):
            previous_items = self.items
            self.items = updated_items
            try:
                self._save()
            except OSError:
                self.items = previous_items
                raise

    def update_notes(self, item_id: str, notes: str) -> None:
        """[F3-01] Cập nhật ghi chú tay của giảng viên cho một dấu mốc."""
        for it in self.items:
            if it.item_id == item_id:
                if it.notes == notes:
                    break
                previous_notes = it.notes
                it.notes = notes
                try:
                    self._save()
                except OSError:
                    it.notes = previous_notes
                    raise
                break

    def clear(self) -> None:
        """Xóa toàn bộ dấu mốc của phiên hiện tại."""
        if self.items:
            previous_items = list(self.items)
            self.items.clear()
            try:
                self._save()
            except OSError:
                self.items = previous_items
                raise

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
