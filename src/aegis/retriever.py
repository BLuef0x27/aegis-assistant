"""RAG retrieval that filters by authorization *before* ranking.

Documents the requesting user may not read are removed from the candidate set up
front, so sensitive content never enters the retrieval index for that request and
can never reach the model's context. The default backend is a dependency-free
TF-IDF retriever; ``AEGIS_RETRIEVER=chroma`` swaps in ChromaDB (imported lazily).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from .authz import AccessPolicy, User
from .config import settings
from .documents import Document, load_documents

_WORD = re.compile(r"[A-Za-z0-9']+")


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _WORD.findall(text)]


@dataclass
class Retrieved:
    doc_id: str
    score: float
    text: str


class BuiltinRetriever:
    """Pure-Python TF-IDF cosine retriever. No external services."""

    def __init__(self, documents: list[Document]):
        self.documents = documents
        self._tf: list[Counter] = [Counter(_tokenize(d.text)) for d in documents]
        df: Counter = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = max(1, len(documents))
        self._idf = {term: math.log((1 + n) / (1 + c)) + 1.0 for term, c in df.items()}

    def _vec(self, tf: Counter) -> dict[str, float]:
        return {t: f * self._idf.get(t, 0.0) for t, f in tf.items()}

    @staticmethod
    def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
        if not a or not b:
            return 0.0
        dot = sum(a[t] * b.get(t, 0.0) for t in a)
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    def search(self, query: str, candidates: list[int], top_k: int) -> list[Retrieved]:
        q = self._vec(Counter(_tokenize(query)))
        scored = []
        for i in candidates:
            s = self._cosine(q, self._vec(self._tf[i]))
            if s > 0:
                scored.append(Retrieved(self.documents[i].doc_id, s, self.documents[i].text))
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]


class Retriever:
    """Authorization-aware wrapper around a backend retriever."""

    def __init__(self, policy: AccessPolicy | None = None, documents: list[Document] | None = None):
        self.policy = policy or AccessPolicy.load()
        self.documents = documents if documents is not None else load_documents()
        self._backend = BuiltinRetriever(self.documents)
        if settings.retriever_backend == "chroma":
            self._backend = _build_chroma(self.documents)  # lazy; see below

    def retrieve(self, user: User, query: str, top_k: int | None = None) -> list[Retrieved]:
        top_k = top_k or settings.top_k
        # Authorization filter FIRST: only index documents this user may read.
        allowed = [
            i for i, d in enumerate(self.documents)
            if self.policy.can_read_document(user, d.doc_id)
        ]
        return self._backend.search(query, allowed, top_k)


def _build_chroma(documents):  # pragma: no cover - optional backend
    try:
        import chromadb  # noqa: F401
    except ImportError as e:  # pragma: no cover
        raise RuntimeError(
            "AEGIS_RETRIEVER=chroma but chromadb is not installed (pip install chromadb)"
        ) from e
    # A real ChromaDB-backed retriever would be constructed here; the authorization
    # filter in Retriever.retrieve still applies by restricting the candidate ids.
    raise NotImplementedError("ChromaDB backend is a stub in the skeleton; builtin is the default.")
