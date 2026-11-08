"""
Spike 6 - Same citation test, several models, one table.

Plain English: spike 3 proved Gemini can be forced to cite its sources. This
asks whether other models can too, and how fast and how cheaply, so the choice
of model is made on evidence. Every model gets the identical notes, prompt and
rules (the same ones as spike 3) through OpenRouter, which gives one key for
DeepSeek, Qwen, Kimi, Gemini and others.

Output: spikes/MODEL-COMPARISON.md
"""
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent))
from spike_03_gemini import CLAIM_UNITS, PROMPT, SCHEMA  # same test as spike 3

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
KEY = os.getenv("OPENROUTER_API_KEY", "")
RUNS = int(os.getenv("SPIKE6_RUNS", "3"))
API = "https://openrouter.ai/api/v1"
OUT = Path(__file__).parent / "MODEL-COMPARISON.md"

# family -> (id prefix, words that must appear, words that must not)
FAMILIES = {
    "DeepSeek": ("deepseek/", [], ["coder", "prover", "distill", "ocr", "math", "guard"]),
    "Qwen":     ("qwen/", [], ["vl", "coder", "math", "embed", "guard", "omni", "tts", "image", "audio", "2.5"]),
    "Kimi":     ("moonshotai/", ["kimi"], ["vl", "dev"]),
    "Gemini Flash": ("google/gemini", ["flash"], ["lite", "image", "tts", "audio", "live", "exp"]),
}

STRICT_SCHEMA = json.loads(json.dumps(SCHEMA))
STRICT_SCHEMA["additionalProperties"] = False
STRICT_SCHEMA["properties"]["claims"]["items"]["additionalProperties"] = False


def pick_models(client):
    data = client.get(f"{API}/models").json()["data"]
    chosen = {}
    for fam, (prefix, must, mustnot) in FAMILIES.items():
        cands = []
        for m in data:
            mid = m["id"].lower()
            params = m.get("supported_parameters") or []
            if not mid.startswith(prefix) or mid.endswith(":free") or ":thinking" in mid:
                continue
            if any(w not in mid for w in must) or any(w in mid for w in mustnot):
                continue
            if "structured_outputs" not in params and "response_format" not in params:
                continue
            cands.append(m)
        cands.sort(key=lambda m: m.get("created", 0), reverse=True)
        if cands:
            chosen[fam] = cands[0]
    return chosen


def ask(client, model_id, privacy=True):
    units = "\n".join(f"[{i}] {t}" for i, t in CLAIM_UNITS.items())
    body = {
        "model": model_id,
        "messages": [{"role": "user", "content": PROMPT.format(units=units)}],
        "temperature": 0.2,
        "max_tokens": 1500,   # a synthesis of this size needs ~500; without a cap OpenRouter reserves 65k+ tokens of credit
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "synthesis", "strict": True, "schema": STRICT_SCHEMA}},
        "provider": {"require_parameters": True, **({"data_collection": "deny"} if privacy else {})},
        "usage": {"include": True},
    }
    r = client.post(f"{API}/chat/completions", json=body, timeout=180)
    j = r.json()
    if r.status_code != 200 or "error" in j:
        raise RuntimeError(f"{r.status_code}: {j.get('error', j)}")
    text = j["choices"][0]["message"]["content"] or ""
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    usage = j.get("usage") or {}
    return json.loads(text), usage.get("cost"), j.get("provider", "")


def score(claims):
    cites = [c.get("cites") or [] for c in claims]
    n_cited = sum(1 for c in cites if c)
    invented = sum(1 for c in cites for i in c if i not in CLAIM_UNITS)
    together = any(5 in c and 6 in c for c in cites)
    both = any(5 in c for c in cites) and any(6 in c for c in cites)
    dup = any(1 in c and 9 in c for c in cites)
    return n_cited, invented, (both and not together), dup


def main():
    if not KEY:
        sys.exit("OPENROUTER_API_KEY not set in .env")
    client = httpx.Client(headers={"Authorization": f"Bearer {KEY}",
                                   "HTTP-Referer": "https://github.com/notesynth-fyp",
                                   "X-Title": "NoteSynth FYP spike"})
    models = pick_models(client)
    print("Models chosen (newest in each family that supports strict JSON):")
    for fam, m in models.items():
        print(f"  {fam:13} {m['id']}")
    print()

    rows, detail = [], []
    for fam, m in models.items():
        mid = m["id"]
        print(f"=== {fam}: {mid}")
        tot = cited = inv = kept = dups = ok_runs = 0
        secs, costs, notes, privacy = [], [], [], True
        for r in range(1, RUNS + 1):
            t0 = time.time()
            try:
                try:
                    claims_json, cost, prov = ask(client, mid, privacy)
                except RuntimeError as e:
                    if privacy and ("No endpoints" in str(e) or "404" in str(e)):
                        privacy = False
                        notes.append("no no-training provider; ran without that filter (test data is fake)")
                        claims_json, cost, prov = ask(client, mid, privacy)
                    else:
                        raise
                dt = time.time() - t0
                claims = claims_json.get("claims", [])
                c, i, k, d = score(claims)
                tot += len(claims); cited += c; inv += i; kept += int(k); dups += int(d); ok_runs += 1
                secs.append(dt)
                if cost is not None:
                    costs.append(float(cost))
                print(f"  run {r}: {dt:5.1f}s  {len(claims)} claims, {c} cited, {i} invented, "
                      f"disagreement {'kept' if k else 'LOST'}  [{prov}]")
                detail.append((fam, r, claims))
            except Exception as e:
                msg = str(e)[:300]
                print(f"  run {r}: FAILED {msg}")
                notes.append(msg)
                if "402" in msg or "credit" in msg.lower() or "404" in msg:
                    notes.append("not enough OpenRouter credit for this model")
                    break
        pct = f"{100*cited/tot:.0f}%" if tot else "-"
        avg = f"{sum(secs)/len(secs):.1f}s" if secs else "-"
        cost = f"${sum(costs)/len(costs):.5f}" if costs else "-"
        rows.append((fam, mid, ok_runs, pct, inv if ok_runs else "-", f"{kept}/{ok_runs}" if ok_runs else "-",
                     f"{dups}/{ok_runs}" if ok_runs else "-", avg, cost, "; ".join(dict.fromkeys(notes))))
        print()

    lines = ["# Model comparison: forced citations", "",
             f"Run {datetime.now():%d %B %Y, %H:%M}. Same notes, prompt and rules as spike 3, {RUNS} runs per model, via OpenRouter.", "",
             "| Model | ID | Runs OK | Claims cited | Invented ids | Disagreement kept | Duplicates merged | Avg time | Cost per call | Notes |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    lines += ["", "Targets: 100% cited, 0 invented ids, disagreement kept in every run.", "", "## What each model wrote", ""]
    for fam, r, claims in detail:
        lines.append(f"**{fam}, run {r}**")
        lines += [f"- {c.get('cites')} {c.get('text')}" for c in claims]
        lines.append("")
    OUT.write_text("\n".join(lines))

    print("SUMMARY")
    for r in rows:
        print(f"  {r[0]:13} cited {r[3]:>5}  invented {r[4]}  disagreement kept {r[5]}  avg {r[7]:>6}  cost {r[8]}")
    print(f"\nFull table: spikes/{OUT.name}")


if __name__ == "__main__":
    main()
