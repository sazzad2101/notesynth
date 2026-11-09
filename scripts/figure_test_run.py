"""
Figure test, step 2 (9 Nov 2026): can DeepSeek's vision find the figures on a page of notes by itself, box them
well enough to cut them out, and tell a real figure (anatomy diagram, floor plan, geometric sketch) from a doodle?

It runs on the test pages in data/figure-test/ (downloaded in step 1) that are listed in
scripts/figure_test_truth.json, in two ways:

  combined   one call that reads the page AND lists its figures (what NoteSynth would do in real use - no extra cost)
  figures    a separate call that only looks for figures (to see whether asking for less gives better boxes)

For every figure the model reports, it saves the cut-out twice: as the model boxed it, and "snapped" (the box
nudged to the edges of the ink around it, with OpenCV). Everything goes to data/figure-test/results/:

  <variant>/<page>.json          what the model answered (+ time and tokens)
  <variant>/<page>-figN.jpg      the cut-out as boxed by the model
  <variant>/<page>-figN-snap.jpg the snapped cut-out
  <variant>/<page>-boxes.jpg     the page with the boxes drawn on (red = kept, grey = dropped, green = snapped)
  results.json                   everything in one file, for scoring

Nothing in NoteSynth changes. Uses DEEPSEEK_API_KEY from .env (never printed). Roughly 84 calls, well under $0.20.

    .venv/bin/python scripts/figure_test_run.py            (or double-click FIGURE-TEST-2-RUN.command)
    .venv/bin/python scripts/figure_test_run.py --only anatomy-008.jpg
"""
import argparse
import base64
import io
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from PIL import Image, ImageDraw, ImageOps  # noqa: E402

from notesynth.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL  # noqa: E402

IMAGES = ROOT / "data" / "figure-test"
OUT = IMAGES / "results"
TRUTH = ROOT / "scripts" / "figure_test_truth.json"
MODEL = "deepseek-flash"
MAX_SIDE = 2048

ABOUT_FIGURES = """Find every drawing on the page: diagrams, sketches, illustrations, graphs, plans, geometric figures,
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
- "labels": the words written on or around the drawing, as a list."""

PROMPT_FIGURES = """This is a photo of a student's notes for the course "{subject}".
""" + ABOUT_FIGURES + """
Answer with JSON only, in this form: {{"figures": [ ... ]}}. If there are no drawings, answer {{"figures": []}}."""

PROMPT_COMBINED = """This is a photo of a student's notes for the course "{subject}". Do two things.
1. Transcribe all the writing on the page in reading order, keeping line breaks. Where a drawing sits, write
   [figure N] on its own line (N = its number in the list below) instead of describing it.
2. """ + ABOUT_FIGURES + """
Answer with JSON only, in this form: {{"transcription": "...", "figures": [ ... ]}}.
If there are no drawings, "figures" is []."""

PROMPTS = {"combined": PROMPT_COMBINED, "figures": PROMPT_FIGURES}


# ------------------------------------------------------------------ calling DeepSeek
def prepared(path: Path) -> tuple[Image.Image, str]:
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return img, base64.b64encode(buf.getvalue()).decode()


def ask(b64: str, prompt: str) -> tuple[str, dict, float]:
    body = {"model": MODEL, "temperature": 0, "max_tokens": 6000, "reasoning_effort": "none",
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}},
                {"type": "text", "text": prompt}]}]}
    with httpx.Client(base_url=DEEPSEEK_BASE_URL, timeout=180,
                      headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"}) as c:
        last = ""
        for wait in (0, 3, 10, 30):
            time.sleep(wait)
            t0 = time.time()
            r = c.post("/chat/completions", json=body)
            if r.status_code == 400 and "response_format" in body:      # JSON mode not allowed with pictures?
                body.pop("response_format")
                r = c.post("/chat/completions", json=body)
            if r.status_code in (429, 500, 502, 503, 504):
                last = f"busy ({r.status_code})"
                continue
            if r.status_code == 402:
                raise RuntimeError("DeepSeek balance too low - top up at platform.deepseek.com")
            if r.status_code >= 400:
                raise RuntimeError(f"DeepSeek said {r.status_code}: {r.text[:300]}")
            j = r.json()
            text = (j["choices"][0]["message"].get("content") or "").strip()
            if text:
                return text, j.get("usage") or {}, time.time() - t0
            last = "empty reply"
    raise RuntimeError(f"no answer ({last})")


def parse(text: str) -> dict:
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(t)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)
        return json.loads(m.group(0)) if m else {"figures": [], "_unreadable": text[:500]}


def to_fractions(box, w, h) -> list[float] | None:
    """The model's [x0,y0,x1,y1] -> fractions 0-1. Thousandths expected; plain pixels are handled too."""
    try:
        x0, y0, x1, y1 = [float(v) for v in box][:4]
    except (TypeError, ValueError):
        return None
    if max(x0, y0, x1, y1) <= 1.0:                     # already fractions
        sx, sy = 1.0, 1.0
    elif max(x0, x1) > 1000 or max(y0, y1) > 1000:      # pixels of the picture we sent
        sx, sy = float(w), float(h)
    else:
        sx, sy = 1000.0, 1000.0
    f = [x0 / sx, y0 / sy, x1 / sx, y1 / sy]
    f = [min(1.0, max(0.0, v)) for v in f]
    if f[2] < f[0]:
        f[0], f[2] = f[2], f[0]
    if f[3] < f[1]:
        f[1], f[3] = f[3], f[1]
    if f[2] - f[0] < 0.01 or f[3] - f[1] < 0.01:
        return None
    return f


# ------------------------------------------------------------------ snapping a box to the ink
def snap(img: Image.Image, f: list[float]) -> list[float]:
    """Nudge a box to the ink around it: take the ink blobs that lie mostly inside the model's box, and box them.
    The result stays within 4% of the page of the model's box, so one long page border can't swallow the page.
    A blob counts when at least 60% of its ink is inside the model's box (a page frame around it never is)."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return f
    w, h = img.size
    g = np.array(img.convert("L"))
    block = max(15, (min(w, h) // 30) | 1)
    ink = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, block, 12)
    k = max(3, min(w, h) // 120)
    ink = cv2.dilate(ink, np.ones((k, k), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    bx0, by0, bx1, by1 = f[0] * w, f[1] * h, f[2] * w, f[3] * h
    inside = np.bincount(labels[int(by0):int(by1) + 1, int(bx0):int(bx1) + 1].ravel(), minlength=n)
    keep = []
    for i in range(1, n):
        x, y, cw, ch, area = stats[i]
        if area < (w * h) * 0.00005:
            continue
        if inside[i] >= 0.6 * area:                     # most of this blob's ink is inside the model's box
            keep.append((x, y, x + cw, y + ch))
    if not keep:
        return f
    ux0, uy0 = min(b[0] for b in keep), min(b[1] for b in keep)
    ux1, uy1 = max(b[2] for b in keep), max(b[3] for b in keep)
    mx, my = 0.04 * w, 0.04 * h
    ux0, uy0 = max(ux0, bx0 - mx), max(uy0, by0 - my)
    ux1, uy1 = min(ux1, bx1 + mx), min(uy1, by1 + my)
    pad = 0.01
    return [round(float(v), 4) for v in (max(0.0, ux0 / w - pad), max(0.0, uy0 / h - pad), min(1.0, ux1 / w + pad), min(1.0, uy1 / h + pad))]


def crop(img: Image.Image, f: list[float]) -> Image.Image:
    w, h = img.size
    return img.crop((int(f[0] * w), int(f[1] * h), int(f[2] * w), int(f[3] * h)))


# ------------------------------------------------------------------ one page, one variant
def run_one(name: str, subject: str, variant: str) -> dict:
    out = OUT / variant
    stem = Path(name).stem
    img, b64 = prepared(IMAGES / name)
    rec = {"page": name, "variant": variant, "subject": subject, "figures": []}
    try:
        text, usage, secs = ask(b64, PROMPTS[variant].format(subject=subject))
    except Exception as e:
        rec["error"] = str(e)[:300]
        return rec
    data = parse(text)
    rec.update(seconds=round(secs, 1), usage=usage, raw=text[:20000])
    if variant == "combined":
        rec["transcription"] = str(data.get("transcription") or "")[:8000]
    figs = data.get("figures") if isinstance(data.get("figures"), list) else []
    pic = img.copy()
    d = ImageDraw.Draw(pic)
    w, h = img.size
    for i, fg in enumerate(figs, 1):
        if not isinstance(fg, dict):
            continue
        f = to_fractions(fg.get("box"), w, h)
        if not f:
            rec["figures"].append({"n": i, "box": None, "keep": bool(fg.get("keep")), "kind": fg.get("kind"),
                                   "caption": fg.get("caption"), "bad_box": fg.get("box")})
            continue
        s = snap(img, f)
        keep = fg.get("keep") is True or str(fg.get("keep")).lower() == "true"
        crop(img, f).save(out / f"{stem}-fig{i}.jpg", quality=85)
        crop(img, s).save(out / f"{stem}-fig{i}-snap.jpg", quality=85)
        rec["figures"].append({"n": i, "box": [round(v, 4) for v in f], "snapped": [round(v, 4) for v in s],
                               "keep": keep, "kind": fg.get("kind"), "caption": fg.get("caption"),
                               "labels": fg.get("labels")})
        line = max(3, w // 300)
        d.rectangle([s[0] * w, s[1] * h, s[2] * w, s[3] * h], outline=(30, 170, 60), width=line)
        d.rectangle([f[0] * w, f[1] * h, f[2] * w, f[3] * h], outline=(220, 30, 30) if keep else (130, 130, 130),
                    width=line)
        d.text((f[0] * w + 6, f[1] * h + 4), str(i), fill=(220, 30, 30))
    pic.thumbnail((1000, 1000))
    pic.save(out / f"{stem}-boxes.jpg", quality=82)
    (out / f"{stem}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="one page, e.g. anatomy-008.jpg")
    ap.add_argument("--variant", choices=list(PROMPTS), help="only this way of asking")
    args = ap.parse_args()
    if not DEEPSEEK_API_KEY:
        sys.exit("DEEPSEEK_API_KEY is empty - it should be in .env")
    pages = json.loads(TRUTH.read_text())["pages"]
    if args.only:
        pages = {args.only: pages[args.only]}
    missing = [p for p in pages if not (IMAGES / p).exists()]
    if missing:
        sys.exit(f"These test pictures are missing (run FIGURE-TEST-1-DOWNLOAD first): {', '.join(missing)}")
    variants = [args.variant] if args.variant else list(PROMPTS)
    for v in variants:
        (OUT / v).mkdir(parents=True, exist_ok=True)
    jobs = [(p, pages[p]["subject"], v) for v in variants for p in pages]
    print(f"Asking DeepSeek about {len(pages)} pages, {len(variants)} way(s) each = {len(jobs)} calls "
          f"(4 at a time; about 3-6 minutes)...\n")
    results, t0 = [], time.time()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for k, rec in enumerate(pool.map(lambda j: run_one(*j), jobs), 1):
            results.append(rec)
            if rec.get("error"):
                print(f"  {k:3}/{len(jobs)}  {rec['variant']:8}  {rec['page']:24}  FAILED: {rec['error']}")
            else:
                kept = sum(1 for f in rec["figures"] if f.get("keep"))
                print(f"  {k:3}/{len(jobs)}  {rec['variant']:8}  {rec['page']:24}  {len(rec['figures'])} drawing(s), "
                      f"{kept} kept   ({rec.get('seconds', 0)} s)")
    tok_in = sum((r.get("usage") or {}).get("prompt_tokens", 0) for r in results)
    tok_out = sum((r.get("usage") or {}).get("completion_tokens", 0) for r in results)
    summary = {"model": MODEL, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - t0),
               "tokens_in": tok_in, "tokens_out": tok_out, "results": results}
    (OUT / "results.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    failed = sum(1 for r in results if r.get("error"))
    print(f"\nFinished in {summary['seconds']} s. {len(results) - failed} answered, {failed} failed. "
          f"Tokens: {tok_in} in, {tok_out} out.")
    print(f"Results are in {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
