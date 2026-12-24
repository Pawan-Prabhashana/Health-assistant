"""Knowledge-base tool path with relevance grading (CRAG).

Retrieval returns the closest passages, an optional score floor drops the clearly
unrelated ones, and a small model grades the rest for actual relevance in one call.
When too few survive, the tool tries a web search if one is configured, then says
plainly that it found nothing. See ADR 0011.
"""

from __future__ import annotations

from typing import Protocol

from openai import OpenAIError

from sahana_api.config import Settings
from sahana_api.graph.schemas import Route
from sahana_api.graph.tools import ToolRequest, ToolResult
from sahana_api.kb.retriever import ScoredChunk
from sahana_api.llm.base import LLMError
from sahana_api.logging import get_logger
from sahana_api.tools.grader import RelevanceGrader
from sahana_api.tools.prompts import HANDBOOK_UNAVAILABLE, NOT_FOUND_MESSAGE
from sahana_api.tools.web import WebSearchTool

_logger = get_logger("sahana_api.tools.rag")


class Retriever(Protocol):
    """The search surface the tool needs (satisfied by ``KnowledgeRetriever``)."""

    async def search(self, query: str, top_k: int) -> list[ScoredChunk]: ...


def chunk_citation(chunk: ScoredChunk) -> str:
    """Name the document and section a passage came from."""
    if chunk.section == chunk.title:
        return chunk.title
    return f"{chunk.title}: {chunk.section}"


def _render_context(chunks: list[ScoredChunk]) -> str:
    return "\n\n".join(f"[{chunk_citation(chunk)}]\n{chunk.text}" for chunk in chunks)


class RagTool:
    """Retrieves, grades, and when needed falls back to web search."""

    route = Route.RAG

    def __init__(
        self,
        retriever: Retriever | None,
        grader: RelevanceGrader,
        web: WebSearchTool,
        settings: Settings,
    ) -> None:
        self._retriever = retriever
        self._grader = grader
        self._web = web
        self._settings = settings
        self._score_floor = (
            settings.rag_score_gate_openai
            if settings.resolved_kb_embedder == "openai"
            else settings.rag_score_gate_local
        )

    async def run(self, request: ToolRequest) -> ToolResult:
        if self._retriever is None:
            return self._unavailable()
        try:
            chunks = await self._retriever.search(request.question, self._settings.rag_top_k)
        except Exception as exc:  # an unreachable store must not look like "no answer"
            _logger.warning("rag.retrieve.failed", error=type(exc).__name__)
            return self._unavailable()

        candidates = [chunk for chunk in chunks if chunk.score >= self._score_floor]
        relevant = await self._relevant(request.question, candidates)
        if len(relevant) >= self._settings.crag_min_relevant:
            return ToolResult(
                route=Route.RAG,
                payload=_render_context(relevant),
                citations=list(dict.fromkeys(chunk_citation(chunk) for chunk in relevant)),
                metadata={"status": "grounded", "source": "kb"},
            )

        if self._settings.crag_corrective_fallback:
            _logger.info("rag.corrective_fallback", retrieved=len(chunks), kept=len(candidates))
            web = await self._web.run(request)
            if web.metadata.get("status") == "grounded":
                return ToolResult(
                    route=Route.RAG,
                    payload=web.payload,
                    citations=web.citations,
                    metadata={"status": "grounded", "source": "web"},
                )
        return ToolResult(
            route=Route.RAG, payload=NOT_FOUND_MESSAGE, metadata={"status": "not_found"}
        )

    @staticmethod
    def _unavailable() -> ToolResult:
        return ToolResult(
            route=Route.RAG, payload=HANDBOOK_UNAVAILABLE, metadata={"status": "unavailable"}
        )

    async def _relevant(self, question: str, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
        if not chunks:
            return []
        try:
            flags = await self._grader.grade(question, chunks)
        except (LLMError, OpenAIError) as exc:
            # The passages already passed the score floor, and the synthesizer is
            # told to say so when they do not hold the answer.
            _logger.warning("rag.grade.failed", error=type(exc).__name__)
            return chunks
        return [chunk for chunk, keep in zip(chunks, flags, strict=True) if keep]
