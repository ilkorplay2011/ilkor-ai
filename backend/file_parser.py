"""Извлечение текста из прикреплённых файлов (.py, .txt, .md, .json, .csv, .pdf, .docx, .xlsx, .pptx, .zip)."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from pathlib import Path, PurePosixPath

from config import (
    ALLOWED_UPLOAD_EXTENSIONS,
    DOCX_MIME_TYPE,
    MAX_DOCX_EXTRACTED_CHARS,
    MAX_DOCX_UNCOMPRESSED_BYTES,
    MAX_EXTRACTED_CHARS_PER_FILE,
    MAX_UPLOAD_SIZE_BYTES,
    MAX_ZIP_FILES,
    MAX_ZIP_UNCOMPRESSED_BYTES,
)

_OLE2_HEADER = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC_PREFIXES = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC = b"\xff\xd8\xff"
_GIF_MAGIC_PREFIXES = (b"GIF87a", b"GIF89a")
MAX_PDF_PAGES = 100
MAX_PDF_EXTRACTED_CHARS = MAX_EXTRACTED_CHARS_PER_FILE + 2048
MAX_ZIP_TOTAL_ENTRIES = 500
MAX_ZIP_NESTED_DOCX_UNCOMPRESSED_BYTES = MAX_DOCX_UNCOMPRESSED_BYTES
MAX_TABLE_ROWS = 200
MAX_TABLE_COLS = 30
MAX_XLSX_SHEETS = 10
MAX_PPTX_SLIDES = 100


def validate_magic_bytes(ext: str, raw: bytes) -> None:
    """Проверяет сигнатуру (magic bytes) бинарного файла, чтобы отсечь подмену расширения до парсера."""
    norm_ext = (ext or "").strip().lower()
    if not norm_ext or not raw:
        return
    if norm_ext == ".pdf":
        if not raw.lstrip().startswith(b"%PDF-"):
            raise FileParseError(
                "File content does not match the PDF format (invalid signature).",
                status_code=400,
            )
        return
    if norm_ext == ".docx":
        if raw.startswith(_OLE2_HEADER):
            raise FileParseError(
                "DOCX file is password-protected or encrypted and cannot be read.",
                status_code=400,
            )
        if not raw.startswith(_ZIP_MAGIC_PREFIXES):
            raise FileParseError(
                "Failed to read DOCX file: corrupted or invalid format.",
                status_code=400,
            )
        return
    if norm_ext in {".zip", ".xlsx", ".pptx"}:
        if norm_ext in {".xlsx", ".pptx"} and raw.startswith(_OLE2_HEADER):
            raise FileParseError(
                f"{norm_ext[1:].upper()} file is password-protected or encrypted and cannot be read.",
                status_code=400,
            )
        if not raw.startswith(_ZIP_MAGIC_PREFIXES):
            raise FileParseError(
                f"File content does not match the {norm_ext.upper()} format (invalid signature).",
                status_code=400,
            )
        return
    if norm_ext == ".png":
        if not raw.startswith(_PNG_MAGIC):
            raise FileParseError(
                "File content does not match the PNG format (invalid signature).",
                status_code=400,
            )
        return
    if norm_ext in {".jpg", ".jpeg"}:
        if not raw.startswith(_JPEG_MAGIC):
            raise FileParseError(
                "File content does not match the JPEG format (invalid signature).",
                status_code=400,
            )
        return
    if norm_ext == ".gif":
        if not raw.startswith(_GIF_MAGIC_PREFIXES):
            raise FileParseError(
                "File content does not match the GIF format (invalid signature).",
                status_code=400,
            )
        return
    if norm_ext == ".webp":
        if not (len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"):
            raise FileParseError(
                "File content does not match the WebP format (invalid signature).",
                status_code=400,
            )
        return

_ZIP_TEXT_EXTENSIONS = {
    ".py",
    ".txt",
    ".md",
    ".json",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".html",
    ".css",
    ".sql",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
    ".csv",
    ".xml",
    ".sh",
}
_ZIP_SKIP_DIRS = {"__macosx", ".git", "node_modules", ".venv", "__pycache__"}


class FileParseError(Exception):
    """Ошибка валидации или разбора загруженного файла."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        self.status_code = status_code
        super().__init__(message)


def decode_text_bytes(raw: bytes) -> str:
    """Декодирует байты текста с перебором распространённых кодировок."""
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _extract_json_text(raw: bytes) -> str:
    decoded = decode_text_bytes(raw)
    try:
        parsed = json.loads(decoded)
        return json.dumps(parsed, ensure_ascii=False, indent=2)
    except ValueError:
        return decoded


def _extract_pdf_text(raw: bytes) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(raw))
    except Exception as exc:
        raise FileParseError(f"Failed to read PDF file: {exc}", status_code=400) from exc

    pages: list[str] = []
    collected_chars = 0
    for idx, page in enumerate(reader.pages, start=1):
        if idx > MAX_PDF_PAGES:
            break
        text = (page.extract_text() or "").strip()
        if text:
            block = f"[Страница {idx}]\n{text}"
            pages.append(block)
            collected_chars += len(block) + 2
            if collected_chars >= MAX_PDF_EXTRACTED_CHARS:
                break
    return "\n\n".join(pages)


def _read_zip_member_bounded(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    max_bytes: int,
) -> bytes | None:
    """Потоково читает элемент ZIP-архива с жёстким лимитом байт (защита от ZIP-бомб с поддельным header file_size)."""
    if max_bytes <= 0:
        return None
    chunks: list[bytes] = []
    read_total = 0
    with zf.open(info, "r") as handle:
        while True:
            to_read = min(65536, max_bytes - read_total + 1)
            chunk = handle.read(to_read)
            if not chunk:
                break
            read_total += len(chunk)
            if read_total > max_bytes:
                return None
            chunks.append(chunk)
    return b"".join(chunks)


def _validate_ooxml_container_safety(
    raw: bytes,
    *,
    format_label: str = "DOCX",
    max_uncompressed_bytes: int = MAX_DOCX_UNCOMPRESSED_BYTES,
) -> int:
    """Проверяет ZIP-контейнер OOXML (.docx/.xlsx/.pptx) на архивную бомбу и возвращает объём распакованных байт."""
    if max_uncompressed_bytes <= 0:
        raise FileParseError(
            f"{format_label} file exceeds the maximum allowed uncompressed size.",
            status_code=413,
        )
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            total_bytes = 0
            for info in zf.infolist():
                if info.is_dir():
                    continue
                remaining = max_uncompressed_bytes - total_bytes
                if remaining <= 0 or info.file_size > max_uncompressed_bytes:
                    raise FileParseError(
                        f"{format_label} file exceeds the maximum allowed uncompressed size.",
                        status_code=413,
                    )
                with zf.open(info, "r") as handle:
                    while True:
                        chunk = handle.read(65536)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > max_uncompressed_bytes:
                            raise FileParseError(
                                f"{format_label} file exceeds the maximum allowed uncompressed size.",
                                status_code=413,
                            )
            return total_bytes
    except FileParseError:
        raise
    except zipfile.BadZipFile as exc:
        raise FileParseError(
            f"Failed to read {format_label} file: corrupted or invalid format.",
            status_code=400,
        ) from exc


def _validate_docx_container_safety(
    raw: bytes,
    *,
    max_uncompressed_bytes: int = MAX_DOCX_UNCOMPRESSED_BYTES,
) -> int:
    """Проверяет ZIP-контейнер .docx на отсутствие архивной бомбы и возвращает объём распакованных байт."""
    return _validate_ooxml_container_safety(
        raw,
        format_label="DOCX",
        max_uncompressed_bytes=max_uncompressed_bytes,
    )


def _clean_md_cell(value: object) -> str:
    """Нормализует значение ячейки таблицы для безопасной вставки в Markdown."""
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    return " ".join(text.split()).replace("|", "\\|")


def _format_markdown_table(
    raw_rows: list[list[object]],
    *,
    max_rows: int = MAX_TABLE_ROWS,
    max_cols: int = MAX_TABLE_COLS,
) -> str:
    """Конвертирует двумерный список строк в компактную Markdown-таблицу с лимитами строк и колонок."""
    rows_truncated = False
    cols_truncated = False
    cleaned_rows: list[list[str]] = []

    for row in raw_rows:
        if len(row) > max_cols:
            cols_truncated = True
            row = row[:max_cols]
        cells = [_clean_md_cell(c) for c in row]
        while cells and cells[-1] == "":
            cells.pop()
        if not any(cells):
            continue
        if len(cleaned_rows) >= max_rows:
            rows_truncated = True
            break
        cleaned_rows.append(cells)

    if not cleaned_rows:
        return ""

    width = min(max_cols, max(len(r) for r in cleaned_rows))
    if width <= 0:
        return ""

    lines: list[str] = []
    for idx, cells in enumerate(cleaned_rows):
        padded = cells + [""] * (width - len(cells))
        lines.append(f"| {' | '.join(padded[:width])} |")
        if idx == 0:
            lines.append(f"| {' | '.join(['---'] * width)} |")

    notes: list[str] = []
    if rows_truncated:
        notes.append(f"показаны первые {max_rows} строк")
    if cols_truncated:
        notes.append(f"первые {max_cols} колонок")
    if notes:
        lines.append(f"_[{', '.join(notes)}]_")
    return "\n".join(lines)


def _detect_csv_delimiter(sample: str) -> str:
    """Определяет разделитель CSV через csv.Sniffer с резервной эвристикой."""
    candidates = ",;\t|"
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=candidates)
        if dialect.delimiter in candidates:
            return dialect.delimiter
    except csv.Error:
        pass

    first_line = next((ln for ln in sample.splitlines() if ln.strip()), "")
    best_delim = ","
    best_count = 0
    for delim in (",", ";", "\t", "|"):
        cnt = first_line.count(delim)
        if cnt > best_count:
            best_count = cnt
            best_delim = delim
    return best_delim


def _extract_csv_text(raw: bytes) -> str:
    """Извлекает таблицу из CSV-файла в формате Markdown."""
    decoded = decode_text_bytes(raw).replace("\x00", "")
    if not decoded.strip():
        raise FileParseError("CSV file is empty.", status_code=400)

    delimiter = _detect_csv_delimiter(decoded[:4096])
    reader = csv.reader(io.StringIO(decoded), delimiter=delimiter)
    collected: list[list[object]] = []
    try:
        for row in reader:
            if not any(str(c).strip() for c in row):
                continue
            collected.append(list(row[: MAX_TABLE_COLS + 1]))
            if len(collected) > MAX_TABLE_ROWS:
                break
    except csv.Error as exc:
        raise FileParseError(f"Failed to parse CSV file: {exc}", status_code=400) from exc

    table_md = _format_markdown_table(collected)
    if not table_md:
        raise FileParseError("CSV file contains no tabular data.", status_code=400)
    return table_md


def _extract_xlsx_text(raw: bytes) -> str:
    """Извлекает листы Excel (.xlsx) в виде Markdown-таблиц с защитой от ZIP-бомб и лимитами."""
    if not raw:
        raise FileParseError("XLSX file is empty.", status_code=400)
    _validate_ooxml_container_safety(
        raw,
        format_label="XLSX",
        max_uncompressed_bytes=MAX_DOCX_UNCOMPRESSED_BYTES,
    )

    try:
        import openpyxl
    except ImportError as exc:
        raise FileParseError(
            "XLSX support is unavailable on the server (openpyxl package is not installed).",
            status_code=500,
        ) from exc

    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:
        raise FileParseError(
            f"Failed to read XLSX file: corrupted or password-protected ({exc}).",
            status_code=400,
        ) from exc

    sections: list[str] = []
    collected_chars = 0
    char_budget = MAX_EXTRACTED_CHARS_PER_FILE + 2048
    try:
        sheet_names = list(wb.sheetnames)
        for sheet_name in sheet_names[:MAX_XLSX_SHEETS]:
            ws = wb[sheet_name]
            sheet_rows: list[list[object]] = []
            for row in ws.iter_rows(max_col=MAX_TABLE_COLS + 1, values_only=True):
                if not any(c is not None and str(c).strip() != "" for c in row):
                    continue
                sheet_rows.append(list(row))
                if len(sheet_rows) > MAX_TABLE_ROWS:
                    break

            table_md = _format_markdown_table(sheet_rows)
            if not table_md:
                continue
            block = f"### Лист: {sheet_name}\n\n{table_md}"
            sections.append(block)
            collected_chars += len(block) + 2
            if collected_chars >= char_budget:
                break

        if len(sheet_names) > MAX_XLSX_SHEETS:
            sections.append(
                f"_[... показаны первые {MAX_XLSX_SHEETS} из {len(sheet_names)} листов ...]_"
            )
    finally:
        try:
            wb.close()
        except Exception:
            pass

    if not sections:
        raise FileParseError("XLSX file contains no non-empty cells.", status_code=400)
    return "\n\n".join(sections)


def _collect_pptx_shape_blocks(shapes: object, out_blocks: list[str]) -> None:
    """Рекурсивно извлекает текст и таблицы из фигур (включая группы) слайда PPTX."""
    for shape in shapes:
        if getattr(shape, "has_text_frame", False) and shape.text_frame is not None:
            paras: list[str] = []
            for para in shape.text_frame.paragraphs:
                line = " ".join((para.text or "").replace("\r\n", "\n").replace("\r", "\n").split())
                if line:
                    paras.append(line)
            if paras:
                out_blocks.append("\n".join(paras))
        if getattr(shape, "has_table", False) and shape.table is not None:
            raw_rows: list[list[object]] = []
            for row in shape.table.rows:
                raw_rows.append(
                    [cell.text for _, cell in zip(range(MAX_TABLE_COLS + 1), row.cells)]
                )
                if len(raw_rows) > MAX_TABLE_ROWS:
                    break
            table_md = _format_markdown_table(raw_rows)
            if table_md:
                out_blocks.append(table_md)
        nested = getattr(shape, "shapes", None)
        if nested is not None:
            _collect_pptx_shape_blocks(nested, out_blocks)


def _extract_pptx_text(raw: bytes) -> str:
    """Извлекает текст, таблицы (Markdown) и заметки докладчика из презентации .pptx."""
    if not raw:
        raise FileParseError("PPTX file is empty.", status_code=400)
    _validate_ooxml_container_safety(
        raw,
        format_label="PPTX",
        max_uncompressed_bytes=MAX_DOCX_UNCOMPRESSED_BYTES,
    )

    from pptx import Presentation

    try:
        prs = Presentation(io.BytesIO(raw))
    except Exception as exc:
        raise FileParseError(
            f"Failed to read PPTX file: corrupted or password-protected ({exc}).",
            status_code=400,
        ) from exc

    slide_sections: list[str] = []
    collected_chars = 0
    char_budget = MAX_EXTRACTED_CHARS_PER_FILE + 2048
    total_slides = len(prs.slides)

    for idx, slide in enumerate(prs.slides, start=1):
        if idx > MAX_PPTX_SLIDES:
            break
        parts: list[str] = []
        _collect_pptx_shape_blocks(slide.shapes, parts)

        if getattr(slide, "has_notes_slide", False):
            try:
                notes_tf = slide.notes_slide.notes_text_frame
                notes_text = " ".join(
                    (notes_tf.text or "").replace("\r\n", "\n").replace("\r", "\n").split()
                ) if notes_tf is not None else ""
                if notes_text:
                    parts.append(f"**Заметки докладчика:** {notes_text}")
            except Exception:
                pass

        if parts:
            block = f"### Слайд {idx}\n\n" + "\n\n".join(parts)
            slide_sections.append(block)
            collected_chars += len(block) + 2
            if collected_chars >= char_budget:
                break

    if total_slides > MAX_PPTX_SLIDES:
        slide_sections.append(
            f"_[... показаны первые {MAX_PPTX_SLIDES} из {total_slides} слайдов ...]_"
        )

    if not slide_sections:
        raise FileParseError("PPTX file contains no text, tables, or notes.", status_code=400)
    return "\n\n".join(slide_sections)


def _extract_docx_text(
    raw: bytes,
    *,
    max_uncompressed_bytes: int = MAX_DOCX_UNCOMPRESSED_BYTES,
    usage_out: list[int] | None = None,
) -> str:
    """Извлекает непустые абзацы и таблицы (в компактном Markdown) из .docx."""
    if not raw:
        raise FileParseError("DOCX file is empty.", status_code=400)
    if raw.startswith(_OLE2_HEADER):
        raise FileParseError(
            "DOCX file is password-protected or encrypted and cannot be read.",
            status_code=400,
        )
    if not zipfile.is_zipfile(io.BytesIO(raw)):
        raise FileParseError(
            "Failed to read DOCX file: corrupted or invalid format.",
            status_code=400,
        )
    used_bytes = _validate_docx_container_safety(
        raw, max_uncompressed_bytes=max_uncompressed_bytes
    )
    if usage_out is not None:
        usage_out.append(used_bytes)

    from docx import Document

    try:
        doc = Document(io.BytesIO(raw))
    except Exception as exc:
        raise FileParseError(
            f"Failed to read DOCX file: corrupted or password-protected ({exc}).",
            status_code=400,
        ) from exc

    blocks: list[str] = []
    for para in doc.paragraphs:
        text = " ".join(para.text.replace("\r\n", "\n").replace("\r", "\n").split())
        if text:
            blocks.append(text)

    for table in doc.tables:
        table_lines: list[str] = []
        for row in table.rows:
            cells = [" ".join(cell.text.split()).replace("|", "\\|") for cell in row.cells]
            if not any(cells):
                continue
            table_lines.append(f"| {' | '.join(cells)} |")
            if len(table_lines) == 1:
                table_lines.append(f"| {' | '.join(['---'] * len(cells))} |")
        if table_lines:
            blocks.append("\n".join(table_lines))

    result = "\n\n".join(blocks).strip()
    if not result:
        raise FileParseError("DOCX file contains no text or tables.", status_code=400)
    return result


def _is_safe_zip_member(name: str) -> bool:
    if not name or name.startswith(("/", "\\")):
        return False
    normalized = name.replace("\\", "/")
    parts = PurePosixPath(normalized).parts
    if any(part == ".." for part in parts):
        return False
    lowered_parts = {part.lower() for part in parts[:-1]}
    if lowered_parts & _ZIP_SKIP_DIRS:
        return False
    return True


def _extract_zip_text(archive_name: str, raw: bytes) -> tuple[str, list[str]]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise FileParseError("File is corrupted or not a valid ZIP archive.", status_code=400) from exc

    sections: list[str] = []
    files_inside: list[str] = []
    total_uncompressed = 0
    total_nested_docx_uncompressed = 0

    with zf:
        entries = zf.infolist()
        if len(entries) > MAX_ZIP_TOTAL_ENTRIES:
            raise FileParseError(
                f"ZIP archive contains too many entries (limit {MAX_ZIP_TOTAL_ENTRIES}).",
                status_code=413,
            )
        for info in entries:
            if info.is_dir():
                continue
            if not _is_safe_zip_member(info.filename):
                continue

            inner_ext = Path(info.filename).suffix.lower()
            if inner_ext not in _ZIP_TEXT_EXTENSIONS and inner_ext not in {".pdf", ".docx"}:
                continue

            if len(files_inside) >= MAX_ZIP_FILES:
                break
            remaining_budget = MAX_ZIP_UNCOMPRESSED_BYTES - total_uncompressed
            if remaining_budget <= 0:
                break
            if info.file_size > MAX_ZIP_UNCOMPRESSED_BYTES:
                continue

            try:
                member_bytes = _read_zip_member_bounded(zf, info, remaining_budget)
            except Exception:
                continue
            if member_bytes is None:
                if info.file_size <= remaining_budget:
                    # Реальный поток превышает заявленный в заголовке размер (признак ZIP-бомбы)
                    raise FileParseError(
                        "ZIP archive exceeds the maximum allowed uncompressed size.",
                        status_code=413,
                    )
                break

            total_uncompressed += len(member_bytes)
            if inner_ext == ".json":
                content = _extract_json_text(member_bytes)
            elif inner_ext == ".pdf":
                validate_magic_bytes(".pdf", member_bytes)
                content = _extract_pdf_text(member_bytes)
            elif inner_ext == ".docx":
                validate_magic_bytes(".docx", member_bytes)
                remaining_docx_budget = (
                    MAX_ZIP_NESTED_DOCX_UNCOMPRESSED_BYTES - total_nested_docx_uncompressed
                )
                docx_usage: list[int] = []
                content = _extract_docx_text(
                    member_bytes,
                    max_uncompressed_bytes=remaining_docx_budget,
                    usage_out=docx_usage,
                )
                total_nested_docx_uncompressed += sum(docx_usage)
            else:
                content = decode_text_bytes(member_bytes)

            clean_content = content.replace("\x00", "").strip()
            if not clean_content:
                continue

            files_inside.append(info.filename)
            sections.append(f"--- [{archive_name} :: {info.filename}] ---\n{clean_content}")

    if not sections:
        raise FileParseError(
            "No supported text files, PDF, or DOCX were found in the ZIP archive.",
            status_code=400,
        )

    return "\n\n".join(sections), files_inside


def extract_file_text(filename: str, raw_bytes: bytes) -> dict:
    """Извлекает текстовый контекст из поддерживаемых форматов файлов."""
    safe_name = Path(filename or "file.txt").name
    ext = Path(safe_name).suffix.lower()

    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        allowed_str = ", ".join(sorted(ALLOWED_UPLOAD_EXTENSIONS))
        raise FileParseError(
            f'Unsupported file format "{ext or "no extension"}". Allowed: {allowed_str}.',
            status_code=400,
        )

    size_bytes = len(raw_bytes)
    if size_bytes == 0:
        raise FileParseError("File is empty.", status_code=400)
    if size_bytes > MAX_UPLOAD_SIZE_BYTES:
        max_mb = MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
        raise FileParseError(
            f'File "{safe_name}" is too large (limit {max_mb} MB).',
            status_code=413,
        )

    validate_magic_bytes(ext, raw_bytes)

    files_inside: list[str] = []
    if ext in {".py", ".txt", ".md"}:
        extracted = decode_text_bytes(raw_bytes)
    elif ext == ".json":
        extracted = _extract_json_text(raw_bytes)
    elif ext == ".csv":
        extracted = _extract_csv_text(raw_bytes)
    elif ext == ".pdf":
        extracted = _extract_pdf_text(raw_bytes)
    elif ext == ".docx":
        extracted = _extract_docx_text(raw_bytes)
    elif ext == ".xlsx":
        extracted = _extract_xlsx_text(raw_bytes)
    elif ext == ".pptx":
        extracted = _extract_pptx_text(raw_bytes)
    elif ext == ".zip":
        extracted, files_inside = _extract_zip_text(safe_name, raw_bytes)
    else:
        raise FileParseError("Unsupported file format.", status_code=400)

    cleaned = extracted.replace("\x00", "").strip()
    if not cleaned:
        raise FileParseError(
            f'Failed to extract text from file "{safe_name}".',
            status_code=400,
        )

    char_limit = MAX_DOCX_EXTRACTED_CHARS if ext == ".docx" else MAX_EXTRACTED_CHARS_PER_FILE
    truncated = False
    if len(cleaned) > char_limit:
        if ext == ".docx":
            cleaned = (
                cleaned[:char_limit].rstrip()
                + f"\n\n[... документ усечён по лимиту контекста (показаны первые {MAX_DOCX_EXTRACTED_CHARS} символов) ...]"
            )
        else:
            cleaned = cleaned[:char_limit] + "\n\n[... текст файла усечён по лимиту контекста ...]"
        truncated = True

    return {
        "filename": safe_name,
        "extension": ext,
        "mime_type": DOCX_MIME_TYPE if ext == ".docx" else "",
        "size_bytes": size_bytes,
        "char_count": len(cleaned),
        "truncated": truncated,
        "files_inside": files_inside,
        "extracted_text": cleaned,
    }
