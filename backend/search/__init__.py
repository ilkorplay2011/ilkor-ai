"""Пакет гибридного и точечного веб-поиска Ilkor AI (security, query, providers, service)."""

from __future__ import annotations

from backend.search.query import (
    build_site_queries,
    canonicalize_search_url,
    clean_dialog_message_for_rewrite,
    clean_search_query,
    deduplicate_search_items,
    extract_search_keywords,
    is_factual_search_query,
    is_officeholder_search_query,
    resolve_target_domains,
    rewrite_search_queries,
    strip_tracking_params,
)
from backend.search.security import (
    SEARCH_FACTUAL_MAX_CHARS_PER_SOURCE,
    SEARCH_FACTUAL_TOP_PAGES_TO_FETCH,
    SEARCH_MIN_EXTRACTED_PAGE_CHARS,
    SEARCH_MIN_SOURCE_TEXT_CHARS,
    clean_extracted_page_text,
    fetch_page_content,
    normalize_domain,
)
from backend.search.service import (
    enrich_search_results,
    perform_web_search,
    sanitize_source_for_client,
    sync_sources_with_context_budget,
)

__all__ = [
    # security & page extraction
    "SEARCH_FACTUAL_MAX_CHARS_PER_SOURCE",
    "SEARCH_FACTUAL_TOP_PAGES_TO_FETCH",
    "SEARCH_MIN_EXTRACTED_PAGE_CHARS",
    "SEARCH_MIN_SOURCE_TEXT_CHARS",
    "clean_extracted_page_text",
    "fetch_page_content",
    "normalize_domain",
    # query normalization, rewriting & deduplication
    "build_site_queries",
    "canonicalize_search_url",
    "clean_dialog_message_for_rewrite",
    "clean_search_query",
    "deduplicate_search_items",
    "extract_search_keywords",
    "is_factual_search_query",
    "is_officeholder_search_query",
    "resolve_target_domains",
    "rewrite_search_queries",
    "strip_tracking_params",
    # orchestration & formatting
    "enrich_search_results",
    "perform_web_search",
    "sanitize_source_for_client",
    "sync_sources_with_context_budget",
]
