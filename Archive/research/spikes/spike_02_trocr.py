"""
Spike 2 — Can TrOCR actually read YOUR handwriting?

Plain English: TrOCR is a pre-trained model that turns a picture of handwriting
into text. The catch is that it was trained on neat, single lines of handwriting
scanned flat. A phone photo of a whole notebook page is a much harder problem.

This spike tells you honestly how big that gap is, BEFORE you build a pipeline
that assumes it works.

Usage:
    python spikes/spike_02_trocr.py path/to/your_photo.jpg

Read the output critically. If it produces nonsense on a full page, that is the
expected result, not a failure - it means you need line segmentation first, or
the cloud OCR fallback your report already documents (IR section 2.3.5.1).
"""
import sys
from pathlib import Path

import torch
from PIL import Image
from transformers import TrOCRProcessor, VisionEncoderDecoderModel

MODEL = "microsoft/trocr-base-handwritten"


def device():
    return "mps" if torch.backends.mps.is_available() else "cpu"


def transcribe(image_path: Path) -> str:
    dev = device()
    print(f"Loading {MODEL} on {dev} (first run downloads ~1.3GB)...")
    processor = TrOCRProcessor.from_pretrained(MODEL)
    model = VisionEncoderDecoderModel.from_pretrained(MODEL).to(dev)

    image = Image.open(image_path).convert("RGB")
    print(f"Image: {image.size[0]}x{image.size[1]}px")

    pixel_values = processor(images=image, return_tensors="pt").pixel_values.to(dev)
    ids = model.generate(pixel_values, max_new_tokens=64)
    return processor.batch_decode(ids, skip_special_tokens=True)[0]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: python spikes/spike_02_trocr.py <image path>")

    path = Path(sys.argv[1])
    if not path.exists():
        sys.exit(f"No such file: {path}")

    text = transcribe(path)
    print("\n--- TRANSCRIPTION ---")
    print(text or "(empty)")
    print("---------------------")
    print("\nNow compare against what the page actually says.")
    print("A full page producing one garbled line is the EXPECTED result -")
    print("TrOCR reads one line at a time. That finding shapes Sprint B.")
