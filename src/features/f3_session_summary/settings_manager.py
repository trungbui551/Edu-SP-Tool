"""SettingsManager — Khung lưu/đọc API Key, Provider & Demo Cache Mode cho Thành viên 3.

Mã đầu mục công việc liên quan: F3-05, F3-06.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from src.shared.ai_client import AIResponse, MultiProviderAIClient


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
        payload = {
            "default_provider": default_provider,
            "mock_mode": mock_mode,
            "providers": provider_updates,
        }
        self.ai_client.save_user_config(payload)

    def test_connection(
        self,
        provider: str,
        api_key: str,
        model: str,
        mock_mode: bool,
    ) -> AIResponse:
        """Kiểm tra một provider riêng, không dùng fallback sang provider khác."""
        if mock_mode:
            return AIResponse(
                text="",
                provider_used=provider,
                model_used=model,
                elapsed_seconds=0.0,
                error="Đang bật chế độ Demo ngoại tuyến; hãy tắt chế độ này để kiểm tra API.",
            )

        client = MultiProviderAIClient(project_root=self.ai_client.project_root)
        config = deepcopy(client.config)
        providers = config.get("providers", {})
        provider_config = providers.get(provider)
        if not isinstance(provider_config, dict):
            return AIResponse(
                text="",
                provider_used=provider,
                model_used=model,
                elapsed_seconds=0.0,
                error=f"Không tìm thấy cấu hình cho provider '{provider}'.",
            )

        provider_config["api_key"] = api_key.strip()
        if model.strip():
            provider_config["model"] = model.strip()
        config["providers"] = {provider: provider_config}
        config["default_provider"] = provider
        config["mock_mode"] = False
        client.config = config
        return client._call_openai_compatible(
            [{"role": "user", "content": "Trả lời ngắn gọn: kết nối thành công."}]
        )
