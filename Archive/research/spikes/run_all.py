"""
Runs every spike in order and writes one report: spikes/SPIKE-RESULTS.md

You don't need to read this file. Start it with RUN-SPIKES.command (double-click)
or:  .venv/bin/python spikes/run_all.py
"""
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPIKES = ROOT / "spikes"
ENV = ROOT / ".env"
REPORT = SPIKES / "SPIKE-RESULTS.md"
PY = sys.executable

PHOTO_NAMES = ["my_notes.jpg", "my_notes.jpeg", "my_notes.png", "my_notes.heic"]


def read_env():
    vals = {}
    if ENV.exists():
        for line in ENV.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip()
    return vals


def set_env_value(key, value):
    lines = ENV.read_text().splitlines() if ENV.exists() else []
    out, done = [], False
    for line in lines:
        if line.split("=", 1)[0].strip() == key:
            out.append(f"{key}={value}"); done = True
        else:
            out.append(line)
    if not done:
        out.append(f"{key}={value}")
    ENV.write_text("\n".join(out) + "\n")


def pick_model(key, wanted):
    """Use the model in .env if this key can reach it, else the newest Flash."""
    from google import genai
    client = genai.Client(api_key=key)
    names = [getattr(m, "name", "").replace("models/", "") for m in client.models.list()]
    if wanted in names:
        return wanted, names
    bad = ("lite", "image", "tts", "live", "audio", "embed", "thinking", "exp")
    flash = [n for n in names if "flash" in n and not any(b in n for b in bad)]

    def ver(n):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return (float(m.group(1)) if m else 0, "preview" not in n)
    flash.sort(key=ver, reverse=True)
    return (flash[0] if flash else wanted), names


def backups(names, chosen):
    """Other models to try when the main one is busy: other Flash first, then Flash-Lite."""
    bad = ("image", "tts", "live", "audio", "embed", "thinking", "exp")
    ok = [n for n in names if "flash" in n and not any(b in n for b in bad) and n != chosen]

    def rank(n):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return ("lite" not in n, float(m.group(1)) if m else 0, "preview" not in n)
    ok.sort(key=rank, reverse=True)
    return ok[:3]


def run(title, args, env, timeout=1800):
    print(f"\n{'=' * 64}\n{title}\n{'=' * 64}", flush=True)
    t0 = time.time()
    try:
        p = subprocess.run([PY, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout or "") + (("\n[stderr]\n" + p.stderr[-4000:]) if p.returncode else "")
        code = p.returncode
    except subprocess.TimeoutExpired:
        out, code = "Timed out.", -1
    secs = time.time() - t0
    print(out, flush=True)
    verdict = next((l.strip() for l in reversed(out.splitlines()) if l.strip().startswith("VERDICT")), "")
    if code != 0:
        status = "ERROR"
    elif "FAILED:" in out or "FAIL" in verdict or ("MISMATCH" in out and "3/3" not in out):
        status = "FAIL"
    else:
        status = "OK"
    return {"title": title, "status": status, "secs": secs, "verdict": verdict, "out": out}


def main():
    env_vals = read_env()
    env = {**os.environ, **env_vals, "PYTHONUNBUFFERED": "1", "TOKENIZERS_PARALLELISM": "false"}
    results = []

    results.append(run("Spike 1 - GPU acceleration (MPS)", ["spikes/spike_01_mps.py"], env))
    results.append(run("Spike 4 - NLI: agree / contradict / unrelated", ["spikes/spike_04_nli.py"], env))
    results.append(run("Spike 5 - Embeddings: same point, different words", ["spikes/spike_05_embeddings.py"], env))

    key = env_vals.get("GEMINI_API_KEY", "")
    if key:
        try:
            model, names = pick_model(key, env_vals.get("GEMINI_MODEL", ""))
            env["GEMINI_FALLBACKS"] = ",".join(backups(names, model))
            print(f"\nGemini: {model}   backups if busy: {env['GEMINI_FALLBACKS'] or 'none'}")
            if model != env_vals.get("GEMINI_MODEL"):
                set_env_value("GEMINI_MODEL", model)
                print(f"\nUsing Gemini model {model} (saved to .env)")
            env["GEMINI_MODEL"] = model
            results.append(run(f"Spike 3 - Gemini cites its sources ({model})", ["spikes/spike_03_gemini.py"], env))
        except Exception as e:
            results.append({"title": "Spike 3 - Gemini", "status": "ERROR", "secs": 0,
                            "verdict": "", "out": f"Could not reach Gemini: {type(e).__name__}: {e}"})
    else:
        results.append({"title": "Spike 3 - Gemini", "status": "SKIPPED", "secs": 0, "verdict": "",
                        "out": "No GEMINI_API_KEY in .env"})

    photo = next((SPIKES / n for n in PHOTO_NAMES if (SPIKES / n).exists()), None)
    if photo:
        args = ["spikes/spike_02b_ocr_bakeoff.py", str(photo.relative_to(ROOT))]
        truth = photo.with_suffix(".txt")
        if truth.exists():
            args += ["--truth", str(truth.relative_to(ROOT))]
        for engine in (["trocr", "gemini"] if key else ["trocr"]):
            results.append(run(f"Spike 2 - OCR on your photo ({engine})", args + ["--only", engine], env))
    else:
        results.append({"title": "Spike 2 - OCR on your handwriting", "status": "SKIPPED", "secs": 0, "verdict": "",
                        "out": "Put a photo of a page of your notes at spikes/my_notes.jpg and run again."})

    lines = [f"# Spike results\n", f"Run {datetime.now():%d %B %Y, %H:%M}\n", "| Spike | Result | Time |", "|---|---|---|"]
    for r in results:
        lines.append(f"| {r['title']} | {r['status']} | {r['secs']:.0f}s |")
    for r in results:
        lines += ["", f"## {r['title']} - {r['status']}", "", "```", r["out"].strip()[-6000:], "```"]
    REPORT.write_text("\n".join(lines) + "\n")

    print(f"\n{'=' * 64}\nSUMMARY\n{'=' * 64}")
    for r in results:
        print(f"  {r['status']:8} {r['title']}")
    print(f"\nFull report: spikes/SPIKE-RESULTS.md")


if __name__ == "__main__":
    main()
