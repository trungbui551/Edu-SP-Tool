"""OCRService — Khung xử lý nhận diện chữ viết tay & công thức cho Thành viên 2.

Mã đầu mục công việc liên quan: F2-05, F2-06.
"""

from __future__ import annotations

from src.shared.ai_client import AIWorkerThread, MultiProviderAIClient


class HandwritingOCRService:
    """Đóng gói lời gọi AI OCR chữ viết tay & chuẩn hóa văn bản."""

    def __init__(self, ai_client: MultiProviderAIClient) -> None:
        self.ai_client = ai_client

    def build_ocr_worker(self, image_b64: str) -> AIWorkerThread:
        """[F2-05] Chạy nhận diện chữ viết tay trên luồng nền."""
        # TODO [F2-05]: Có thể bổ sung tiền xử lý ảnh (tăng tương phản nét vẽ) hoặc tùy biến prompt
        # chuyên sâu hơn cho công thức toán học & tiếng Việt viết tay bằng chuột
        return AIWorkerThread(self.ai_client.ocr_handwriting, image_b64=image_b64)
