"""Multi-Provider Vision AI Client (OpenAI-compatible) thay thế Gemini.

Hỗ trợ tự động chuyển đổi dự phòng (Fallback):
  Groq Vision -> GitHub Models -> OpenRouter Free
Tích hợp sẵn MOCK_MODE để chạy Prototype & bảo vệ không lo mất mạng.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import time
from typing import Any, Callable, Optional

from PySide6.QtCore import QThread, Signal
from src.shared.paths import data_root, resource_root


@dataclass
class AIResponse:
    """Kết quả trả về chuẩn hóa cho mọi tác vụ AI."""

    text: str
    provider_used: str
    model_used: str
    elapsed_seconds: float
    is_mock: bool = False
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


class AIWorkerThread(QThread):
    """Luồng chạy nền giúp gọi AI Vision không làm đơ giao diện PySide6."""

    finished_response = Signal(object)  # AIResponse

    def __init__(self, fn: Callable[..., AIResponse], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            res = self._fn(*self._args, **self._kwargs)
        except Exception as exc:  # pragma: no cover - safety net for UI thread
            res = AIResponse(
                text="",
                provider_used="error",
                model_used="",
                elapsed_seconds=0.0,
                error=f"Lỗi không mong muốn: {exc}",
            )
        self.finished_response.emit(res)


class MultiProviderAIClient:
    """Client thống nhất gọi các API Vision miễn phí theo chuẩn OpenAI SDK."""

    def __init__(self, project_root: Optional[Path] = None) -> None:
        self.project_root = project_root or data_root()
        # providers.json là cấu hình mặc định đi kèm app (chỉ đọc); user_settings.json là của người dùng
        bundled_config = resource_root() / "config" / "providers.json"
        local_config = self.project_root / "config" / "providers.json"
        self.default_config_path = local_config if local_config.exists() else bundled_config
        self.user_settings_path = self.project_root / "config" / "user_settings.json"
        self.config: dict[str, Any] = {}
        self.reload_config()

    def reload_config(self) -> None:
        """Tải cấu hình mặc định và ghi đè bằng cấu hình cá nhân của người dùng (nếu có)."""
        if self.default_config_path.exists():
            self.config = json.loads(self.default_config_path.read_text(encoding="utf-8"))
        else:
            self.config = {"default_provider": "groq", "mock_mode": True, "timeout_seconds": 15, "providers": {}}

        if self.user_settings_path.exists():
            try:
                user_cfg = json.loads(self.user_settings_path.read_text(encoding="utf-8"))
                self._merge_user_config(user_cfg)
            except Exception:
                pass

    def _merge_user_config(self, user_cfg: dict[str, Any]) -> None:
        for key in ("default_provider", "mock_mode", "timeout_seconds"):
            if key in user_cfg:
                self.config[key] = user_cfg[key]
        if isinstance(user_cfg.get("providers"), dict):
            for name, pdata in user_cfg["providers"].items():
                if name in self.config.setdefault("providers", {}):
                    self.config["providers"][name].update(pdata)
                else:
                    self.config["providers"][name] = pdata

    def save_user_config(self, user_cfg: dict[str, Any]) -> None:
        """Lưu cài đặt người dùng ra config/user_settings.json và nạp lại ngay."""
        self.user_settings_path.parent.mkdir(parents=True, exist_ok=True)
        self.user_settings_path.write_text(
            json.dumps(user_cfg, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self.reload_config()

    @property
    def mock_mode(self) -> bool:
        return bool(self.config.get("mock_mode", True))

    def _ordered_providers(self) -> list[tuple[str, dict[str, Any]]]:
        providers: dict[str, dict[str, Any]] = self.config.get("providers", {})
        preferred = self.config.get("default_provider", "groq")
        ordered: list[tuple[str, dict[str, Any]]] = []
        if preferred in providers:
            ordered.append((preferred, providers[preferred]))
        for name, cfg in providers.items():
            if name != preferred:
                ordered.append((name, cfg))
        return ordered

    def _resolve_api_key(self, provider_cfg: dict[str, Any]) -> str:
        direct_key = (provider_cfg.get("api_key") or "").strip()
        if direct_key:
            return direct_key
        env_key = provider_cfg.get("env_key", "")
        return os.environ.get(env_key, "").strip() if env_key else ""

    def _call_openai_compatible(self, messages: list[dict[str, Any]]) -> AIResponse:
        from openai import OpenAI

        timeout = float(self.config.get("timeout_seconds", 15))
        errors: list[str] = []

        for provider_name, cfg in self._ordered_providers():
            api_key = self._resolve_api_key(cfg)
            if not api_key:
                errors.append(f"{provider_name}: chưa cấu hình API key")
                continue

            start = time.perf_counter()
            try:
                client = OpenAI(
                    api_key=api_key,
                    base_url=cfg["base_url"],
                    timeout=timeout,
                )
                completion = client.chat.completions.create(
                    model=cfg["model"],
                    messages=messages,
                    temperature=0.3,
                    max_tokens=1024,
                )
                content = completion.choices[0].message.content or ""
                return AIResponse(
                    text=content.strip(),
                    provider_used=cfg.get("label", provider_name),
                    model_used=cfg["model"],
                    elapsed_seconds=round(time.perf_counter() - start, 2),
                    is_mock=False,
                )
            except Exception as exc:
                errors.append(f"{provider_name}: {exc}")

        detail = "\n- ".join(errors) if errors else "Không có provider khả dụng."
        return AIResponse(
            text="",
            provider_used="none",
            model_used="",
            elapsed_seconds=0.0,
            error=(
                "Không gọi được AI Vision API. Vui lòng nhập API key trong Cài đặt "
                "hoặc bật chế độ Demo/Mock Mode.\nChi tiết:\n- " + detail
            ),
        )

    def ask_vision(
        self,
        image_b64: str,
        prompt: str,
        history: Optional[list[dict[str, Any]]] = None,
    ) -> AIResponse:
        """Gửi ảnh chụp vùng màn hình + câu hỏi tới AI Vision (hỗ trợ follow-up)."""
        if self.mock_mode:
            time.sleep(0.6)
            return AIResponse(
                text=(
                    "### Kết quả phân tích (Chế độ Prototype / Mock)\n\n"
                    f"**Yêu cầu đã nhận:** {prompt}\n\n"
                    "- **Ý chính 1:** Vùng màn hình bạn khoanh chứa nội dung bài giảng cần làm rõ.\n"
                    "- **Ý chính 2:** Có thể giải thích trực quan theo từng bước cho sinh viên dễ theo dõi.\n"
                    "- **Gợi ý giảng dạy:** Hãy đặt một câu hỏi nhanh để kiểm tra mức độ hiểu bài của lớp.\n\n"
                    "> *Tắt Mock Mode và nhập API Key (Groq / GitHub Models / OpenRouter) trong Cài đặt để gọi AI thật.*"
                ),
                provider_used="Demo / Mock Mode",
                model_used="mock-vision-v1",
                elapsed_seconds=0.6,
                is_mock=True,
            )

        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    "Bạn là trợ lý giảng dạy thông minh tích hợp trong ứng dụng thuyết trình. "
                    "Trả lời bằng tiếng Việt ngắn gọn, rõ ràng, định dạng Markdown dễ đọc trên màn hình chiếu. "
                    "Khi viết công thức toán, KHÔNG dùng LaTeX hay dấu $; hãy viết bằng ký hiệu Unicode dễ đọc, ví dụ x², x³, √(b² − 4ac), a/b, ±, ≤, ≥, ≠, ≈, ⇒, π, Δ, x₁, x₂."
                ),
            }
        ]
        if history:
            messages.extend(history)

        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                    },
                ],
            }
        )
        return self._call_openai_compatible(messages)

    def ocr_handwriting(self, image_b64: str) -> AIResponse:
        """Nhận diện chữ viết tay / công thức trên vùng màn hình thành văn bản sạch."""
        if self.mock_mode:
            time.sleep(0.5)
            return AIResponse(
                text="E = m·c²  |  Độ phức tạp thuật toán: O(n log n)",
                provider_used="Demo / Mock Mode",
                model_used="mock-ocr-v1",
                elapsed_seconds=0.5,
                is_mock=True,
            )

        prompt = (
            "Hãy đọc chính xác toàn bộ chữ viết tay, văn bản hoặc công thức toán học trong ảnh. "
            "Chỉ trả về nội dung đã chuẩn hóa sạch sẽ (dùng ký tự Unicode toán học như ², √, ∑, → nếu có), "
            "không thêm lời giải thích thừa."
        )
        return self.ask_vision(image_b64=image_b64, prompt=prompt)

    def analyze_formula_and_graph(self, image_b64: str) -> AIResponse:
        """Phân tích công thức/phương trình và trả về JSON/Markdown kèm biểu thức vẽ đồ thị y = f(x)."""
        if self.mock_mode:
            time.sleep(0.55)
            return AIResponse(
                text=(
                    "EXPRESSION: x**2 - 4*x + 3\n"
                    "X_RANGE: -1, 5\n"
                    "---\n"
                    "### Phân tích phương trình bậc hai: `y = x² - 4x + 3`\n\n"
                    "- **Dạng đồ thị:** Parabol quay bề lõm lên trên vì hệ số `a = 1 > 0`.\n"
                    "- **Đỉnh cực tiểu:** `I(2, -1)` tại `x = -b / (2a) = 2`.\n"
                    "- **Giao trục hoành (nghiệm):** `x = 1` và `x = 3` (từ `(x - 1)(x - 3) = 0`).\n"
                    "- **Giao trục tung:** `(0, 3)`.\n\n"
                    "Bạn có thể sửa trực tiếp biểu thức phía trên để vẽ hàm khác hoặc bấm **Dán đồ thị lên màn hình** khi đang giảng."
                ),
                provider_used="Demo / Mock Mode",
                model_used="mock-math-v1",
                elapsed_seconds=0.55,
                is_mock=True,
            )

        prompt = (
            "Hãy đọc công thức toán học, phương trình hoặc biểu thức viết tay trong vùng ảnh này. "
            "Trả lời theo đúng định dạng 2 phần sau:\n"
            "Dòng 1: EXPRESSION: <biểu thức Python hợp lệ theo biến x dùng sin, cos, tan, exp, log, sqrt, abs, pi, ** — VD: x**2 - 4*x + 3; nếu không vẽ được đồ thị 2D thì ghi NONE>\n"
            "Dòng 2: X_RANGE: <xmin>, <xmax> (ví dụ: -6, 6)\n"
            "Dòng 3: ---\n"
            "Từ dòng 4 trở đi: Chú thích ngắn gọn bằng tiếng Việt (Markdown) giải thích ý nghĩa công thức, "
            "các đại lượng/biến số, cực trị hoặc cách giải nhanh cho cả người dạy và người học. "
            "Khi viết công thức toán, KHÔNG dùng LaTeX hay dấu $; hãy viết bằng ký hiệu Unicode dễ đọc, ví dụ x², x³, √(b² − 4ac), a/b, ±, ≤, ≥, ≠, ≈, ⇒, π, Δ, x₁, x₂ (riêng dòng EXPRESSION vẫn viết biểu thức Python như hướng dẫn ở trên)."
        )
        return self.ask_vision(image_b64=image_b64, prompt=prompt)

    def summarize_session(self, items: list[dict[str, str]]) -> AIResponse:
        """Tổng hợp toàn bộ các dấu mốc đã lưu trong phiên giảng thành bản tóm tắt Markdown."""
        if self.mock_mode:
            time.sleep(0.7)
            bullet_lines = "\n".join(
                f"- **{item.get('title', 'Dấu mốc')}**: {item.get('notes') or 'Đã ghi nhận nội dung trọng tâm trên slide.'}"
                for item in items
            ) or "- Chưa có dấu mốc nào — đây là bản tóm tắt mẫu."
            return AIResponse(
                text=(
                    "# Tổng kết Bài giảng (Edu-SP-Tool)\n\n"
                    "## 1. Các nội dung trọng tâm đã trình bày\n"
                    f"{bullet_lines}\n\n"
                    "## 2. Điểm cần ghi nhớ\n"
                    "- Hiểu rõ luồng hoạt động cốt lõi của kiến trúc hệ thống.\n"
                    "- Ôn lại các ví dụ minh họa đã chú thích trực tiếp trên slide.\n\n"
                    "## 3. Câu hỏi ôn tập nhanh\n"
                    "1. Vì sao nên tách các chức năng thành các module độc lập?\n"
                    "2. Khi nào cần chuyển đổi giữa chế độ vẽ và chế độ xuyên chuột?\n"
                ),
                provider_used="Demo / Mock Mode",
                model_used="mock-summary-v1",
                elapsed_seconds=0.7,
                is_mock=True,
            )

        digest = "\n\n".join(
            f"### Mục {idx + 1}: {item.get('title', 'Slide')}\n"
            f"- Ghi chú giảng viên: {item.get('notes', '(không có)')}\n"
            f"- Nội dung AI đã phân tích: {item.get('content_md', '(không có)')}"
            for idx, item in enumerate(items)
        )
        messages = [
            {
                "role": "system",
                "content": (
                    "Bạn là trợ lý tổng hợp tài liệu bài giảng. Hãy viết bản tổng kết bằng tiếng Việt "
                    "định dạng Markdown sạch đẹp gồm: Tiêu đề, Ý chính từng phần, Điểm cần ghi nhớ, "
                    "và 3 câu hỏi ôn tập cho sinh viên. "
                    "Khi viết công thức toán, KHÔNG dùng LaTeX hay dấu $; hãy viết bằng ký hiệu Unicode dễ đọc, ví dụ x², x³, √(b² − 4ac), a/b, ±, ≤, ≥, ≠, ≈, ⇒, π, Δ, x₁, x₂."
                ),
            },
            {"role": "user", "content": f"Hãy tổng kết buổi giảng dựa trên các dấu mốc sau:\n\n{digest}"},
        ]
        return self._call_openai_compatible(messages)
