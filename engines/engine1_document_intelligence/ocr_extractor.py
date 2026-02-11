import pdfplumber
import PyPDF2
from pathlib import Path


def extract_text(pdf_path: str) -> tuple[str, int, float]:
    """Extract text from PDF. Returns (full_text, page_count, confidence)."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    pages_text = []
    page_count = 0
    non_empty = 0

    # Primary: pdfplumber
    try:
        with pdfplumber.open(pdf_path) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                text = page.extract_text() or ""
                pages_text.append(text)
                if text.strip():
                    non_empty += 1
    except Exception:
        pages_text = []
        page_count = 0
        non_empty = 0

    # Fallback: PyPDF2 if pdfplumber got nothing
    if not any(t.strip() for t in pages_text):
        pages_text = []
        try:
            reader = PyPDF2.PdfReader(str(pdf_path))
            page_count = len(reader.pages)
            for page in reader.pages:
                text = page.extract_text() or ""
                pages_text.append(text)
                if text.strip():
                    non_empty += 1
        except Exception:
            pass

    full_text = "\n\n".join(pages_text)
    confidence = non_empty / max(page_count, 1)

    return full_text, page_count, confidence
