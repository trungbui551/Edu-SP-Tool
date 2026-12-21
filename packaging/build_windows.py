"""Đóng gói Edu-SP-Tool thành bản Windows chạy ngay, không cần cài Python.

Cách dùng (tại thư mục gốc dự án):
    .venv\\Scripts\\python.exe -m pip install pyinstaller
    .venv\\Scripts\\python.exe packaging\\build_windows.py

Kết quả:
    dist\\Edu-SP-Tool\\Edu-SP-Tool.exe        thư mục chạy được
    dist\\Edu-SP-Tool-<phiên bản>-Windows.zip  file nén để gửi cho người khác

Chỉ đóng gói cấu hình mặc định (config/providers.json, không chứa khóa). Khóa API trong
config/user_settings.json và dữ liệu phiên .edusp_session KHÔNG bao giờ được đưa vào gói;
bản đóng gói lưu cài đặt của từng người dùng ở %LOCALAPPDATA%\\Edu-SP-Tool.
"""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "Edu-SP-Tool"
VERSION = "1.0.0"
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"
SEP = ";" if sys.platform == "win32" else ":"


def make_icon() -> Path:
    from PIL import Image

    BUILD_DIR.mkdir(exist_ok=True)
    ico = BUILD_DIR / "edusp.ico"
    logo = Image.open(ROOT / "src" / "shared" / "ui_kit" / "assets" / "logo_mark.png").convert("RGBA")
    side = max(logo.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(logo, ((side - logo.width) // 2, (side - logo.height) // 2))
    square.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def check_no_secrets() -> None:
    providers = json.loads((ROOT / "config" / "providers.json").read_text(encoding="utf-8"))
    for name, cfg in providers.get("providers", {}).items():
        if str(cfg.get("api_key", "")).strip():
            sys.exit(f"Dừng: config/providers.json đang chứa khóa API của '{name}'. Hãy xóa trước khi đóng gói.")


def run_pyinstaller(icon: Path) -> None:
    import PyInstaller.__main__

    ui_kit = ROOT / "src" / "shared" / "ui_kit"
    args = [
        str(ROOT / "main.py"),
        "--name", APP_NAME,
        "--noconfirm",
        "--clean",
        "--windowed",                      # không bật cửa sổ dòng lệnh
        "--onedir",                        # khởi động nhanh, ít bị phần mềm diệt virus nghi ngờ hơn onefile
        "--icon", str(icon),
        "--distpath", str(DIST_DIR),
        "--workpath", str(BUILD_DIR / "pyinstaller"),
        "--specpath", str(BUILD_DIR),
        "--paths", str(ROOT),
        "--add-data", f"{ROOT / 'config' / 'providers.json'}{SEP}config",
        "--add-data", f"{ui_kit / 'theme.qss'}{SEP}src/shared/ui_kit",
        "--add-data", f"{ui_kit / 'assets'}{SEP}src/shared/ui_kit/assets",
        # pynput chọn backend theo hệ điều hành lúc chạy nên PyInstaller không tự thấy
        "--hidden-import", "pynput.keyboard._win32",
        "--hidden-import", "pynput.mouse._win32",
        # Các module Qt nặng mà app không dùng
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtWebEngineWidgets",
        "--exclude-module", "PySide6.QtWebEngineQuick",
        "--exclude-module", "PySide6.Qt3DCore",
        "--exclude-module", "PySide6.QtQuick",
        "--exclude-module", "PySide6.QtQml",
        "--exclude-module", "PySide6.QtMultimedia",
        "--exclude-module", "tkinter",
    ]
    PyInstaller.__main__.run(args)


def make_zip() -> Path:
    app_dir = DIST_DIR / APP_NAME
    leaked = [p for p in app_dir.rglob("*") if p.name in ("user_settings.json", "session.json")]
    if leaked:
        sys.exit(f"Dừng: gói đang chứa dữ liệu cá nhân: {leaked}")
    shutil.copy2(ROOT / "packaging" / "HUONG_DAN_CAI_DAT.txt", app_dir / "HUONG_DAN_CAI_DAT.txt")
    zip_path = DIST_DIR / f"{APP_NAME}-{VERSION}-Windows.zip"
    zip_path.unlink(missing_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for file in sorted(app_dir.rglob("*")):
            if file.is_file():
                zf.write(file, Path(APP_NAME) / file.relative_to(app_dir))
    return zip_path


def main() -> None:
    check_no_secrets()
    icon = make_icon()
    run_pyinstaller(icon)
    zip_path = make_zip()
    size_mb = zip_path.stat().st_size / 1024 / 1024
    print(f"\nXong: {DIST_DIR / APP_NAME / (APP_NAME + '.exe')}")
    print(f"File gửi cho người khác: {zip_path} ({size_mb:.0f} MB)")


if __name__ == "__main__":
    main()
