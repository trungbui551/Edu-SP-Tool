"""SummaryExporter — Tạo tổng kết và xuất Markdown/PDF cho phiên giảng."""

from __future__ import annotations

from datetime import datetime
import html
import os
from pathlib import Path
import re
import shutil
import sys
from urllib.parse import quote

import markdown
from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QFont, QFontDatabase, QImage, QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrinter

from src.shared.ai_client import AIWorkerThread, MultiProviderAIClient
from src.shared.contracts import SessionItem


class SummaryExporter:
    """Tạo bản tổng kết bài giảng bằng AI và xuất ra .md / .pdf kèm hình ảnh."""

    def __init__(self, ai_client: MultiProviderAIClient) -> None:
        self.ai_client = ai_client

    def build_summary_worker(self, payload: list[dict[str, str]]) -> AIWorkerThread:
        """[F3-03] Chạy AI tổng hợp bài giảng trên luồng nền."""
        return AIWorkerThread(self.ai_client.summarize_session, items=payload)

    @staticmethod
    def _session_datetime() -> str:
        return datetime.now().astimezone().strftime("%d/%m/%Y %H:%M")

    @staticmethod
    def _escape_markdown(value: str) -> str:
        return re.sub(r"([\\`*_{}\[\]()#+.!|>])", r"\\\1", value.replace("\n", " "))

    @staticmethod
    def _pdf_font() -> QFont:
        preferred_families = ("Segoe UI", "Arial", "Noto Sans", "DejaVu Sans", "Liberation Sans")
        installed_families = set(QFontDatabase.families())
        for family in preferred_families:
            if family in installed_families:
                return QFont(family, 10)

        if sys.platform == "win32":
            font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
            candidates = (font_dir / "segoeui.ttf", font_dir / "arial.ttf")
        elif sys.platform == "darwin":
            font_dir = Path("/System/Library/Fonts/Supplemental")
            candidates = (font_dir / "Arial.ttf", font_dir / "Verdana.ttf")
        else:
            candidates = (
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
                Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
            )

        for font_path in candidates:
            if not font_path.is_file():
                continue
            font_id = QFontDatabase.addApplicationFont(str(font_path))
            if font_id >= 0:
                families = QFontDatabase.applicationFontFamilies(font_id)
                if families:
                    return QFont(families[0], 10)

        raise RuntimeError("Không tìm thấy phông chữ Unicode để xuất PDF tiếng Việt.")

    def export_markdown(
        self,
        summary_md: str,
        items: list[SessionItem],
        output_path: Path,
    ) -> Path:
        """Xuất file Markdown UTF-8 và sao chép ảnh vào thư mục tương đối."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        assets_dir = output_path.parent / f"{output_path.stem}_images"
        copied_images: list[tuple[int, SessionItem, str]] = []

        for idx, item in enumerate(items, start=1):
            src = Path(item.image_path) if item.image_path else None
            if src is None or not src.is_file():
                continue
            assets_dir.mkdir(parents=True, exist_ok=True)
            dest_name = f"slide_{idx}_{src.name}"
            shutil.copy2(src, assets_dir / dest_name)
            copied_images.append((idx, item, dest_name))

        sections = [
            f"> **Ngày giờ buổi học:** {self._session_datetime()}\n\n{summary_md.strip()}",
            "## Phụ lục: Các khung hình đã chú thích",
        ]
        copied_by_index = {idx: dest_name for idx, _item, dest_name in copied_images}
        if not items:
            sections.append("Chưa có dấu mốc nào trong phiên.")

        for idx, item in enumerate(items, start=1):
            title = self._escape_markdown(item.title)
            section = f"### {idx}. {title} ({self._escape_markdown(item.created_at)})"
            if item.notes.strip():
                note = "\n".join(f"> {line}" for line in item.notes.splitlines())
                section = f"{section}\n\n> **Ghi chú:**\n{note}"
            dest_name = copied_by_index.get(idx)
            if dest_name:
                relative_path = f"./{quote(assets_dir.name)}/{quote(dest_name)}"
                section = (
                    f"{section}\n\n"
                    f"![{self._escape_markdown(item.title)}]({relative_path})"
                )
            sections.append(section)

        output_path.write_text("\n\n".join(sections).rstrip() + "\n", encoding="utf-8")
        return output_path

    def export_pdf(
        self,
        summary_md: str,
        items: list[SessionItem],
        output_path: Path,
    ) -> Path:
        """Xuất PDF A4 có tiếng Việt bằng QTextDocument và QPrinter."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        html_body = markdown.markdown(summary_md, extensions=["fenced_code", "tables"])

        images_html_parts: list[str] = []
        for idx, item in enumerate(items, start=1):
            title = html.escape(item.title)
            created_at = html.escape(item.created_at)
            src = Path(item.image_path) if item.image_path else None
            img_tag = ""
            if src is not None and src.is_file():
                image = QImage(str(src))
                if not image.isNull():
                    scale = min(640 / image.width(), 360 / image.height(), 1.0)
                    display_width = max(1, round(image.width() * scale))
                    img_tag = (
                        f'<p align="center"><img src="{html.escape(src.resolve().as_uri(), quote=True)}" '
                        f'width="{display_width}" /></p>'
                    )

            note_html = ""
            if item.notes.strip():
                note_html = f"<p><i>Ghi chú: {html.escape(item.notes)}</i></p>"
            images_html_parts.append(
                f"<h3>{idx}. {title} ({created_at})</h3>{note_html}{img_tag}"
            )

        session_date = html.escape(self._session_datetime())
        pdf_font = self._pdf_font()
        font_family = html.escape(pdf_font.family(), quote=True)
        appendix_html = "".join(images_html_parts) or "<p>Không có dấu mốc hoặc ảnh đính kèm.</p>"
        full_html = f"""<!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8" />
            <style>
                body {{ font-family: '{font_family}', sans-serif;
                       color: #0E133D; line-height: 1.45; font-size: 10pt; }}
                h1 {{ color: #0B1048; border-bottom: 2px solid #3E4BF5;
                      padding-bottom: 7px; font-size: 19pt; }}
                h2 {{ color: #2838C5; margin-top: 18px; font-size: 14pt; }}
                h3 {{ color: #141B54; margin-top: 14px; font-size: 11pt; }}
                p, li {{ color: #20264F; }}
                code, pre {{ background: #EEF2FA; color: #242E9C;
                             font-family: Consolas, 'DejaVu Sans Mono', monospace; }}
                blockquote {{ border-left: 3px solid #3E4BF5; padding: 5px 10px;
                              color: #364073; margin-left: 0; background: #F4F6FB; }}
                table {{ border-collapse: collapse; width: 100%; }}
                th {{ background: #0B1048; color: #FFFFFF; }}
                td, th {{ border: 1px solid #C5CEE8; padding: 5px; }}
                .session-date {{ color: #364073; font-size: 9pt; }}
            </style>
        </head>
        <body>
            <p class="session-date">Ngày giờ buổi học: {session_date}</p>
            {html_body}
            <hr />
            <h2>Phụ lục: Khung hình bài giảng đã lưu</h2>
            {appendix_html}
        </body>
        </html>
        """

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageMargins(
            QMarginsF(18, 18, 18, 18),
            QPageLayout.Unit.Millimeter,
        )
        printer.setOutputFileName(str(output_path))

        doc = QTextDocument()
        doc.setDefaultFont(pdf_font)
        doc.setHtml(full_html)
        doc.setPageSize(printer.pageRect(QPrinter.Unit.Point).size())
        doc.print_(printer)
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise RuntimeError("Không thể tạo file PDF.")
        return output_path
