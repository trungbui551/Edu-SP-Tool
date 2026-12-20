"""QAService — Xử lý logic Vision Q&A và Follow-up Chat nhiều lượt cho Gói 2.

Mã đầu mục công việc: F2-02, F2-03.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.shared.ai_client import AIResponse, AIWorkerThread, MultiProviderAIClient

MAX_HISTORY_TURNS = 6

# Bộ Prompt nhanh chuẩn cho 3 nút 1-click (F2-02)
QUICK_PROMPTS: dict[str, str] = {
    "explain": (
        "Hãy giải thích rõ ràng, trực diện nội dung trong vùng ảnh này bằng tiếng Việt cho sinh viên đang nghe giảng.\n"
        "Trình bày theo cấu trúc Markdown ngắn gọn:\n"
        "1. **Khái niệm cốt lõi** (1-2 câu).\n"
        "2. **Phân tích từng ý chính** (gạch đầu dòng súc tích).\n"
        "3. **Ví dụ minh họa trực quan** giúp người học dễ hình dung ngay."
    ),
    "translate": (
        "Hãy dịch chính xác nội dung văn bản trong vùng ảnh sang tiếng Việt học thuật tự nhiên, dễ hiểu.\n"
        "Yêu cầu:\n"
        "- Giữ nguyên cấu trúc đoạn, danh sách và công thức gốc (nếu có).\n"
        "- Giữ thuật ngữ chuyên ngành quan trọng trong ngoặc đơn sau bản dịch, ví dụ: thuật toán (algorithm).\n"
        "- Cuối cùng thêm mục **Thuật ngữ chính** giải thích ngắn nếu có thuật ngữ khó."
    ),
    "analyze": (
        "Hãy phân tích kỹ đoạn mã nguồn, công thức hoặc sơ đồ trong vùng ảnh bằng tiếng Việt theo Markdown:\n"
        "1. **Mục đích / Chức năng chính**.\n"
        "2. **Luồng xử lý hoặc các thành phần cốt lõi** (đi từng bước rõ ràng).\n"
        "3. **Độ phức tạp / Điểm cần lưu ý** (các lỗi thường gặp hoặc điều kiện biên).\n"
        "4. **Gợi ý tối ưu** (nếu có)."
    ),
}


@dataclass
class QATurn:
    """Một lượt hỏi-đáp thành công trong phiên Follow-up Chat."""

    display_label: str
    user_prompt: str
    answer_md: str
    meta_info: str = ""


class VisionQAService:
    """Quản lý lịch sử hội thoại nhiều lượt (tối đa 6 lượt gần nhất) theo từng ảnh vùng chụp."""

    def __init__(
        self,
        ai_client: MultiProviderAIClient,
        max_turns: int = MAX_HISTORY_TURNS,
    ) -> None:
        self.ai_client = ai_client
        self.max_turns = max(1, max_turns)
        self.turns: list[QATurn] = []
        self.conversation_history: list[dict[str, Any]] = []

    @property
    def turn_count(self) -> int:
        return len(self.turns)

    def reset_history(self) -> None:
        """Xóa toàn bộ lịch sử khi người dùng khoanh vùng ảnh mới."""
        self.turns.clear()
        self.conversation_history.clear()

    def build_worker(self, image_b64: str, prompt: str) -> AIWorkerThread:
        """[F2-01, F2-03] Tạo QThread gọi ai_client.ask_vision kèm ngữ cảnh tối đa 6 lượt gần nhất."""
        recent_history = list(self.conversation_history[-(self.max_turns * 2) :])
        return AIWorkerThread(
            self.ai_client.ask_vision,
            image_b64=image_b64,
            prompt=prompt,
            history=recent_history,
        )

    def record_turn(
        self,
        user_prompt: str,
        response: AIResponse,
        display_label: str = "",
    ) -> None:
        """Ghi lại 1 lượt hỏi-đáp thành công và giữ tối đa `max_turns` lượt gần nhất."""
        if not response.ok:
            return

        label = (display_label or user_prompt).strip()
        meta = f"{response.provider_used} ({response.elapsed_seconds}s)"
        self.turns.append(
            QATurn(
                display_label=label,
                user_prompt=user_prompt,
                answer_md=response.text.strip(),
                meta_info=meta,
            )
        )
        if len(self.turns) > self.max_turns:
            self.turns = self.turns[-self.max_turns :]

        self._sync_conversation_history()

    def _sync_conversation_history(self) -> None:
        """Đồng bộ danh sách messages OpenAI từ danh sách lượt hiện tại."""
        messages: list[dict[str, Any]] = []
        for turn in self.turns[-self.max_turns :]:
            messages.append({"role": "user", "content": turn.user_prompt})
            messages.append({"role": "assistant", "content": turn.answer_md})
        self.conversation_history = messages

    def render_history_markdown(self, trailing_error: str = "") -> str:
        """Kết xuất toàn bộ các lượt hỏi-đáp (tối đa 6 lượt) thành một tài liệu Markdown liền mạch."""
        blocks: list[str] = []
        for idx, turn in enumerate(self.turns, start=1):
            header = f"#### Lượt {idx}: {turn.display_label}"
            if turn.meta_info:
                header += f"\n*{turn.meta_info}*"
            blocks.append(f"{header}\n\n{turn.answer_md}")

        if trailing_error:
            blocks.append(f"#### Lỗi ở lượt vừa gửi\n\n```\n{trailing_error}\n```")

        return "\n\n---\n\n".join(blocks)
