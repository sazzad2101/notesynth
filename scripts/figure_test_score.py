"""
Figure test, step 3 (9 Nov 2026): scores data/figure-test/results/results.json against
scripts/figure_test_truth.json and writes data/figure-test/results/score.md.

For every page, way of asking (combined / figures) and box (as the model gave it / snapped to the ink / both = the
model's box grown to the snapped one, never shrunk):
  - a real figure counts as FOUND when the kept cut-outs cover at least 70% of it (PARTLY: 30-70%, else MISSED);
  - TIGHTNESS is the overlap (IoU) between the figure and the cut-outs that cover it - 1.0 is a perfect crop;
  - a kept cut-out that is mostly a doodle is KEPT A DOODLE; one that is mostly nothing we marked is a FALSE FIGURE.
A page is RIGHT when all its real figures are found and nothing wrong is kept.
Kept drawings smaller than 0.5% of the page are treated as inline symbols and left out (as the app would).

    .venv/bin/python scripts/figure_test_score.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "data" / "figure-test" / "results"
TRUTH = ROOT / "scripts" / "figure_test_truth.json"
G = 400                                   # boxes are compared on a 400 x 400 grid
MIN_AREA = 0.005   # kept drawings smaller than 0.5% of the page are inline symbols (left in the text), not figures


def mask(boxes):
    m = [[False] * G for _ in range(G)]
    for b in boxes:
        x0, y0, x1, y1 = [int(round(v * G)) for v in b]
        for y in range(max(0, y0), min(G, y1)):
            row = m[y]
            for x in range(max(0, x0), min(G, x1)):
                row[x] = True
    return m


def area(m):
    return sum(sum(r) for r in m)


def both(a, b):
    return [[p and q for p, q in zip(ra, rb)] for ra, rb in zip(a, b)]


def either(a, b):
    return [[p or q for p, q in zip(ra, rb)] for ra, rb in zip(a, b)]


def box_area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def inter(a, b):
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def score_page(truth, rec, which):
    keep_t, either_t, ignore_t = truth.get("keep", []), truth.get("either", []), truth.get("ignore", [])
    kept = [f[which] for f in rec.get("figures", []) if f.get("keep") and f.get(which) and box_area(f[which]) >= MIN_AREA]
    out = {"found": 0, "partly": 0, "missed": 0, "doodle_kept": 0, "false_fig": 0, "good": 0, "iou": []}
    for p in kept:
        pa = box_area(p) or 1e-9
        best_good = max([inter(p, t) / pa for t in keep_t + either_t] + [0])
        best_bad = max([inter(p, t) / pa for t in ignore_t] + [0])
        if best_good >= 0.5:
            out["good"] += 1
        elif best_bad >= 0.5:
            out["doodle_kept"] += 1
        else:
            out["false_fig"] += 1
    for t in keep_t:
        near = [p for p in kept if inter(p, t) / (box_area(p) or 1e-9) >= 0.3 or inter(p, t) / box_area(t) >= 0.3]
        if not near:
            out["missed"] += 1
            continue
        tm, pm = mask([t]), mask(near)
        cover = area(both(tm, pm)) / max(1, area(tm))
        iou = area(both(tm, pm)) / max(1, area(either(tm, pm)))
        key = "found" if cover >= 0.7 else "partly" if cover >= 0.3 else "missed"
        out[key] += 1
        if key == "found":
            out["iou"].append(iou)
    out["right"] = (out["found"] == len(keep_t)) and not out["doodle_kept"] and not out["false_fig"]
    return out


def main():
    if not (RESULTS / "results.json").exists():
        sys.exit("No results yet - run FIGURE-TEST-2-RUN first.")
    truth = json.loads(TRUTH.read_text())["pages"]
    res = json.loads((RESULTS / "results.json").read_text())
    for r in res["results"]:          # "both": the model's box grown to the snapped one where that is bigger (never shrinks)
        for f in r.get("figures", []):
            if f.get("box") and f.get("snapped"):
                b, sn = f["box"], f["snapped"]
                f["both"] = [min(b[0], sn[0]), min(b[1], sn[1]), max(b[2], sn[2]), max(b[3], sn[3])]
    lines = [f"# Figure test score ({res['model']}, run {res['when']})", ""]
    kinds = {"figure pages": [p for p in truth if truth[p].get("keep")],
             "text-only / blank pages": [p for p in truth if not truth[p].get("keep") and not truth[p].get("ignore")],
             "doodle pages": [p for p in truth if truth[p].get("ignore")]}
    variants = sorted({r["variant"] for r in res["results"]})
    table = ["| way | box | pages right | figures found | partly | missed | tightness (avg IoU) | doodles kept | "
             "false figures | errors |", "|---|---|---|---|---|---|---|---|---|---|"]
    per_page = []
    for v in variants:
        recs = {r["page"]: r for r in res["results"] if r["variant"] == v}
        for which in ("box", "snapped", "both"):
            tot = {"found": 0, "partly": 0, "missed": 0, "doodle_kept": 0, "false_fig": 0, "iou": [], "right": 0,
                   "errors": 0}
            by_kind = {}
            for kname, pages in kinds.items():
                right = 0
                for p in pages:
                    r = recs.get(p)
                    if not r or r.get("error"):
                        tot["errors"] += 1
                        continue
                    s = score_page(truth[p], r, which)
                    for k in ("found", "partly", "missed", "doodle_kept", "false_fig"):
                        tot[k] += s[k]
                    tot["iou"] += s["iou"]
                    right += s["right"]
                    if which == "both":
                        per_page.append(f"| {v} | {p} | {'yes' if s['right'] else 'NO'} | {s['found']}/"
                                        f"{len(truth[p].get('keep', []))} | {s['partly']} | {s['doodle_kept']} | "
                                        f"{s['false_fig']} | {', '.join(f'{x:.2f}' for x in s['iou'])} |")
                by_kind[kname] = (right, len(pages))
                tot["right"] += right
            n_keep = sum(len(truth[p].get("keep", [])) for p in truth)
            iou = sum(tot["iou"]) / len(tot["iou"]) if tot["iou"] else 0
            table.append(f"| {v} | {dict(box='as boxed', snapped='snapped', both='box + snap')[which]} | {tot['right']}/{len(truth)} "
                         f"({'; '.join(f'{k}: {a}/{b}' for k, (a, b) in by_kind.items())}) | "
                         f"{tot['found']}/{n_keep} | {tot['partly']} | {tot['missed']} | {iou:.2f} | "
                         f"{tot['doodle_kept']} | {tot['false_fig']} | {tot['errors']} |")
    lines += table
    lines += ["", f"Time: {res['seconds']} s for {len(res['results'])} calls. Tokens: {res['tokens_in']} in, "
              f"{res['tokens_out']} out.", "", "## Per page (box + snap)", "",
              "| way | page | right | found | partly | doodles kept | false figures | tightness |",
              "|---|---|---|---|---|---|---|---|"] + per_page
    text = "\n".join(lines) + "\n"
    (RESULTS / "score.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
