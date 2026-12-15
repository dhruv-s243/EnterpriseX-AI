from dataclasses import dataclass, field
import re

from .extractors import ExtractedSegment
from .security import sanitize_and_detect_injection

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass
class TextChunk:
    chunk_index: int
    text: str
    page_number: int | None = None
    section: str = ""
    token_estimate: int = 0
    injection_flags: list[str] = field(default_factory=list)


def _split_semantic_units(text: str, max_len: int) -> list[str]:
    """Split text along paragraph and sentence boundaries, respecting max_len."""
    units: list[str] = []
    for para in text.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        if len(para) <= max_len:
            units.append(para)
            continue
        sentences = SENTENCE_SPLIT_RE.split(para)
        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            if len(sent) <= max_len:
                units.append(sent)
            else:
                # Hard wrap very long lines/tables cleanly on whitespace
                words = sent.split()
                cur: list[str] = []
                cur_len = 0
                for w in words:
                    if cur_len + len(w) + 1 > max_len and cur:
                        units.append(" ".join(cur))
                        cur = [w]
                        cur_len = len(w)
                    else:
                        cur.append(w)
                        cur_len += len(w) + 1
                if cur:
                    units.append(" ".join(cur))
    return units


def semantic_chunk_segments(
    segments: list[ExtractedSegment],
    *,
    chunk_size: int = 700,
    chunk_overlap: int = 120,
) -> list[TextChunk]:
    """
    Pack extracted segments into overlapping semantic chunks with prompt-injection sanitization.
    """
    if chunk_size < 100:
        raise ValueError("chunk_size must be at least 100 characters.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and strictly less than chunk_size.")

    chunks: list[TextChunk] = []
    chunk_idx = 0

    for segment in segments:
        sanitized_text, seg_flags = sanitize_and_detect_injection(segment.text)
        units = _split_semantic_units(sanitized_text, max_len=chunk_size)
        if not units:
            continue

        current_parts: list[str] = []
        current_len = 0

        for unit in units:
            addition = len(unit) + (2 if current_parts else 0)
            if current_parts and current_len + addition > chunk_size:
                chunk_text = "\n\n".join(current_parts).strip()
                chunks.append(
                    TextChunk(
                        chunk_index=chunk_idx,
                        text=chunk_text,
                        page_number=segment.page_number,
                        section=segment.section,
                        token_estimate=max(1, len(chunk_text) // 4),
                        injection_flags=list(seg_flags),
                    )
                )
                chunk_idx += 1

                if chunk_overlap > 0:
                    overlap_tail = chunk_text[-chunk_overlap:].strip()
                    current_parts = [overlap_tail] if overlap_tail else []
                    current_len = len(overlap_tail)
                else:
                    current_parts = []
                    current_len = 0

            current_parts.append(unit)
            current_len += len(unit) + (2 if len(current_parts) > 1 else 0)

        if current_parts:
            chunk_text = "\n\n".join(current_parts).strip()
            chunks.append(
                TextChunk(
                    chunk_index=chunk_idx,
                    text=chunk_text,
                    page_number=segment.page_number,
                    section=segment.section,
                    token_estimate=max(1, len(chunk_text) // 4),
                    injection_flags=list(seg_flags),
                )
            )
            chunk_idx += 1

    return chunks
