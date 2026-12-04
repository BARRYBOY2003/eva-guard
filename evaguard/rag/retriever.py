"""Knowledge base + TF-IDF retriever for the RAG step.

Each markdown file in corpus/ is one knowledge document. Structured lines are
parsed so that agents can use them directly:

    ID: eclipse
    TYPE: attack | benign | reference
    SIGNATURE: feature:dir:weight ; ...   (dir: + up, - down, 0 stays normal)
    EVIDENCE: check ; check ; ...         (confirmation plan)
    COUNTER: check ; ...                  (counter-evidence checks)
    MITIGATION: free text

The SIGNATURE is also indexed as direction tokens (e.g. ``peer_count__baisse``),
repeated according to the feature weight. The query built from an incident uses
the same tokens, so retrieval matches the incident's shape and not only words.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .. import config as C


@dataclass
class KBDoc:
    id: str
    type: str
    title: str
    text: str
    path: str
    signature: list[tuple[str, str, float]] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    counter: list[str] = field(default_factory=list)
    mitigation: str = ""

    def short(self, max_chars: int = 900) -> str:
        """Compact text used in LLM prompts."""
        body = self.text.split("## Description", 1)[-1]
        return (f"[{self.id}] ({self.type}) {self.title}\n"
                f"Signature: {', '.join(f'{f}{d}' for f, d, _ in self.signature)}\n"
                f"{body.strip()[:max_chars]}")


DIR_TOKEN = {"+": "hausse", "-": "baisse", "0": "stable"}


def signature_tokens(signature) -> str:
    return " ".join(" ".join([f"{f}__{DIR_TOKEN[d]}"] * max(1, round(3 * w))) for f, d, w in signature)


def _split_list(value: str) -> list[str]:
    return [v.strip() for v in value.split(";") if v.strip()]


def parse_doc(path: Path) -> KBDoc:
    text = path.read_text(encoding="utf-8")
    meta, title = {}, path.stem
    for line in text.splitlines():
        if line.startswith("# ") and title == path.stem:
            title = line[2:].strip()
        for key in ("ID", "TYPE", "SIGNATURE", "EVIDENCE", "COUNTER", "MITIGATION"):
            if line.startswith(key + ":"):
                meta[key] = line[len(key) + 1:].strip()
    sig = []
    for item in _split_list(meta.get("SIGNATURE", "")):
        f, d, w = item.split(":")
        sig.append((f.strip(), d.strip(), float(w)))
    return KBDoc(id=meta.get("ID", path.stem), type=meta.get("TYPE", "reference"),
                 title=title, text=text, path=str(path), signature=sig,
                 evidence=_split_list(meta.get("EVIDENCE", "")),
                 counter=_split_list(meta.get("COUNTER", "")),
                 mitigation=meta.get("MITIGATION", ""))


class Retriever:
    """TF-IDF retrieval over the knowledge base (no external service needed)."""

    def __init__(self, corpus_dir: Path = C.CORPUS_DIR):
        self.docs = [parse_doc(p) for p in sorted(Path(corpus_dir).glob("*.md"))]
        self.by_id = {d.id: d for d in self.docs}
        self.vectorizer = TfidfVectorizer(sublinear_tf=True, token_pattern=r"(?u)\b\w\w+\b")
        self.matrix = self.vectorizer.fit_transform([d.text + " " + signature_tokens(d.signature)
                                                     for d in self.docs])

    def search(self, query: str, k: int = C.RAG_TOP_K,
               types: tuple[str, ...] = ("attack", "benign")) -> list[tuple[KBDoc, float]]:
        q = self.vectorizer.transform([query])
        sims = (self.matrix @ q.T).toarray().ravel()
        order = np.argsort(-sims)
        out = [(self.docs[i], float(sims[i])) for i in order if self.docs[i].type in types]
        return out[:k]

    def get(self, doc_id: str) -> KBDoc | None:
        return self.by_id.get(doc_id)


@lru_cache(maxsize=1)
def get_retriever() -> Retriever:
    return Retriever()
