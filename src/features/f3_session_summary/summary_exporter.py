"""SummaryExporter — Khung gọi AI Tổng kết & xuất Markdown/PDF cho Thành viên 3.

Mã đầu mục công việc liên quan: F3-03, F3-04.
"""

from __future__ import annotations

from pathlib import Path
import shutil

import markdown
from PySide6.QtGui import QTextDocument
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

    def export_markdown(
        self,
        summary_md: str,
        items: list[SessionItem],
        output_path: Path,
    ) -> Path:
        """[F3-04] Xuất file Markdown (.md) kèm thư mục ảnh các dấu mốc."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        assets_dir = output_path.parent / f"{output_path.stem}_images"

        sections = [summary_md.strip(), "\n\n---\n\n## Phụ lục: Các khung hình đã chú thích\n"]
        if items:
            assets_dir.mkdir(parents=True, exist_ok=True)
            for idx, item in enumerate(items, start=1):
                src = Path(item.image_path) if item.image_path else None
                img_md = ""
                if src is not None and src.is_file():
                    dest_name = f"slide_{idx}_{src.name}"
                    shutil.copy2(src, assets_dir / dest_name)
                    img_md = f"\n\n![{item.title}](./{assets_dir.name}/{dest_name})\n"
                note_line = f"\n> **Ghi chú:** {item.notes}\n" if item.notes.strip() else ""
                sections.append(f"### {idx}. {item.title} ({item.created_at}){note_line}{img_md}")

        output_path.write_text("\n".join(sections), encoding="utf-8")
        return output_path

    def export_pdf(
        self,
        summary_md: str,
        items: list[SessionItem],
        output_path: Path,
    ) -> Path:
        """[F3-04] Xuất file PDF chuẩn UTF-8 tiếng Việt bằng QTextDocument + QPrinter (PySide6)."""
        # TODO [F3-04]: TV 3 có thể tinh chỉnh thêm CSS trang in (header/footer, cỡ ảnh, ngắt trang)
        html_body = markdown.markdown(summary_md, extensions=["fenced_code", "tables"])

        images_html_parts: list[str] = []
        for idx, item in enumerate(items, start=1):
            src = Path(item.image_path) if item.image_path else None
            img_tag = ""
            if src is not None and src.is_file():
                img_uri = src.resolve().as_uri()
                img_tag = f'<p><img src="{img_uri}" width="520" /></p>'
            note_html = f"<p><i>Ghi chú: {item.notes}</i></p>" if item.notes.strip() else ""
            images_html_parts.append(f"<h3>{idx}. {item.title} ({item.created_at})</h3>{note_html}{img_tag}")

        full_html = f"""
        <html>
        <head>
            <meta charset="utf-8" />
            <style>
                body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0F144A; line-height: 1.6; margin: 24px; }}
                h1 {{ color: #050842; border-bottom: 2px solid #4A57FF; padding-bottom: 8px; font-size: 20px; }}
                h2 {{ color: #3643D9; margin-top: 20px; font-size: 15px; }}
                h3 {{ color: #171D66; margin-top: 14px; font-size: 13.5px; }}
                code {{ background: #EDF0FF; color: #242E9C; padding: 2px 6px; border-radius: 4px; font-family: Consolas, monospace; }}
                blockquote {{ border-left: 3px solid #4A57FF; padding-left: 12px; color: #3D457A; margin-left: 0; background: #F5F7FF; padding-top: 6px; padding-bottom: 6px; }}
                hr {{ border: none; border-top: 1px solid #C8D0FF; margin: 20px 0; }}
            </style>
        </head>
        <body>
            {html_body}
            <hr />
            <h2>Phụ lục: Khung hình bài giảng đã lưu</h2>
            {"".join(images_html_parts) or "<p>Không có ảnh đính kèm.</p>"}
        </body>
        </html>
        """

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(output_path))

        doc = QTextDocument()
        doc.setHtml(full_html)
        doc.print_(printer)
        return output_path
