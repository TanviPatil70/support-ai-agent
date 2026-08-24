import re
from pathlib import Path

import frontmatter
from sklearn.feature_extraction.text import TfidfVectorizer

from app.models import Chunk


PROJECT_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_BASE_PATH = PROJECT_ROOT / "knowledge-base"

INTERNAL_FILENAMES = {
    "13-support-escalation.md",
    "14-internal-content-migration-notes.md",
}

HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)


def normalize_metadata(metadata: dict, filename: str) -> dict:
    """Ensure every document has metadata used for source selection."""
    normalized = {str(key).lower(): value for key, value in metadata.items()}

    filename_lower = filename.lower()

    if "legacy" in filename_lower:
        normalized.setdefault("status", "superseded")

    if "current" in filename_lower:
        normalized.setdefault("status", "active")

    if "internal" in filename_lower:
        normalized.setdefault("audience", "internal")

    normalized.setdefault("status", "active")
    normalized.setdefault("audience", "customer")
    normalized.setdefault("policy_authority", "official")

    return normalized


def document_priority(filename: str, metadata: dict) -> int:
    """Assign metadata-based precedence without deleting source material."""
    filename_lower = filename.lower()
    status = str(metadata.get("status", "")).lower()
    audience = str(metadata.get("audience", "")).lower()
    authority = str(metadata.get("policy_authority", "")).lower()

    if filename_lower in INTERNAL_FILENAMES or audience == "internal":
        return 0

    if status in {"superseded", "legacy", "deprecated", "archived"}:
        return 20

    if status == "active" and authority == "official":
        return 100

    if status == "active":
        return 80

    return 50

def query_topic_boost(query: str, chunk: Chunk) -> float:
    """
    Add small, transparent business-rule boosts for clear policy topics.

    TF-IDF still determines basic relevance. This only helps make
    authoritative topic documents win when wording overlaps.
    """
    query_lower = query.lower()
    filename = chunk.filename.lower()
    heading = chunk.heading.lower()
    text = f"{filename} {heading} {chunk.content}".lower()

    boost = 0.0

    return_terms = [
        "return",
        "refund",
        "unused",
        "resalable",
        "return window",
        "return policy",
    ]

    shipping_terms = [
        "ship",
        "shipping",
        "international",
        "canada",
        "delivery time",
        "dispatch",
        "duties",
        "taxes",
    ]

    warranty_terms = [
        "warranty",
        "lifetime",
        "manufacturing defect",
    ]

    tumbler_terms = [
        "breeze tumbler",
        "dishwasher",
        "hand-wash",
        "hand wash",
    ]

    if any(term in query_lower for term in return_terms):
        if "return" in filename or "returns" in filename:
            boost += 0.20
        if "return" in heading:
            boost += 0.12

    if "trailplus" in query_lower:
        if "09-trailplus-membership.md" == filename:
            boost += 0.30

    if any(term in query_lower for term in shipping_terms):
        if "shipping" in filename:
            boost += 0.20

        if "international" in query_lower:
            if filename == "06-international-shipping.md":
                boost += 0.40

            if "supported destinations" in heading:
                boost += 0.35

        if "canada" in query_lower:
            if filename == "06-international-shipping.md":
                boost += 0.30

            if "canada delivery estimate" in heading:
                boost += 0.45

            if "duties and taxes" in heading:
                boost += 0.40

        if any(
            phrase in query_lower
            for phrase in ["how long", "how many days", "delivery time", "take"]
        ):
            if "delivery estimate" in heading:
                boost += 0.40

    if any(term in query_lower for term in warranty_terms):
        if filename == "07-warranty.md":
            boost += 0.30

    if any(term in query_lower for term in tumbler_terms):
        if filename in {
            "11-product-care.md",
            "12-breeze-tumbler-product-card.md",
        }:
            boost += 0.25

    return boost

def split_markdown_by_heading(content: str) -> list[tuple[str, str]]:
    """
    Split documents into heading-based chunks.

    The supplied corpus has a few headings placed on the same physical
    line as nearby content, so normalize those first.
    """
    normalized = content.replace("\r\n", "\n")
    normalized = re.sub(r"(?<!\n)(##+\s+)", r"\n\1", normalized)
    normalized = re.sub(r"(?<!\n)(#\s+)", r"\n\1", normalized)

    matches = list(HEADING_PATTERN.finditer(normalized))

    if not matches:
        return [("Document", normalized.strip())]

    sections: list[tuple[str, str]] = []

    preamble = normalized[:matches[0].start()].strip()
    if preamble:
        sections.append(("Overview", preamble))

    for index, match in enumerate(matches):
        heading = match.group(2).strip().lstrip("#").strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized)
        body = normalized[start:end].strip()

        if body:
            sections.append((heading, body))

    return sections


class KnowledgeBaseRetriever:
    def __init__(self, knowledge_base_path: Path = KNOWLEDGE_BASE_PATH):
        self.knowledge_base_path = knowledge_base_path
        self.chunks: list[Chunk] = []
        self.vectorizer = TfidfVectorizer(
            lowercase=True,
            stop_words="english",
            ngram_range=(1, 2),
        )
        self.matrix = None

    def build_index(self) -> None:
        chunks: list[Chunk] = []

        for file_path in sorted(self.knowledge_base_path.glob("*.md")):
            post = frontmatter.load(file_path)
            metadata = normalize_metadata(post.metadata, file_path.name)
            priority = document_priority(file_path.name, metadata)

            for heading, section_text in split_markdown_by_heading(post.content):
                chunks.append(
                    Chunk(
                        filename=file_path.name,
                        heading=heading,
                        content=section_text,
                        metadata=metadata,
                        priority=priority,
                    )
                )

        self.chunks = chunks

        searchable_texts = [
            f"{chunk.filename} {chunk.heading} {chunk.content}"
            for chunk in self.chunks
        ]

        self.matrix = self.vectorizer.fit_transform(searchable_texts)

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        include_internal: bool = False,
    ) -> list[Chunk]:
        if self.matrix is None:
            self.build_index()

        query_vector = self.vectorizer.transform([query])
        similarity_scores = (self.matrix @ query_vector.T).toarray().ravel()

        ranked_chunks: list[Chunk] = []

        for chunk, similarity in zip(self.chunks, similarity_scores):
            audience = str(chunk.metadata.get("audience", "")).lower()
            status = str(chunk.metadata.get("status", "")).lower()

            if not include_internal and (
                chunk.filename in INTERNAL_FILENAMES or audience == "internal"
            ):
                continue

            # Superseded documents must not be used as customer-facing authority.
            # They remain in the source corpus and can still be inspected in debug
            # or conflict-analysis paths when explicitly needed.
            if not include_internal and status in {
                "superseded",
                "legacy",
                "deprecated",
                "archived",
            }:
                continue

            if similarity <= 0:
                continue
            # Relevance remains primary; metadata breaks close ties safely.
            adjusted_score = (
                float(similarity)
                + (chunk.priority / 10000)
                + query_topic_boost(query, chunk)
            )

            ranked_chunks.append(
                Chunk(
                    filename=chunk.filename,
                    heading=chunk.heading,
                    content=chunk.content,
                    metadata=chunk.metadata,
                    score=adjusted_score,
                    priority=chunk.priority,
                )
            )

        ranked_chunks.sort(key=lambda chunk: chunk.score, reverse=True)

        return ranked_chunks[:top_k]