"""
Sentence embeddings (all-MiniLM-L6-v2): "how related are these two statements?"
Used by the disagreement detector to compare only statements about related things.
"""
_cache = {}


def similarity_matrix(texts: list[str]) -> list[list[float]]:
    if not _cache:
        import torch
        from sentence_transformers import SentenceTransformer
        dev = "mps" if torch.backends.mps.is_available() else "cpu"
        _cache["m"] = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=dev)
    from sentence_transformers import util
    e = _cache["m"].encode(texts, convert_to_tensor=True)
    return util.cos_sim(e, e).cpu().tolist()
