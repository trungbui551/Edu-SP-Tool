"""Plugin đăng ký Gói 3 (Session Summary, PDF Export & Settings) vào App Shell chính."""

from __future__ import annotations

from src.features.f3_session_summary.ui_prototype import SessionSummaryWindow, SettingsWindow
from src.shared.contracts import AppContext, BaseFeaturePlugin, CaptureResult, DockActionSpec, SessionItem
from src.shared.ui_kit import RegionSnipOverlay


class SessionSummaryPlugin(BaseFeaturePlugin):
    feature_id = "f3_session_summary"
    display_name = "Tổng kết & Cài đặt"

    def __init__(self, context: AppContext) -> None:
        super().__init__(context)
        self.summary_window: SessionSummaryWindow | None = None
        self.settings_window: SettingsWindow | None = None
        self.snip_overlay: RegionSnipOverlay | None = None

    def setup(self) -> None:
        self.summary_window = SessionSummaryWindow(self.context)
        self.settings_window = SettingsWindow(self.context)
        self.snip_overlay = RegionSnipOverlay("Kéo chọn vùng slide cần lưu làm dấu mốc • ESC để hủy")

        self.summary_window.quick_snapshot_requested.connect(self._start_quick_snapshot)
        self.snip_overlay.region_captured.connect(self._on_snapshot_captured)

        # Tự động gom các mục được ghim từ Feature 2 qua EventBus
        self.context.event_bus.session_add_item.connect(self._on_external_item_added)

    def get_dock_actions(self) -> list[DockActionSpec]:
        return [
            DockActionSpec(
                action_id="open_summary",
                label="Tổng kết",
                icon_text="📚",
                tooltip="Mở danh sách dấu mốc bài giảng, AI Tổng kết & Xuất PDF/Markdown",
                callback=self.open_summary,
            ),
            DockActionSpec(
                action_id="open_settings",
                label="Cài đặt",
                icon_text="⚙️",
                tooltip="Cấu hình API Key (Groq / GitHub Models / OpenRouter) và Demo Mode",
                callback=self.open_settings,
            ),
        ]

    def open_summary(self) -> None:
        if self.summary_window is not None:
            self.summary_window.show()
            self.summary_window.raise_()

    def open_settings(self) -> None:
        if self.settings_window is not None:
            self.settings_window.show()
            self.settings_window.raise_()

    def _start_quick_snapshot(self) -> None:
        if self.summary_window is not None:
            self.summary_window.hide()
        if self.snip_overlay is not None:
            self.snip_overlay.start_snip()

    def _on_snapshot_captured(self, capture: CaptureResult) -> None:
        if self.summary_window is not None:
            self.summary_window.add_capture_snapshot(capture)

    def _on_external_item_added(self, item: SessionItem) -> None:
        if self.summary_window is not None:
            self.summary_window.add_session_item(item)

    def teardown(self) -> None:
        if self.summary_window is not None:
            self.summary_window.close()
        if self.settings_window is not None:
            self.settings_window.close()
