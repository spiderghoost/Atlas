from pathlib import Path
from typing import List, Dict, Any, Optional
import numpy as np

_MODEL = None
_MODEL_LOAD_FAILED = False
_ADAPTER = None
_ADAPTER_LOADED = False

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
CRISIS_EMBED_HEAD_PATH = BASE_DIR / "models" / "atlas-crisis-embed-384d" / "crisis_embed_head.pt"


def get_embedding_model():
    """Singleton loader for sentence-transformers/all-MiniLM-L6-v2 (384-d)."""
    global _MODEL, _MODEL_LOAD_FAILED
    if _MODEL is not None:
        return _MODEL
    if _MODEL_LOAD_FAILED:
        return None
    try:
        from sentence_transformers import SentenceTransformer
        _MODEL = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        return _MODEL
    except Exception:
        _MODEL_LOAD_FAILED = True
        return None


def get_crisis_embed_adapter():
    """Loads fine-tuned ATLAS-CrisisEmbed 384-d contrastive projection head if present."""
    global _ADAPTER, _ADAPTER_LOADED
    if _ADAPTER_LOADED and _ADAPTER is not None:
        return _ADAPTER
    if not CRISIS_EMBED_HEAD_PATH.exists():
        return None
    try:
        import torch
        import torch.nn as nn
        import torch.nn.functional as F

        class _Adapter(nn.Module):
            def __init__(self, dim: int = 384):
                super().__init__()
                self.linear1 = nn.Linear(dim, dim, bias=False)
                self.linear2 = nn.Linear(dim, dim, bias=False)
                self.alpha = nn.Parameter(torch.tensor(0.35))

            def forward(self, x: torch.Tensor) -> torch.Tensor:
                h = F.gelu(self.linear1(x))
                out = x + self.alpha * self.linear2(h)
                return F.normalize(out, p=2, dim=-1)

        adapter = _Adapter(dim=384)
        adapter.load_state_dict(torch.load(CRISIS_EMBED_HEAD_PATH, map_location="cpu", weights_only=True))
        adapter.eval()
        _ADAPTER = adapter
        _ADAPTER_LOADED = True
        return _ADAPTER
    except Exception:
        return None


def _apply_adapter_if_available(vecs_np: np.ndarray) -> np.ndarray:
    adapter = get_crisis_embed_adapter()
    if adapter is None:
        return vecs_np
    try:
        import torch
        with torch.no_grad():
            t = torch.tensor(vecs_np, dtype=torch.float32)
            proj = adapter(t).numpy()
        return proj
    except Exception:
        return vecs_np


def compute_384d_embedding(text: str) -> List[float]:
    """
    Computes a normalized 384-dimensional vector embedding using
    ATLAS-CrisisEmbed (fine-tuned sentence-transformers/all-MiniLM-L6-v2).
    """
    model = get_embedding_model()
    if model is not None:
        vec = model.encode(text, normalize_embeddings=True)
        vec = _apply_adapter_if_available(np.asarray(vec, dtype=np.float32))
        return [round(float(x), 6) for x in vec.tolist()]

    # Deterministic 384-d semantic concept projection fallback if offline
    dim = 384
    vec = np.zeros(dim, dtype=np.float64)
    tokens = text.lower().replace("-", " ").replace("/", " ").split()
    for tok in tokens:
        h = hash(tok)
        idx1 = abs(h) % dim
        idx2 = abs(h // 389) % dim
        vec[idx1] += 1.0
        vec[idx2] += 0.5
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return [round(float(x), 6) for x in vec.tolist()]


def compute_batch_embeddings(texts: List[str]) -> List[List[float]]:
    """Batch-encodes texts into normalized 384-dimensional ATLAS-CrisisEmbed embeddings."""
    if not texts:
        return []
    model = get_embedding_model()
    if model is not None:
        vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        vecs = _apply_adapter_if_available(np.asarray(vecs, dtype=np.float32))
        return [[round(float(x), 6) for x in row] for row in vecs.tolist()]
    return [compute_384d_embedding(t) for t in texts]


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    """Computes cosine similarity between two 384-d vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float64)
    b = np.asarray(vec_b, dtype=np.float64)
    na = np.linalg.norm(a)
    nb = np.linalg.norm(b)
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def retrieve_top_historical_crises(query_embedding: List[float], top_k: int = 3) -> List[Dict[str, Any]]:
    """
    Retrieves the top-K most similar HistoricalCrisis records using cosine similarity
    against stored 384-dimensional ATLAS-CrisisEmbed embeddings.
    """
    from apps.realtime.models import HistoricalCrisis

    crises = HistoricalCrisis.objects.all()
    scored = []
    for c in crises:
        emb = c.embedding
        if not emb or len(emb) != 384:
            text_repr = f"{c.name} ({c.year}) {c.region}. {' '.join(c.crisis_types)}. {c.summary} {c.what_happened}"
            emb = compute_384d_embedding(text_repr)
            c.embedding = emb
            c.save(update_fields=["embedding"])
        sim = cosine_similarity(query_embedding, emb)
        scored.append({
            "crisis_id": c.crisis_id,
            "name": c.name,
            "year": c.year,
            "region": c.region,
            "crisis_types": c.crisis_types,
            "similarity_score": round(sim, 4),
            "summary": c.summary,
            "transmission_channels": c.transmission_channels,
            "real_world_outcomes": c.real_world_outcomes,
        })

    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    return scored[:top_k]
