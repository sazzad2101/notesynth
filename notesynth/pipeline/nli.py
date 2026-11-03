"""
One NLI model, three jobs (spec section 3): checking a synthesised claim is
supported (R7), finding disagreements between students (R8), and the
claim/topic attribution decision (R9).

Plain English: given sentence A, does sentence B follow from it, contradict
it, or neither? Inference only - nothing is trained.
"""
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from ..config import NLI_MODEL

_cache = {}


def _load():
    if not _cache:
        dev = "mps" if torch.backends.mps.is_available() else "cpu"
        tok = AutoTokenizer.from_pretrained(NLI_MODEL)
        model = AutoModelForSequenceClassification.from_pretrained(NLI_MODEL).to(dev).eval()
        labels = [model.config.id2label[i].lower() for i in range(model.config.num_labels)]
        _cache.update(tok=tok, model=model, dev=dev, labels=labels)
    return _cache


def probs(pairs: list[tuple[str, str]], batch: int = 16) -> list[dict[str, float]]:
    """pairs of (premise, hypothesis) -> {'entailment': p, 'neutral': p, 'contradiction': p}"""
    c = _load()
    out = []
    for i in range(0, len(pairs), batch):
        chunk = pairs[i:i + batch]
        enc = c["tok"]([p for p, _ in chunk], [h for _, h in chunk], return_tensors="pt",
                       truncation=True, padding=True, max_length=512).to(c["dev"])
        with torch.no_grad():
            pr = torch.softmax(c["model"](**enc).logits, dim=-1).cpu()
        for row in pr:
            out.append({c["labels"][j]: float(row[j]) for j in range(len(c["labels"]))})
    return out
