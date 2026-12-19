"""Policy search: one chunk per policy section, stored in Chroma.

Each chunk has a short ID such as HR-01.3 (document HR-01, section 3). The
model cites these IDs, and the output guard turns them into a source list.
"""

import hashlib
import re
from dataclasses import dataclass

import chromadb

from . import config

TOP_K = 4
MAX_DISTANCE = 0.8  # cosine distance; weaker matches are dropped


@dataclass(frozen=True)
class Section:
    id: str
    document: str
    heading: str
    file: str
    text: str


def load_sections() -> list[Section]:
    sections = []
    for path in sorted(config.POLICY_DIR.glob("*.md")):
        title, *parts = re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
        code, document = title.strip().removeprefix("# ").split(" ", 1)
        for part in parts:
            heading, body = part.split("\n", 1)
            number, name = heading.split(". ", 1)
            sections.append(Section(f"{code}.{number}", document.strip(), name.strip(), path.name, body.strip()))
    return sections


class PolicyIndex:
    def __init__(self) -> None:
        self.sections = {s.id: s for s in load_sections()}
        client = chromadb.PersistentClient(
            path=str(config.CHROMA_DIR), settings=chromadb.Settings(anonymized_telemetry=False)
        )
        # The name holds a hash of the content, so edited policies are re-indexed.
        digest = hashlib.sha256(repr(sorted(self.sections.items())).encode()).hexdigest()[:12]
        name = f"policies-{digest}"
        for old in client.list_collections():
            if old.name != name:
                client.delete_collection(old.name)
        # Chroma's default embedding model is all-MiniLM-L6-v2, run locally.
        self.collection = client.get_or_create_collection(name, configuration={"hnsw": {"space": "cosine"}})
        if self.collection.count() != len(self.sections):
            self.collection.upsert(
                ids=list(self.sections),
                documents=[f"{s.document}: {s.heading}\n{s.text}" for s in self.sections.values()],
            )

    def search(self, query: str) -> list[Section]:
        found = self.collection.query(query_texts=[query], n_results=TOP_K, include=["distances"])
        return [
            self.sections[id_]
            for id_, distance in zip(found["ids"][0], found["distances"][0])
            if distance <= MAX_DISTANCE
        ]


if __name__ == "__main__":
    index = PolicyIndex()
    print(f"Indexed {index.collection.count()} policy sections in {config.CHROMA_DIR}")
