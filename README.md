# Edu-SP-Tool — Ứng dụng Desktop Vẽ Chú Thích Màn Hình Tích Hợp AI

Ứng dụng Desktop đa nền tảng (**Windows / macOS / Linux**) viết bằng **Python + PySide6**, xây dựng theo mô hình **Prototype-First & Kiến trúc Plugin độc lập** cho nhóm 4 sinh viên.

## 1. Cài đặt môi trường nhanh

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

## 2. Các lệnh chạy quan trọng

| Mục đích | Lệnh chạy (từ thư mục gốc `Edu-SP-Tool/`) |
| :--- | :--- |
| **Xem toàn bộ Prototype giao diện mẫu** (Nhóm trưởng duyệt với nhóm) | `python -m prototypes.ui_showcase` |
| **Chạy ứng dụng hoàn chỉnh** (App Shell + cả 3 chức năng) | `python main.py` |
| **Chạy độc lập Gói 1 — Vẽ chú thích** (Thành viên 1) | `python -m src.features.f1_drawing_overlay.standalone` |
| **Chạy độc lập Gói 2 — AI Q&A & OCR** (Thành viên 2) | `python -m src.features.f2_ai_assistant.standalone` |
| **Chạy độc lập Gói 3 — Tổng kết PDF & Cài đặt** (Thành viên 3) | `python -m src.features.f3_session_summary.standalone` |

## 3. Quy tắc làm việc song song (Không xung đột Git)

- **Nhóm trưởng** quản lý `src/shared/`, `prototypes/`, `main.py`, `app_registry.py`, `config/providers.json`.
- **Thành viên 1** chỉ chỉnh sửa trong `src/features/f1_drawing_overlay/` (nhánh `feat/f1-drawing`).
- **Thành viên 2** chỉ chỉnh sửa trong `src/features/f2_ai_assistant/` (nhánh `feat/f2-ai-assistant`).
- **Thành viên 3** chỉ chỉnh sửa trong `src/features/f3_session_summary/` (nhánh `feat/f3-session-export`).
- **Không `import` chéo** giữa `f1`, `f2`, `f3`; giao tiếp qua `EventBus` trong `src/shared/contracts.py`.

## 4. Cấu hình AI API miễn phí (Thay thế Gemini)

Mặc định ứng dụng bật sẵn **Mock Mode** (`"mock_mode": true` trong `config/providers.json`) để chạy thử và kiểm thử UI ngay mà không cần mạng hay API Key.

Để dùng AI thật (tự động fallback **Groq → GitHub Models → OpenRouter**):
1. Mở nút **⚙️ Cài đặt** ngay trong ứng dụng.
2. Dán ít nhất 1 API Key miễn phí (`GROQ_API_KEY`, `GITHUB_TOKEN`, hoặc `OPENROUTER_API_KEY`).
3. Bỏ tích **Bật chế độ Demo / Mock Mode** và bấm **Lưu cài đặt** *(file `config/user_settings.json` đã được đưa vào `.gitignore` để không lộ khóa API lên Git)*.

## 5. Lưu ý đa nền tảng
- **Linux (Wayland):** `main.py` tự ưu tiên `QT_QPA_PLATFORM=xcb` để lớp phủ trong suốt & xuyên chuột hoạt động ổn định.
- **macOS:** Cấp quyền *Screen Recording* cho Terminal / Python trong *System Settings → Privacy & Security*.
