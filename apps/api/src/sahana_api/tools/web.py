"""Web-search tool path (Tavily)."""

from __future__ import annotations

from sahana_api.graph.schemas import Route
from sahana_api.graph.tools import ToolPath, ToolRequest, ToolResult
from sahana_api.logging import get_logger
from sahana_api.tools.prompts import SEARCH_UNAVAILABLE
from sahana_api.tools.tavily import TavilyClient, WebResult

_logger = get_logger("sahana_api.tools.web")


def _render_context(results: list[WebResult]) -> str:
    return "\n\n".join(f"[{result.url}]\n{result.title}: {result.content}" for result in results)


def search_unavailable() -> ToolResult:
    return ToolResult(
        route=Route.WEB_SEARCH, payload=SEARCH_UNAVAILABLE, metadata={"status": "unavailable"}
    )


class WebSearchTool:
    """Searches the web and returns context labelled with the real result URLs."""

    route = Route.WEB_SEARCH

    def __init__(self, client: TavilyClient | None, max_results: int, hospital_name: str) -> None:
        self._client = client
        self._max_results = max_results
        self._hospital_name = hospital_name

    async def run(self, request: ToolRequest) -> ToolResult:
        if self._client is None:
            return search_unavailable()
        # The question alone rarely says which hospital, so name it for the engine.
        query = f"{request.question} ({self._hospital_name}, Sri Lanka)"
        try:
            results = await self._client.search(query, max_results=self._max_results)
        except Exception as exc:  # a search failure degrades to an honest reply
            _logger.warning("web.search.failed", error=type(exc).__name__)
            return search_unavailable()
        if not results:
            return search_unavailable()
        return ToolResult(
            route=Route.WEB_SEARCH,
            payload=_render_context(results),
            citations=[result.url for result in results],
            metadata={"status": "grounded", "source": "web"},
        )


class HandbookOnlyTool:
    """Serves the web-search path when no search provider is configured.

    The router cannot know that search is off, and "is the pharmacy open?" may look
    like live information to it, so the handbook gets a chance to answer first.
    """

    route = Route.WEB_SEARCH

    def __init__(self, handbook: ToolPath) -> None:
        self._handbook = handbook

    async def run(self, request: ToolRequest) -> ToolResult:
        result = await self._handbook.run(request)
        return result if result.metadata.get("status") == "grounded" else search_unavailable()
