"""Run one attachment (image, poster PDF, PDF, DOCX, XLSX, TXT) through the real extractor.

Image-based PDFs are rendered page by page and read by the vision model, exactly as
during Fetch. Prints the text the final summary step would receive. Uses CGU AIR
quota for images and image-only PDFs. Run from the project root:

    python scripts/test_image_pdf.py path/to/poster.pdf
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.services.model_routing import model_for  # noqa: E402
from email_processor import process_attachment  # noqa: E402  (needs CGU_API_KEY)


def main() -> None:
    raw = sys.argv[1] if len(sys.argv) > 1 else input("Attachment path: ")
    path = Path(raw.strip().strip('"'))
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    print(f"Vision model: {model_for('vision')}")
    print(f"Processing: {path.name}\n")
    print(process_attachment(path))


if __name__ == "__main__":
    main()
