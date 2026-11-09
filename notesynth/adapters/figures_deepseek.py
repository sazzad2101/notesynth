"""
Finding drawn figures on a page, using DeepSeek's vision input (same key as reading the page).

Chosen by the figure test (9 Nov 2026, docs/RESEARCH-LOG.md, scripts/figure_test_run.py): a SEPARATE call that only
looks for drawings did better than asking the reading call to list them too (42/42 pages right vs 37/42; the combined
call missed small figures and called an equation and a money table "figures"). About 1,150 tokens in, 105 out.
"""
import json
import re
import time

import httpx

from ..config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL
from .ocr_deepseek import _jpeg_b64

PROMPT = """This is a photo of a student's notes for the course "{subject}".
Find every drawing on the page: diagrams, sketches, illustrations, graphs, plans, geometric figures,
and also doodles. Handwriting, printed text, tables of text, page edges, stains, stamps, signatures and ruled lines
are NOT drawings.
For each drawing give:
- "box": [x0, y0, x1, y1] = the tightest box around the drawing INCLUDING its own labels and leader lines, as whole
  numbers from 0 to 1000 (x as thousandths of the image width, y as thousandths of the image height; 0,0 is the
  top-left corner, 1000,1000 the bottom-right). Do not include paragraphs of text that are not part of the drawing.
- "kind": a few words, e.g. "labelled anatomy diagram", "floor plan", "geometric sketch", "doodle".
- "keep": true if the drawing carries course content that a classmate would need to understand these notes (a
  diagram, a structure, a plan, a graph, a geometric figure, or an illustration of what the text describes);
  false if it is a doodle, decoration, decorative lettering, a scribble, or has nothing to do with the course.
- "caption": one short line saying what it shows, for someone reading the class notes.
- "labels": the words written on or around the drawing, as a list.
Answer with JSON only, in this form: {{"figures": [ ... ]}}. If there are no drawings, answer {{"figures": []}}."""


def parse(text: str) -> list[dict]:
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    try:
        data = json.loads(t)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)
        try:
            data = json.loads(m.group(0)) if m else {}
        except ValueError:
            data = {}
    figs = data.get("figures") if isinstance(data, dict) else None
    return [f for f in figs if isinstance(f, dict)] if isinstance(figs, list) else []


class DeepSeekFigures:
    provider = "deepseek"

    def __init__(self, model: str = "deepseek-flash", timeout: float = 90):
        if not DEEPSEEK_API_KEY:
            raise RuntimeError("DEEPSEEK_API_KEY is empty - add it to .env")
        self.model = model
        self.client = httpx.Client(base_url=DEEPSEEK_BASE_URL, timeout=timeout,
                                   headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"})
        self.json_mode = True

    def find(self, image_bytes: bytes, subject: str = "") -> list[dict]:
        """The drawings on the page: [{"box": [x0,y0,x1,y1] (0-1000), "kind", "keep", "caption", "labels"}]."""
        prompt = PROMPT.format(subject=(subject or "this course").replace('"', "'")[:200])
        body = {"model": self.model, "temperature": 0, "max_tokens": 3000, "reasoning_effort": "none",
                "messages": [{"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_jpeg_b64(image_bytes)}",
                                                        "detail": "high"}},
                    {"type": "text", "text": prompt}]}]}
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}
        for wait in (0, 3, 10):
            time.sleep(wait)
            r = self.client.post("/chat/completions", json=body)
            if r.status_code == 400 and "response_format" in body:     # JSON mode refused: ask without it
                self.json_mode = False
                body.pop("response_format")
                r = self.client.post("/chat/completions", json=body)
            if r.status_code in (429, 500, 502, 503, 504):
                continue
            r.raise_for_status()
            return parse(r.json()["choices"][0]["message"].get("content") or "")
        raise RuntimeError("DeepSeek was busy")
