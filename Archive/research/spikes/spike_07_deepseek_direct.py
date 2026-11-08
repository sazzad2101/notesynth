"""
Spike 7 - The citation test again, on DeepSeek called directly.

Plain English: spike 6 passed DeepSeek through OpenRouter, which enforced the
answer's shape for us. DeepSeek's own API only promises "valid JSON", not our
shape, so this checks the direct route holds up on its own: the same notes and
rules as spike 3, through the real adapter the app will use.

Expected: 100% cited, 0 invented ids, disagreement kept, every run.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from notesynth.adapters.common import JSON_INSTRUCTIONS, clean_claims  # noqa: E402
from notesynth.adapters.llm_deepseek import DeepSeekAdapter            # noqa: E402
from spike_03_gemini import CLAIM_UNITS, PROMPT                       # noqa: E402

RUNS = 3


def main():
    llm = DeepSeekAdapter()
    units = "\n".join(f"[{i}] {t}" for i, t in CLAIM_UNITS.items())
    prompt = PROMPT.format(units=units) + JSON_INSTRUCTIONS.replace('"section": "Section heading", ', "")
    print(f"Model: {llm.model} at {llm.client.base_url}\n")

    total = cited = invented = kept = merged = 0
    times, tokens = [], []
    for r in range(1, RUNS + 1):
        t0 = time.time()
        claims = llm.claims_json(prompt, 4000)
        dt = time.time() - t0
        cites = [c.get("cites") or [] for c in claims]
        bad = sum(1 for c in cites for i in c if i not in CLAIM_UNITS)
        n_cited = sum(1 for c in cites if c)
        both = any(5 in c for c in cites) and any(6 in c for c in cites)
        together = any(5 in c and 6 in c for c in cites)
        total += len(claims); cited += n_cited; invented += bad
        kept += int(both and not together); merged += int(any(1 in c and 9 in c for c in cites))
        times.append(dt); tokens.append(llm.last_usage.get("total_tokens", 0))
        retry = f", {llm.retries} retr{'y' if llm.retries == 1 else 'ies'}" if llm.retries else ""
        print(f"--- run {r} ({dt:.1f}s, {tokens[-1]} tokens{retry}): {len(claims)} claims, {n_cited} cited, {bad} invented")
        for c in claims:
            print(f"   {c.get('cites')}  {c.get('text')}")
        print()

    # and once through the app's real synthesise() path, with the app's own prompt
    t0 = time.time()
    app_claims = llm.synthesise("Neural Networks", CLAIM_UNITS)
    retry = f", {llm.retries} retries" if llm.retries else ""
    print(f"--- app path: synthesise() returned {len(app_claims)} claims in {time.time()-t0:.1f}s{retry}")
    for c in app_claims:
        print(f"   [{c['section']}] {c['cites']}  {c['text']}")
    app_cites = [c["cites"] for c in app_claims]
    app_ok = (all(app_cites)
              and any(5 in c for c in app_cites) and any(6 in c for c in app_cites)
              and not any(5 in c and 6 in c for c in app_cites)
              and not any(w in c["text"].lower() for c in app_claims for w in ("statement", "[5]", "[6]", "conflict")))
    print(f"   app path keeps both versions as plain notes: {'yes' if app_ok else 'NO'}")

    pct = 100 * cited / total if total else 0
    print("\nSUMMARY")
    print(f"  Claims cited        : {cited}/{total} ({pct:.0f}%)   target 100%")
    print(f"  Invented source ids : {invented}   target 0")
    print(f"  Disagreement kept   : {kept}/{RUNS}")
    print(f"  Duplicates merged   : {merged}/{RUNS}")
    print(f"  Average time        : {sum(times)/len(times):.1f}s per call")
    ok = pct == 100 and invented == 0 and kept == RUNS and app_ok
    print("\nVERDICT: PASS - DeepSeek direct is ready to be the default." if ok
          else "\nVERDICT: FAIL - see the runs above.")


if __name__ == "__main__":
    main()
