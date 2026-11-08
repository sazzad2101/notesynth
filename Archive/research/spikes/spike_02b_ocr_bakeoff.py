"""
Spike 2b - Which OCR actually reads YOUR handwriting?

Plain English: there are three different ways to turn a photo of your notes
into text, and they fail in different ways. This runs all three on the same
image and scores them against what the page really says, so the choice is
made on evidence rather than on which one sounds newest.

  1. TrOCR          - the Investigation Report's baseline. Reads ONE LINE at a
                      time, so a whole page is a hard case for it. Benchmarked
                      regardless, because IR section 2.1.3 rests on it.
  2. Gemini vision  - takes the whole page at once. No new dependency: the key
                      and the SDK are already here.
  3. PaddleOCR-VL   - open weights, 0.9B, whole-page. Self-hosted, so nothing
                      leaves the machine. Needs installing (see below).

USAGE
    python spikes/spike_02b_ocr_bakeoff.py page.jpg
    python spikes/spike_02b_ocr_bakeoff.py page.jpg --truth page.txt

Write out what the page ACTUALLY says into page.txt first. Without it you get
transcriptions to eyeball; with it you get a character error rate you can put
in the report.

CER (character error rate) = edits needed to fix the output, divided by the
length of the truth. 0.00 is perfect. Below ~0.10 is usable. Above ~0.30 means
the text is too mangled to attribute claims to anyone safely.
"""

import argparse
import json
import sys
import time
from pathlib import Path

RESULTS = Path(__file__).parent / "ocr_bakeoff_results.json"

# The Gemini model id moves faster than this file does. If a call fails with an
# unknown-model error, run with --list-models and paste in whatever is current.
import os as _os
GEMINI_MODEL = _os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

PROMPT = (
    "Transcribe every word of handwriting in this image, exactly as written.\n"
    "Keep the original line breaks. Do not correct spelling, do not tidy the "
    "grammar, do not summarise, do not add commentary.\n"
    "If a word is genuinely illegible, write [?] in its place."
)


# ---------------------------------------------------------------- scoring

def cer(truth: str, hyp: str) -> float:
    """Character error rate via edit distance. No extra dependency."""
    a = " ".join(truth.split())
    b = " ".join(hyp.split())
    if not a:
        return float("nan")
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / len(a)


# ---------------------------------------------------------------- engines

def run_trocr(path: Path) -> str:
    import torch
    from PIL import Image
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel

    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    name = "microsoft/trocr-base-handwritten"
    try:
        proc = TrOCRProcessor.from_pretrained(name)
    except ValueError:
        # transformers 5 can't rebuild this repo's old tokenizer files. TrOCR uses the
        # same byte-level BPE vocabulary as RoBERTa, so borrow RoBERTa's ready-made one.
        from transformers import AutoImageProcessor, AutoTokenizer
        proc = TrOCRProcessor(image_processor=AutoImageProcessor.from_pretrained(name),
                              tokenizer=AutoTokenizer.from_pretrained("FacebookAI/roberta-base"))
    model = VisionEncoderDecoderModel.from_pretrained(name).to(dev)

    image = Image.open(path).convert("RGB")
    px = proc(images=image, return_tensors="pt").pixel_values.to(dev)
    ids = model.generate(px, max_new_tokens=128)
    return proc.batch_decode(ids, skip_special_tokens=True)[0]


def run_gemini(path: Path) -> str:
    import os
    from dotenv import load_dotenv
    from google import genai
    from google.genai import types

    load_dotenv(Path(__file__).parent.parent / ".env")
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not set in .env")

    client = genai.Client(api_key=key)
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    part = types.Part.from_bytes(data=path.read_bytes(), mime_type=mime)

    backups = [m for m in os.getenv("GEMINI_FALLBACKS", "").split(",") if m]
    busy = ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded")
    last = None
    for m in [GEMINI_MODEL] + [b for b in backups if b != GEMINI_MODEL]:
        for wait in (0, 5, 15, 30):
            if wait:
                print(f"  server busy, retrying {m} in {wait}s...", flush=True)
                time.sleep(wait)
            try:
                resp = client.models.generate_content(
                    model=m,
                    contents=[part, PROMPT],
                    config=types.GenerateContentConfig(temperature=0.0),
                )
                if m != GEMINI_MODEL:
                    print(f"  (answered by backup model {m})")
                return (resp.text or "").strip()
            except Exception as e:
                last = e
                if not any(x in str(e) for x in busy):
                    raise
    raise last


def run_paddle(path: Path) -> str:
    """
    PaddleOCR-VL, 0.9B, whole-page, Apache 2.0.

    Not installed by default. Install it first:
        pip install paddleocr

    PaddlePaddle on Apple Silicon has historically been awkward. If it will not
    install, check the current model card - there are community ports of the
    weights that load through transformers instead, which may be the smoother
    route on a Mac.
    """
    from paddleocr import PaddleOCR

    ocr = PaddleOCR(use_textline_orientation=True, lang="en")
    result = ocr.predict(str(path))
    lines = []
    for page in result:
        for text in page.get("rec_texts", []):
            lines.append(text)
    return "\n".join(lines)


ENGINES = {
    "trocr": run_trocr,
    "gemini": run_gemini,
    "paddleocr-vl": run_paddle,
}


# ---------------------------------------------------------------- main

def list_models() -> None:
    import os
    from dotenv import load_dotenv
    from google import genai

    load_dotenv(Path(__file__).parent.parent / ".env")
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    print("Models available to your key:\n")
    for m in client.models.list():
        name = getattr(m, "name", str(m))
        if "embed" not in name:
            print(" ", name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?", help="photo of your handwritten notes")
    ap.add_argument("--truth", help="text file holding what the page really says")
    ap.add_argument("--only", help="run one engine: " + ", ".join(ENGINES))
    ap.add_argument("--list-models", action="store_true")
    args = ap.parse_args()

    if args.list_models:
        list_models()
        return
    if not args.image:
        ap.error("give me an image, or use --list-models")

    path = Path(args.image)
    if not path.exists():
        sys.exit(f"No such file: {path}")

    truth = Path(args.truth).read_text().strip() if args.truth else None
    if truth is None:
        print("No --truth given: you get transcriptions, not scores.\n")

    chosen = [args.only] if args.only else list(ENGINES)
    results = {}

    for name in chosen:
        print(f"\n{'=' * 62}\n{name}\n{'=' * 62}")
        t0 = time.time()
        try:
            text = ENGINES[name](path)
            secs = time.time() - t0
            print(text or "(empty)")
            entry = {"seconds": round(secs, 1), "chars": len(text), "text": text}
            if truth:
                score = cer(truth, text)
                entry["cer"] = round(score, 4)
                print(f"\n  CER {score:.3f}   {secs:.1f}s")
            else:
                print(f"\n  {secs:.1f}s, {len(text)} chars")
            results[name] = entry
        except Exception as e:
            print(f"  FAILED: {type(e).__name__}: {e}")
            results[name] = {"error": f"{type(e).__name__}: {e}"}

    RESULTS.write_text(json.dumps(results, indent=2))
    print(f"\n{'=' * 62}")

    if truth:
        scored = [(v["cer"], k) for k, v in results.items() if "cer" in v]
        if scored:
            print("\nRanked by character error rate (lower is better):\n")
            for score, name in sorted(scored):
                verdict = "usable" if score < 0.10 else ("marginal" if score < 0.30 else "too mangled to attribute")
                print(f"  {name:16} {score:.3f}   {verdict}")
            print("\nThat ranking is the evidence IR section 2.3.1 asks for before")
            print("changing the recognition choice. It belongs in Chapter 4.")

    print(f"\nFull output saved to {RESULTS.name}")


if __name__ == "__main__":
    main()
