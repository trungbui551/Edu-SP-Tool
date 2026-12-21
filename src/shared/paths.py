"""Đường dẫn dùng chung: tách tài nguyên chỉ đọc khỏi dữ liệu người dùng.

- Chạy từ mã nguồn: cả hai đều là thư mục dự án (giữ nguyên cách làm cũ).
- Chạy bản đóng gói (PyInstaller): tài nguyên nằm trong thư mục giải nén của app, còn dữ liệu
  người dùng (khóa API, phiên giảng) nằm ở %LOCALAPPDATA%\\Edu-SP-Tool để ghi được kể cả khi app
  được cài vào Program Files, và không bao giờ bị đóng gói kèm khi chia sẻ app.
- Biến môi trường EDUSP_DATA_DIR ghi đè thư mục dữ liệu (dùng khi kiểm thử).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Edu-SP-Tool"
_SOURCE_ROOT = Path(__file__).resolve().parents[2]


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Thư mục chứa tài nguyên đi kèm app (config/providers.json...)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return _SOURCE_ROOT


def data_root() -> Path:
    """Thư mục ghi được cho cài đặt người dùng và dữ liệu phiên giảng."""
    override = os.environ.get("EDUSP_DATA_DIR")
    if override:
        return Path(override)
    if not is_frozen():
        return _SOURCE_ROOT
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_NAME
