"""Catalogue search.

PostgreSQL: weighted full-text search (Dutch stemming for prose, 'simple' for names and tags)
and relevance ranking. Plain words are OR-ed with prefix matching (more matching words rank
higher); queries with operators ("quoted phrase", -exclusion, or) use strict websearch syntax.
Other databases (SQLite in development): case-insensitive substring match with a simple
relevance order (name matches first). Both return a queryset with a `relevance` annotation.
"""

import re

from django.db import connection
from django.db.models import Case, IntegerField, OuterRef, Q, Subquery, TextField, Value, When
from django.db.models.functions import Coalesce

from .models import Tag, Tool


def _tag_text():
    # One space-separated string of tag names per tool, without duplicating tool rows.
    from django.contrib.postgres.aggregates import StringAgg

    return Coalesce(
        Subquery(
            Tag.objects.filter(tools=OuterRef("pk"))
            .values("tools")
            .annotate(text=StringAgg("name", delimiter=" "))
            .values("text")[:1],
            output_field=TextField(),
        ),
        Value(""),
        output_field=TextField(),
    )


OPERATOR_RE = re.compile(r'"|(^|\s)-\w|\sor\s', re.IGNORECASE)
TERM_RE = re.compile(r"\w+", re.UNICODE)


def _build_query(q: str, SearchQuery):
    """Explicit operators -> strict websearch syntax; plain words -> OR of terms with prefix matching."""
    if OPERATOR_RE.search(q):
        return SearchQuery(q, config="dutch", search_type="websearch") | SearchQuery(q, config="simple", search_type="websearch")
    query = None
    for term in TERM_RE.findall(q.lower())[:8]:
        # TERM_RE only yields word characters, so the raw tsquery cannot be malformed or injected.
        part = SearchQuery(term, config="dutch") | SearchQuery(f"{term}:*", config="simple", search_type="raw")
        query = part if query is None else query | part
    return query


def _postgres_search(qs, q: str):
    from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector

    vector = (
        SearchVector("name", weight="A", config="simple")
        + SearchVector(_tag_text(), weight="A", config="simple")
        + SearchVector("summary", weight="B", config="dutch")
        + SearchVector("category__name", weight="B", config="dutch")
        + SearchVector("purpose", weight="C", config="dutch")
        + SearchVector("practice_environment", weight="D", config="dutch")
    )
    query = _build_query(q, SearchQuery)
    # Rank in a subquery so the outer queryset can still be aggregated (ratings) safely.
    if query is None:  # Only punctuation: fall back to a substring match on names.
        return qs.filter(name__icontains=q).annotate(relevance=Value(0.0))
    ranked = (
        Tool.objects.annotate(search=vector, rank=SearchRank(vector, query))
        .filter(Q(search=query) | Q(name__icontains=q))
    )
    return qs.filter(pk__in=ranked.values("pk")).annotate(
        relevance=Subquery(ranked.filter(pk=OuterRef("pk")).values("rank")[:1])
    )


def _fallback_search(qs, q: str):
    matching = Q(name__icontains=q) | Q(summary__icontains=q) | Q(purpose__icontains=q) \
        | Q(tags__name__icontains=q) | Q(category__name__icontains=q)
    return qs.filter(pk__in=Tool.objects.filter(matching).values("pk")).annotate(
        relevance=Case(
            When(name__iexact=q, then=Value(3)),
            When(name__icontains=q, then=Value(2)),
            When(summary__icontains=q, then=Value(1)),
            default=Value(0),
            output_field=IntegerField(),
        )
    )


def search_tools(qs, q: str):
    q = " ".join(q.split())[:100]
    if not q:
        return qs
    if connection.vendor == "postgresql":
        return _postgres_search(qs, q)
    return _fallback_search(qs, q)
