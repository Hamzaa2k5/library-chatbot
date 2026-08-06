import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from catalog.models import Book

try:
    from sentence_transformers import CrossEncoder
except Exception:  # pragma: no cover - optional dependency
    CrossEncoder = None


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

BM25_K1 = float(os.getenv("CHATBOT_BM25_K1", "1.5"))
BM25_B = float(os.getenv("CHATBOT_BM25_B", "0.75"))
RRF_K = int(os.getenv("CHATBOT_RRF_K", "60"))
FIRST_STAGE_TOP_K = int(os.getenv("CHATBOT_FIRST_STAGE_TOP_K", "24"))

PHRASE_NORMALIZATIONS: Sequence[Tuple[str, str]] = (
    (r"\bangles?\s+demon(?:s)?\b", "angels and demons"),
    (r"\bartifical\b", "artificial"),
    (r"\bcyber[\s-]?sec(?:urity)?\b", "cybersecurity"),
    (r"\bnonfiction\b", "non fiction"),
    (r"\bpsych\b", "psychology"),
    (r"\bcomp\s*sci\b", "computer science"),
)

QUERY_SYNONYMS: Dict[str, Sequence[str]] = {
    "cybersecurity": ("information security", "network security", "computer security"),
    "software engineering": ("software design", "clean code", "design patterns"),
    "organic chemistry": ("chemistry", "reaction mechanisms", "synthesis"),
    "machine learning": ("artificial intelligence", "data science", "predictive models"),
    "artificial intelligence": ("machine learning", "deep learning", "intelligent systems"),
    "computer science": ("algorithms", "programming", "systems"),
    "psychology": ("behavioral science", "mental health"),
    "mental health": ("psychology", "wellbeing", "behavioral science"),
    "finance": ("investing", "economics", "money"),
    "history": ("historical", "civilization", "world history"),
    "fantasy": ("fiction", "epic fantasy"),
    "thriller": ("mystery", "suspense"),
}

TOKEN_SYNONYMS: Dict[str, Sequence[str]] = {
    "ai": ("artificial intelligence", "machine learning"),
    "ml": ("machine learning", "artificial intelligence"),
    "organic": ("organic chemistry",),
    "chem": ("chemistry",),
    "psy": ("psychology",),
    "db": ("database",),
    "infosec": ("cybersecurity", "information security"),
}


@dataclass
class _SemanticIndex:
    signature: Tuple[Tuple[int, int], ...]
    books: List[Book]
    docs: List[str]
    token_sets: List[set[str]]
    token_counters: List[Counter]
    doc_lengths: List[int]
    avg_doc_len: float
    idf: Dict[str, float]
    tfidf_vectorizer: TfidfVectorizer
    tfidf_matrix: Any
    svd: Optional[TruncatedSVD]
    dense_matrix: np.ndarray


_INDEX_CACHE: Dict[str, Optional[_SemanticIndex]] = {"index": None}
_RERANKER_CACHE: Dict[str, Any] = {"name": None, "model": None, "disabled": False}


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
    title = str(book.title or "")
    author = str(book.author or "")
    genre = str(getattr(book, "genre", "") or "")
    fmt = str(getattr(book, "format", "") or "")
    publisher = str(getattr(book, "publisher", "") or "")
    summary = str(getattr(book, "summary", "") or "")[:1200]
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
    for pattern, replacement in PHRASE_NORMALIZATIONS:
        normalized = re.sub(pattern, replacement, normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def _expand_query_text(query: str) -> str:
    normalized = _normalize_query(query)
    if not normalized:
        return ""

    extras: List[str] = []
    padded = f" {normalized} "
    for key, values in QUERY_SYNONYMS.items():
        if f" {key} " in padded:
            extras.extend(values)

    for token in _tokenize(normalized):
        extras.extend(TOKEN_SYNONYMS.get(token, ()))

    deduped: List[str] = []
    seen: set[str] = set()
    for part in [normalized, *extras]:
        item = str(part or "").strip()
        if not item:
            continue
        if item in seen:
            continue
        seen.add(item)
        deduped.append(item)
    return " ".join(deduped)


def _build_bm25_idf(token_counters: Sequence[Counter]) -> Dict[str, float]:
    doc_count = max(len(token_counters), 1)
    doc_freq: Counter = Counter()
    for counter in token_counters:
        for token in counter.keys():
            doc_freq[token] += 1
    idf: Dict[str, float] = {}
    for token, df in doc_freq.items():
        idf[token] = math.log(1.0 + ((doc_count - df + 0.5) / (df + 0.5)))
    return idf


def _build_index(books: Sequence[Book]) -> _SemanticIndex:
    docs = [_book_document(book) for book in books]
    tokenized_docs = [_tokenize(document) for document in docs]
    token_counters = [Counter(tokens) for tokens in tokenized_docs]
    doc_lengths = [len(tokens) for tokens in tokenized_docs]
    avg_doc_len = float(sum(doc_lengths) / max(len(doc_lengths), 1))
    idf = _build_bm25_idf(token_counters)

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
    components = min(192, rows - 1, cols - 1)
    if components >= 2:
        svd = TruncatedSVD(n_components=components, random_state=42)
        dense_matrix = svd.fit_transform(tfidf_matrix)
        dense_matrix = normalize(dense_matrix, norm="l2")
    else:
        svd = None
        dense_matrix = normalize(tfidf_matrix.toarray(), norm="l2")

    token_sets = [set(tokens) for tokens in tokenized_docs]
    return _SemanticIndex(
        signature=_build_signature(books),
        books=list(books),
        docs=docs,
        token_sets=token_sets,
        token_counters=token_counters,
        doc_lengths=doc_lengths,
        avg_doc_len=avg_doc_len,
        idf=idf,
        tfidf_vectorizer=vectorizer,
        tfidf_matrix=tfidf_matrix,
        svd=svd,
        dense_matrix=dense_matrix,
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


def _bm25_scores(query_tokens: Sequence[str], index: _SemanticIndex) -> np.ndarray:
    scores = np.zeros(len(index.books), dtype=float)
    if not query_tokens:
        return scores
    avg_len = max(index.avg_doc_len, 1.0)
    for idx, token_counter in enumerate(index.token_counters):
        doc_len = max(index.doc_lengths[idx], 1)
        denom_const = BM25_K1 * (1.0 - BM25_B + BM25_B * (doc_len / avg_len))
        score = 0.0
        for token in query_tokens:
            tf = float(token_counter.get(token, 0.0))
            if tf <= 0:
                continue
            idf = float(index.idf.get(token, 0.0))
            denom = tf + denom_const
            if denom <= 0:
                continue
            score += idf * ((tf * (BM25_K1 + 1.0)) / denom)
        scores[idx] = score
    return scores


def _build_rank_map(scores: np.ndarray) -> Dict[int, int]:
    ranked = np.argsort(scores)[::-1]
    rank_map: Dict[int, int] = {}
    rank = 1
    for idx in ranked:
        if scores[idx] <= 0:
            continue
        rank_map[int(idx)] = rank
        rank += 1
    return rank_map


def _rrf_score(idx: int, *rank_maps: Dict[int, int]) -> float:
    score = 0.0
    for rank_map in rank_maps:
        rank = rank_map.get(idx)
        if rank is None:
            continue
        score += 1.0 / (RRF_K + float(rank))
    return score


def _reranker_enabled() -> bool:
    return str(os.getenv("CHATBOT_ENABLE_CROSS_ENCODER", "false")).lower() in {"1", "true", "yes", "on"}


def _get_cross_encoder() -> Optional[Any]:
    if not _reranker_enabled():
        return None
    if CrossEncoder is None:
        return None
    if _RERANKER_CACHE.get("disabled"):
        return None
    model_name = os.getenv("CHATBOT_CROSS_ENCODER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
    if _RERANKER_CACHE.get("model") is not None and _RERANKER_CACHE.get("name") == model_name:
        return _RERANKER_CACHE["model"]
    try:
        model = CrossEncoder(model_name)
    except Exception:
        _RERANKER_CACHE["disabled"] = True
        return None
    _RERANKER_CACHE["name"] = model_name
    _RERANKER_CACHE["model"] = model
    _RERANKER_CACHE["disabled"] = False
    return model


def _heuristic_rerank_scores(
    query: str,
    *,
    candidate_indices: Sequence[int],
    index: _SemanticIndex,
) -> List[float]:
    query_norm = " ".join(_tokenize(query))
    query_tokens = set(_tokenize(query))
    scores: List[float] = []
    for idx in candidate_indices:
        book = index.books[idx]
        title_norm = " ".join(_tokenize(book.title))
        doc_tokens = index.token_sets[idx]
        overlap = 0.0
        if query_tokens and doc_tokens:
            overlap = len(query_tokens & doc_tokens) / max(len(query_tokens), 1)
        title_ratio = SequenceMatcher(None, query_norm, title_norm).ratio() if title_norm else 0.0
        contains = 1.0 if query_norm and title_norm and (query_norm in title_norm or title_norm in query_norm) else 0.0
        score = (0.52 * overlap) + (0.36 * title_ratio) + (0.12 * contains)
        scores.append(float(min(max(score, 0.0), 1.0)))
    return scores


def _cross_encoder_scores(
    query: str,
    *,
    candidate_indices: Sequence[int],
    index: _SemanticIndex,
) -> Tuple[List[float], str]:
    model = _get_cross_encoder()
    if model is None:
        return _heuristic_rerank_scores(query, candidate_indices=candidate_indices, index=index), "heuristic"
    pairs = []
    for idx in candidate_indices:
        book = index.books[idx]
        pairs.append((query, f"{book.title} | {book.author} | {index.docs[idx][:1000]}"))
    try:
        raw = model.predict(pairs)
    except Exception:
        return _heuristic_rerank_scores(query, candidate_indices=candidate_indices, index=index), "heuristic"
    arr = np.array(raw, dtype=float)
    if arr.size == 0:
        return [], "cross_encoder"
    min_val = float(np.min(arr))
    max_val = float(np.max(arr))
    if (max_val - min_val) < 1e-6:
        norm = np.ones_like(arr, dtype=float) * 0.5
    else:
        norm = (arr - min_val) / (max_val - min_val)
    return [float(x) for x in norm.tolist()], "cross_encoder"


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
    expanded_query = _expand_query_text(query)

    if books is None:
        book_list = list(Book.objects.all().prefetch_related("subjects"))
    else:
        book_list = list(books)
    index = _get_or_build_index(book_list)
    if index is None:
        return []

    q_tfidf = index.tfidf_vectorizer.transform([expanded_query])
    tfidf_scores = (index.tfidf_matrix @ q_tfidf.T).toarray().ravel()
    if index.svd is not None:
        query_dense = index.svd.transform(q_tfidf)
    else:
        query_dense = q_tfidf.toarray()
    query_dense = normalize(query_dense, norm="l2")
    dense_scores = (index.dense_matrix @ query_dense.T).ravel()
    bm25_scores = _bm25_scores(_tokenize(expanded_query), index)

    dense_rank = _build_rank_map(dense_scores)
    bm25_rank = _build_rank_map(bm25_scores)
    tfidf_rank = _build_rank_map(tfidf_scores)

    candidate_pool: List[Tuple[int, float, float, float, float]] = []
    for idx, book in enumerate(index.books):
        dense = float(max(dense_scores[idx], 0.0))
        bm25 = float(max(bm25_scores[idx], 0.0))
        tfidf = float(max(tfidf_scores[idx], 0.0))
        rrf = _rrf_score(idx, dense_rank, bm25_rank, tfidf_rank)
        fusion = (0.70 * rrf) + (0.20 * dense) + (0.10 * tfidf)
        if fusion <= 0:
            continue
        candidate_pool.append((idx, fusion, dense, bm25, tfidf))

    candidate_pool.sort(key=lambda row: row[1], reverse=True)
    first_stage = candidate_pool[: max(FIRST_STAGE_TOP_K, top_k)]
    if not first_stage:
        return []

    candidate_indices = [row[0] for row in first_stage]
    rerank_scores, rerank_source = _cross_encoder_scores(
        query,
        candidate_indices=candidate_indices,
        index=index,
    )
    if not rerank_scores:
        rerank_scores = [0.0] * len(candidate_indices)

    fusion_by_idx = {idx: fusion for idx, fusion, _, _, _ in first_stage}
    dense_by_idx = {idx: dense for idx, _, dense, _, _ in first_stage}
    bm25_by_idx = {idx: bm25 for idx, _, _, bm25, _ in first_stage}
    tfidf_by_idx = {idx: tfidf for idx, _, _, _, tfidf in first_stage}

    rerank_rank = _build_rank_map(np.array(rerank_scores, dtype=float))
    final_rows: List[Dict[str, Any]] = []
    for local_idx, global_idx in enumerate(candidate_indices):
        rerank = float(max(rerank_scores[local_idx], 0.0))
        rerank_rrf = _rrf_score(local_idx, rerank_rank)
        fusion = float(fusion_by_idx.get(global_idx, 0.0))
        final_score = (0.58 * rerank) + (0.22 * fusion) + (0.20 * rerank_rrf)
        if final_score < min_score:
            continue
        book = index.books[global_idx]
        final_rows.append(
            {
                "book": book,
                "semantic_score": round(min(final_score, 0.999), 4),
                "fusion_score": round(fusion, 4),
                "rerank_score": round(rerank, 4),
                "dense_score": round(float(dense_by_idx.get(global_idx, 0.0)), 4),
                "bm25_score": round(float(bm25_by_idx.get(global_idx, 0.0)), 4),
                "tfidf_score": round(float(tfidf_by_idx.get(global_idx, 0.0)), 4),
                "rerank_source": rerank_source,
            }
        )

    final_rows.sort(key=lambda item: item["semantic_score"], reverse=True)
    return final_rows[: max(top_k, 1)]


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
