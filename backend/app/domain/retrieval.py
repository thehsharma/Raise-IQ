"""Module N - document retrieval for the knowledge base.

A deliberately simple BM25-style keyword search over company documents. No
vector database, no embedding service, no extra infrastructure.

WHY NOT EMBEDDINGS?
-------------------
A bright bar plant has tens of reference documents, not millions. At that size
keyword scoring finds the right passage essentially every time, runs in
microseconds, needs no API call, and - most usefully - can explain exactly why
a passage matched. An embedding index would add a service to operate and a
model to pay for, in exchange for nothing measurable at this scale. If the
corpus ever grows past a few thousand documents, this module is the single
place that would change.

THE RULE THAT MATTERS
---------------------
If nothing relevant is found, say so. An answer invented about company policy
is worse than no answer, because staff will act on it.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

#: Words too common to carry meaning in a technical corpus.
_STOP_WORDS = frozenset(
    """
    a an the and or but if then than that this these those is are was were be been being
    of to in on at by for with from as it its into about over under can could should would
    will shall may might must do does did done have has had not no yes we you they he she
    i what which who whom whose when where why how all any each some such only own same so
    """.split()
)

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")

#: A passage must beat this BM25 score to be considered at all.
RELEVANCE_THRESHOLD = 0.55

#: ...and the question's *distinctive* words must actually be present.
#:
#: Plain word-count coverage is not enough. "What is the share price of the
#: company?" matched a packaging document on the words "price" and "company" -
#: two words out of three - and would have answered a question about share
#: prices with a paragraph about wooden boxes.
#:
#: The fix is to weight coverage by how discriminating each word is. "company"
#: appears in every document and carries almost no information, so matching it
#: earns almost nothing; "share" appears in none, so failing to match it costs
#: a great deal. A passage now has to contain the words that make the question
#: specific, not the words it happens to share with the corpus.
MIN_WEIGHTED_COVERAGE = 0.45

_K1 = 1.5
_B = 0.75


def tokenise(text: str) -> list[str]:
    """Lower-case, split on non-alphanumerics, drop stop words.

    Steel grades survive intact: ``EN8`` becomes ``en8`` rather than ``en`` and
    ``8``, which matters because ``en`` alone would match half the corpus.
    """
    return [
        token
        for token in _TOKEN_RE.findall(text.lower())
        if token not in _STOP_WORDS and len(token) > 1
    ]


@dataclass
class Passage:
    """A retrievable chunk of a document."""

    document_id: int
    document_title: str
    doc_type: str | None
    chunk_index: int
    text: str
    tokens: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.tokens:
            self.tokens = tokenise(self.text)


@dataclass
class SearchHit:
    """One matching passage, with the evidence for why it matched."""

    passage: Passage
    score: float
    matched_terms: list[str]

    @property
    def citation(self) -> str:
        return f"{self.passage.document_title} (part {self.passage.chunk_index + 1})"


def chunk_document(
    document_id: int,
    title: str,
    doc_type: str | None,
    content: str,
    *,
    target_words: int = 120,
) -> list[Passage]:
    """Split a document into paragraph-sized passages.

    Chunking by paragraph rather than by a fixed character count keeps a rule
    and its qualifying sentence together - splitting "h9 is achievable" from
    "except above 60 mm" would produce a citation that is technically accurate
    and practically wrong.
    """
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", content) if p.strip()]
    passages: list[Passage] = []
    buffer: list[str] = []
    buffer_words = 0

    def flush() -> None:
        nonlocal buffer, buffer_words
        if buffer:
            passages.append(
                Passage(
                    document_id=document_id,
                    document_title=title,
                    doc_type=doc_type,
                    chunk_index=len(passages),
                    text="\n\n".join(buffer),
                )
            )
            buffer, buffer_words = [], 0

    for paragraph in paragraphs:
        words = len(paragraph.split())
        if buffer_words + words > target_words and buffer:
            flush()
        buffer.append(paragraph)
        buffer_words += words
    flush()

    return passages


class RetrievalIndex:
    """A searchable corpus of passages with precomputed term statistics.

    Built once from the documents, then queried many times. Holding the
    inverse-document-frequency table on the index (rather than recomputing it
    per query) is what makes weighted coverage cheap to check.
    """

    def __init__(self, passages: list[Passage]) -> None:
        self.passages = passages
        self.total = len(passages)
        self.average_length = (
            sum(len(p.tokens) for p in passages) / self.total if self.total else 0.0
        )
        self.document_frequency: Counter[str] = Counter()
        for passage in passages:
            for term in set(passage.tokens):
                self.document_frequency[term] += 1

    def idf(self, term: str) -> float:
        """How much information this term carries.

        A term in every passage scores near zero; a term in none scores highest.
        """
        if self.total == 0:
            return 0.0
        appearances = self.document_frequency.get(term, 0)
        return math.log(1 + (self.total - appearances + 0.5) / (appearances + 0.5))

    def search(self, query: str, *, limit: int = 4) -> list[SearchHit]:
        """Rank passages against a query using BM25.

        BM25 improves on naive word counting in two ways that matter here:
        a rare word (``h9``) counts for far more than a common one (``bar``),
        and a long passage does not win simply by containing more words.
        """
        query_terms = tokenise(query)
        if not query_terms or not self.passages:
            return []

        hits: list[SearchHit] = []
        for passage in self.passages:
            counts = Counter(passage.tokens)
            length = len(passage.tokens) or 1
            score = 0.0
            matched: list[str] = []

            for term in set(query_terms):
                frequency = counts.get(term, 0)
                if frequency == 0:
                    continue
                matched.append(term)
                numerator = frequency * (_K1 + 1)
                denominator = frequency + _K1 * (
                    1 - _B + _B * length / self.average_length
                )
                score += self.idf(term) * numerator / denominator

            if score > 0:
                hits.append(
                    SearchHit(
                        passage=passage, score=round(score, 4), matched_terms=sorted(matched)
                    )
                )

        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:limit]

    def weighted_coverage(self, query: str, hit: SearchHit) -> float:
        """How much of the question's *information* this passage accounts for.

        Each query word is weighted by its IDF, so matching "company" barely
        counts while missing "share" counts heavily against.
        """
        query_terms = set(tokenise(query))
        if not query_terms:
            return 0.0
        total_weight = sum(self.idf(term) for term in query_terms)
        if total_weight <= 0:
            return 0.0
        matched_weight = sum(
            self.idf(term) for term in set(hit.matched_terms) & query_terms
        )
        return matched_weight / total_weight

    def is_relevant(self, query: str, hits: list[SearchHit]) -> bool:
        """Whether the best match is good enough to answer from.

        Both tests must pass: a high enough score, and enough of the question's
        distinctive vocabulary actually present. Either alone produces confident
        answers to questions the documents do not address.
        """
        if not hits:
            return False
        return (
            hits[0].score >= RELEVANCE_THRESHOLD
            and self.weighted_coverage(query, hits[0]) >= MIN_WEIGHTED_COVERAGE
        )


def build_index(documents) -> RetrievalIndex:
    """Build a searchable index from KnowledgeDocument rows."""
    passages: list[Passage] = []
    for document in documents:
        passages.extend(
            chunk_document(
                document.id, document.title, document.doc_type, document.content
            )
        )
    return RetrievalIndex(passages)
