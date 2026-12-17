"""SettingsManager — Khung lưu/đọc API Key, Provider & Demo Cache Mode cho Thành viên 3.

Mã đầu mục công việc liên quan: F3-05, F3-06.
"""

from __future__ import annotations

from typing import Any

from src.shared.ai_client import MultiProviderAIClient


class SettingsManager:
    """Cầu nối đọc/ghi cài đặt người dùng với MultiProviderAIClient."""

    def __init__(self, ai_client: MultiProviderAIClient) -> None:
        self.ai_client = ai_client

    def load(self) -> dict[str, Any]:
        """Tải cấu hình hiện hành (đã gộp providers.json và user_settings.json)."""
        self.ai_client.reload_config()
        return self.ai_client.config

    def save(self, default_provider: str, mock_mode: bool, provider_updates: dict[str, dict[str, str]]) -> None:
        """[F3-05, F3-06] Lưu cấu hình người dùng ra config/user_settings.json và áp dụng ngay."""
        # TODO [F3-06]: Bổ sung quản lý thư mục cache demo khi người dùng lưu bộ câu trả lời mẫu offline
        payload = {
            "default_provider": default_provider,
            "mock_mode": mock_mode,
            "providers": provider_updates,
        }
        self.ai_client.save_user_config(payload)
