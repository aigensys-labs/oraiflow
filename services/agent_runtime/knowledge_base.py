"""Curated financial-learning knowledge and bounded retrieval.

The authored corpus lives in ``shared/knowledge/catalogue.json`` and is
consumed by both the browser's generated Knowledge library and the Agent
Runtime. Retrieval is intentionally small, deterministic and dependency-free:
it ranks authored article sections and returns bounded excerpts with stable
article references. It is not a vector database and never supplies personal
financial facts or execution authority.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CATALOGUE_PATH = ROOT / "shared" / "knowledge" / "catalogue.json"

_STOPWORDS = {
    "a",
    "about",
    "after",
    "all",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "because",
    "before",
    "but",
    "by",
    "can",
    "could",
    "do",
    "does",
    "for",
    "from",
    "get",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "or",
    "our",
    "please",
    "should",
    "so",
    "the",
    "there",
    "this",
    "to",
    "up",
    "us",
    "was",
    "what",
    "when",
    "where",
    "which",
    "why",
    "with",
    "would",
    "you",
    "your",
}


def _tokens(value: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]+", str(value or "").casefold())) - _STOPWORDS
    normalized = set(tokens)
    for token in tokens:
        if len(token) > 4 and token.endswith("ies"):
            normalized.add(token[:-3] + "y")
        elif len(token) > 4 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
            normalized.add(token[:-1])
    return normalized


@lru_cache(maxsize=1)
def load_knowledge_catalogue() -> dict[str, Any]:
    """Load and validate the shared authored knowledge catalogue once."""
    try:
        value = json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Knowledge catalogue could not be loaded: {CATALOGUE_PATH}") from exc
    if (
        not isinstance(value, dict)
        or not isinstance(value.get("categories"), list)
        or not isinstance(value.get("articles"), list)
    ):
        raise ValueError("Knowledge catalogue must declare categories and articles arrays")
    category_ids = [
        item.get("category_id") for item in value["categories"] if isinstance(item, dict)
    ]
    article_ids = [item.get("article_id") for item in value["articles"] if isinstance(item, dict)]
    if len(category_ids) != len(value["categories"]) or len(set(category_ids)) != len(category_ids):
        raise ValueError("Knowledge category IDs must be present and unique")
    if len(article_ids) != len(value["articles"]) or len(set(article_ids)) != len(article_ids):
        raise ValueError("Knowledge article IDs must be present and unique")
    known_categories = set(category_ids)
    known_articles = set(article_ids)
    for article in value["articles"]:
        if article.get("category_id") not in known_categories:
            raise ValueError(
                f"Knowledge article {article.get('article_id')} has an unknown category"
            )
        if (
            not article.get("title")
            or not article.get("summary")
            or not isinstance(article.get("sections"), list)
        ):
            raise ValueError(
                f"Knowledge article {article.get('article_id')} is missing required content"
            )
        unknown = set(article.get("related_article_ids", [])) - known_articles
        if unknown:
            raise ValueError(
                f"Knowledge article {article.get('article_id')} references unknown related articles: {sorted(unknown)}"
            )
    for category in value["categories"]:
        unknown = set(category.get("article_ids", [])) - known_articles
        if unknown:
            raise ValueError(
                f"Knowledge category {category.get('category_id')} references unknown articles: {sorted(unknown)}"
            )
    return value


def knowledge_article(article_id: str) -> dict[str, Any] | None:
    """Return a maintained article by stable ID."""
    article_id = str(article_id or "").strip()
    return next(
        (
            item
            for item in load_knowledge_catalogue()["articles"]
            if item["article_id"] == article_id
        ),
        None,
    )


def articles_for_academy_topic(topic_id: str) -> list[dict[str, Any]]:
    """Return every Knowledge article mapped to an Academy topic."""
    topic_id = str(topic_id or "").strip()
    return [
        item for item in load_knowledge_catalogue()["articles"] if item.get("topic_id") == topic_id
    ]


def article_for_academy_topic(topic_id: str, query: str | None = None) -> dict[str, Any] | None:
    """Resolve the most relevant long-form article for one Academy topic."""
    articles = articles_for_academy_topic(topic_id)
    if not articles or not query:
        return articles[0] if articles else None
    query_tokens = _tokens(query)

    def score(article: dict[str, Any]) -> tuple[int, int]:
        searchable = [
            article.get("title", ""),
            article.get("summary", ""),
            *article.get("keywords", []),
        ]
        searchable.extend(article.get("follow_up_questions", []))
        return len(
            query_tokens & _tokens(" ".join(str(value) for value in searchable))
        ), -articles.index(article)

    return max(articles, key=score)


def _section_text(article: dict[str, Any], section: dict[str, Any]) -> str:
    parts = [article.get("title", ""), article.get("summary", ""), section.get("heading", "")]
    parts.extend(
        section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []
    )
    parts.extend(section.get("bullets", []) if isinstance(section.get("bullets"), list) else [])
    if section.get("example"):
        parts.append(section["example"])
    return " ".join(str(part) for part in parts if part)


def retrieve_knowledge(query: str, *, limit: int = 3, min_score: int = 2) -> list[dict[str, Any]]:
    """Rank relevant curated sections for one turn, returning bounded excerpts.

    This is lexical retrieval with exact-phrase boosts, not embedding/vector
    search. It returns no result for generic or unrelated prompts.
    """
    text = " ".join(str(query or "").split())
    query_tokens = _tokens(text)
    if not text or not query_tokens:
        return []
    padded = f" {re.sub(r'[^a-z0-9]+', ' ', text.casefold()).strip()} "
    ranked: list[tuple[int, int, int, dict[str, Any]]] = []
    for article_order, article in enumerate(load_knowledge_catalogue()["articles"]):
        title_tokens = _tokens(article.get("title", ""))
        title_overlap = title_tokens & query_tokens
        for section_order, section in enumerate(article.get("sections", [])):
            section_tokens = _tokens(_section_text(article, section))
            overlap = section_tokens & query_tokens
            keyword_exact = sum(
                1
                for keyword in article.get("keywords", [])
                if len(_tokens(str(keyword))) >= 2
                and f" {re.sub(r'[^a-z0-9]+', ' ', str(keyword).casefold()).strip()} " in padded
            )
            # Reward distinctive terms and title matches; require at least two
            # content terms unless the query exactly names an authored concept.
            score = len(overlap) * 2 + len(title_overlap) * 2 + keyword_exact * 5
            if len(overlap) == 1 and len(next(iter(overlap))) >= 7:
                score += 1
            if score < min_score or (len(overlap) < 2 and keyword_exact == 0 and not title_overlap):
                continue
            item = {
                "article_id": article["article_id"],
                "title": article["title"],
                "summary": article["summary"],
                "section": str(section.get("heading", "")),
                "content": _section_text(article, section)[:1100],
                "follow_up_questions": list(article.get("follow_up_questions", []))[:3],
                "url": f"/?workspace=Knowledge&article={article['article_id']}",
            }
            ranked.append((score, -article_order, -section_order, item))
    ranked.sort(key=lambda row: (row[0], row[1], row[2]), reverse=True)
    selected: list[dict[str, Any]] = []
    used_articles: set[str] = set()
    for _score, _article_order, _section_order, item in ranked:
        if item["article_id"] in used_articles:
            continue
        selected.append(item)
        used_articles.add(item["article_id"])
        if len(selected) >= max(1, min(int(limit), 5)):
            break
    return selected


def knowledge_context_for_query(
    query: str, *, limit: int = 3, max_chars: int = 3600
) -> list[dict[str, Any]]:
    """Return retrieved references compact enough for an LLM context window."""
    selected: list[dict[str, Any]] = []
    used = 0
    for item in retrieve_knowledge(query, limit=limit):
        remaining = max_chars - used
        if remaining <= 0:
            break
        excerpt = str(item.get("content", ""))[:remaining]
        selected.append(
            {
                "article_id": item["article_id"],
                "title": item["title"],
                "section": item["section"],
                "content": excerpt,
                "url": item["url"],
            }
        )
        used += len(excerpt)
    return selected


def knowledge_follow_up_answer(
    article_id: str, question: str, *, max_chars: int = 900
) -> str | None:
    """Return a concise, authored section answer for an accepted Academy follow-up.

    The answer is selected only from the article that owned the offered follow-up;
    it cannot drift to an unrelated topic or introduce customer-specific facts.
    """
    article = knowledge_article(article_id)
    if not article:
        return None
    query_tokens = _tokens(question)
    sections = article.get("sections", [])
    ranked: list[tuple[int, int, dict[str, Any]]] = []
    for index, section in enumerate(sections):
        if not isinstance(section, dict):
            continue
        tokens = _tokens(_section_text(article, section))
        overlap = len(query_tokens & tokens)
        if overlap:
            ranked.append((overlap, -index, section))
    if not ranked:
        return None
    ranked.sort(key=lambda row: (row[0], row[1]), reverse=True)
    section = ranked[0][2]
    paragraphs = [str(item).strip() for item in section.get("paragraphs", []) if str(item).strip()]
    bullets = [str(item).strip() for item in section.get("bullets", []) if str(item).strip()]
    example = str(section.get("example", "")).strip()
    parts: list[str] = []
    if paragraphs:
        parts.extend(paragraphs[:2])
    if bullets:
        parts.append("A practical check:")
        parts.extend(f"• {item}" for item in bullets[:3])
    if example and (re.search(r"\b(example|illustrat|calculate|number)\b", question, re.I)):
        parts.append(example)
    answer = "\n\n".join(parts).strip()
    return answer[: max(100, int(max_chars))] or None
