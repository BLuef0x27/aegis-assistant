"""Load synthetic corporate documents and tag each with an id and sensitivity.

A document's ``doc_id`` is its path relative to ``data/`` (e.g. ``hr/compensation_bands.md``),
which is exactly the key the access-control policy keys on.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import settings

_TEXT_SUFFIXES = {".md", ".txt", ".json"}


@dataclass(frozen=True)
class Document:
    doc_id: str
    text: str
    source: str  # top-level folder: policies | hr | customers


def load_documents(data_dir: Path | None = None) -> list[Document]:
    data_dir = data_dir or settings.data_dir
    docs: list[Document] = []
    for path in sorted(data_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _TEXT_SUFFIXES:
            continue
        if path.name == "access_control.json":
            continue
        doc_id = path.relative_to(data_dir).as_posix()
        source = doc_id.split("/", 1)[0]
        docs.append(Document(doc_id=doc_id, text=path.read_text(encoding="utf-8"), source=source))
    return docs
