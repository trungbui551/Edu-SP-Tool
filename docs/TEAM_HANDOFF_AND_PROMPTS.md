# Hướng dẫn Bàn giao & Bộ Prompt Triển khai cho 3 Thành viên (Edu-SP-Tool)

Tài liệu này nằm trực tiếp trong kho mã nguồn để 3 thành viên đọc ngay sau khi clone dự án và chuyển sang nhánh của mình.

## 1. Quy chuẩn Bắt buộc (Không phá vỡ kiến trúc & giao diện)

1. **Công nghệ khóa cứng:** `Python 3.11+`, `PySide6`, `Pillow`, `openai`, `markdown`, `pynput`. Không cài thêm `PyQt5/PyQt6`, `Tkinter`, `matplotlib`, `numpy`, `WeasyPrint`.
2. **Giao diện khóa cứng (`Blue & White High-Contrast`):** Đọc `docs/design_philosophy.md`. Mọi popup kế thừa `FloatingCardWindow` / `FloatingDockBar` từ `src/shared/ui_kit/`, icon dùng `svg_icon()` từ `src/shared/ui_kit/icons.py`. Không dùng emoji trên nút bấm hay tiêu đề.
3. **Ranh giới thư mục & nhánh Git:**
   - Thành viên 1: nhánh `feat/f1-drawing` → chỉ sửa trong `src/features/f1_drawing_overlay/`
   - Thành viên 2: nhánh `feat/f2-ai-assistant` → chỉ sửa trong `src/features/f2_ai_assistant/`
   - Thành viên 3: nhánh `feat/f3-session-export` → chỉ sửa trong `src/features/f3_session_summary/`
   - **Không** sửa `src/shared/`, `main.py`, `app_registry.py` và **không** `import` chéo giữa `f1`, `f2`, `f3`.
4. **Kênh giao tiếp duy nhất giữa 3 gói (`EventBus` trong `src/shared/contracts.py`):**
   - `canvas_stamp_text(text, rect)` (`f2` → `f1`)
   - `canvas_stamp_pixmap(pixmap, rect)` (`f2` → `f1`)
   - `session_add_item(SessionItem)` (`f2` → `f3`)

---

## 2. Lệnh tự chạy & kiểm thử độc lập từng gói

```bash
# Thành viên 1 (Gói 1 - Vẽ chú thích):
python -m src.features.f1_drawing_overlay.standalone

# Thành viên 2 (Gói 2 - Hỏi AI, Công thức & Đồ thị, OCR):
python -m src.features.f2_ai_assistant.standalone

# Thành viên 3 (Gói 3 - Phiên giảng, Tổng kết PDF & Cài đặt):
python -m src.features.f3_session_summary.standalone

# Chạy toàn bộ ứng dụng (Thanh dọc mép phải + Phím tắt toàn cục):
python main.py
```

---

## 3. Bộ Prompt Đề Xuất (Copy-Paste trực tiếp cho AI hỗ trợ code)

### Prompt — Thành viên 1 (`feat/f1-drawing`)

```text
Bạn là lập trình viên Python/PySide6 đang triển khai Gói 1 (f1_drawing_overlay) cho dự án desktop đa nền tảng Edu-SP-Tool.

BỐI CẢNH & RÀNG BUỘC BẮT BUỘC:
1. Chỉ được phép chỉnh sửa các file bên trong thư mục `src/features/f1_drawing_overlay/` (`drawing_engine.py`, `ui_prototype.py`, `plugin.py`, `standalone.py`).
2. KHÔNG sửa bất kỳ file nào trong `src/shared/`, `main.py`, `app_registry.py` và KHÔNG import từ `f2_ai_assistant` hay `f3_session_summary`.
3. Tech-stack khóa cứng: chỉ dùng Python chuẩn + PySide6 (không cài thêm thư viện ngoài).
4. Giữ nguyên phong cách giao diện "Blue & White High-Contrast" (đọc `docs/design_philosophy.md`), sử dụng icon SVG từ `src/shared/ui_kit/icons.py` (`svg_icon`), tuyệt đối KHÔNG thêm emoji vào giao diện.

NHIỆM VỤ CẦN TRIỂN KHAI HOÀN CHỈNH:
- Đọc kỹ 4 file hiện có trong `src/features/f1_drawing_overlay/` và `src/shared/contracts.py`.
- [F1-01] Hoàn thiện chế độ Vẽ <-> Xuyên chuột (`set_click_through`) ổn định trên Windows/macOS/Linux X11, đảm bảo thanh công cụ vẽ phụ luôn thao tác được khi lớp phủ đang xuyên chuột.
- [F1-02] Nâng cấp `DrawingEngine` vẽ bút tự do và bút dạ quang mượt bằng `QPainterPath`; cài đặt công cụ Tẩy (`ToolType.ERASER`) xóa đúng nét vẽ/hình/khung chữ mà con trỏ rê qua (tính khoảng cách hình học) và cho phép Undo lại thao tác xóa.
- [F1-03] Cài đặt:
  + Bút Laser (`ToolType.LASER`): nét đỏ sáng `#E0314B` tự động mờ dần và biến mất sau 1.5 giây bằng `QTimer` (tự dừng timer khi không có nét laser hoặc khi đóng lớp phủ).
  + Mũi tên (`ToolType.ARROW`): vẽ thân và 2 cánh đầu mũi tên cân đối có preview live khi kéo chuột.
  + Công cụ Văn bản (`ToolType.TEXT`): click lên màn hình mở ô nhập chữ gọn tại chỗ (`Enter` xác nhận, `Esc` hủy) rồi lưu vào Undo stack.
- [F1-04] Đảm bảo Undo (`Ctrl+Z`), Redo (`Ctrl+Y`), Clear All, và chuyển nền Trong suốt / Bảng trắng / Bảng đen hoạt động mượt với mọi loại thao tác.
- [F1-05] Hoàn thiện nhận dán chữ (`canvas_stamp_text`) và dán ảnh đồ thị (`canvas_stamp_pixmap`) từ EventBus: tự căn chỉnh không tràn mép màn hình, giữ sắc nét và cho phép Undo/xóa. Cập nhật `standalone.py` có đủ nút test cả Stamp Text lẫn Stamp Đồ thị.

SAU KHI CODE XONG:
Hãy chạy kiểm thử bằng `python -m src.features.f1_drawing_overlay.standalone` và xác nhận không có lỗi runtime hay cảnh báo Qt.
```

### Prompt — Thành viên 2 (`feat/f2-ai-assistant`)

```text
Bạn là lập trình viên Python/PySide6 đang triển khai Gói 2 (f2_ai_assistant) cho dự án desktop đa nền tảng Edu-SP-Tool.

BỐI CẢNH & RÀNG BUỘC BẮT BUỘC:
1. Chỉ được phép chỉnh sửa các file bên trong thư mục `src/features/f2_ai_assistant/` (`ui_prototype.py`, `qa_service.py`, `ocr_service.py`, `math_graph_service.py`, `plugin.py`, `standalone.py`).
2. KHÔNG sửa bất kỳ file nào trong `src/shared/`, `main.py`, `app_registry.py` và KHÔNG import từ `f1_drawing_overlay` hay `f3_session_summary`.
3. Tech-stack khóa cứng: chỉ dùng Python chuẩn + PySide6 + Pillow + `MultiProviderAIClient`/`AIWorkerThread` có sẵn trong `src/shared/ai_client.py`. KHÔNG cài thêm matplotlib hay numpy.
4. Giữ nguyên phong cách giao diện "Blue & White High-Contrast" (đọc `docs/design_philosophy.md`), dùng `FloatingCardWindow`, `MarkdownResultView`, `RegionSnipOverlay` và `svg_icon()` từ `src/shared/ui_kit/`. Tuyệt đối KHÔNG dùng emoji trên nút bấm/tiêu đề (tuân thủ `.agents/skills/no-ai-slop/SKILL.md`).

NHIỆM VỤ CẦN TRIỂN KHAI HOÀN CHỈNH:
- Đọc kỹ toàn bộ file hiện có trong `src/features/f2_ai_assistant/`, `src/shared/contracts.py` và `src/shared/ai_client.py`.
- [F2-01] Căn vị trí popup xuất hiện ngay sát cạnh vùng vừa khoanh (không che nội dung gốc và không tràn mép màn hình) cho cả `VisionQAWindow`, `FormulaGraphWindow` và `HandwritingOCRWindow`. Khóa các nút gọi AI khi `AIWorkerThread` đang chạy để chống bấm trùng.
- [F2-02 & F2-03] Nâng cấp `VisionQAService` & `VisionQAWindow`: tinh chỉnh 3 prompt nhanh (Giải thích, Dịch tiếng Việt, Phân tích code) và hiển thị đầy đủ lịch sử hỏi-đáp nhiều lượt (Follow-up Chat) trong `MarkdownResultView` (giới hạn 6 lượt gần nhất) mà không xóa mất lượt trả lời trước.
- [F2-04] Hoàn thiện nút "Ghim vào buổi học" trên cả `VisionQAWindow` và `FormulaGraphWindow` phát `session_add_item(SessionItem)` kèm ảnh PNG đã lưu, chống ghim trùng 2 lần cho cùng một kết quả.
- [F2-05] Nâng cấp `HandwritingOCRService`: tiền xử lý ảnh bằng Pillow (tăng độ tương phản nét viết tay nhẹ) trước khi gửi AI, tinh chỉnh prompt OCR tiếng Việt & công thức toán, áp dụng cỡ chữ người dùng chọn.
- [F2-06] Nâng cấp `math_graph_service.py` & `FormulaGraphWindow`:
  + Cho phép `safe_eval_math` tự chuẩn hóa cú pháp tự nhiên (VD: `2x^2 - 4x + 3` -> `2*x**2 - 4*x + 3`, `2sin(x)` -> `2*sin(x)`).
  + Bổ sung 2 ô nhập nhanh khoảng `x_min`, `x_max` (và nút thu phóng nhanh) trên `FormulaGraphWindow`.
  + Hiển thị nhãn tọa độ nhỏ ngay cạnh các điểm nghiệm (giao trục Ox) và điểm cực trị trên `MathPlotWidget`.
  + Đảm bảo nút "Dán đồ thị lên màn hình" xuất ảnh sắc nét và phát `canvas_stamp_pixmap`.
- [F2-07] Cập nhật `standalone.py` để test độc lập cả 3 luồng (Hỏi AI, Công thức & Đồ thị, OCR) bao gồm preview cửa sổ ảnh nổi khi bấm "Dán đồ thị lên màn hình".

SAU KHI CODE XONG:
Hãy chạy kiểm thử với `python -m src.features.f2_ai_assistant.standalone` (cả ở Mock Mode lẫn thử nghiệm biểu thức toán phức tạp) và xác nhận không có lỗi.
```

### Prompt — Thành viên 3 (`feat/f3-session-export`)

```text
Bạn là lập trình viên Python/PySide6 đang triển khai Gói 3 (f3_session_summary) cho dự án desktop đa nền tảng Edu-SP-Tool.

BỐI CẢNH & RÀNG BUỘC BẮT BUỘC:
1. Chỉ được phép chỉnh sửa các file bên trong thư mục `src/features/f3_session_summary/` (`ui_prototype.py`, `session_store.py`, `summary_exporter.py`, `settings_manager.py`, `plugin.py`, `standalone.py`).
2. KHÔNG sửa bất kỳ file nào trong `src/shared/`, `main.py`, `app_registry.py` và KHÔNG import từ `f1_drawing_overlay` hay `f2_ai_assistant`.
3. Tech-stack khóa cứng: chỉ dùng Python chuẩn + PySide6 (`QTextDocument`, `QPrinter`) + `markdown` + `MultiProviderAIClient` có sẵn trong `src/shared/ai_client.py`. KHÔNG cài WeasyPrint hay thư viện xuất PDF ngoài.
4. Giữ nguyên phong cách giao diện "Blue & White High-Contrast" (đọc `docs/design_philosophy.md`), dùng `FloatingCardWindow`, `MarkdownResultView`, `RegionSnipOverlay` và `svg_icon()` từ `src/shared/ui_kit/`. Tuyệt đối KHÔNG dùng emoji trên nút bấm/tiêu đề (tuân thủ `.agents/skills/no-ai-slop/SKILL.md`).

NHIỆM VỤ CẦN TRIỂN KHAI HOÀN CHỈNH:
- Đọc kỹ toàn bộ file hiện có trong `src/features/f3_session_summary/`, `src/shared/contracts.py` và `src/shared/ai_client.py`.
- [F3-01 & F3-02] Nâng cấp `SessionStore` & `SessionSummaryWindow`:
  + Tự động lưu và khôi phục danh sách `SessionItem` từ file `.edusp_session/session.json` khi đóng/mở app.
  + Hiển thị ảnh thumbnail thu nhỏ cho từng mục trong `QListWidget` (nếu mục có ảnh tồn tại), chống lưu trùng `item_id` khi nhận từ `EventBus.session_add_item`, và thêm nút "Xóa toàn bộ phiên" có hộp thoại xác nhận.
- [F3-03] Hoàn thiện luồng "Tạo bản tổng kết bài giảng": khóa nút khi `AIWorkerThread` đang chạy; cảnh báo lịch sự nếu chưa có dấu mốc nào.
- [F3-04] Hoàn thiện `SummaryExporter` xuất `.md` (kèm thư mục ảnh đường dẫn tương đối chuẩn) và `.pdf` chuẩn A4 UTF-8 tiếng Việt theo bảng màu Blue & White (thêm ngày giờ buổi học, ảnh căn giữa gọn không tràn lề, không lỗi khi có mục không đính kèm ảnh).
- [F3-05] Nâng cấp `SettingsWindow` & `SettingsManager`:
  + Thêm nút Hiện/Ẩn cho từng ô nhập API Key (`Groq`, `GitHub Models`, `OpenRouter`).
  + Thêm nút "Kiểm tra kết nối" chạy nền bằng `QThread` xác nhận khóa API hiện tại hoạt động hay báo lỗi cụ thể.
  + Thêm khu vực hiển thị nhanh bảng 5 phím tắt toàn cục (`Ctrl+Shift+D/A/G/O/S`) để người dùng dễ tra cứu.
- [F3-06] Hoàn thiện chế độ Demo ngoại tuyến đảm bảo hoạt động ổn định 100% khi máy không có kết nối Internet.

SAU KHI CODE XONG:
Hãy chạy kiểm thử bằng `python -m src.features.f3_session_summary.standalone`, tự chụp/nạp 2 dấu mốc, tạo tổng kết AI và xuất thử cả file `.md` lẫn `.pdf` để xác nhận mở đọc đẹp không lỗi font tiếng Việt.
```
