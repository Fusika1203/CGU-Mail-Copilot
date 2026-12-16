from __future__ import annotations

import base64
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF
import openpyxl
from docx import Document
from openai import OpenAI

from backend.services.language_check import fix_language_slips
from backend.services.llm_calls import create_chat_completion, is_transient_api_error
from backend.services.model_routing import model_for
from backend.services.prompts import build_summary_prompt, stamp_summary_language
from backend.services.settings_store import load_settings
from utils import clean_text, create_cgu_client, fold_compat_cjk, load_env_file, get_latest_inbox_mail_items, print_email_menu, safe_filename


# .env is the single source of truth: without overriding, a CGU_* value already present in
# the process environment (inherited from the shell) silently wins. Blank entries are skipped.
load_env_file(Path(__file__).resolve().parent / ".env")

CGU_API_KEY = os.getenv("CGU_API_KEY")
CGU_BASE_URL = os.getenv("CGU_BASE_URL", "https://air.cgu.edu.tw/mercuryapi/v1")

if not CGU_API_KEY:
    raise ValueError("Missing CGU_API_KEY. Add your key in Settings > Connection, or set it in .env.")

client = create_cgu_client(CGU_API_KEY, CGU_BASE_URL)


def set_api_key(api_key: str) -> None:
    """Use a new key from now on (called when the key is saved in Settings)."""
    global CGU_API_KEY, client
    CGU_API_KEY = api_key
    client = create_cgu_client(api_key, CGU_BASE_URL)

PROJECT_DIR = Path(__file__).resolve().parent
ATTACHMENT_DIR = PROJECT_DIR / "data" / "attachments"
RENDERED_PAGE_DIR = PROJECT_DIR / "data" / "rendered_pages"
OUTPUT_DIR = PROJECT_DIR / "data" / "outputs"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

# gpt-5.6-luna is a reasoning model, so reasoning tokens share this budget with the
# visible answer. A probe spent ~435 reasoning tokens on a nearly blank page, so the
# old 1500 (sized for gpt-4o, which has no reasoning) is too tight for a dense poster.
VISION_MAX_COMPLETION_TOKENS = 4000

# How much of the attachments reaches the summary. One vision call takes 10 to 20 seconds.
PDF_MAX_PAGES = 15
PDF_MAX_VISION_PAGES = 4
# A PDF page with less text than this (spaces not counted) is a scan or a poster whose
# words are in a picture, often with only a stamp or a header as text: read its image.
SCANNED_PAGE_CHARS = 100
ATTACHMENT_MAX_CHARS = 12000
ATTACHMENT_CONTEXT_MAX_CHARS = 30000
ATTACHMENT_SEPARATOR = "\n\n" + ("-" * 80) + "\n\n"


def build_email_folder_name(item) -> str:
    """Build a local folder name for one email's attachments."""
    received_time = getattr(item, "ReceivedTime", None)
    subject = clean_text(getattr(item, "Subject", ""), max_length=80)

    if received_time:
        timestamp = str(received_time).replace(":", "-").replace("/", "-")
    else:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    folder_name = safe_filename(f"{timestamp}_{subject}")
    return folder_name[:150]


# Windows and Outlook refuse a path of 260 characters or more. Some room is left for an index.
MAX_PATH_CHARS = 240


def attachment_path(folder: Path, filename: str, index: int) -> Path:
    """Where to save one attachment: a long name is cut, because CGU file names can pass 100 characters."""
    path = folder / safe_filename(filename)
    room = max(20, MAX_PATH_CHARS - len(str(folder)) - 1 - len(path.suffix))
    if len(path.stem) > room:
        path = folder / f"{path.stem[:room].rstrip(' .')}{path.suffix}"
    if path.exists():
        path = folder / f"{path.stem}_{index}{path.suffix}"
    return path


def save_attachments(item) -> list[Path]:
    """Save all attachments from one Outlook email to a local folder."""
    attachments = getattr(item, "Attachments", None)

    if not attachments or attachments.Count == 0:
        return []

    email_folder = ATTACHMENT_DIR / build_email_folder_name(item)
    email_folder.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []

    for index in range(1, attachments.Count + 1):
        attachment = attachments.Item(index)
        save_path = attachment_path(email_folder, attachment.FileName, index)
        attachment.SaveAsFile(str(save_path))
        saved_paths.append(save_path)

    return saved_paths


# Characters that do not occur in CGU mail. A text layer full of them comes from a font
# without a Unicode map (pypdf turned some posters into Ethiopic and Kannada letters), so
# the page is read from its image instead. Symbol-font bullets (U+F020-U+F0FF) are fine.
_GARBLED_RE = re.compile(
    "[\x00-\x08\x0b\x0c\x0e-\x1f\u0250-\u02af\u0370-\u03ff\u0590-\u08ff\u0900-\u0dff"
    "\u0e80-\u10ff\u1100-\u11ff\u1200-\u139f\u1780-\u18af\ufffd\ue000-\uf01f\uf100-\uf8ff]"
)


def garbled_share(text: str) -> float:
    """Share of the characters (spaces not counted) that cannot be real text."""
    chars = re.sub(r"\s", "", text)
    return len(_GARBLED_RE.findall(chars)) / len(chars) if chars else 0.0


def _image_share(page) -> float:
    """Share of the page area covered by pictures."""
    area = abs(page.rect)
    if not area:
        return 0.0
    covered = sum(abs(fitz.Rect(info["bbox"]) & page.rect) for info in page.get_image_info())
    return min(1.0, covered / area)


def page_needs_vision(page, text: str) -> bool:
    """True when the words of a PDF page are in a picture, so only the vision model can read them."""
    chars = len(re.sub(r"\s", "", text))
    if chars < SCANNED_PAGE_CHARS:
        # A blank page needs nothing; anything drawn on it may be the notice itself.
        return bool(page.get_images() or page.get_drawings())
    if garbled_share(text) > 0.03:
        return True
    # A poster: a title or a few lines as text over a picture that holds the rest.
    return chars < 400 and _image_share(page) >= 0.5


def read_pdf(path: Path) -> tuple[str, str]:
    """Read a PDF page by page: text where the page has it, the vision model where it does not.

    Returns (a short description of what was read, the text). Before, a PDF went to the
    vision model only when it had no text at all, so a poster with a one-line text layer
    reached the summary as that one line.
    """
    document = fitz.open(path)
    try:
        page_count = len(document)
        parts: list[str] = []
        vision_pages: list[int] = []
        unread: list[int] = []
        for index in range(min(page_count, PDF_MAX_PAGES)):
            page = document.load_page(index)
            text = fold_compat_cjk(page.get_text()).strip()
            if page_needs_vision(page, text):
                if len(vision_pages) < PDF_MAX_VISION_PAGES:
                    image_path = render_pdf_page_to_png(path, index)
                    try:
                        page_summary = summarize_image_attachment(image_path)
                    finally:
                        image_path.unlink(missing_ok=True)  # only needed for this one call
                    parts.append(
                        f"[Page {index + 1}, read from the page image by the vision model]\n{page_summary}"
                    )
                    vision_pages.append(index + 1)
                    continue
                unread.append(index + 1)
                if garbled_share(text) > 0.03:
                    continue
            if text:
                parts.append(f"[Page {index + 1}]\n{text}")
    finally:
        document.close()

    notes = []
    if page_count > PDF_MAX_PAGES:
        notes.append(f"[Pages {PDF_MAX_PAGES + 1}-{page_count} were not read.]")
    if unread:
        notes.append(f"[The pictures on page(s) {', '.join(map(str, unread))} were not read.]")
    text = "\n\n".join(parts + notes).strip()

    if vision_pages:
        description = (
            f"PDF, {page_count} page(s); page(s) {', '.join(map(str, vision_pages))} "
            "are scans or posters, read from the page image"
        )
    else:
        description = "PDF with selectable text"
    if not text:
        text = "[No readable text extracted. This may be a scanned PDF or image-based poster.]"
    return description, clean_text(text, max_length=ATTACHMENT_MAX_CHARS)


def extract_text_from_docx(path: Path) -> str:
    """Extract text from a DOCX file."""
    doc = Document(str(path))

    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

    table_text = []
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                table_text.append(" | ".join(cells))

    text = "\n".join(paragraphs + table_text).strip()

    if not text:
        return "[No readable text extracted from DOCX.]"

    return clean_text(text, max_length=ATTACHMENT_MAX_CHARS)


def extract_text_from_txt(path: Path) -> str:
    """Extract text from a TXT or CSV file."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="big5", errors="ignore")

    return clean_text(text, max_length=ATTACHMENT_MAX_CHARS)


def extract_text_from_xlsx(path: Path) -> str:
    """Extract text from an XLSX spreadsheet, reading all sheets and preserving table structure."""
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    parts = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = []
        for row in ws.iter_rows(values_only=True):
            cells = [
                str(cell).strip()
                for cell in row
                if cell is not None and str(cell).strip() not in ("", "None")
            ]
            if cells:
                rows.append(" | ".join(cells))
        if rows:
            parts.append(f"[Sheet: {sheet_name}]\n" + "\n".join(rows))

    wb.close()

    text = "\n\n".join(parts).strip()
    if not text:
        return "[No readable data found in XLSX file.]"

    return clean_text(text, max_length=ATTACHMENT_MAX_CHARS)


def _u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 2], "little")


def _u32(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 4], "little")


def _clean_word_text(text: str) -> str:
    """Drop Word's field codes and control marks from .doc text."""
    previous = None
    while previous != text:  # fields can nest
        previous = text
        # \x13 instruction \x14 result \x15: keep the result; a field without a result goes.
        text = re.sub("\x13[^\x13\x14\x15]*\x14([^\x13\x14\x15]*)\x15", r"\1", text)
        text = re.sub("\x13[^\x13\x14\x15]*\x15", "", text)
    text = text.replace("\x07", " | ").replace("\x1e", "-")
    text = re.sub("[\r\x0b\x0c]", "\n", text)
    text = re.sub("[\x00-\x08\x0e-\x1f]", "", text)
    text = re.sub(r"(?: \| )+\n", "\n", text)
    return re.sub(r"[ \t]+\n", "\n", text).strip()


def extract_text_from_doc(path: Path) -> str:
    """Text of a Word 97-2003 .doc file, read from its piece table, so Word is not needed."""
    import olefile

    with olefile.OleFileIO(str(path)) as ole:
        word = ole.openstream("WordDocument").read()
        flags = _u16(word, 0x0A)
        if flags & 0x0100:
            return "[The DOC file is password protected.]"
        table_name = "1Table" if flags & 0x0200 else "0Table"
        if not ole.exists(table_name):
            return "[No readable text extracted from DOC.]"
        table = ole.openstream(table_name).read()

    # File Information Block: skip FibBase and the two short arrays to reach fcClx/lcbClx,
    # the 34th offset/length pair, which locates the piece table.
    pos = 32
    pos += 2 + _u16(word, pos) * 2
    pos += 2 + _u16(word, pos) * 4
    pos += 2
    fc_clx, lcb_clx = _u32(word, pos + 33 * 8), _u32(word, pos + 33 * 8 + 4)
    clx = table[fc_clx:fc_clx + lcb_clx]
    i = 0
    while i < len(clx) and clx[i] == 0x01:  # formatting runs come first; skip them
        i += 3 + _u16(clx, i + 1)
    if i >= len(clx) or clx[i] != 0x02:
        return "[No readable text extracted from DOC.]"
    plc_size = _u32(clx, i + 1)
    plc = clx[i + 5:i + 5 + plc_size]
    count = (plc_size - 4) // 12
    positions = [_u32(plc, 4 * k) for k in range(count + 1)]
    pieces = []
    for k in range(count):
        fc = _u32(plc, 4 * (count + 1) + 8 * k + 2)
        length = positions[k + 1] - positions[k]
        if fc & 0x40000000:  # 8-bit text
            start = (fc & 0x3FFFFFFF) // 2
            pieces.append(word[start:start + length].decode("cp1252", errors="replace"))
        else:  # UTF-16, which is how Chinese is stored
            start = fc & 0x3FFFFFFF
            pieces.append(word[start:start + 2 * length].decode("utf-16-le", errors="replace"))
    text = _clean_word_text("".join(pieces))
    if not text:
        return "[No readable text extracted from DOC.]"
    return clean_text(text, max_length=ATTACHMENT_MAX_CHARS)


def _zip_xml(archive, name: str):
    """Parse one XML part of an Office file without entities or network access."""
    from lxml import etree

    if archive.getinfo(name).file_size > 50_000_000:
        raise ValueError(f"{name} is too large")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    return etree.fromstring(archive.read(name), parser)


def extract_text_from_odt(path: Path) -> str:
    """Text of an OpenDocument text file (.odt), with table rows kept as rows."""
    import zipfile

    text_ns = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    table_ns = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
    with zipfile.ZipFile(path) as archive:
        root = _zip_xml(archive, "content.xml")

    lines = []
    for element in root.iter(f"{text_ns}p", f"{text_ns}h", f"{table_ns}table-row"):
        if element.tag == f"{table_ns}table-row":
            cells = [" ".join("".join(cell.itertext()).split()) for cell in element.iterchildren(f"{table_ns}table-cell")]
            row = " | ".join(cell for cell in cells if cell)
            if row:
                lines.append(row)
        elif not any(parent.tag == f"{table_ns}table-cell" for parent in element.iterancestors()):
            line = "".join(element.itertext()).strip()
            if line:
                lines.append(line)

    text = "\n".join(lines).strip()
    if not text:
        return "[No readable text extracted from ODT.]"
    return clean_text(text, max_length=ATTACHMENT_MAX_CHARS)


def extract_text_from_pptx(path: Path) -> str:
    """Text of a PowerPoint file (.pptx), slide by slide. Pictures on the slides are not read."""
    import zipfile

    drawing_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    parts = []
    with zipfile.ZipFile(path) as archive:
        slides = sorted(
            (name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
            key=lambda name: int(re.findall(r"\d+", name)[-1]),
        )
        for number, name in enumerate(slides, start=1):
            root = _zip_xml(archive, name)
            paragraphs = ["".join(p.itertext()).strip() for p in root.iter(f"{drawing_ns}p")]
            paragraphs = [p for p in paragraphs if p]
            if paragraphs:
                parts.append(f"[Slide {number}]\n" + "\n".join(paragraphs))

    text = "\n\n".join(parts).strip()
    if not text:
        return "[No readable text extracted from PPTX.]"
    return clean_text(text, max_length=ATTACHMENT_MAX_CHARS)


def render_pdf_page_to_png(pdf_path: Path, page_number: int = 0, zoom: float = 2.0) -> Path:
    """Render one PDF page into a PNG image."""
    RENDERED_PAGE_DIR.mkdir(parents=True, exist_ok=True)

    document = fitz.open(pdf_path)
    page = document.load_page(page_number)

    matrix = fitz.Matrix(zoom, zoom)
    pixmap = page.get_pixmap(matrix=matrix, alpha=False)

    # A unique name: two emails often carry the same file, and a forward arrives with it.
    output_path = RENDERED_PAGE_DIR / f"{pdf_path.stem}_page_{page_number + 1}_{uuid.uuid4().hex[:8]}.png"
    pixmap.save(output_path)

    document.close()
    return output_path


def encode_image_as_data_url(image_path: Path) -> str:
    """Encode a local image as a base64 data URL."""
    image_bytes = image_path.read_bytes()
    base64_image = base64.b64encode(image_bytes).decode("utf-8")

    suffix = image_path.suffix.lower()
    mime_type = "image/png"

    if suffix in [".jpg", ".jpeg"]:
        mime_type = "image/jpeg"
    elif suffix == ".webp":
        mime_type = "image/webp"

    return f"data:{mime_type};base64,{base64_image}"


def summarize_image_attachment(image_path: Path) -> str:
    """Use CGU AIR vision model to read and summarize an image attachment."""
    image_data_url = encode_image_as_data_url(image_path)

    prompt = """
You are CGU Mail Copilot for an international student at Chang Gung University.

The image is an email attachment, such as a poster, announcement, scanned document, or screenshot.
Please read the visible text and summarize the content.

Important definition of priority:
- High = the user must take action soon, there is a deadline, missing it may cause academic/administrative/financial/visa problems, or it directly affects the user's study.
- Medium = the attachment is relevant to the user's study, course, research, scholarship, internship, or campus life, but action is optional or not urgent.
- Low = informational announcement, congratulations, news, award announcement, poster, or event notice with no required action for the user.
If there is no required action and no deadline, the priority should usually be Low.

Return the result in this structure:

Extracted key text:
English summary:
Priority: High / Medium / Low
Required actions:
Deadline or important date:
People, department, or office mentioned:
Suggested next step:

Rules:
- Do not invent missing information.
- If no action is required, write "No action required".
- If no deadline is shown, write "Not specified".
- Preserve names, awards, document numbers, dates, and department names exactly when visible.
- Keep names in the form the image shows; do not transliterate them.
- Write everything except "Extracted key text" in English. The final summary step translates it for the student.
- Do not use the em dash character (—) anywhere in your response. Use a comma, period, or rewrite the sentence instead.
""".strip()

    vision_model = model_for("vision")
    response = create_chat_completion(
        client,
        model=vision_model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            }
        ],
        max_completion_tokens=VISION_MAX_COMPLETION_TOKENS,
    )

    content = response.choices[0].message.content
    if not content or not content.strip():
        # Keep the rest of the email processable; the final summary sees this note
        # instead of the literal string "None".
        diagnostics = describe_empty_completion(response)
        print(f"[vision] Empty result from {vision_model} for {image_path.name}. {diagnostics}")
        return f"[Vision model returned no text for this image ({diagnostics}).]"

    return content


# Readers for attachments that are text documents: (reader, label shown to the model).
_TEXT_READERS = {
    ".docx": (extract_text_from_docx, "DOCX"),
    ".doc": (extract_text_from_doc, "DOC (Word 97-2003)"),
    ".odt": (extract_text_from_odt, "ODT (OpenDocument text)"),
    ".pptx": (extract_text_from_pptx, "PPTX slides"),
    ".xlsx": (extract_text_from_xlsx, "XLSX spreadsheet"),
    ".txt": (extract_text_from_txt, ".txt"),
    ".csv": (extract_text_from_txt, ".csv"),
}


def process_attachment(path: Path) -> str:
    """Extract or summarize one attachment and return attachment context for final summary.

    A rate limit or network failure is raised, not written into the context: the email is
    then not saved, and the next fetch tries it again instead of keeping a summary that
    silently lacks the attachment.
    """
    suffix = path.suffix.lower()

    try:
        if suffix == ".pdf":
            description, text = read_pdf(path)
            return f"""
Attachment name: {path.name}
Attachment type: {description}
Extracted text:
{text}
""".strip()

        if suffix in _TEXT_READERS:
            reader, label = _TEXT_READERS[suffix]
            extracted_text = fold_compat_cjk(reader(path))
            return f"""
Attachment name: {path.name}
Attachment type: {label}
Extracted text:
{extracted_text}
""".strip()

        if suffix == ".xls":
            return f"""
Attachment name: {path.name}
Attachment type: XLS (legacy Excel format, not supported)
Status: Please convert this file to XLSX format to process it.
""".strip()

        if suffix in IMAGE_EXTENSIONS:
            image_summary = summarize_image_attachment(path)
            return f"""
Attachment name: {path.name}
Attachment type: image
Attachment summary from vision model:
{image_summary}
""".strip()

        return f"""
Attachment name: {path.name}
Attachment type: {suffix}
Status: Unsupported attachment type in current version.
""".strip()

    except Exception as error:
        if is_transient_api_error(error):
            raise
        return f"""
Attachment name: {path.name}
Attachment type: {suffix}
Status: Failed to process attachment.
Error: {error}
""".strip()


def share_budget(parts: list[str], total: int) -> list[str]:
    """Cut the longest parts first so all of them fit in ``total`` characters.

    The old single cut at the end dropped the last attachment entirely when the first
    one was long.
    """
    if sum(len(part) for part in parts) <= total:
        return parts
    limits: dict[int, int] = {}
    remaining, left = total, len(parts)
    for index in sorted(range(len(parts)), key=lambda i: len(parts[i])):
        limits[index] = min(len(parts[index]), remaining // left)
        remaining -= limits[index]
        left -= 1
    return [
        part if len(part) <= limits[i] else part[:limits[i]] + "\n[Content truncated.]"
        for i, part in enumerate(parts)
    ]


def build_attachment_context(paths: list[Path]) -> str:
    """Everything the summary sees from one email's attachments."""
    if not paths:
        return "No attachments."
    parts = []
    for path in paths:
        print(f"\nProcessing attachment: {path.name}")
        parts.append(process_attachment(path))
    return ATTACHMENT_SEPARATOR.join(share_budget(parts, ATTACHMENT_CONTEXT_MAX_CHARS))


def extract_text_from_html_body(html_content: str) -> str:
    """Extract readable text from HTML email body, converting tables to structured rows."""
    from lxml import html as lxml_html
    from lxml import etree

    try:
        doc = lxml_html.fromstring(html_content)

        for el in doc.xpath('//script | //style'):
            el.drop_tree()

        for table in doc.xpath('//table'):
            rows = []
            for tr in table.xpath('.//tr'):
                cells = [td.text_content().strip() for td in tr.xpath('th | td')]
                row = " | ".join(c for c in cells if c)
                if row:
                    rows.append(row)

            if rows and table.getparent() is not None:
                replacement = etree.Element("p")
                replacement.text = "\n" + "\n".join(rows) + "\n"
                table.getparent().replace(table, replacement)

        body_el = doc.find('.//body')
        root = body_el if body_el is not None else doc

        text = root.text_content()
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()

    except Exception:
        return ""


def build_email_metadata_and_body(item) -> str:
    """Build the email metadata and body block for final summarization."""
    subject = clean_text(getattr(item, "Subject", ""))
    sender_name = clean_text(getattr(item, "SenderName", ""))
    sender_email = clean_text(getattr(item, "SenderEmailAddress", ""))
    received_time = str(getattr(item, "ReceivedTime", ""))

    html_body = getattr(item, "HTMLBody", None)
    body = ""
    body_source = "plain text"

    if html_body:
        body = extract_text_from_html_body(str(html_body))
        if body:
            body_source = "HTML"

    if not body:
        body = clean_text(getattr(item, "Body", ""), max_length=10000)
        body_source = "plain text"
    else:
        body = clean_text(body, max_length=10000)
    body = fold_compat_cjk(body)

    return f"""
Email metadata:
Subject: {subject}
From name: {sender_name}
From email: {sender_email}
Received time: {received_time}
Body source: {body_source}

Email body:
{body}
""".strip()


# Shared budget for reasoning + visible output. The reasoning model spends tokens from the
# same pool, so a long prompt plus attachment context can exhaust it and return "".
SUMMARY_MAX_COMPLETION_TOKENS = 8000


def describe_empty_completion(response) -> str:
    """Explain why a completion came back empty, using finish_reason and token usage.

    Keeps the wording short because this string is shown in the Fetch tab live log.
    """
    parts = []

    try:
        finish_reason = response.choices[0].finish_reason
    except Exception:
        finish_reason = None

    if finish_reason:
        parts.append(f"finish_reason={finish_reason}")

    usage = getattr(response, "usage", None)
    if usage is not None:
        for label, attr in (("prompt", "prompt_tokens"), ("completion", "completion_tokens")):
            value = getattr(usage, attr, None)
            if value is not None:
                parts.append(f"{label}_tokens={value}")

        details = getattr(usage, "completion_tokens_details", None)
        reasoning_tokens = getattr(details, "reasoning_tokens", None) if details is not None else None
        if reasoning_tokens is not None:
            parts.append(f"reasoning_tokens={reasoning_tokens}")

    parts.append(f"limit={SUMMARY_MAX_COMPLETION_TOKENS}")

    if finish_reason == "length":
        parts.append("cause: token budget spent before any output, raise SUMMARY_MAX_COMPLETION_TOKENS")
    elif finish_reason == "content_filter":
        parts.append("cause: content filter")
    else:
        parts.append("cause: possible API refusal or rate limit")

    return ", ".join(parts)


def summarize_email_and_attachments(email_context: str, attachment_context: str) -> str:
    """Generate the final email summary using email body and attachment information."""
    # The editable part (instructions + student profile) comes from Settings and is
    # re-read on every call, so a saved prompt applies to the next email without a
    # restart. The safety rule and output format stay locked in backend.services.prompts.
    settings = load_settings()
    prompt = build_summary_prompt(settings, email_context, attachment_context)
    model = model_for("summary", settings)

    response = create_chat_completion(
        client,
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=SUMMARY_MAX_COMPLETION_TOKENS,
    )

    content = response.choices[0].message.content
    if not content or not content.strip():
        diagnostics = describe_empty_completion(response)
        print(f"[summarize] Empty summary from {model}. {diagnostics}")
        raise RuntimeError(f"LLM returned empty summary ({diagnostics})")
    content = fix_language_slips(content, settings.languages.summary_language, lambda request: _ask_for_language_fix(request, model))
    return stamp_summary_language(content, settings.languages.summary_language)


# The fix rewrites at most four short fields, so it needs far less than a summary.
LANGUAGE_FIX_MAX_COMPLETION_TOKENS = 4000


def _ask_for_language_fix(prompt: str, model: str) -> str:
    """One extra call, with the summary's model, when a reading-language field came back with Chinese in it."""
    try:
        response = create_chat_completion(
            client,
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=LANGUAGE_FIX_MAX_COMPLETION_TOKENS,
        )
        return response.choices[0].message.content or ""
    except Exception as error:  # the summary is still usable without the fix
        print(f"[summarize] Language fix skipped: {type(error).__name__}")
        return ""


def save_summary_to_markdown(item, summary: str) -> Path:
    """Save the final summary to a local Markdown file."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    subject = clean_text(getattr(item, "Subject", ""), max_length=80)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = safe_filename(f"{timestamp}_{subject}.md")

    output_path = OUTPUT_DIR / filename
    output_path.write_text(summary, encoding="utf-8")

    return output_path


def main() -> None:
    """Select one email, process its attachments, and generate a final summary."""
    print("=== CGU Mail Copilot: Step 5 ===")
    print(f"Run time: {datetime.now().isoformat(timespec='seconds')}")
    print(f"Summary model: {model_for('summary')}")
    print(f"Vision model: {model_for('vision')}")

    mail_items = get_latest_inbox_mail_items(limit=10)

    if not mail_items:
        print("No Outlook mail items were found.")
        return

    print_email_menu(mail_items)

    selected = input("Select one email number to summarize with attachments, or press Enter for email 1: ").strip()

    if not selected:
        selected_index = 1
    else:
        selected_index = int(selected)

    if selected_index < 1 or selected_index > len(mail_items):
        raise ValueError(f"Invalid selection: {selected_index}")

    selected_item = mail_items[selected_index - 1]

    print("\n=== Reading email body ===")
    email_context = build_email_metadata_and_body(selected_item)
    print(f"Email context length: {len(email_context):,} characters.")

    print("\n=== Saving attachments ===")
    saved_paths = save_attachments(selected_item)
    print(f"Saved {len(saved_paths)} attachment(s).")
    attachment_context = build_attachment_context(saved_paths)

    print("\n=== Calling CGU AIR API for final summary ===")
    final_summary = summarize_email_and_attachments(email_context, attachment_context)

    print("\n=== Final email summary ===")
    print(final_summary)

    output_path = save_summary_to_markdown(selected_item, final_summary)
    print(f"\nSummary saved to: {output_path}")


if __name__ == "__main__":
    main()