import re
from pathlib import Path
from typing import Dict, List, Optional
import pymupdf as fitz  # PyMuPDF


HEADING_PATTERNS = [
    re.compile(r"^#{1,4}\s+(.+)$"),
    re.compile(r"^(?:Unit|Chapter|Module|Section|Topic|Part)\s+[A-Za-z0-9IVX]+[:.\-\s]+(.+)$", re.IGNORECASE),
    re.compile(r"^(\d+(?:\.\d+){0,2})[\s.)\-]+([A-Z][A-Za-z0-9\s,&'()\-/]{2,70})$"),
]


def _detect_heading(line: str) -> Optional[str]:
    stripped = line.strip()
    if not stripped or len(stripped) > 90:
        return None
    # Skip lines that look like full sentences ending in a period or question mark
    if stripped.endswith((".", "?", ";")) and len(stripped.split()) > 6:
        return None

    for pattern in HEADING_PATTERNS:
        m = pattern.match(stripped)
        if m:
            if len(m.groups()) == 2:
                return f"{m.group(1)} {m.group(2)}".strip()
            return m.group(1).strip()

    # Short title-case or uppercase heading heuristic
    if stripped.isupper() and 2 <= len(stripped.split()) <= 8 and any(c.isalpha() for c in stripped):
        return stripped.title()
    return None


def extract_pages_from_pdf(file_path: Path) -> List[Dict]:
    pages = []
    doc = fitz.open(str(file_path))
    try:
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            cleaned = "\n".join(line.rstrip() for line in text.splitlines())
            if cleaned.strip():
                pages.append({"page_number": idx, "text": cleaned})
    finally:
        doc.close()
    return pages


def extract_pages_from_txt(file_path: Path) -> List[Dict]:
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    # Check for explicit page markers like "--- Page 2 ---" or "[Page 2]" or "\f"
    if "\f" in raw:
        parts = raw.split("\f")
        return [
            {"page_number": idx, "text": part.strip()}
            for idx, part in enumerate(parts, start=1)
            if part.strip()
        ]

    page_marker = re.compile(r"(?im)^(?:---+\s*page\s+(\d+)\s*---+|\[page\s+(\d+)\])$")
    lines = raw.splitlines()
    pages: List[Dict] = []
    current_page_num = 1
    current_lines: List[str] = []

    has_markers = any(page_marker.match(line.strip()) for line in lines)
    if has_markers:
        for line in lines:
            m = page_marker.match(line.strip())
            if m:
                if current_lines and "\n".join(current_lines).strip():
                    pages.append({"page_number": current_page_num, "text": "\n".join(current_lines).strip()})
                current_page_num = int(m.group(1) or m.group(2))
                current_lines = []
            else:
                current_lines.append(line)
        if current_lines and "\n".join(current_lines).strip():
            pages.append({"page_number": current_page_num, "text": "\n".join(current_lines).strip()})
        return pages

    # Otherwise split into logical pages of ~2200 characters along paragraph boundaries
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    buf: List[str] = []
    buf_len = 0
    page_num = 1
    for para in paragraphs:
        if buf and buf_len + len(para) > 2200:
            pages.append({"page_number": page_num, "text": "\n\n".join(buf)})
            page_num += 1
            buf = [para]
            buf_len = len(para)
        else:
            buf.append(para)
            buf_len += len(para)
    if buf:
        pages.append({"page_number": page_num, "text": "\n\n".join(buf)})
    return pages


def extract_document_pages(file_path: Path) -> List[Dict]:
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        return extract_pages_from_pdf(file_path)
    if ext == ".txt":
        return extract_pages_from_txt(file_path)
    raise ValueError(f"Unsupported file extension '{ext}'. Only PDF and TXT are supported.")


def chunk_pages_with_metadata(
    pages: List[Dict],
    student_id: int,
    filename: str,
    document_type: str,
    document_id: int,
    chunk_size: int = 750,
    overlap: int = 150,
) -> List[Dict]:
    """
    Divide extracted pages into overlapping chunks while preserving
    student_id, filename, document_type, page_number, and section_heading.
    """
    chunks: List[Dict] = []
    current_heading = "General"
    chunk_counter = 0

    for page in pages:
        page_num = int(page["page_number"])
        page_text = page["text"].strip()
        if not page_text:
            continue

        # Track section headings per block inside the page
        lines = page_text.splitlines()
        sections: List[Dict] = []
        buf: List[str] = []

        for line in lines:
            detected = _detect_heading(line)
            if detected:
                if buf and "\n".join(buf).strip():
                    sections.append({"heading": current_heading, "text": "\n".join(buf).strip()})
                    buf = []
                current_heading = detected
                buf.append(line.strip())
            else:
                buf.append(line)

        if buf and "\n".join(buf).strip():
            sections.append({"heading": current_heading, "text": "\n".join(buf).strip()})

        # Split each section into overlapping character windows
        for sec in sections:
            text = sec["text"]
            heading = sec["heading"]
            if len(text) <= chunk_size:
                chunk_counter += 1
                chunks.append(
                    {
                        "chunk_id": f"doc_{document_id}_p{page_num}_c{chunk_counter}",
                        "student_id": int(student_id),
                        "document_id": int(document_id),
                        "filename": filename,
                        "document_type": document_type,
                        "page_number": page_num,
                        "section_heading": heading,
                        "text": text,
                    }
                )
                continue

            start = 0
            while start < len(text):
                end = min(start + chunk_size, len(text))
                if end < len(text):
                    # Try breaking cleanly at newline or space
                    nl_break = text.rfind("\n", start + int(chunk_size * 0.5), end)
                    sp_break = text.rfind(" ", start + int(chunk_size * 0.6), end)
                    if nl_break != -1:
                        end = nl_break
                    elif sp_break != -1:
                        end = sp_break

                piece = text[start:end].strip()
                if piece:
                    chunk_counter += 1
                    chunks.append(
                        {
                            "chunk_id": f"doc_{document_id}_p{page_num}_c{chunk_counter}",
                            "student_id": int(student_id),
                            "document_id": int(document_id),
                            "filename": filename,
                            "document_type": document_type,
                            "page_number": page_num,
                            "section_heading": heading,
                            "text": piece,
                        }
                    )
                if end >= len(text):
                    break
                start = max(end - overlap, start + 1)

    return chunks
