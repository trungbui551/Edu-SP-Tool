"""Plugin đăng ký Gói 2 (Hỏi AI & Nhận diện chữ viết tay) vào App Shell chính."""

from __future__ import annotations

from src.features.f2_ai_assistant.ui_prototype import HandwritingOCRWindow, VisionQAWindow
from src.shared.contracts import AppContext, BaseFeaturePlugin, CaptureResult, DockActionSpec
from src.shared.ui_kit import RegionSnipOverlay


class AIAssistantPlugin(BaseFeaturePlugin):
    feature_id = "f2_ai_assistant"
    display_name = "Trợ lý AI và OCR"

    def __init__(self, context: AppContext) -> None:
        super().__init__(context)
        self.qa_window: VisionQAWindow | None = None
        self.ocr_window: HandwritingOCRWindow | None = None
        self.snip_overlay: RegionSnipOverlay | None = None
        self._pending_mode: str = "qa"

    def setup(self) -> None:
        self.qa_window = VisionQAWindow(self.context)
        self.ocr_window = HandwritingOCRWindow(self.context)
        self.snip_overlay = RegionSnipOverlay()

        self.snip_overlay.region_captured.connect(self._on_region_captured)
        self.qa_window.resnip_requested.connect(self.start_vision_qa)
        self.ocr_window.resnip_requested.connect(self.start_ocr)

    def get_dock_actions(self) -> list[DockActionSpec]:
        return [
            DockActionSpec(
                action_id="vision_qa",
                label="Hỏi AI",
                icon_text="scan",
                tooltip="Khoanh một vùng trên màn hình để giải thích, dịch hoặc phân tích",
                callback=self.start_vision_qa,
            ),
            DockActionSpec(
                action_id="handwriting_ocr",
                label="Nhận diện chữ",
                icon_text="ocr",
                tooltip="Chuyển chữ viết tay hoặc công thức thành văn bản để dán lên màn hình",
                callback=self.start_ocr,
            ),
        ]

    def start_vision_qa(self) -> None:
        self._pending_mode = "qa"
        if self.qa_window is not None:
            self.qa_window.hide()
        if self.snip_overlay is not None:
            self.snip_overlay.start_snip()

    def start_ocr(self) -> None:
        self._pending_mode = "ocr"
        if self.ocr_window is not None:
            self.ocr_window.hide()
        if self.snip_overlay is not None:
            self.snip_overlay.start_snip()

    def _on_region_captured(self, capture: CaptureResult) -> None:
        if self._pending_mode == "qa" and self.qa_window is not None:
            self.qa_window.load_capture(capture, auto_explain=True)
        elif self._pending_mode == "ocr" and self.ocr_window is not None:
            self.ocr_window.load_capture(capture)

    def teardown(self) -> None:
        if self.qa_window is not None:
            self.qa_window.close()
        if self.ocr_window is not None:
            self.ocr_window.close()
