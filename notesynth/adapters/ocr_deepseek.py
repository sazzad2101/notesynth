"""
Photo -> text, using DeepSeek's vision input (same key and balance as synthesis).

Chosen by spike 8 (15 Oct 2026) on Sazzad's own handwriting:
reasoning_effort="none" scored best (CER ~0.08, 2 s, ~$0.0003 per page).
With thinking on, the model spent 3,000-6,000 tokens "thinking" about a page and
either ran out of budget (empty reply) or did no better. Reading isn't reasoning.
"""
import base64
import io
import time

import httpx
from PIL import Image, ImageOps

from ..config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL

PROMPT = """Transcribe all handwritten content on this notebook page exactly as written.
Keep the line breaks and the reading order.
Write maths and chemistry in plain text: ^ for superscripts (r^2, R^1), sqrt( ) for square
roots, π for pi, -> for arrows, a/b for fractions.
For a drawing or diagram, write [diagram: short description] and transcribe any labels on it.
Ignore printed page templates (date boxes, weekday letters, ruled lines) and ignore faint
writing that shows through from the other side of the paper.
Do not correct, summarise or explain. Output the transcription only."""

# 4 Nov: pages that mix typed text and handwriting (tablet notes, slides written on). The typed text is passed in,
# so the model copies it exactly instead of re-reading it, and keeps everything in reading order.
MIXED_PROMPT = """This page mixes typed (printed) text and handwriting - for example notes written on lecture slides,
or typed and handwritten notes from a tablet. The typed text on the page is:
<<<
{typed}
>>>
Transcribe the WHOLE page in reading order (top to bottom, left to right), keeping each handwritten note next to
the typed text it belongs to. Copy the typed text exactly as given above.
Write maths and chemistry in plain text: ^ for superscripts, sqrt( ) for square roots, π for pi, -> for arrows,
a/b for fractions. For a drawing or diagram, write [diagram: short description] and transcribe any labels on it.
Do not correct, summarise or explain. Output the transcription only."""

ONLY_HANDWRITING_PROMPT = """This page is printed material (for example a lecture slide) with a student's handwriting
on it. The printed text on the page is:
<<<
{typed}
>>>
Transcribe ONLY what the student wrote by hand, in reading order. Leave out the printed text. If a handwritten
note only makes sense with the printed line it points at, start it with "(on: <a few words of that line>)".
Write maths in plain text: ^ for superscripts, sqrt( ), π, ->, a/b. For a hand-drawn diagram, write
[diagram: short description] and its labels. If there is no handwriting, output nothing.
Do not correct, summarise or explain. Output the transcription only."""

MAX_SIDE = 2048   # phone photos are bigger than the model needs; full detail is kept up to here


def _jpeg_b64(data: bytes) -> str:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")  # respect phone rotation
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


class DeepSeekOCR:
    provider = "deepseek"

    def __init__(self, model: str = "deepseek-flash", timeout: float = 120):
        if not DEEPSEEK_API_KEY:
            raise RuntimeError("DEEPSEEK_API_KEY is empty - add it to .env")
        self.model = model
        self.client = httpx.Client(base_url=DEEPSEEK_BASE_URL, timeout=timeout,
                                   headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"})
        self.last_usage: dict = {}

    def read(self, image_bytes: bytes, prompt: str | None = None, allow_empty: bool = False) -> str:
        body = {
            "model": self.model, "temperature": 0, "max_tokens": 6000, "reasoning_effort": "none",
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_jpeg_b64(image_bytes)}",
                                                    "detail": "high"}},
                {"type": "text", "text": prompt or PROMPT}]}],
        }
        last = ""
        for wait in (0, 3, 10, 30):
            time.sleep(wait)
            r = self.client.post("/chat/completions", json=body)
            if r.status_code in (429, 500, 502, 503, 504):
                last = f"busy ({r.status_code})"
                continue
            if r.status_code == 402:
                raise RuntimeError("DeepSeek balance too low - top up at platform.deepseek.com")
            r.raise_for_status()
            j = r.json()
            self.last_usage = j.get("usage") or {}
            text = (j["choices"][0]["message"].get("content") or "").strip()
            if text or allow_empty:
                return text
            last = "empty reply"
        raise RuntimeError(f"DeepSeek OCR gave no text ({last})")

    def read_page(self, image_bytes: bytes, typed: str = "", only_handwriting: bool = False) -> str:
        """A page that also has typed text (4 Nov). only_handwriting: leave the printed text out."""
        if not typed.strip():
            return self.read(image_bytes, allow_empty=only_handwriting)
        tmpl = ONLY_HANDWRITING_PROMPT if only_handwriting else MIXED_PROMPT
        return self.read(image_bytes, tmpl.format(typed=typed.strip()[:6000]), allow_empty=only_handwriting)
