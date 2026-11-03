"""
Spike 3 - Can we force Gemini to cite its sources, reliably?

Plain English: the whole research contribution depends on the model telling us
WHICH student note each sentence came from. Structured output makes the
citation a required field. This spike runs the same request several times on
realistic class notes and checks three things every time:

  1. every sentence cites at least one note          (no uncited claims)
  2. every cited id actually exists                  (no invented sources)
  3. the two students who disagree are NOT merged    (disagreement survives)

Expected: 100% cited, 0 invented ids, across all runs.
"""
import json
import os
import sys
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

RUNS = int(os.getenv("SPIKE3_RUNS", "3"))

# Week 3 of a Machine Learning class: claim units from four students.
CLAIM_UNITS = {
    1: "Backpropagation computes the gradient of the loss for every weight.",                 # A
    2: "Backprop is the chain rule applied backwards through the layers.",                     # B
    3: "The forward pass computes the output and the loss first.",                             # A
    4: "Gradient at a layer equals the gradient from above times the local derivative.",       # C
    5: "Weights are updated after the full backward pass has finished.",                        # A
    6: "Weights are updated layer by layer as the error moves backwards.",                      # D  (contradicts 5)
    7: "Sigmoid saturates, so its derivative is close to zero at the extremes.",               # B
    8: "In deep sigmoid networks the early layers barely learn because gradients vanish.",     # C
    9: "Backpropagation works out how much each weight contributed to the loss.",               # D  (same as 1)
}

SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "cites": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["text", "cites"],
            },
        }
    },
    "required": ["claims"],
}

PROMPT = """You are combining several students' lecture notes into one set of class notes.

Below are numbered statements taken from different students' notes.

{units}

Write the combined notes as a list of short claims. Rules:
- Every claim MUST cite the id(s) of the statement(s) it came from.
- If several statements say the same thing, write it once and cite all of them.
- If statements CONTRADICT each other, do not pick one. Write a separate claim for each version, each citing its own source.
- Do not add any information that is not in the statements above.
"""


FALLBACKS = [m for m in os.getenv("GEMINI_FALLBACKS", "").split(",") if m]
BUSY = ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded")


def call(client, model, units):
    return client.models.generate_content(
        model=model,
        contents=PROMPT.format(units=units),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=SCHEMA,
            temperature=0.2,
        ),
    )


def one_run(client, model):
    """Busy server (503/429)? Wait and retry, then try the backup models."""
    units = "\n".join(f"[{i}] {t}" for i, t in CLAIM_UNITS.items())
    last = None
    for m in [model] + [f for f in FALLBACKS if f != model]:
        for wait in (0, 5, 15, 30):
            if wait:
                print(f"   server busy, retrying {m} in {wait}s...", flush=True)
                time.sleep(wait)
            try:
                resp = call(client, m, units)
                if m != model:
                    print(f"   (answered by backup model {m})")
                return json.loads(resp.text)
            except Exception as e:
                last = e
                if not any(x in str(e) for x in BUSY):
                    raise
    raise last


def main():
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        sys.exit("GEMINI_API_KEY not set in .env")
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    client = genai.Client(api_key=key)
    print(f"Model: {model}   Runs: {RUNS}\n")

    total = cited = invented = 0
    kept_disagreement = merged_dupes = 0
    for r in range(1, RUNS + 1):
        t0 = time.time()
        data = one_run(client, model)
        claims = data.get("claims", [])
        n_cited = sum(1 for c in claims if c.get("cites"))
        bad = [i for c in claims for i in c.get("cites", []) if i not in CLAIM_UNITS]
        # disagreement kept = 5 and 6 never cited together in one claim, and both appear
        together = any(5 in c.get("cites", []) and 6 in c.get("cites", []) for c in claims)
        both = any(5 in c.get("cites", []) for c in claims) and any(6 in c.get("cites", []) for c in claims)
        dup = any(1 in c.get("cites", []) and 9 in c.get("cites", []) for c in claims)
        total += len(claims); cited += n_cited; invented += len(bad)
        kept_disagreement += int(both and not together); merged_dupes += int(dup)
        print(f"--- run {r}  ({time.time()-t0:.1f}s)  {len(claims)} claims, {n_cited} cited, {len(bad)} invented ids")
        for c in claims:
            print(f"   {c.get('cites')}  {c.get('text')}")
        print()

    pct = 100 * cited / total if total else 0
    print("SUMMARY")
    print(f"  Claims cited          : {cited}/{total} ({pct:.0f}%)   target 100%")
    print(f"  Invented source ids   : {invented}   target 0")
    print(f"  Disagreement kept     : {kept_disagreement}/{RUNS} runs   (5 vs 6 kept as separate claims)")
    print(f"  Duplicates merged     : {merged_dupes}/{RUNS} runs   (1 and 9 say the same thing)")
    ok = pct == 100 and invented == 0
    print("\nVERDICT: PASS - citation format is enforceable." if ok
          else "\nVERDICT: FAIL - citations not reliable; the prompt or schema needs work.")


if __name__ == "__main__":
    main()
