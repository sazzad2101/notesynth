"""
Spike 5 — Can we group claims that mean the same thing?

Plain English: an embedding turns a sentence into a list of numbers, arranged so
that sentences with similar meaning end up close together. That lets you cluster
"the same point, written by five different students" into one group.

Coverage detection (R10) is exactly that: cluster the claims, then count how many
DIFFERENT students contributed to each cluster. A cluster with one contributor is
a gap - something only one person in the class wrote down.

It also keeps contradiction detection cheap. Comparing every claim against every
other claim is O(n squared); comparing only near-neighbours is not.

Expected: paraphrases score high (>0.7), unrelated pairs score low (<0.3).
"""
import torch
from sentence_transformers import SentenceTransformer, util

MODEL = "sentence-transformers/all-MiniLM-L6-v2"

CLAIMS = [
    "Photosynthesis occurs in the chloroplast.",
    "Chloroplasts are where photosynthesis happens.",
    "Plants convert light energy into chemical energy in chloroplasts.",
    "The assignment deadline is week 12.",
    "Submissions are due in week 12.",
]


def main():
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    print(f"Loading {MODEL} on {dev} (first run downloads ~90MB)...\n")

    model = SentenceTransformer(MODEL, device=dev)
    emb = model.encode(CLAIMS, convert_to_tensor=True)
    sim = util.cos_sim(emb, emb)

    print("Pairwise similarity:\n")
    for i in range(len(CLAIMS)):
        for j in range(i + 1, len(CLAIMS)):
            score = sim[i][j].item()
            flag = "SAME POINT" if score > 0.7 else ("related" if score > 0.4 else "")
            print(f"  [{i}] x [{j}]  {score:.3f}  {flag}")

    print(f"\n  [0] {CLAIMS[0]}")
    print(f"  [1] {CLAIMS[1]}")
    print(f"  [3] {CLAIMS[3]}")
    print("\nVERDICT: 0x1 high and 0x3 low means clustering will work,")
    print("which is what coverage/gap detection (R10) is built on.")


if __name__ == "__main__":
    main()
