from dataclasses import dataclass
from io import BytesIO
import re

import pandas as pd


@dataclass
class ExtractedSegment:
    text: str
    page_number: int | None = None
    section: str = ""


def clean_text(text: str) -> str:
    """Normalize line endings, strip control characters, and collapse excess whitespace."""
    if not text:
        return ""
    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_segments(file_bytes: bytes, file_type: str, filename: str = "") -> list[ExtractedSegment]:
    """Extract structured text segments from PDF, DOCX, TXT, CSV, or XLSX files."""
    ext = file_type.lower().lstrip(".")
    segments: list[ExtractedSegment] = []

    if ext == "pdf":
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(file_bytes))
        for idx, page in enumerate(reader.pages, start=1):
            content = clean_text(page.extract_text() or "")
            if content:
                segments.append(ExtractedSegment(text=content, page_number=idx, section=f"Page {idx}"))

    elif ext == "docx":
        from docx import Document

        doc = Document(BytesIO(file_bytes))
        current_section = "Document Body"
        buffer: list[str] = []
        for para in doc.paragraphs:
            txt = clean_text(para.text)
            if not txt:
                continue
            style_name = (para.style.name if para.style else "") or ""
            if style_name.startswith("Heading"):
                if buffer:
                    segments.append(ExtractedSegment(text="\n".join(buffer), section=current_section))
                    buffer = []
                current_section = txt[:120]
            else:
                buffer.append(txt)
        if buffer:
            segments.append(ExtractedSegment(text="\n".join(buffer), section=current_section))

        for t_idx, table in enumerate(doc.tables, start=1):
            rows = []
            for row in table.rows:
                cells = [clean_text(c.text) for c in row.cells]
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                segments.append(
                    ExtractedSegment(text="\n".join(rows), section=f"Table {t_idx}")
                )

    elif ext == "txt":
        try:
            raw = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raw = file_bytes.decode("latin-1", errors="replace")
        cleaned = clean_text(raw)
        if cleaned:
            segments.append(ExtractedSegment(text=cleaned, section=filename or "Text Document"))

    elif ext == "csv":
        df = pd.read_csv(BytesIO(file_bytes))
        segments.extend(_dataframe_to_segments(df, label="CSV"))

    elif ext == "xlsx":
        excel = pd.ExcelFile(BytesIO(file_bytes), engine="openpyxl")
        for sheet in excel.sheet_names:
            df = pd.read_excel(excel, sheet_name=sheet)
            segments.extend(_dataframe_to_segments(df, label=f"Sheet: {sheet}"))

    else:
        raise ValueError(f"Unsupported file type: {file_type}")

    return segments


def _dataframe_to_segments(df: pd.DataFrame, label: str, rows_per_segment: int = 25) -> list[ExtractedSegment]:
    if df.empty:
        return []
    df = df.fillna("")
    headers = [str(col) for col in df.columns]
    segments: list[ExtractedSegment] = []
    for start in range(0, len(df), rows_per_segment):
        chunk_df = df.iloc[start : start + rows_per_segment]
        lines = [f"Columns: {' | '.join(headers)}"]
        for r_idx, row in chunk_df.iterrows():
            row_str = "; ".join(f"{col}={row[col]}" for col in df.columns if str(row[col]) != "")
            lines.append(f"Row {r_idx + 1}: {row_str}")
        segments.append(
            ExtractedSegment(
                text="\n".join(lines),
                section=f"{label} (Rows {start + 1}-{start + len(chunk_df)})",
            )
        )
    return segments
