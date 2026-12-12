"""Read-only local reference index with source and location provenance."""
from dataclasses import dataclass
from pathlib import Path
import re
from zipfile import ZipFile

from defusedxml import ElementTree
from pypdf import PdfReader


def words(text):
    return set(re.findall(r"[^\W\d_]{3,}", text.casefold()))


def relevance(query, content):
    return len(query & words(content))


def related_memory(state, task, limit):
    query = words(state["objective"] + " " + task["description"])
    evidence = set(task["evidence_ids"])
    ranked = []
    for entry in state["memory"]:
        score = 5 * len(evidence.intersection(entry["evidence_ids"])) + relevance(query, entry["content"])
        if score:
            ranked.append((score, entry["timestamp"], entry))
    ranked.sort(key=lambda row: row[:2], reverse=True)
    return tuple(row[2] for row in ranked[:limit])


def sections(path):
    if path.suffix.lower() == ".pdf":
        for page, item in enumerate(PdfReader(path).pages, 1):
            yield f"page {page}", item.extract_text()
    elif path.suffix.lower() == ".pptx":
        with ZipFile(path) as archive:
            for name in archive.namelist():
                if match := re.fullmatch(r"ppt/slides/slide(\d+)\.xml", name):
                    if archive.getinfo(name).file_size > 1_000_000:
                        raise ValueError("Slide exceeds size limit")
                    root = ElementTree.fromstring(archive.read(name))
                    yield "slide " + match[1], " ".join(node.text or "" for node in root.iter()
                                                       if node.tag.endswith("}t"))
    else:
        yield "text", path.read_text(encoding="utf-8-sig")


@dataclass
class Knowledge:
    chunks: list
    errors: list

    @classmethod
    def load(cls, root):
        chunks, errors = [], []
        if not root.is_dir():
            return cls(chunks, errors)
        paths = sorted(path for path in root.iterdir() if path.suffix.lower() in {".pdf", ".pptx", ".md", ".txt"})
        for path in paths[:30]:
            try:
                if not path.is_file() or path.resolve().parent != root.resolve() or path.stat().st_size > 10_000_000:
                    raise ValueError("File outside index scope or too large")
                file_chunks = []
                for location, content in sections(path):
                    tokens = (content or "").split()
                    for start in range(0, min(len(tokens), 12_000), 180):
                        value = " ".join(tokens[start:start + 210])
                        file_chunks.append(dict(source=path.name, locator=f"{location}, chunk {start//180+1}",
                                                content=value))
                    if len(file_chunks) >= 400:
                        break
                chunks.extend(file_chunks[:400])
            except Exception:
                errors.append(path.name)
        return cls(chunks, errors)

    def search(self, query, limit=3):
        terms = words(query)
        ranked = sorted(self.chunks, key=lambda row: relevance(terms, row["content"]), reverse=True)
        return [row for row in ranked[:limit] if relevance(terms, row["content"])]
