"""OCRService — Tiền xử lý ảnh viết tay bằng Pillow và nhận diện chữ/công thức cho Gói 2.

Mã đầu mục công việc: F2-05.
"""

from __future__ import annotations

import base64
import io
from typing import Optional

from PIL import Image, ImageEnhance, ImageOps

from src.shared.ai_client import AIResponse, AIWorkerThread, MultiProviderAIClient
from src.shared.capture import encode_image_base64_jpeg

# Prompt OCR tinh chỉnh cho chữ viết tay tiếng Việt có dấu và công thức toán học
OCR_VIETNAMESE_MATH_PROMPT = (
    "Bạn là công cụ OCR chính xác cho bảng giảng dạy tiếng Việt và công thức toán học viết tay.\n"
    "Hãy đọc toàn bộ văn bản, chữ viết tay bằng chuột/bút và công thức toán học trong vùng ảnh.\n"
    "Quy tắc xuất kết quả:\n"
    "1. Giữ nguyên đầy đủ dấu tiếng Việt và ngắt dòng hợp lý như bản gốc.\n"
    "2. Chuẩn hóa ký hiệu toán học bằng ký tự Unicode sắc nét (ví dụ: x², x³, √, ∑, ∫, ≤, ≥, ≠, ±, →, π, Δ, ∞, ·).\n"
    "3. Không suy diễn thêm nội dung không có trong ảnh.\n"
    "4. CHỈ trả về văn bản đã nhận diện sạch sẽ, không thêm tiêu đề, dấu ngoặc kép hay lời giải thích thừa."
)


def preprocess_handwriting_image(pil_img: Image.Image) -> Image.Image:
    """Tiền xử lý nhẹ ảnh chữ viết tay bằng Pillow để tăng độ rõ nét trước khi gửi AI OCR.

    - Phóng to vừa phải nếu vùng khoanh nhỏ giúp nét mảnh dễ đọc hơn.
    - Cân bằng biên sáng nhẹ (autocontrast), tăng nhẹ tương phản và độ nét mà vẫn giữ nguyên màu nét vẽ.
    """
    img = pil_img.convert("RGB").copy()

    # Phóng to nhẹ các vùng khoanh nhỏ (ví dụ công thức/chữ viết tay trên 1 dòng)
    w, h = img.size
    longest = max(w, h)
    shortest = min(w, h)
    if longest > 0 and (shortest < 120 or longest < 420):
        scale = min(2.0, 1400.0 / longest)
        if scale > 1.1:
            img = img.resize(
                (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                Image.Resampling.LANCZOS,
            )

    # Cân bằng tương phản nhẹ và tăng độ sắc nét của nét viết tay
    img = ImageOps.autocontrast(img, cutoff=1)
    img = ImageEnhance.Contrast(img).enhance(1.32)
    img = ImageEnhance.Sharpness(img).enhance(1.38)
    return img


def preprocess_base64_for_ocr(image_b64: str) -> str:
    """Giải mã Base64, tiền xử lý bằng Pillow và mã hóa lại Base64 JPEG chất lượng cao."""
    raw = base64.b64decode(image_b64)
    with Image.open(io.BytesIO(raw)) as img:
        enhanced = preprocess_handwriting_image(img)
    return encode_image_base64_jpeg(enhanced, max_edge=1400, quality=90)


class HandwritingOCRService:
    """Đóng gói tiền xử lý Pillow và lời gọi AI OCR chữ viết tay & công thức toán."""

    def __init__(self, ai_client: MultiProviderAIClient) -> None:
        self.ai_client = ai_client

    def _run_ocr(
        self,
        image_b64: str,
        pil_image: Optional[Image.Image] = None,
    ) -> AIResponse:
        """Tiền xử lý ảnh rồi gửi AI OCR (giữ tương thích đầy đủ Mock Mode và API thật)."""
        processed_b64 = image_b64
        try:
            if pil_image is not None:
                enhanced = preprocess_handwriting_image(pil_image)
                processed_b64 = encode_image_base64_jpeg(enhanced, max_edge=1400, quality=90)
            elif image_b64:
                processed_b64 = preprocess_base64_for_ocr(image_b64)
        except Exception:
            # Nếu ảnh đầu vào không giải mã được, vẫn rơi về ảnh gốc để không gián đoạn luồng
            processed_b64 = image_b64

        if self.ai_client.mock_mode:
            return self.ai_client.ocr_handwriting(image_b64=processed_b64)

        return self.ai_client.ask_vision(
            image_b64=processed_b64,
            prompt=OCR_VIETNAMESE_MATH_PROMPT,
        )

    def build_ocr_worker(
        self,
        image_b64: str,
        pil_image: Optional[Image.Image] = None,
    ) -> AIWorkerThread:
        """[F2-05] Chạy tiền xử lý Pillow + nhận diện chữ viết tay trên luồng nền."""
        return AIWorkerThread(self._run_ocr, image_b64=image_b64, pil_image=pil_image)
