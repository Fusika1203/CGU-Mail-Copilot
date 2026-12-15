from __future__ import annotations

import base64
import os
import re
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF
import openpyxl
from docx import Document
from openai import OpenAI
from pypdf import PdfReader

from backend.services.prompts import build_summary_prompt, stamp_summary_language
from backend.services.settings_store import load_settings
from utils import clean_text, create_cgu_client, load_env_file, get_latest_inbox_mail_items, print_email_menu, safe_filename


# .env is the single source of truth: without overriding, a CGU_MODEL already present in
# the process environment (inherited from the shell) silently wins. Blank entries are skipped.
load_env_file(Path(__file__).resolve().parent / ".env")

CGU_API_KEY = os.getenv("CGU_API_KEY")
CGU_BASE_URL = os.getenv("CGU_BASE_URL", "https://air.cgu.edu.tw/mercuryapi/v1")
CGU_MODEL = os.getenv("CGU_MODEL", "gpt-5.6-luna")
CGU_VISION_MODEL = os.getenv("CGU_VISION_MODEL", "gpt-5.6-luna")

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
        filename = safe_filename(attachment.FileName)
        save_path = email_folder / filename

        if save_path.exists():
            save_path = email_folder / f"{save_path.stem}_{index}{save_path.suffix}"

        attachment.SaveAsFile(str(save_path))
        saved_paths.append(save_path)

    return saved_paths


def extract_text_from_pdf(path: Path, max_pages: int = 10) -> str:
    """Extract selectable text from a PDF file."""
    reader = PdfReader(str(path))
    text_parts = []

    page_count = min(max_pages, len(reader.pages))

    for page_index in range(page_count):
        page = reader.pages[page_index]
        page_text = page.extract_text() or ""
        page_text = page_text.strip()

        if page_text:
            text_parts.append(f"[Page {page_index + 1}]\n{page_text}")

    text = "\n\n".join(text_parts).strip()

    if not text:
        return "[No readable text extracted. This may be a scanned PDF or image-based poster.]"

    return clean_text(text, max_length=8000)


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

    return clean_text(text, max_length=8000)


def extract_text_from_txt(path: Path) -> str:
    """Extract text from a TXT or CSV file."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="big5", errors="ignore")

    return clean_text(text, max_length=8000)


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

    return clean_text(text, max_length=8000)


def render_pdf_page_to_png(pdf_path: Path, page_number: int = 0, zoom: float = 2.0) -> Path:
    """Render one PDF page into a PNG image."""
    RENDERED_PAGE_DIR.mkdir(parents=True, exist_ok=True)

    document = fitz.open(pdf_path)
    page = document.load_page(page_number)

    matrix = fitz.Matrix(zoom, zoom)
    pixmap = page.get_pixmap(matrix=matrix, alpha=False)

    output_path = RENDERED_PAGE_DIR / f"{pdf_path.stem}_page_{page_number + 1}.png"
    pixmap.save(output_path)

    document.close()
    return output_path


def render_pdf_pages_to_png(pdf_path: Path, max_pages: int = 3, zoom: float = 2.0) -> list[Path]:
    """Render multiple PDF pages into PNG images (up to max_pages)."""
    RENDERED_PAGE_DIR.mkdir(parents=True, exist_ok=True)

    document = fitz.open(pdf_path)
    page_count = min(max_pages, len(document))

    output_paths = []

    for page_number in range(page_count):
        page = document.load_page(page_number)
        matrix = fitz.Matrix(zoom, zoom)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)

        output_path = RENDERED_PAGE_DIR / f"{pdf_path.stem}_page_{page_number + 1}.png"
        pixmap.save(output_path)
        output_paths.append(output_path)

    document.close()
    return output_paths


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

    response = client.chat.completions.create(
        model=CGU_VISION_MODEL,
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
        print(f"[vision] Empty result from {CGU_VISION_MODEL} for {image_path.name}. {diagnostics}")
        return f"[Vision model returned no text for this image ({diagnostics}).]"

    return content


def process_attachment(path: Path) -> str:
    """Extract or summarize one attachment and return attachment context for final summary."""
    suffix = path.suffix.lower()

    try:
        if suffix == ".pdf":
            extracted_text = extract_text_from_pdf(path)

            if extracted_text.startswith("[No readable text extracted"):
                image_paths = render_pdf_pages_to_png(path, max_pages=3)
                page_summaries = []
                for i, image_path in enumerate(image_paths, start=1):
                    page_summary = summarize_image_attachment(image_path)
                    if len(image_paths) > 1:
                        page_summaries.append(f"[Page {i}]\n{page_summary}")
                    else:
                        page_summaries.append(page_summary)
                combined_summary = "\n\n".join(page_summaries)

                return f"""
Attachment name: {path.name}
Attachment type: image-based PDF ({len(image_paths)} page(s) processed)
Attachment summary from vision model:
{combined_summary}
""".strip()

            return f"""
Attachment name: {path.name}
Attachment type: PDF with selectable text
Extracted text:
{extracted_text}
""".strip()

        if suffix == ".docx":
            extracted_text = extract_text_from_docx(path)
            return f"""
Attachment name: {path.name}
Attachment type: DOCX
Extracted text:
{extracted_text}
""".strip()

        if suffix in [".txt", ".csv"]:
            extracted_text = extract_text_from_txt(path)
            return f"""
Attachment name: {path.name}
Attachment type: {suffix}
Extracted text:
{extracted_text}
""".strip()

        if suffix == ".xlsx":
            extracted_text = extract_text_from_xlsx(path)
            return f"""
Attachment name: {path.name}
Attachment type: XLSX spreadsheet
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
        return f"""
Attachment name: {path.name}
Attachment type: {suffix}
Status: Failed to process attachment.
Error: {error}
""".strip()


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

    response = client.chat.completions.create(
        model=CGU_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_completion_tokens=SUMMARY_MAX_COMPLETION_TOKENS,
    )

    content = response.choices[0].message.content
    if not content or not content.strip():
        diagnostics = describe_empty_completion(response)
        print(f"[summarize] Empty summary from {CGU_MODEL}. {diagnostics}")
        raise RuntimeError(f"LLM returned empty summary ({diagnostics})")
    return stamp_summary_language(content, settings.languages.summary_language)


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
    print(f"Text model: {CGU_MODEL}")
    print(f"Vision model: {CGU_VISION_MODEL}")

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

    if not saved_paths:
        print("No attachments found.")
        attachment_context = "No attachments."
    else:
        print(f"Saved {len(saved_paths)} attachment(s).")

        attachment_context_parts = []

        for path in saved_paths:
            print(f"\nProcessing attachment: {path.name}")
            processed = process_attachment(path)
            attachment_context_parts.append(processed)

        attachment_context = "\n\n" + ("-" * 80) + "\n\n"
        attachment_context = attachment_context.join(attachment_context_parts)
        attachment_context = clean_text(attachment_context, max_length=14000)

    print("\n=== Calling CGU AIR API for final summary ===")
    final_summary = summarize_email_and_attachments(email_context, attachment_context)

    print("\n=== Final email summary ===")
    print(final_summary)

    output_path = save_summary_to_markdown(selected_item, final_summary)
    print(f"\nSummary saved to: {output_path}")


if __name__ == "__main__":
    main()