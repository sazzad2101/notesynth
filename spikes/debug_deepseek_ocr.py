"""Why does DeepSeek return empty text for hw1? Tries 5 variants, records what came back."""
import base64, io, os, sys, time
from pathlib import Path
import httpx
from dotenv import load_dotenv
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(Path(__file__).parent))
from spike_08_ocr_bakeoff import PROMPT  # noqa: E402

KEY = os.getenv("DEEPSEEK_API_KEY")
IMG = Path(__file__).parent / "hw1.jpeg"


def b64(img: Image.Image) -> str:
    buf = io.BytesIO(); img.convert("RGB").save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


full = Image.open(IMG)
small = full.copy(); small.thumbnail((1024, 1024))
SIMPLE = "Transcribe the handwritten text in this image."

VARIANTS = [
    ("A same as bake-off, bigger reply budget (8000)", full, "high", PROMPT, 8000),
    ("B detail=low (512px)", full, "low", PROMPT, 8000),
    ("C image shrunk to 1024px", small, "auto", PROMPT, 8000),
    ("D simple prompt", full, "high", SIMPLE, 8000),
    ("E simple prompt + shrunk image", small, "auto", SIMPLE, 8000),
]
lines = []
for name, img, detail, prompt, mt in VARIANTS:
    body = {"model": "deepseek-flash", "max_tokens": mt, "temperature": 0,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64(img)}", "detail": detail}},
                {"type": "text", "text": prompt}]}]}
    t0 = time.time()
    try:
        r = httpx.post("https://api.deepseek.com/chat/completions", json=body, timeout=240,
                       headers={"Authorization": f"Bearer {KEY}"})
        j = r.json()
        if r.status_code != 200:
            out = f"HTTP {r.status_code}: {str(j)[:400]}"
        else:
            ch = j["choices"][0]; m = ch["message"]; u = j.get("usage", {})
            content = (m.get("content") or "")
            reasoning = (m.get("reasoning_content") or "")
            out = (f"finish_reason={ch.get('finish_reason')} | content {len(content)} chars | "
                   f"reasoning {len(reasoning)} chars | usage {u}\n"
                   f"   content starts: {content[:300]!r}\n   reasoning starts: {reasoning[:300]!r}")
    except Exception as e:
        out = f"ERROR {type(e).__name__}: {e}"
    line = f"--- {name} ({time.time()-t0:.0f}s)\n   {out}"
    print(line, flush=True); lines.append(line)
(Path(__file__).parent / "DEEPSEEK-OCR-DEBUG.txt").write_text("\n".join(lines) + "\n")
print("\nSaved spikes/DEEPSEEK-OCR-DEBUG.txt")
