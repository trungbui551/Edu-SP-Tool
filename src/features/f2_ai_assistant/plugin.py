"""Plugin đăng ký Gói 2 (Hỏi AI, Công thức & Đồ thị, Nhận diện chữ viết tay) vào App Shell."""

from __future__ import annotations

from src.features.f2_ai_assistant.ui_prototype import (
    FormulaGraphWindow,
    HandwritingOCRWindow,
    VisionQAWindow,
)
from src.shared.contracts import AppContext, BaseFeaturePlugin, CaptureResult, DockActionSpec
from src.shared.ui_kit import RegionSnipOverlay


class AIAssistantPlugin(BaseFeaturePlugin):
    feature_id = "f2_ai_assistant"
    display_name = "Trợ lý AI, Công thức và OCR"

    def __init__(self, context: AppContext) -> None:
        super().__init__(context)
        self.qa_window: VisionQAWindow | None = None
        self.graph_window: FormulaGraphWindow | None = None
        self.ocr_window: HandwritingOCRWindow | None = None
        self.snip_overlay: RegionSnipOverlay | None = None
        self._pending_mode: str = "qa"  # "qa" | "graph" | "ocr"

    def setup(self) -> None:
        self.qa_window = VisionQAWindow(self.context)
        self.graph_window = FormulaGraphWindow(self.context)
        self.ocr_window = HandwritingOCRWindow(self.context)
        self.snip_overlay = RegionSnipOverlay()

        self.snip_overlay.region_captured.connect(self._on_region_captured)
        self.qa_window.resnip_requested.connect(self.start_vision_qa)
        self.qa_window.graph_requested.connect(self._open_graph_from_qa)
        self.graph_window.resnip_requested.connect(self.start_formula_graph)
        self.ocr_window.resnip_requested.connect(self.start_ocr)

    def get_dock_actions(self) -> list[DockActionSpec]:
        return [
            DockActionSpec(
                action_id="vision_qa",
                label="Hỏi AI",
                icon_text="scan",
                tooltip="Khoanh vùng trên bài báo, slide hoặc code để giải thích ngay",
                callback=self.start_vision_qa,
                shortcut="Ctrl+Shift+A",
            ),
            DockActionSpec(
                action_id="formula_graph",
                label="Công thức và Đồ thị",
                icon_text="graph",
                tooltip="Khoanh phương trình, công thức hoặc viết tay để chú thích và vẽ đồ thị tức thì",
                callback=self.start_formula_graph,
                shortcut="Ctrl+Shift+G",
            ),
            DockActionSpec(
                action_id="handwriting_ocr",
                label="Nhận diện chữ",
                icon_text="ocr",
                tooltip="Chuyển chữ viết tay thành văn bản sạch để dán lên màn hình",
                callback=self.start_ocr,
                shortcut="Ctrl+Shift+O",
            ),
        ]

    def start_vision_qa(self) -> None:
        self._pending_mode = "qa"
        self._hide_all_popups()
        if self.snip_overlay is not None:
            self.snip_overlay.start_snip()

    def start_formula_graph(self) -> None:
        self._pending_mode = "graph"
        self._hide_all_popups()
        if self.snip_overlay is not None:
            self.snip_overlay.start_snip()

    def _open_graph_from_qa(self, capture: CaptureResult) -> None:
        """Dùng lại vùng đã khoanh ở Hỏi AI để đọc công thức và vẽ đồ thị, không cần khoanh lại."""
        if self.graph_window is not None:
            self.graph_window.load_capture(capture)

    def start_ocr(self) -> None:
        self._pending_mode = "ocr"
        self._hide_all_popups()
        if self.snip_overlay is not None:
            self.snip_overlay.start_snip()

    def _hide_all_popups(self) -> None:
        for w in (self.qa_window, self.graph_window, self.ocr_window):
            if w is not None:
                w.hide()

    def _on_region_captured(self, capture: CaptureResult) -> None:
        if self._pending_mode == "qa" and self.qa_window is not None:
            self.qa_window.load_capture(capture, auto_explain=True)
        elif self._pending_mode == "graph" and self.graph_window is not None:
            self.graph_window.load_capture(capture)
        elif self._pending_mode == "ocr" and self.ocr_window is not None:
            self.ocr_window.load_capture(capture)

    def teardown(self) -> None:
        for w in (self.qa_window, self.graph_window, self.ocr_window):
            if w is not None:
                w.stop_worker()
                w.close()
