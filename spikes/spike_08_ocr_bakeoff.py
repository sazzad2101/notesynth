"""
Spike 8 - Which OCR reads YOUR handwriting best?

Plain English: four readers get the same photos of your notes. Each one's text
is compared with what the page really says (hw1.txt, hw2.txt) three ways:

  CER          character error rate: edits needed to fix the text / length.
               0.00 is perfect, under ~0.10 is usable. Diagrams and formulas
               written in 2D make every engine's CER a bit worse, equally.
  Key terms    how many of the page's important words/formulas came through.
  Ghost words  hw2 has faint writing showing through from the back of the
               page. A good reader ignores it; each leaked word counts against.

Contenders
  DeepSeek     same key and balance as the synthesis model (deepseek-flash)
  Gemini       Gemini 3.8 Flash (free tier: can be very slow)
  PaddleOCR-VL 1.6, open source, runs on this Mac, free      (.venv_ocr)
  Unlimited-OCR  Baidu, open source, officially NVIDIA-only  (.venv_unl)

Output: spikes/OCR-BAKEOFF.md
"""
import base64
import json
import os
import re
import socket
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
SP = Path(__file__).parent
load_dotenv(ROOT / ".env")
OUT = SP / "OCR-BAKEOFF.md"

PAGES = ["hw1", "hw2"]
KEY_TERMS = {
    "hw1": ["carbohydrates", "aldehyde/ketone", "alcoholgroups", "polyhydroxyaldehydes", "polyhydroxyketones",
            "-ose", "aldo", "keto", "numberofcarbons", "polysaccharides", "morethan20monosaccharides",
            "r^2-oh", "r^3-oh", "hemiacetal", "hemiketal"],
    "hw2": ["areaofacircle", "πr^2", "trianglearea", "s(s-2)(s-2)(s-2)", "(2+2+2)/2", "sqrt(3)",
            "π/6", "π/2", "sqrt(3)-π/2", "60", "h.w", "ex-1.4", "(9-56)"],
}
GHOST = {"hw2": ["touches", "coordinate", "unitcircle", "center", "radius", "intercept"]}

PROMPT = """Transcribe all handwritten content on this notebook page exactly as written.
Keep the line breaks and the reading order.
Write maths and chemistry in plain text: ^ for superscripts (r^2, R^1), sqrt( ) for square
roots, π for pi, -> for arrows, a/b for fractions.
For a drawing or diagram, write [diagram: short description] and transcribe any labels on it.
Ignore printed page templates (date boxes, weekday letters, ruled lines) and ignore faint
writing that shows through from the other side of the paper.
Do not correct, summarise or explain. Output the transcription only."""

# --------------------------------------------------------------------- scoring
SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def norm(t: str) -> str:
    t = t or ""
    t = re.sub(r"([A-Za-z\)])([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: m.group(1) + "^" + m.group(2).translate(SUP), t)
    t = unicodedata.normalize("NFKC", t)
    t = re.sub(r"\[diagram:[^\]]*\]", " ", t, flags=re.I)
    t = re.sub(r"```\w*", " ", t)
    # LaTeX / markdown that some engines emit -> the plain convention used in the truth files
    rep = [(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)"), (r"\\sqrt\{([^{}]*)\}", r"sqrt(\1)"),
           (r"\^\{([^{}]*)\}", r"^\1"), (r"_\{([^{}]*)\}", r"\1"), (r"\\pi", "π"), (r"\\times", "x"),
           (r"\\cdot", "x"), (r"\\(right)?arrow|\\to|→|⟶", "->"), (r"\\left|\\right", ""),
           (r"\\text\{([^{}]*)\}", r"\1"), (r"\\circ", "°"), (r"\\[a-zA-Z]+", " "), (r"[$*#>|`]", " ")]
    for a, b in rep:
        t = re.sub(a, b, t)
    t = t.replace("√", "sqrt").replace("×", "x").replace("−", "-").replace("–", "-").replace("—", "-")
    t = re.sub(r"([A-Za-z\)])([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: m.group(1) + "^" + m.group(2).translate(SUP), t)
    t = re.sub(r"sqrt\s*(\d)", r"sqrt(\1)", t)
    t = re.sub(r"\(([^()\s]{1,3})\)/", r"\1/", t)
    t = re.sub(r"/\(([^()\s]{1,3})\)", r"/\1", t)
    return " ".join(t.lower().split())


def cer(truth: str, hyp: str) -> float:
    a, b = norm(truth), norm(hyp)
    if not a:
        return float("nan")
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / len(a)


def compact(t):
    return norm(t).replace(" ", "")


def terms_found(page, hyp):
    h = compact(hyp)
    return [k for k in KEY_TERMS[page] if k in h]


def ghosts(page, hyp):
    h = compact(hyp)
    return [g for g in GHOST.get(page, []) if g in h]


# --------------------------------------------------------------------- engines
def b64(p):
    return base64.b64encode(p.read_bytes()).decode()


def deepseek(img: Path, effort: str = "high"):
    """effort = DeepSeek's reasoning_effort: none (no thinking), low, high (the default).
    Thinking tokens count against max_tokens, so high gets a big budget."""
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY not set")
    body = {"model": "deepseek-flash", "max_tokens": 12000 if effort == "high" else 6000, "temperature": 0,
            "reasoning_effort": effort,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64(img)}", "detail": "high"}},
                {"type": "text", "text": PROMPT}]}]}
    empties, last = 0, ""
    for wait in (0, 3, 10, 20, 30):
        time.sleep(wait)
        r = httpx.post("https://api.deepseek.com/chat/completions", json=body, timeout=180,
                       headers={"Authorization": f"Bearer {key}"})
        if r.status_code in (429, 500, 502, 503, 504):
            last = f"busy ({r.status_code})"
            continue
        r.raise_for_status()
        j = r.json()
        ch = j["choices"][0]
        text = (ch["message"].get("content") or "").strip()
        u = j.get("usage", {})
        if not text:   # DeepSeek's documented "occasionally empty" reply: ask again
            empties += 1
            last = f"empty reply (finish_reason={ch.get('finish_reason')})"
            print(f"   empty reply, retrying ({empties})...", flush=True)
            continue
        rt = (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
        cost = u.get("prompt_tokens", 0) * 0.15e-6 + u.get("completion_tokens", 0) * 0.60e-6
        note = (f"{u.get('prompt_tokens', '?')} in / {u.get('completion_tokens', '?')} out tokens "
                f"({rt} thinking), ~${cost:.4f} off-peak")
        return text, note + (f", {empties} empty repl{'y' if empties == 1 else 'ies'} retried" if empties else "")
    raise RuntimeError(f"DeepSeek gave no text: {last}")


def gemini(img: Path):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"),
                          http_options=types.HttpOptions(timeout=150_000))
    part = types.Part.from_bytes(data=img.read_bytes(), mime_type="image/jpeg")
    models = [os.getenv("GEMINI_MODEL", "gemini-3.8-flash"), "gemini-3.6-flash"]
    last = None
    for m in models:
        for wait in (0, 10):
            time.sleep(wait)
            try:
                r = client.models.generate_content(model=m, contents=[part, PROMPT],
                                                   config=types.GenerateContentConfig(temperature=0))
                return r.text or "", m
            except Exception as e:
                last = e
                if not any(x in str(e) for x in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")):
                    raise
    raise last


def local(venv: str, script: str, img: Path, timeout: int, env_extra=None):
    py = ROOT / venv / "bin" / "python"
    if not py.exists():
        raise RuntimeError(f"{venv} not installed (the setup step failed earlier - see the log above)")
    env = {**os.environ, "PYTHONUNBUFFERED": "1", **(env_extra or {})}
    p = subprocess.run([str(py), str(SP / "ocr_engines" / script), str(img)], cwd=ROOT,
                       capture_output=True, text=True, timeout=timeout, env=env)
    m = re.search(r"<<<OCR>>>\n(.*)\n<<<END>>>", p.stdout, re.S)
    if p.returncode != 0 or not m:
        tail = (p.stderr or p.stdout)[-1500:]
        raise RuntimeError(f"exit {p.returncode}: {tail}")
    return m.group(1), "local, free"


def port_open(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    only = set(sys.argv[1:])
    server = None
    mlx = ROOT / ".venv_ocr" / "bin" / "mlx_vlm.server"
    paddle_env = {}
    if (not only or "paddle" in only) and mlx.exists():
        if not port_open(8111):
            server = subprocess.Popen([str(mlx), "--port", "8111"], cwd=ROOT,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(60):
                if port_open(8111):
                    break
                time.sleep(1)
        if port_open(8111):
            paddle_env = {"PADDLE_MLX_URL": "http://localhost:8111/"}

    engines = {
        "deepseek-none": ("DeepSeek, no thinking", lambda i: deepseek(i, "none")),
        "deepseek-low": ("DeepSeek, low thinking", lambda i: deepseek(i, "low")),
        "deepseek": ("DeepSeek, full thinking", lambda i: deepseek(i, "high")),
        "gemini": ("Gemini Flash", gemini),
        "paddle": ("PaddleOCR-VL 1.6 (local)", lambda i: local(".venv_ocr", "engine_paddle.py", i, 1200, paddle_env)),
        "unlimited": ("Unlimited-OCR (local)", lambda i: local(".venv_unl", "engine_unlimited.py", i, 1500)),
    }
    results = []
    try:
        for key, (label, fn) in engines.items():
            if only and key not in only:
                continue
            for page in PAGES:
                img = next((SP / f"{page}.{e}" for e in ("jpeg", "jpg", "png") if (SP / f"{page}.{e}").exists()), None)
                truth = (SP / f"{page}.txt").read_text()
                print(f"\n=== {label} on {page} ...", flush=True)
                t0 = time.time()
                try:
                    text, info = fn(img)
                    dt = time.time() - t0
                    r = {"engine": label, "page": page, "ok": True, "secs": dt, "info": info, "text": text,
                         "cer": cer(truth, text), "terms": terms_found(page, text), "ghost": ghosts(page, text)}
                    print(text.strip()[:1500])
                    print(f"--> CER {r['cer']:.3f} | key terms {len(r['terms'])}/{len(KEY_TERMS[page])}"
                          + (f" | ghost words leaked {len(r['ghost'])}" if page in GHOST else "") + f" | {dt:.0f}s")
                except Exception as e:
                    dt = time.time() - t0
                    r = {"engine": label, "page": page, "ok": False, "secs": dt, "error": f"{type(e).__name__}: {e}"[:1200]}
                    print("FAILED:", r["error"][:600])
                results.append(r)
    finally:
        if server:
            server.terminate()

    old = json.loads((SP / "ocr_bakeoff_v2.json").read_text()) if (SP / "ocr_bakeoff_v2.json").exists() else []
    keep = [o for o in old if o["engine"] not in {r["engine"] for r in results}]
    allr = keep + results
    (SP / "ocr_bakeoff_v2.json").write_text(json.dumps(allr, indent=1, ensure_ascii=False))

    L = ["# OCR bake-off on Sazzad's handwriting", "", f"Last run {datetime.now():%d %B %Y, %H:%M}.", "",
         "hw1 = carbohydrates (neat, with chemical structures). hw2 = area of a circle (maths, a diagram, and writing showing through from the back).", "",
         "| Engine | Page | CER (lower is better) | Key terms | Ghost words leaked | Time | Notes |", "|---|---|---|---|---|---|---|"]
    for r in allr:
        if r["ok"]:
            L.append(f"| {r['engine']} | {r['page']} | {r['cer']:.3f} | {len(r['terms'])}/{len(KEY_TERMS[r['page']])} | "
                     f"{len(r['ghost']) if r['page'] in GHOST else '-'} | {r['secs']:.0f}s | {r['info']} |")
        else:
            L.append(f"| {r['engine']} | {r['page']} | FAILED | - | - | {r['secs']:.0f}s | {r['error'][:160].replace('|', '/').replace(chr(10), ' ')} |")
    L += ["", "## Transcriptions", ""]
    for r in allr:
        L += [f"### {r['engine']}, {r['page']}", "", "```", (r.get("text") or r.get("error", "")).strip(), "```", ""]
    OUT.write_text("\n".join(L))
    print(f"\nReport: spikes/{OUT.name}")


if __name__ == "__main__":
    main()
