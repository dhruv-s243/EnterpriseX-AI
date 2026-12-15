import hashlib
from pathlib import Path
import re

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv", ".xlsx"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I)),
    ("system_prompt_override", re.compile(r"(system\s*prompt|developer\s*prompt)\s*:", re.I)),
    ("role_hijack", re.compile(r"you\s+are\s+now\s+(an?\s+)?(admin|root|unrestricted)", re.I)),
    ("special_tokens", re.compile(r"<\|(im_start|im_end|system|endoftext)\|>", re.I)),
    ("command_exec_attempt", re.compile(r"(execute|run)\s+(shell|bash|powershell|sql\s+drop)", re.I)),
]


def validate_uploaded_file(filename: str, file_size: int, max_bytes: int = MAX_UPLOAD_BYTES) -> tuple[str, str]:
    """
    Validate file extension, size, and sanitize filename to prevent path traversal.
    Returns (sanitized_filename, lowercase_extension_without_dot).
    """
    safe_name = Path(filename or "").name.strip()
    if not safe_name:
        raise ValueError("A valid filename is required.")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext}'. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )
    if file_size <= 0:
        raise ValueError("Uploaded file cannot be empty.")
    if file_size > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.")
    return safe_name, ext.lstrip(".")


def compute_sha256(content: bytes) -> str:
    """Compute SHA-256 content digest for duplicate document detection."""
    return hashlib.sha256(content).hexdigest()


def sanitize_and_detect_injection(text: str) -> tuple[str, list[str]]:
    """
    Detect prompt-injection signatures in document text and neutralize control markers.
    Returns (sanitized_text, list_of_triggered_rule_names).
    """
    flags: list[str] = []
    sanitized = text
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(sanitized):
            flags.append(name)
            sanitized = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", sanitized)
    return sanitized, flags
