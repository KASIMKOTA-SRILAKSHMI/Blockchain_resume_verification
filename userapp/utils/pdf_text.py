from pathlib import Path

def extract_text_from_pdf(file_field):
    try:
        import pdfplumber
    except ImportError:
        return ""

    text_parts = []

    try:
        with pdfplumber.open(file_field.path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
    except Exception:
        return ""

    return "\n".join(text_parts)
