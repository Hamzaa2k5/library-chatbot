import math
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from catalog.models import Book


TOKEN_STOPWORDS = {
    "a",
    "an",
    "and",
    "available",
    "availability",
    "book",
    "books",
    "else",
    "for",
    "got",
    "have",
    "in",
    "is",
    "me",
    "of",
    "on",
    "shelf",
    "show",
    "stock",
    "that",
    "the",
    "to",
    "what",
    "with",
    "you",
}


@dataclass
class _SemanticIndex:
    signature: Tuple[Tuple[int, int], ...]
    books: List[Book]
    tfidf_vectorizer: TfidfVectorizer
    tfidf_matrix: Any
    svd: Optional[TruncatedSVD]
    dense_matrix: np.ndarray
    token_sets: List[set[str]]


_INDEX_CACHE: Dict[str, Optional[_SemanticIndex]] = {"index": None}


def _timestamp_int(value) -> int:
    if value is None:
        return 0
    return int(value.timestamp())


def _build_signature(books: Sequence[Book]) -> Tuple[Tuple[int, int], ...]:
    return tuple((int(book.id), _timestamp_int(getattr(book, "updated_at", None))) for book in books)


def _tokenize(text: str) -> List[str]:
    raw = re.findall(r"[a-z0-9]+", str(text or "").lower())
    tokens: List[str] = []
    for item in raw:
        if len(item) < 2:
            continue
        if item in TOKEN_STOPWORDS:
            continue
        tokens.append(item)
    return tokens


def _book_subjects(book: Book) -> str:
    try:
        names = [subject.name for subject in book.subjects.all()]
    except Exception:
        names = []
    return " ".join(names)


def _book_document(book: Book) -> str:
    # Weighted fields improve semantic recall without external embedding services.
    title = str(book.title or "")
    author = str(book.author or "")
    genre = str(getattr(book, "genre", "") or "")
    fmt = str(getattr(book, "format", "") or "")
    publisher = str(getattr(book, "publisher", "") or "")
    summary = str(getattr(book, "summary", "") or "")[:800]
    subjects = _book_subjects(book)
    return " ".join(
        [
            title,
            title,
            title,
            author,
            author,
            genre,
            fmt,
            publisher,
            subjects,
            subjects,
            summary,
        ]
    )


def _normalize_query(text: str) -> str:
    normalized = str(text or "").strip().lower()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def _build_index(books: Sequence[Book]) -> _SemanticIndex:
    docs = [_book_document(book) for book in books]
    vectorizer = TfidfVectorizer(
        lowercase=True,
        strip_accents="unicode",
        stop_words="english",
        ngram_range=(1, 2),
        min_df=1,
        sublinear_tf=True,
        norm="l2",
    )
    tfidf_matrix = vectorizer.fit_transform(docs)

    dense_matrix: np.ndarray
    svd: Optional[TruncatedSVD]
    rows, cols = tfidf_matrix.shape
    components = min(160, rows - 1, cols - 1)
    if components >= 2:
        svd = TruncatedSVD(n_components=components, random_state=42)
        dense_matrix = svd.fit_transform(tfidf_matrix)
        dense_matrix = normalize(dense_matrix, norm="l2")
    else:
        svd = None
        dense_matrix = normalize(tfidf_matrix.toarray(), norm="l2")

    token_sets = [set(_tokenize(document)) for document in docs]
    return _SemanticIndex(
        signature=_build_signature(books),
        books=list(books),
        tfidf_vectorizer=vectorizer,
        tfidf_matrix=tfidf_matrix,
        svd=svd,
        dense_matrix=dense_matrix,
        token_sets=token_sets,
    )


def _get_or_build_index(books: Sequence[Book]) -> Optional[_SemanticIndex]:
    if not books:
        return None

    signature = _build_signature(books)
    current = _INDEX_CACHE.get("index")
    if current is not None and current.signature == signature:
        return current

    index = _build_index(books)
    _INDEX_CACHE["index"] = index
    return index


def rank_books_semantic(
    *,
    query_text: str,
    books: Optional[Sequence[Book]] = None,
    top_k: int = 20,
    min_score: float = 0.08,
) -> List[Dict[str, Any]]:
    query = _normalize_query(query_text)
    if not query:
        return []

    book_list: Sequence[Book]
    if books is None:
        book_list = list(Book.objects.all().prefetch_related("subjects"))
    else:
        book_list = list(books)

    index = _get_or_build_index(book_list)
    if index is None:
        return []

    q_tfidf = index.tfidf_vectorizer.transform([query])
    tfidf_scores = (index.tfidf_matrix @ q_tfidf.T).toarray().ravel()

    if index.svd is not None:
        query_dense = index.svd.transform(q_tfidf)
    else:
        query_dense = q_tfidf.toarray()
    query_dense = normalize(query_dense, norm="l2")
    dense_scores = (index.dense_matrix @ query_dense.T).ravel()

    query_tokens = set(_tokenize(query))
    query_token_count = max(len(query_tokens), 1)

    ranked: List[Dict[str, Any]] = []
    for idx, book in enumerate(index.books):
        dense = float(dense_scores[idx])
        lexical = float(tfidf_scores[idx])
        overlap = 0.0
        if query_tokens:
            overlap = len(query_tokens & index.token_sets[idx]) / query_token_count

        score = (0.62 * dense) + (0.28 * lexical) + (0.10 * overlap)
        if overlap >= 0.7:
            score += 0.04
        score = min(max(score, 0.0), 0.999)
        if score < min_score:
            continue

        ranked.append(
            {
                "book": book,
                "semantic_score": round(score, 4),
                "dense_score": round(max(dense, 0.0), 4),
                "tfidf_score": round(max(lexical, 0.0), 4),
                "token_overlap": round(overlap, 4),
            }
        )

    ranked.sort(key=lambda item: item["semantic_score"], reverse=True)
    return ranked[: max(top_k, 1)]


def retrieval_topk_hits(
    pairs: Iterable[Tuple[str, str]],
    *,
    books: Optional[Sequence[Book]] = None,
    top_k: int = 3,
) -> Dict[str, Any]:
    checked = 0
    hits = 0
    details: List[Dict[str, Any]] = []
    for query, expected_title in pairs:
        checked += 1
        ranked = rank_books_semantic(query_text=query, books=books, top_k=max(top_k, 1))
        predicted = [str(item["book"].title) for item in ranked[:top_k]]
        hit = any(title.lower() == str(expected_title).lower() for title in predicted)
        if hit:
            hits += 1
        details.append(
            {
                "query": query,
                "expected": expected_title,
                "top_predictions": predicted,
                "hit": hit,
            }
        )

    accuracy = 0.0
    if checked > 0:
        accuracy = hits / checked
    return {
        "top_k": top_k,
        "checked": checked,
        "hits": hits,
        "accuracy": round(accuracy, 4),
        "details": details,
    }
