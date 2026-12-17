"""QAService — Khung xử lý logic Vision Q&A & Follow-up Chat cho Thành viên 2.

Mã đầu mục công việc liên quan: F2-01, F2-02, F2-03, F2-04.
"""

from __future__ import annotations

from typing import Any

from src.shared.ai_client import AIResponse, AIWorkerThread, MultiProviderAIClient

# Bộ Prompt nhanh chuẩn cho 3 nút 1-click (TV 2 có thể tinh chỉnh sâu hơn ở F2-02)
QUICK_PROMPTS: dict[str, str] = {
    "explain": (
        "Hãy giải thích nội dung trong vùng ảnh này một cách thật dễ hiểu cho sinh viên đang nghe giảng. "
        "Chia thành các gạch đầu dòng ngắn gọn và nêu 1 ví dụ minh họa trực quan."
    ),
    "translate": (
        "Hãy dịch chính xác nội dung trong vùng ảnh sang tiếng Việt học thuật dễ hiểu, "
        "giữ nguyên các thuật ngữ chuyên ngành quan trọng trong ngoặc đơn."
    ),
    "analyze": (
        "Hãy phân tích chi tiết đoạn code, công thức hoặc biểu đồ trong ảnh: "
        "mục đích, các thành phần chính, luồng hoạt động và lưu ý quan trọng."
    ),
}


class VisionQAService:
    """Quản lý lịch sử hội thoại theo từng ảnh vùng chụp và tạo Worker chạy nền."""

    def __init__(self, ai_client: MultiProviderAIClient) -> None:
        self.ai_client = ai_client
        self.conversation_history: list[dict[str, Any]] = []

    def reset_history(self) -> None:
        """Xóa lịch sử khi người dùng khoanh vùng ảnh mới."""
        self.conversation_history.clear()

    def build_worker(self, image_b64: str, prompt: str) -> AIWorkerThread:
        """[F2-01, F2-03] Tạo QThread gọi ai_client.ask_vision không làm đơ UI."""
        # TODO [F2-03]: Cập nhật lưu câu hỏi & câu trả lời vào self.conversation_history
        # để các câu hỏi follow-up giữ đầy đủ ngữ cảnh nhiều lượt
        return AIWorkerThread(
            self.ai_client.ask_vision,
            image_b64=image_b64,
            prompt=prompt,
            history=list(self.conversation_history),
        )

    def record_turn(self, user_prompt: str, response: AIResponse) -> None:
        """Ghi lại 1 lượt hỏi-đáp thành công phục vụ Follow-up Chat."""
        if not response.ok:
            return
        self.conversation_history.append({"role": "user", "content": user_prompt})
        self.conversation_history.append({"role": "assistant", "content": response.text})
