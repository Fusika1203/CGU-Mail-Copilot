"""Tests for the summary pipeline: reading attachments (PDF pages, .doc, .odt, .pptx), the size
budget, rate-limit retries, and the fix for Chinese left in the reading-language fields.

Runs WITHOUT pytest (``python tests/test_pipeline.py`` from the project root; it sets a dummy
CGU_API_KEY when none is set, because email_processor needs one at import), and every check is
a plain ``test_*`` function so pytest also finds them.

No CGU AIR calls: the models are fakes, and every file is built in a temp folder, so this
never touches data/ or the token quota. All text is fictional.
"""
from __future__ import annotations

import io
import os
import struct
import sys
import tempfile
import types
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("CGU_API_KEY", "dummy")

import fitz  # noqa: E402

import email_processor as ep  # noqa: E402
from backend.deps import extract_field, replace_field  # noqa: E402
from backend.services.language_check import fix_language_slips, han_slips  # noqa: E402
from backend.services import model_routing  # noqa: E402
from backend.services.llm_calls import create_chat_completion, is_transient_api_error, rate_limit_delay  # noqa: E402
from backend.services.settings_store import AppSettings  # noqa: E402
from utils import fold_compat_cjk  # noqa: E402

LONG_TEXT = (
    "Fictional notice from the Demo Office of Student Affairs. Applications for the demo "
    "scholarship close on 2026-12-15. Submit the form and a transcript to room 101."
)


class _FakeVision:
    """Stands in for summarize_image_attachment and remembers which pages it read."""

    def __init__(self):
        self.calls = []

    def __call__(self, image_path):
        image_path = Path(image_path)
        assert image_path.exists()
        self.calls.append(image_path.name.rsplit("_", 1)[0] + ".png")  # drop the unique suffix
        return f"VISION TEXT {len(self.calls)}"


def _with_fake_vision(test):
    def run():
        fake = _FakeVision()
        saved = (ep.summarize_image_attachment, ep.RENDERED_PAGE_DIR)
        with tempfile.TemporaryDirectory() as tmp:
            ep.summarize_image_attachment = fake
            ep.RENDERED_PAGE_DIR = Path(tmp) / "pages"
            try:
                test(Path(tmp), fake)
            finally:
                ep.summarize_image_attachment, ep.RENDERED_PAGE_DIR = saved
    run.__name__ = test.__name__
    return run


def _add_picture(page, rect=None):
    pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 60), 0)
    pixmap.set_rect(pixmap.irect, (200, 30, 30))
    page.insert_image(rect or page.rect, pixmap=pixmap)


def _save_pdf(path: Path, pages) -> Path:
    """pages: list of (text, picture) where picture is None, "full" or "corner"."""
    document = fitz.open()
    for text, picture in pages:
        page = document.new_page()
        if picture == "full":
            _add_picture(page)
        elif picture == "corner":
            _add_picture(page, fitz.Rect(0, 0, 80, 80))
        if text:
            page.insert_textbox(fitz.Rect(40, 40, 560, 800), text, fontsize=9)
    document.save(path)
    document.close()
    return path


# ── Saving attachments ───────────────────────────────────────────────────────

def test_a_long_attachment_name_is_cut_to_fit_a_windows_path():
    folder = Path("C:/") / ("f" * 180)
    name = "Leaving procedures for graduate students 離校手續 " * 4 + "(Deadline February 03, 2027).pdf"
    path = ep.attachment_path(folder, name, 1)
    assert len(str(path)) <= ep.MAX_PATH_CHARS and path.suffix == ".pdf" and path.name.startswith("Leaving procedures")
    assert ep.attachment_path(folder, "form 1.docx", 1) == folder / "form 1.docx"


def test_two_attachments_with_the_same_start_keep_their_own_file():
    with tempfile.TemporaryDirectory() as tmp:
        first, second = "n" * 300 + "1.pdf", "n" * 300 + "2.pdf"
        saved = ep.attachment_path(Path(tmp), first, 1)
        saved.write_bytes(b"first")
        other = ep.attachment_path(Path(tmp), second, 2)
        assert other != saved and not other.exists() and len(str(other)) < 260


# ── PDF pages ────────────────────────────────────────────────────────────────

@_with_fake_vision
def test_pdf_with_text_is_read_without_vision(tmp, vision):
    pdf = _save_pdf(tmp / "notice.pdf", [(LONG_TEXT, None), (LONG_TEXT, "corner")])
    description, text = ep.read_pdf(pdf)
    assert vision.calls == []
    assert description == "PDF with selectable text"
    assert "[Page 1]" in text and "[Page 2]" in text and "2026-12-15" in text


@_with_fake_vision
def test_scanned_page_with_a_stamp_goes_to_the_vision_model(tmp, vision):
    # Page 2 is a scan with a one-line text layer: before, only that line reached the summary.
    pdf = _save_pdf(tmp / "mixed.pdf", [(LONG_TEXT, None), ("Received 1150101", "full"), ("", None)])
    description, text = ep.read_pdf(pdf)
    assert vision.calls == ["mixed_page_2.png"], vision.calls
    assert "page(s) 2 are scans or posters" in description
    assert "[Page 1]\n" in text and "[Page 2, read from the page image by the vision model]\nVISION TEXT 1" in text
    assert "Received 1150101" not in text  # the vision model reads the whole page instead
    assert "[Page 3]" not in text  # a blank page needs nothing
    assert list((tmp / "pages").iterdir()) == []  # rendered pages are deleted after reading


@_with_fake_vision
def test_poster_with_a_title_over_a_picture_goes_to_the_vision_model(tmp, vision):
    title = "Fictional Demo Hackathon 2026. Team sign-up details are on the poster below. " * 2
    pdf = _save_pdf(tmp / "poster.pdf", [(title, "full")])
    ep.read_pdf(pdf)
    assert vision.calls == ["poster_page_1.png"]


@_with_fake_vision
def test_vision_pages_per_pdf_are_capped(tmp, vision):
    pdf = _save_pdf(tmp / "scans.pdf", [("", "full")] * (ep.PDF_MAX_VISION_PAGES + 2))
    _, text = ep.read_pdf(pdf)
    assert len(vision.calls) == ep.PDF_MAX_VISION_PAGES
    unread = ", ".join(str(n) for n in range(ep.PDF_MAX_VISION_PAGES + 1, ep.PDF_MAX_VISION_PAGES + 3))
    assert f"[The pictures on page(s) {unread} were not read.]" in text


def test_garbled_text_layer_is_recognized():
    assert ep.garbled_share("115年12月15日前繳交申請表。Apply by 2026-12-15.") == 0
    # What pypdf returned for a real CGU poster whose font has no Unicode map.
    assert ep.garbled_share("ላ೥ ɿ ץظ查࡞ ཧᢛհ໘ಋ᧸") > 0.5
    # Symbol-font bullets are not garbage.
    assert ep.garbled_share(" 申請資格  繳交期限") == 0


def test_kangxi_radicals_become_normal_characters():
    assert fold_compat_cjk("⺠國115年12⽉15⽇（⼀）") == "民國115年12月15日（一）"
    assert fold_compat_cjk("理事⻑") == "理事長"
    assert fold_compat_cjk("plain text 2026-12-15") == "plain text 2026-12-15"


# ── Office files ─────────────────────────────────────────────────────────────

ODT_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE doc [<!ENTITY secret SYSTEM "SECRET_PATH">]>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
  xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
  xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0">
<office:body><office:text>
<text:h>示範學位袍借用流程</text:h>
<text:p>請於期限內申請。&secret;</text:p>
<table:table>
<table:table-row><table:table-cell><text:p>填單</text:p></table:table-cell><table:table-cell><text:p>5/18-5/19</text:p></table:table-cell></table:table-row>
<table:table-row><table:table-cell><text:p>歸還</text:p></table:table-cell><table:table-cell><text:p>6/01</text:p></table:table-cell></table:table-row>
</table:table>
</office:text></office:body></office:document-content>"""


def test_odt_keeps_table_rows_and_ignores_external_entities():
    with tempfile.TemporaryDirectory() as tmp:
        secret = Path(tmp) / "secret.txt"
        secret.write_text("TOP-SECRET-VALUE", encoding="utf-8")
        odt = Path(tmp) / "流程.odt"
        with zipfile.ZipFile(odt, "w") as archive:
            archive.writestr("content.xml", ODT_CONTENT.replace("SECRET_PATH", secret.as_uri()))
        text = ep.extract_text_from_odt(odt)
    lines = text.splitlines()
    assert lines[0] == "示範學位袍借用流程" and lines[2:] == ["填單 | 5/18-5/19", "歸還 | 6/01"], text
    # The entity is left as written: a file named in an attachment is never read.
    assert lines[1] == "請於期限內申請。&secret;" and "TOP-SECRET" not in text


def _slide(text: str) -> str:
    return (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree><p:sp><p:txBody>'
        f"<a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    )


def test_pptx_slides_are_read_in_order():
    with tempfile.TemporaryDirectory() as tmp:
        pptx = Path(tmp) / "talk.pptx"
        with zipfile.ZipFile(pptx, "w") as archive:
            archive.writestr("ppt/slides/slide10.xml", _slide("Ten"))
            archive.writestr("ppt/slides/slide2.xml", _slide("Two"))
            archive.writestr("ppt/slides/slide1.xml", _slide("Demo talk on 2026-12-20"))
        text = ep.extract_text_from_pptx(pptx)
    assert text == "[Slide 1]\nDemo talk on 2026-12-20\n\n[Slide 2]\nTwo\n\n[Slide 3]\nTen", text


def _word_document(pieces: list[tuple[str, bool]]) -> tuple[bytes, bytes]:
    """A minimal Word 97 WordDocument stream and 1Table stream holding ``pieces``.

    Each piece is (text, compressed): compressed pieces are 8-bit, the others UTF-16.
    """
    csw, cslw, pairs = 14, 22, 93
    fib_size = 32 + 2 + csw * 2 + 2 + cslw * 4 + 2 + pairs * 8
    body = b""
    descriptors = []
    positions = [0]
    for text, compressed in pieces:
        offset = fib_size + len(body)
        if compressed:
            body += text.encode("cp1252")
            descriptors.append(struct.pack("<HIH", 0, (offset * 2) | 0x40000000, 0))
        else:
            body += text.encode("utf-16-le")
            descriptors.append(struct.pack("<HIH", 0, offset, 0))
        positions.append(positions[-1] + len(text))
    plc = b"".join(struct.pack("<I", p) for p in positions) + b"".join(descriptors)
    clx = b"\x01" + struct.pack("<H", 2) + b"\x00\x00" + b"\x02" + struct.pack("<I", len(plc)) + plc
    table = b"\x00" * 16 + clx
    fib = bytearray(fib_size)
    fib[0:2] = struct.pack("<H", 0xA5EC)
    fib[0x0A:0x0C] = struct.pack("<H", 0x0200)  # the table stream is 1Table
    pos = 32
    fib[pos:pos + 2] = struct.pack("<H", csw)
    pos += 2 + csw * 2
    fib[pos:pos + 2] = struct.pack("<H", cslw)
    pos += 2 + cslw * 4
    fib[pos:pos + 2] = struct.pack("<H", pairs)
    pos += 2
    fib[pos + 33 * 8:pos + 33 * 8 + 8] = struct.pack("<II", 16, len(clx))
    return bytes(fib) + body, table


class _FakeOle:
    def __init__(self, streams):
        self.streams = streams

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def exists(self, name):
        return name in self.streams

    def openstream(self, name):
        return io.BytesIO(self.streams[name])


def test_doc_text_comes_from_the_piece_table():
    word, table = _word_document([
        ("示範公告：115年12月15日前繳交\r", False),
        ("Form\x07Room 101\x07\x07\r", True),
        ('\x13 HYPERLINK "https://demo.cgu.edu.tw" \x14demo.cgu.edu.tw\x15\r', True),
    ])
    streams = {"WordDocument": word, "1Table": table}
    saved = sys.modules.get("olefile")
    sys.modules["olefile"] = types.SimpleNamespace(OleFileIO=lambda path: _FakeOle(streams))
    try:
        text = ep.extract_text_from_doc(Path("demo.doc"))
    finally:
        if saved is None:
            sys.modules.pop("olefile", None)
        else:
            sys.modules["olefile"] = saved
    assert text.splitlines() == ["示範公告：115年12月15日前繳交", "Form | Room 101", "demo.cgu.edu.tw"], text


# ── budget and errors ────────────────────────────────────────────────────────

def test_long_first_attachment_no_longer_hides_the_last_one():
    parts = ["A" * 25000, "B" * 4000, "C" * 6000]
    shared = ep.share_budget(parts, 30000)
    assert shared[1] == parts[1] and shared[2] == parts[2]
    assert shared[0].startswith("A" * 19000) and shared[0].endswith("[Content truncated.]")
    assert ep.share_budget(["short", "parts"], 30000) == ["short", "parts"]


class _ApiError(Exception):
    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code


def test_rate_limit_failure_is_raised_not_saved():
    saved = ep.summarize_image_attachment
    try:
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "poster.png"
            image.write_bytes(b"not really a png")

            def limited(_):
                raise _ApiError(429, "同時進行的請求已達上限（2 個），請等前面的請求完成")

            ep.summarize_image_attachment = limited
            try:
                ep.process_attachment(image)
                raise AssertionError("a rate limit must reach the fetch, which then retries the email later")
            except _ApiError:
                pass

            def broken(_):
                raise ValueError("cannot decode image")

            ep.summarize_image_attachment = broken
            assert "Status: Failed to process attachment." in ep.process_attachment(image)
    finally:
        ep.summarize_image_attachment = saved


class _FakeCompletions:
    def __init__(self, errors):
        self.errors = list(errors)
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return {"ok": kwargs["model"]}


def _fake_client(errors):
    completions = _FakeCompletions(errors)
    return types.SimpleNamespace(chat=types.SimpleNamespace(completions=completions)), completions


def test_rate_limits_are_waited_out():
    client, completions = _fake_client([
        _ApiError(429, "MercuryAPI：同時進行的請求已達上限（2 個），請等前面的請求完成"),
        _ApiError(429, "MercuryAPI：每分鐘請求數已達上限（30 次），請 46 秒後再試"),
    ])
    waits = []
    result = create_chat_completion(client, sleep=waits.append, model="demo-model", messages=[])
    assert result == {"ok": "demo-model"} and completions.calls == 3
    assert waits == [3.0, 47.0], waits


def test_other_errors_and_long_waits_are_not_retried():
    client, completions = _fake_client([_ApiError(401, "invalid key")])
    try:
        create_chat_completion(client, sleep=lambda s: None, model="m", messages=[])
        raise AssertionError("a 401 must not be retried")
    except _ApiError:
        assert completions.calls == 1
    client, completions = _fake_client([_ApiError(429, "請 50 秒後再試")] * 3)
    try:
        create_chat_completion(client, max_wait=60, sleep=lambda s: None, model="m", messages=[])
        raise AssertionError("waiting more than max_wait must give up")
    except _ApiError:
        assert completions.calls == 2
    assert rate_limit_delay(ValueError("x"), 0) is None
    assert is_transient_api_error(_ApiError(429, "x")) and not is_transient_api_error(ValueError("x"))


# ── Chinese left in the reading-language fields ─────────────────────────────

SLIPPED = """Priority: Low
Email type: event
One-sentence summary: Phòng Đào tạo (教務處) tổ chức chuỗi buổi講座 trực tuyến từ 2026-09-23.
Detailed summary: 示範大樓 6 樓於 2026-05-09 停水。
Short English summary: An online seminar series starts on 2026-09-23.
Required actions: No action required
Required actions (English): No action required
Deadline or important date: 2026-09-23
Suggested next step: Liên hệ người phụ trách (王小明) nếu cần.
Suggested next step (English): Contact the organizer if needed."""

FIXED_REPLY = """One-sentence summary: Phòng Đào tạo (教務處) tổ chức chuỗi buổi nói chuyện chuyên đề trực tuyến từ 2026-09-23.
Detailed summary: Tòa nhà Demo tầng 6 cúp nước ngày 2026-05-09."""


def test_chinese_outside_parentheses_is_a_slip_only_for_other_languages():
    assert han_slips(SLIPPED, "Vietnamese") == ["One-sentence summary", "Detailed summary"]
    assert han_slips(SLIPPED, "Thai") == ["One-sentence summary", "Detailed summary"]
    assert han_slips(SLIPPED, "Traditional Chinese") == [] and han_slips(SLIPPED, "Japanese") == []


def test_slipped_fields_are_rewritten_and_the_rest_is_kept():
    prompts_seen = []

    def ask(prompt):
        prompts_seen.append(prompt)
        return FIXED_REPLY

    fixed = fix_language_slips(SLIPPED, "Vietnamese", ask)
    assert len(prompts_seen) == 1 and "written in Vietnamese" in prompts_seen[0]
    assert "buổi講座" in prompts_seen[0] and "Suggested next step:" not in prompts_seen[0]
    assert han_slips(fixed, "Vietnamese") == []
    assert extract_field(fixed, "Detailed summary") == "Tòa nhà Demo tầng 6 cúp nước ngày 2026-05-09."
    for field in ("Short English summary", "Required actions (English)", "Deadline or important date", "Suggested next step"):
        assert extract_field(fixed, field) == extract_field(SLIPPED, field), field


def test_a_bad_fix_changes_nothing_and_a_clean_summary_costs_no_call():
    assert fix_language_slips(SLIPPED, "Vietnamese", lambda prompt: "") == SLIPPED
    still_chinese = "One-sentence summary: 教務處講座\nDetailed summary: 示範大樓停水停水停水停水停水"
    assert fix_language_slips(SLIPPED, "Vietnamese", lambda prompt: still_chinese) == SLIPPED

    def never(prompt):
        raise AssertionError("no call when nothing slipped")

    clean = SLIPPED.replace("buổi講座", "buổi nói chuyện").replace("示範大樓 6 樓於 2026-05-09 停水。", "Cúp nước.")
    assert fix_language_slips(clean, "Vietnamese", never) == clean


def test_replace_field_keeps_bullets_and_the_next_label():
    summary = "Required actions:\n- Nop don\n- Nop bang diem\nRequired actions (English):\n- Apply\n- Send a transcript"
    out = replace_field(summary, "Required actions", "- Nộp đơn\n- Nộp bảng điểm")
    assert out == "Required actions:\n- Nộp đơn\n- Nộp bảng điểm\nRequired actions (English):\n- Apply\n- Send a transcript"
    assert replace_field(summary, "Deadline or important date", "2026-12-15") == summary


class _ScriptedClient:
    """A fake CGU AIR client that answers each call with the next scripted reply."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []
        self.models = []
        self.chat = types.SimpleNamespace(completions=self)

    def create(self, **kwargs):
        self.models.append(kwargs["model"])
        self.prompts.append(kwargs["messages"][0]["content"] if isinstance(kwargs["messages"][0]["content"], str) else "")
        content = self.replies.pop(0)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content), finish_reason="stop")])


def test_summary_with_chinese_left_gets_one_fix_call():
    saved = (ep.client, ep.load_settings)
    for language, calls in (("Vietnamese", 2), ("Traditional Chinese", 1)):
        fake = _ScriptedClient([SLIPPED, FIXED_REPLY])
        ep.client = fake
        ep.load_settings = lambda: AppSettings.model_validate({"languages": {"summary_language": language}})
        try:
            summary = ep.summarize_email_and_attachments("Email body", "No attachments.")
        finally:
            ep.client, ep.load_settings = saved
        assert len(fake.prompts) == calls, (language, len(fake.prompts))
        assert summary.splitlines()[0] == f"Summary language: {language}"
        assert ("buổi講座" in summary) is (language == "Traditional Chinese")
        assert fake.models == ["gpt-6.2-sol"] * calls  # the fix uses the summary's model


def test_summary_and_pictures_use_the_models_from_settings():
    saved = (ep.client, ep.load_settings, model_routing.load_settings)
    chosen = AppSettings.model_validate({"models": {"preset": "custom", "summary": "gpt-6.1-sol", "vision": "gemma-4-26b-a4b-it"}})
    fake = _ScriptedClient(["Extracted key text: Demo", "Priority: Low"])
    ep.client, ep.load_settings = fake, lambda: chosen
    model_routing.load_settings = lambda: chosen
    try:
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "poster.png"
            fitz.open().new_page(width=50, height=50).get_pixmap().save(image)
            ep.summarize_image_attachment(image)
        ep.summarize_email_and_attachments("Email body", "No attachments.")
    finally:
        ep.client, ep.load_settings, model_routing.load_settings = saved
    assert fake.models == ["gemma-4-26b-a4b-it", "gpt-6.1-sol"]


def _main():
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    passed = failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL  {name}: {type(exc).__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed, {passed + failed} total")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())
